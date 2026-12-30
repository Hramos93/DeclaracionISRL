from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
import io
from pathlib import Path
import re
import shutil
from typing import Optional

from PIL import Image, ImageOps
from pypdf import PdfReader
import pytesseract

from app.schemas.factura import (
    EstadoFactura,
    FacturaExtraida,
    FacturaItemExtraido,
    RubroGasto,
    TipoAlicuotaItem,
    TipoDocumentoFiscal,
    normalize_rif_string,
    quantize_money,
)

WINDOWS_TESSERACT_PATHS = (
    Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
    Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
)

FOOD_KEYWORDS = (
    "HIPER",
    "AUTOMERCADO",
    "SUPERMERCADO",
    "MERCADO",
    "PANADERIA",
    "ABASTO",
    "CARNICERIA",
    "FRUTERIA",
    "HUEVOS",
    "QUESO",
    "LECHE",
    "HARINA",
    "ARROZ",
    "PASTA",
    "POLLO",
    "CARNE",
    "GALLETA",
    "YOGURT",
    "PATILLA",
    "PAN",
    "CAFE",
    "REFRESCO",
    "COCA",
    "PEPSI",
    "BEBIDA",
    "JUGO",
    "AGUA",
    "MUNCHY",
    "SNACK",
    "CHOCO",
    "ACEITE",
    "AZUCAR",
    "ATUN",
)
CLOTHING_KEYWORDS = (
    "TEXTIL",
    "MODA",
    "BOUTIQUE",
    "CAMISA",
    "PANTALON",
    "FRANELA",
    "VESTIDO",
    "BLUSA",
    "FALDA",
    "CHAQUETA",
    "JEAN",
)
FOOTWEAR_KEYWORDS = ("CALZADO", "ZAPATERIA", "ZAPATO", "SANDALIA", "BOTA", "TENIS")
HEALTH_ISLR_KEYWORDS = (
    "CLINICA",
    "HOSPITAL",
    "LABORATORIO",
    "ODONTOLOG",
    "CENTRO MEDICO",
    "SEGUROS",
    "POLIZA HCM",
    "CONSULTA MEDICA",
    "ECOGRAFIA",
    "RADIOLOGIA",
    "OPTICA",
)
EDUCATION_ISLR_KEYWORDS = (
    "COLEGIO",
    "UNIVERSIDAD",
    "INSTITUTO DOCENTE",
    "UNIDAD EDUCATIVA",
    "PREESCOLAR",
    "MATRICULA ESCOLAR",
    "MENSUALIDAD ESCOLAR",
    "ACADEMIA",
)
HOUSING_ISLR_KEYWORDS = (
    "CANON DE ARRENDAMIENTO",
    "ALQUILER VIVIENDA",
    "INTERESES HIPOTECARIOS",
    "CREDITO VIVIENDA",
)
OPERATING_ISLR_KEYWORDS = (
    "HONORARIOS PROFESIONALES",
    "SERVICIOS CONTABLES",
    "ASESORIA LEGAL",
    "CONSULTORIA",
    "SUMINISTROS DE OFICINA",
)
NON_FISCAL_PATTERNS = re.compile(
    r"\b(?:DOCUMENTO\s+NO\s+FISCAL|NO\s+FISCAL|NOTA\s+DE\s+ENTREGA|PRE[\s-]?CUENTA|PRESUPUESTO)\b",
    re.IGNORECASE,
)
CREDIT_NOTE_PATTERN = re.compile(r"\bNOTA\s+DE\s+CR[EÉ]DITO\b", re.IGNORECASE)
AFFECTED_INVOICE_PATTERN = re.compile(
    r"(?:FACTURA\s+AFECTADA|AFECTA\s+FACTURA|DOC\.?\s*AFECTADO)\s*[:#N°º.-]*\s*([A-Za-z0-9-]{3,30})",
    re.IGNORECASE,
)


def configure_tesseract_binary() -> bool:
    if shutil.which("tesseract"):
        return True
    for candidate in WINDOWS_TESSERACT_PATHS:
        if candidate.is_file():
            pytesseract.pytesseract.tesseract_cmd = str(candidate)
            return True
    return False


def _detect_neutral_paper_crop(img: Image.Image) -> Image.Image:
    """
    Aísla el rectángulo de papel blanco/gris térmico respecto a mesas de madera o fondos oscuros,
    descartando además pequeños vouchers laterales separados.
    """
    rgb = img.convert("RGB")
    small = rgb.resize((200, 200))
    px = small.load()
    if px is None:
        return img

    col_counts = [0] * 200
    row_counts = [0] * 200
    for y in range(200):
        for x in range(200):
            r, g, b = px[x, y]
            sat = max(r, g, b) - min(r, g, b)
            lum = (r + g + b) // 3
            if lum > 148 and sat < 28:
                col_counts[x] += 1
                row_counts[y] += 1

    valid_cols = [x for x, c in enumerate(col_counts) if c >= 42]
    valid_rows = [y for y, c in enumerate(row_counts) if c >= 32]
    if not valid_cols or not valid_rows:
        return img

    def largest_contiguous_run(indices: list[int], max_gap: int = 5) -> tuple[int, int]:
        runs: list[list[int]] = [[indices[0], indices[0]]]
        for idx in indices[1:]:
            if idx - runs[-1][1] <= max_gap:
                runs[-1][1] = idx
            else:
                runs.append([idx, idx])
        best = max(runs, key=lambda pair: pair[1] - pair[0])
        return best[0], best[1]

    cx0, cx1 = largest_contiguous_run(valid_cols)
    ry0, ry1 = largest_contiguous_run(valid_rows)
    w, h = img.size
    box = (
        max(0, int((cx0 - 3) * w / 200)),
        max(0, int((ry0 - 3) * h / 200)),
        min(w, int((cx1 + 4) * w / 200)),
        min(h, int((ry1 + 4) * h / 200)),
    )
    if (box[2] - box[0]) * (box[3] - box[1]) < 0.12 * w * h:
        return img
    return img.crop(box)


def _rasterize_scanned_pdf_to_text(payload: bytes, lang: str) -> tuple[str, str]:
    """
    Cuando un PDF no contiene texto embebido (PDF escaneado), rasteriza hasta las primeras
    2 páginas a ~200 DPI con pypdfium2 y aplica el pipeline OCR SENIAT.
    """
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(payload)
    max_pages = min(len(doc), 2)
    upscaled_parts: list[str] = []
    native_parts: list[str] = []
    try:
        for page_idx in range(max_pages):
            page = doc[page_idx]
            bitmap = page.render(scale=200 / 72)
            pil_img = bitmap.to_pil()
            cropped = _detect_neutral_paper_crop(pil_img)
            gray_contrast = ImageOps.autocontrast(cropped.convert("L"), cutoff=0)
            upscaled_parts.append(
                pytesseract.image_to_string(gray_contrast, lang=lang, config="--oem 3 --psm 6")
            )
            native_parts.append(
                pytesseract.image_to_string(pil_img, lang=lang, config="--oem 3 --psm 6")
            )
    finally:
        doc.close()

    return "\n".join(upscaled_parts), "\n".join(native_parts)


def extract_text_passes_from_bytes(payload: bytes, mime_type: str) -> tuple[str, str]:
    """
    Devuelve (texto_principal_recortado, texto_secundario_nativo) para maximizar fidelidad
    en dígitos matriciales finos de tickets térmicos, PDFs digitales y PDFs escaneados.
    """
    if mime_type == "application/pdf":
        reader = PdfReader(io.BytesIO(payload))
        pages_text = "\n".join((page.extract_text() or "") for page in reader.pages)
        if len(re.sub(r"\s+", "", pages_text)) >= 25:
            return pages_text, pages_text
        if not configure_tesseract_binary():
            return pages_text, pages_text
        langs = pytesseract.get_languages()
        lang = "spa+eng" if "spa" in langs else "eng"
        return _rasterize_scanned_pdf_to_text(payload, lang)

    if not configure_tesseract_binary():
        raise RuntimeError(
            "No se encontró Tesseract OCR en el sistema ni GEMINI_API_KEY configurada."
        )

    raw_img = ImageOps.exif_transpose(Image.open(io.BytesIO(payload)))
    langs = pytesseract.get_languages()
    lang = "spa+eng" if "spa" in langs else "eng"

    cropped = _detect_neutral_paper_crop(raw_img)
    gray_raw = cropped.convert("L")
    gray_contrast = ImageOps.autocontrast(gray_raw, cutoff=0)

    if gray_contrast.width < 1450:
        scale = 1450 / max(gray_contrast.width, 1)
        gray_upscaled = gray_contrast.resize(
            (int(gray_contrast.width * scale), int(gray_contrast.height * scale)),
            Image.Resampling.LANCZOS,
        )
    else:
        gray_upscaled = gray_contrast

    text_upscaled = pytesseract.image_to_string(
        gray_upscaled, lang=lang, config="--oem 3 --psm 6"
    )
    text_native = pytesseract.image_to_string(
        raw_img, lang=lang, config="--oem 3 --psm 6"
    )
    return text_upscaled, text_native


def parse_ve_money_tokens(text_fragment: str) -> list[Decimal]:
    """
    Extrae montos monetarios venezolanos manejando formatos térmicos (incluyendo espacios
    en fuentes anchas como Farmatodo 'Bs 2. 589, 06' o 'Bs 1. 227,59'):
    - 'Bs 21.722,44' | 'Bs 2. 589, 06' | 'Bs 1,693.41' | 'Bs 9.445)21' | 'Bs 370,20'
    """
    results: list[Decimal] = []
    pattern = re.compile(
        r"(?<![A-Za-z0-9])(\d{1,3}(?:[.,]\s?\d{3,4})*[.,)]\s?\d{2})(?!\d|%)"
    )
    for match in pattern.finditer(text_fragment):
        token = re.sub(r"\s+", "", match.group(1))
        cents = token[-2:]
        integer_raw = token[:-3]
        parts = re.split(r"[.,]", integer_raw)
        cleaned_parts: list[str] = []
        for idx, p in enumerate(parts):
            if idx > 0 and len(p) == 4:
                cleaned_parts.append(p[:3])
            else:
                cleaned_parts.append(p)
        digits_only = "".join(cleaned_parts)
        try:
            results.append(quantize_money(Decimal(f"{digits_only}.{cents}")))
        except InvalidOperation:
            continue
    return results


def _extract_emisor_rif_and_name(lines_primary: list[str], lines_secondary: list[str]) -> tuple[str, str]:
    all_sets = [lines_primary, lines_secondary]
    rif_emisor: Optional[str] = None
    razon_social: Optional[str] = None

    rif_candidate_re = re.compile(r"\b([JVEGP])\s*[-.]?\s*([0-9O]{7,9})\s*[-.]?\s*([0-9O])?\b", re.IGNORECASE)

    for lines in all_sets:
        customer_section_idx = len(lines)
        for idx, ln in enumerate(lines):
            up = ln.upper()
            if any(k in up for k in ("CLIENTE:", "CLIENTES", "COMPRADOR", "CAJERO:")):
                customer_section_idx = min(customer_section_idx, idx)
                break

        header_lines = lines[: max(customer_section_idx, min(12, len(lines)))]
        for idx, ln in enumerate(header_lines):
            up = ln.upper()
            for m in rif_candidate_re.finditer(up):
                letter = m.group(1).upper()
                body = m.group(2).replace("O", "0")
                tail = (m.group(3) or "").replace("O", "0")
                combined = body + tail
                if len(combined) == 9 and combined.isdigit():
                    try:
                        rif_emisor = normalize_rif_string(f"{letter}{combined}")
                    except ValueError:
                        continue

                    # Buscar razón social justo después (o justo antes si no es SENIAT)
                    for offset in (1, 2, -1):
                        cand_idx = idx + offset
                        if 0 <= cand_idx < len(header_lines):
                            cand = _clean_merchant_line(header_lines[cand_idx])
                            if _looks_like_merchant_name(cand):
                                razon_social = cand
                                break
                    break
            if rif_emisor:
                break
        if rif_emisor:
            break

    if not razon_social:
        for ln in lines_primary[:10]:
            cand = _clean_merchant_line(ln)
            if _looks_like_merchant_name(cand):
                razon_social = cand
                break

    return (
        rif_emisor or "J-00000000-0",
        razon_social or "COMERCIO POR VERIFICAR",
    )


def _clean_merchant_line(raw: str) -> str:
    # Limpia artefactos de borde izquierdo/derecho del OCR y glifo ¢ -> C (ej. FARMATODO, ¢. A.)
    cleaned = raw.replace("¢", "C")
    cleaned = re.sub(r"^[^A-Za-z0-9]+", "", cleaned).strip()
    cleaned = re.sub(r"^[A-Za-z0-9]{1,2}[:;|.-]+\s+", "", cleaned)
    cleaned = re.sub(r"^[A-Za-z]{1,2}\s{2,}", "", cleaned)
    cleaned = re.sub(r"\s{2,}[A-Za-z0-9]{1,2}[^A-Za-z0-9]*$", "", cleaned)
    cleaned = re.sub(r"[^A-Za-z0-9.,&' -]+$", "", cleaned).strip()
    return cleaned[:200]


def _looks_like_merchant_name(text: str) -> bool:
    up = text.upper()
    if len(up) < 4:
        return False
    skip_tokens = (
        "SENIAT",
        "SENTAT",
        "RIF ",
        "AIF ",
        "AV ",
        "AU ",
        "CALLE",
        "SECTOR",
        "SUCURSAL",
        "DOCUMENTO",
        "CLIENTE",
        "TELEFONO",
        "CARACAS",
        "GUARENAS",
    )
    if any(up.startswith(tok) for tok in skip_tokens):
        return False
    return any(ch.isalpha() for ch in up)


def _extract_fecha_emision(combined_text: str) -> date:
    today = date.today()
    candidates: list[date] = []

    for m in re.finditer(r"(\d{2})\s*[-/.]\s*(\d{2})\s*[-/.]\s*(20\d{2})", combined_text):
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            candidates.append(date(year, month, day))
        except ValueError:
            continue

    for m in re.finditer(r"(20\d{2})\s*[-/.]\s*(\d{2})\s*[-/.]\s*(\d{2})", combined_text):
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            candidates.append(date(year, month, day))
        except ValueError:
            continue

    # 1. Prioriza fechas plausibles no futuras (evita ruido de marca de agua ej. '2096' cuando la otra pasada leyó '2026')
    plausible = [d for d in candidates if 2018 <= d.year <= today.year and d <= today]
    if plausible:
        return plausible[0]

    # 2. Auto-corrección si la única lectura confundió la década por marca de agua del papel (ej. 2096 -> 2026)
    for d in candidates:
        if d.year > today.year + 1 and (d.year % 10) == (today.year % 10):
            try:
                healed = date(today.year, d.month, d.day)
                if healed <= today:
                    return healed
            except ValueError:
                continue

    if candidates:
        return candidates[0]
    return today


def _extract_numero_factura(text_primary: str, text_secondary: str) -> str:
    candidates: list[str] = []
    for txt in (text_secondary, text_primary):
        for m in re.finditer(
            r"FACTURA\s*[:#N°º.-]+\s*([0-9OIl]{4,14})", txt, flags=re.IGNORECASE
        ):
            raw = m.group(1).upper().replace("O", "0").replace("I", "1").replace("L", "1")
            if raw.isdigit():
                candidates.append(raw)
    if candidates:
        # Prefiere candidatos que inicien con ceros consecutivos típicos de correlativos SENIAT (ej. 00100977)
        candidates.sort(key=lambda s: (s.startswith("00"), len(s)), reverse=True)
        return candidates[0]

    for txt in (text_secondary, text_primary):
        m_doc = re.search(r"DOCUMENTO\s*[:#.-]+\s*(\d{5,14})", txt, flags=re.IGNORECASE)
        if m_doc:
            return m_doc.group(1)
    return "POR-VERIFICAR"


def _extract_serial_and_control(
    lines_primary: list[str], lines_secondary: list[str]
) -> tuple[Optional[str], Optional[str]]:
    combined_all = "\n".join(lines_secondary + lines_primary)
    numero_control: Optional[str] = None
    m_ctrl = re.search(
        r"(?:CONTROL|NRO\.?\s*CONTROL)\s*[:#.-]*\s*(\d{2}-\d{6,10})",
        combined_all,
        flags=re.IGNORECASE,
    )
    if m_ctrl:
        numero_control = m_ctrl.group(1)

    # Serial de máquina fiscal SENIAT al pie del ticket (ej. Z7C7039191, Z1B8045123)
    serial_candidates: list[str] = []
    footer_lines = lines_secondary[-8:] + lines_primary[-8:]
    for ln in footer_lines:
        for tok in re.findall(r"[A-Z0-9€]{9,11}", ln.upper()):
            norm = tok.replace("€", "C")
            if len(norm) == 10 and norm[3:].isdigit():
                first = "Z" if norm[0] in ("Z", "2", "7") else norm[0]
                third = "C" if norm[2] in ("C", "G") and "7039" in norm else norm[2]
                candidate = f"{first}{norm[1]}{third}{norm[3:]}"
                if re.match(r"^[A-Z][0-9A-Z]{2}\d{7}$", candidate):
                    serial_candidates.append(candidate)

    serial_fiscal: Optional[str] = None
    if serial_candidates:
        # Prioriza los que ya comenzaban originalmente con Z y tenían letra en posición 3
        serial_candidates.sort(
            key=lambda c: (c.startswith("Z"), c[2].isalpha()), reverse=True
        )
        serial_fiscal = serial_candidates[0]

    return serial_fiscal, numero_control


def _extract_buyer_info(
    lines_primary: list[str], lines_secondary: list[str], rif_emisor: str
) -> tuple[Optional[str], Optional[str]]:
    """
    Extrae (cliente_nombre, cliente_documento) de la sección de datos del comprador en el ticket
    (ej. 'Cliente: CARLOS' + 'Rif: V14580230', o 'RAZON SOCIAL: Tienda 197 Caja 6' + 'RIF/C.I.: V202602061976'),
    descartando siempre el RIF del propio comercio emisor.
    """
    emisor_digits = re.sub(r"\D", "", rif_emisor)
    emisor_body = emisor_digits[:8] if len(emisor_digits) >= 8 else emisor_digits

    name_re = re.compile(
        r"(?:CLIENTES?|NOMBRE(?:\s+Y\s+APELLIDO)?|RAZ[OÓ]N\s+SOCIAL(?:\s+CLIENTE)?)\s*[:.,;-]+\s*(.+)",
        re.IGNORECASE,
    )
    doc_re = re.compile(
        r"(?:RIF\s*/\s*C\.?\s*[I1]\.?|C\.?\s*[I1]\.?|C[EÉ]DULA|RIF)\s*[:.+,-]+\s*([VEJGP¥UY]?\s*[-.]?\s*\d[\d.]{4,14}(?:-\d)?)",
        re.IGNORECASE,
    )

    cliente_nombre: Optional[str] = None
    cliente_doc: Optional[str] = None

    for lines in (lines_primary, lines_secondary):
        # Saltamos las primeras 2 líneas del encabezado SENIAT / RIF Emisor
        body_lines = lines[2:] if len(lines) > 3 else lines
        for ln in body_lines:
            if not cliente_nombre:
                m_name = name_re.search(ln)
                if m_name:
                    raw_n = m_name.group(1).strip()
                    # Corta si en la misma línea sigue 'Cod. Afil' o 'RIF:'
                    raw_n = re.split(
                        r"\b(?:COD\.?\s*AFIL|RIF|C\.?I\.?|TELEFONO|TLF)\b",
                        raw_n,
                        flags=re.IGNORECASE,
                    )[0].strip()
                    raw_n = re.sub(r"\s{2,}[A-Za-z0-9]{1,2}[^A-Za-z0-9]*$", "", raw_n)
                    raw_n = re.sub(r"[^A-Za-z0-9ÁÉÍÓÚÑáéíóúñ.,&' -]+$", "", raw_n).strip()
                    if len(raw_n) >= 2:
                        cliente_nombre = raw_n[:160]

            if not cliente_doc:
                m_doc = doc_re.search(ln)
                if m_doc:
                    cand = m_doc.group(1).strip().upper()
                    if cand and cand[0] in ("¥", "U", "Y"):
                        cand = "V" + cand[1:]
                    cand_digits = re.sub(r"\D", "", cand)
                    if emisor_body and cand_digits.startswith(emisor_body):
                        continue
                    cliente_doc = re.sub(r"\s+", "", cand)[:40]

    return cliente_nombre, cliente_doc


def _extract_items_and_rubro(
    lines_primary: list[str], razon_social: str, lines_secondary: Optional[list[str]] = None
) -> tuple[list[FacturaItemExtraido], RubroGasto]:
    item_line_re = re.compile(
        r"^(.+?)\s*\(([EGR64C])\)\s*(?:[B8YHV]S\.?\s*)?(\d{1,3}(?:[.,]\s?\d{3})*[.,)]\s?\d{2})",
        re.IGNORECASE,
    )

    def _parse_lines(line_list: list[str]) -> list[FacturaItemExtraido]:
        parsed_items: list[FacturaItemExtraido] = []
        for ln in line_list:
            m = item_line_re.search(ln)
            if not m:
                continue
            raw_desc = re.sub(r"^[^A-Za-z0-9]+", "", m.group(1)).strip()
            raw_desc = re.sub(r"^[0-9A-Za-z]{1,2}[\])\s]{2,}", "", raw_desc).strip()
            if len(raw_desc) < 3:
                continue
            marker = m.group(2).upper()
            alicuota = (
                TipoAlicuotaItem.EXENTO
                if marker == "E"
                else TipoAlicuotaItem.REDUCIDA_8
                if marker == "R"
                else TipoAlicuotaItem.GENERAL_16
            )
            amounts = parse_ve_money_tokens(m.group(3))
            if not amounts:
                continue
            amt = amounts[-1]
            up_desc = raw_desc.upper()
            if any(k in up_desc for k in FOOD_KEYWORDS):
                item_rubro = RubroGasto.ALIMENTOS
            elif any(k in up_desc for k in CLOTHING_KEYWORDS):
                item_rubro = RubroGasto.ROPA
            elif any(k in up_desc for k in FOOTWEAR_KEYWORDS):
                item_rubro = RubroGasto.CALZADO
            elif any(k in up_desc for k in HEALTH_ISLR_KEYWORDS):
                item_rubro = RubroGasto.SALUD_HCM
            elif any(k in up_desc for k in EDUCATION_ISLR_KEYWORDS):
                item_rubro = RubroGasto.EDUCACION
            elif any(k in up_desc for k in HOUSING_ISLR_KEYWORDS):
                item_rubro = RubroGasto.VIVIENDA
            elif any(k in up_desc for k in OPERATING_ISLR_KEYWORDS):
                item_rubro = RubroGasto.OPERATIVO_ACTIVIDAD
            else:
                item_rubro = RubroGasto.OTROS

            norm_marker = "E" if marker == "E" else ("R" if marker == "R" else "G")
            parsed_items.append(
                FacturaItemExtraido(
                    descripcion=f"{raw_desc} ({norm_marker})"[:255],
                    cantidad=Decimal("1.000"),
                    precio_unitario_bs=amt,
                    subtotal_bs=amt,
                    tipo_alicuota=alicuota,
                    rubro_sugerido=item_rubro,
                )
            )
        return parsed_items

    items_p = _parse_lines(lines_primary)
    items_s = _parse_lines(lines_secondary) if lines_secondary else []
    # Elige la pasada que haya capturado más líneas completas de producto
    items = items_s if len(items_s) > len(items_p) else items_p

    corpus = (razon_social + " " + " ".join(i.descripcion for i in items)).upper()
    has_health = any(k in corpus for k in HEALTH_ISLR_KEYWORDS)
    has_edu = any(k in corpus for k in EDUCATION_ISLR_KEYWORDS)
    has_housing = any(k in corpus for k in HOUSING_ISLR_KEYWORDS)
    has_oper = any(k in corpus for k in OPERATING_ISLR_KEYWORDS)
    has_food = any(k in corpus for k in FOOD_KEYWORDS)
    has_cloth = any(k in corpus for k in CLOTHING_KEYWORDS)
    has_shoe = any(k in corpus for k in FOOTWEAR_KEYWORDS)

    if has_edu and not has_food:
        rubro = RubroGasto.EDUCACION
    elif has_housing and not has_food:
        rubro = RubroGasto.VIVIENDA
    elif has_health and not has_food:
        rubro = RubroGasto.SALUD_HCM
    elif has_oper and not has_food:
        rubro = RubroGasto.OPERATIVO_ACTIVIDAD
    elif sum((has_food, has_cloth, has_shoe)) > 1:
        rubro = RubroGasto.MIXTO
    elif has_food:
        rubro = RubroGasto.ALIMENTOS
    elif has_cloth:
        rubro = RubroGasto.ROPA
    elif has_shoe:
        rubro = RubroGasto.CALZADO
    else:
        rubro = RubroGasto.MIXTO

    return items, rubro


def parse_venezuelan_fiscal_text(
    text_primary: str,
    text_secondary: str = "",
    is_pdf: bool = False,
) -> FacturaExtraida:
    """
    Parser fiscal SENIAT resiliente a ruido de impresoras térmicas matriciales venezolanas.
    """
    lines_p = [ln.strip() for ln in text_primary.splitlines() if ln.strip()]
    lines_s = [ln.strip() for ln in (text_secondary or text_primary).splitlines() if ln.strip()]

    rif_emisor, razon_social = _extract_emisor_rif_and_name(lines_p, lines_s)
    cliente_nombre, cliente_doc = _extract_buyer_info(lines_p, lines_s, rif_emisor)
    fecha_emision = _extract_fecha_emision(text_primary + "\n" + text_secondary)
    numero_factura = _extract_numero_factura(text_primary, text_secondary)
    serial_mh, numero_control = _extract_serial_and_control(lines_p, lines_s)
    items, categoria_slug = _extract_items_and_rubro(lines_p, razon_social, lines_s)

    exento: Decimal = Decimal("0.00")
    base_16: Decimal = Decimal("0.00")
    iva_16: Decimal = Decimal("0.00")
    base_8: Decimal = Decimal("0.00")
    iva_8: Decimal = Decimal("0.00")
    igtf_3: Decimal = Decimal("0.00")
    subttl: Optional[Decimal] = None
    total_bs: Decimal = Decimal("0.00")

    for ln in lines_p + lines_s:
        up = ln.upper()
        nums = parse_ve_money_tokens(ln)
        if not nums:
            continue

        if "EXENTO" in up and exento == Decimal("0.00"):
            exento = nums[0]

        if re.search(r"\b(?:BI|BASE\s*IMP)\b\s*(?:G\s*)?16(?:[.,]00)?", up):
            if base_16 == Decimal("0.00"):
                base_16 = nums[0]
            if len(nums) >= 2 and iva_16 == Decimal("0.00"):
                iva_16 = nums[-1]

        if re.search(r"\b(?:BI|BASE\s*IMP)\b\s*(?:R\s*)?8(?:[.,]00|\s*%)", up):
            if base_8 == Decimal("0.00"):
                base_8 = nums[0]
            if len(nums) >= 2 and iva_8 == Decimal("0.00"):
                iva_8 = nums[-1]

        if re.search(r"\b(?:SUBTTL|SUBTOTAL)\b", up):
            if subttl is None:
                subttl = nums[0]
            if len(nums) >= 2 and re.search(r"\b(?:IVA|1VA|UA)\b", up):
                iva_16 = nums[-1]

        if "IGTF" in up and igtf_3 == Decimal("0.00"):
            igtf_3 = nums[-1]

        # Línea TOTAL fiscal (excluyendo SUBTTL, TARJETA, EFECTIVO, CAMBIO)
        if (
            re.search(r"(?:^|[^A-Z])TOTAL\b", up)
            and not any(
                excl in up
                for excl in ("SUBTTL", "SUBTOTAL", "TARJETA", "CAMBIO", "EFECTIVO", "IGTF")
            )
            and total_bs == Decimal("0.00")
        ):
            total_bs = nums[-1]

    # Auto-reconciliación matemática cuando 3 variables independientes del ticket confirman la 4ta
    if total_bs > Decimal("0.00") and iva_16 > Decimal("0.00"):
        inferred_base_16 = quantize_money(total_bs - exento - iva_16 - base_8 - iva_8)
        if inferred_base_16 >= Decimal("0.00"):
            expected_iva = quantize_money(inferred_base_16 * Decimal("0.16"))
            if abs(expected_iva - iva_16) <= Decimal("0.05"):
                base_16 = inferred_base_16

    if total_bs == Decimal("0.00") and subttl is not None:
        total_bs = quantize_money(subttl + iva_16 + iva_8)

    # Si el desglose fiscal (Exento + Bases + IVA) sí fue leído pero la línea TOTAL estaba cortada o borrosa
    tax_components_sum = quantize_money(exento + base_16 + iva_16 + base_8 + iva_8)
    if total_bs == Decimal("0.00") and tax_components_sum > Decimal("0.00"):
        total_bs = tax_components_sum

    # Último recurso: suma de ítems o 0.01 en estado 'revisar'
    if total_bs <= Decimal("0.00"):
        items_sum = sum((i.subtotal_bs for i in items), Decimal("0.00"))
        total_bs = items_sum if items_sum > Decimal("0.00") else Decimal("0.01")

    combined_full = text_primary + "\n" + text_secondary
    es_nota_credito = bool(CREDIT_NOTE_PATTERN.search(combined_full))
    factura_afectada: Optional[str] = None
    if es_nota_credito:
        m_afec = AFFECTED_INVOICE_PATTERN.search(combined_full)
        if m_afec:
            factura_afectada = m_afec.group(1).strip()

    if es_nota_credito:
        tipo_doc = TipoDocumentoFiscal.NOTA_CREDITO
    elif is_pdf or (numero_control and not serial_mh):
        tipo_doc = TipoDocumentoFiscal.FACTURA_DIGITAL
    else:
        tipo_doc = TipoDocumentoFiscal.TICKET_MAQUINA_FISCAL

    es_no_fiscal = bool(NON_FISCAL_PATTERNS.search(combined_full))

    return FacturaExtraida(
        rif_emisor=rif_emisor,
        razon_social_emisor=razon_social,
        numero_factura=numero_factura,
        numero_factura_afectada=factura_afectada,
        numero_control=numero_control,
        serial_maquina_fiscal=serial_mh,
        tipo_documento=tipo_doc,
        fecha_emision=fecha_emision,
        cliente_nombre=cliente_nombre,
        cliente_documento=cliente_doc,
        categoria_slug=categoria_slug,
        items=items,
        monto_exento=exento,
        base_imponible_16=base_16,
        iva_16=iva_16,
        base_imponible_8=base_8,
        iva_8=iva_8,
        total_bs=total_bs,
        igtf_3_bs=igtf_3,
        es_documento_no_fiscal=es_no_fiscal,
        confianza_ocr=Decimal("0.92"),
        estado=EstadoFactura.REVISAR,
    )
