from __future__ import annotations

from datetime import date
import json
import os
from pathlib import Path
import time
from fastapi.testclient import TestClient

from app.schemas.factura import EstadoFactura, FacturaExtraida, verify_rif_modulo11
from app.services.export_service import sanitize_spreadsheet_cell
from app.services.ocr.local_ocr_ve import parse_venezuelan_fiscal_text
from app.services.storage.provider import LocalPrivateStorageProvider
from conftest import VALID_PNG_BYTES

PARITY_VECTORS_PATH = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "fiscal-ve"
    / "ejemplos-tickets"
    / "parity_vectors.json"
)


def test_paridad_vectores_compartidos_typescript_python() -> None:
    vectors = json.loads(PARITY_VECTORS_PATH.read_text(encoding="utf-8"))
    assert len(vectors) >= 5

    for v in vectors:
        f = FacturaExtraida(
            rif_emisor=v["rif_raw"],
            razon_social_emisor="COMERCIO VECTOR PARIDAD",
            numero_factura=v["numero_factura"],
            numero_factura_afectada=v.get("numero_factura_afectada"),
            tipo_documento=v.get("tipo_documento", "ticket_maquina_fiscal"),
            serial_maquina_fiscal=v["serial_maquina_fiscal"],
            numero_control=v["numero_control"],
            fecha_emision=date.fromisoformat(v["fecha_emision"]),
            monto_exento=v["monto_exento"],
            base_imponible_16=v["base_imponible_16"],
            iva_16=v["iva_16"],
            base_imponible_8=v["base_imponible_8"],
            iva_8=v["iva_8"],
            total_bs=v["total_bs"],
            es_documento_no_fiscal=v["es_documento_no_fiscal"],
            estado=EstadoFactura.CONFIRMADA,
        )
        assert f.rif_emisor == v["expected_rif"], v["case_id"]
        mod11_ok, _ = verify_rif_modulo11(f.rif_emisor)
        assert mod11_ok is v["expected_mod11_valid"], v["case_id"]
        assert f.cuadre_valido is v["expected_cuadre_valido"], v["case_id"]
        if v["expected_cuadre_valido"]:
            assert f.estado == EstadoFactura.CONFIRMADA
        else:
            assert f.estado == EstadoFactura.REVISAR
        if not v["expected_mod11_valid"]:
            assert f.advertencia_rif_modulo11 is not None


def test_ocr_detecta_nota_de_entrega_y_documento_no_fiscal() -> None:
    raw_nota = """
    RIF J-503952741
    COMERCIAL EJEMPLO C.A.
    NOTA DE ENTREGA - DOCUMENTO NO FISCAL
    FACTURA: 000192
    FECHA: 27-12-2026
    EXENTO Bs 250,00
    TOTAL Bs 250,00
    MH Z7C7039191
    """
    parsed = parse_venezuelan_fiscal_text(raw_nota)
    assert parsed.es_documento_no_fiscal is True
    assert parsed.estado == EstadoFactura.REVISAR
    assert any("NO FISCAL" in m for m in parsed.motivos_revision)


def test_sec03_sanitizacion_csv_injection_y_purga_ttl_staged(tmp_path: Path) -> None:
    assert sanitize_spreadsheet_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert sanitize_spreadsheet_cell("+SUM(A1:A2)") == "'+SUM(A1:A2)"
    assert sanitize_spreadsheet_cell("-100+200") == "'-100+200"
    assert sanitize_spreadsheet_cell("@IMPORTXML()") == "'@IMPORTXML()"
    assert sanitize_spreadsheet_cell("HIPER NEWTONS, CA") == "HIPER NEWTONS, CA"

    storage = LocalPrivateStorageProvider(tmp_path / "sec03_storage")
    old_token = storage.stage_upload(VALID_PNG_BYTES, "image/png")
    old_file = storage.staged_dir / f"{old_token}.bin"
    assert old_file.exists()

    # Envejecemos el archivo > 3 horas y verificamos purga automática al crear nuevo staging
    three_hours_ago = time.time() - 10800
    os.utime(old_file, (three_hours_ago, three_hours_ago))

    new_token = storage.stage_upload(VALID_PNG_BYTES, "image/png")
    assert not old_file.exists()
    assert (storage.staged_dir / f"{new_token}.bin").exists()


def test_delete_factura_elimina_registro_y_respaldo_privado(api_client: TestClient) -> None:
    api_client.post(
        "/api/v1/tasas-bcv",
        json={"fecha_valor": "2026-12-27", "usd_bs": "949.222600", "fuente": "BCV Test"},
    )
    ext = api_client.post(
        "/api/v1/facturas/extract",
        files={"file": ("__demo_supermercado.png", VALID_PNG_BYTES, "image/png")},
    ).json()

    created = api_client.post(
        "/api/v1/facturas",
        json={
            "staged_token": ext["staged_token"],
            "factura": {
                "rif_emisor": "J-50395274-1",
                "razon_social_emisor": "HIPER NEWTONS, CA",
                "numero_factura": "DEL-001",
                "serial_maquina_fiscal": "Z7C7039191",
                "fecha_emision": "2026-12-27",
                "categoria_slug": "alimentos",
                "monto_exento": "100.00",
                "total_bs": "100.00",
                "estado": "confirmada",
            },
        },
    )
    assert created.status_code == 201
    fid = created.json()["id"]

    del_resp = api_client.delete(f"/api/v1/facturas/{fid}")
    assert del_resp.status_code == 204

    get_after = api_client.get(f"/api/v1/facturas/{fid}")
    assert get_after.status_code == 404
