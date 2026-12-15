"""Simulated monitoring partner adapter and HMAC-signed callback verification."""

from __future__ import annotations

import time
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import verify_hmac_sha256
from app.incidents.state_machine import DeliveryState
from app.models import DeliveryReceipt, Incident, Notification


async def dispatch_to_monitoring_partner(
    session: AsyncSession,
    *,
    incident: Incident,
    simulate_timeout: bool = False,
) -> dict:
    """Route incident metadata to contracted monitoring partner or local simulator.

    Hard guard prevents real emergency dispatch in non-production environments.
    """
    settings = get_settings()
    if settings.live_emergency_integrations_enabled:
        raise RuntimeError(
            "Live emergency monitoring dispatch requires verified partner adapter implementation."
        )

    if simulate_timeout or settings.monitoring_partner_simulate_timeout:
        incident.delivery_state = DeliveryState.DELIVERY_UNKNOWN.value
        notif = Notification(
            tenant_id=incident.tenant_id,
            incident_id=incident.id,
            recipient_ref="SIMULATED_MONITORING_PARTNER",
            channel="PARTNER",
            privacy_level="MINIMAL",
            message_preview=f"[SIMULATED TIMEOUT] Handoff unconfirmed for incident {incident.id[:8]}.",
            status="DELIVERY_UNKNOWN",
            is_simulated=True,
            error_detail="Partner acknowledgement timed out; operator must follow fallback SOP.",
        )
        session.add(notif)
        await session.flush()
        session.add(
            DeliveryReceipt(
                tenant_id=incident.tenant_id,
                incident_id=incident.id,
                notification_id=notif.id,
                stage=DeliveryState.DELIVERY_UNKNOWN.value,
                channel="PARTNER",
                is_simulated=True,
                detail="Partner handoff timed out; delivery outcome unknown.",
            )
        )
        await session.flush()
        return {
            "partner_mode": "SIMULATED",
            "confirmed": False,
            "delivery_state": incident.delivery_state,
            "error": "PARTNER_TIMEOUT_UNCONFIRMED",
        }

    partner_ref = f"sim-partner-{uuid.uuid4().hex[:10]}"
    if incident.delivery_state != DeliveryState.RESPONDER_ACKNOWLEDGED.value:
        incident.delivery_state = DeliveryState.TRANSPORT_ACCEPTED.value
    notif = Notification(
        tenant_id=incident.tenant_id,
        incident_id=incident.id,
        recipient_ref="SIMULATED_MONITORING_PARTNER",
        channel="PARTNER",
        privacy_level="MINIMAL",
        message_preview=f"[SIMULATED] Incident {incident.id[:8]} ({incident.severity}) transport accepted by sandbox.",
        status="TRANSPORT_ACCEPTED_SIMULATED",
        is_simulated=True,
        provider_ref=partner_ref,
    )
    session.add(notif)
    await session.flush()
    session.add(
        DeliveryReceipt(
            tenant_id=incident.tenant_id,
            incident_id=incident.id,
            notification_id=notif.id,
            stage=DeliveryState.TRANSPORT_ACCEPTED.value,
            channel="PARTNER",
            provider_ref=partner_ref,
            is_simulated=True,
            detail="Partner sandbox accepted transport request (NOT human acknowledgement).",
        )
    )
    await session.flush()
    return {
        "partner_mode": "SIMULATED",
        "confirmed": False,
        "transport_accepted": True,
        "partner_reference": partner_ref,
        "delivery_state": incident.delivery_state,
        "disclaimer": "SIMULATED TRANSPORT ONLY — not human acknowledgement or live dispatch.",
    }


router = APIRouter(prefix="/integrations", tags=["Integrations & Monitoring Partner"])


class PartnerCallbackPayload(BaseModel):
    incident_id: str
    tenant_id: str
    partner_reference: str
    status: str = Field(
        pattern="^(DELIVERY_CONFIRMED|ACKNOWLEDGED|DISPATCHED_SIMULATED|FAILED|UNCONFIRMED)$"
    )
    note: str = Field(default="", max_length=500)


@router.post("/partner/callbacks")
async def partner_callback(
    request: Request,
    payload: PartnerCallbackPayload,
    x_aegis_signature: str = Header(..., alias="X-AEGIS-Signature"),
    x_aegis_timestamp: str = Header(..., alias="X-AEGIS-Timestamp"),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    try:
        ts = int(x_aegis_timestamp)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid callback timestamp",
        ) from exc

    now = int(time.time())
    if abs(now - ts) > settings.partner_replay_window_seconds:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Partner callback outside replay window",
        )

    raw_body = await request.body()
    signed_message = f"{x_aegis_timestamp}.".encode("utf-8") + raw_body
    if not verify_hmac_sha256(
        settings.partner_callback_secret, signed_message, x_aegis_signature
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid partner callback signature",
        )

    incident = (
        await db.execute(
            select(Incident).where(
                Incident.id == payload.incident_id,
                Incident.tenant_id == payload.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    if payload.status == "ACKNOWLEDGED":
        incident.delivery_state = DeliveryState.RESPONDER_ACKNOWLEDGED.value
        receipt_stage = DeliveryState.RESPONDER_ACKNOWLEDGED.value
    elif payload.status == "DELIVERY_CONFIRMED":
        if incident.delivery_state != DeliveryState.RESPONDER_ACKNOWLEDGED.value:
            incident.delivery_state = DeliveryState.DELIVERY_CONFIRMED.value
        receipt_stage = DeliveryState.DELIVERY_CONFIRMED.value
    elif payload.status == "FAILED":
        incident.delivery_state = DeliveryState.DELIVERY_FAILED.value
        receipt_stage = DeliveryState.DELIVERY_FAILED.value
    elif payload.status == "UNCONFIRMED":
        incident.delivery_state = DeliveryState.DELIVERY_UNKNOWN.value
        receipt_stage = DeliveryState.DELIVERY_UNKNOWN.value
    else:
        receipt_stage = incident.delivery_state

    db.add(
        DeliveryReceipt(
            tenant_id=incident.tenant_id,
            incident_id=incident.id,
            stage=receipt_stage,
            channel="PARTNER_CALLBACK",
            provider_ref=payload.partner_reference,
            is_simulated=settings.simulation_mode,
            detail=payload.note or f"Verified HMAC partner callback: {payload.status}",
        )
    )

    await record_audit(
        db,
        tenant_id=incident.tenant_id,
        actor_id="partner-callback",
        actor_role="MONITORING_PARTNER",
        action=f"PARTNER_CALLBACK_{payload.status}",
        resource_type="INCIDENT",
        resource_id=incident.id,
        metadata={"partner_reference": payload.partner_reference, "is_simulated": True},
    )
    await db.commit()
    return {
        "status": "CALLBACK_ACCEPTED",
        "incident_id": incident.id,
        "delivery_state": incident.delivery_state,
    }


@router.get("/monitoring/status")
async def monitoring_status():
    settings = get_settings()
    return {
        "mode": settings.monitoring_partner_mode,
        "live_emergency_integrations_enabled": settings.live_emergency_integrations_enabled,
        "simulation_mode": settings.simulation_mode,
        "notice": (
            "Local sandbox simulator active. No live monitoring partner contract or "
            "direct emergency service dispatch is connected."
        ),
    }
