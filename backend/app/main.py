from __future__ import annotations

from typing import Optional
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import router as v1_router
from app.core.config import Settings, get_settings
from app.db.repository import FactuVERepository
from app.services.bcv_service import BcvRateService, RemoteRatesFetcher
from app.services.factura_service import FacturaApplicationService
from app.services.ocr.extractor import (
    GeminiMultimodalExtractor,
    HeuristicDemoExtractor,
    InvoiceExtractorProvider,
    LocalVenezuelanOcrExtractor,
    SmartAutoExtractor,
)
from app.services.storage.provider import LocalPrivateStorageProvider, ReceiptStorageProvider
from app.services.storage.supabase_storage import SupabaseCloudStorageProvider


def create_app(
    *,
    settings: Optional[Settings] = None,
    repo: Optional[FactuVERepository] = None,
    storage: Optional[ReceiptStorageProvider] = None,
    extractor: Optional[InvoiceExtractorProvider] = None,
    bcv_fetcher: Optional[RemoteRatesFetcher] = None,
) -> FastAPI:
    cfg = settings or get_settings()

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="API Tributaria Venezolana de Extracción y Seguimiento de IVA Deducible (SQLite / Cloud)",
    )

    # CORS estricto sin comodines abiertos en producción (01_cybersecurity_engineer)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "Authorization"],
    )

    @application.middleware("http")
    async def security_headers_middleware(request: Request, call_next) -> Response:
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(self), geolocation=(), microphone=()"
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        )
        return response

    if cfg.database_url and cfg.database_url.startswith("libsql://"):
        cfg.db_mode = "turso_cloud"
    active_repo = repo or FactuVERepository(
        cfg.sqlite_path, database_url=cfg.database_url
    )
    if storage is not None:
        active_storage = storage
    elif cfg.storage_provider == "supabase_s3":
        active_storage = SupabaseCloudStorageProvider(
            supabase_url=cfg.supabase_url or "",
            service_role_key=cfg.supabase_service_key or "",
            bucket=cfg.supabase_bucket,
            staging_dir=cfg.storage_local_dir,
        )
    else:
        active_storage = LocalPrivateStorageProvider(cfg.storage_local_dir)

    if extractor is not None:
        active_extractor = extractor
    elif cfg.ocr_provider == "gemini" and cfg.gemini_api_key:
        active_extractor = GeminiMultimodalExtractor(
            api_key=cfg.gemini_api_key, model=cfg.gemini_model
        )
    elif cfg.ocr_provider == "local_ocr":
        active_extractor = LocalVenezuelanOcrExtractor()
    elif cfg.ocr_provider == "heuristic_demo":
        active_extractor = HeuristicDemoExtractor()
    else:
        active_extractor = SmartAutoExtractor(
            gemini_api_key=cfg.gemini_api_key, gemini_model=cfg.gemini_model
        )

    active_bcv = BcvRateService(active_repo, fetcher=bcv_fetcher)

    application.state.settings = cfg
    application.state.factura_service = FacturaApplicationService(
        repo=active_repo,
        storage=active_storage,
        extractor=active_extractor,
        bcv_service=active_bcv,
        max_upload_bytes=cfg.max_upload_bytes,
    )

    application.include_router(v1_router, prefix="/api/v1")
    return application


app = create_app()
