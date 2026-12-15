"""AEGIS Evidence: encrypted upload, quarantine, SHA-256 verification, chain of custody, export."""

from __future__ import annotations

import base64
import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    EVIDENCE_REVIEW_ROLES,
    Principal,
    decrypt_evidence_bytes,
    encrypt_evidence_bytes,
    get_current_principal,
    require_roles,
)
from app.evidence.storage import get_storage_adapter
from app.models import ChainOfCustodyEvent, EvidenceObject

router = APIRouter(prefix="/evidence", tags=["AEGIS Evidence & Custody"])

ALLOWED_MIME_TYPES = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/webp",
        "audio/mpeg",
        "audio/mp4",
        "audio/wav",
        "video/mp4",
        "application/pdf",
        "text/plain",
        "application/json",
    }
)


def _safe_storage_path(object_key: str) -> Path:
    settings = get_settings()
    base = Path(settings.evidence_local_dir).resolve()
    base.mkdir(parents=True, exist_ok=True)
    candidate = (base / object_key).resolve()
    if base not in candidate.parents:
        raise HTTPException(status_code=400, detail="Invalid storage object key")
    return candidate


def _basic_malware_screen(data: bytes) -> bool:
    """Lightweight sandbox screen rejecting executable headers / EICAR test string."""
    eicar = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
    if eicar in data:
        return False
    if data[:2] == b"MZ" or data[:4] == b"\x7fELF":
        return False
    return True


class LegalHoldRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_evidence(
    file: UploadFile = File(...),
    incident_id: str | None = Form(default=None),
    cyber_case_id: str | None = Form(default=None),
    source_declaration: str = Form(default="USER_EXPLICIT_UPLOAD"),
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    content_type = (file.content_type or "application/octet-stream").lower()
    if content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported evidence MIME type '{content_type}'",
        )

    raw_bytes = await file.read()
    if len(raw_bytes) == 0:
        raise HTTPException(status_code=422, detail="Empty file rejected")
    if len(raw_bytes) > settings.evidence_max_bytes:
        raise HTTPException(status_code=413, detail="Evidence file exceeds maximum allowed size")

    if not _basic_malware_screen(raw_bytes):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Evidence rejected during quarantine malware screening",
        )

    safe_filename = os.path.basename(file.filename or "evidence.bin")[:200]
    ev_id = base64.urlsafe_b64encode(os.urandom(12)).decode("ascii").rstrip("=")
    object_key = f"{principal.tenant_id}_{ev_id}.enc"
    aad = f"{principal.tenant_id}|{object_key}".encode("utf-8")

    encrypted_blob, wrapped_dek, sha256_hex = encrypt_evidence_bytes(raw_bytes, aad)
    storage = get_storage_adapter()
    storage.put_object(object_key, encrypted_blob)

    ev = EvidenceObject(
        tenant_id=principal.tenant_id,
        incident_id=incident_id,
        cyber_case_id=cyber_case_id,
        uploaded_by=principal.user_id,
        original_filename=safe_filename,
        content_type=content_type,
        byte_size=len(raw_bytes),
        object_key=object_key,
        wrapped_dek_b64=base64.b64encode(wrapped_dek).decode("ascii"),
        sha256_hex=sha256_hex,
        quarantine_status="CLEAN",
        verification_state="VERIFIED",
        source_declaration=source_declaration[:200],
    )
    db.add(ev)
    await db.flush()

    db.add(
        ChainOfCustodyEvent(
            tenant_id=principal.tenant_id,
            evidence_id=ev.id,
            actor_id=principal.user_id,
            actor_role=principal.role.value,
            action="EVIDENCE_UPLOADED_AND_SEALED",
            reason="Explicit user upload encrypted with AES-256-GCM envelope key",
            digest_sha256=sha256_hex,
        )
    )
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="EVIDENCE_UPLOADED",
        resource_type="EVIDENCE",
        resource_id=ev.id,
        metadata={"sha256": sha256_hex, "byte_size": len(raw_bytes), "content_type": content_type},
    )
    await db.commit()
    return {
        "evidence_id": ev.id,
        "original_filename": ev.original_filename,
        "content_type": ev.content_type,
        "byte_size": ev.byte_size,
        "sha256_hex": ev.sha256_hex,
        "quarantine_status": ev.quarantine_status,
        "verification_state": ev.verification_state,
        "disclaimer": (
            "Cryptographic hashing verifies integrity relative to the recorded digest; "
            "it does not guarantee truth or legal admissibility."
        ),
    }


def _check_evidence_access(principal: Principal, ev: EvidenceObject) -> None:
    if ev.tenant_id != principal.tenant_id:
        raise HTTPException(status_code=404, detail="Evidence not found")
    # Platform admins & org admins do NOT receive automatic evidence access.
    if ev.uploaded_by == principal.user_id or principal.has_role(EVIDENCE_REVIEW_ROLES):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Restricted evidence access denied",
    )


@router.get("")
async def list_evidence(
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(EvidenceObject).where(
        EvidenceObject.tenant_id == principal.tenant_id,
        EvidenceObject.deleted_at.is_(None),
    )
    if not principal.has_role(EVIDENCE_REVIEW_ROLES):
        stmt = stmt.where(EvidenceObject.uploaded_by == principal.user_id)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "items": [
            {
                "id": e.id,
                "incident_id": e.incident_id,
                "cyber_case_id": e.cyber_case_id,
                "original_filename": e.original_filename,
                "content_type": e.content_type,
                "byte_size": e.byte_size,
                "sha256_hex": e.sha256_hex,
                "verification_state": e.verification_state,
                "legal_hold": e.legal_hold,
                "server_received_at": e.server_received_at.isoformat(),
            }
            for e in rows
        ]
    }


@router.post("/{evidence_id}/verify")
async def verify_evidence_integrity(
    evidence_id: str,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    ev = (
        await db.execute(
            select(EvidenceObject).where(
                EvidenceObject.id == evidence_id,
                EvidenceObject.tenant_id == principal.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if ev is None:
        raise HTTPException(status_code=404, detail="Evidence not found")
    _check_evidence_access(principal, ev)

    storage = get_storage_adapter()
    if not storage.exists(ev.object_key):
        ev.verification_state = "TAMPER_DETECTED"
        await db.commit()
        raise HTTPException(status_code=409, detail="Evidence object missing from storage")

    aad = f"{ev.tenant_id}|{ev.object_key}".encode("utf-8")
    wrapped_dek = base64.b64decode(ev.wrapped_dek_b64)
    try:
        plaintext = decrypt_evidence_bytes(storage.get_object(ev.object_key), wrapped_dek, aad)
        actual_hash = hashlib.sha256(plaintext).hexdigest()
        integrity_ok = actual_hash == ev.sha256_hex
    except Exception:
        integrity_ok = False
        actual_hash = "DECRYPTION_OR_AUTH_TAG_FAILED"

    ev.verification_state = "VERIFIED" if integrity_ok else "TAMPER_DETECTED"
    db.add(
        ChainOfCustodyEvent(
            tenant_id=ev.tenant_id,
            evidence_id=ev.id,
            actor_id=principal.user_id,
            actor_role=principal.role.value,
            action="INTEGRITY_VERIFIED" if integrity_ok else "TAMPER_DETECTED",
            reason="Manual/automated SHA-256 and AES-GCM tag verification",
            digest_sha256=actual_hash[:64],
        )
    )
    await db.commit()
    return {
        "evidence_id": ev.id,
        "integrity_verified": integrity_ok,
        "expected_sha256": ev.sha256_hex,
        "actual_sha256": actual_hash,
        "verification_state": ev.verification_state,
    }


@router.get("/{evidence_id}/manifest")
async def export_evidence_manifest(
    evidence_id: str,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    ev = (
        await db.execute(
            select(EvidenceObject).where(
                EvidenceObject.id == evidence_id,
                EvidenceObject.tenant_id == principal.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if ev is None:
        raise HTTPException(status_code=404, detail="Evidence not found")
    _check_evidence_access(principal, ev)

    custody = (
        await db.execute(
            select(ChainOfCustodyEvent)
            .where(ChainOfCustodyEvent.evidence_id == ev.id)
            .order_by(ChainOfCustodyEvent.created_at.asc())
        )
    ).scalars().all()
    db.add(
        ChainOfCustodyEvent(
            tenant_id=ev.tenant_id,
            evidence_id=ev.id,
            actor_id=principal.user_id,
            actor_role=principal.role.value,
            action="MANIFEST_EXPORTED",
            reason="Controlled manifest export",
            digest_sha256=ev.sha256_hex,
        )
    )
    await db.commit()
    return {
        "evidence_id": ev.id,
        "original_filename": ev.original_filename,
        "content_type": ev.content_type,
        "file_size_bytes": ev.byte_size,
        "sha256_hash": ev.sha256_hex,
        "source_declaration": ev.source_declaration,
        "collection_timestamp": ev.device_captured_at.isoformat() if ev.device_captured_at else None,
        "receipt_timestamp": ev.server_received_at.isoformat(),
        "export_timestamp": datetime.now(timezone.utc).isoformat(),
        "legal_hold": ev.legal_hold,
        "custody_history": [
            {
                "actor_id": c.actor_id,
                "actor_role": c.actor_role,
                "action": c.action,
                "reason": c.reason,
                "digest_sha256": c.digest_sha256,
                "timestamp": c.created_at.isoformat(),
            }
            for c in custody
        ],
        "disclaimer": (
            "Hash proves integrity relative to recorded digest, not factual truth or "
            "guaranteed legal admissibility."
        ),
    }


@router.post("/{evidence_id}/legal-hold")
async def apply_legal_hold(
    evidence_id: str,
    payload: LegalHoldRequest,
    principal: Principal = Depends(require_roles(EVIDENCE_REVIEW_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    ev = (
        await db.execute(
            select(EvidenceObject).where(
                EvidenceObject.id == evidence_id,
                EvidenceObject.tenant_id == principal.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if ev is None:
        raise HTTPException(status_code=404, detail="Evidence not found")
    ev.legal_hold = True
    ev.legal_hold_reason = payload.reason
    db.add(
        ChainOfCustodyEvent(
            tenant_id=ev.tenant_id,
            evidence_id=ev.id,
            actor_id=principal.user_id,
            actor_role=principal.role.value,
            action="LEGAL_HOLD_APPLIED",
            reason=payload.reason,
            digest_sha256=ev.sha256_hex,
        )
    )
    await record_audit(
        db,
        tenant_id=ev.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="EVIDENCE_LEGAL_HOLD_APPLIED",
        resource_type="EVIDENCE",
        resource_id=ev.id,
    )
    await db.commit()
    return {"evidence_id": ev.id, "legal_hold": True, "reason": ev.legal_hold_reason}
