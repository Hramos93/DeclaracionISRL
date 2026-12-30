from __future__ import annotations

import hashlib
import io
from PIL import Image, ImageChops, ImageFilter, ImageOps

MAX_SCAN_DIMENSION_PX = 1650
MIN_ENHANCE_DIMENSION_PX = 96


def _safe_paper_crop_for_scan(img: Image.Image) -> Image.Image:
    """
    Recorta bordes sobrantes de mesa/fondo conservando un margen generoso y tolerando
    papel blanco bajo sombra (lum > 95, baja saturación cromática) para jamás cortar
    encabezados, totales ni seriales fiscales MH sombreados.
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
            if lum > 95 and sat < 30:
                col_counts[x] += 1
                row_counts[y] += 1

    valid_cols = [x for x, c in enumerate(col_counts) if c >= 40]
    valid_rows = [y for y, c in enumerate(row_counts) if c >= 30]
    if not valid_cols or not valid_rows:
        return img

    def largest_run(indices: list[int], max_gap: int = 7) -> tuple[int, int]:
        runs: list[list[int]] = [[indices[0], indices[0]]]
        for idx in indices[1:]:
            if idx - runs[-1][1] <= max_gap:
                runs[-1][1] = idx
            else:
                runs.append([idx, idx])
        best = max(runs, key=lambda pair: pair[1] - pair[0])
        return best[0], best[1]

    cx0, cx1 = largest_run(valid_cols)
    ry0, ry1 = largest_run(valid_rows)
    w, h = img.size
    box = (
        max(0, int((cx0 - 6) * w / 200)),
        max(0, int((ry0 - 6) * h / 200)),
        min(w, int((cx1 + 7) * w / 200)),
        min(h, int((ry1 + 7) * h / 200)),
    )
    if (box[2] - box[0]) * (box[3] - box[1]) < 0.18 * w * h:
        return img
    return img.crop(box)

# Curva S tipo CamScanner precalculada (256 niveles):
# - Diferencias <= 18 respecto al fondo iluminado local -> 255 (papel blanco puro, cero ruido/marcas de agua tenues)
# - Tinta térmica gris/desvanecida -> oscurecida progresivamente con gamma 1.45 hacia negro intenso (0..40)
THERMAL_INK_LUT: list[int] = [
    255
    if v <= 18
    else max(
        0,
        min(
            255,
            int(255.0 * ((1.0 - min(1.0, (v - 18) / 170.0)) ** 1.45)),
        ),
    )
    for v in range(256)
]


def enhance_thermal_receipt_scan(
    payload: bytes,
    mime_type: str,
    *,
    is_demo: bool = False,
) -> tuple[bytes, str, str]:
    """
    Aplica tratamiento tipo escáner documental (CamScanner) a fotografías de facturas térmicas:
    1. Corrige orientación EXIF (purgando además metadatos GPS sensibles al re-codificar) y enfoca el papel.
    2. Estima la iluminación local a escala 1/4 para eliminar sombras de manos/celular sin crear halos.
    3. Oscurece letras de tinta térmica borrosa sobre fondo blanco limpio con realce de bordes UnsharpMask.
    4. Guarda en JPEG progresivo de 1 solo canal (escala de grises) con presupuesto adaptativo de calidad
       para que la imagen guardada sea ligera y no crezca respecto a la foto original.

    Conserva intactos PDFs, imágenes sintéticas diminutas (< 96x96) y fixtures de demostración (__demo_*).
    Retorna (bytes_finales, mime_type_final, sha256_final).
    """
    orig_sha = hashlib.sha256(payload).hexdigest()
    if is_demo or mime_type == "application/pdf" or not mime_type.startswith("image/"):
        return payload, mime_type, orig_sha

    try:
        raw_img = ImageOps.exif_transpose(Image.open(io.BytesIO(payload)))
    except Exception:
        return payload, mime_type, orig_sha

    w0, h0 = raw_img.size
    if w0 < MIN_ENHANCE_DIMENSION_PX or h0 < MIN_ENHANCE_DIMENSION_PX:
        return payload, mime_type, orig_sha

    # 1. Recorte seguro del papel térmico (preserva zonas de papel bajo sombra)
    cropped = _safe_paper_crop_for_scan(raw_img)
    w, h = cropped.size
    max_side = max(w, h)
    if max_side > MAX_SCAN_DIMENSION_PX:
        scale = MAX_SCAN_DIMENSION_PX / max_side
        cropped = cropped.resize(
            (max(1, int(w * scale)), max(1, int(h * scale))),
            Image.Resampling.LANCZOS,
        )

    # 2. Conversión a 1 canal (elimina ruido cromático y reduce peso JPEG entre 35% y 55%)
    gray = cropped.convert("L")

    # 3. Mapa fino de iluminación local del papel (escala 1/4 sigue bordes de sombra sin halo oscuro)
    sw = max(24, gray.width // 4)
    sh = max(24, gray.height // 4)
    bg = (
        gray.resize((sw, sh), Image.Resampling.BILINEAR)
        .filter(ImageFilter.MaxFilter(7))
        .filter(ImageFilter.GaussianBlur(radius=2.2))
        .resize(gray.size, Image.Resampling.BICUBIC)
    )

    # 4. Sustracción local amplificada + curva S de tinta negra + nitidez de matriz térmica
    ink = ImageChops.subtract(bg, gray, scale=0.40)
    scanned = ink.point(THERMAL_INK_LUT).filter(
        ImageFilter.UnsharpMask(radius=1.0, percent=130, threshold=3)
    )

    # 5. Control estricto de peso: prueba calidades progresivas para no inflar el tamaño original
    orig_size = len(payload)
    best_bytes = b""
    for quality in (74, 66, 58, 50):
        out = io.BytesIO()
        scanned.save(
            out,
            format="JPEG",
            quality=quality,
            optimize=True,
            progressive=True,
        )
        best_bytes = out.getvalue()
        if len(best_bytes) <= orig_size:
            break

    final_sha = hashlib.sha256(best_bytes).hexdigest()
    return best_bytes, "image/jpeg", final_sha
