from __future__ import annotations

from datetime import date
from decimal import Decimal
import io
from pathlib import Path
from fastapi.testclient import TestClient
from openpyxl import load_workbook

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
from app.services.ocr.extractor import HeuristicDemoExtractor
from app.services.storage.provider import LocalPrivateStorageProvider

MINIMAL_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDAT\x08\xd7c\xf8\xcf"
    b"\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_empresa_especial_quincenal_forma30_anticipo_islr_y_export_xlsx(
    tmp_path: Path,
) -> None:
    storage = LocalPrivateStorageProvider(tmp_path / "st_emp_q")
    repo = FactuVERepository(":memory:")
    for d in (date(2026, 10, 10), date(2026, 10, 22)):
        repo.upsert_tasa_bcv(
            TasaBcvRecord(
                fecha_valor=d,
                usd_bs=Decimal("940.000000"),
                fuente="BCV Oficial",
            )
        )

    app = create_app(
        settings=Settings(
            sqlite_path=tmp_path / "emp_q.db",
            storage_local_dir=tmp_path / "st_emp_q",
        ),
        repo=repo,
        storage=storage,
        extractor=HeuristicDemoExtractor(),
    )
    client = TestClient(app)

    # 1. Crear cajita Persona Jurídica Sujeto Pasivo Especial (Quincenal)
    r_proj = client.post(
        "/api/v1/proyectos",
        json={
            "nombre_proyecto": "Distribuidora Orinoco SPE 2026",
            "nombre_contribuyente": "DISTRIBUIDORA ORINOCO C.A.",
            "tipo_documento": "J",
            "cedula_contribuyente": "40556677",
            "nombre_responsable": "Lic. Carlos Méndez",
            "regimen_iva": "especial_quincenal",
        },
    )
    assert r_proj.status_code == 201
    proj_data = r_proj.json()
    assert proj_data["regimen_iva"] == "especial_quincenal"
    rif_empresa = proj_data["rif_fiscal"]

    # 2. Guardar 2 facturas confirmadas en octubre 2026: día 10 (Q1) y día 22 (Q2)
    ext_q1 = client.post(
        "/api/v1/facturas/extract",
        files={"file": ("__demo_factura_ropa_digital.png", MINIMAL_PNG, "image/png")},
    )
    fac_q1 = FacturaExtraida(
        rif_emisor="J-30111222-3",
        razon_social_emisor="SUMINISTROS DEL CENTRO C.A.",
        numero_factura="001010",
        numero_control="00-001010",
        tipo_documento=TipoDocumentoFiscal.FACTURA_DIGITAL,
        fecha_emision=date(2026, 10, 10),
        cliente_nombre="DISTRIBUIDORA ORINOCO C.A.",
        cliente_documento=rif_empresa,
        categoria_slug=RubroGasto.OPERATIVO_ACTIVIDAD,
        monto_exento=Decimal("0.00"),
        base_imponible_16=Decimal("10000.00"),
        iva_16=Decimal("1600.00"),
        total_bs=Decimal("11600.00"),
        estado=EstadoFactura.CONFIRMADA,
    )
    assert (
        client.post(
            "/api/v1/facturas",
            json={
                "factura": fac_q1.model_dump(mode="json"),
                "staged_token": ext_q1.json()["staged_token"],
            },
        ).status_code
        == 201
    )

    ext_q2 = client.post(
        "/api/v1/facturas/extract",
        files={"file": ("__demo_factura_ropa_digital.png", MINIMAL_PNG, "image/png")},
    )
    fac_q2 = fac_q1.model_copy(
        update={
            "numero_factura": "002022",
            "numero_control": "00-002022",
            "fecha_emision": date(2026, 10, 22),
            "base_imponible_16": Decimal("20000.00"),
            "iva_16": Decimal("3200.00"),
            "total_bs": Decimal("23200.00"),
        }
    )
    assert (
        client.post(
            "/api/v1/facturas",
            json={
                "factura": fac_q2.model_dump(mode="json"),
                "staged_token": ext_q2.json()["staged_token"],
            },
        ).status_code
        == 201
    )

    # 3. Verificar filtro quincenal Q1 (días 1..15), Q2 (días 16..fin) y Mes Completo (0)
    list_q1 = client.get("/api/v1/facturas?anio=2026&mes=10&quincena=1").json()
    list_q2 = client.get("/api/v1/facturas?anio=2026&mes=10&quincena=2").json()
    list_all = client.get("/api/v1/facturas?anio=2026&mes=10&quincena=0").json()
    assert [f["numero_factura"] for f in list_q1] == ["001010"]
    assert [f["numero_factura"] for f in list_q2] == ["002022"]
    assert len(list_all) == 2

    dash_q1 = client.get("/api/v1/dashboard/2026/10?quincena=1").json()
    assert Decimal(dash_q1["iva_deducible_acumulado_bs"]) == Decimal("1600.00")

    # 4. Pre-liquidar Forma 30 IVA + Anticipo 1% ISLR + Retenciones 1.808 en Q1
    r_cierre = client.put(
        "/api/v1/cierre-iva/2026/10",
        json={
            "quincena": 1,
            "debito_fiscal_ventas_bs": "5000.00",
            "excedente_periodo_ant_bs": "400.00",
            "retenciones_iva_recibidas_bs": "1000.00",
            "ingresos_brutos_periodo_bs": "80000.00",
            "porcentaje_anticipo_islr": "1.00",
            "retenciones_islr_terceros_bs": "350.00",
        },
    )
    assert r_cierre.status_code == 200
    cierre = r_cierre.json()
    assert Decimal(cierre["credito_fiscal_compras_bs"]) == Decimal("1600.00")
    # Cuota IVA = 5.000 - (1.600 + 400) - 1.000 = 2.000,00 Bs
    assert Decimal(cierre["cuota_iva_a_pagar_bs"]) == Decimal("2000.00")
    # Anticipo 1% sobre 80.000 = 800,00 Bs
    assert Decimal(cierre["anticipo_islr_estimado_bs"]) == Decimal("800.00")
    # Tesorería total = 2.000 + 800 + 350 = 3.150,00 Bs
    assert Decimal(cierre["total_tesoreria_periodo_bs"]) == Decimal("3150.00")

    # 5. Verificar que el Anticipo ISLR pagado (800,00 Bs) se acredita automáticamente en el ISLR Anual!
    sim_anual = client.put(
        "/api/v1/islr/2026",
        json={
            "ingresos_brutos_bs": "90000.00",
            "retenciones_arc_bs": "200.00",
            "cargas_familiares": 0,
            "valor_ut_bs": "10.00",
            "incluir_iva_en_desgravamen": False,
        },
    ).json()
    # Costos operativos = 10.000 + 20.000 = 30.000 -> Renta gravable = 60.000 Bs (6.000 UT)
    # Tarifa N° 2: 6.000 * 34% - 500 UT = 1.540 UT = 15.400,00 Bs
    # Menos Retenciones (200) y Anticipos Quincenales (800) = 14.400,00 Bs
    assert Decimal(sim_anual["impuesto_determinado_bs"]) == Decimal("15400.00")
    assert Decimal(sim_anual["anticipos_islr_pagados_bs"]) == Decimal("800.00")
    assert Decimal(sim_anual["islr_neto_a_pagar_bs"]) == Decimal("14400.00")

    # 6. Exportar Excel (.xlsx) de Cierre Forma 30 + Libro de Compras de Q1
    r_xlsx = client.get("/api/v1/cierre-iva/2026/10/export?quincena=1")
    assert r_xlsx.status_code == 200
    assert r_xlsx.content[:2] == b"PK"
    wb = load_workbook(io.BytesIO(r_xlsx.content))
    assert wb.sheetnames == ["Resumen_Forma30_Cierre", "Libro_Compras_Corte"]
    ws_libro = wb["Libro_Compras_Corte"]
    facturas_en_corte = [
        ws_libro.cell(row=r, column=5).value for r in range(2, ws_libro.max_row + 1)
    ]
    assert facturas_en_corte == ["001010"]


def test_persona_natural_planilla_ari_decreto_1808_variacion_termometro_y_xlsx(
    tmp_path: Path,
) -> None:
    storage = LocalPrivateStorageProvider(tmp_path / "st_ari_pn")
    repo = FactuVERepository(":memory:")
    repo.upsert_tasa_bcv(
        TasaBcvRecord(
            fecha_valor=date(2026, 5, 18),
            usd_bs=Decimal("915.000000"),
            fuente="BCV Oficial",
        )
    )

    app = create_app(
        settings=Settings(
            sqlite_path=tmp_path / "ari_pn.db",
            storage_local_dir=tmp_path / "st_ari_pn",
        ),
        repo=repo,
        storage=storage,
        extractor=HeuristicDemoExtractor(),
    )
    client = TestClient(app)

    # 1. Crear cajita Persona Natural Asalariada (V)
    r_proj = client.post(
        "/api/v1/proyectos",
        json={
            "nombre_proyecto": "Nómina y AR-I 2026",
            "nombre_contribuyente": "Mariana Sofía Rivas",
            "tipo_documento": "V",
            "cedula_contribuyente": "17654321",
            "nombre_responsable": "Mariana Rivas",
        },
    )
    assert r_proj.status_code == 201

    # 2. Caso <= 1.000 UT (8.000 Bs con UT=10 Bs -> 800 UT): retención debe ser 0.00%
    ari_exento = client.put(
        "/api/v1/islr/2026/ari",
        json={
            "mes_variacion": 1,
            "empresa_agente_retencion": "SERVICIOS TECNICOS S.A.",
            "rif_agente_retencion": "J-30998877-6",
            "remuneraciones_estimadas_bs": "8000.00",
            "usar_desgravamen_detallado": False,
            "valor_ut_bs": "10.00",
        },
    ).json()
    assert ari_exento["supera_1000_ut"] is False
    assert Decimal(ari_exento["porcentaje_retencion_ari"]) == Decimal("0.00")

    # 3. Presentación Inicial Enero (Art. 5 Decreto 1.808): 30.000 Bs (3.000 UT), 774 UT, 1 carga
    # Incluye prefijo '=' en nombre del patrono para verificar protección anti-Formula Injection
    ari_enero = client.put(
        "/api/v1/islr/2026/ari",
        json={
            "mes_variacion": 1,
            "empresa_agente_retencion": "=PATRONO FORMULA S.A.",
            "rif_agente_retencion": "J-30998877-6",
            "remuneraciones_estimadas_bs": "30000.00",
            "usar_desgravamen_detallado": False,
            "cargas_familiares": 1,
            "valor_ut_bs": "10.00",
        },
    ).json()
    assert ari_enero["supera_1000_ut"] is True
    # Gravable = 3.000 - 774 = 2.226 UT -> Tramo 16% - 155 UT = 201,16 UT
    # Menos rebajas (10 personal + 10 carga = 20 UT) -> 181,16 UT -> (181,16 / 3.000)*100 = 6,04%
    assert Decimal(ari_enero["impuesto_estimado_anual_ut"]) == Decimal("181.16")
    assert Decimal(ari_enero["porcentaje_retencion_ari"]) == Decimal("6.04")
    assert ari_enero["termometro_facturas"]["estado"] == "en_meta_774_ut"

    # 4. Guardar facturas confirmadas de Salud (5.000 Bs) y Educación (4.500 Bs) = 9.500 Bs (> 7.740 Bs)
    for nro, rubro, monto in (
        ("005501", RubroGasto.SALUD_HCM, Decimal("5000.00")),
        ("005502", RubroGasto.EDUCACION, Decimal("4500.00")),
    ):
        ext = client.post(
            "/api/v1/facturas/extract",
            files={
                "file": ("__demo_ticket_supermercado_mixto.png", MINIMAL_PNG, "image/png")
            },
        )
        fac = FacturaExtraida(
            rif_emisor="J-30445566-7",
            razon_social_emisor="INSTITUTO MEDICO EDUCATIVO C.A.",
            numero_factura=nro,
            numero_control=f"00-{nro}",
            tipo_documento=TipoDocumentoFiscal.FACTURA_DIGITAL,
            fecha_emision=date(2026, 5, 18),
            cliente_nombre="MARIANA RIVAS",
            cliente_documento="V17654321",
            categoria_slug=rubro,
            monto_exento=monto,
            total_bs=monto,
            estado=EstadoFactura.CONFIRMADA,
        )
        assert (
            client.post(
                "/api/v1/facturas",
                json={
                    "factura": fac.model_dump(mode="json"),
                    "staged_token": ext.json()["staged_token"],
                },
            ).status_code
            == 201
        )

    ari_superavit = client.get("/api/v1/islr/2026/ari").json()
    assert ari_superavit["termometro_facturas"]["estado"] == "superavit_facturas"
    assert Decimal(
        ari_superavit["termometro_facturas"]["facturas_reales_confirmadas_bs"]
    ) == Decimal("9500.00")

    # 5. Variación Trimestral de Junio (Art. 7 Decreto 1.808) con Desgravamen Detallado
    ari_junio = client.put(
        "/api/v1/islr/2026/ari",
        json={
            "mes_variacion": 6,
            "empresa_agente_retencion": "=PATRONO FORMULA S.A.",
            "rif_agente_retencion": "J-30998877-6",
            "remuneraciones_estimadas_bs": "36000.00",
            "usar_desgravamen_detallado": True,
            "est_educacion_bs": "4500.00",
            "est_servicios_medicos_bs": "5000.00",
            "cargas_familiares": 1,
            "remuneraciones_percibidas_hasta_fecha_bs": "15000.00",
            "impuesto_retenido_hasta_fecha_bs": "900.00",
            "valor_ut_bs": "10.00",
        },
    ).json()
    assert ari_junio["es_variacion"] is True
    # Gravable = 3.600 - 950 = 2.650 UT -> Tramo 20% - 255 UT = 275 UT - 20 UT rebaja = 255 UT (2.550 Bs)
    # Variación Art. 7: ((2.550 - 900) / (36.000 - 15.000)) * 100 = (1.650 / 21.000) * 100 = 7,86%
    assert Decimal(ari_junio["impuesto_estimado_anual_bs"]) == Decimal("2550.00")
    assert Decimal(ari_junio["porcentaje_retencion_ari"]) == Decimal("7.86")

    # 6. Exportar Planilla Oficial AR-I en Excel (.xlsx) y verificar sanitización anti-fórmulas
    r_ari_xlsx = client.get("/api/v1/islr/2026/ari/export")
    assert r_ari_xlsx.status_code == 200
    assert r_ari_xlsx.content[:2] == b"PK"
    wb_ari = load_workbook(io.BytesIO(r_ari_xlsx.content))
    ws_ari = wb_ari["Planilla_ARI_2026"]
    values_col_b = [
        str(ws_ari.cell(row=r, column=2).value or "")
        for r in range(1, ws_ari.max_row + 1)
    ]
    assert "'=PATRONO FORMULA S.A." in values_col_b
