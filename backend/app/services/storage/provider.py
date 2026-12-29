from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
import time
import uuid


class ReceiptStorageProvider(ABC):
    """Abstracción desacoplada para respaldo privado de comprobantes (Local / Supabase / S3)."""

    @abstractmethod
    def stage_upload(self, payload: bytes, mime_type: str) -> str:
        """Guarda temporalmente un comprobante durante la revisión asistida y devuelve un token opaco."""

    @abstractmethod
    def read_staged(self, staged_token: str) -> bytes:
        """Lee los bytes de un archivo temporal por su token."""

    @abstractmethod
    def promote_staged(self, staged_token: str, final_key: str) -> str:
        """Mueve/promueve el archivo temporal a su clave definitiva YYYY-MM-DD_RIF_NroFactura.ext."""

    @abstractmethod
    def delete_staged(self, staged_token: str) -> None:
        """Elimina inmediatamente un archivo temporal _staged cuando la factura es rechazada o descartada."""

    @abstractmethod
    def save_receipt(self, final_key: str, payload: bytes, mime_type: str) -> str:
        """Guarda directamente un comprobante con su clave definitiva."""

    @abstractmethod
    def read_receipt(self, storage_key: str) -> bytes:
        """Recupera los bytes del comprobante respaldado."""

    @abstractmethod
    def rename_receipt(self, old_key: str, new_key: str) -> str:
        """Renombra un comprobante si cambian fecha, RIF o número durante la revisión."""

    @abstractmethod
    def delete_receipt(self, storage_key: str) -> None:
        """Elimina del almacenamiento privado un comprobante descartado o borrado."""


class LocalPrivateStorageProvider(ReceiptStorageProvider):
    """Almacenamiento privado fuera del directorio público web, con protección Path Traversal."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.staged_dir = (self.base_dir / "_staged").resolve()
        self.receipts_dir = (self.base_dir / "comprobantes").resolve()
        self.staged_dir.mkdir(parents=True, exist_ok=True)
        self.receipts_dir.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, parent: Path, name: str) -> Path:
        clean_name = Path(name).name
        if not clean_name or ".." in name or "/" in name or "\\" in name:
            raise ValueError("Clave de almacenamiento inválida.")
        candidate = (parent / clean_name).resolve()
        if candidate.parent != parent:
            raise ValueError("Acceso fuera del contenedor privado bloqueado.")
        return candidate

    def purge_expired_staged(self, max_age_seconds: int = 7200) -> int:
        """Limpia archivos temporales _staged abandonados con antigüedad > TTL (SEC-03)."""
        cutoff = time.time() - max_age_seconds
        removed = 0
        for item in self.staged_dir.glob("*.bin"):
            try:
                if item.stat().st_mtime < cutoff:
                    item.unlink()
                    removed += 1
            except OSError:
                continue
        return removed

    def stage_upload(self, payload: bytes, mime_type: str) -> str:
        self.purge_expired_staged()
        token = uuid.uuid4().hex
        target = self._safe_path(self.staged_dir, f"{token}.bin")
        target.write_bytes(payload)
        return token

    def read_staged(self, staged_token: str) -> bytes:
        target = self._safe_path(self.staged_dir, f"{staged_token}.bin")
        if not target.exists():
            raise FileNotFoundError("El comprobante temporal expiró o no existe.")
        return target.read_bytes()

    def promote_staged(self, staged_token: str, final_key: str) -> str:
        raw = self.read_staged(staged_token)
        dest = self._safe_path(self.receipts_dir, final_key)
        dest.write_bytes(raw)
        staged_file = self._safe_path(self.staged_dir, f"{staged_token}.bin")
        if staged_file.exists():
            staged_file.unlink()
        return final_key

    def delete_staged(self, staged_token: str) -> None:
        staged_file = self._safe_path(self.staged_dir, f"{staged_token}.bin")
        if staged_file.exists():
            staged_file.unlink()

    def save_receipt(self, final_key: str, payload: bytes, mime_type: str) -> str:
        dest = self._safe_path(self.receipts_dir, final_key)
        dest.write_bytes(payload)
        return final_key

    def read_receipt(self, storage_key: str) -> bytes:
        target = self._safe_path(self.receipts_dir, storage_key)
        if not target.exists():
            raise FileNotFoundError(f"Comprobante {storage_key} no encontrado.")
        return target.read_bytes()

    def rename_receipt(self, old_key: str, new_key: str) -> str:
        if old_key == new_key:
            return old_key
        old_path = self._safe_path(self.receipts_dir, old_key)
        new_path = self._safe_path(self.receipts_dir, new_key)
        if old_path.exists():
            new_path.write_bytes(old_path.read_bytes())
            old_path.unlink()
        return new_key

    def delete_receipt(self, storage_key: str) -> None:
        target = self._safe_path(self.receipts_dir, storage_key)
        if target.exists():
            target.unlink()
