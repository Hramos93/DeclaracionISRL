from __future__ import annotations

import asyncio
from pathlib import Path
from fastapi.testclient import TestClient
import httpx
import pytest

from app.core.config import Settings
from app.core.security import FileSecurityError, hash_client_ip, read_upload_stream_bounded
from app.db.repository import FactuVERepository
from app.db.turso_client import TursoHttpConnection, parse_turso_database_url
from app.main import create_app
from app.services.ocr.extractor import HeuristicDemoExtractor
from app.services.storage.provider import LocalPrivateStorageProvider


def test_sec01_fail_closed_cuando_falta_secreto_en_modo_protegido(tmp_path: Path) -> None:
    app = create_app(
        settings=Settings(
            sqlite_path=tmp_path / "fc.db",
            storage_local_dir=tmp_path / "st_fc",
            auth_required=True,
            access_pin="123456",
            session_secret=None,  # Falta secreto -> DEBE fallar cerrado 500
        ),
        repo=FactuVERepository(":memory:"),
        storage=LocalPrivateStorageProvider(tmp_path / "st_fc"),
        extractor=HeuristicDemoExtractor(),
    )
    client = TestClient(app)
    resp = client.get("/api/v1/facturas")
    assert resp.status_code == 500
    assert "fail-closed" in resp.json()["detail"].lower()


def test_sec01_cookie_httponly_samesite_strict_y_bloqueo_fuerza_bruta_429(
    tmp_path: Path,
) -> None:
    repo = FactuVERepository(":memory:")
    app = create_app(
        settings=Settings(
            sqlite_path=tmp_path / "auth.db",
            storage_local_dir=tmp_path / "st_auth",
            auth_required=True,
            access_pin="904512",
            session_secret="clave-hmac-32-bytes-alta-entropia-ve",
            rate_limit_login_per_min=3,
        ),
        repo=repo,
        storage=LocalPrivateStorageProvider(tmp_path / "st_auth"),
        extractor=HeuristicDemoExtractor(),
    )
    client = TestClient(app)

    # 1. Sin sesión -> 401
    assert client.get("/api/v1/facturas").status_code == 401

    # 2. PIN incorrecto -> 401
    bad = client.post("/api/v1/auth/login", json={"pin": "000000"})
    assert bad.status_code == 401

    # 3. PIN correcto -> 200 + Cookie HttpOnly; SameSite=strict
    ok = client.post("/api/v1/auth/login", json={"pin": "904512"})
    assert ok.status_code == 200
    set_cookie_hdr = ok.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie_hdr
    assert "samesite=strict" in set_cookie_hdr

    # 4. Con la cookie activa -> 200 en endpoints protegidos
    assert client.get("/api/v1/facturas").status_code == 200

    # 5. Exceder rate-limit de login (3 intentos/minuto) -> 429 Too Many Requests
    client.post("/api/v1/auth/login", json={"pin": "111111"})
    locked = client.post("/api/v1/auth/login", json={"pin": "111111"})
    assert locked.status_code == 429

    # 6. Verificamos cero PII en tabla api_rate_limits (solo SHA-256 hex de 64 caracteres)
    conn = repo._connect()
    stored_ips = [
        r["ip_sha256"]
        for r in conn.execute("SELECT ip_sha256 FROM api_rate_limits").fetchall()
    ]
    assert len(stored_ips) == 1
    assert len(stored_ips[0]) == 64
    assert "testclient" not in stored_ips[0]
    assert stored_ips[0] == hash_client_ip("testclient")


def test_sec02_streaming_upload_corta_temprano_sin_agotar_ram() -> None:
    class InfiniteGiantStream:
        def __init__(self) -> None:
            self.bytes_delivered = 0

        async def read(self, size: int = -1) -> bytes:
            chunk_len = 65536 if size < 0 else size
            self.bytes_delivered += chunk_len
            return b"A" * chunk_len

    giant = InfiniteGiantStream()
    max_limit = 128 * 1024  # 128 KB
    with pytest.raises(FileSecurityError):
        asyncio.run(read_upload_stream_bounded(giant, max_bytes=max_limit, chunk_size=65536))

    # Se detuvo exactamente en el 3er fragmento (192 KB) sin seguir leyendo megabytes infinitos
    assert giant.bytes_delivered == 3 * 65536


def test_swe03_adaptador_turso_sqlite_cloud_https_pipeline() -> None:
    # Fail-closed si falta authToken
    with pytest.raises(RuntimeError):
        parse_turso_database_url("libsql://factuve-prod.turso.io")

    url, token = parse_turso_database_url(
        "libsql://factuve-prod.turso.io?authToken=turso_jwt_ejemplo"
    )
    assert url == "https://factuve-prod.turso.io/v2/pipeline"
    assert token == "turso_jwt_ejemplo"

    def mock_turso_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer turso_jwt_ejemplo"
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "type": "ok",
                        "response": {
                            "type": "execute",
                            "result": {
                                "cols": [
                                    {"name": "slug"},
                                    {"name": "es_deducible_pf"},
                                ],
                                "rows": [
                                    [
                                        {"type": "text", "value": "alimentos"},
                                        {"type": "integer", "value": "1"},
                                    ]
                                ],
                            },
                        },
                    },
                    {"type": "ok", "response": {"type": "close"}},
                ]
            },
        )

    transport = httpx.MockTransport(mock_turso_handler)
    conn = TursoHttpConnection(
        "libsql://factuve-prod.turso.io?authToken=turso_jwt_ejemplo",
        transport=transport,
    )
    try:
        row = conn.execute(
            "SELECT slug, es_deducible_pf FROM categorias WHERE slug = ?",
            ("alimentos",),
        ).fetchone()
        assert row is not None
        assert row["slug"] == "alimentos"
        assert row["es_deducible_pf"] == 1
    finally:
        conn.close()
