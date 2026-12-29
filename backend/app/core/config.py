from __future__ import annotations

import os
from pathlib import Path
from pydantic import BaseModel, Field

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent


def _load_dotenv_files() -> None:
    """Carga variables desde .env en raíz o backend/.env sin sobrescribir variables ya exportadas."""
    for env_path in (PROJECT_ROOT / ".env", BACKEND_ROOT / ".env"):
        if not env_path.is_file():
            continue
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            clean_key = key.strip()
            clean_val = val.strip().strip('"').strip("'")
            if clean_key and clean_key not in os.environ:
                os.environ[clean_key] = clean_val


_load_dotenv_files()


class Settings(BaseModel):
    app_name: str = "FactuVE API"
    app_version: str = "0.2.0"
    db_mode: str = Field(default_factory=lambda: os.getenv("FACTUVE_DB_MODE", "sqlite"))
    sqlite_path: Path = Field(
        default_factory=lambda: Path(
            os.getenv("FACTUVE_SQLITE_PATH", str(BACKEND_ROOT / "data" / "factuve.db"))
        )
    )
    database_url: str | None = Field(default_factory=lambda: os.getenv("DATABASE_URL") or None)

    # Por defecto 'auto': usa Gemini Flash si hay GEMINI_API_KEY/GOOGLE_API_KEY, si no usa OCR Real Local (Tesseract + Parser SENIAT)
    ocr_provider: str = Field(
        default_factory=lambda: os.getenv("FACTUVE_OCR_PROVIDER", "auto")
    )
    gemini_api_key: str | None = Field(
        default_factory=lambda: os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or None
    )
    gemini_model: str = Field(
        default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    )

    storage_provider: str = Field(
        default_factory=lambda: os.getenv("FACTUVE_STORAGE_PROVIDER", "local")
    )
    storage_local_dir: Path = Field(
        default_factory=lambda: Path(
            os.getenv("FACTUVE_STORAGE_LOCAL_DIR", str(BACKEND_ROOT / "storage_local"))
        )
    )
    supabase_url: str | None = Field(default_factory=lambda: os.getenv("SUPABASE_URL") or None)
    supabase_service_key: str | None = Field(
        default_factory=lambda: os.getenv("SUPABASE_SERVICE_ROLE_KEY") or None
    )
    supabase_bucket: str = Field(
        default_factory=lambda: os.getenv("SUPABASE_STORAGE_BUCKET", "comprobantes-privados")
    )

    allowed_origins: list[str] = Field(
        default_factory=lambda: [
            origin.strip()
            for origin in os.getenv(
                "FACTUVE_ALLOWED_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173",
            ).split(",")
            if origin.strip()
        ]
    )
    max_upload_bytes: int = Field(
        default_factory=lambda: int(os.getenv("FACTUVE_MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))
    )
    default_owner_id: str = Field(
        default_factory=lambda: os.getenv("FACTUVE_DEFAULT_OWNER_ID", "owner-principal-ve")
    )

    # Seguridad Cloud (SEC-01 & SEC-02)
    auth_required: bool = Field(
        default_factory=lambda: os.getenv("FACTUVE_AUTH_REQUIRED", "false").lower()
        in ("1", "true", "yes")
        or bool(os.getenv("FACTUVE_ACCESS_PIN"))
    )
    access_pin: str | None = Field(
        default_factory=lambda: os.getenv("FACTUVE_ACCESS_PIN") or None
    )
    session_secret: str | None = Field(
        default_factory=lambda: os.getenv("FACTUVE_SESSION_SECRET") or None
    )
    cookie_secure: bool = Field(
        default_factory=lambda: os.getenv("FACTUVE_COOKIE_SECURE", "false").lower()
        in ("1", "true", "yes")
    )
    rate_limit_extract_per_min: int = Field(
        default_factory=lambda: int(os.getenv("FACTUVE_RL_EXTRACT_PER_MIN", "20"))
    )
    rate_limit_login_per_min: int = Field(
        default_factory=lambda: int(os.getenv("FACTUVE_RL_LOGIN_PER_MIN", "5"))
    )
    rate_limit_bcv_per_min: int = Field(
        default_factory=lambda: int(os.getenv("FACTUVE_RL_BCV_PER_MIN", "10"))
    )


def get_settings() -> Settings:
    _load_dotenv_files()
    return Settings()
