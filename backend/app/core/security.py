from __future__ import annotations

from datetime import date
import hashlib
import hmac
import re
import time
from typing import Optional, Protocol
import unicodedata

MIME_TO_EXT: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "application/pdf": ".pdf",
}

HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}


class FileSecurityError(ValueError):
    """Error de validación criptográfica o de Magic Bytes en archivos subidos."""


def inspect_magic_bytes(payload: bytes, max_bytes: int = 10 * 1024 * 1024) -> tuple[str, str]:
    """
    Inspecciona los Magic Bytes reales del binario (nunca confía en Content-Type del cliente).
    Retorna (mime_type_verificado, sha256_hex).
    """
    if not payload:
        raise FileSecurityError("El archivo subido está vacío.")
    if len(payload) > max_bytes:
        raise FileSecurityError(
            f"El archivo excede el límite máximo permitido ({max_bytes} bytes)."
        )

    mime_type: str | None = None
    if payload.startswith(b"%PDF-"):
        mime_type = "application/pdf"
    elif payload.startswith(b"\xff\xd8\xff"):
        mime_type = "image/jpeg"
    elif payload.startswith(b"\x89PNG\r\n\x1a\n"):
        mime_type = "image/png"
    elif len(payload) >= 12 and payload[:4] == b"RIFF" and payload[8:12] == b"WEBP":
        mime_type = "image/webp"
    elif len(payload) >= 12 and payload[4:8] == b"ftyp" and payload[8:12] in HEIC_BRANDS:
        mime_type = "image/heic"

    if mime_type is None:
        raise FileSecurityError(
            "Formato binario no permitido. Solo se aceptan JPEG, PNG, WEBP, HEIC (iPhone) o PDF válidos."
        )

    digest = hashlib.sha256(payload).hexdigest()
    return mime_type, digest


def transcode_heic_to_jpeg_if_needed(
    payload: bytes, mime_type: str
) -> tuple[bytes, str, str]:
    """
    Si el archivo es image/heic (foto nativa de iPhone), lo transcodifica a image/jpeg de alta nitidez
    para garantizar compatibilidad universal con OCR local y previsualización <img> en todos los navegadores.
    """
    digest = hashlib.sha256(payload).hexdigest()
    if mime_type != "image/heic":
        return payload, mime_type, digest

    try:
        import io
        from PIL import Image, ImageOps
        import pillow_heif

        pillow_heif.register_heif_opener()
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(payload))).convert("RGB")
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=90)
        jpeg_bytes = out.getvalue()
        return jpeg_bytes, "image/jpeg", hashlib.sha256(jpeg_bytes).hexdigest()
    except Exception as exc:
        raise FileSecurityError(
            f"No se pudo decodificar la imagen HEIC subida: {exc}"
        ) from exc


PROJECT_FOLDER_REGEX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,63}$")


def build_safe_project_folder(nombre_proyecto: str, project_id: str) -> str:
    """
    Construye un nombre de carpeta física aislado y determinístico por proyecto
    (sin PII/Cédulas y inmune a Path Traversal), ej: 'declaracion-2026_a1b2c3d4'.
    """
    nfkd = unicodedata.normalize("NFKD", nombre_proyecto or "")
    ascii_only = "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_only).strip("-")[:36] or "proyecto"
    clean_hex = re.sub(r"[^a-f0-9]", "", (project_id or "").lower())[-8:].zfill(8)
    folder = f"{slug}_{clean_hex}"
    if not PROJECT_FOLDER_REGEX.fullmatch(folder):
        raise FileSecurityError("Nombre de carpeta de proyecto inválido.")
    return folder


def build_safe_receipt_filename(
    fecha_emision: date,
    rif_emisor: str,
    numero_factura: str,
    mime_type: str,
    project_folder: Optional[str] = None,
) -> str:
    """
    Construye la clave canónica [carpeta_proyecto/]YYYY-MM-DD_RIF_NroFactura.ext
    aislando físicamente los comprobantes de cada proyecto y bloqueando Path Traversal.
    """
    ext = MIME_TO_EXT.get(mime_type)
    if not ext:
        raise FileSecurityError(f"Tipo MIME no soportado para almacenamiento: {mime_type}")

    safe_rif = re.sub(r"[^A-Z0-9-]", "", rif_emisor.upper())
    safe_num = re.sub(r"[^A-Za-z0-9_-]", "", numero_factura.strip()) or "SINDATO"
    safe_num = safe_num[:40]
    base_name = f"{fecha_emision.isoformat()}_{safe_rif}_{safe_num}{ext}"

    if project_folder:
        clean_folder = project_folder.strip()
        if not PROJECT_FOLDER_REGEX.fullmatch(clean_folder):
            raise FileSecurityError("Carpeta de proyecto no permitida por política de seguridad.")
        return f"{clean_folder}/{base_name}"
    return base_name


class AsyncChunkReadable(Protocol):
    async def read(self, size: int = -1) -> bytes: ...


async def read_upload_stream_bounded(
    stream: AsyncChunkReadable,
    max_bytes: int = 10 * 1024 * 1024,
    chunk_size: int = 65536,
) -> bytes:
    """
    Lee un UploadFile por fragmentos de 64 KB abortando inmediatamente si supera max_bytes (SEC-02),
    evitando agotar la memoria RAM ante cargas gigantes maliciosas.
    """
    chunks: list[bytes] = []
    total = 0
    while True:
        piece = await stream.read(chunk_size)
        if not piece:
            break
        total += len(piece)
        if total > max_bytes:
            raise FileSecurityError(
                f"El archivo excede el límite máximo permitido ({max_bytes} bytes)."
            )
        chunks.append(piece)
    if total == 0:
        raise FileSecurityError("El archivo subido está vacío.")
    return b"".join(chunks)


def hash_client_ip(client_ip: str, salt: str = "factuve-rl-v1") -> str:
    """Hashea la IP con SHA-256 para rate-limiting sin almacenar PII / IPs en claro (SEC-02)."""
    normalized = (client_ip or "unknown").strip()
    return hashlib.sha256(f"{salt}:{normalized}".encode("utf-8")).hexdigest()


def verify_pin_constant_time(candidate_pin: str, expected_pin: str) -> bool:
    """Comparación en tiempo constante contra ataques de timing (SEC-01)."""
    a = hashlib.sha256(candidate_pin.encode("utf-8")).digest()
    b = hashlib.sha256(expected_pin.encode("utf-8")).digest()
    return hmac.compare_digest(a, b)


def create_signed_session_token(
    owner_id: str, secret: str, ttl_seconds: int = 86400 * 7
) -> str:
    exp = int(time.time()) + ttl_seconds
    payload = f"{owner_id}.{exp}"
    sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_signed_session_token(token: str, secret: str) -> str | None:
    """Valida firma HMAC en tiempo constante y expiración. Retorna owner_id o None."""
    if not token or not secret:
        return None
    parts = token.split(".")
    if len(parts) != 3:
        return None
    owner_id, exp_raw, recv_sig = parts
    if not exp_raw.isdigit():
        return None
    if int(exp_raw) < int(time.time()):
        return None
    payload = f"{owner_id}.{exp_raw}"
    expected_sig = hmac.new(
        secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(recv_sig, expected_sig):
        return None
    return owner_id
