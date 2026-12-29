from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.repository import FactuVERepository
from app.main import create_app
from app.schemas.factura import TasaBcvRecord
from app.services.ocr.extractor import HeuristicDemoExtractor
from app.services.storage.provider import LocalPrivateStorageProvider
from conftest import VALID_PNG_BYTES


def test_bcv_cache_oculta_boton_y_resuelve_proximo_dia_habil_en_feriados_y_fin_de_semana(
    tmp_path: Path,
) -> None:
    fetch_calls = 0

    def mock_bcv_fetcher() -> list[TasaBcvRecord]:
        nonlocal fetch_calls
        fetch_calls += 1
        # Serie real BCV diciembre 2026: salto de feriados 24-25 y fin de semana 26-27 al lunes hábil 28
        return [
            TasaBcvRecord(
                fecha_valor=date(2026, 12, 23),
                usd_bs=Decimal("948.966400"),
                fuente="BCV Oficial (Sincronizado)",
            ),
            TasaBcvRecord(
                fecha_valor=date(2026, 12, 28),
                usd_bs=Decimal("949.222600"),
                fuente="BCV Oficial (Sincronizado)",
            ),
        ]

    repo = FactuVERepository(":memory:")
    storage = LocalPrivateStorageProvider(tmp_path / "storage_bcv")
    app = create_app(
        settings=Settings(
            sqlite_path=tmp_path / "bcv.db",
            storage_local_dir=tmp_path / "storage_bcv",
        ),
        repo=repo,
        storage=storage,
        extractor=HeuristicDemoExtractor(),
        bcv_fetcher=mock_bcv_fetcher,
    )
    client = TestClient(app)

    # 1. Antes de sincronizar: disponible=False (el botón Actualizar Tasa DEBE mostrarse)
    st_before = client.get("/api/v1/tasas-bcv/status/2026-12-27")
    assert st_before.status_code == 200
    assert st_before.json()["disponible"] is False

    # Simulamos una factura guardada previamente con la semilla antigua 65.25 Bs./USD (332.91 USD)
    repo.upsert_tasa_bcv(
        TasaBcvRecord(
            fecha_valor=date(2026, 12, 15),
            usd_bs=Decimal("65.250000"),
            fuente="BCV Oficial",
        )
    )
    ext_resp = client.post(
        "/api/v1/facturas/extract",
        files={"file": ("__demo_supermercado.png", VALID_PNG_BYTES, "image/png")},
    )
    create_resp = client.post(
        "/api/v1/facturas",
        json={
            "staged_token": ext_resp.json()["staged_token"],
            "factura": {
                "rif_emisor": "J-50395274-1",
                "razon_social_emisor": "HIPER NEWTONS, CA",
                "numero_factura": "00100977",
                "serial_maquina_fiscal": "Z7C7039191",
                "tipo_documento": "ticket_maquina_fiscal",
                "fecha_emision": "2026-12-27",
                "categoria_slug": "alimentos",
                "monto_exento": "9445.21",
                "base_imponible_16": "10583.82",
                "iva_16": "1693.41",
                "total_bs": "21722.44",
                "estado": "confirmada",
            },
        },
    )
    assert create_resp.status_code == 201
    factura_id = create_resp.json()["id"]
    assert Decimal(create_resp.json()["total_usd_bcv"]) == Decimal("332.91")

    # 2. Usuario pulsa "Actualizar Tasa BCV" para el domingo 2026-12-27
    ref_resp = client.post(
        "/api/v1/tasas-bcv/refresh", json={"fecha_objetivo": "2026-12-27"}
    )
    assert ref_resp.status_code == 200
    ref_data = ref_resp.json()
    assert fetch_calls == 1
    assert ref_data["disponible"] is True
    assert ref_data["es_proximo_dia_habil"] is True
    assert ref_data["tasa"]["fecha_valor"] == "2026-12-28"
    assert Decimal(ref_data["tasa"]["usd_bs"]) == Decimal("949.222600")

    # 3. También para el feriado 25/12 y el lunes hábil 28/12 ya figura disponible=True sin nuevas consultas
    st_feriado = client.get("/api/v1/tasas-bcv/status/2026-12-25").json()
    assert st_feriado["disponible"] is True
    assert st_feriado["es_proximo_dia_habil"] is True
    assert st_feriado["tasa"]["fecha_valor"] == "2026-12-28"

    st_lunes = client.get("/api/v1/tasas-bcv/status/2026-12-28").json()
    assert st_lunes["disponible"] is True
    assert st_lunes["es_proximo_dia_habil"] is False

    # 4. Llamar a refresh nuevamente NO vuelve a golpear la red porque la tasa ya está en SQLite
    client.post("/api/v1/tasas-bcv/refresh", json={"fecha_objetivo": "2026-12-27"})
    client.post("/api/v1/tasas-bcv/refresh", json={"fecha_objetivo": "2026-12-28"})
    assert fetch_calls == 1

    # 5. La factura existente de Hiper Newtons (21.722,44 Bs.) se re-ancló sola de 332.91 USD -> 22.88 USD
    updated_inv = client.get(f"/api/v1/facturas/{factura_id}").json()
    assert Decimal(updated_inv["tasa_bcv_aplicada"]) == Decimal("949.222600")
    assert Decimal(updated_inv["total_usd_bcv"]) == Decimal("22.88")
