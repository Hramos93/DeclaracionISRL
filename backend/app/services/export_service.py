from __future__ import annotations

import csv
from decimal import Decimal
import io
import zipfile
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.schemas.factura import FacturaGuardada, TipoDocumentoFiscal, quantize_money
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
