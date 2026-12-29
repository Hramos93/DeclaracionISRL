from __future__ import annotations

from datetime import date
from decimal import Decimal
import sqlite3
import pytest

from app.db.repository import FactuVERepository
from app.schemas.factura import EstadoFactura, FacturaExtraida, RubroGasto


def test_ticket_mixto_exento_general16_reducida8_e_igtf_separado() -> None:
    # Exento: 130.00 | Base 16%: 600.00 -> IVA 96.00 | Base 8%: 200.00 -> IVA 16.00
    # Total sin IGTF = 130 + 600 + 96 + 200 + 16 = 1042.00
    # IGTF 3% sobre pago en divisas = 31.26 (NO suma a IVA deducible)
    factura = FacturaExtraida(
        rif_emisor="J-00012345-6",
        razon_social_emisor="HIPERMERCADO MIXTO C.A.",
        numero_factura="00084521",
        serial_maquina_fiscal="Z1B8045123",
        fecha_emision=date(2026, 12, 15),
        categoria_slug=RubroGasto.MIXTO,
        monto_exento=Decimal("130.00"),
        base_imponible_16=Decimal("600.00"),
        iva_16=Decimal("96.00"),
        base_imponible_8=Decimal("200.00"),
        iva_8=Decimal("16.00"),
        total_bs=Decimal("1042.00"),
        base_igtf_bs=Decimal("1042.00"),
        igtf_3_bs=Decimal("31.26"),
        estado=EstadoFactura.CONFIRMADA,
    )
    assert factura.estado == EstadoFactura.CONFIRMADA
    assert factura.diferencia_cuadre_bs == Decimal("0.00")
    assert factura.iva_deducible_total_bs == Decimal("112.00")  # 96 + 16 (excluye IGTF 31.26)
    assert factura.motivos_revision == []


@pytest.mark.parametrize(
    ("total_impreso", "expected_estado"),
    [
        (Decimal("116.00"), EstadoFactura.CONFIRMADA),  # Diferencia 0.00
        (Decimal("116.04"), EstadoFactura.CONFIRMADA),  # Diferencia 0.04 <= 0.05 (redondeo permitido)
        (Decimal("116.05"), EstadoFactura.CONFIRMADA),  # Frontera exacta 0.05 <= 0.05
        (Decimal("115.95"), EstadoFactura.CONFIRMADA),  # Frontera inferior -0.05
        (Decimal("116.06"), EstadoFactura.REVISAR),     # 0.06 > 0.05 -> bloquea confirmada
        (Decimal("120.00"), EstadoFactura.REVISAR),     # Descuadre franco -> revisar
    ],
)
def test_frontera_redondeo_005_bs(total_impreso: Decimal, expected_estado: EstadoFactura) -> None:
    factura = FacturaExtraida(
        rif_emisor="J-30112233-4",
        razon_social_emisor="TIENDA CALZADO C.A.",
        numero_factura="9901",
        numero_control="00-001122",
        fecha_emision=date(2026, 12, 15),
        categoria_slug=RubroGasto.CALZADO,
        monto_exento=Decimal("0.00"),
        base_imponible_16=Decimal("100.00"),
        iva_16=Decimal("16.00"),
        total_bs=total_impreso,
        estado=EstadoFactura.CONFIRMADA,
    )
    assert factura.estado == expected_estado


def test_factura_sin_control_ni_serial_maquina_fiscal_queda_en_revisar() -> None:
    factura = FacturaExtraida(
        rif_emisor="J-30112233-4",
        razon_social_emisor="COMERCIO SIN CONTROL",
        numero_factura="1002",
        numero_control=None,
        serial_maquina_fiscal=None,
        fecha_emision=date(2026, 12, 15),
        monto_exento=Decimal("50.00"),
        total_bs=Decimal("50.00"),
        estado=EstadoFactura.CONFIRMADA,
    )
    assert factura.estado == EstadoFactura.REVISAR
    assert any("Control" in m for m in factura.motivos_revision)


def test_defensa_en_profundidad_sqlite_check_impide_confirmar_descuadre(
    memory_repo: FactuVERepository,
) -> None:
    conn = memory_repo._connect()
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            """
            INSERT INTO facturas (
                id, owner_id, categoria_id, rif_emisor, razon_social_emisor,
                numero_factura, serial_maquina_fiscal, tipo_documento, fecha_emision,
                monto_exento, base_imponible_16, iva_16, base_imponible_8, iva_8,
                iva_deducible_bs, total_bs, fecha_tasa_bcv, tasa_bcv_aplicada,
                comprobante_storage_key, comprobante_mime_type, comprobante_sha256, estado
            ) VALUES (
                'id-invalido-1', 'owner-1', 1, 'J-00012345-6', 'TEST SQL',
                'F-001', 'Z1B111', 'ticket_maquina_fiscal', '2026-12-15',
                100.00, 100.00, 16.00, 0.00, 0.00,
                16.00, 250.00, '2026-12-15', 65.25,
                '2026-12-15_J-00012345-6_F-001.png', 'image/png', 'abc', 'confirmada'
            )
            """
        )
