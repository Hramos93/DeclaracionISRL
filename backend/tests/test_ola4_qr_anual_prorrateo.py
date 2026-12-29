from __future__ import annotations

from decimal import Decimal
import json
import pytest
from fastapi.testclient import TestClient

from app.services.ocr.qr_seniat_service import parse_seniat_qr_to_factura
from conftest import VALID_PNG_BYTES


def test_qr_seniat_soporta_json_url_https_y_pipe_y_bloquea_http_inseguro() -> None:
    # 1. Formato JSON de imprenta digital
    qr_json = json.dumps(
        {
            "rif": "J503952741",
            "razon_social": "HIPER NEWTONS DIGITAL CA",
            "factura": "00204510",
            "control": "00-00984512",
            "fecha": "2026-12-28",
            "categoria": "alimentos",
            "exento": "3200.00",
            "base16": "5000.00",
            "iva16": "800.00",
            "total": "9000.00",
            "url": "https://imprenta.seniat.gob.ve/v/00204510",
        }
    )
    f_json = parse_seniat_qr_to_factura(qr_json)
    assert f_json.rif_emisor == "J-50395274-1"
    assert f_json.total_bs == Decimal("9000.00")
    assert f_json.diferencia_cuadre_bs == Decimal("0.00")
    assert f_json.qr_fiscal is not None
    assert f_json.qr_fiscal.url_verificacion == "https://imprenta.seniat.gob.ve/v/00204510"

    # 2. Formato URL HTTPS con query params
    qr_url = (
        "https://imprenta.seniat.gob.ve/verificar?rif=J-31245890-1&nombre=MODA+CARACAS"
        "&fac=0012940&ctrl=00-00891234&fecha=2026-12-28&exento=0&bi16=1000.00&iva16=160.00&total=1160.00"
    )
    f_url = parse_seniat_qr_to_factura(qr_url)
    assert f_url.rif_emisor == "J-31245890-1"
    assert f_url.iva_16 == Decimal("160.00")
    assert f_url.cuadre_valido is True

    # 3. Formato Pipe '|'
    qr_pipe = "G200001100|ENTE PUBLICO|F-9901|00-001111|2026-12-28|100.00|200.00|32.00|332.00"
    f_pipe = parse_seniat_qr_to_factura(qr_pipe)
    assert f_pipe.rif_emisor == "G-20000110-0"
    assert f_pipe.total_bs == Decimal("332.00")

    # 4. Bloqueo de seguridad ante URL HTTP no cifrada
    with pytest.raises(ValueError):
        parse_seniat_qr_to_factura("http://sitio-inseguro.ve/qr?rif=J-50395274-1&fac=1")


def test_endpoint_parse_qr_prorrateo_items_mixtos_y_consolidado_anual(
    api_client: TestClient,
) -> None:
    api_client.post(
        "/api/v1/tasas-bcv",
        json={"fecha_valor": "2026-11-10", "usd_bs": "900.000000", "fuente": "BCV Nov"},
    )
    api_client.post(
        "/api/v1/tasas-bcv",
        json={"fecha_valor": "2026-12-28", "usd_bs": "950.000000", "fuente": "BCV Dic"},
    )

    # 1. Ingresar factura de Noviembre por endpoint /facturas/parse-qr
    qr_nov = (
        "J-50395274-1|HIPER NEWTONS QR|QR-1101|00-007711|2026-11-15|0.00|1000.00|160.00|1160.00"
    )
    r_qr = api_client.post("/api/v1/facturas/parse-qr", json={"qr_payload": qr_nov})
    assert r_qr.status_code == 200
    qr_prev = r_qr.json()
    assert qr_prev["motor_ocr_usado"] == "qr_seniat_digital"

    f_nov_body = qr_prev["factura"]
    f_nov_body["categoria_slug"] = "alimentos"
    f_nov_body["estado"] = "confirmada"
    r_save_nov = api_client.post(
        "/api/v1/facturas",
        json={"staged_token": qr_prev["staged_token"], "factura": f_nov_body},
    )
    assert r_save_nov.status_code == 201

    # 2. Ingresar factura MIXTA en Diciembre con 2 ítems: Alimentos (500 Bs -> 80 IVA) + Otros/Limpieza (250 Bs -> 40 IVA)
    ext_dic = api_client.post(
        "/api/v1/facturas/extract",
        files={"file": ("__demo_supermercado.png", VALID_PNG_BYTES, "image/png")},
    ).json()
    r_save_dic = api_client.post(
        "/api/v1/facturas",
        json={
            "staged_token": ext_dic["staged_token"],
            "factura": {
                "rif_emisor": "J-50395274-1",
                "razon_social_emisor": "HIPER NEWTONS MIXTO",
                "numero_factura": "MIX-1201",
                "serial_maquina_fiscal": "Z7C7039191",
                "fecha_emision": "2026-12-28",
                "categoria_slug": "mixto",
                "items": [
                    {
                        "descripcion": "QUESO AMARILLO (G)",
                        "cantidad": "1.000",
                        "precio_unitario_bs": "500.00",
                        "subtotal_bs": "500.00",
                        "tipo_alicuota": "G16",
                        "rubro_sugerido": "alimentos",
                    },
                    {
                        "descripcion": "DETERGENTE HOGAR (G)",
                        "cantidad": "1.000",
                        "precio_unitario_bs": "250.00",
                        "subtotal_bs": "250.00",
                        "tipo_alicuota": "G16",
                        "rubro_sugerido": "otros",
                    },
                ],
                "base_imponible_16": "750.00",
                "iva_16": "120.00",
                "total_bs": "870.00",
                "estado": "confirmada",
            },
        },
    )
    assert r_save_dic.status_code == 201

    # 3. Verificar prorrateo en Dashboard Diciembre: IVA total = 120.00, pero IVA rubros prioritarios = 80.00
    dash_dic = api_client.get("/api/v1/dashboard/2026/12").json()
    assert Decimal(dash_dic["iva_deducible_acumulado_bs"]) == Decimal("120.00")
    assert Decimal(dash_dic["iva_rubros_prioritarios_bs"]) == Decimal("80.00")

    # 4. Verificar Consolidado Anual 2026 (Noviembre 1160 + Diciembre 870 = 2030 Bs. | IVA 160 + 120 = 280 Bs.)
    anual = api_client.get("/api/v1/dashboard/2026/anual").json()
    assert anual["cantidad_confirmadas_anual"] == 2
    assert Decimal(anual["total_anual_bs"]) == Decimal("2030.00")
    assert Decimal(anual["iva_deducible_anual_bs"]) == Decimal("280.00")
    assert [m["mes"] for m in anual["por_mes"]] == [11, 12]
