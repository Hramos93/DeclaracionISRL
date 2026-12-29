from __future__ import annotations

from pathlib import Path
import sys
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.db.repository import FactuVERepository
from app.main import create_app
from app.services.ocr.extractor import HeuristicDemoExtractor
from app.services.storage.provider import LocalPrivateStorageProvider

VALID_PNG_BYTES = bytes(
    [
        0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00, 0x00, 0x00, 0x0D, 0x49, 0x48,
        0x44, 0x52, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01, 0x08, 0x02, 0x00, 0x00,
        0x00, 0x90, 0x77, 0x53, 0xDE, 0x00, 0x00, 0x00, 0x0C, 0x49, 0x44, 0x41, 0x54, 0x08,
        0xD7, 0x63, 0xF8, 0xCF, 0xC0, 0x00, 0x00, 0x03, 0x01, 0x01, 0x00, 0x18, 0xDD, 0x8D,
        0xB0, 0x00, 0x00, 0x00, 0x00, 0x49, 0x45, 0x4E, 0x44, 0xAE, 0x42, 0x60, 0x82,
    ]
)


@pytest.fixture()
def memory_repo() -> FactuVERepository:
    return FactuVERepository(":memory:")


@pytest.fixture()
def temp_storage(tmp_path: Path) -> LocalPrivateStorageProvider:
    return LocalPrivateStorageProvider(tmp_path / "storage_test")


@pytest.fixture()
def api_client(
    memory_repo: FactuVERepository,
    temp_storage: LocalPrivateStorageProvider,
    tmp_path: Path,
) -> TestClient:
    cfg = Settings(
        sqlite_path=tmp_path / "test.db",
        storage_local_dir=tmp_path / "storage_test",
        max_upload_bytes=1024 * 1024,
    )
    app = create_app(
        settings=cfg,
        repo=memory_repo,
        storage=temp_storage,
        extractor=HeuristicDemoExtractor(),
    )
    return TestClient(app)
