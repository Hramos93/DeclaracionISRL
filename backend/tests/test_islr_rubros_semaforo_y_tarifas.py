from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.repository import FactuVERepository
from app.main import create_app
from app.schemas.factura import (
    EstadoFactura,
    FacturaExtraida,
    RubroGasto,
    TasaBcvRecord,
    TipoDocumentoFiscal,
)
from app.services.islr_service import TARIFA_1_TRAMOS, TARIFA_2_TRAMOS, _evaluate_tarifa
from app.services.ocr.extractor import HeuristicDemoExtractor
from app.services.storage.provider import LocalPrivateStorageProvider

MINIMAL_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDAT\x08\xd7c\xf8\xcf"
    b"\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_continuidad_matematica_tramos_tarifa1_y_tarifa2_seniat() -> None:
    # Verifica continuidad exacta en las fronteras de los 8 tramos de Tarifa N° 1 (Art. 50)
    fronteras_t1 = [
        (Decimal("1000"), Decimal("60.00")),
        (Decimal("1500"), Decimal("105.00")),
        (Decimal("2000"), Decimal("165.00")),
        (Decimal("2500"), Decimal("245.00")),
        (Decimal("3000"), Decimal("345.00")),
        (Decimal("4000"), Decimal("585.00")),
        (Decimal("6000"), Decimal("1165.00")),
    ]
    for ut_val, expected_tax_ut in fronteras_t1:
        _, _, tax_left = _evaluate_tarifa(ut_val, TARIFA_1_TRAMOS)
        _, _, tax_right = _evaluate_tarifa(ut_val + Decimal("0.0001"), TARIFA_1_TRAMOS)
        assert tax_left == expected_tax_ut
        assert abs(tax_right - expected_tax_ut) <= Decimal("0.01")

    # Verifica continuidad exacta en los 3 tramos de Tarifa N° 2 (Art. 52)
    _, _, t2_2000 = _evaluate_tarifa(Decimal("2000"), TARIFA_2_TRAMOS)
    _, _, t2_2000_next = _evaluate_tarifa(Decimal("2000.0001"), TARIFA_2_TRAMOS)
    assert t2_2000 == Decimal("300.00")
    assert abs(t2_2000_next - Decimal("300.00")) <= Decimal("0.01")

    _, _, t2_3000 = _evaluate_tarifa(Decimal("3000"), TARIFA_2_TRAMOS)
    _, _, t2_3000_next = _evaluate_tarifa(Decimal("3000.0001"), TARIFA_2_TRAMOS)
    assert t2_3000 == Decimal("520.00")
    assert abs(t2_3000_next - Decimal("520.00")) <= Decimal("0.01")


def test_persona_natural_semaforo_774ut_tarifa1_rebajas_y_arc(tmp_path: Path) -> None:
    storage = LocalPrivateStorageProvider(tmp_path / "st_islr_pn")
    repo = FactuVERepository(":memory:")
    repo.upsert_tasa_bcv(
        TasaBcvRecord(
            fecha_valor=date(2026, 6, 15),
            usd_bs=Decimal("900.000000"),
            fuente="BCV Oficial",
        )
    )
    app = create_app(
        settings=Settings(
            sqlite_path=tmp_path / "islr_pn.db",
            storage_local_dir=tmp_path / "st_islr_pn",
        ),
        repo=repo,
        storage=storage,
        extractor=HeuristicDemoExtractor(),
    )
    client = TestClient(app)

    # 1. Crear cajita Persona Natural (V)
    r_proj = client.post(
        "/api/v1/proyectos",
        json={
            "nombre_proyecto": "ISLR Personal 2026",
            "nombre_contribuyente": "Gabriela Alejandra Torres",
            "tipo_documento": "V",
            "cedula_contribuyente": "16234567",
            "nombre_responsable": "Gabriela Torres",
        },
    )
    assert r_proj.status_code == 201

    # 2. Cargar factura de Salud/HCM por 4.000,00 Bs. + IGTF 120,00 Bs. (Con UT=10 Bs -> 774 UT = 7.740 Bs)
    ext1 = client.post(
        "/api/v1/facturas/extract",
        files={"file": ("__demo_ticket_supermercado_mixto.png", MINIMAL_PNG, "image/png")},
    )
    fac_salud = FacturaExtraida(
        rif_emisor="J-30112233-4",
        razon_social_emisor="CLINICA SANTA SOFIA C.A.",
        numero_factura="0004501",
        numero_control="00-004501",
        tipo_documento=TipoDocumentoFiscal.FACTURA_DIGITAL,
        fecha_emision=date(2026, 6, 15),
        cliente_nombre="GABRIELA TORRES",
        cliente_documento="V16234567",
        categoria_slug=RubroGasto.SALUD_HCM,
        monto_exento=Decimal("4000.00"),
        total_bs=Decimal("4000.00"),
        igtf_3_bs=Decimal("120.00"),
        estado=EstadoFactura.CONFIRMADA,
    )
    assert (
        client.post(
            "/api/v1/facturas",
            json={
                "factura": fac_salud.model_dump(mode="json"),
                "staged_token": ext1.json()["staged_token"],
            },
        ).status_code
        == 201
    )

    # Configurar Ingresos = 30.000 Bs, ARC = 500 Bs, Cargas = 2, UT = 10.00 Bs
    sim1 = client.put(
        "/api/v1/islr/2026",
        json={
            "ingresos_brutos_bs": "30000.00",
            "retenciones_arc_bs": "500.00",
            "cargas_familiares": 2,
            "valor_ut_bs": "10.00",
            "incluir_iva_en_desgravamen": True,
        },
    )
    assert sim1.status_code == 200
    d1 = sim1.json()
    assert d1["tipo_contribuyente"] == "persona_natural"
    # 4.000 Bs < 7.740 Bs (774 UT) -> Semáforo recomienda Desgravamen Único 774 UT y excluye los 120 Bs de IGTF
    assert d1["semaforo_desgravamen"]["opcion_recomendada"] == "unico_774_ut"
    assert Decimal(d1["semaforo_desgravamen"]["desgravamen_aplicado_bs"]) == Decimal("7740.00")
    assert Decimal(d1["igtf_no_deducible_excluido_bs"]) == Decimal("120.00")

    # 3. Cargar segunda factura de Educación por 6.260,00 Bs. -> Detallado sube a 10.260,00 Bs (> 7.740 Bs!)
    ext2 = client.post(
        "/api/v1/facturas/extract",
        files={"file": ("__demo_factura_ropa_digital.png", MINIMAL_PNG, "image/png")},
    )
    fac_edu = fac_salud.model_copy(
        update={
            "numero_factura": "0008902",
            "razon_social_emisor": "COLEGIO SAN IGNACIO",
            "categoria_slug": RubroGasto.EDUCACION,
            "monto_exento": Decimal("6260.00"),
            "total_bs": Decimal("6260.00"),
            "igtf_3_bs": Decimal("0.00"),
        }
    )
    assert (
        client.post(
            "/api/v1/facturas",
            json={
                "factura": fac_edu.model_dump(mode="json"),
                "staged_token": ext2.json()["staged_token"],
            },
        ).status_code
        == 201
    )

    sim2 = client.get("/api/v1/islr/2026").json()
    assert sim2["semaforo_desgravamen"]["opcion_recomendada"] == "detallado_facturas"
    assert Decimal(sim2["semaforo_desgravamen"]["desgravamen_aplicado_bs"]) == Decimal("10260.00")
    # Renta gravable = 30.000 - 10.260 = 19.740 Bs = 1.974 UT (Tramo 3: 12% - 75 UT = 161,88 UT)
    # Rebajas = 10 UT personal + 20 UT (2 cargas) = 30 UT -> Impuesto = 131,88 UT = 1.318,80 Bs
    # Menos ARC 500,00 Bs -> Neto a pagar = 818,80 Bs
    assert Decimal(sim2["renta_neta_gravable_ut"]) == Decimal("1974.00")
    assert Decimal(sim2["impuesto_tarifa_ut"]) == Decimal("161.88")
    assert Decimal(sim2["rebaja_personal_y_cargas_ut"]) == Decimal("30.00")
    assert Decimal(sim2["impuesto_determinado_bs"]) == Decimal("1318.80")
    assert Decimal(sim2["islr_neto_a_pagar_bs"]) == Decimal("818.80")


def test_persona_juridica_tarifa2_deduce_gasto_sin_iva_ni_igtf(tmp_path: Path) -> None:
    storage = LocalPrivateStorageProvider(tmp_path / "st_islr_pj")
    repo = FactuVERepository(":memory:")
    repo.upsert_tasa_bcv(
        TasaBcvRecord(
            fecha_valor=date(2026, 9, 10),
            usd_bs=Decimal("920.000000"),
            fuente="BCV Oficial",
        )
    )
    app = create_app(
        settings=Settings(
            sqlite_path=tmp_path / "islr_pj.db",
            storage_local_dir=tmp_path / "st_islr_pj",
        ),
        repo=repo,
        storage=storage,
        extractor=HeuristicDemoExtractor(),
    )
    client = TestClient(app)

    # Crear cajita Persona Jurídica (J)
    r_pj = client.post(
        "/api/v1/proyectos",
        json={
            "nombre_proyecto": "Corporación Alfa ISLR 2026",
            "nombre_contribuyente": "CORPORACION ALFA C.A.",
            "tipo_documento": "J",
            "cedula_contribuyente": "40112233",
            "nombre_responsable": "Lic. Marta Gil",
        },
    )
    assert r_pj.status_code == 201
    rif_empresa = r_pj.json()["rif_fiscal"]

    # Guardar factura de gasto operativo: Base 16% = 20.000 Bs, IVA = 3.200 Bs, IGTF = 696 Bs
    ext = client.post(
        "/api/v1/facturas/extract",
        files={"file": ("__demo_factura_ropa_digital.png", MINIMAL_PNG, "image/png")},
    )
    fac_op = FacturaExtraida(
        rif_emisor="J-50395274-1",
        razon_social_emisor="PROVEEDOR INDUSTRIAL C.A.",
        numero_factura="0099100",
        numero_control="00-0099100",
        tipo_documento=TipoDocumentoFiscal.FACTURA_DIGITAL,
        fecha_emision=date(2026, 9, 10),
        cliente_nombre="CORPORACION ALFA C.A.",
        cliente_documento=rif_empresa,
        categoria_slug=RubroGasto.OPERATIVO_ACTIVIDAD,
        monto_exento=Decimal("0.00"),
        base_imponible_16=Decimal("20000.00"),
        iva_16=Decimal("3200.00"),
        total_bs=Decimal("23200.00"),
        igtf_3_bs=Decimal("696.00"),
        estado=EstadoFactura.CONFIRMADA,
    )
    assert (
        client.post(
            "/api/v1/facturas",
            json={
                "factura": fac_op.model_dump(mode="json"),
                "staged_token": ext.json()["staged_token"],
            },
        ).status_code
        == 201
    )

    # Ingresos empresa = 60.000 Bs, Retenciones recibidas = 1.000 Bs, UT = 10.00 Bs
    sim_pj = client.put(
        "/api/v1/islr/2026",
        json={
            "ingresos_brutos_bs": "60000.00",
            "retenciones_arc_bs": "1000.00",
            "cargas_familiares": 3,  # Debe ignorarse en Persona Jurídica
            "valor_ut_bs": "10.00",
            "incluir_iva_en_desgravamen": True,
        },
    ).json()

    assert sim_pj["tipo_contribuyente"] == "persona_juridica"
    assert sim_pj["semaforo_desgravamen"]["opcion_recomendada"] == "no_aplica_juridico"
    # Deduce SOLO la base (20.000,00 Bs), sin IVA (3.200) ni IGTF (696)!
    assert Decimal(sim_pj["costos_gastos_operativos_bs"]) == Decimal("20000.00")
    assert Decimal(sim_pj["renta_neta_gravable_bs"]) == Decimal("40000.00")
    assert Decimal(sim_pj["renta_neta_gravable_ut"]) == Decimal("4000.00")
    # Tarifa N° 2 tramo > 3.000 UT: 4.000 * 34% - 500 UT = 1.360 - 500 = 860 UT = 8.600,00 Bs
    assert Decimal(sim_pj["impuesto_determinado_ut"]) == Decimal("860.00")
    assert Decimal(sim_pj["impuesto_determinado_bs"]) == Decimal("8600.00")
    assert Decimal(sim_pj["islr_neto_a_pagar_bs"]) == Decimal("7600.00")
