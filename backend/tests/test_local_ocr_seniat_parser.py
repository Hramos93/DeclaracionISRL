from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.schemas.factura import RubroGasto, TipoDocumentoFiscal
from app.services.ocr.local_ocr_ve import parse_venezuelan_fiscal_text

HIPER_NEWTONS_RAW_OCR = """
SENTAT
RIF J-503952741
HIPER NEWTONS, C.A
AV PAEZ CON CALLE B QTA MARIBEL
Documento: 007109351
Cliente: CLIENTE EJEMPLO
Rif: V11111111 Cod. Afil.: 9999999999
Telefono: 04120000000
FACTURA
FACTURA: 00100977
FECHA: 27-12-2026 HORA: 12:03
GALLETA CALEDONIA MARIA PREMIUM 252GR (G) Bs 3.075,48
MEDIO CARTON DE HUEVOS (E) Bs 5.106,80
PALITOS CHOCO MOSTRADOR DANIBISK 30GR (G) Bs 370,20
PATILLA KG (E) Bs 1.352,64
QUESO MERIDENO (E) Bs 2.985,77
RUPLI PAPAS C/N SABOR A QUESO 130G (6) Bs 2.524,93
SABROSEADOR IBERIA 180GR (G) Bs 2.411,02
YOGURT YOLO DURAZNO 150GR (G) Bs 2.202,19
SUBTTL Bs 20.029,03
EXENTO Bs 9.445)21
BI G16,00% Bs 10.5839,82 IVA G16,00% Bs 1.693,41
SUBTTL Bs 20.029,03 UA Bs 1,693.41
TARJETA DEBITO Bs 21.722,45
CAMBIO Bs 0,01
TOTAL Bs 21.722,44
MH Z7C7039191
"""


def test_parser_ticket_real_hiper_newtons_ignora_rif_cliente_y_tarjeta_debito() -> None:
    factura = parse_venezuelan_fiscal_text(HIPER_NEWTONS_RAW_OCR)

    # 1. Toma RIF del comercio (J-50395274-1) y NO el del cliente (V20211842)
    assert factura.rif_emisor == "J-50395274-1"
    assert "HIPER NEWTONS" in factura.razon_social_emisor
    assert factura.numero_factura == "00100977"
    assert factura.serial_maquina_fiscal == "Z7C7039191"
    assert factura.tipo_documento == TipoDocumentoFiscal.TICKET_MAQUINA_FISCAL
    assert factura.fecha_emision == date(2026, 12, 27)
    assert factura.categoria_slug == RubroGasto.ALIMENTOS

    # 2. Montos exactos con decimales venezolanos y auto-reconciliación sin tomar TARJETA DEBITO
    assert factura.monto_exento == Decimal("9445.21")
    assert factura.base_imponible_16 == Decimal("10583.82")
    assert factura.iva_16 == Decimal("1693.41")
    assert factura.base_imponible_8 == Decimal("0.00")
    assert factura.iva_8 == Decimal("0.00")
    assert factura.total_bs == Decimal("21722.44")
    assert factura.diferencia_cuadre_bs == Decimal("0.00")
    assert factura.motivos_revision == []


FARMATODO_RAW_OCR_PASS1 = """
SENIAT
RIF J-000202001
FARMATODO, ¢. A.
RIF/C. I. : V00000000
FACTURA: 00153845
FECHA: 29-12-2096 HORA: 11:58
111194774 SN MUNCHY TOCINETIKAS 40GR (G) Bs 974,14
111957960 Refresco Coca Cola Original (G) Bs 1. 227,59
115005451 BOLSA DE CLIENTE (4) Bs 30,22
BI G16,00% Bs 2.231,95 IVA G16, 00% Bs 357,11
Tarj. Debito Bs 2.589,06
TOTAL Bs 2. 589, 06
Z1F0020116
"""

FARMATODO_RAW_OCR_PASS2 = """
SENIAT
RIF J-000202001
FARMATODO, C. A.
FACTURA: 00153845
FECHA: 29-12-2026 HORA: 11:58
Z1F0020116
"""


def test_parser_farmatodo_montos_con_espacios_y_marca_de_agua_en_fecha() -> None:
    factura = parse_venezuelan_fiscal_text(FARMATODO_RAW_OCR_PASS1, FARMATODO_RAW_OCR_PASS2)

    assert factura.rif_emisor == "J-00020200-1"
    assert factura.razon_social_emisor == "FARMATODO, C. A."
    assert factura.numero_factura == "00153845"
    assert factura.serial_maquina_fiscal == "Z1F0020116"
    # Elige 2026-12-29 en vez del ruido 2096-12-29 de la marca de agua del papel Farmatodo
    assert factura.fecha_emision == date(2026, 12, 29)

    # Captura los 3 productos incluyendo el Refresco (Bs 1. 227,59) y el TOTAL con espacios (Bs 2. 589, 06)
    assert len(factura.items) == 3
    assert any("Coca Cola" in it.descripcion and it.subtotal_bs == Decimal("1227.59") for it in factura.items)
    assert factura.base_imponible_16 == Decimal("2231.95")
    assert factura.iva_16 == Decimal("357.11")
    assert factura.total_bs == Decimal("2589.06")
    assert factura.diferencia_cuadre_bs == Decimal("0.00")
    assert factura.motivos_revision == []
