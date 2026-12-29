from __future__ import annotations

from datetime import date
from decimal import Decimal
import pytest
from pydantic import ValidationError

from app.core.security import FileSecurityError, build_safe_receipt_filename, inspect_magic_bytes
from app.schemas.factura import EstadoFactura, FacturaExtraida


@pytest.mark.parametrize(
    ("raw_rif", "expected"),
    [
        ("J-00012345-6", "J-00012345-6"),
        ("j123456789", "J-12345678-9"),
        ("  v 09876543 1 ", "V-09876543-1"),
        ("G200000010", "G-20000001-0"),
        ("E-81234567-2", "E-81234567-2"),
        ("P001122334", "P-00112233-4"),
    ],
)
def test_normalizacion_rif_tickets_termicos(raw_rif: str, expected: str) -> None:
    factura = FacturaExtraida(
        rif_emisor=raw_rif,
        razon_social_emisor="COMERCIO PRUEBA C.A.",
        numero_factura="0001",
        serial_maquina_fiscal="Z1B000111",
        fecha_emision=date(2026, 12, 15),
        monto_exento=Decimal("100.00"),
        total_bs=Decimal("100.00"),
        estado=EstadoFactura.CONFIRMADA,
    )
    assert factura.rif_emisor == expected
    assert factura.estado == EstadoFactura.CONFIRMADA


@pytest.mark.parametrize(
    "invalid_rif",
    [
        "X-12345678-9",  # Letra no permitida
        "J-1234567-9",   # Solo 7 dígitos centrales
        "J-123456789-0", # 9 dígitos centrales
        "1234567890",    # Sin letra inicial
        "",
    ],
)
def test_rechazo_rif_invalido(invalid_rif: str) -> None:
    with pytest.raises(ValidationError):
        FacturaExtraida(
            rif_emisor=invalid_rif,
            razon_social_emisor="COMERCIO INVALIDO",
            numero_factura="0001",
            serial_maquina_fiscal="Z1B000111",
            fecha_emision=date(2026, 12, 15),
            monto_exento=Decimal("100.00"),
            total_bs=Decimal("100.00"),
        )


def test_magic_bytes_acepta_pdf_jpeg_heic_iphone_y_bloquea_spoofing() -> None:
    pdf_mime, _ = inspect_magic_bytes(b"%PDF-1.7\ncontenido factura digital")
    assert pdf_mime == "application/pdf"

    jpg_mime, _ = inspect_magic_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF")
    assert jpg_mime == "image/jpeg"

    heic_mime, _ = inspect_magic_bytes(b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00")
    assert heic_mime == "image/heic"

    # Spoofing: script HTML disfrazado
    with pytest.raises(FileSecurityError):
        inspect_magic_bytes(b"<html><script>alert(1)</script></html>")

    # Exceso de tamaño
    with pytest.raises(FileSecurityError):
        inspect_magic_bytes(b"%PDF-" + b"0" * 200, max_bytes=100)


def test_nomenclatura_segura_bloquea_path_traversal() -> None:
    fname = build_safe_receipt_filename(
        fecha_emision=date(2026, 12, 15),
        rif_emisor="J-00012345-6",
        numero_factura="../../etc/passwd_0089",
        mime_type="image/jpeg",
    )
    assert fname == "2026-12-15_J-00012345-6_etcpasswd_0089.jpg"
    assert ".." not in fname and "/" not in fname
