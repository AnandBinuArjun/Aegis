"""Durable transactional outbox worker with retries and dead-letter handling."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.incidents.state_machine import DeliveryState, IncidentState
from app.models import Incident, OutboxEvent
from app.notifications import send_minimal_notification


async def process_pending_outbox(
    session: AsyncSession,
    *,
    limit: int = 50,
    simulate_queue_outage: bool = False,
) -> dict:
    """Process PENDING outbox records idempotently.

    If queue/provider fails, records stay PENDING with exponential backoff and move
    to DEAD_LETTER after max_attempts so no accepted SOS event is silently dropped.
    """
    now = datetime.now(timezone.utc)
    rows = (
        await session.execute(
            select(OutboxEvent)
            .where(
                OutboxEvent.status == "PENDING",
                OutboxEvent.next_attempt_at <= now,
            )
            .order_by(OutboxEvent.created_at.asc())
            .limit(limit)
        )
    ).scalars().all()

    processed = 0
    retried = 0
    dead_lettered = 0

    for item in rows:
        item.attempts += 1
        try:
            if simulate_queue_outage:
                raise ConnectionError("Simulated downstream queue/broker outage")

            inc = (
                await session.execute(select(Incident).where(Incident.id == item.incident_id))
            ).scalar_one_or_none()
            if inc is not None:
                if inc.state == IncidentState.RECEIVED.value:
                    inc.state = IncidentState.QUEUED.value
                    inc.version += 1
                if inc.delivery_state == DeliveryState.SERVER_RECEIVED.value:
                    inc.delivery_state = DeliveryState.RESPONDER_NOTIFIED.value
                await send_minimal_notification(
                    session,
                    tenant_id=inc.tenant_id,
                    incident_id=inc.id,
                    recipient_ref="OPERATOR_QUEUE_SANDBOX",
                    channel="CONSOLE",
                    severity=inc.severity,
                    communication_preference=inc.communication_preference,
                )

            item.status = "PUBLISHED"
            item.published_at = now
            item.last_error = None
            processed += 1
        except Exception as exc:
            item.last_error = str(exc)[:500]
            if item.attempts >= item.max_attempts:
                item.status = "DEAD_LETTER"
                dead_lettered += 1
            else:
                backoff_seconds = min(300, 2 ** item.attempts)
                item.next_attempt_at = now + timedelta(seconds=backoff_seconds)
                retried += 1

    await session.commit()
    return {
        "processed": processed,
        "retried": retried,
        "dead_lettered": dead_lettered,
        "scanned": len(rows),
    }
