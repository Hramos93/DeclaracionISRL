from __future__ import annotations

import csv
from decimal import Decimal
import io
import zipfile
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.schemas.factura import (
    CalculoAriResponse,
    CierreIvaPeriodoResponse,
    FacturaGuardada,
    TipoDocumentoFiscal,
    quantize_money,
)
from app.services.storage.provider import ReceiptStorageProvider

LIBRO_COMPRAS_HEADERS = [
    "Fecha",
    "RIF",
    "Razón Social",
    "Tipo Doc / Fact. Afectada",
    "Nro. Documento",
    "Nro. Control / Serial MH",
    "Categoría",
    "Total (Bs.)",
    "Exento (Bs.)",
    "Base 16% (Bs.)",
    "IVA 16% (Bs.)",
    "Base 8% (Bs.)",
    "IVA 8% (Bs.)",
    "IVA Deducible Total (Bs.)",
    "IGTF 3% Info (Bs.)",
    "Tasa BCV (Bs./USD)",
    "Total USD (BCV)",
    "IVA Deducible USD (BCV)",
    "Archivo Respaldo",
]

FORMULA_TRIGGER_CHARS = ("=", "+", "-", "@", "\t", "\r")


def sanitize_spreadsheet_cell(value: str) -> str:
    """Previene CSV/Excel Formula Injection (SEC-03) escapando prefijos ejecutables."""
    if not value:
        return ""
    stripped = value.lstrip()
    if stripped.startswith(FORMULA_TRIGGER_CHARS) or value.startswith(("\t", "\r")):
        return f"'{value}"
    return value


def _doc_sign(f: FacturaGuardada) -> Decimal:
    return Decimal("-1") if f.tipo_documento == TipoDocumentoFiscal.NOTA_CREDITO else Decimal("1")


def _tipo_doc_label(f: FacturaGuardada) -> str:
    if f.tipo_documento == TipoDocumentoFiscal.NOTA_CREDITO:
        afec = f" (Afec: #{f.numero_factura_afectada})" if f.numero_factura_afectada else ""
        return f"Nota de Crédito{afec}"
    if f.tipo_documento == TipoDocumentoFiscal.FACTURA_DIGITAL:
        return "Factura Digital"
    if f.tipo_documento == TipoDocumentoFiscal.FORMA_LIBRE:
        return "Forma Libre"
    return "Ticket Fiscal"


def _factura_to_decimal_row(f: FacturaGuardada) -> list[str | Decimal]:
    sign = _doc_sign(f)
    control_o_serial = f.numero_control or f.serial_maquina_fiscal or ""
    return [
        f.fecha_emision.isoformat(),
        sanitize_spreadsheet_cell(f.rif_emisor),
        sanitize_spreadsheet_cell(f.razon_social_emisor),
        sanitize_spreadsheet_cell(_tipo_doc_label(f)),
        sanitize_spreadsheet_cell(f.numero_factura),
        sanitize_spreadsheet_cell(control_o_serial),
        f.categoria_slug.value,
        quantize_money(f.total_bs * sign),
        quantize_money(f.monto_exento * sign),
        quantize_money(f.base_imponible_16 * sign),
        quantize_money(f.iva_16 * sign),
        quantize_money(f.base_imponible_8 * sign),
        quantize_money(f.iva_8 * sign),
        quantize_money(f.iva_deducible_bs * sign),
        quantize_money(f.igtf_3_bs * sign),
        f.tasa_bcv_aplicada.quantize(Decimal("0.000001")),
        quantize_money(f.total_usd_bcv * sign),
        quantize_money(f.iva_deducible_usd_bcv * sign),
        sanitize_spreadsheet_cell(f.comprobante_storage_key),
    ]


def generate_libro_compras_csv(facturas: list[FacturaGuardada]) -> bytes:
    """Genera CSV formato Libro de Compras con precisión Decimal exacta y BOM UTF-8."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(LIBRO_COMPRAS_HEADERS)
    for f in sorted(facturas, key=lambda x: (x.fecha_emision, x.numero_factura)):
        row = _factura_to_decimal_row(f)
        writer.writerow([str(val) for val in row])
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def generate_libro_compras_xlsx(
    facturas: list[FacturaGuardada], anio: int, mes: int
) -> bytes:
    """Genera libro Excel (.xlsx) estilizado restando Notas de Crédito en la fila de totales."""
    wb = Workbook()
    ws = wb.active
    ws.title = f"Libro_Compras_{anio}_{mes:02d}"

    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    total_font = Font(bold=True)

    ws.append(LIBRO_COMPRAS_HEADERS)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    ordered = sorted(facturas, key=lambda x: (x.fecha_emision, x.numero_factura))
    for f in ordered:
        dec_row = _factura_to_decimal_row(f)
        # openpyxl soporta Decimal nativamente en celdas numéricas
        ws.append(dec_row)

    sum_fields = [
        quantize_money(sum((f.total_bs * _doc_sign(f) for f in ordered), Decimal("0.00"))),
        quantize_money(sum((f.monto_exento * _doc_sign(f) for f in ordered), Decimal("0.00"))),
        quantize_money(
            sum((f.base_imponible_16 * _doc_sign(f) for f in ordered), Decimal("0.00"))
        ),
        quantize_money(sum((f.iva_16 * _doc_sign(f) for f in ordered), Decimal("0.00"))),
        quantize_money(
            sum((f.base_imponible_8 * _doc_sign(f) for f in ordered), Decimal("0.00"))
        ),
        quantize_money(sum((f.iva_8 * _doc_sign(f) for f in ordered), Decimal("0.00"))),
        quantize_money(
            sum((f.iva_deducible_bs * _doc_sign(f) for f in ordered), Decimal("0.00"))
        ),
        quantize_money(sum((f.igtf_3_bs * _doc_sign(f) for f in ordered), Decimal("0.00"))),
    ]
    sum_usd_total = quantize_money(
        sum((f.total_usd_bcv * _doc_sign(f) for f in ordered), Decimal("0.00"))
    )
    sum_usd_iva = quantize_money(
        sum((f.iva_deducible_usd_bcv * _doc_sign(f) for f in ordered), Decimal("0.00"))
    )

    totals_row: list[str | Decimal] = (
        ["TOTALES NETOS MES", "", f"{len(ordered)} documentos confirmados", "", "", "", ""]
        + sum_fields
        + ["", sum_usd_total, sum_usd_iva, ""]
    )
    ws.append(totals_row)
    last_row_idx = ws.max_row
    for cell in ws[last_row_idx]:
        cell.font = total_font

    for col in ws.columns:
        max_len = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 38)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def generate_monthly_backup_zip(
    *,
    facturas: list[FacturaGuardada],
    storage: ReceiptStorageProvider,
    anio: int,
    mes: int,
) -> bytes:
    """Empaqueta CSV + Excel (.xlsx) del Libro de Compras + carpeta comprobantes/ en un ZIP."""
    csv_bytes = generate_libro_compras_csv(facturas)
    xlsx_bytes = generate_libro_compras_xlsx(facturas, anio, mes)

    out = io.BytesIO()
    with zipfile.ZipFile(out, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"Libro_Compras_{anio}_{mes:02d}.csv", csv_bytes)
        zf.writestr(f"Libro_Compras_{anio}_{mes:02d}.xlsx", xlsx_bytes)
        for f in facturas:
            try:
                raw_file = storage.read_receipt(f.comprobante_storage_key)
                zf.writestr(f"comprobantes/{f.comprobante_storage_key}", raw_file)
            except FileNotFoundError:
                continue
    return out.getvalue()


def generate_planilla_ari_xlsx(ari: CalculoAriResponse) -> bytes:
    """
    Genera la Planilla Oficial AR-I (Decreto 1.808 SENIAT) en Excel (.xlsx) lista para imprimir
    o enviar a Recursos Humanos / Nómina, con protección anti-Formula Injection.
    """
    wb = Workbook()
    ws = wb.active
    ws.title = f"Planilla_ARI_{ari.anio}"

    dark_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    accent_fill = PatternFill(start_color="059669", end_color="059669", fill_type="solid")
    section_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
    white_bold = Font(color="FFFFFF", bold=True, size=11)
    bold_font = Font(bold=True)

    ws.append(["FORMULARIO AR-I — DETERMINACIÓN DEL PORCENTAJE DE RETENCIÓN DE ISLR (DECRETO 1.808)", "", ""])
    ws[1][0].fill = dark_fill
    ws[1][0].font = white_bold
    ws.append(["Ejercicio Fiscal:", ari.anio, sanitize_spreadsheet_cell(ari.etiqueta_presentacion)])
    ws.append([])

    ws.append(["1. IDENTIFICACIÓN DEL TRABAJADOR CONTRIBUYENTE Y AGENTE DE RETENCIÓN", "", ""])
    ws[ws.max_row][0].fill = section_fill
    ws[ws.max_row][0].font = bold_font
    ws.append(["Apellidos y Nombres del Trabajador:", sanitize_spreadsheet_cell(ari.nombre_contribuyente), ""])
    ws.append(["RIF / Cédula del Trabajador:", sanitize_spreadsheet_cell(ari.rif_contribuyente), ""])
    ws.append([
        "Empresa / Agente de Retención:",
        sanitize_spreadsheet_cell(ari.empresa_agente_retencion or "POR COMPLETAR EN RRHH"),
        "",
    ])
    ws.append([
        "RIF Agente de Retención:",
        sanitize_spreadsheet_cell(ari.rif_agente_retencion or "J-00000000-0"),
        "",
    ])
    ws.append(["Valor Unidad Tributaria Vigente (Bs./UT):", ari.valor_ut_bs, "Bs."])
    ws.append([])

    ws.append(["2. ESTIMACIÓN DE REMUNERACIONES Y DESGRAVÁMENES DEL AÑO", "BOLÍVARES (Bs.)", "UNIDADES TRIB. (UT)"])
    ws[ws.max_row][0].fill = section_fill
    ws[ws.max_row][0].font = bold_font
    ws[ws.max_row][1].fill = section_fill
    ws[ws.max_row][1].font = bold_font
    ws[ws.max_row][2].fill = section_fill
    ws[ws.max_row][2].font = bold_font

    ws.append(["A. Total Remuneraciones Estimadas a Percibir en el Año", ari.remuneraciones_estimadas_bs, ari.remuneraciones_estimadas_ut])
    if ari.usar_desgravamen_detallado:
        ws.append(["   - Institutos Docentes / Educación (Art. 60.1)", ari.est_educacion_bs, ""])
        ws.append(["   - Primas de Seguros HCM (Art. 60.2)", ari.est_hcm_seguros_bs, ""])
        ws.append(["   - Servicios Médicos, Odontológicos y Hospitalización (Art. 60.3)", ari.est_servicios_medicos_bs, ""])
        ws.append(["   - Intereses o Alquiler de Vivienda Principal (Art. 60.4)", ari.est_vivienda_bs, ""])
        ws.append(["B. Total Desgravámenes Detallados Estimados", ari.desgravamen_estimado_bs, ari.desgravamen_estimado_ut])
    else:
        ws.append(["B. Desgravamen Único Aplicado (Art. 61 Ley de ISLR = 774 UT)", ari.desgravamen_estimado_bs, ari.desgravamen_estimado_ut])

    ws.append(["C. Enriquecimiento Neto Gravable Estimado (A - B)", "", ari.enriquecimiento_gravable_ut])
    ws[ws.max_row][0].font = bold_font
    ws[ws.max_row][2].font = bold_font
    ws.append([])

    ws.append(["3. DETERMINACIÓN DEL IMPUESTO Y REBAJAS (TARIFA N° 1 ART. 50)", "DETALLE", "VALOR"])
    ws[ws.max_row][0].fill = section_fill
    ws[ws.max_row][0].font = bold_font
    ws.append([f"D. Impuesto según Tarifa N° 1 ({ari.tramo_porcentaje}% - Sustraendo {ari.sustraendo_ut} UT)", "UT", ari.impuesto_segun_tarifa_ut])
    ws.append([f"E. Rebaja Personal (10 UT) + {ari.cargas_familiares} Carga(s) Familiar(es)", "UT", ari.rebaja_personal_y_cargas_ut])
    ws.append(["F. Impuestos Retenidos de Más en Años Anteriores", "UT", ari.rebaja_exceso_anos_ant_ut])
    ws.append(["G. Impuesto Estimado a Retener en el Ejercicio Fiscal", "Bs. / UT", f"{ari.impuesto_estimado_anual_bs} Bs. ({ari.impuesto_estimado_anual_ut} UT)"])
    ws[ws.max_row][0].font = bold_font

    if ari.es_variacion:
        ws.append([])
        ws.append(["4. DATOS DE VARIACIÓN EN CURSO DEL AÑO (ART. 7 DECRETO 1.808)", "BOLÍVARES (Bs.)", ""])
        ws[ws.max_row][0].fill = section_fill
        ws[ws.max_row][0].font = bold_font
        ws.append(["H1. Remuneraciones Percibidas hasta la Fecha", ari.remuneraciones_percibidas_hasta_fecha_bs, ""])
        ws.append(["H2. Impuesto ya Retenido hasta la Fecha", ari.impuesto_retenido_hasta_fecha_bs, ""])

    ws.append([])
    ws.append([
        "PORCENTAJE OFICIAL DE RETENCIÓN AR-I A APLICAR EN NÓMINA (%)",
        f"{ari.porcentaje_retencion_ari}%",
        f"Retención mensual ref.: Bs. {ari.retencion_mensual_estimada_bs}",
    ])
    res_row = ws.max_row
    for c_idx in range(1, 4):
        ws.cell(row=res_row, column=c_idx).fill = accent_fill
        ws.cell(row=res_row, column=c_idx).font = white_bold

    ws.append([])
    ws.append(["Respaldo Real Verificado en FactuVE (Facturas Art. 60 Confirmadas):", ari.termometro_facturas.facturas_reales_confirmadas_bs, "Bs."])
    ws.append([])
    ws.append(["Firma del Trabajador:", "_______________________________", "Recibido por Agente de Retención (RRHH): _______________________"])

    ws.column_dimensions["A"].width = 62
    ws.column_dimensions["B"].width = 28
    ws.column_dimensions["C"].width = 34

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def generate_cierre_iva_forma30_xlsx(
    cierre: CierreIvaPeriodoResponse,
    facturas: list[FacturaGuardada],
) -> bytes:
    """
    Genera archivo Excel (.xlsx) con 2 pestañas para Empresas (J/G):
    1. Resumen Pre-Liquidación Forma 30 IVA + Anticipo ISLR + Retenciones Decreto 1.808.
    2. Libro de Compras detallado del período (Mes completo o Quincena 1 / Quincena 2).
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumen_Forma30_Cierre"

    dark_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    section_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
    white_bold = Font(color="FFFFFF", bold=True)
    bold_font = Font(bold=True)

    ws.append(["HOJA DE CIERRE FISCAL EMPRESAS — PRE-LIQUIDACIÓN FORMA 30 IVA Y ANTICIPOS", ""])
    ws[1][0].fill = dark_fill
    ws[1][0].font = white_bold
    ws.append(["Contribuyente:", sanitize_spreadsheet_cell(f"{cierre.nombre_contribuyente} ({cierre.rif_contribuyente})")])
    ws.append(["Período Declarado:", sanitize_spreadsheet_cell(cierre.etiqueta_periodo)])
    ws.append([
        "Régimen:",
        "Sujeto Pasivo Especial (Quincenal)"
        if cierre.regimen_iva == "especial_quincenal"
        else "Contribuyente Ordinario (Mensual)",
    ])
    ws.append(["Comprobantes de Compra Confirmados en el Período:", cierre.cantidad_facturas_confirmadas])
    ws.append([])

    ws.append(["1. CONCILIACIÓN DE IVA DEL PERÍODO (BORRADOR FORMA 30)", "BOLÍVARES (Bs.)"])
    ws[ws.max_row][0].fill = section_fill
    ws[ws.max_row][0].font = bold_font
    ws[ws.max_row][1].fill = section_fill
    ws[ws.max_row][1].font = bold_font

    ws.append(["Compras No Gravadas / Exentas del Período", cierre.compras_exentas_bs])
    ws.append(["Base Imponible Compras del Período (16% + 8%)", cierre.compras_base_imponible_bs])
    ws.append(["(+) Débito Fiscal de Ventas del Período", cierre.debito_fiscal_ventas_bs])
    ws.append(["(-) Crédito Fiscal del Libro de Compras Confirmado", cierre.credito_fiscal_compras_bs])
    ws.append(["(-) Excedente de Crédito Fiscal del Período Anterior", cierre.excedente_periodo_ant_bs])
    ws.append(["(-) Retenciones de IVA Soportadas (75% / 100% Clientes Especiales)", cierre.retenciones_iva_recibidas_bs])
    ws.append(["(=) CUOTA DE IVA NETO A PAGAR EN FORMA 30", cierre.cuota_iva_a_pagar_bs])
    ws[ws.max_row][0].font = bold_font
    ws[ws.max_row][1].font = bold_font
    ws.append(["Excedente de Crédito Fiscal Trasladable al Próximo Período", cierre.excedente_credito_siguiente_bs])
    ws.append(["Excedente de Retenciones de IVA Trasladable al Próximo Período", cierre.excedente_retenciones_siguiente_bs])
    ws.append([])

    ws.append(["2. ANTICIPO DE ISLR Y RETENCIONES A PROVEEDORES (DECRETO 1.808)", "BOLÍVARES (Bs.)"])
    ws[ws.max_row][0].fill = section_fill
    ws[ws.max_row][0].font = bold_font
    ws.append(["Ingresos Brutos Declarados en el Período", cierre.ingresos_brutos_periodo_bs])
    ws.append([f"Anticipo de ISLR ({cierre.porcentaje_anticipo_islr}%)", cierre.anticipo_islr_estimado_bs])
    ws.append(["Retenciones de ISLR Practicadas a Proveedores a Enterar (Decreto 1.808)", cierre.retenciones_islr_terceros_bs])
    ws.append(["TOTAL FLUJO DE CAJA TRIBUTARIO ESTIMADO DEL PERÍODO", cierre.total_tesoreria_periodo_bs])
    ws[ws.max_row][0].font = bold_font
    ws[ws.max_row][1].font = bold_font

    ws.column_dimensions["A"].width = 64
    ws.column_dimensions["B"].width = 24

    # Pestaña 2: Libro de Compras Detallado del mismo corte (Mes o Quincena)
    ws2 = wb.create_sheet(title="Libro_Compras_Corte")
    ws2.append(LIBRO_COMPRAS_HEADERS)
    for cell in ws2[1]:
        cell.fill = dark_fill
        cell.font = white_bold
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for f in sorted(facturas, key=lambda x: (x.fecha_emision, x.numero_factura)):
        ws2.append(_factura_to_decimal_row(f))

    for col in ws2.columns:
        max_len = max(len(str(c.value or "")) for c in col)
        ws2.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 38)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
