from __future__ import annotations

import httpx
from pathlib import Path
from app.services.storage.provider import (
    LocalPrivateStorageProvider,
    ReceiptStorageProvider,
    SAFE_FILE_SEG_RE,
    SAFE_FOLDER_SEG_RE,
)


def _validate_cloud_object_key(raw_key: str) -> str:
    if not raw_key or ".." in raw_key or "\\" in raw_key or raw_key.startswith("/"):
        raise ValueError("Clave de objeto Cloud inválida.")
    parts = raw_key.split("/")
    if len(parts) == 1 and SAFE_FILE_SEG_RE.fullmatch(parts[0]):
        return parts[0]
    if (
        len(parts) == 2
        and SAFE_FOLDER_SEG_RE.fullmatch(parts[0])
        and SAFE_FILE_SEG_RE.fullmatch(parts[1])
    ):
        return f"{parts[0]}/{parts[1]}"
    raise ValueError("Ruta de carpeta de proyecto Cloud inválida.")


class SupabaseCloudStorageProvider(ReceiptStorageProvider):
    """
    Adaptador Cloud para Supabase Storage (Bucket Privado `public = FALSE`).
    Utiliza almacenamiento temporal local mínimo para staging y sube el respaldo definitivo a la nube,
    preservando el prefijo de carpeta aislada por proyecto (<carpeta_proyecto>/<archivo>).
    """

    def __init__(
        self,
        *,
        supabase_url: str,
        service_role_key: str,
        bucket: str,
        staging_dir: Path,
    ) -> None:
        if not supabase_url or not service_role_key:
            raise RuntimeError("Configuración Supabase Storage incompleta (fail-closed).")
        self.base_url = supabase_url.rstrip("/")
        self.service_key = service_role_key
        self.bucket = bucket
        self._local_stage = LocalPrivateStorageProvider(staging_dir)

    def _headers(self, mime_type: str = "application/octet-stream") -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.service_key}",
            "apikey": self.service_key,
            "Content-Type": mime_type,
            "x-upsert": "true",
        }

    def stage_upload(self, payload: bytes, mime_type: str) -> str:
        return self._local_stage.stage_upload(payload, mime_type)

    def read_staged(self, staged_token: str) -> bytes:
        return self._local_stage.read_staged(staged_token)

    def promote_staged(self, staged_token: str, final_key: str) -> str:
        payload = self.read_staged(staged_token)
        saved_key = self.save_receipt(final_key, payload, "application/octet-stream")
        self._local_stage.delete_staged(staged_token)
        return saved_key

    def delete_staged(self, staged_token: str) -> None:
        self._local_stage.delete_staged(staged_token)

    def save_receipt(self, final_key: str, payload: bytes, mime_type: str) -> str:
        clean_key = _validate_cloud_object_key(final_key)
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{clean_key}"
        resp = httpx.post(url, content=payload, headers=self._headers(mime_type), timeout=20.0)
        resp.raise_for_status()
        return clean_key

    def read_receipt(self, storage_key: str) -> bytes:
        clean_key = _validate_cloud_object_key(storage_key)
        url = f"{self.base_url}/storage/v1/object/authenticated/{self.bucket}/{clean_key}"
        resp = httpx.get(url, headers=self._headers(), timeout=20.0)
        resp.raise_for_status()
        return resp.content

    def rename_receipt(self, old_key: str, new_key: str) -> str:
        clean_old = _validate_cloud_object_key(old_key)
        clean_new = _validate_cloud_object_key(new_key)
        if clean_old == clean_new:
            return clean_old
        url = f"{self.base_url}/storage/v1/object/move"
        resp = httpx.post(
            url,
            json={
                "bucketId": self.bucket,
                "sourceKey": clean_old,
                "destinationKey": clean_new,
            },
            headers=self._headers("application/json"),
            timeout=15.0,
        )
        resp.raise_for_status()
        return clean_new

    def delete_receipt(self, storage_key: str) -> None:
        clean_key = _validate_cloud_object_key(storage_key)
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{clean_key}"
        resp = httpx.delete(url, headers=self._headers(), timeout=15.0)
        if resp.status_code not in (200, 204, 404):
            resp.raise_for_status()
