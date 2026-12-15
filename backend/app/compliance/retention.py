"""Legal-hold-aware retention evaluation & soft-deletion job.

Never deletes evidence covered by an active legal hold. Supports dry_run=True by default
so compliance reviewers can inspect candidates before any destructive action.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.evidence.storage import get_storage_adapter
from app.models import EvidenceObject


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


async def run_evidence_retention(
    session: AsyncSession,
    *,
    tenant_id: str,
    actor_id: str,
    actor_role: str,
    retention_days: int = 90,
    dry_run: bool = True,
) -> dict:
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    rows = (
        await session.execute(
            select(EvidenceObject).where(
                EvidenceObject.tenant_id == tenant_id,
                EvidenceObject.deleted_at.is_(None),
            )
        )
    ).scalars().all()

    eligible_ids: list[str] = []
    skipped_legal_hold_ids: list[str] = []
    deleted_ids: list[str] = []

    storage = get_storage_adapter() if not dry_run else None

    for ev in rows:
        if _ensure_aware(ev.server_received_at) > cutoff:
            continue
        if ev.legal_hold:
            skipped_legal_hold_ids.append(ev.id)
            continue
        eligible_ids.append(ev.id)
        if not dry_run and storage is not None:
            storage.delete_object(ev.object_key)
            ev.deleted_at = datetime.now(timezone.utc)
            deleted_ids.append(ev.id)

    await record_audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        actor_role=actor_role,
        action="RETENTION_RUN_EXECUTED" if not dry_run else "RETENTION_DRY_RUN",
        resource_type="EVIDENCE_RETENTION",
        resource_id=tenant_id,
        metadata={
            "retention_days": retention_days,
            "dry_run": dry_run,
            "eligible_count": len(eligible_ids),
            "skipped_legal_hold_count": len(skipped_legal_hold_ids),
            "deleted_count": len(deleted_ids),
        },
    )
    await session.commit()

    return {
        "tenant_id": tenant_id,
        "retention_days": retention_days,
        "dry_run": dry_run,
        "eligible_ids": eligible_ids,
        "skipped_legal_hold_ids": skipped_legal_hold_ids,
        "deleted_ids": deleted_ids,
        "notice": "Active legal holds are strictly preserved and never deleted by retention jobs.",
    }
