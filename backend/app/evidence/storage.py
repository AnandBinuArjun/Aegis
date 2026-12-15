"""Pluggable encrypted evidence storage adapter (Local filesystem & AWS S3/KMS interface)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from fastapi import HTTPException

from app.core.config import get_settings


class EvidenceStorageAdapter(ABC):
    @abstractmethod
    def put_object(self, object_key: str, ciphertext: bytes) -> None: ...

    @abstractmethod
    def get_object(self, object_key: str) -> bytes: ...

    @abstractmethod
    def exists(self, object_key: str) -> bool: ...

    @abstractmethod
    def delete_object(self, object_key: str) -> bool: ...


class LocalEncryptedStorageAdapter(EvidenceStorageAdapter):
    def __init__(self, base_dir: str | None = None) -> None:
        self._base = Path(base_dir or get_settings().evidence_local_dir).resolve()
        self._base.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, object_key: str) -> Path:
        candidate = (self._base / object_key).resolve()
        if self._base not in candidate.parents:
            raise HTTPException(status_code=400, detail="Invalid storage object key")
        return candidate

    def put_object(self, object_key: str, ciphertext: bytes) -> None:
        self._safe_path(object_key).write_bytes(ciphertext)

    def get_object(self, object_key: str) -> bytes:
        path = self._safe_path(object_key)
        if not path.exists():
            raise FileNotFoundError(f"Evidence object '{object_key}' not found")
        return path.read_bytes()

    def exists(self, object_key: str) -> bool:
        return self._safe_path(object_key).exists()

    def delete_object(self, object_key: str) -> bool:
        path = self._safe_path(object_key)
        if path.exists():
            path.unlink()
            return True
        return False


class S3KmsStorageAdapter(EvidenceStorageAdapter):
    """Interface stub for AWS S3 + KMS SSE in eu-west-2 (London).

    Requires boto3, bucket configuration, IAM workload identity, and security review.
    """

    def __init__(self) -> None:
        raise RuntimeError(
            "S3KmsStorageAdapter is not configured in this sandbox environment. "
            "Set EVIDENCE_STORAGE_BACKEND=local for dev/test or provision AWS S3/KMS "
            "credentials and install boto3 for staging/pilot."
        )

    def put_object(self, object_key: str, ciphertext: bytes) -> None:  # pragma: no cover
        raise NotImplementedError

    def get_object(self, object_key: str) -> bytes:  # pragma: no cover
        raise NotImplementedError

    def exists(self, object_key: str) -> bool:  # pragma: no cover
        raise NotImplementedError

    def delete_object(self, object_key: str) -> bool:  # pragma: no cover
        raise NotImplementedError


def get_storage_adapter() -> EvidenceStorageAdapter:
    backend = get_settings().evidence_storage_backend
    if backend == "local":
        return LocalEncryptedStorageAdapter()
    if backend == "s3":
        return S3KmsStorageAdapter()
    raise ValueError(f"Unsupported EVIDENCE_STORAGE_BACKEND: {backend}")
