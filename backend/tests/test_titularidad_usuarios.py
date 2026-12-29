from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.repository import FactuVERepository
from app.main import create_app
from app.schemas.factura import (
    EstadoFactura,
    FacturaExtraida,
    RubroGasto,
    TasaBcvRecord,
    TipoDocumentoFiscal,
)
from app.services.identity_matcher import (
    compute_personal_rif,
    evaluate_buyer_ownership,
)
from app.services.ocr.extractor import HeuristicDemoExtractor
from app.services.ocr.local_ocr_ve import _extract_buyer_info
from app.services.storage.provider import LocalPrivateStorageProvider


def test_equivalencia_cedula_rif_modulo11_y_nombre_parcial_con_tolerancia_ocr() -> None:
    cedula_base, rif_calculado = compute_personal_rif("V", "15.420.810")
    assert cedula_base == "15420810"
    assert rif_calculado.startswith("V-15420810-")

    # 1. Ticket térmico con solo primer nombre y Cédula sin dígito verificador -> VÁLIDO
    ok_simple = evaluate_buyer_ownership(
        user_nombre_completo="Carlos Andrés Mendoza",
        user_tipo_doc="V",
        user_cedula_base=cedula_base,
        ticket_cliente_doc="V15420810",
        ticket_cliente_nombre="CARLOS",
    )
    assert ok_simple.es_valido is True
    assert ok_simple.estado == "verificado"

    # 2. Ticket térmico con RIF completo Módulo 11 y error menor de OCR en una letra -> VÁLIDO
    ok_rif_ocr = evaluate_buyer_ownership(
        user_nombre_completo="Carlos Andrés Mendoza",
        user_tipo_doc="V",
        user_cedula_base=cedula_base,
        ticket_cliente_doc=rif_calculado,
        ticket_cliente_nombre="CARLDS MENDOZA",
    )
    assert ok_rif_ocr.es_valido is True

    # 3. Glifo OCR '¥' en vez de 'V' o cédula numérica pura -> VÁLIDO
    ok_glyph = evaluate_buyer_ownership(
        user_nombre_completo="Carlos Andrés Mendoza",
        user_tipo_doc="V",
        user_cedula_base=cedula_base,
        ticket_cliente_doc="¥15420810",
        ticket_cliente_nombre="CARLOS",
    )
    assert ok_glyph.es_valido is True


def test_rechazo_autopago_generico_consumidor_final_y_terceros() -> None:
    # 1. Autopago genérico ("Tienda 197 Caja 6" / código interno > 9 dígitos) -> RECHAZADO
    rechazo_autopago = evaluate_buyer_ownership(
        user_nombre_completo="Carlos Andrés Mendoza",
        user_tipo_doc="V",
        user_cedula_base="15420810",
        ticket_cliente_doc="V202602061976",
        ticket_cliente_nombre="Tienda 197 Caja 6",
    )
    assert rechazo_autopago.es_valido is False
    assert rechazo_autopago.estado == "rechazado"
    assert "consumidor genérico" in (rechazo_autopago.motivo or "").lower()

    # 2. Consumidor Final -> RECHAZADO
    rechazo_cf = evaluate_buyer_ownership(
        user_nombre_completo="Carlos Andrés Mendoza",
        user_tipo_doc="V",
        user_cedula_base="15420810",
        ticket_cliente_doc="V15420810",
        ticket_cliente_nombre="CONSUMIDOR FINAL",
    )
    assert rechazo_cf.es_valido is False

    # 3. Factura de otra persona (Cédula distinta) -> RECHAZADO
    rechazo_otra_cedula = evaluate_buyer_ownership(
        user_nombre_completo="Carlos Andrés Mendoza",
        user_tipo_doc="V",
        user_cedula_base="15420810",
        ticket_cliente_doc="V18999111",
        ticket_cliente_nombre="CARLOS MENDOZA",
    )
    assert rechazo_otra_cedula.es_valido is False
    assert "no coincide" in (rechazo_otra_cedula.motivo or "").lower()

    # 4. Cédula coincide pero el Nombre impreso pertenece a otra persona -> RECHAZADO
    rechazo_otro_nombre = evaluate_buyer_ownership(
        user_nombre_completo="Carlos Andrés Mendoza",
        user_tipo_doc="V",
        user_cedula_base="15420810",
        ticket_cliente_doc="V15420810",
        ticket_cliente_nombre="MARIA FERNANDA GOMEZ",
    )
    assert rechazo_otro_nombre.es_valido is False
    assert "nombre impreso" in (rechazo_otro_nombre.motivo or "").lower()


def test_ocr_parser_extrae_comprador_sin_confundir_rif_emisor() -> None:
    lines_supermercado = [
        "SENIAT",
        "RIF J-503952741",
        "HIPER NEWTONS, C.A",
        "Documento: 007109351",
        "Cliente: CARLOS",
        "Rif: V15420810 Cod. Afil.: 9999999999",
        "FACTURA: 00100977",
    ]
    nombre, doc = _extract_buyer_info(lines_supermercado, [], "J-50395274-1")
    assert nombre == "CARLOS"
    assert doc == "V15420810"

    lines_autopago = [
        "SENIAT",
        "RIF J-000202001",
        "FARMATODO, C.A.",
        "RIF/C. 1. + 0202602061976",
        "RAZON SOCIAL: Tienda 197 Caja 6",
        "FACTURA: 00153845",
    ]
    nombre_ap, doc_ap = _extract_buyer_info(lines_autopago, [], "J-00020200-1")
    assert nombre_ap == "Tienda 197 Caja 6"
    assert doc_ap is not None and "202602061976" in doc_ap


def test_api_usuarios_bloqueo_422_aislamiento_multi_perfil_y_descarte_staged(
    tmp_path: Path,
) -> None:
    repo = FactuVERepository(":memory:")
    repo.upsert_tasa_bcv(
        TasaBcvRecord(
            fecha_valor=date(2026, 12, 20),
            usd_bs=Decimal("940.000000"),
            fuente="BCV Oficial",
        )
    )
    storage = LocalPrivateStorageProvider(tmp_path / "storage_priv")
    app = create_app(
        settings=Settings(
            sqlite_path=tmp_path / "titularidad.db",
            storage_local_dir=tmp_path / "storage_priv",
        ),
        repo=repo,
        storage=storage,
        extractor=HeuristicDemoExtractor(),
    )
    client = TestClient(app)

    # 1. Crear Usuario A (Titular Principal)
    resp_u1 = client.post(
        "/api/v1/usuarios",
        json={
            "nombre_completo": "Carlos Andrés Mendoza",
            "tipo_documento": "V",
            "cedula": "15420810",
        },
    )
    assert resp_u1.status_code == 201
    u1 = resp_u1.json()
    assert u1["activo_en_sesion"] is True
    assert "httponly" in resp_u1.headers.get("set-cookie", "").lower()

    # 2. Extraer ticket temporal para obtener un staged_token real
    png_min = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDAT\x08\xd7c\xf8\xcf"
        b"\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    ext_resp = client.post(
        "/api/v1/facturas/extract",
        files={"file": ("ticket_prueba.png", png_min, "image/png")},
    )
    assert ext_resp.status_code == 200
    staged_token = ext_resp.json()["staged_token"]

    # 3. Intentar guardar factura emitida a OTRA persona o Autopago -> DEBE SER RECHAZADA (HTTP 422)
    bad_payload = FacturaExtraida(
        rif_emisor="J-00020200-1",
        razon_social_emisor="FARMATODO, C.A.",
        numero_factura="00153845",
        serial_maquina_fiscal="Z1F0020116",
        tipo_documento=TipoDocumentoFiscal.TICKET_MAQUINA_FISCAL,
        fecha_emision=date(2026, 12, 20),
        cliente_nombre="Tienda 197 Caja 6",
        cliente_documento="V202602061976",
        categoria_slug=RubroGasto.MIXTO,
        monto_exento=Decimal("0.00"),
        base_imponible_16=Decimal("100.00"),
        iva_16=Decimal("16.00"),
        total_bs=Decimal("116.00"),
        estado=EstadoFactura.CONFIRMADA,
    )
    rejected = client.post(
        "/api/v1/facturas",
        json={
            "factura": bad_payload.model_dump(mode="json"),
            "staged_token": staged_token,
        },
    )
    assert rejected.status_code == 422
    assert "consumidor genérico" in rejected.json()["detail"].lower()

    # 4. Descartar factura rechazada purga inmediatamente el archivo _staged
    del_staged = client.delete(f"/api/v1/facturas/staged/{staged_token}")
    assert del_staged.status_code == 204
    assert client.get(f"/api/v1/facturas/staged/{staged_token}").status_code == 404

    # 5. Guardar factura con Nombre y Cédula que SÍ coinciden con Carlos -> HTTP 201
    ext_ok = client.post(
        "/api/v1/facturas/extract",
        files={"file": ("__demo_ticket_supermercado_mixto.png", png_min, "image/png")},
    )
    assert ext_ok.status_code == 200
    assert ext_ok.json()["titularidad_valida"] is True
    token_ok = ext_ok.json()["staged_token"]

    valid_payload = bad_payload.model_copy(
        update={
            "numero_factura": "00100977",
            "cliente_nombre": "CARLOS",
            "cliente_documento": "V15420810",
        }
    )
    accepted = client.post(
        "/api/v1/facturas",
        json={
            "factura": valid_payload.model_dump(mode="json"),
            "staged_token": token_ok,
        },
    )
    assert accepted.status_code == 201
    assert accepted.json()["cliente_documento"] == "V15420810"

    # 6. Crear Usuario B protegido con PIN -> sus facturas y Dashboard están 100% aislados de Usuario A
    resp_u2 = client.post(
        "/api/v1/usuarios",
        json={
            "nombre_completo": "Elena Sofía Rivas",
            "tipo_documento": "V",
            "cedula": "19334556",
            "pin": "4829",
        },
    )
    assert resp_u2.status_code == 201
    u2 = resp_u2.json()
    assert u2["tiene_pin"] is True

    # En la sesión de Elena, la lista de facturas de Carlos NO aparece (aislamiento por owner_id)
    list_u2 = client.get("/api/v1/facturas")
    assert list_u2.status_code == 200
    assert len(list_u2.json()) == 0

    # Volver a activar Usuario A (sin PIN) -> ve su factura confirmada
    sw_u1 = client.post(f"/api/v1/usuarios/{u1['id']}/activar", json={})
    assert sw_u1.status_code == 200
    assert len(client.get("/api/v1/facturas").json()) == 1

    # Intentar cambiar a Elena sin PIN o con PIN erróneo -> HTTP 401
    bad_pin = client.post(f"/api/v1/usuarios/{u2['id']}/activar", json={"pin": "0000"})
    assert bad_pin.status_code == 401
    good_pin = client.post(f"/api/v1/usuarios/{u2['id']}/activar", json={"pin": "4829"})
    assert good_pin.status_code == 200
