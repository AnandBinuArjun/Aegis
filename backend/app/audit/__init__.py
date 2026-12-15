"""Tamper-evident hash-chained audit event logging with concurrency serialisation.

- On PostgreSQL: `pg_advisory_xact_lock` serialises per-tenant appends across all workers
  until transaction commit.
- On SQLite / single-process: per-tenant `asyncio.Lock` serialises async appends.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.logging import correlation_id_var, redact_value
from app.core.security import AUDIT_READ_ROLES, Principal, require_roles
from app.models import AuditEvent

GENESIS_HASH = "0" * 64
_tenant_audit_locks: dict[str, asyncio.Lock] = {}


def _get_tenant_lock(tenant_id: str) -> asyncio.Lock:
    lock = _tenant_audit_locks.get(tenant_id)
    if lock is None:
        lock = asyncio.Lock()
        _tenant_audit_locks[tenant_id] = lock
    return lock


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


async def _record_audit_unlocked(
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
    bind = session.get_bind()
    if bind.dialect.name == "postgresql":
        await session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
            {"lock_key": f"aegis_audit_chain:{tenant_id}"},
        )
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
    async with _get_tenant_lock(tenant_id):
        return await _record_audit_unlocked(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            metadata=metadata,
        )


async def record_audit_atomic(
    session_factory,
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
    """Append and commit one audit entry under the per-tenant lock (prevents forks on SQLite)."""
    async with _get_tenant_lock(tenant_id):
        async with session_factory() as session:
            ev = await _record_audit_unlocked(
                session,
                tenant_id=tenant_id,
                actor_id=actor_id,
                actor_role=actor_role,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                outcome=outcome,
                metadata=metadata,
            )
            await session.commit()
            return ev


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
            select(AuditEvent).where(AuditEvent.tenant_id == principal.tenant_id)
        )
    ).scalars().all()
    if not rows:
        return {
            "tenant_id": principal.tenant_id,
            "verified": True,
            "entries_checked": 0,
            "head_hash": GENESIS_HASH,
        }

    # Walk cryptographic chain from GENESIS_HASH — independent of clock granularity or UUID order.
    by_prev: dict[str, list[AuditEvent]] = {}
    for row in rows:
        by_prev.setdefault(row.prev_hash, []).append(row)

    for prev_h, children in by_prev.items():
        if len(children) > 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Audit chain fork detected after prev_hash {prev_h[:12]}",
            )

    current_prev = GENESIS_HASH
    checked = 0
    visited_ids: set[str] = set()
    while current_prev in by_prev:
        row = by_prev[current_prev][0]
        if row.id in visited_ids:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Audit chain cycle detected at event {row.id}",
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
        visited_ids.add(row.id)
        current_prev = row.entry_hash
        checked += 1

    if checked != len(rows):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Audit chain disconnected: checked {checked} of {len(rows)} entries",
        )
    return {
        "tenant_id": principal.tenant_id,
        "verified": True,
        "entries_checked": checked,
        "head_hash": current_prev,
    }
