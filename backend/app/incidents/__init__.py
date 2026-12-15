"""AEGIS Safety Event Protocol (ASEP v1.0) ingestion, incident lifecycle, and WebSocket hub."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import correlation_id_var, get_logger
from app.core.rate_limit import rate_limiter
from app.core.security import (
    OPERATOR_ROLES,
    SUPERVISOR_ROLES,
    Principal,
    Role,
    get_current_principal,
    require_roles,
    verify_ed25519_signature,
)
from app.incidents.state_machine import DeliveryState, IncidentState, can_transition
from app.incidents.ws_security import (
    MAX_WS_MESSAGE_BYTES,
    get_ws_ticket_store,
    ws_hub,
)
from app.models import (
    DeliveryReceipt,
    Device,
    GuardianRelationship,
    Incident,
    IncidentTransition,
    LocationSample,
    Notification,
    OutboxEvent,
    PlaybookExecution,
    SafetyEvent,
    SharingGrant,
)
from app.notifications import send_minimal_notification
from app.orchestration import (
    attach_playbook,
    classify_severity,
    normalise_event_type,
    optional_ai_advisory_summary,
)

logger = get_logger("incidents")

STALE_CLOCK_THRESHOLD_SECONDS = 600  # 10 minutes


class LocationInput(BaseModel):
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    accuracy_m: float | None = Field(default=None, ge=0.0, le=50000.0)
    captured_at: datetime | None = None


class ASEPEventInput(BaseModel):
    schema_version: str = Field(default="1.0", pattern=r"^1\.\d+$")
    event_id: str | None = Field(default=None, max_length=64)
    device_id: str | None = Field(default=None, max_length=64)
    event_type: str = Field(min_length=2, max_length=64)
    trigger_source: str = Field(default="APP_BUTTON", max_length=64)
    occurred_at: datetime
    location: LocationInput | None = None
    battery_pct: int | None = Field(default=None, ge=0, le=100)
    connectivity_status: str | None = Field(default="ONLINE", max_length=32)
    communication_preference: str = Field(
        default="silent", pattern="^(silent|callback|text_only|no_preference)$"
    )
    nonce: str | None = Field(default=None, max_length=128)
    sequence_number: int | None = Field(default=None, ge=0)
    idempotency_key: str | None = Field(default=None, max_length=128)
    signature_b64: str | None = Field(default=None, max_length=512)
    summary: str | None = Field(default=None, max_length=500)


class IncidentTransitionRequest(BaseModel):
    to_state: str
    action: str = Field(min_length=2, max_length=64)
    reason: str = Field(default="", max_length=500)
    expected_version: int = Field(ge=1)


class AssignOperatorRequest(BaseModel):
    operator_id: str | None = None
    expected_version: int = Field(ge=1)
    reason: str = Field(default="Operator assignment", max_length=300)


class CancelIncidentRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=500)


class HandoffRequest(BaseModel):
    simulate_timeout: bool = False
    reason: str = Field(default="Monitoring partner escalation", max_length=300)


# WebSocket hub imported from app.incidents.ws_security (authenticated single-use tickets)


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _compute_payload_digest(payload: ASEPEventInput) -> str:
    canonical = json.dumps(
        {
            "event_type": payload.event_type.upper(),
            "device_id": payload.device_id,
            "occurred_at": _ensure_aware(payload.occurred_at).isoformat(),
            "has_location": payload.location is not None,
            "lat": round(payload.location.latitude, 6) if payload.location else None,
            "lon": round(payload.location.longitude, 6) if payload.location else None,
            "trigger_source": payload.trigger_source,
        },
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


router = APIRouter(tags=["ASEP Events & Incidents"])


@router.post("/events", status_code=status.HTTP_202_ACCEPTED)
async def submit_safety_event(
    payload: ASEPEventInput,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """Ingest an authenticated ASEP v1.0 safety event.

    Guarantees:
    - Emergency bucket rate limiting isolated from general API traffic.
    - Identity & tenant scope derived strictly from authenticated principal (never client body).
    - Idempotency deduplication (same key + same digest -> original receipt; different -> 409).
    - Replay protection via device nonce and monotonic sequence number.
    - Optional Ed25519 signature verification when device has a registered public key.
    - Atomic database commit of event + incident + transition + transactional outbox BEFORE 202.
    - Zero dependency on AI, billing, or analytics.
    """
    settings = get_settings()
    rate_limiter.check(
        key=f"emergency:{principal.tenant_id}:{principal.user_id}",
        limit=settings.rate_limit_emergency_per_minute,
        window_seconds=60,
        is_emergency=True,
    )

    idem_key = idempotency_key_header or payload.idempotency_key
    if not idem_key:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Idempotency-Key header or idempotency_key field is required",
        )

    canonical_type, alias_note = normalise_event_type(payload.event_type)
    allowed_types = {
        "SOS_ACTIVATED",
        "DURESS_ALERT",
        "SAFETY_CHECK_MISSED",
        "SAFETY_SESSION_STARTED",
        "SAFETY_SESSION_COMPLETED",
        "LOCATION_UPDATED",
        "DEVICE_DISCONNECTED",
        "DIGITAL_THREAT_REPORTED",
        "EVIDENCE_SUBMITTED",
    }
    if canonical_type not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported ASEP event_type '{payload.event_type}'",
        )

    payload_digest = _compute_payload_digest(payload)

    # 1. Idempotency check
    existing_event = (
        await db.execute(
            select(SafetyEvent).where(
                SafetyEvent.tenant_id == principal.tenant_id,
                SafetyEvent.member_id == principal.user_id,
                SafetyEvent.idempotency_key == idem_key,
            )
        )
    ).scalar_one_or_none()
    if existing_event is not None:
        if existing_event.payload_digest_sha256 != payload_digest:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency-Key reused with a different payload",
            )
        incident = (
            await db.execute(select(Incident).where(Incident.id == existing_event.incident_id))
        ).scalar_one()
        return {
            "event_id": existing_event.id,
            "incident_id": incident.id,
            "event_type": existing_event.event_type,
            "severity": incident.severity,
            "incident_state": incident.state,
            "delivery_state": incident.delivery_state,
            "received_at": existing_event.server_received_at.isoformat(),
            "idempotent_replay": True,
            "notice": "Server receipt confirmed. This does NOT indicate responder dispatch.",
        }

    # 2. Device ownership, revocation, replay & Ed25519 signature verification
    sig_verified = False
    device: Device | None = None
    if payload.device_id:
        device = (
            await db.execute(
                select(Device).where(
                    Device.id == payload.device_id,
                    Device.tenant_id == principal.tenant_id,
                    Device.user_id == principal.user_id,
                )
            )
        ).scalar_one_or_none()
        if device is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Device not registered to this user and tenant",
            )
        if device.revoked_at is not None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Device credentials have been revoked",
            )
        if payload.nonce:
            replayed = (
                await db.execute(
                    select(SafetyEvent.id).where(
                        SafetyEvent.device_id == device.id,
                        SafetyEvent.nonce == payload.nonce,
                    )
                )
            ).scalar_one_or_none()
            if replayed is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Replay detected: nonce already used by this device",
                )
        if payload.sequence_number is not None and payload.sequence_number <= device.last_sequence_number:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Replay detected: sequence_number must strictly increase",
            )
        if device.public_key_b64:
            if not payload.signature_b64:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Cryptographic signature required for this enrolled device",
                )
            signed_msg = (
                f"{canonical_type}|{device.id}|{_ensure_aware(payload.occurred_at).isoformat()}|"
                f"{payload.nonce or ''}|{idem_key}"
            ).encode("utf-8")
            if not verify_ed25519_signature(device.public_key_b64, signed_msg, payload.signature_b64):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid device Ed25519 signature",
                )
            sig_verified = True
        if payload.sequence_number is not None:
            device.last_sequence_number = payload.sequence_number
        device.last_seen_at = datetime.now(timezone.utc)
        device.battery_pct = payload.battery_pct
        device.connectivity_status = payload.connectivity_status or "ONLINE"

    # 3. Deterministic classification (never trust client severity)
    now = datetime.now(timezone.utc)
    occurred_utc = _ensure_aware(payload.occurred_at)
    stale_clock = abs((now - occurred_utc).total_seconds()) > STALE_CLOCK_THRESHOLD_SECONDS
    severity = classify_severity(canonical_type)
    ai_meta = optional_ai_advisory_summary(canonical_type, severity)

    # 4. Atomic creation of Incident + SafetyEvent + Location + Transition + Playbook + Outbox
    incident = Incident(
        tenant_id=principal.tenant_id,
        member_id=principal.user_id,
        source_device_id=device.id if device else None,
        incident_type=canonical_type,
        severity=severity,
        state=IncidentState.RECEIVED.value,
        delivery_state=DeliveryState.EVENT_PERSISTED.value,
        communication_preference=payload.communication_preference,
        is_simulated=settings.simulation_mode,
        stale_device_clock=stale_clock,
        summary=payload.summary,
        ai_suggested_severity=severity if ai_meta.get("enabled") else None,
        version=1,
    )
    db.add(incident)
    await db.flush()

    pb_exec = await attach_playbook(
        db,
        tenant_id=principal.tenant_id,
        incident_id=incident.id,
        severity=severity,
    )
    if pb_exec:
        incident.playbook_id = pb_exec.playbook_id

    safety_event = SafetyEvent(
        tenant_id=principal.tenant_id,
        incident_id=incident.id,
        member_id=principal.user_id,
        device_id=device.id if device else None,
        schema_version=payload.schema_version,
        event_type=canonical_type,
        trigger_source=payload.trigger_source,
        idempotency_key=idem_key,
        nonce=payload.nonce,
        sequence_number=payload.sequence_number,
        correlation_id=correlation_id_var.get(),
        payload_digest_sha256=payload_digest,
        signature_verified=sig_verified,
        is_simulated=settings.simulation_mode,
        device_occurred_at=occurred_utc,
        server_received_at=now,
        battery_pct=payload.battery_pct,
        connectivity_status=payload.connectivity_status,
        alias_note=alias_note,
    )
    db.add(safety_event)
    await db.flush()

    if payload.location is not None:
        freshness = "STALE" if stale_clock else "FRESH"
        db.add(
            LocationSample(
                tenant_id=principal.tenant_id,
                incident_id=incident.id,
                latitude=payload.location.latitude,
                longitude=payload.location.longitude,
                accuracy_m=payload.location.accuracy_m,
                freshness=freshness,
                captured_at=_ensure_aware(payload.location.captured_at or occurred_utc),
                received_at=now,
            )
        )

    db.add(
        IncidentTransition(
            tenant_id=principal.tenant_id,
            incident_id=incident.id,
            actor_id=principal.user_id,
            actor_role=principal.role.value,
            from_state=None,
            to_state=IncidentState.RECEIVED.value,
            action="EVENT_RECEIVED",
            reason=f"ASEP event {canonical_type} durably persisted",
            incident_version=incident.version,
        )
    )

    db.add(
        DeliveryReceipt(
            tenant_id=principal.tenant_id,
            incident_id=incident.id,
            stage=DeliveryState.EVENT_PERSISTED.value,
            channel="API_INGESTION",
            provider_ref=safety_event.id,
            is_simulated=settings.simulation_mode,
            detail="Event durably committed to database. NOT responder dispatch.",
        )
    )

    outbox = OutboxEvent(
        tenant_id=principal.tenant_id,
        incident_id=incident.id,
        event_id=safety_event.id,
        topic="emergency.incident.received",
        payload_json={
            "incident_id": incident.id,
            "tenant_id": principal.tenant_id,
            "severity": severity,
            "event_type": canonical_type,
            "communication_preference": payload.communication_preference,
            "is_simulated": settings.simulation_mode,
        },
        status="PENDING",
    )
    db.add(outbox)

    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="SAFETY_EVENT_INGESTED",
        resource_type="INCIDENT",
        resource_id=incident.id,
        metadata={
            "event_id": safety_event.id,
            "event_type": canonical_type,
            "severity": severity,
            "signature_verified": sig_verified,
            "has_location": payload.location is not None,
            "stale_device_clock": stale_clock,
            "is_simulated": settings.simulation_mode,
        },
    )

    # Durable commit BEFORE sending 202 acknowledgement
    await db.commit()

    logger.info(
        "Safety event durably committed",
        extra={
            "structured_data": {
                "incident_id": incident.id,
                "severity": severity,
                "event_type": canonical_type,
                "is_simulated": settings.simulation_mode,
            }
        },
    )

    # Non-blocking real-time UI notification (failure never affects committed receipt)
    await ws_hub.broadcast(
        principal.tenant_id,
        {
            "type": "INCIDENT_RECEIVED",
            "incident_id": incident.id,
            "severity": incident.severity,
            "incident_type": incident.incident_type,
            "state": incident.state,
            "delivery_state": incident.delivery_state,
            "is_simulated": incident.is_simulated,
        },
    )

    return {
        "event_id": safety_event.id,
        "incident_id": incident.id,
        "event_type": canonical_type,
        "severity": severity,
        "incident_state": incident.state,
        "delivery_state": incident.delivery_state,
        "signature_verified": sig_verified,
        "stale_device_clock": stale_clock,
        "is_simulated": incident.is_simulated,
        "received_at": now.isoformat(),
        "idempotent_replay": False,
        "notice": "Server receipt confirmed. This does NOT indicate responder dispatch. Call 999 or 112 in immediate danger.",
    }


@router.get("/events/{event_id}/status")
async def get_event_status(
    event_id: str,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    ev = (
        await db.execute(
            select(SafetyEvent).where(
                SafetyEvent.id == event_id,
                SafetyEvent.tenant_id == principal.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if ev is None:
        raise HTTPException(status_code=404, detail="Event not found")
    if ev.member_id != principal.user_id and not principal.has_role(OPERATOR_ROLES):
        raise HTTPException(status_code=403, detail="Not authorised to view this event")

    incident = (
        await db.execute(select(Incident).where(Incident.id == ev.incident_id))
    ).scalar_one()
    return {
        "event_id": ev.id,
        "incident_id": incident.id,
        "event_type": ev.event_type,
        "incident_state": incident.state,
        "delivery_state": incident.delivery_state,
        "server_received_at": ev.server_received_at.isoformat(),
        "acknowledged_at": incident.acknowledged_at.isoformat() if incident.acknowledged_at else None,
        "is_simulated": ev.is_simulated,
    }


@router.get("/incidents")
async def list_incidents(
    severity: str | None = Query(default=None),
    state: str | None = Query(default=None),
    since_iso: str | None = Query(default=None, description="Resynchronisation cursor: return incidents updated after this UTC ISO timestamp"),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Incident).where(Incident.tenant_id == principal.tenant_id)
    if principal.has_role(OPERATOR_ROLES):
        # Operators see tenant incident queue
        pass
    else:
        # Personal users see ONLY their own incidents (admins do not get private incident access)
        stmt = stmt.where(Incident.member_id == principal.user_id)

    if severity:
        stmt = stmt.where(Incident.severity == severity.upper())
    if state:
        stmt = stmt.where(Incident.state == state.upper())
    if since_iso:
        try:
            since_dt = _ensure_aware(datetime.fromisoformat(since_iso.replace("Z", "+00:00")))
            stmt = stmt.where(Incident.updated_at >= since_dt)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="since_iso must be a valid ISO-8601 timestamp",
            ) from exc

    rows = (await db.execute(stmt.order_by(desc(Incident.opened_at)).limit(limit))).scalars().all()
    return {
        "tenant_id": principal.tenant_id,
        "count": len(rows),
        "items": [
            {
                "id": inc.id,
                "incident_type": inc.incident_type,
                "severity": inc.severity,
                "state": inc.state,
                "delivery_state": inc.delivery_state,
                "communication_preference": inc.communication_preference,
                "assigned_operator_id": inc.assigned_operator_id,
                "is_simulated": inc.is_simulated,
                "cancellation_requested": inc.cancellation_requested,
                "stale_device_clock": inc.stale_device_clock,
                "version": inc.version,
                "opened_at": inc.opened_at.isoformat(),
                "acknowledged_at": inc.acknowledged_at.isoformat() if inc.acknowledged_at else None,
            }
            for inc in rows
        ],
    }


async def _check_incident_read_access(
    db: AsyncSession, principal: Principal, incident: Incident
) -> None:
    if incident.tenant_id != principal.tenant_id:
        raise HTTPException(status_code=404, detail="Incident not found")
    if incident.member_id == principal.user_id:
        return
    if principal.has_role(OPERATOR_ROLES):
        return
    # Guardians require an active, unrevoked, unexpired SharingGrant.
    if principal.role == Role.GUARDIAN:
        now = datetime.now(timezone.utc)
        rows = (
            await db.execute(
                select(SharingGrant, GuardianRelationship)
                .join(
                    GuardianRelationship,
                    GuardianRelationship.id == SharingGrant.guardian_relationship_id,
                )
                .where(
                    SharingGrant.tenant_id == principal.tenant_id,
                    SharingGrant.resource_type == "INCIDENT",
                    SharingGrant.resource_id == incident.id,
                    SharingGrant.revoked_at.is_(None),
                    GuardianRelationship.guardian_user_id == principal.user_id,
                    GuardianRelationship.status == "ACTIVE",
                    GuardianRelationship.revoked_at.is_(None),
                )
            )
        ).all()
        for grant, rel in rows:
            if _ensure_aware(grant.expires_at) > now and _ensure_aware(rel.expires_at) > now:
                return
    raise HTTPException(status_code=403, detail="Not authorised to access this incident")


@router.get("/incidents/{incident_id}")
async def get_incident_detail(
    incident_id: str,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    incident = (
        await db.execute(
            select(Incident).where(
                Incident.id == incident_id,
                Incident.tenant_id == principal.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    await _check_incident_read_access(db, principal, incident)

    transitions = (
        await db.execute(
            select(IncidentTransition)
            .where(IncidentTransition.incident_id == incident.id)
            .order_by(IncidentTransition.created_at.asc())
        )
    ).scalars().all()
    latest_loc = (
        await db.execute(
            select(LocationSample)
            .where(LocationSample.incident_id == incident.id)
            .order_by(desc(LocationSample.received_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    playbooks = (
        await db.execute(
            select(PlaybookExecution).where(PlaybookExecution.incident_id == incident.id)
        )
    ).scalars().all()
    notifications = (
        await db.execute(
            select(Notification)
            .where(Notification.incident_id == incident.id)
            .order_by(desc(Notification.created_at))
        )
    ).scalars().all()
    receipts = (
        await db.execute(
            select(DeliveryReceipt)
            .where(DeliveryReceipt.incident_id == incident.id)
            .order_by(DeliveryReceipt.recorded_at.asc())
        )
    ).scalars().all()

    return {
        "id": incident.id,
        "tenant_id": incident.tenant_id,
        "member_id": incident.member_id,
        "incident_type": incident.incident_type,
        "severity": incident.severity,
        "state": incident.state,
        "delivery_state": incident.delivery_state,
        "communication_preference": incident.communication_preference,
        "assigned_operator_id": incident.assigned_operator_id,
        "is_simulated": incident.is_simulated,
        "cancellation_requested": incident.cancellation_requested,
        "stale_device_clock": incident.stale_device_clock,
        "summary": incident.summary,
        "version": incident.version,
        "opened_at": incident.opened_at.isoformat(),
        "acknowledged_at": incident.acknowledged_at.isoformat() if incident.acknowledged_at else None,
        "resolved_at": incident.resolved_at.isoformat() if incident.resolved_at else None,
        "closed_at": incident.closed_at.isoformat() if incident.closed_at else None,
        "latest_location": (
            {
                "latitude": latest_loc.latitude,
                "longitude": latest_loc.longitude,
                "accuracy_m": latest_loc.accuracy_m,
                "freshness": latest_loc.freshness,
                "captured_at": latest_loc.captured_at.isoformat(),
            }
            if latest_loc
            else None
        ),
        "playbooks": [
            {
                "code": p.playbook_code,
                "status": p.status,
                "steps": p.executed_steps_json,
            }
            for p in playbooks
        ],
        "notifications": [
            {
                "id": n.id,
                "channel": n.channel,
                "recipient_ref": n.recipient_ref,
                "privacy_level": n.privacy_level,
                "message_preview": n.message_preview,
                "status": n.status,
                "is_simulated": n.is_simulated,
                "error_detail": n.error_detail,
            }
            for n in notifications
        ],
        "delivery_receipts": [
            {
                "id": r.id,
                "stage": r.stage,
                "channel": r.channel,
                "provider_ref": r.provider_ref,
                "is_simulated": r.is_simulated,
                "detail": r.detail,
                "recorded_at": r.recorded_at.isoformat(),
            }
            for r in receipts
        ],
        "timeline": [
            {
                "id": t.id,
                "actor_id": t.actor_id,
                "actor_role": t.actor_role,
                "from_state": t.from_state,
                "to_state": t.to_state,
                "action": t.action,
                "reason": t.reason,
                "version": t.incident_version,
                "created_at": t.created_at.isoformat(),
            }
            for t in transitions
        ],
    }


@router.post("/incidents/{incident_id}/acknowledgements")
async def acknowledge_incident(
    incident_id: str,
    expected_version: int = Query(default=1, ge=1),
    principal: Principal = Depends(require_roles(OPERATOR_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    incident = (
        await db.execute(
            select(Incident).where(
                Incident.id == incident_id,
                Incident.tenant_id == principal.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    if incident.version != expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Version conflict: expected {expected_version}, current {incident.version}",
        )
    if not can_transition(incident.state, IncidentState.ACKNOWLEDGED.value):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot acknowledge incident in state '{incident.state}'",
        )

    prev = incident.state
    now = datetime.now(timezone.utc)
    incident.state = IncidentState.ACKNOWLEDGED.value
    incident.delivery_state = DeliveryState.RESPONDER_ACKNOWLEDGED.value
    incident.assigned_operator_id = principal.user_id
    incident.acknowledged_at = now
    incident.version += 1

    db.add(
        IncidentTransition(
            tenant_id=incident.tenant_id,
            incident_id=incident.id,
            actor_id=principal.user_id,
            actor_role=principal.role.value,
            from_state=prev,
            to_state=incident.state,
            action="OPERATOR_ACKNOWLEDGED",
            reason="Authorised operator acknowledged incident",
            incident_version=incident.version,
        )
    )
    db.add(
        DeliveryReceipt(
            tenant_id=incident.tenant_id,
            incident_id=incident.id,
            stage=DeliveryState.RESPONDER_ACKNOWLEDGED.value,
            channel="CONSOLE",
            provider_ref=principal.user_id,
            is_simulated=incident.is_simulated,
            detail="Explicit human operator acknowledgement recorded.",
        )
    )
    await record_audit(
        db,
        tenant_id=incident.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="INCIDENT_ACKNOWLEDGED",
        resource_type="INCIDENT",
        resource_id=incident.id,
        metadata={"version": incident.version},
    )
    await db.commit()
    await ws_hub.broadcast(
        principal.tenant_id,
        {
            "type": "INCIDENT_UPDATED",
            "incident_id": incident.id,
            "state": incident.state,
            "delivery_state": incident.delivery_state,
            "version": incident.version,
        },
    )
    return {
        "incident_id": incident.id,
        "state": incident.state,
        "delivery_state": incident.delivery_state,
        "assigned_operator_id": incident.assigned_operator_id,
        "version": incident.version,
        "acknowledged_at": now.isoformat(),
    }


@router.post("/incidents/{incident_id}/assign")
async def assign_operator(
    incident_id: str,
    payload: AssignOperatorRequest,
    principal: Principal = Depends(require_roles(SUPERVISOR_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    incident = (
        await db.execute(
            select(Incident).where(
                Incident.id == incident_id,
                Incident.tenant_id == principal.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    if incident.version != payload.expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Version conflict: expected {payload.expected_version}, current {incident.version}",
        )
    incident.assigned_operator_id = payload.operator_id or principal.user_id
    incident.version += 1
    db.add(
        IncidentTransition(
            tenant_id=incident.tenant_id,
            incident_id=incident.id,
            actor_id=principal.user_id,
            actor_role=principal.role.value,
            from_state=incident.state,
            to_state=incident.state,
            action="OPERATOR_ASSIGNED",
            reason=payload.reason,
            incident_version=incident.version,
        )
    )
    await record_audit(
        db,
        tenant_id=incident.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="INCIDENT_ASSIGNED",
        resource_type="INCIDENT",
        resource_id=incident.id,
        metadata={"assigned_operator_id": incident.assigned_operator_id},
    )
    await db.commit()
    return {
        "incident_id": incident.id,
        "assigned_operator_id": incident.assigned_operator_id,
        "version": incident.version,
    }


@router.post("/incidents/{incident_id}/actions")
async def transition_incident(
    incident_id: str,
    payload: IncidentTransitionRequest,
    principal: Principal = Depends(require_roles(OPERATOR_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    incident = (
        await db.execute(
            select(Incident).where(
                Incident.id == incident_id,
                Incident.tenant_id == principal.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    if incident.version != payload.expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Version conflict: expected {payload.expected_version}, current {incident.version}",
        )
    target = payload.to_state.upper()
    if not can_transition(incident.state, target):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid transition '{incident.state}' -> '{target}'",
        )
    if target == IncidentState.CLOSED.value and incident.severity == "P0":
        if not principal.has_role(SUPERVISOR_ROLES):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Closing a P0 critical incident requires Senior Operator or Supervisor review",
            )

    prev = incident.state
    now = datetime.now(timezone.utc)
    incident.state = target
    incident.version += 1
    if target == IncidentState.RESOLVED.value:
        incident.resolved_at = now
    elif target == IncidentState.CLOSED.value:
        incident.closed_at = now
    elif target == IncidentState.REVIEWED.value:
        incident.reviewed_at = now

    db.add(
        IncidentTransition(
            tenant_id=incident.tenant_id,
            incident_id=incident.id,
            actor_id=principal.user_id,
            actor_role=principal.role.value,
            from_state=prev,
            to_state=target,
            action=payload.action,
            reason=payload.reason,
            incident_version=incident.version,
        )
    )
    await record_audit(
        db,
        tenant_id=incident.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action=f"INCIDENT_TRANSITION_{target}",
        resource_type="INCIDENT",
        resource_id=incident.id,
        metadata={"from": prev, "to": target, "action": payload.action, "version": incident.version},
    )
    await db.commit()
    await ws_hub.broadcast(
        principal.tenant_id,
        {
            "type": "INCIDENT_UPDATED",
            "incident_id": incident.id,
            "state": incident.state,
            "delivery_state": incident.delivery_state,
            "version": incident.version,
        },
    )
    return {
        "incident_id": incident.id,
        "from_state": prev,
        "to_state": incident.state,
        "version": incident.version,
    }


@router.post("/incidents/{incident_id}/cancel-request")
async def request_cancellation(
    incident_id: str,
    payload: CancelIncidentRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """Cancellation is recorded as a NEW audited event — never deletes or auto-closes a P0 alert."""
    incident = (
        await db.execute(
            select(Incident).where(
                Incident.id == incident_id,
                Incident.tenant_id == principal.tenant_id,
                Incident.member_id == principal.user_id,
            )
        )
    ).scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    incident.cancellation_requested = True
    incident.version += 1
    db.add(
        IncidentTransition(
            tenant_id=incident.tenant_id,
            incident_id=incident.id,
            actor_id=principal.user_id,
            actor_role=principal.role.value,
            from_state=incident.state,
            to_state=incident.state,
            action="CANCELLATION_REQUESTED_BY_MEMBER",
            reason=payload.reason,
            incident_version=incident.version,
        )
    )
    await record_audit(
        db,
        tenant_id=incident.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="INCIDENT_CANCELLATION_REQUESTED",
        resource_type="INCIDENT",
        resource_id=incident.id,
        metadata={"note": "Requires operator coercion review before closure"},
    )
    await db.commit()
    return {
        "incident_id": incident.id,
        "state": incident.state,
        "cancellation_requested": True,
        "notice": "Alert retained for operator review. Critical incidents do not auto-close.",
    }


@router.post("/incidents/{incident_id}/handoff")
async def request_partner_handoff(
    incident_id: str,
    payload: HandoffRequest,
    principal: Principal = Depends(require_roles(OPERATOR_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    incident = (
        await db.execute(
            select(Incident).where(
                Incident.id == incident_id,
                Incident.tenant_id == principal.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    from app.integrations import dispatch_to_monitoring_partner

    result = await dispatch_to_monitoring_partner(
        db, incident=incident, simulate_timeout=payload.simulate_timeout
    )
    await send_minimal_notification(
        db,
        tenant_id=incident.tenant_id,
        incident_id=incident.id,
        recipient_ref="CONSOLE_OPERATORS",
        channel="CONSOLE",
        severity=incident.severity,
        communication_preference=incident.communication_preference,
    )
    await record_audit(
        db,
        tenant_id=incident.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="PARTNER_HANDOFF_REQUESTED",
        resource_type="INCIDENT",
        resource_id=incident.id,
        outcome="SUCCESS" if result["confirmed"] else "UNCONFIRMED",
        metadata=result,
    )
    await db.commit()
    return result


@router.websocket("/ws/command/{tenant_id}")
async def command_websocket(ws: WebSocket, tenant_id: str):
    """Authenticated, origin-checked, tenant-isolated operator WebSocket.

    Rejects connection BEFORE ws.accept() if:
    - Origin header is present and not in CORS_ALLOWED_ORIGINS.
    - Single-use ticket is missing, expired, or already consumed.
    - Ticket tenant_id does not match requested tenant_id.
    - Role is not an authorised operator role.
    - Auth session has been revoked or user/membership is inactive.
    - Connection limit per tenant/user is exceeded.
    """
    settings = get_settings()
    origin = ws.headers.get("origin")
    if origin and origin not in settings.cors_origins_list:
        await ws.close(code=1008, reason="Origin not allowed")
        return

    ticket = get_ws_ticket_store().consume(ws.query_params.get("ticket"))
    if ticket is None:
        await ws.close(code=1008, reason="Valid single-use ws ticket required")
        return

    if ticket.tenant_id != tenant_id:
        await ws.close(code=1008, reason="Cross-tenant subscription denied")
        return

    try:
        role = Role(ticket.role)
    except ValueError:
        await ws.close(code=1008, reason="Invalid role")
        return
    if role not in OPERATOR_ROLES:
        await ws.close(code=1008, reason="Operator role required")
        return

    from app.core.database import get_session_factory
    from app.models import AuthSession, OrganisationMembership, User

    factory = get_session_factory()
    async with factory() as session:
        auth_sess = (
            await session.execute(select(AuthSession).where(AuthSession.id == ticket.session_id))
        ).scalar_one_or_none()
        if auth_sess is None or auth_sess.revoked_at is not None:
            await ws.close(code=1008, reason="Session revoked")
            return
        user = (
            await session.execute(select(User).where(User.id == ticket.user_id))
        ).scalar_one_or_none()
        if user is None or user.status != "ACTIVE":
            await ws.close(code=1008, reason="User inactive")
            return
        mem = (
            await session.execute(
                select(OrganisationMembership).where(
                    OrganisationMembership.tenant_id == ticket.tenant_id,
                    OrganisationMembership.user_id == ticket.user_id,
                    OrganisationMembership.status == "ACTIVE",
                )
            )
        ).scalar_one_or_none()
        if mem is None:
            await ws.close(code=1008, reason="Membership inactive")
            return

    if not ws_hub.can_connect(ticket.tenant_id, ticket.user_id):
        await ws.close(code=1008, reason="Connection limit exceeded")
        return

    await ws.accept()
    conn = ws_hub.register(ws, ticket.tenant_id, ticket.user_id, ticket.session_id)
    try:
        while True:
            text_msg = await ws.receive_text()
            if len(text_msg.encode("utf-8")) > MAX_WS_MESSAGE_BYTES:
                await ws.close(code=1009, reason="Message too large")
                break
            if text_msg.strip().lower() == "ping":
                await ws.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        ws_hub.disconnect(conn)
