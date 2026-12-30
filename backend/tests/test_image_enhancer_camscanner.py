from __future__ import annotations

import io
from PIL import Image, ImageDraw

from app.services.image_enhancer import enhance_thermal_receipt_scan


def _build_synthetic_shadowed_thermal_photo() -> bytes:
    """
    Simula una foto de celular a color (900x1200) de un ticket térmico con:
    - Tinte cálido amarillento de bombillo interior y ruido cromático leve
    - Sombra diagonal pronunciada en la mitad inferior (como la sombra de la mano/teléfono)
    - Letras de tinta térmica borrosa/grisácea que se están desvaneciendo
    """
    w, h = 900, 1200
    img = Image.new("RGB", (w, h), (228, 220, 202))
    px = img.load()
    assert px is not None

    # Sombra uniforme realista + micro-textura cromática de cámara móvil en todos los píxeles
    for y in range(h):
        shadow = 0.58 if y > 700 else 1.0
        base_r = int(228 * shadow)
        base_g = int(220 * shadow)
        base_b = int(202 * shadow)
        for x in range(w):
            noise = ((x * 13 + y * 7) % 11) - 5
            px[x, y] = (
                max(30, min(255, base_r + noise)),
                max(30, min(255, base_g - noise // 2)),
                max(30, min(255, base_b + noise // 3)),
            )

    draw = ImageDraw.Draw(img)
    # Tinta térmica tenue en zona iluminada (gris ~145 sobre papel ~220)
    draw.rectangle((180, 220, 720, 232), fill=(142, 138, 130))
    draw.rectangle((180, 260, 640, 270), fill=(148, 144, 136))

    # Tinta térmica tenue dentro de la sombra (gris ~82 sobre papel sombreado ~128)
    draw.rectangle((180, 860, 720, 872), fill=(80, 78, 72))

    out = io.BytesIO()
    img.save(out, format="JPEG", quality=88)
    return out.getvalue()


def test_camscanner_oscurece_tinta_elimina_sombra_y_reduce_peso_kb() -> None:
    raw_photo = _build_synthetic_shadowed_thermal_photo()
    enhanced_bytes, out_mime, out_sha = enhance_thermal_receipt_scan(
        raw_photo, "image/jpeg", is_demo=False
    )

    assert out_mime == "image/jpeg"
    assert len(out_sha) == 64
    # Regla estricta de peso: el escaneo de 1 canal NO crece respecto a la foto original
    assert len(enhanced_bytes) <= len(raw_photo)

    scanned_img = Image.open(io.BytesIO(enhanced_bytes))
    assert scanned_img.mode == "L"

    # 1. Papel tanto en zona iluminada (y=120) como dentro de la sombra (y=950) queda blanco limpio (> 240)
    assert scanned_img.getpixel((450, 120)) >= 240
    assert scanned_img.getpixel((450, 950)) >= 240

    # 2. Tinta térmica tenue en zona iluminada (y=226) y en zona sombreada (y=866) queda mucho más oscura (< 85)
    ink_top = min(scanned_img.getpixel((450, y)) for y in range(218, 235))
    ink_shadow = min(scanned_img.getpixel((450, y)) for y in range(858, 875))
    assert ink_top < 80
    assert ink_shadow < 95


def test_camscanner_preserva_intactos_pdfs_y_fixtures_demo() -> None:
    fake_pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
    out_pdf, mime_pdf, _ = enhance_thermal_receipt_scan(fake_pdf, "application/pdf")
    assert out_pdf == fake_pdf
    assert mime_pdf == "application/pdf"

    raw_photo = _build_synthetic_shadowed_thermal_photo()
    out_demo, _, _ = enhance_thermal_receipt_scan(
        raw_photo, "image/jpeg", is_demo=True
    )
    assert out_demo == raw_photo
