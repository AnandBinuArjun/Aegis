"""Durable transactional outbox worker with atomic claiming, leases, jittered backoff,
crash recovery, delivery receipts, and stuck-incident reconciliation."""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.incidents.state_machine import (
    INTERMEDIATE_DELIVERY_STATES,
    DeliveryState,
    IncidentState,
)
from app.models import DeliveryReceipt, Incident, OutboxEvent
from app.notifications import send_minimal_notification

DEFAULT_LEASE_SECONDS = 30


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _compute_backoff_seconds(attempts: int) -> float:
    base = min(300.0, float(2 ** min(attempts, 8)))
    jitter = random.uniform(0.0, min(1.0, base * 0.25))  # noqa: S311 — non-crypto backoff jitter
    return base + jitter


async def claim_pending_outbox_events(
    session: AsyncSession,
    *,
    worker_id: str,
    limit: int = 20,
    lease_seconds: int = DEFAULT_LEASE_SECONDS,
) -> list[OutboxEvent]:
    """Claim pending or stale-lease outbox rows atomically.

    - PostgreSQL: uses `SELECT ... FOR UPDATE SKIP LOCKED` for multi-worker concurrency.
    - SQLite: uses conditional UPDATE check-and-set per row.
    """
    now = datetime.now(timezone.utc)
    lease_until = now + timedelta(seconds=lease_seconds)
    bind = session.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    eligible_filter = or_(
        OutboxEvent.status == "PENDING",
        (OutboxEvent.status == "CLAIMED") & (OutboxEvent.lease_expires_at < now),
    )
    stmt = (
        select(OutboxEvent)
        .where(eligible_filter, OutboxEvent.next_attempt_at <= now)
        .order_by(OutboxEvent.created_at.asc())
        .limit(limit)
    )
    if is_postgres:
        stmt = stmt.with_for_update(skip_locked=True)

    candidates = (await session.execute(stmt)).scalars().all()
    claimed: list[OutboxEvent] = []

    for item in candidates:
        if is_postgres:
            item.status = "CLAIMED"
            item.lease_owner = worker_id
            item.lease_expires_at = lease_until
            item.claimed_at = now
            claimed.append(item)
        else:
            upd = (
                update(OutboxEvent)
                .where(
                    OutboxEvent.id == item.id,
                    or_(
                        OutboxEvent.status == "PENDING",
                        (OutboxEvent.status == "CLAIMED") & (OutboxEvent.lease_expires_at < now),
                    ),
                )
                .values(
                    status="CLAIMED",
                    lease_owner=worker_id,
                    lease_expires_at=lease_until,
                    claimed_at=now,
                )
                .execution_options(synchronize_session=False)
            )
            res = await session.execute(upd)
            if res.rowcount == 1:
                await session.refresh(item)
                claimed.append(item)

    if claimed:
        await session.commit()
    return claimed


async def process_pending_outbox(
    session: AsyncSession,
    *,
    limit: int = 50,
    worker_id: str | None = None,
    lease_seconds: int = DEFAULT_LEASE_SECONDS,
    simulate_queue_outage: bool = False,
) -> dict:
    """Process PENDING / expired-lease outbox rows with at-least-once semantics and receipts.

    CRITICAL: Never sets RESPONDER_ACKNOWLEDGED or claims human delivery.
    Simulated notification acceptance sets TRANSPORT_ACCEPTED only.
    """
    wid = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
    claimed = await claim_pending_outbox_events(
        session, worker_id=wid, limit=limit, lease_seconds=lease_seconds
    )

    processed = 0
    retried = 0
    dead_lettered = 0
    now = datetime.now(timezone.utc)

    for item in claimed:
        item.attempts += 1
        try:
            if simulate_queue_outage:
                raise ConnectionError("Simulated downstream queue/broker outage")

            inc = (
                await session.execute(select(Incident).where(Incident.id == item.incident_id))
            ).scalar_one_or_none()
            if inc is not None:
                # Stage 2: EVENT_QUEUED
                if inc.state == IncidentState.RECEIVED.value:
                    inc.state = IncidentState.QUEUED.value
                    inc.version += 1
                if inc.delivery_state in (
                    DeliveryState.EVENT_PERSISTED.value,
                    DeliveryState.SERVER_RECEIVED.value,
                ):
                    inc.delivery_state = DeliveryState.EVENT_QUEUED.value
                    session.add(
                        DeliveryReceipt(
                            tenant_id=inc.tenant_id,
                            incident_id=inc.id,
                            stage=DeliveryState.EVENT_QUEUED.value,
                            channel="OUTBOX_WORKER",
                            provider_ref=wid,
                            is_simulated=inc.is_simulated,
                            detail="Outbox event claimed by worker for dispatch.",
                        )
                    )

                # Stage 3: DISPATCH_ATTEMPTED
                session.add(
                    DeliveryReceipt(
                        tenant_id=inc.tenant_id,
                        incident_id=inc.id,
                        stage=DeliveryState.DISPATCH_ATTEMPTED.value,
                        channel="CONSOLE",
                        provider_ref=wid,
                        is_simulated=inc.is_simulated,
                        detail="Attempting privacy-minimal notification transport.",
                    )
                )

                notif = await send_minimal_notification(
                    session,
                    tenant_id=inc.tenant_id,
                    incident_id=inc.id,
                    recipient_ref="OPERATOR_QUEUE_SANDBOX",
                    channel="CONSOLE",
                    severity=inc.severity,
                    communication_preference=inc.communication_preference,
                )

                # Stage 4: TRANSPORT_ACCEPTED (NOT human acknowledgement!)
                if notif.status == "TRANSPORT_ACCEPTED_SIMULATED":
                    if inc.delivery_state not in (
                        DeliveryState.DELIVERY_CONFIRMED.value,
                        DeliveryState.RESPONDER_ACKNOWLEDGED.value,
                    ):
                        inc.delivery_state = DeliveryState.TRANSPORT_ACCEPTED.value
                    session.add(
                        DeliveryReceipt(
                            tenant_id=inc.tenant_id,
                            incident_id=inc.id,
                            notification_id=notif.id,
                            stage=DeliveryState.TRANSPORT_ACCEPTED.value,
                            channel=notif.channel,
                            provider_ref=notif.provider_ref,
                            is_simulated=notif.is_simulated,
                            detail=(
                                "Transport accepted (simulated). This does NOT confirm "
                                "human delivery or responder acknowledgement."
                            ),
                        )
                    )
                else:
                    inc.delivery_state = DeliveryState.DELIVERY_UNKNOWN.value
                    session.add(
                        DeliveryReceipt(
                            tenant_id=inc.tenant_id,
                            incident_id=inc.id,
                            notification_id=notif.id,
                            stage=DeliveryState.DELIVERY_UNKNOWN.value,
                            channel=notif.channel,
                            is_simulated=notif.is_simulated,
                            detail=notif.error_detail or "Unknown transport outcome.",
                        )
                    )

            item.status = "PUBLISHED"
            item.published_at = now
            item.lease_owner = None
            item.lease_expires_at = None
            item.last_error = None
            processed += 1
        except Exception as exc:
            item.last_error = str(exc)[:500]
            item.lease_owner = None
            item.lease_expires_at = None
            if item.attempts >= item.max_attempts:
                item.status = "DEAD_LETTER"
                dead_lettered += 1
            else:
                item.status = "PENDING"
                backoff_s = _compute_backoff_seconds(item.attempts)
                item.next_attempt_at = now + timedelta(seconds=backoff_s)
                retried += 1

    await session.commit()
    return {
        "worker_id": wid,
        "processed": processed,
        "retried": retried,
        "dead_lettered": dead_lettered,
        "scanned": len(claimed),
    }


async def find_stuck_incidents(
    session: AsyncSession,
    *,
    tenant_id: str,
    stale_after_seconds: int = 120,
) -> list[dict]:
    """Identify P0/P1 incidents stuck in intermediate unacknowledged delivery states."""
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=stale_after_seconds)
    rows = (
        await session.execute(
            select(Incident).where(
                Incident.tenant_id == tenant_id,
                Incident.severity.in_(["P0", "P1"]),
                Incident.acknowledged_at.is_(None),
                Incident.delivery_state.in_(list(INTERMEDIATE_DELIVERY_STATES)),
            )
        )
    ).scalars().all()

    stuck: list[dict] = []
    for inc in rows:
        if _ensure_aware(inc.opened_at) <= cutoff:
            stuck.append(
                {
                    "incident_id": inc.id,
                    "severity": inc.severity,
                    "state": inc.state,
                    "delivery_state": inc.delivery_state,
                    "age_seconds": int((datetime.now(timezone.utc) - _ensure_aware(inc.opened_at)).total_seconds()),
                    "is_simulated": inc.is_simulated,
                }
            )
    return stuck
