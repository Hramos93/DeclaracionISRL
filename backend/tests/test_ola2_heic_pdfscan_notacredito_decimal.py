from __future__ import annotations

from datetime import date
from decimal import Decimal
import io
from pathlib import Path
import sqlite3
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
import pillow_heif

from app.core.security import inspect_magic_bytes, transcode_heic_to_jpeg_if_needed
from app.db.repository import FactuVERepository
from app.schemas.factura import EstadoFactura, FacturaExtraida, RubroGasto, TipoDocumentoFiscal
from app.services.ocr.local_ocr_ve import (
    configure_tesseract_binary,
    extract_text_passes_from_bytes,
    parse_venezuelan_fiscal_text,
)
from conftest import VALID_PNG_BYTES


def test_swe02_transcodificacion_real_heic_iphone_a_jpeg() -> None:
    pillow_heif.register_heif_opener()
    img = Image.new("RGB", (120, 80), color=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="HEIF", quality=85)
    heic_bytes = buf.getvalue()

    detected_mime, _ = inspect_magic_bytes(heic_bytes)
    assert detected_mime == "image/heic"

    jpg_bytes, final_mime, sha256 = transcode_heic_to_jpeg_if_needed(
        heic_bytes, detected_mime
    )
    assert final_mime == "image/jpeg"
    assert jpg_bytes.startswith(b"\xff\xd8\xff")
    assert len(sha256) == 64


def test_swe02_ocr_sobre_pdf_escaneado_sin_capa_de_texto() -> None:
    if not configure_tesseract_binary():
        return
    # Construimos un PDF cuya única página es una imagen rasterizada (0 caracteres de texto embebido)
    canvas = Image.new("RGB", (900, 500), color=(255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    lines = [
        "SENIAT",
        "RIF J-503952741",
        "COMERCIAL PDF ESCANEADO CA",
        "FACTURA: 0055112",
        "FECHA: 27-12-2026",
        "EXENTO Bs 500,00",
        "TOTAL Bs 500,00",
        "MH Z7C7039191",
    ]
    y = 40
    for ln in lines:
        draw.text((60, y), ln, fill=(0, 0, 0))
        y += 45

    pdf_buf = io.BytesIO()
    canvas.save(pdf_buf, format="PDF", resolution=150.0)
    scanned_pdf_bytes = pdf_buf.getvalue()

    primary_txt, _ = extract_text_passes_from_bytes(scanned_pdf_bytes, "application/pdf")
    assert "503952741" in primary_txt or "SENIAT" in primary_txt.upper()


def test_biz02_nota_de_credito_exige_factura_afectada_y_resta_en_dashboard_y_libro_compras(
    api_client: TestClient,
) -> None:
    # 1. Nota de crédito sin numero_factura_afectada queda bloqueada en 'revisar'
    nc_incompleta = FacturaExtraida(
        rif_emisor="J-31245890-1",
        razon_social_emisor="MODA CARACAS C.A.",
        numero_factura="NC-0001",
        numero_factura_afectada=None,
        numero_control="00-009988",
        tipo_documento=TipoDocumentoFiscal.NOTA_CREDITO,
        fecha_emision=date(2026, 12, 27),
        categoria_slug=RubroGasto.ROPA,
        base_imponible_16=Decimal("250.00"),
        iva_16=Decimal("40.00"),
        total_bs=Decimal("290.00"),
        estado=EstadoFactura.CONFIRMADA,
    )
    assert nc_incompleta.estado == EstadoFactura.REVISAR
    assert any("Factura Afectada" in m for m in nc_incompleta.motivos_revision)

    # 2. Parser OCR detecta NOTA DE CREDITO y FACTURA AFECTADA + rubro por ítem
    ocr_nc = parse_venezuelan_fiscal_text(
        """
        SENIAT
        RIF J-312458901
        MODA CARACAS C.A.
        NOTA DE CREDITO
        FACTURA: NC0045
        FACTURA AFECTADA: 0012940
        NRO CONTROL: 00-00891299
        FECHA: 27-12-2026
        CAMISA ALGODON (G) Bs 250,00
        BI G16,00% Bs 250,00 IVA G16,00% Bs 40,00
        TOTAL Bs 290,00
        """,
        is_pdf=True,
    )
    assert ocr_nc.tipo_documento == TipoDocumentoFiscal.NOTA_CREDITO
    assert ocr_nc.numero_factura_afectada == "0012940"
    assert ocr_nc.items[0].rubro_sugerido == RubroGasto.ROPA

    # 3. Verificación contable en API: Factura 1160.00 (IVA 160) - Nota de Crédito 290.00 (IVA 40) = Neto 870.00 (IVA 120)
    api_client.post(
        "/api/v1/tasas-bcv",
        json={"fecha_valor": "2026-12-27", "usd_bs": "100.000000", "fuente": "BCV Test"},
    )
    ext1 = api_client.post(
        "/api/v1/facturas/extract",
        files={"file": ("__demo_ropa.png", VALID_PNG_BYTES, "image/png")},
    ).json()
    r1 = api_client.post(
        "/api/v1/facturas",
        json={
            "staged_token": ext1["staged_token"],
            "factura": {
                "rif_emisor": "J-31245890-1",
                "razon_social_emisor": "MODA CARACAS C.A.",
                "numero_factura": "0012940",
                "numero_control": "00-00891234",
                "tipo_documento": "factura_digital",
                "fecha_emision": "2026-12-27",
                "categoria_slug": "ropa",
                "base_imponible_16": "1000.00",
                "iva_16": "160.00",
                "total_bs": "1160.00",
                "estado": "confirmada",
            },
        },
    )
    assert r1.status_code == 201

    ext2 = api_client.post(
        "/api/v1/facturas/extract",
        files={"file": ("__demo_ropa.png", VALID_PNG_BYTES, "image/png")},
    ).json()
    r2 = api_client.post(
        "/api/v1/facturas",
        json={
            "staged_token": ext2["staged_token"],
            "factura": {
                "rif_emisor": "J-31245890-1",
                "razon_social_emisor": "MODA CARACAS C.A.",
                "numero_factura": "NC-0045",
                "numero_factura_afectada": "0012940",
                "numero_control": "00-00891299",
                "tipo_documento": "nota_credito",
                "fecha_emision": "2026-12-27",
                "categoria_slug": "ropa",
                "base_imponible_16": "250.00",
                "iva_16": "40.00",
                "total_bs": "290.00",
                "estado": "confirmada",
            },
        },
    )
    assert r2.status_code == 201

    dash = api_client.get("/api/v1/dashboard/2026/12").json()
    assert Decimal(dash["total_gastado_bs"]) == Decimal("870.00")
    assert Decimal(dash["base_imponible_total_bs"]) == Decimal("750.00")
    assert Decimal(dash["iva_deducible_acumulado_bs"]) == Decimal("120.00")

    csv_out = api_client.get("/api/v1/export/2026/12?formato=csv").content.decode("utf-8-sig")
    assert "Nota de Crédito (Afec: #0012940)" in csv_out
    assert "-290.00" in csv_out
    assert "-40.00" in csv_out


def test_swe01_migracion_sqlite_v1_sin_perdida_y_staged_uploads_persistente(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "legacy_upgrade.db"
    # Creamos esquema v1 antiguo (sin numero_factura_afectada ni 'nota_credito' en CHECK)
    conn = sqlite3.connect(str(db_file))
    conn.executescript(
        """
        CREATE TABLE categorias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            nombre TEXT NOT NULL,
            es_deducible_pf INTEGER NOT NULL DEFAULT 1,
            descripcion TEXT,
            created_at TEXT NOT NULL DEFAULT '2026-12-28T00:00:00Z'
        );
        INSERT INTO categorias (slug, nombre) VALUES ('alimentos', 'Alimentos');
        CREATE TABLE tasas_bcv (
            fecha_valor TEXT PRIMARY KEY,
            usd_bs NUMERIC NOT NULL,
            eur_bs NUMERIC,
            fuente TEXT NOT NULL,
            fecha_captura TEXT NOT NULL DEFAULT '2026-12-28T00:00:00Z'
        );
        INSERT INTO tasas_bcv (fecha_valor, usd_bs, fuente) VALUES ('2026-12-28', '949.222600', 'BCV Test');
        CREATE TABLE facturas (
            id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL,
            categoria_id INTEGER NOT NULL REFERENCES categorias(id),
            rif_emisor TEXT NOT NULL,
            razon_social_emisor TEXT NOT NULL,
            numero_factura TEXT NOT NULL,
            numero_control TEXT,
            serial_maquina_fiscal TEXT,
            tipo_documento TEXT NOT NULL CHECK (tipo_documento IN ('ticket_maquina_fiscal', 'factura_digital', 'forma_libre')),
            fecha_emision TEXT NOT NULL,
            monto_exento NUMERIC NOT NULL DEFAULT 0,
            base_imponible_16 NUMERIC NOT NULL DEFAULT 0,
            iva_16 NUMERIC NOT NULL DEFAULT 0,
            base_imponible_8 NUMERIC NOT NULL DEFAULT 0,
            iva_8 NUMERIC NOT NULL DEFAULT 0,
            iva_deducible_bs NUMERIC NOT NULL DEFAULT 0,
            total_bs NUMERIC NOT NULL,
            base_igtf_bs NUMERIC NOT NULL DEFAULT 0,
            igtf_3_bs NUMERIC NOT NULL DEFAULT 0,
            fecha_tasa_bcv TEXT NOT NULL REFERENCES tasas_bcv(fecha_valor),
            tasa_bcv_aplicada NUMERIC NOT NULL,
            total_usd_bcv NUMERIC NOT NULL DEFAULT 0,
            iva_deducible_usd_bcv NUMERIC NOT NULL DEFAULT 0,
            comprobante_storage_key TEXT NOT NULL,
            comprobante_mime_type TEXT NOT NULL,
            comprobante_sha256 TEXT NOT NULL,
            qr_payload_json TEXT,
            estado TEXT NOT NULL DEFAULT 'confirmada',
            diferencia_cuadre_bs NUMERIC NOT NULL DEFAULT 0,
            confianza_ocr NUMERIC NOT NULL DEFAULT 1,
            motivos_revision TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL DEFAULT '2026-12-28T00:00:00Z',
            updated_at TEXT NOT NULL DEFAULT '2026-12-28T00:00:00Z'
        );
        INSERT INTO facturas (
            id, owner_id, categoria_id, rif_emisor, razon_social_emisor, numero_factura,
            serial_maquina_fiscal, tipo_documento, fecha_emision, monto_exento, total_bs,
            fecha_tasa_bcv, tasa_bcv_aplicada, comprobante_storage_key, comprobante_mime_type, comprobante_sha256
        ) VALUES (
            'inv-v1', 'owner-1', 1, 'J-50395274-1', 'HIPER NEWTONS', '00100977',
            'Z7C7039191', 'ticket_maquina_fiscal', '2026-12-27', '21722.44', '21722.44',
            '2026-12-28', '949.222600', 'k.jpg', 'image/jpeg', 'sha'
        );
        CREATE TABLE factura_items (
            id TEXT PRIMARY KEY,
            factura_id TEXT NOT NULL REFERENCES facturas(id) ON DELETE CASCADE,
            orden INTEGER NOT NULL DEFAULT 1,
            descripcion TEXT NOT NULL,
            cantidad NUMERIC NOT NULL DEFAULT 1.000,
            precio_unitario_bs NUMERIC NOT NULL,
            subtotal_bs NUMERIC NOT NULL,
            tipo_alicuota TEXT NOT NULL,
            categoria_id INTEGER REFERENCES categorias(id)
        );
        """
    )
    conn.close()

    # Inicializar repositorio ejecuta migración transparente sin corromper FK de factura_items
    repo1 = FactuVERepository(db_file)
    preserved = repo1.get_factura("owner-1", "inv-v1")
    assert preserved.total_bs == Decimal("21722.44")

    # Insertar una nueva factura CON ítems tras la migración no debe lanzar OperationalError de FK
    from app.schemas.factura import FacturaItemExtraido, TasaBcvRecord, TipoAlicuotaItem

    nueva = FacturaExtraida(
        rif_emisor="J-50395274-1",
        razon_social_emisor="HIPER NEWTONS",
        numero_factura="00100999",
        serial_maquina_fiscal="Z7C7039191",
        fecha_emision=date(2026, 12, 28),
        categoria_slug=RubroGasto.ALIMENTOS,
        items=[
            FacturaItemExtraido(
                descripcion="HUEVOS (E)",
                cantidad=Decimal("1.000"),
                precio_unitario_bs=Decimal("100.00"),
                subtotal_bs=Decimal("100.00"),
                tipo_alicuota=TipoAlicuotaItem.EXENTO,
            )
        ],
        monto_exento=Decimal("100.00"),
        total_bs=Decimal("100.00"),
        estado=EstadoFactura.CONFIRMADA,
    )
    created_post_mig = repo1.create_factura(
        owner_id="owner-1",
        factura=nueva,
        tasa_bcv=TasaBcvRecord(fecha_valor=date(2026, 12, 28), usd_bs=Decimal("949.222600")),
        storage_key="post.jpg",
        mime_type="image/jpeg",
        sha256="1234" * 16,
    )
    assert len(created_post_mig.items) == 1

    # Guardar staged_meta persiste en disco entre instancias distintas (simulando reinicio de servidor)
    repo1.save_staged_meta(
        token="tok-persistente-1",
        owner_id="owner-1",
        mime_type="image/jpeg",
        sha256="deadbeef" * 8,
    )
    repo2 = FactuVERepository(db_file)
    assert repo2.get_staged_meta("tok-persistente-1") == ("image/jpeg", "deadbeef" * 8)
