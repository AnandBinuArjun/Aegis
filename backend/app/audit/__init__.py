"""Tamper-evident hash-chained audit event logging."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.logging import correlation_id_var, redact_value
from app.core.security import AUDIT_READ_ROLES, Principal, require_roles
from app.models import AuditEvent

GENESIS_HASH = "0" * 64


def _compute_entry_hash(
    prev_hash: str,
    tenant_id: str,
    actor_id: str,
    action: str,
    resource_type: str,
    resource_id: str,
    outcome: str,
    metadata: dict[str, Any],
) -> str:
    canonical = json.dumps(
        {
            "prev_hash": prev_hash,
            "tenant_id": tenant_id,
            "actor_id": actor_id,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "outcome": outcome,
            "metadata": metadata,
        },
        sort_keys=True,
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


async def record_audit(
    session: AsyncSession,
    *,
    tenant_id: str,
    actor_id: str,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str,
    outcome: str = "SUCCESS",
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    safe_meta = {k: redact_value(k, v) for k, v in (metadata or {}).items()}
    prev_row = (
        await session.execute(
            select(AuditEvent.entry_hash)
            .where(AuditEvent.tenant_id == tenant_id)
            .order_by(desc(AuditEvent.created_at), desc(AuditEvent.id))
            .limit(1)
        )
    ).scalar_one_or_none()
    prev_hash = prev_row or GENESIS_HASH
    entry_hash = _compute_entry_hash(
        prev_hash,
        tenant_id,
        actor_id,
        action,
        resource_type,
        resource_id,
        outcome,
        safe_meta,
    )
    event = AuditEvent(
        tenant_id=tenant_id,
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        correlation_id=correlation_id_var.get(),
        metadata_json=safe_meta,
        prev_hash=prev_hash,
        entry_hash=entry_hash,
    )
    session.add(event)
    await session.flush()
    return event


router = APIRouter(prefix="/audit", tags=["Audit"])


@router.get("/events")
async def list_audit_events(
    resource_id: str | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(require_roles(AUDIT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(AuditEvent).where(AuditEvent.tenant_id == principal.tenant_id)
    if resource_id:
        stmt = stmt.where(AuditEvent.resource_id == resource_id)
    if action:
        stmt = stmt.where(AuditEvent.action == action)
    stmt = stmt.order_by(desc(AuditEvent.created_at)).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "tenant_id": principal.tenant_id,
        "count": len(rows),
        "items": [
            {
                "id": r.id,
                "actor_id": r.actor_id,
                "actor_role": r.actor_role,
                "action": r.action,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "outcome": r.outcome,
                "correlation_id": r.correlation_id,
                "metadata": r.metadata_json,
                "prev_hash": r.prev_hash,
                "entry_hash": r.entry_hash,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.get("/verify-chain")
async def verify_audit_chain(
    principal: Principal = Depends(require_roles(AUDIT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(AuditEvent)
            .where(AuditEvent.tenant_id == principal.tenant_id)
            .order_by(AuditEvent.created_at.asc(), AuditEvent.id.asc())
        )
    ).scalars().all()
    expected_prev = GENESIS_HASH
    for row in rows:
        if row.prev_hash != expected_prev:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Audit chain break detected at event {row.id}",
            )
        recomputed = _compute_entry_hash(
            row.prev_hash,
            row.tenant_id,
            row.actor_id,
            row.action,
            row.resource_type,
            row.resource_id,
            row.outcome,
            row.metadata_json,
        )
        if row.entry_hash != recomputed:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Audit entry hash mismatch at event {row.id}",
            )
        expected_prev = row.entry_hash
    return {
        "tenant_id": principal.tenant_id,
        "verified": True,
        "entries_checked": len(rows),
        "head_hash": expected_prev,
    }
