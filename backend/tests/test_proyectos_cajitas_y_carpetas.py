from __future__ import annotations

from datetime import date
from decimal import Decimal
import io
from pathlib import Path
import zipfile
from fastapi.testclient import TestClient
import pytest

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


def test_cajitas_proyectos_aislamiento_estricto_de_carpetas_y_titularidad(
    tmp_path: Path,
) -> None:
    storage_root = tmp_path / "storage_privado"
    storage = LocalPrivateStorageProvider(storage_root)
    repo = FactuVERepository(":memory:")
    repo.upsert_tasa_bcv(
        TasaBcvRecord(
            fecha_valor=date(2026, 12, 20),
            usd_bs=Decimal("945.000000"),
            fuente="BCV Oficial",
        )
    )
    app = create_app(
        settings=Settings(
            sqlite_path=tmp_path / "proyectos.db",
            storage_local_dir=storage_root,
        ),
        repo=repo,
        storage=storage,
        extractor=HeuristicDemoExtractor(),
    )
    client = TestClient(app)

    # 1. Crear Cajita 1 (Proyecto Hogar - Contribuyente A)
    r_p1 = client.post(
        "/api/v1/proyectos",
        json={
            "nombre_proyecto": "Declaración Hogar 2026",
            "nombre_contribuyente": "Ricardo José Salazar",
            "tipo_documento": "V",
            "cedula_contribuyente": "14580230",
            "nombre_responsable": "Ricardo Salazar",
            "color_cajita": "emerald",
        },
    )
    assert r_p1.status_code == 201
    p1 = r_p1.json()
    carpeta_p1 = p1["carpeta_comprobantes"]
    assert carpeta_p1.startswith("declaracion-hogar-2026_")
    assert "14580230" not in carpeta_p1  # Cero PII en nombre de directorio
    assert (storage.receipts_dir / carpeta_p1).is_dir()

    # Guardar una factura válida de Ricardo en Cajita 1
    ext1 = client.post(
        "/api/v1/facturas/extract",
        files={"file": ("__demo_ticket_supermercado_mixto.png", MINIMAL_PNG, "image/png")},
    )
    assert ext1.status_code == 200
    tok1 = ext1.json()["staged_token"]

    fac_p1 = FacturaExtraida(
        rif_emisor="J-50395274-1",
        razon_social_emisor="AUTOMERCADO CENTRAL C.A.",
        numero_factura="00100500",
        serial_maquina_fiscal="Z7C7039191",
        tipo_documento=TipoDocumentoFiscal.TICKET_MAQUINA_FISCAL,
        fecha_emision=date(2026, 12, 20),
        cliente_nombre="RICARDO SALAZAR",
        cliente_documento="V14580230",
        categoria_slug=RubroGasto.ALIMENTOS,
        monto_exento=Decimal("200.00"),
        base_imponible_16=Decimal("500.00"),
        iva_16=Decimal("80.00"),
        total_bs=Decimal("780.00"),
        estado=EstadoFactura.CONFIRMADA,
    )
    save1 = client.post(
        "/api/v1/facturas",
        json={"factura": fac_p1.model_dump(mode="json"), "staged_token": tok1},
    )
    assert save1.status_code == 201
    saved1 = save1.json()
    assert saved1["comprobante_storage_key"].startswith(f"{carpeta_p1}/")
    file_p1 = storage.receipts_dir / carpeta_p1 / "2026-12-20_J-50395274-1_00100500.png"
    assert file_p1.is_file()

    # 2. Crear Cajita 2 (Proyecto Consultorio - Contribuyente B con Responsable Contador)
    r_p2 = client.post(
        "/api/v1/proyectos",
        json={
            "nombre_proyecto": "Gastos Consultorio Médico",
            "nombre_contribuyente": "Valeria Cristina Duarte",
            "tipo_documento": "V",
            "cedula_contribuyente": "17654321",
            "nombre_responsable": "Lic. Luis Morales",
            "color_cajita": "sky",
            "pin": "7391",
        },
    )
    assert r_p2.status_code == 201
    p2 = r_p2.json()
    carpeta_p2 = p2["carpeta_comprobantes"]
    assert carpeta_p2 != carpeta_p1
    assert (storage.receipts_dir / carpeta_p2).is_dir()

    # Intentar meter una factura de Ricardo dentro de la Cajita 2 (Valeria) -> RECHAZADA HTTP 422
    ext_cross = client.post(
        "/api/v1/facturas/extract",
        files={"file": ("ticket.png", MINIMAL_PNG, "image/png")},
    )
    tok_cross = ext_cross.json()["staged_token"]
    cross_attempt = client.post(
        "/api/v1/facturas",
        json={"factura": fac_p1.model_dump(mode="json"), "staged_token": tok_cross},
    )
    assert cross_attempt.status_code == 422

    # Guardar una factura de Valeria en Cajita 2 (incluso con el mismo número para verificar cero colisión física)
    ext2 = client.post(
        "/api/v1/facturas/extract",
        files={"file": ("__demo_factura_ropa_digital.png", MINIMAL_PNG, "image/png")},
    )
    tok2 = ext2.json()["staged_token"]
    fac_p2 = fac_p1.model_copy(
        update={
            "cliente_nombre": "VALERIA DUARTE",
            "cliente_documento": "V17654321",
            "base_imponible_16": Decimal("1000.00"),
            "iva_16": Decimal("160.00"),
            "monto_exento": Decimal("0.00"),
            "total_bs": Decimal("1160.00"),
        }
    )
    save2 = client.post(
        "/api/v1/facturas",
        json={"factura": fac_p2.model_dump(mode="json"), "staged_token": tok2},
    )
    assert save2.status_code == 201
    saved2 = save2.json()
    assert saved2["comprobante_storage_key"].startswith(f"{carpeta_p2}/")

    file_p2 = storage.receipts_dir / carpeta_p2 / "2026-12-20_J-50395274-1_00100500.png"
    assert file_p2.is_file()

    # Verificar que en disco CADA carpeta tiene únicamente 1 archivo y NO hay archivos sueltos mezclados
    archivos_raiz = [x for x in storage.receipts_dir.iterdir() if x.is_file()]
    assert len(archivos_raiz) == 0
    assert len(list((storage.receipts_dir / carpeta_p1).iterdir())) == 1
    assert len(list((storage.receipts_dir / carpeta_p2).iterdir())) == 1

    # 3. Verificar exportación ZIP de Cajita 2: solo contiene comprobantes de carpeta_p2
    zip_resp = client.get("/api/v1/export/2026/12?formato=zip")
    assert zip_resp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
        names = zf.namelist()
        assert any(carpeta_p2 in n for n in names)
        assert not any(carpeta_p1 in n for n in names)

    # 4. Verificar métricas agregadas de las cajitas en Home (GET /api/v1/proyectos)
    home_list = client.get("/api/v1/proyectos").json()
    assert len(home_list) == 2
    by_id = {item["id"]: item for item in home_list}
    assert by_id[p1["id"]]["cantidad_confirmadas"] == 1
    assert Decimal(by_id[p1["id"]]["iva_deducible_bs"]) == Decimal("80.00")
    assert by_id[p2["id"]]["cantidad_confirmadas"] == 1
    assert Decimal(by_id[p2["id"]]["iva_deducible_bs"]) == Decimal("160.00")

    # 5. No permite borrar una cajita que ya tiene facturas (HTTP 409)
    del_non_empty = client.delete(f"/api/v1/proyectos/{p1['id']}")
    assert del_non_empty.status_code == 409

    # Crear y borrar una cajita vacía sí responde HTTP 204
    r_p3 = client.post(
        "/api/v1/proyectos",
        json={
            "nombre_proyecto": "Proyecto Temporal Vacío",
            "nombre_contribuyente": "Ricardo José Salazar",
            "tipo_documento": "V",
            "cedula_contribuyente": "14580230",
            "nombre_responsable": "Ricardo Salazar",
        },
    )
    assert r_p3.status_code == 201
    del_empty = client.delete(f"/api/v1/proyectos/{r_p3.json()['id']}")
    assert del_empty.status_code == 204


def test_storage_bloquea_path_traversal_en_subcarpetas_de_proyecto(tmp_path: Path) -> None:
    storage = LocalPrivateStorageProvider(tmp_path / "sec_storage")
    for malicious_key in (
        "../escape.png",
        "carpeta/../escape.png",
        "carpeta/sub2/archivo.png",
        "/absoluto/archivo.png",
        "carpeta\\archivo.png",
    ):
        with pytest.raises(ValueError):
            storage.save_receipt(malicious_key, MINIMAL_PNG, "image/png")
