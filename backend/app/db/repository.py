from __future__ import annotations

from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import time
from typing import Any, Optional
import uuid

from app.core.security import build_safe_project_folder
from app.db.turso_client import TursoHttpConnection

from app.schemas.factura import (
    EstadoFactura,
    FacturaExtraida,
    FacturaGuardada,
    FacturaItemExtraido,
    RubroGasto,
    TasaBcvRecord,
    TipoAlicuotaItem,
    TipoDocumentoFiscal,
    quantize_money,
    verify_rif_modulo11,
)
from app.services.identity_matcher import compute_personal_rif, hash_user_pin

SQL_INIT_PATH = Path(__file__).resolve().parents[2] / "db" / "001_init_sqlite.sql"


class DuplicateInvoiceError(ValueError):
    """Error cuando ya existe una factura con el mismo (owner_id, rif_emisor, numero_factura)."""


class InvoiceNotFoundError(LookupError):
    """Factura no encontrada para el propietario actual."""


class OwnershipMismatchError(ValueError):
    """Factura rechazada porque el Nombre o Cédula/RIF del comprador no coincide con el usuario activo."""


class DuplicateUserError(ValueError):
    """Ya existe un perfil de contribuyente registrado con esa misma Cédula/RIF."""


class UserNotFoundError(LookupError):
    """Perfil de usuario contribuyente no encontrado."""


class ProjectNotFoundError(LookupError):
    """Proyecto fiscal (cajita) no encontrado."""


class ProjectNotEmptyError(ValueError):
    """No se puede eliminar una cajita que contiene facturas registradas."""


class FactuVERepository:
    """
    Repositorio SQLite Zero-Setup con compatibilidad directa de esquema hacia Turso (LibSQL)
    y Supabase/Neon Cloud mediante DATABASE_URL.
    """

    def __init__(
        self,
        sqlite_path: Path | str = ":memory:",
        database_url: Optional[str] = None,
    ) -> None:
        self.database_url = (
            database_url
            if database_url and database_url.startswith("libsql://")
            else None
        )
        self.is_memory = self.database_url is None and str(sqlite_path) == ":memory:"
        self.sqlite_path = str(sqlite_path)
        if not self.is_memory and self.database_url is None:
            Path(sqlite_path).parent.mkdir(parents=True, exist_ok=True)
        self._shared_conn: Optional[Any] = None
        if self.is_memory:
            self._shared_conn = self._create_connection()
        self.initialize_schema()

    def _create_connection(self) -> Any:
        if self.database_url:
            return TursoHttpConnection(self.database_url)
        conn = sqlite3.connect(self.sqlite_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        if not self.is_memory:
            conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def _connect(self) -> sqlite3.Connection:
        if self._shared_conn is not None:
            return self._shared_conn
        return self._create_connection()

    def _close_if_ephemeral(self, conn: sqlite3.Connection) -> None:
        if self._shared_conn is None:
            conn.close()

    def initialize_schema(self) -> None:
        ddl = SQL_INIT_PATH.read_text(encoding="utf-8")
        conn = self._connect()
        try:
            self._migrate_categorias_islr_slugs_if_needed(conn)
            self._migrate_legacy_facturas_schema_if_needed(conn, ddl)
            conn.executescript(ddl)
            self._migrate_buyer_columns_if_needed(conn)
            self._migrate_proyectos_regimen_if_needed(conn)
            self._heal_broken_items_fk_if_needed(conn)
            conn.execute("PRAGMA foreign_keys = ON;")
            # Limpia semillas antiguas de demostración (< 100 Bs.) que no estén referenciadas por facturas
            conn.execute(
                """
                DELETE FROM tasas_bcv
                WHERE fuente = 'BCV Oficial'
                  AND usd_bs < 100
                  AND fecha_valor NOT IN (SELECT DISTINCT fecha_tasa_bcv FROM facturas)
                """
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO documentos_normativos
                    (id, codigo, tipo, titulo, fecha_publicacion, vigente, ruta_markdown, resumen_reglas)
                VALUES
                    (?, 'SNAT/2011/00071', 'providencia', 'Normas Generales de Emisión de Facturas y Otros Documentos', '2011-11-08', 1,
                     'docs/fiscal-ve/providencias-seniat/normativa-facturacion-y-qr.md', '{"requiere_rif": true, "requiere_control_o_serial": true}'),
                    (?, 'SNAT/2026/00093', 'providencia', 'Lineamientos de Facturación Digital y Verificación QR', '2026-03-15', 1,
                     'docs/fiscal-ve/providencias-seniat/normativa-facturacion-y-qr.md', '{"soporta_qr": true}'),
                    (?, 'REGLAS-FACTUVE-V1', 'regla_interna', 'Reglas de Cuadre Aritmético IVA ±0.05 Bs.', '2026-12-01', 1,
                     'docs/fiscal-ve/reglas-validacion.md', '{"tolerancia_bs": 0.05}')
                """,
                (str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())),
            )
            conn.commit()
        finally:
            self._close_if_ephemeral(conn)

    @staticmethod
    def _migrate_categorias_islr_slugs_if_needed(conn: Any) -> None:
        """
        Amplía el CHECK constraint de categorias.slug en bases SQLite existentes para soportar
        los rubros oficiales de ISLR (salud_hcm, educacion, vivienda, operativo_actividad)
        preservando intactos los IDs existentes y sus llaves foráneas.
        """
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='categorias'"
        ).fetchone()
        if row is None or not row["sql"] or "salud_hcm" in str(row["sql"]):
            return

        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.execute("PRAGMA legacy_alter_table = ON;")
        try:
            conn.execute("ALTER TABLE categorias RENAME TO categorias_legacy_v1;")
            conn.execute(
                """
                CREATE TABLE categorias (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    slug            TEXT NOT NULL UNIQUE CHECK (
                                        slug IN (
                                            'alimentos', 'ropa', 'calzado',
                                            'salud_hcm', 'educacion', 'vivienda', 'operativo_actividad',
                                            'mixto', 'otros'
                                        )
                                    ),
                    nombre          TEXT NOT NULL,
                    es_deducible_pf INTEGER NOT NULL DEFAULT 1 CHECK (es_deducible_pf IN (0, 1)),
                    descripcion     TEXT,
                    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
                );
                """
            )
            conn.execute(
                """
                INSERT INTO categorias (id, slug, nombre, es_deducible_pf, descripcion, created_at)
                SELECT id, slug, nombre, es_deducible_pf, descripcion, created_at
                FROM categorias_legacy_v1;
                """
            )
            conn.execute("DROP TABLE categorias_legacy_v1;")
        finally:
            conn.execute("PRAGMA legacy_alter_table = OFF;")
            conn.execute("PRAGMA foreign_keys = ON;")
        conn.commit()

    @staticmethod
    def _migrate_legacy_facturas_schema_if_needed(
        conn: sqlite3.Connection, ddl: str
    ) -> None:
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='facturas'"
        ).fetchone()
        if row is None or not row["sql"]:
            return
        table_sql = str(row["sql"])
        if "nota_credito" in table_sql and "numero_factura_afectada" in table_sql:
            return

        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.execute("PRAGMA legacy_alter_table = ON;")
        try:
            conn.execute("ALTER TABLE facturas RENAME TO facturas_legacy_v1;")
            conn.executescript(ddl)
            conn.execute(
                """
                INSERT INTO facturas (
                    id, owner_id, categoria_id, rif_emisor, razon_social_emisor,
                    numero_factura, numero_factura_afectada, numero_control, serial_maquina_fiscal,
                    tipo_documento, fecha_emision, monto_exento, base_imponible_16, iva_16,
                    base_imponible_8, iva_8, iva_deducible_bs, total_bs,
                    base_igtf_bs, igtf_3_bs, fecha_tasa_bcv, tasa_bcv_aplicada,
                    total_usd_bcv, iva_deducible_usd_bcv, comprobante_storage_key,
                    comprobante_mime_type, comprobante_sha256, qr_payload_json,
                    estado, diferencia_cuadre_bs, confianza_ocr, motivos_revision,
                    created_at, updated_at
                )
                SELECT
                    id, owner_id, categoria_id, rif_emisor, razon_social_emisor,
                    numero_factura, NULL, numero_control, serial_maquina_fiscal,
                    tipo_documento, fecha_emision, monto_exento, base_imponible_16, iva_16,
                    base_imponible_8, iva_8, iva_deducible_bs, total_bs,
                    base_igtf_bs, igtf_3_bs, fecha_tasa_bcv, tasa_bcv_aplicada,
                    total_usd_bcv, iva_deducible_usd_bcv, comprobante_storage_key,
                    comprobante_mime_type, comprobante_sha256, qr_payload_json,
                    estado, diferencia_cuadre_bs, confianza_ocr, motivos_revision,
                    created_at, updated_at
                FROM facturas_legacy_v1;
                """
            )
            conn.execute("DROP TABLE facturas_legacy_v1;")
        finally:
            conn.execute("PRAGMA legacy_alter_table = OFF;")
            conn.execute("PRAGMA foreign_keys = ON;")
        conn.commit()

    @staticmethod
    def _migrate_buyer_columns_if_needed(conn: Any) -> None:
        """
        Migración aditiva segura (sin RENAME TABLE) para añadir columnas de titularidad
        del comprador en bases SQLite existentes.
        """
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='facturas'"
        ).fetchone()
        if row is None or not row["sql"]:
            return
        table_sql = str(row["sql"])
        altered = False
        if "cliente_documento" not in table_sql:
            conn.execute("ALTER TABLE facturas ADD COLUMN cliente_documento TEXT;")
            altered = True
        if "cliente_nombre" not in table_sql:
            conn.execute("ALTER TABLE facturas ADD COLUMN cliente_nombre TEXT;")
            altered = True
        if "estado_titularidad" not in table_sql:
            conn.execute(
                "ALTER TABLE facturas ADD COLUMN estado_titularidad TEXT NOT NULL DEFAULT 'verificado';"
            )
            altered = True
        if altered:
            conn.commit()

    @staticmethod
    def _migrate_proyectos_regimen_if_needed(conn: Any) -> None:
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='proyectos'"
        ).fetchone()
        if row is None or not row["sql"]:
            return
        if "regimen_iva" not in str(row["sql"]):
            conn.execute(
                "ALTER TABLE proyectos ADD COLUMN regimen_iva TEXT NOT NULL DEFAULT 'ordinario_mensual';"
            )
            conn.commit()

    @staticmethod
    def _heal_broken_items_fk_if_needed(conn: Any) -> None:
        """
        Auto-repara bases SQLite locales donde una migración previa sin legacy_alter_table
        reescribió la llave foránea de factura_items hacia 'facturas_legacy_v1'.
        """
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='factura_items'"
        ).fetchone()
        if row is None or not row["sql"] or "facturas_legacy_v1" not in str(row["sql"]):
            return

        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.execute("PRAGMA legacy_alter_table = ON;")
        try:
            conn.execute("ALTER TABLE factura_items RENAME TO factura_items_repair_tmp;")
            conn.execute(
                """
                CREATE TABLE factura_items (
                    id                  TEXT PRIMARY KEY,
                    factura_id          TEXT NOT NULL REFERENCES facturas(id) ON DELETE CASCADE,
                    orden               INTEGER NOT NULL DEFAULT 1,
                    descripcion         TEXT NOT NULL,
                    cantidad            NUMERIC NOT NULL DEFAULT 1.000 CHECK (cantidad > 0),
                    precio_unitario_bs  NUMERIC NOT NULL CHECK (precio_unitario_bs >= 0),
                    subtotal_bs         NUMERIC NOT NULL CHECK (subtotal_bs >= 0),
                    tipo_alicuota       TEXT NOT NULL CHECK (tipo_alicuota IN ('E', 'G16', 'R8')),
                    categoria_id        INTEGER REFERENCES categorias(id)
                );
                """
            )
            conn.execute(
                """
                INSERT INTO factura_items (
                    id, factura_id, orden, descripcion, cantidad,
                    precio_unitario_bs, subtotal_bs, tipo_alicuota, categoria_id
                )
                SELECT
                    id, factura_id, orden, descripcion, cantidad,
                    precio_unitario_bs, subtotal_bs, tipo_alicuota, categoria_id
                FROM factura_items_repair_tmp
                WHERE factura_id IN (SELECT id FROM facturas);
                """
            )
            conn.execute("DROP TABLE factura_items_repair_tmp;")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_factura_items_factura ON factura_items (factura_id);"
            )
        finally:
            conn.execute("PRAGMA legacy_alter_table = OFF;")
            conn.execute("PRAGMA foreign_keys = ON;")
        conn.commit()

    # ------------------------------------------------------------------
    # Staged Uploads Metadata (SWE-01: Persistente en SQLite, cero RAM volátil)
    # ------------------------------------------------------------------
    def save_staged_meta(
        self, *, token: str, owner_id: str, mime_type: str, sha256: str
    ) -> None:
        conn = self._connect()
        try:
            conn.execute(
                "DELETE FROM staged_uploads WHERE created_at < strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-2 hours')"
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO staged_uploads (token, owner_id, mime_type, sha256)
                VALUES (?, ?, ?, ?)
                """,
                (token, owner_id, mime_type, sha256),
            )
            conn.commit()
        finally:
            self._close_if_ephemeral(conn)

    def get_staged_meta(self, token: str) -> Optional[tuple[str, str]]:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT mime_type, sha256 FROM staged_uploads WHERE token = ?",
                (token,),
            ).fetchone()
            return (str(row["mime_type"]), str(row["sha256"])) if row else None
        finally:
            self._close_if_ephemeral(conn)

    def delete_staged_meta(self, token: str) -> None:
        conn = self._connect()
        try:
            conn.execute("DELETE FROM staged_uploads WHERE token = ?", (token,))
            conn.commit()
        finally:
            self._close_if_ephemeral(conn)

    # ------------------------------------------------------------------
    # Usuarios Contribuyentes (Titularidad Fiscal del IVA)
    # ------------------------------------------------------------------
    def create_usuario(
        self,
        *,
        nombre_completo: str,
        tipo_documento: str,
        cedula: str,
        pin: Optional[str] = None,
    ) -> dict[str, Any]:
        nombre_limpio = " ".join(nombre_completo.strip().split())
        if len(nombre_limpio) < 3:
            raise ValueError("El nombre completo debe tener al menos 3 caracteres.")

        letra = tipo_documento.strip().upper()
        cedula_base, rif_fiscal = compute_personal_rif(letra, cedula)
        pin_hash = hash_user_pin(pin) if pin and pin.strip() else None
        user_id = f"usr_{uuid.uuid4().hex[:16]}"

        conn = self._connect()
        try:
            existing_count_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM usuarios"
            ).fetchone()
            is_first_user = int(existing_count_row["cnt"]) == 0 if existing_count_row else True
            es_principal = 1 if is_first_user else 0

            try:
                conn.execute(
                    """
                    INSERT INTO usuarios (
                        id, nombre_completo, tipo_documento, cedula_base,
                        rif_fiscal, pin_pbkdf2_hash, es_principal
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        nombre_limpio,
                        letra,
                        cedula_base,
                        rif_fiscal,
                        pin_hash,
                        es_principal,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise DuplicateUserError(
                    f"Ya existe un contribuyente registrado con documento {letra}-{cedula_base}."
                ) from exc

            # Si es el primer contribuyente creado, adopta facturas locales previas sin dueño personalizado
            if is_first_user:
                conn.execute(
                    """
                    UPDATE facturas
                    SET owner_id = ?
                    WHERE owner_id IN ('owner-principal-ve', 'local-owner')
                    """,
                    (user_id,),
                )

            conn.commit()
        finally:
            self._close_if_ephemeral(conn)

        created = self.get_usuario(user_id)
        if created is None:
            raise RuntimeError("No fue posible recuperar el perfil de usuario recién creado.")
        return created

    def list_usuarios(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT id, nombre_completo, tipo_documento, cedula_base,
                       rif_fiscal, pin_pbkdf2_hash, es_principal, created_at
                FROM usuarios
                ORDER BY es_principal DESC, created_at ASC
                """
            ).fetchall()
            return [self._row_to_usuario(r) for r in rows]
        finally:
            self._close_if_ephemeral(conn)

    def get_usuario(self, user_id: str) -> Optional[dict[str, Any]]:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT id, nombre_completo, tipo_documento, cedula_base,
                       rif_fiscal, pin_pbkdf2_hash, es_principal, created_at
                FROM usuarios
                WHERE id = ?
                LIMIT 1
                """,
                (user_id,),
            ).fetchone()
            return self._row_to_usuario(row) if row else None
        finally:
            self._close_if_ephemeral(conn)

    def get_principal_usuario(self) -> Optional[dict[str, Any]]:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT id, nombre_completo, tipo_documento, cedula_base,
                       rif_fiscal, pin_pbkdf2_hash, es_principal, created_at
                FROM usuarios
                ORDER BY es_principal DESC, created_at ASC
                LIMIT 1
                """
            ).fetchone()
            return self._row_to_usuario(row) if row else None
        finally:
            self._close_if_ephemeral(conn)

    @staticmethod
    def _row_to_usuario(row: Any) -> dict[str, Any]:
        return {
            "id": str(row["id"]),
            "nombre_completo": str(row["nombre_completo"]),
            "tipo_documento": str(row["tipo_documento"]),
            "cedula_base": str(row["cedula_base"]),
            "rif_fiscal": str(row["rif_fiscal"]),
            "pin_pbkdf2_hash": str(row["pin_pbkdf2_hash"]) if row["pin_pbkdf2_hash"] else None,
            "tiene_pin": bool(row["pin_pbkdf2_hash"]),
            "es_principal": bool(int(row["es_principal"])),
        }

    # ------------------------------------------------------------------
    # Proyectos Fiscales ("Cajitas" con Contribuyente, Responsable y Carpeta Exclusiva)
    # ------------------------------------------------------------------
    def create_proyecto(
        self,
        *,
        nombre_proyecto: str,
        nombre_contribuyente: str,
        tipo_documento: str,
        cedula_contribuyente: str,
        nombre_responsable: str,
        regimen_iva: str = "ordinario_mensual",
        color_cajita: str = "emerald",
        pin: Optional[str] = None,
    ) -> dict[str, Any]:
        proy_limpio = " ".join(nombre_proyecto.strip().split())
        contrib_limpio = " ".join(nombre_contribuyente.strip().split())
        resp_limpio = " ".join(nombre_responsable.strip().split())
        if len(proy_limpio) < 2:
            raise ValueError("El nombre del proyecto debe tener al menos 2 caracteres.")
        if len(contrib_limpio) < 3:
            raise ValueError("El nombre del contribuyente debe tener al menos 3 caracteres.")
        if len(resp_limpio) < 2:
            raise ValueError("El nombre del responsable debe tener al menos 2 caracteres.")

        letra = tipo_documento.strip().upper()
        cedula_base, rif_fiscal = compute_personal_rif(letra, cedula_contribuyente)
        pin_hash = hash_user_pin(pin) if pin and pin.strip() else None
        project_id = f"prj_{uuid.uuid4().hex[:16]}"
        carpeta = build_safe_project_folder(proy_limpio, project_id)
        regimen_val = (
            regimen_iva
            if regimen_iva in ("ordinario_mensual", "especial_quincenal")
            else "ordinario_mensual"
        )
        color_val = (
            color_cajita
            if color_cajita in ("emerald", "sky", "amber", "violet", "rose", "slate")
            else "emerald"
        )

        conn = self._connect()
        try:
            cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM proyectos").fetchone()
            is_first_project = int(cnt_row["cnt"]) == 0 if cnt_row else True

            conn.execute(
                """
                INSERT INTO proyectos (
                    id, nombre_proyecto, nombre_contribuyente, tipo_documento,
                    cedula_base, rif_fiscal, nombre_responsable, carpeta_comprobantes,
                    regimen_iva, color_cajita, pin_pbkdf2_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    project_id,
                    proy_limpio,
                    contrib_limpio,
                    letra,
                    cedula_base,
                    rif_fiscal,
                    resp_limpio,
                    carpeta,
                    regimen_val,
                    color_val,
                    pin_hash,
                ),
            )

            if is_first_project:
                conn.execute(
                    """
                    UPDATE facturas
                    SET owner_id = ?
                    WHERE owner_id IN ('owner-principal-ve', 'local-owner')
                    """,
                    (project_id,),
                )
            conn.commit()
        finally:
            self._close_if_ephemeral(conn)

        created = self.get_proyecto(project_id)
        if created is None:
            raise RuntimeError("No fue posible recuperar la cajita del proyecto recién creado.")
        return created

    def _compute_project_stats_map(self, conn: Any) -> dict[str, dict[str, Any]]:
        rows = conn.execute(
            """
            SELECT owner_id, estado, tipo_documento, total_bs, iva_deducible_bs
            FROM facturas
            """
        ).fetchall()
        stats: dict[str, dict[str, Any]] = {}
        for r in rows:
            oid = str(r["owner_id"])
            bucket = stats.setdefault(
                oid,
                {
                    "cantidad_facturas": 0,
                    "cantidad_confirmadas": 0,
                    "cantidad_por_revisar": 0,
                    "total_gastado_bs": Decimal("0.00"),
                    "iva_deducible_bs": Decimal("0.00"),
                },
            )
            bucket["cantidad_facturas"] += 1
            est = str(r["estado"])
            sign = (
                Decimal("-1")
                if str(r["tipo_documento"]) == TipoDocumentoFiscal.NOTA_CREDITO.value
                else Decimal("1")
            )
            if est == EstadoFactura.CONFIRMADA.value:
                bucket["cantidad_confirmadas"] += 1
                bucket["total_gastado_bs"] += Decimal(str(r["total_bs"])) * sign
                bucket["iva_deducible_bs"] += Decimal(str(r["iva_deducible_bs"])) * sign
            elif est == EstadoFactura.REVISAR.value:
                bucket["cantidad_por_revisar"] += 1
        return stats

    def list_proyectos(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT id, nombre_proyecto, nombre_contribuyente, tipo_documento,
                       cedula_base, rif_fiscal, nombre_responsable, carpeta_comprobantes,
                       regimen_iva, color_cajita, pin_pbkdf2_hash, created_at
                FROM proyectos
                ORDER BY created_at DESC
                """
            ).fetchall()
            stats_map = self._compute_project_stats_map(conn)
            return [self._row_to_proyecto(r, stats_map.get(str(r["id"]))) for r in rows]
        finally:
            self._close_if_ephemeral(conn)

    def get_proyecto(self, project_id: str) -> Optional[dict[str, Any]]:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT id, nombre_proyecto, nombre_contribuyente, tipo_documento,
                       cedula_base, rif_fiscal, nombre_responsable, carpeta_comprobantes,
                       regimen_iva, color_cajita, pin_pbkdf2_hash, created_at
                FROM proyectos
                WHERE id = ?
                LIMIT 1
                """,
                (project_id,),
            ).fetchone()
            if row is None:
                return None
            stats_map = self._compute_project_stats_map(conn)
            return self._row_to_proyecto(row, stats_map.get(str(row["id"])))
        finally:
            self._close_if_ephemeral(conn)

    def get_first_proyecto(self) -> Optional[dict[str, Any]]:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT id, nombre_proyecto, nombre_contribuyente, tipo_documento,
                       cedula_base, rif_fiscal, nombre_responsable, carpeta_comprobantes,
                       regimen_iva, color_cajita, pin_pbkdf2_hash, created_at
                FROM proyectos
                ORDER BY created_at ASC
                LIMIT 1
                """
            ).fetchone()
            if row is None:
                return None
            stats_map = self._compute_project_stats_map(conn)
            return self._row_to_proyecto(row, stats_map.get(str(row["id"])))
        finally:
            self._close_if_ephemeral(conn)

    def delete_proyecto_if_empty(self, project_id: str) -> None:
        existing = self.get_proyecto(project_id)
        if existing is None:
            raise ProjectNotFoundError("Proyecto no encontrado.")
        if int(existing["cantidad_facturas"]) > 0:
            raise ProjectNotEmptyError(
                "No se puede eliminar una cajita con comprobantes guardados. Elimina primero sus facturas si deseas borrarla."
            )
        conn = self._connect()
        try:
            conn.execute("DELETE FROM proyectos WHERE id = ?", (project_id,))
            conn.commit()
        finally:
            self._close_if_ephemeral(conn)

    def update_factura_storage_key_only(
        self, owner_id: str, factura_id: str, new_storage_key: str
    ) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                UPDATE facturas
                SET comprobante_storage_key = ?
                WHERE id = ? AND owner_id = ?
                """,
                (new_storage_key, factura_id, owner_id),
            )
            conn.commit()
        finally:
            self._close_if_ephemeral(conn)

    def get_owner_identity(self, owner_id: str) -> Optional[dict[str, Any]]:
        proj = self.get_proyecto(owner_id)
        if proj is not None:
            return {
                "kind": "proyecto",
                "id": proj["id"],
                "nombre_completo": proj["nombre_contribuyente"],
                "tipo_documento": proj["tipo_documento"],
                "cedula_base": proj["cedula_base"],
                "rif_fiscal": proj["rif_fiscal"],
                "carpeta_comprobantes": proj["carpeta_comprobantes"],
                "regimen_iva": proj["regimen_iva"],
                "nombre_proyecto": proj["nombre_proyecto"],
                "nombre_responsable": proj["nombre_responsable"],
            }
        usr = self.get_usuario(owner_id)
        if usr is not None:
            return {
                "kind": "usuario",
                "id": usr["id"],
                "nombre_completo": usr["nombre_completo"],
                "tipo_documento": usr["tipo_documento"],
                "cedula_base": usr["cedula_base"],
                "rif_fiscal": usr["rif_fiscal"],
                "carpeta_comprobantes": None,
            }
        return None

    # ------------------------------------------------------------------
    # Perfiles Anuales de ISLR (Ingresos, Retenciones ARC, UT y Cargas por Cajita)
    # ------------------------------------------------------------------
    def get_perfil_islr_anual(
        self, owner_id: str, anio: int, *, default_incluir_iva: bool = True
    ) -> dict[str, Any]:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT owner_id, anio, ingresos_brutos_bs, retenciones_arc_bs,
                       cargas_familiares, valor_ut_bs, incluir_iva_en_desgravamen
                FROM perfiles_islr_anual
                WHERE owner_id = ? AND anio = ?
                LIMIT 1
                """,
                (owner_id, anio),
            ).fetchone()
            if row is None:
                return {
                    "owner_id": owner_id,
                    "anio": anio,
                    "ingresos_brutos_bs": Decimal("0.00"),
                    "retenciones_arc_bs": Decimal("0.00"),
                    "cargas_familiares": 0,
                    "valor_ut_bs": Decimal("9.00"),
                    "incluir_iva_en_desgravamen": default_incluir_iva,
                }
            return {
                "owner_id": str(row["owner_id"]),
                "anio": int(row["anio"]),
                "ingresos_brutos_bs": quantize_money(
                    Decimal(str(row["ingresos_brutos_bs"]))
                ),
                "retenciones_arc_bs": quantize_money(
                    Decimal(str(row["retenciones_arc_bs"]))
                ),
                "cargas_familiares": int(row["cargas_familiares"]),
                "valor_ut_bs": Decimal(str(row["valor_ut_bs"])).quantize(
                    Decimal("0.0001")
                ),
                "incluir_iva_en_desgravamen": bool(
                    int(row["incluir_iva_en_desgravamen"])
                ),
            }
        finally:
            self._close_if_ephemeral(conn)

    def upsert_perfil_islr_anual(
        self,
        *,
        owner_id: str,
        anio: int,
        ingresos_brutos_bs: Decimal,
        retenciones_arc_bs: Decimal,
        cargas_familiares: int,
        valor_ut_bs: Decimal,
        incluir_iva_en_desgravamen: bool,
    ) -> dict[str, Any]:
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO perfiles_islr_anual (
                    owner_id, anio, ingresos_brutos_bs, retenciones_arc_bs,
                    cargas_familiares, valor_ut_bs, incluir_iva_en_desgravamen, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
                ON CONFLICT(owner_id, anio) DO UPDATE SET
                    ingresos_brutos_bs = excluded.ingresos_brutos_bs,
                    retenciones_arc_bs = excluded.retenciones_arc_bs,
                    cargas_familiares = excluded.cargas_familiares,
                    valor_ut_bs = excluded.valor_ut_bs,
                    incluir_iva_en_desgravamen = excluded.incluir_iva_en_desgravamen,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                """,
                (
                    owner_id,
                    anio,
                    str(quantize_money(ingresos_brutos_bs)),
                    str(quantize_money(retenciones_arc_bs)),
                    int(cargas_familiares),
                    str(valor_ut_bs.quantize(Decimal("0.0001"))),
                    1 if incluir_iva_en_desgravamen else 0,
                ),
            )
            conn.commit()
        finally:
            self._close_if_ephemeral(conn)
        return self.get_perfil_islr_anual(owner_id, anio)

    # ------------------------------------------------------------------
    # Cierres Mensuales / Quincenales Forma 30 IVA + Anticipos ISLR (Empresas)
    # ------------------------------------------------------------------
    def get_cierre_iva_periodo(
        self, owner_id: str, anio: int, mes: int, quincena: int = 0
    ) -> dict[str, Any]:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT debito_fiscal_ventas_bs, excedente_periodo_ant_bs,
                       retenciones_iva_recibidas_bs, ingresos_brutos_periodo_bs,
                       porcentaje_anticipo_islr, retenciones_islr_terceros_bs
                FROM cierres_iva_periodo
                WHERE owner_id = ? AND anio = ? AND mes = ? AND quincena = ?
                LIMIT 1
                """,
                (owner_id, anio, mes, quincena),
            ).fetchone()
            if row is None:
                return {
                    "owner_id": owner_id,
                    "anio": anio,
                    "mes": mes,
                    "quincena": quincena,
                    "debito_fiscal_ventas_bs": Decimal("0.00"),
                    "excedente_periodo_ant_bs": Decimal("0.00"),
                    "retenciones_iva_recibidas_bs": Decimal("0.00"),
                    "ingresos_brutos_periodo_bs": Decimal("0.00"),
                    "porcentaje_anticipo_islr": Decimal("1.00"),
                    "retenciones_islr_terceros_bs": Decimal("0.00"),
                }
            return {
                "owner_id": owner_id,
                "anio": anio,
                "mes": mes,
                "quincena": quincena,
                "debito_fiscal_ventas_bs": quantize_money(
                    Decimal(str(row["debito_fiscal_ventas_bs"]))
                ),
                "excedente_periodo_ant_bs": quantize_money(
                    Decimal(str(row["excedente_periodo_ant_bs"]))
                ),
                "retenciones_iva_recibidas_bs": quantize_money(
                    Decimal(str(row["retenciones_iva_recibidas_bs"]))
                ),
                "ingresos_brutos_periodo_bs": quantize_money(
                    Decimal(str(row["ingresos_brutos_periodo_bs"]))
                ),
                "porcentaje_anticipo_islr": quantize_money(
                    Decimal(str(row["porcentaje_anticipo_islr"]))
                ),
                "retenciones_islr_terceros_bs": quantize_money(
                    Decimal(str(row["retenciones_islr_terceros_bs"]))
                ),
            }
        finally:
            self._close_if_ephemeral(conn)

    def upsert_cierre_iva_periodo(
        self,
        *,
        owner_id: str,
        anio: int,
        mes: int,
        quincena: int,
        debito_fiscal_ventas_bs: Decimal,
        excedente_periodo_ant_bs: Decimal,
        retenciones_iva_recibidas_bs: Decimal,
        ingresos_brutos_periodo_bs: Decimal,
        porcentaje_anticipo_islr: Decimal,
        retenciones_islr_terceros_bs: Decimal,
    ) -> dict[str, Any]:
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO cierres_iva_periodo (
                    owner_id, anio, mes, quincena, debito_fiscal_ventas_bs,
                    excedente_periodo_ant_bs, retenciones_iva_recibidas_bs,
                    ingresos_brutos_periodo_bs, porcentaje_anticipo_islr,
                    retenciones_islr_terceros_bs, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
                ON CONFLICT(owner_id, anio, mes, quincena) DO UPDATE SET
                    debito_fiscal_ventas_bs = excluded.debito_fiscal_ventas_bs,
                    excedente_periodo_ant_bs = excluded.excedente_periodo_ant_bs,
                    retenciones_iva_recibidas_bs = excluded.retenciones_iva_recibidas_bs,
                    ingresos_brutos_periodo_bs = excluded.ingresos_brutos_periodo_bs,
                    porcentaje_anticipo_islr = excluded.porcentaje_anticipo_islr,
                    retenciones_islr_terceros_bs = excluded.retenciones_islr_terceros_bs,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                """,
                (
                    owner_id,
                    anio,
                    mes,
                    quincena,
                    str(quantize_money(debito_fiscal_ventas_bs)),
                    str(quantize_money(excedente_periodo_ant_bs)),
                    str(quantize_money(retenciones_iva_recibidas_bs)),
                    str(quantize_money(ingresos_brutos_periodo_bs)),
                    str(quantize_money(porcentaje_anticipo_islr)),
                    str(quantize_money(retenciones_islr_terceros_bs)),
                ),
            )
            conn.commit()
        finally:
            self._close_if_ephemeral(conn)
        return self.get_cierre_iva_periodo(owner_id, anio, mes, quincena)

    def sum_anticipos_islr_anio(self, owner_id: str, anio: int) -> Decimal:
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT ingresos_brutos_periodo_bs, porcentaje_anticipo_islr
                FROM cierres_iva_periodo
                WHERE owner_id = ? AND anio = ?
                """,
                (owner_id, anio),
            ).fetchall()
            total = Decimal("0.00")
            for r in rows:
                ing = Decimal(str(r["ingresos_brutos_periodo_bs"]))
                pct = Decimal(str(r["porcentaje_anticipo_islr"]))
                total += quantize_money(ing * (pct / Decimal("100")))
            return quantize_money(total)
        finally:
            self._close_if_ephemeral(conn)

    # ------------------------------------------------------------------
    # Planilla AR-I Decreto 1.808 (Personas Naturales Asalariadas)
    # ------------------------------------------------------------------
    def get_perfil_ari_anual(self, owner_id: str, anio: int) -> dict[str, Any]:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT *
                FROM perfiles_ari_anual
                WHERE owner_id = ? AND anio = ?
                LIMIT 1
                """,
                (owner_id, anio),
            ).fetchone()
            if row is None:
                return {
                    "owner_id": owner_id,
                    "anio": anio,
                    "mes_variacion": 1,
                    "empresa_agente_retencion": "",
                    "rif_agente_retencion": "",
                    "remuneraciones_estimadas_bs": Decimal("0.00"),
                    "usar_desgravamen_detallado": False,
                    "est_educacion_bs": Decimal("0.00"),
                    "est_hcm_seguros_bs": Decimal("0.00"),
                    "est_servicios_medicos_bs": Decimal("0.00"),
                    "est_vivienda_bs": Decimal("0.00"),
                    "cargas_familiares": 0,
                    "impuestos_retenidos_exceso_ant_bs": Decimal("0.00"),
                    "remuneraciones_percibidas_hasta_fecha_bs": Decimal("0.00"),
                    "impuesto_retenido_hasta_fecha_bs": Decimal("0.00"),
                    "valor_ut_bs": Decimal("9.00"),
                }
            return {
                "owner_id": str(row["owner_id"]),
                "anio": int(row["anio"]),
                "mes_variacion": int(row["mes_variacion"]),
                "empresa_agente_retencion": str(row["empresa_agente_retencion"] or ""),
                "rif_agente_retencion": str(row["rif_agente_retencion"] or ""),
                "remuneraciones_estimadas_bs": quantize_money(
                    Decimal(str(row["remuneraciones_estimadas_bs"]))
                ),
                "usar_desgravamen_detallado": bool(
                    int(row["usar_desgravamen_detallado"])
                ),
                "est_educacion_bs": quantize_money(
                    Decimal(str(row["est_educacion_bs"]))
                ),
                "est_hcm_seguros_bs": quantize_money(
                    Decimal(str(row["est_hcm_seguros_bs"]))
                ),
                "est_servicios_medicos_bs": quantize_money(
                    Decimal(str(row["est_servicios_medicos_bs"]))
                ),
                "est_vivienda_bs": quantize_money(
                    Decimal(str(row["est_vivienda_bs"]))
                ),
                "cargas_familiares": int(row["cargas_familiares"]),
                "impuestos_retenidos_exceso_ant_bs": quantize_money(
                    Decimal(str(row["impuestos_retenidos_exceso_ant_bs"]))
                ),
                "remuneraciones_percibidas_hasta_fecha_bs": quantize_money(
                    Decimal(str(row["remuneraciones_percibidas_hasta_fecha_bs"]))
                ),
                "impuesto_retenido_hasta_fecha_bs": quantize_money(
                    Decimal(str(row["impuesto_retenido_hasta_fecha_bs"]))
                ),
                "valor_ut_bs": Decimal(str(row["valor_ut_bs"])).quantize(
                    Decimal("0.0001")
                ),
            }
        finally:
            self._close_if_ephemeral(conn)

    def upsert_perfil_ari_anual(
        self,
        *,
        owner_id: str,
        anio: int,
        mes_variacion: int,
        empresa_agente_retencion: str,
        rif_agente_retencion: str,
        remuneraciones_estimadas_bs: Decimal,
        usar_desgravamen_detallado: bool,
        est_educacion_bs: Decimal,
        est_hcm_seguros_bs: Decimal,
        est_servicios_medicos_bs: Decimal,
        est_vivienda_bs: Decimal,
        cargas_familiares: int,
        impuestos_retenidos_exceso_ant_bs: Decimal,
        remuneraciones_percibidas_hasta_fecha_bs: Decimal,
        impuesto_retenido_hasta_fecha_bs: Decimal,
        valor_ut_bs: Decimal,
    ) -> dict[str, Any]:
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO perfiles_ari_anual (
                    owner_id, anio, mes_variacion, empresa_agente_retencion,
                    rif_agente_retencion, remuneraciones_estimadas_bs,
                    usar_desgravamen_detallado, est_educacion_bs, est_hcm_seguros_bs,
                    est_servicios_medicos_bs, est_vivienda_bs, cargas_familiares,
                    impuestos_retenidos_exceso_ant_bs, remuneraciones_percibidas_hasta_fecha_bs,
                    impuesto_retenido_hasta_fecha_bs, valor_ut_bs, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
                ON CONFLICT(owner_id, anio) DO UPDATE SET
                    mes_variacion = excluded.mes_variacion,
                    empresa_agente_retencion = excluded.empresa_agente_retencion,
                    rif_agente_retencion = excluded.rif_agente_retencion,
                    remuneraciones_estimadas_bs = excluded.remuneraciones_estimadas_bs,
                    usar_desgravamen_detallado = excluded.usar_desgravamen_detallado,
                    est_educacion_bs = excluded.est_educacion_bs,
                    est_hcm_seguros_bs = excluded.est_hcm_seguros_bs,
                    est_servicios_medicos_bs = excluded.est_servicios_medicos_bs,
                    est_vivienda_bs = excluded.est_vivienda_bs,
                    cargas_familiares = excluded.cargas_familiares,
                    impuestos_retenidos_exceso_ant_bs = excluded.impuestos_retenidos_exceso_ant_bs,
                    remuneraciones_percibidas_hasta_fecha_bs = excluded.remuneraciones_percibidas_hasta_fecha_bs,
                    impuesto_retenido_hasta_fecha_bs = excluded.impuesto_retenido_hasta_fecha_bs,
                    valor_ut_bs = excluded.valor_ut_bs,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                """,
                (
                    owner_id,
                    anio,
                    int(mes_variacion),
                    empresa_agente_retencion.strip(),
                    rif_agente_retencion.strip().upper(),
                    str(quantize_money(remuneraciones_estimadas_bs)),
                    1 if usar_desgravamen_detallado else 0,
                    str(quantize_money(est_educacion_bs)),
                    str(quantize_money(est_hcm_seguros_bs)),
                    str(quantize_money(est_servicios_medicos_bs)),
                    str(quantize_money(est_vivienda_bs)),
                    int(cargas_familiares),
                    str(quantize_money(impuestos_retenidos_exceso_ant_bs)),
                    str(quantize_money(remuneraciones_percibidas_hasta_fecha_bs)),
                    str(quantize_money(impuesto_retenido_hasta_fecha_bs)),
                    str(valor_ut_bs.quantize(Decimal("0.0001"))),
                ),
            )
            conn.commit()
        finally:
            self._close_if_ephemeral(conn)
        return self.get_perfil_ari_anual(owner_id, anio)

    @staticmethod
    def _row_to_proyecto(row: Any, st: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        agg = st or {}
        keys = row.keys() if hasattr(row, "keys") else []
        regimen = (
            str(row["regimen_iva"])
            if "regimen_iva" in keys and row["regimen_iva"]
            else "ordinario_mensual"
        )
        return {
            "id": str(row["id"]),
            "nombre_proyecto": str(row["nombre_proyecto"]),
            "nombre_contribuyente": str(row["nombre_contribuyente"]),
            "tipo_documento": str(row["tipo_documento"]),
            "cedula_base": str(row["cedula_base"]),
            "rif_fiscal": str(row["rif_fiscal"]),
            "nombre_responsable": str(row["nombre_responsable"]),
            "carpeta_comprobantes": str(row["carpeta_comprobantes"]),
            "regimen_iva": regimen,
            "color_cajita": str(row["color_cajita"] or "emerald"),
            "pin_pbkdf2_hash": str(row["pin_pbkdf2_hash"]) if row["pin_pbkdf2_hash"] else None,
            "tiene_pin": bool(row["pin_pbkdf2_hash"]),
            "cantidad_facturas": int(agg.get("cantidad_facturas", 0)),
            "cantidad_confirmadas": int(agg.get("cantidad_confirmadas", 0)),
            "cantidad_por_revisar": int(agg.get("cantidad_por_revisar", 0)),
            "total_gastado_bs": quantize_money(
                Decimal(str(agg.get("total_gastado_bs", Decimal("0.00"))))
            ),
            "iva_deducible_bs": quantize_money(
                Decimal(str(agg.get("iva_deducible_bs", Decimal("0.00"))))
            ),
            "created_at": str(row["created_at"]),
        }

    # ------------------------------------------------------------------
    # Rate Limiting Persistente (SEC-02: solo SHA-256 de IP, jamás IP en claro)
    # ------------------------------------------------------------------
    def check_and_increment_rate_limit(
        self,
        *,
        ip_sha256: str,
        bucket: str,
        max_hits: int,
        window_seconds: int = 60,
    ) -> bool:
        now_window = int(time.time()) // max(window_seconds, 1)
        conn = self._connect()
        try:
            conn.execute(
                "DELETE FROM api_rate_limits WHERE window_epoch < ?",
                (now_window - 2,),
            )
            row = conn.execute(
                """
                SELECT hits FROM api_rate_limits
                WHERE ip_sha256 = ? AND bucket = ? AND window_epoch = ?
                """,
                (ip_sha256, bucket, now_window),
            ).fetchone()
            current_hits = int(row["hits"]) if row else 0
            if current_hits >= max_hits:
                conn.commit()
                return False
            conn.execute(
                """
                INSERT INTO api_rate_limits (ip_sha256, bucket, window_epoch, hits)
                VALUES (?, ?, ?, 1)
                ON CONFLICT(ip_sha256, bucket, window_epoch) DO UPDATE SET
                    hits = api_rate_limits.hits + 1
                """,
                (ip_sha256, bucket, now_window),
            )
            conn.commit()
            return True
        finally:
            self._close_if_ephemeral(conn)

    # ------------------------------------------------------------------
    # Tasas BCV
    # ------------------------------------------------------------------
    def upsert_tasa_bcv(self, tasa: TasaBcvRecord) -> TasaBcvRecord:
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO tasas_bcv (fecha_valor, usd_bs, eur_bs, fuente)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(fecha_valor) DO UPDATE SET
                    usd_bs = excluded.usd_bs,
                    eur_bs = excluded.eur_bs,
                    fuente = excluded.fuente
                """,
                (
                    tasa.fecha_valor.isoformat(),
                    str(tasa.usd_bs),
                    str(tasa.eur_bs) if tasa.eur_bs is not None else None,
                    tasa.fuente,
                ),
            )
            conn.commit()
            return tasa
        finally:
            self._close_if_ephemeral(conn)

    def bulk_upsert_tasas_bcv(self, tasas: list[TasaBcvRecord]) -> int:
        if not tasas:
            return 0
        conn = self._connect()
        try:
            conn.executemany(
                """
                INSERT INTO tasas_bcv (fecha_valor, usd_bs, eur_bs, fuente)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(fecha_valor) DO UPDATE SET
                    usd_bs = excluded.usd_bs,
                    eur_bs = COALESCE(excluded.eur_bs, tasas_bcv.eur_bs),
                    fuente = excluded.fuente
                """,
                [
                    (
                        t.fecha_valor.isoformat(),
                        str(t.usd_bs),
                        str(t.eur_bs) if t.eur_bs is not None else None,
                        t.fuente,
                    )
                    for t in tasas
                ],
            )
            conn.commit()
            return len(tasas)
        finally:
            self._close_if_ephemeral(conn)

    def get_exact_tasa_bcv(self, target_date: date) -> Optional[TasaBcvRecord]:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT fecha_valor, usd_bs, eur_bs, fuente
                FROM tasas_bcv
                WHERE fecha_valor = ?
                  AND NOT (fuente = 'BCV Oficial' AND usd_bs < 100)
                LIMIT 1
                """,
                (target_date.isoformat(),),
            ).fetchone()
            return self._row_to_tasa(row) if row else None
        finally:
            self._close_if_ephemeral(conn)

    def get_next_business_day_tasa_bcv(
        self, target_date: date, max_days_ahead: int = 5
    ) -> Optional[TasaBcvRecord]:
        from datetime import timedelta

        upper = (target_date + timedelta(days=max_days_ahead)).isoformat()
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT fecha_valor, usd_bs, eur_bs, fuente
                FROM tasas_bcv
                WHERE fecha_valor > ?
                  AND fecha_valor <= ?
                  AND NOT (fuente = 'BCV Oficial' AND usd_bs < 100)
                ORDER BY fecha_valor ASC
                LIMIT 1
                """,
                (target_date.isoformat(), upper),
            ).fetchone()
            return self._row_to_tasa(row) if row else None
        finally:
            self._close_if_ephemeral(conn)

    def get_previous_tasa_bcv(self, target_date: date) -> Optional[TasaBcvRecord]:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT fecha_valor, usd_bs, eur_bs, fuente
                FROM tasas_bcv
                WHERE fecha_valor <= ?
                  AND NOT (fuente = 'BCV Oficial' AND usd_bs < 100)
                ORDER BY fecha_valor DESC
                LIMIT 1
                """,
                (target_date.isoformat(),),
            ).fetchone()
            return self._row_to_tasa(row) if row else None
        finally:
            self._close_if_ephemeral(conn)

    def resolve_tasa_bcv(self, fecha_emision: date) -> TasaBcvRecord:
        exact = self.get_exact_tasa_bcv(fecha_emision)
        if exact is not None:
            return exact

        next_bday = self.get_next_business_day_tasa_bcv(fecha_emision, max_days_ahead=5)
        if next_bday is not None:
            return next_bday

        prev = self.get_previous_tasa_bcv(fecha_emision)
        if prev is not None:
            return prev

        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT fecha_valor, usd_bs, eur_bs, fuente
                FROM tasas_bcv
                ORDER BY fecha_valor DESC
                LIMIT 1
                """
            ).fetchone()
            if row is not None:
                return self._row_to_tasa(row)
        finally:
            self._close_if_ephemeral(conn)

        # Fallback seguro solo si aún no se ha sincronizado ninguna tasa en una BD recién creada
        return self.upsert_tasa_bcv(
            TasaBcvRecord(
                fecha_valor=fecha_emision,
                usd_bs=Decimal("1.000000"),
                fuente="BCV Oficial",
            )
        )

    def reanchor_legacy_seed_invoices(self) -> int:
        """
        Actualiza automáticamente facturas que habían quedado vinculadas a tasas semilla antiguas (< 100 Bs.)
        en cuanto se descargan las tasas oficiales reales del BCV.
        """
        conn = self._connect()
        updated = 0
        try:
            rows = conn.execute(
                "SELECT id, fecha_emision, total_bs, iva_deducible_bs, tasa_bcv_aplicada FROM facturas WHERE tasa_bcv_aplicada < 100"
            ).fetchall()
            for r in rows:
                f_date = date.fromisoformat(r["fecha_emision"])
                resolved = (
                    self.get_exact_tasa_bcv(f_date)
                    or self.get_next_business_day_tasa_bcv(f_date, max_days_ahead=5)
                    or self.get_previous_tasa_bcv(f_date)
                )
                if resolved is None or resolved.usd_bs < Decimal("100"):
                    continue
                old_fk = conn.execute(
                    "SELECT fecha_tasa_bcv FROM facturas WHERE id = ?", (r["id"],)
                ).fetchone()["fecha_tasa_bcv"]
                tot_usd = quantize_money(Decimal(str(r["total_bs"])) / resolved.usd_bs)
                iva_usd = quantize_money(Decimal(str(r["iva_deducible_bs"])) / resolved.usd_bs)
                conn.execute(
                    """
                    UPDATE facturas
                    SET fecha_tasa_bcv = ?, tasa_bcv_aplicada = ?, total_usd_bcv = ?, iva_deducible_usd_bcv = ?
                    WHERE id = ?
                    """,
                    (
                        resolved.fecha_valor.isoformat(),
                        str(resolved.usd_bs.quantize(Decimal("0.000001"))),
                        str(tot_usd),
                        str(iva_usd),
                        r["id"],
                    ),
                )
                conn.execute(
                    """
                    DELETE FROM tasas_bcv
                    WHERE fecha_valor = ?
                      AND fuente = 'BCV Oficial'
                      AND usd_bs < 100
                      AND fecha_valor NOT IN (SELECT DISTINCT fecha_tasa_bcv FROM facturas)
                    """,
                    (old_fk,),
                )
                updated += 1
            if updated:
                conn.commit()
            return updated
        finally:
            self._close_if_ephemeral(conn)

    @staticmethod
    def _row_to_tasa(row: sqlite3.Row) -> TasaBcvRecord:
        return TasaBcvRecord(
            fecha_valor=date.fromisoformat(row["fecha_valor"]),
            usd_bs=Decimal(str(row["usd_bs"])),
            eur_bs=Decimal(str(row["eur_bs"])) if row["eur_bs"] is not None else None,
            fuente=row["fuente"],
        )

    def list_tasas_bcv(self, limit: int = 30) -> list[TasaBcvRecord]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT fecha_valor, usd_bs, eur_bs, fuente FROM tasas_bcv ORDER BY fecha_valor DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [
                TasaBcvRecord(
                    fecha_valor=date.fromisoformat(r["fecha_valor"]),
                    usd_bs=Decimal(str(r["usd_bs"])),
                    eur_bs=Decimal(str(r["eur_bs"])) if r["eur_bs"] is not None else None,
                    fuente=r["fuente"],
                )
                for r in rows
            ]
        finally:
            self._close_if_ephemeral(conn)

    # ------------------------------------------------------------------
    # Facturas
    # ------------------------------------------------------------------
    def exists_duplicate(
        self,
        owner_id: str,
        rif_emisor: str,
        numero_factura: str,
        exclude_id: Optional[str] = None,
    ) -> bool:
        conn = self._connect()
        try:
            if exclude_id:
                row = conn.execute(
                    """
                    SELECT 1 FROM facturas
                    WHERE owner_id = ? AND rif_emisor = ? AND numero_factura = ? AND id <> ?
                    LIMIT 1
                    """,
                    (owner_id, rif_emisor, numero_factura, exclude_id),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT 1 FROM facturas
                    WHERE owner_id = ? AND rif_emisor = ? AND numero_factura = ?
                    LIMIT 1
                    """,
                    (owner_id, rif_emisor, numero_factura),
                ).fetchone()
            return row is not None
        finally:
            self._close_if_ephemeral(conn)

    def create_factura(
        self,
        *,
        owner_id: str,
        factura: FacturaExtraida,
        tasa_bcv: TasaBcvRecord,
        storage_key: str,
        mime_type: str,
        sha256: str,
    ) -> FacturaGuardada:
        if self.exists_duplicate(owner_id, factura.rif_emisor, factura.numero_factura):
            raise DuplicateInvoiceError(
                f"Factura duplicada: ya existe el comprobante {factura.numero_factura} del emisor {factura.rif_emisor}."
            )

        factura_id = str(uuid.uuid4())
        iva_deducible_bs = factura.iva_deducible_total_bs
        total_usd = quantize_money(factura.total_bs / tasa_bcv.usd_bs)
        iva_usd = quantize_money(iva_deducible_bs / tasa_bcv.usd_bs)

        conn = self._connect()
        try:
            cat_row = conn.execute(
                "SELECT id FROM categorias WHERE slug = ?",
                (factura.categoria_slug.value,),
            ).fetchone()
            if cat_row is None:
                raise ValueError(f"Categoría inválida: {factura.categoria_slug}")
            categoria_id = int(cat_row["id"])

            try:
                conn.execute(
                    """
                    INSERT INTO facturas (
                        id, owner_id, categoria_id, rif_emisor, razon_social_emisor,
                        numero_factura, numero_factura_afectada, numero_control,
                        serial_maquina_fiscal, tipo_documento,
                        fecha_emision, monto_exento, base_imponible_16, iva_16,
                        base_imponible_8, iva_8, iva_deducible_bs, total_bs,
                        base_igtf_bs, igtf_3_bs, fecha_tasa_bcv, tasa_bcv_aplicada,
                        total_usd_bcv, iva_deducible_usd_bcv, comprobante_storage_key,
                        comprobante_mime_type, comprobante_sha256, qr_payload_json,
                        estado, cliente_documento, cliente_nombre, estado_titularidad,
                        diferencia_cuadre_bs, confianza_ocr, motivos_revision
                    ) VALUES (
                        ?, ?, ?, ?, ?,
                        ?, ?, ?,
                        ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?
                    )
                    """,
                    (
                        factura_id,
                        owner_id,
                        categoria_id,
                        factura.rif_emisor,
                        factura.razon_social_emisor,
                        factura.numero_factura,
                        factura.numero_factura_afectada,
                        factura.numero_control,
                        factura.serial_maquina_fiscal,
                        factura.tipo_documento.value,
                        factura.fecha_emision.isoformat(),
                        str(quantize_money(factura.monto_exento)),
                        str(quantize_money(factura.base_imponible_16)),
                        str(quantize_money(factura.iva_16)),
                        str(quantize_money(factura.base_imponible_8)),
                        str(quantize_money(factura.iva_8)),
                        str(quantize_money(iva_deducible_bs)),
                        str(quantize_money(factura.total_bs)),
                        str(quantize_money(factura.base_igtf_bs)),
                        str(quantize_money(factura.igtf_3_bs)),
                        tasa_bcv.fecha_valor.isoformat(),
                        str(tasa_bcv.usd_bs.quantize(Decimal("0.000001"))),
                        str(quantize_money(total_usd)),
                        str(quantize_money(iva_usd)),
                        storage_key,
                        mime_type,
                        sha256,
                        factura.qr_fiscal.model_dump_json() if factura.qr_fiscal else None,
                        factura.estado.value,
                        factura.cliente_documento,
                        factura.cliente_nombre,
                        "verificado",
                        str(quantize_money(factura.diferencia_cuadre_bs)),
                        str(quantize_money(factura.confianza_ocr)),
                        json.dumps(factura.motivos_revision, ensure_ascii=False),
                    ),
                )
            except sqlite3.IntegrityError as exc:
                if "uq_factura_emisor_numero" in str(exc) or "UNIQUE constraint failed" in str(exc):
                    raise DuplicateInvoiceError(
                        f"Factura duplicada: {factura.rif_emisor} Nro. {factura.numero_factura}."
                    ) from exc
                raise

            self._replace_items(conn, factura_id, factura.items)
            conn.commit()
        finally:
            self._close_if_ephemeral(conn)

        return self.get_factura(owner_id, factura_id)

    def update_factura(
        self,
        *,
        owner_id: str,
        factura_id: str,
        factura: FacturaExtraida,
        tasa_bcv: TasaBcvRecord,
        new_storage_key: Optional[str] = None,
    ) -> FacturaGuardada:
        existing = self.get_factura(owner_id, factura_id)
        if self.exists_duplicate(
            owner_id, factura.rif_emisor, factura.numero_factura, exclude_id=factura_id
        ):
            raise DuplicateInvoiceError(
                f"Factura duplicada: ya existe otro registro para {factura.rif_emisor} Nro. {factura.numero_factura}."
            )

        iva_deducible_bs = factura.iva_deducible_total_bs
        total_usd = quantize_money(factura.total_bs / tasa_bcv.usd_bs)
        iva_usd = quantize_money(iva_deducible_bs / tasa_bcv.usd_bs)
        final_key = new_storage_key or existing.comprobante_storage_key

        conn = self._connect()
        try:
            cat_row = conn.execute(
                "SELECT id FROM categorias WHERE slug = ?",
                (factura.categoria_slug.value,),
            ).fetchone()
            categoria_id = int(cat_row["id"])

            conn.execute(
                """
                UPDATE facturas SET
                    categoria_id = ?,
                    rif_emisor = ?,
                    razon_social_emisor = ?,
                    numero_factura = ?,
                    numero_factura_afectada = ?,
                    numero_control = ?,
                    serial_maquina_fiscal = ?,
                    tipo_documento = ?,
                    fecha_emision = ?,
                    monto_exento = ?,
                    base_imponible_16 = ?,
                    iva_16 = ?,
                    base_imponible_8 = ?,
                    iva_8 = ?,
                    iva_deducible_bs = ?,
                    total_bs = ?,
                    base_igtf_bs = ?,
                    igtf_3_bs = ?,
                    fecha_tasa_bcv = ?,
                    tasa_bcv_aplicada = ?,
                    total_usd_bcv = ?,
                    iva_deducible_usd_bcv = ?,
                    comprobante_storage_key = ?,
                    estado = ?,
                    cliente_documento = ?,
                    cliente_nombre = ?,
                    estado_titularidad = ?,
                    diferencia_cuadre_bs = ?,
                    motivos_revision = ?,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                WHERE id = ? AND owner_id = ?
                """,
                (
                    categoria_id,
                    factura.rif_emisor,
                    factura.razon_social_emisor,
                    factura.numero_factura,
                    factura.numero_factura_afectada,
                    factura.numero_control,
                    factura.serial_maquina_fiscal,
                    factura.tipo_documento.value,
                    factura.fecha_emision.isoformat(),
                    str(quantize_money(factura.monto_exento)),
                    str(quantize_money(factura.base_imponible_16)),
                    str(quantize_money(factura.iva_16)),
                    str(quantize_money(factura.base_imponible_8)),
                    str(quantize_money(factura.iva_8)),
                    str(quantize_money(iva_deducible_bs)),
                    str(quantize_money(factura.total_bs)),
                    str(quantize_money(factura.base_igtf_bs)),
                    str(quantize_money(factura.igtf_3_bs)),
                    tasa_bcv.fecha_valor.isoformat(),
                    str(tasa_bcv.usd_bs.quantize(Decimal("0.000001"))),
                    str(quantize_money(total_usd)),
                    str(quantize_money(iva_usd)),
                    final_key,
                    factura.estado.value,
                    factura.cliente_documento,
                    factura.cliente_nombre,
                    "verificado",
                    str(quantize_money(factura.diferencia_cuadre_bs)),
                    json.dumps(factura.motivos_revision, ensure_ascii=False),
                    factura_id,
                    owner_id,
                ),
            )
            self._replace_items(conn, factura_id, factura.items)
            conn.commit()
        finally:
            self._close_if_ephemeral(conn)

        return self.get_factura(owner_id, factura_id)

    def _replace_items(
        self, conn: sqlite3.Connection, factura_id: str, items: list[FacturaItemExtraido]
    ) -> None:
        conn.execute("DELETE FROM factura_items WHERE factura_id = ?", (factura_id,))
        for idx, item in enumerate(items, start=1):
            cat_id: Optional[int] = None
            if item.rubro_sugerido:
                r = conn.execute(
                    "SELECT id FROM categorias WHERE slug = ?", (item.rubro_sugerido.value,)
                ).fetchone()
                if r:
                    cat_id = int(r["id"])
            conn.execute(
                """
                INSERT INTO factura_items (
                    id, factura_id, orden, descripcion, cantidad,
                    precio_unitario_bs, subtotal_bs, tipo_alicuota, categoria_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    factura_id,
                    idx,
                    item.descripcion,
                    str(item.cantidad.quantize(Decimal("0.001"))),
                    str(quantize_money(item.precio_unitario_bs)),
                    str(quantize_money(item.subtotal_bs)),
                    item.tipo_alicuota.value,
                    cat_id,
                ),
            )

    def get_factura(self, owner_id: str, factura_id: str) -> FacturaGuardada:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT f.*, c.slug AS categoria_slug
                FROM facturas f
                JOIN categorias c ON c.id = f.categoria_id
                WHERE f.id = ? AND f.owner_id = ?
                """,
                (factura_id, owner_id),
            ).fetchone()
            if row is None:
                raise InvoiceNotFoundError(f"Factura {factura_id} no encontrada.")
            items = self._load_items(conn, factura_id)
            return self._row_to_factura(row, items)
        finally:
            self._close_if_ephemeral(conn)

    def delete_factura(self, owner_id: str, factura_id: str) -> str:
        existing = self.get_factura(owner_id, factura_id)
        conn = self._connect()
        try:
            conn.execute(
                "DELETE FROM facturas WHERE id = ? AND owner_id = ?",
                (factura_id, owner_id),
            )
            conn.commit()
            return existing.comprobante_storage_key
        finally:
            self._close_if_ephemeral(conn)

    def list_facturas(
        self,
        *,
        owner_id: str,
        anio: Optional[int] = None,
        mes: Optional[int] = None,
        quincena: Optional[int] = None,
        categoria: Optional[RubroGasto] = None,
        estado: Optional[EstadoFactura] = None,
    ) -> list[FacturaGuardada]:
        clauses = ["f.owner_id = ?"]
        params: list[Any] = [owner_id]

        if anio is not None and mes is not None:
            prefix = f"{anio:04d}-{mes:02d}-%"
            clauses.append("f.fecha_emision LIKE ?")
            params.append(prefix)
            if quincena == 1:
                clauses.append("CAST(substr(f.fecha_emision, 9, 2) AS INTEGER) <= 15")
            elif quincena == 2:
                clauses.append("CAST(substr(f.fecha_emision, 9, 2) AS INTEGER) >= 16")
        elif anio is not None:
            clauses.append("f.fecha_emision LIKE ?")
            params.append(f"{anio:04d}-%")

        if categoria is not None:
            clauses.append("c.slug = ?")
            params.append(categoria.value)

        if estado is not None:
            clauses.append("f.estado = ?")
            params.append(estado.value)

        where_sql = " AND ".join(clauses)
        conn = self._connect()
        try:
            rows = conn.execute(
                f"""
                SELECT f.*, c.slug AS categoria_slug
                FROM facturas f
                JOIN categorias c ON c.id = f.categoria_id
                WHERE {where_sql}
                ORDER BY f.fecha_emision DESC, f.created_at DESC
                """,
                params,
            ).fetchall()
            return [self._row_to_factura(r, self._load_items(conn, r["id"])) for r in rows]
        finally:
            self._close_if_ephemeral(conn)

    def _load_items(
        self, conn: sqlite3.Connection, factura_id: str
    ) -> list[FacturaItemExtraido]:
        rows = conn.execute(
            """
            SELECT fi.*, c.slug AS rubro_slug
            FROM factura_items fi
            LEFT JOIN categorias c ON c.id = fi.categoria_id
            WHERE fi.factura_id = ?
            ORDER BY fi.orden ASC
            """,
            (factura_id,),
        ).fetchall()
        return [
            FacturaItemExtraido(
                descripcion=r["descripcion"],
                cantidad=Decimal(str(r["cantidad"])).quantize(Decimal("0.001")),
                precio_unitario_bs=quantize_money(Decimal(str(r["precio_unitario_bs"]))),
                subtotal_bs=quantize_money(Decimal(str(r["subtotal_bs"]))),
                tipo_alicuota=TipoAlicuotaItem(r["tipo_alicuota"]),
                rubro_sugerido=RubroGasto(r["rubro_slug"]) if r["rubro_slug"] else None,
            )
            for r in rows
        ]

    @staticmethod
    def _row_to_factura(
        row: sqlite3.Row, items: list[FacturaItemExtraido]
    ) -> FacturaGuardada:
        ok_m11, expected_m11 = verify_rif_modulo11(row["rif_emisor"])
        adv_m11 = (
            None
            if ok_m11 or expected_m11 is None
            else f"Aviso SENIAT Módulo 11: para {row['rif_emisor'][:10]} el dígito verificador habitual es -{expected_m11}. Verifica contra la imagen."
        )
        return FacturaGuardada(
            id=row["id"],
            rif_emisor=row["rif_emisor"],
            razon_social_emisor=row["razon_social_emisor"],
            numero_factura=row["numero_factura"],
            numero_factura_afectada=(
                row["numero_factura_afectada"]
                if "numero_factura_afectada" in row.keys()
                else None
            ),
            numero_control=row["numero_control"],
            serial_maquina_fiscal=row["serial_maquina_fiscal"],
            tipo_documento=TipoDocumentoFiscal(row["tipo_documento"]),
            fecha_emision=date.fromisoformat(row["fecha_emision"]),
            cliente_nombre=(
                row["cliente_nombre"] if "cliente_nombre" in row.keys() else None
            ),
            cliente_documento=(
                row["cliente_documento"] if "cliente_documento" in row.keys() else None
            ),
            estado_titularidad=(
                str(row["estado_titularidad"])
                if "estado_titularidad" in row.keys() and row["estado_titularidad"]
                else "verificado"
            ),
            categoria_slug=RubroGasto(row["categoria_slug"]),
            monto_exento=quantize_money(Decimal(str(row["monto_exento"]))),
            base_imponible_16=quantize_money(Decimal(str(row["base_imponible_16"]))),
            iva_16=quantize_money(Decimal(str(row["iva_16"]))),
            base_imponible_8=quantize_money(Decimal(str(row["base_imponible_8"]))),
            iva_8=quantize_money(Decimal(str(row["iva_8"]))),
            iva_deducible_bs=quantize_money(Decimal(str(row["iva_deducible_bs"]))),
            total_bs=quantize_money(Decimal(str(row["total_bs"]))),
            base_igtf_bs=quantize_money(Decimal(str(row["base_igtf_bs"]))),
            igtf_3_bs=quantize_money(Decimal(str(row["igtf_3_bs"]))),
            fecha_tasa_bcv=date.fromisoformat(row["fecha_tasa_bcv"]),
            tasa_bcv_aplicada=Decimal(str(row["tasa_bcv_aplicada"])).quantize(
                Decimal("0.000001")
            ),
            total_usd_bcv=quantize_money(Decimal(str(row["total_usd_bcv"]))),
            iva_deducible_usd_bcv=quantize_money(Decimal(str(row["iva_deducible_usd_bcv"]))),
            comprobante_storage_key=row["comprobante_storage_key"],
            comprobante_mime_type=row["comprobante_mime_type"],
            estado=EstadoFactura(row["estado"]),
            diferencia_cuadre_bs=quantize_money(Decimal(str(row["diferencia_cuadre_bs"]))),
            motivos_revision=json.loads(row["motivos_revision"] or "[]"),
            advertencia_rif_modulo11=adv_m11,
            items=items,
        )
