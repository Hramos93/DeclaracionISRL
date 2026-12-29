from __future__ import annotations

from datetime import date
from decimal import Decimal
import io
import zipfile
from fastapi.testclient import TestClient

from conftest import VALID_PNG_BYTES


def test_flujo_completo_duplicados_tasa_bcv_fin_semana_y_exportacion_libro_compras(
    api_client: TestClient,
) -> None:
    # 1. Registrar tasa BCV de viernes 2026-12-18 -> compra en domingo 2026-12-20 toma esa tasa
    r_tasa = api_client.post(
        "/api/v1/tasas-bcv",
        json={"fecha_valor": "2026-12-18", "usd_bs": "65.500000", "fuente": "BCV Viernes"},
    )
    assert r_tasa.status_code == 201

    r_resuelta = api_client.get("/api/v1/tasas-bcv/2026-12-20")
    assert r_resuelta.status_code == 200
    assert Decimal(r_resuelta.json()["usd_bs"]) == Decimal("65.500000")

    # 2. Subir comprobante PNG real al endpoint /extract
    r_ext = api_client.post(
        "/api/v1/facturas/extract",
        files={"file": ("ticket_supermercado.png", VALID_PNG_BYTES, "image/png")},
    )
    assert r_ext.status_code == 200
    ext_data = r_ext.json()
    staged_token = ext_data["staged_token"]
    assert ext_data["mime_type"] == "image/png"
    assert ext_data["factura"]["estado"] == "revisar"

    # 3. Confirmar primera factura (Alimentos mixta: Exento 130 + Base16 600 + IVA16 96 = 826.00)
    payload_f1 = {
        "staged_token": staged_token,
        "factura": {
            "rif_emisor": "j000123456",
            "razon_social_emisor": "AUTOMERCADOS EJEMPLO C.A.",
            "numero_factura": "00084521",
            "serial_maquina_fiscal": "Z1B8045123",
            "tipo_documento": "ticket_maquina_fiscal",
            "fecha_emision": "2026-12-20",
            "categoria_slug": "alimentos",
            "monto_exento": "130.00",
            "base_imponible_16": "600.00",
            "iva_16": "96.00",
            "base_imponible_8": "0.00",
            "iva_8": "0.00",
            "total_bs": "826.00",
            "estado": "confirmada",
        },
    }
    r_create1 = api_client.post("/api/v1/facturas", json=payload_f1)
    assert r_create1.status_code == 201, r_create1.text
    saved1 = r_create1.json()
    assert saved1["rif_emisor"] == "J-00012345-6"
    assert saved1["estado"] == "confirmada"
    assert saved1["comprobante_storage_key"] == "2026-12-20_J-00012345-6_00084521.png"
    # 826.00 / 65.50 = 12.61 USD | 96.00 / 65.50 = 1.47 USD
    assert Decimal(saved1["total_usd_bcv"]) == Decimal("12.61")
    assert Decimal(saved1["iva_deducible_usd_bcv"]) == Decimal("1.47")

    # 4. Intentar guardar factura DUPLICADA (mismo rif_emisor + numero_factura) -> 409 Conflict
    r_ext_dup = api_client.post(
        "/api/v1/facturas/extract",
        files={"file": ("duplicada.png", VALID_PNG_BYTES, "image/png")},
    )
    dup_payload = {
        "staged_token": r_ext_dup.json()["staged_token"],
        "factura": payload_f1["factura"],
    }
    r_dup = api_client.post("/api/v1/facturas", json=dup_payload)
    assert r_dup.status_code == 409
    assert "duplicada" in r_dup.json()["detail"].lower()

    # 5. Guardar segunda factura (Ropa: Base16 1000 + IVA16 160 = 1160.00) de distinto RIF con mismo número
    r_ext2 = api_client.post(
        "/api/v1/facturas/extract",
        files={"file": ("ropa.png", VALID_PNG_BYTES, "image/png")},
    )
    payload_f2 = {
        "staged_token": r_ext2.json()["staged_token"],
        "factura": {
            "rif_emisor": "J-31245890-1",
            "razon_social_emisor": "MODA CARACAS C.A.",
            "numero_factura": "00084521",
            "numero_control": "00-001920",
            "tipo_documento": "factura_digital",
            "fecha_emision": "2026-12-20",
            "categoria_slug": "ropa",
            "monto_exento": "0.00",
            "base_imponible_16": "1000.00",
            "iva_16": "160.00",
            "total_bs": "1160.00",
            "estado": "confirmada",
        },
    }
    r_create2 = api_client.post("/api/v1/facturas", json=payload_f2)
    assert r_create2.status_code == 201

    # 6. Verificar Dashboard Mensual total y filtrado por categoría 'ropa'
    r_dash_all = api_client.get("/api/v1/dashboard/2026/12")
    assert r_dash_all.status_code == 200
    dash = r_dash_all.json()
    assert dash["cantidad_confirmadas"] == 2
    assert Decimal(dash["total_gastado_bs"]) == Decimal("1986.00")
    assert Decimal(dash["iva_deducible_acumulado_bs"]) == Decimal("256.00")  # 96 + 160

    r_dash_ropa = api_client.get("/api/v1/dashboard/2026/12?categoria=ropa")
    assert Decimal(r_dash_ropa.json()["iva_deducible_acumulado_bs"]) == Decimal("160.00")

    # 7. Verificar Exportación Libro de Compras (CSV, XLSX y ZIP con imágenes respaldadas)
    r_csv = api_client.get("/api/v1/export/2026/12?formato=csv")
    assert r_csv.status_code == 200
    csv_text = r_csv.content.decode("utf-8-sig")
    assert "J-00012345-6" in csv_text
    assert "J-31245890-1" in csv_text
    assert "2026-12-20_J-00012345-6_00084521.png" in csv_text

    r_xlsx = api_client.get("/api/v1/export/2026/12?formato=xlsx")
    assert r_xlsx.status_code == 200
    assert r_xlsx.content[:2] == b"PK"  # Magic header de contenedor OpenXML .xlsx

    r_zip = api_client.get("/api/v1/export/2026/12?formato=zip")
    assert r_zip.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r_zip.content), "r") as zf:
        names = set(zf.namelist())
        assert "Libro_Compras_2026_12.csv" in names
        assert "Libro_Compras_2026_12.xlsx" in names
        assert "comprobantes/2026-12-20_J-00012345-6_00084521.png" in names
        assert "comprobantes/2026-12-20_J-31245890-1_00084521.png" in names
