from __future__ import annotations

from datetime import date
from typing import Literal, Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field, ValidationError

from app.core.security import (
    FileSecurityError,
    create_signed_session_token,
    hash_client_ip,
    read_upload_stream_bounded,
    verify_pin_constant_time,
    verify_signed_session_token,
)
from app.db.repository import (
    DuplicateInvoiceError,
    DuplicateUserError,
    InvoiceNotFoundError,
    OwnershipMismatchError,
    ProjectNotEmptyError,
    ProjectNotFoundError,
)
from app.schemas.factura import (
    CalculoAriResponse,
    CierreIvaPeriodoRequest,
    CierreIvaPeriodoResponse,
    DashboardMensualResponse,
    EstadoFactura,
    ExtraccionPreviewResponse,
    FacturaCrearRequest,
    FacturaGuardada,
    PerfilAriRequest,
    PerfilIslrAnualRequest,
    ProyectoActivarRequest,
    ProyectoCrearRequest,
    ProyectoResponse,
    QrParseRequest,
    ResumenAnualResponse,
    RubroGasto,
    SimulacionIslrAnualResponse,
    TasaBcvRecord,
    TasaBcvRefreshRequest,
    TasaBcvStatusResponse,
    UsuarioActivarRequest,
    UsuarioCrearRequest,
    UsuarioResponse,
)
from app.services.export_service import (
    generate_cierre_iva_forma30_xlsx,
    generate_libro_compras_csv,
    generate_libro_compras_xlsx,
    generate_monthly_backup_zip,
    generate_planilla_ari_xlsx,
)
from app.services.factura_service import FacturaApplicationService
from app.services.identity_matcher import verify_user_pin
from app.services.islr_service import (
    build_annual_islr_simulation,
    build_calculo_ari_anual,
    build_cierre_iva_periodo,
)

router = APIRouter()


SESSION_COOKIE_NAME = "factuve_session"


class AuthLoginRequest(BaseModel):
    pin: str = Field(min_length=4, max_length=128)


class AuthStatusResponse(BaseModel):
    auth_required: bool
    authenticated: bool


def get_service(request: Request) -> FacturaApplicationService:
    return request.app.state.factura_service


def enforce_rate_limit(request: Request, bucket: str, max_hits: int) -> None:
    service: FacturaApplicationService = request.app.state.factura_service
    client_host = request.client.host if request.client else "unknown"
    ip_hash = hash_client_ip(client_host)
    allowed = service.repo.check_and_increment_rate_limit(
        ip_sha256=ip_hash, bucket=bucket, max_hits=max_hits
    )
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Demasiadas solicitudes en un minuto. Espera unos segundos e intenta de nuevo.",
        )


def _get_cookie_hmac_secret(settings: object) -> str:
    sec = getattr(settings, "session_secret", None)
    return str(sec) if sec else "factuve-local-profile-hmac-v1"


def _set_profile_cookie(response: Response, user_id: str, settings: object) -> None:
    secret = _get_cookie_hmac_secret(settings)
    signed = create_signed_session_token(user_id, secret)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=signed,
        httponly=True,
        secure=bool(getattr(settings, "cookie_secure", False)),
        samesite="strict",
        max_age=86400 * 30,
        path="/",
    )


def get_owner_id(request: Request) -> str:
    settings = request.app.state.settings
    service: FacturaApplicationService = request.app.state.factura_service

    if not settings.auth_required:
        cookie_token = request.cookies.get(SESSION_COOKIE_NAME, "")
        if cookie_token:
            uid = verify_signed_session_token(
                cookie_token, _get_cookie_hmac_secret(settings)
            )
            if uid and service.repo.get_owner_identity(uid) is not None:
                return uid
        first_project = service.repo.get_first_proyecto()
        if first_project is not None:
            return str(first_project["id"])
        principal = service.repo.get_principal_usuario()
        if principal is not None:
            return str(principal["id"])
        return settings.default_owner_id

    # Fail-Closed obligatorio en modo nube/protegido (SEC-01)
    if not settings.access_pin or not settings.session_secret:
        raise HTTPException(
            status_code=500,
            detail="Configuración de autenticación incompleta en el servidor (fail-closed).",
        )

    cookie_token = request.cookies.get(SESSION_COOKIE_NAME, "")
    owner = verify_signed_session_token(cookie_token, settings.session_secret)
    if not owner:
        raise HTTPException(status_code=401, detail="Sesión expirada o no autenticada.")
    if service.repo.get_owner_identity(owner) is not None:
        return owner
    first_project = service.repo.get_first_proyecto()
    if first_project is not None:
        return str(first_project["id"])
    principal = service.repo.get_principal_usuario()
    if principal is not None:
        return str(principal["id"])
    return owner


@router.get("/auth/status", response_model=AuthStatusResponse)
def auth_status_endpoint(request: Request) -> AuthStatusResponse:
    settings = request.app.state.settings
    if not settings.auth_required:
        return AuthStatusResponse(auth_required=False, authenticated=True)
    if not settings.access_pin or not settings.session_secret:
        return AuthStatusResponse(auth_required=True, authenticated=False)
    token = request.cookies.get(SESSION_COOKIE_NAME, "")
    is_valid = verify_signed_session_token(token, settings.session_secret) is not None
    return AuthStatusResponse(auth_required=True, authenticated=is_valid)


@router.post("/auth/login", response_model=AuthStatusResponse)
def auth_login_endpoint(
    body: AuthLoginRequest,
    request: Request,
    response: Response,
) -> AuthStatusResponse:
    settings = request.app.state.settings
    enforce_rate_limit(request, "auth_login", settings.rate_limit_login_per_min)

    if not settings.auth_required:
        return AuthStatusResponse(auth_required=False, authenticated=True)

    if not settings.access_pin or not settings.session_secret:
        raise HTTPException(
            status_code=500,
            detail="Configuración de autenticación incompleta en el servidor (fail-closed).",
        )

    if not verify_pin_constant_time(body.pin, settings.access_pin):
        raise HTTPException(status_code=401, detail="Clave o PIN de acceso incorrecto.")

    signed = create_signed_session_token(settings.default_owner_id, settings.session_secret)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=signed,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        max_age=86400 * 7,
        path="/",
    )
    return AuthStatusResponse(auth_required=True, authenticated=True)


@router.post("/auth/logout", response_model=AuthStatusResponse)
def auth_logout_endpoint(request: Request, response: Response) -> AuthStatusResponse:
    settings = request.app.state.settings
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="strict")
    return AuthStatusResponse(
        auth_required=settings.auth_required,
        authenticated=not settings.auth_required,
    )


@router.get("/health")
def health_check(request: Request) -> dict[str, str]:
    settings = request.app.state.settings
    return {
        "status": "ok",
        "service": settings.app_name,
        "db_mode": settings.db_mode,
        "ocr_provider": settings.ocr_provider,
    }


def _to_proyecto_response(p: dict, active_owner_id: str) -> ProyectoResponse:
    return ProyectoResponse(
        id=p["id"],
        nombre_proyecto=p["nombre_proyecto"],
        nombre_contribuyente=p["nombre_contribuyente"],
        tipo_documento=p["tipo_documento"],
        cedula_base=p["cedula_base"],
        rif_fiscal=p["rif_fiscal"],
        nombre_responsable=p["nombre_responsable"],
        carpeta_comprobantes=p["carpeta_comprobantes"],
        regimen_iva=p.get("regimen_iva", "ordinario_mensual"),
        color_cajita=p["color_cajita"],
        tiene_pin=p["tiene_pin"],
        activo_en_sesion=(p["id"] == active_owner_id),
        cantidad_facturas=p["cantidad_facturas"],
        cantidad_confirmadas=p["cantidad_confirmadas"],
        cantidad_por_revisar=p["cantidad_por_revisar"],
        total_gastado_bs=p["total_gastado_bs"],
        iva_deducible_bs=p["iva_deducible_bs"],
        created_at=p["created_at"],
    )


@router.get("/proyectos", response_model=list[ProyectoResponse])
def list_proyectos_endpoint(
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> list[ProyectoResponse]:
    proyectos = service.repo.list_proyectos()
    return [_to_proyecto_response(p, owner_id) for p in proyectos]


@router.post("/proyectos", response_model=ProyectoResponse, status_code=201)
def create_proyecto_endpoint(
    body: ProyectoCrearRequest,
    request: Request,
    response: Response,
    service: FacturaApplicationService = Depends(get_service),
    _owner_id: str = Depends(get_owner_id),
) -> ProyectoResponse:
    settings = request.app.state.settings
    enforce_rate_limit(request, "proyectos_write", settings.rate_limit_extract_per_min)
    try:
        created = service.create_project(
            nombre_proyecto=body.nombre_proyecto,
            nombre_contribuyente=body.nombre_contribuyente,
            tipo_documento=body.tipo_documento,
            cedula_contribuyente=body.cedula_contribuyente,
            nombre_responsable=body.nombre_responsable,
            regimen_iva=body.regimen_iva,
            color_cajita=body.color_cajita,
            pin=body.pin,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    _set_profile_cookie(response, created["id"], settings)
    return _to_proyecto_response(created, created["id"])


@router.post("/proyectos/{project_id}/activar", response_model=ProyectoResponse)
def activar_proyecto_endpoint(
    project_id: str,
    request: Request,
    response: Response,
    body: Optional[ProyectoActivarRequest] = None,
    service: FacturaApplicationService = Depends(get_service),
    _owner_id: str = Depends(get_owner_id),
) -> ProyectoResponse:
    settings = request.app.state.settings
    enforce_rate_limit(request, "project_switch", settings.rate_limit_login_per_min)
    target = service.repo.get_proyecto(project_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Proyecto fiscal no encontrado.")

    if target["pin_pbkdf2_hash"]:
        candidate_pin = (body.pin if body else None) or ""
        if not candidate_pin or not verify_user_pin(
            candidate_pin, target["pin_pbkdf2_hash"]
        ):
            raise HTTPException(
                status_code=401,
                detail="PIN de la cajita del proyecto incorrecto o requerido.",
            )

    _set_profile_cookie(response, target["id"], settings)
    return _to_proyecto_response(target, target["id"])


@router.delete("/proyectos/{project_id}", status_code=204)
def delete_proyecto_endpoint(
    project_id: str,
    service: FacturaApplicationService = Depends(get_service),
    _owner_id: str = Depends(get_owner_id),
) -> Response:
    try:
        service.repo.delete_proyecto_if_empty(project_id)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ProjectNotEmptyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return Response(status_code=204)


@router.get("/usuarios", response_model=list[UsuarioResponse])
def list_usuarios_endpoint(
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> list[UsuarioResponse]:
    users = service.repo.list_usuarios()
    return [
        UsuarioResponse(
            id=u["id"],
            nombre_completo=u["nombre_completo"],
            tipo_documento=u["tipo_documento"],
            cedula_base=u["cedula_base"],
            rif_fiscal=u["rif_fiscal"],
            tiene_pin=u["tiene_pin"],
            es_principal=u["es_principal"],
            activo_en_sesion=(u["id"] == owner_id),
        )
        for u in users
    ]


@router.post("/usuarios", response_model=UsuarioResponse, status_code=201)
def create_usuario_endpoint(
    body: UsuarioCrearRequest,
    request: Request,
    response: Response,
    service: FacturaApplicationService = Depends(get_service),
    _owner_id: str = Depends(get_owner_id),
) -> UsuarioResponse:
    settings = request.app.state.settings
    enforce_rate_limit(request, "usuarios_write", settings.rate_limit_extract_per_min)
    try:
        created = service.repo.create_usuario(
            nombre_completo=body.nombre_completo,
            tipo_documento=body.tipo_documento,
            cedula=body.cedula,
            pin=body.pin,
        )
    except DuplicateUserError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    _set_profile_cookie(response, created["id"], settings)
    return UsuarioResponse(
        id=created["id"],
        nombre_completo=created["nombre_completo"],
        tipo_documento=created["tipo_documento"],
        cedula_base=created["cedula_base"],
        rif_fiscal=created["rif_fiscal"],
        tiene_pin=created["tiene_pin"],
        es_principal=created["es_principal"],
        activo_en_sesion=True,
    )


@router.post("/usuarios/{user_id}/activar", response_model=UsuarioResponse)
def activar_usuario_endpoint(
    user_id: str,
    request: Request,
    response: Response,
    body: Optional[UsuarioActivarRequest] = None,
    service: FacturaApplicationService = Depends(get_service),
    _owner_id: str = Depends(get_owner_id),
) -> UsuarioResponse:
    settings = request.app.state.settings
    enforce_rate_limit(request, "user_switch", settings.rate_limit_login_per_min)
    target = service.repo.get_usuario(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Perfil de contribuyente no encontrado.")

    if target["pin_pbkdf2_hash"]:
        candidate_pin = (body.pin if body else None) or ""
        if not candidate_pin or not verify_user_pin(
            candidate_pin, target["pin_pbkdf2_hash"]
        ):
            raise HTTPException(
                status_code=401,
                detail="PIN del perfil de contribuyente incorrecto o requerido.",
            )

    _set_profile_cookie(response, target["id"], settings)
    return UsuarioResponse(
        id=target["id"],
        nombre_completo=target["nombre_completo"],
        tipo_documento=target["tipo_documento"],
        cedula_base=target["cedula_base"],
        rif_fiscal=target["rif_fiscal"],
        tiene_pin=target["tiene_pin"],
        es_principal=target["es_principal"],
        activo_en_sesion=True,
    )


@router.post("/facturas/extract", response_model=ExtraccionPreviewResponse)
async def extract_factura_endpoint(
    request: Request,
    file: UploadFile = File(...),
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> ExtraccionPreviewResponse:
    settings = request.app.state.settings
    enforce_rate_limit(request, "extract", settings.rate_limit_extract_per_min)
    try:
        payload = await read_upload_stream_bounded(
            file, max_bytes=settings.max_upload_bytes
        )
        return service.extract_and_stage(
            owner_id=owner_id,
            payload=payload,
            filename_hint=file.filename or "",
        )
    except FileSecurityError as exc:
        status_code = 413 if "excede el límite" in str(exc) else 415
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc


@router.post("/facturas/parse-qr", response_model=ExtraccionPreviewResponse)
def parse_qr_factura_endpoint(
    body: QrParseRequest,
    request: Request,
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> ExtraccionPreviewResponse:
    settings = request.app.state.settings
    enforce_rate_limit(request, "extract", settings.rate_limit_extract_per_min)
    try:
        return service.extract_from_qr_payload(
            owner_id=owner_id, qr_payload=body.qr_payload
        )
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/facturas/staged/{staged_token}")
def preview_staged_receipt(
    staged_token: str,
    service: FacturaApplicationService = Depends(get_service),
    _owner_id: str = Depends(get_owner_id),
) -> Response:
    try:
        raw, mime_type = service.read_staged_preview(staged_token)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail="Vista previa no disponible.") from exc
    return Response(content=raw, media_type=mime_type)


@router.delete("/facturas/staged/{staged_token}", status_code=204)
def discard_staged_receipt_endpoint(
    staged_token: str,
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> Response:
    try:
        service.discard_staged_upload(owner_id=owner_id, staged_token=staged_token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(status_code=204)


@router.post("/facturas", response_model=FacturaGuardada, status_code=201)
def create_factura_endpoint(
    body: FacturaCrearRequest,
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> FacturaGuardada:
    try:
        return service.save_from_staged_or_bytes(
            owner_id=owner_id,
            factura=body.factura,
            staged_token=body.staged_token,
            tasa_bcv_override=body.tasa_bcv_override,
        )
    except OwnershipMismatchError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DuplicateInvoiceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (FileNotFoundError, FileSecurityError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/facturas", response_model=list[FacturaGuardada])
def list_facturas_endpoint(
    anio: Optional[int] = Query(default=None, ge=2000, le=2100),
    mes: Optional[int] = Query(default=None, ge=1, le=12),
    quincena: Optional[int] = Query(default=None, ge=0, le=2),
    categoria: Optional[RubroGasto] = Query(default=None),
    estado: Optional[EstadoFactura] = Query(default=None),
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> list[FacturaGuardada]:
    q_filter = quincena if quincena in (1, 2) else None
    return service.repo.list_facturas(
        owner_id=owner_id,
        anio=anio,
        mes=mes,
        quincena=q_filter,
        categoria=categoria,
        estado=estado,
    )


@router.get("/facturas/{factura_id}", response_model=FacturaGuardada)
def get_factura_endpoint(
    factura_id: str,
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> FacturaGuardada:
    try:
        return service.repo.get_factura(owner_id, factura_id)
    except InvoiceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/facturas/{factura_id}", response_model=FacturaGuardada)
def update_factura_endpoint(
    factura_id: str,
    body: FacturaCrearRequest,
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> FacturaGuardada:
    try:
        return service.update_existing_factura(
            owner_id=owner_id,
            factura_id=factura_id,
            factura=body.factura,
            tasa_bcv_override=body.tasa_bcv_override,
        )
    except OwnershipMismatchError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except InvoiceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DuplicateInvoiceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.delete("/facturas/{factura_id}", status_code=204)
def delete_factura_endpoint(
    factura_id: str,
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> Response:
    try:
        service.delete_existing_factura(owner_id=owner_id, factura_id=factura_id)
    except InvoiceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(status_code=204)


@router.get("/facturas/{factura_id}/comprobante")
def get_factura_receipt_endpoint(
    factura_id: str,
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> Response:
    try:
        f = service.repo.get_factura(owner_id, factura_id)
        raw = service.storage.read_receipt(f.comprobante_storage_key)
    except (InvoiceNotFoundError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail="Comprobante no encontrado.") from exc
    return Response(content=raw, media_type=f.comprobante_mime_type)


@router.get("/tasas-bcv", response_model=list[TasaBcvRecord])
def list_tasas_bcv_endpoint(
    service: FacturaApplicationService = Depends(get_service),
) -> list[TasaBcvRecord]:
    return service.repo.list_tasas_bcv()


@router.get("/tasas-bcv/status/{fecha_emision}", response_model=TasaBcvStatusResponse)
def status_tasa_bcv_endpoint(
    fecha_emision: date,
    service: FacturaApplicationService = Depends(get_service),
) -> TasaBcvStatusResponse:
    return service.bcv_service.get_status_for_date(fecha_emision)


@router.post("/tasas-bcv/refresh", response_model=TasaBcvStatusResponse)
def refresh_tasa_bcv_endpoint(
    request: Request,
    body: Optional[TasaBcvRefreshRequest] = None,
    service: FacturaApplicationService = Depends(get_service),
    _owner_id: str = Depends(get_owner_id),
) -> TasaBcvStatusResponse:
    settings = request.app.state.settings
    enforce_rate_limit(request, "bcv_refresh", settings.rate_limit_bcv_per_min)
    target = body.fecha_objetivo if body else None
    try:
        return service.bcv_service.refresh_and_cache(target_date=target)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="No fue posible sincronizar la tasa oficial del BCV en este momento. Intenta nuevamente o ingrésala de forma manual.",
        ) from exc


@router.get("/tasas-bcv/{fecha_emision}", response_model=TasaBcvRecord)
def resolve_tasa_bcv_endpoint(
    fecha_emision: date,
    service: FacturaApplicationService = Depends(get_service),
) -> TasaBcvRecord:
    return service.repo.resolve_tasa_bcv(fecha_emision)


@router.post("/tasas-bcv", response_model=TasaBcvRecord, status_code=201)
def upsert_tasa_bcv_endpoint(
    tasa: TasaBcvRecord,
    service: FacturaApplicationService = Depends(get_service),
    _owner_id: str = Depends(get_owner_id),
) -> TasaBcvRecord:
    return service.repo.upsert_tasa_bcv(tasa)


@router.get("/dashboard/{anio}/anual", response_model=ResumenAnualResponse)
def get_resumen_anual_endpoint(
    anio: int,
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> ResumenAnualResponse:
    if anio < 2000 or anio > 2100:
        raise HTTPException(status_code=400, detail="Año fuera de rango.")
    return service.build_annual_summary(owner_id=owner_id, anio=anio)


@router.get("/islr/{anio}", response_model=SimulacionIslrAnualResponse)
def get_simulacion_islr_endpoint(
    anio: int,
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> SimulacionIslrAnualResponse:
    if anio < 2000 or anio > 2100:
        raise HTTPException(status_code=400, detail="Año fiscal fuera de rango.")
    return build_annual_islr_simulation(
        repo=service.repo, owner_id=owner_id, anio=anio
    )


@router.put("/islr/{anio}", response_model=SimulacionIslrAnualResponse)
def update_perfil_islr_endpoint(
    anio: int,
    body: PerfilIslrAnualRequest,
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> SimulacionIslrAnualResponse:
    if anio < 2000 or anio > 2100:
        raise HTTPException(status_code=400, detail="Año fiscal fuera de rango.")
    service.repo.upsert_perfil_islr_anual(
        owner_id=owner_id,
        anio=anio,
        ingresos_brutos_bs=body.ingresos_brutos_bs,
        retenciones_arc_bs=body.retenciones_arc_bs,
        cargas_familiares=body.cargas_familiares,
        valor_ut_bs=body.valor_ut_bs,
        incluir_iva_en_desgravamen=body.incluir_iva_en_desgravamen,
    )
    return build_annual_islr_simulation(
        repo=service.repo, owner_id=owner_id, anio=anio
    )


@router.get("/islr/{anio}/ari", response_model=CalculoAriResponse)
def get_calculo_ari_endpoint(
    anio: int,
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> CalculoAriResponse:
    if anio < 2000 or anio > 2100:
        raise HTTPException(status_code=400, detail="Año fiscal fuera de rango.")
    return build_calculo_ari_anual(repo=service.repo, owner_id=owner_id, anio=anio)


@router.put("/islr/{anio}/ari", response_model=CalculoAriResponse)
def update_calculo_ari_endpoint(
    anio: int,
    body: PerfilAriRequest,
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> CalculoAriResponse:
    if anio < 2000 or anio > 2100:
        raise HTTPException(status_code=400, detail="Año fiscal fuera de rango.")
    service.repo.upsert_perfil_ari_anual(
        owner_id=owner_id,
        anio=anio,
        mes_variacion=body.mes_variacion,
        empresa_agente_retencion=body.empresa_agente_retencion,
        rif_agente_retencion=body.rif_agente_retencion,
        remuneraciones_estimadas_bs=body.remuneraciones_estimadas_bs,
        usar_desgravamen_detallado=body.usar_desgravamen_detallado,
        est_educacion_bs=body.est_educacion_bs,
        est_hcm_seguros_bs=body.est_hcm_seguros_bs,
        est_servicios_medicos_bs=body.est_servicios_medicos_bs,
        est_vivienda_bs=body.est_vivienda_bs,
        cargas_familiares=body.cargas_familiares,
        impuestos_retenidos_exceso_ant_bs=body.impuestos_retenidos_exceso_ant_bs,
        remuneraciones_percibidas_hasta_fecha_bs=body.remuneraciones_percibidas_hasta_fecha_bs,
        impuesto_retenido_hasta_fecha_bs=body.impuesto_retenido_hasta_fecha_bs,
        valor_ut_bs=body.valor_ut_bs,
    )
    return build_calculo_ari_anual(repo=service.repo, owner_id=owner_id, anio=anio)


@router.get("/islr/{anio}/ari/export")
def export_planilla_ari_endpoint(
    anio: int,
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> Response:
    if anio < 2000 or anio > 2100:
        raise HTTPException(status_code=400, detail="Año fiscal fuera de rango.")
    ari = build_calculo_ari_anual(repo=service.repo, owner_id=owner_id, anio=anio)
    xlsx_bytes = generate_planilla_ari_xlsx(ari)
    filename = f"Planilla_ARI_{anio}_M{ari.mes_variacion:02d}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/cierre-iva/{anio}/{mes}", response_model=CierreIvaPeriodoResponse)
def get_cierre_iva_periodo_endpoint(
    anio: int,
    mes: int,
    quincena: int = Query(default=0, ge=0, le=2),
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> CierreIvaPeriodoResponse:
    if anio < 2000 or anio > 2100 or mes < 1 or mes > 12:
        raise HTTPException(status_code=400, detail="Período fiscal fuera de rango.")
    return build_cierre_iva_periodo(
        repo=service.repo, owner_id=owner_id, anio=anio, mes=mes, quincena=quincena
    )


@router.put("/cierre-iva/{anio}/{mes}", response_model=CierreIvaPeriodoResponse)
def update_cierre_iva_periodo_endpoint(
    anio: int,
    mes: int,
    body: CierreIvaPeriodoRequest,
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> CierreIvaPeriodoResponse:
    if anio < 2000 or anio > 2100 or mes < 1 or mes > 12:
        raise HTTPException(status_code=400, detail="Período fiscal fuera de rango.")
    service.repo.upsert_cierre_iva_periodo(
        owner_id=owner_id,
        anio=anio,
        mes=mes,
        quincena=body.quincena,
        debito_fiscal_ventas_bs=body.debito_fiscal_ventas_bs,
        excedente_periodo_ant_bs=body.excedente_periodo_ant_bs,
        retenciones_iva_recibidas_bs=body.retenciones_iva_recibidas_bs,
        ingresos_brutos_periodo_bs=body.ingresos_brutos_periodo_bs,
        porcentaje_anticipo_islr=body.porcentaje_anticipo_islr,
        retenciones_islr_terceros_bs=body.retenciones_islr_terceros_bs,
    )
    return build_cierre_iva_periodo(
        repo=service.repo,
        owner_id=owner_id,
        anio=anio,
        mes=mes,
        quincena=body.quincena,
    )


@router.get("/cierre-iva/{anio}/{mes}/export")
def export_cierre_iva_periodo_endpoint(
    anio: int,
    mes: int,
    quincena: int = Query(default=0, ge=0, le=2),
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> Response:
    if anio < 2000 or anio > 2100 or mes < 1 or mes > 12:
        raise HTTPException(status_code=400, detail="Período fiscal fuera de rango.")
    cierre = build_cierre_iva_periodo(
        repo=service.repo, owner_id=owner_id, anio=anio, mes=mes, quincena=quincena
    )
    q_filter = quincena if quincena in (1, 2) else None
    facturas = service.repo.list_facturas(
        owner_id=owner_id,
        anio=anio,
        mes=mes,
        quincena=q_filter,
        estado=EstadoFactura.CONFIRMADA,
    )
    xlsx_bytes = generate_cierre_iva_forma30_xlsx(cierre, facturas)
    q_suffix = f"_Q{quincena}" if quincena in (1, 2) else ""
    filename = f"Cierre_IVA_Forma30_{anio}_{mes:02d}{q_suffix}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/dashboard/{anio}/{mes}", response_model=DashboardMensualResponse)
def get_dashboard_mensual_endpoint(
    anio: int,
    mes: int,
    quincena: Optional[int] = Query(default=None, ge=0, le=2),
    categoria: Optional[RubroGasto] = Query(default=None),
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> DashboardMensualResponse:
    if mes < 1 or mes > 12:
        raise HTTPException(status_code=400, detail="El mes debe estar entre 1 y 12.")
    return service.build_monthly_dashboard(
        owner_id=owner_id,
        anio=anio,
        mes=mes,
        quincena=quincena,
        categoria_filtro=categoria,
    )


@router.get("/export/{anio}/{mes}")
def export_libro_compras_endpoint(
    anio: int,
    mes: int,
    quincena: Optional[int] = Query(default=None, ge=0, le=2),
    formato: Literal["csv", "xlsx", "zip"] = Query(default="xlsx"),
    solo_confirmadas: bool = Query(default=True),
    service: FacturaApplicationService = Depends(get_service),
    owner_id: str = Depends(get_owner_id),
) -> Response:
    estado_filter = EstadoFactura.CONFIRMADA if solo_confirmadas else None
    q_filter = quincena if quincena in (1, 2) else None
    q_suffix = f"_Q{q_filter}" if q_filter in (1, 2) else ""
    facturas = service.repo.list_facturas(
        owner_id=owner_id, anio=anio, mes=mes, quincena=q_filter, estado=estado_filter
    )

    if formato == "csv":
        content = generate_libro_compras_csv(facturas)
        return Response(
            content=content,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="Libro_Compras_{anio}_{mes:02d}{q_suffix}.csv"'
            },
        )
    if formato == "xlsx":
        content = generate_libro_compras_xlsx(facturas, anio, mes)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="Libro_Compras_{anio}_{mes:02d}{q_suffix}.xlsx"'
            },
        )
    content = generate_monthly_backup_zip(
        facturas=facturas, storage=service.storage, anio=anio, mes=mes
    )
    return Response(
        content=content,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="Respaldo_FactuVE_{anio}_{mes:02d}{q_suffix}.zip"'
        },
    )
