"""Safe journeys and scheduled safety check-ins."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import Principal, get_current_principal
from app.incidents.state_machine import DeliveryState, IncidentState
from app.models import Incident, OutboxEvent, SafetyCheckIn, SafetySession
from app.orchestration import attach_playbook

router = APIRouter(prefix="/safety-sessions", tags=["Safety Sessions & Check-ins"])


class StartSessionRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    destination_label: str | None = Field(default=None, max_length=200)
    check_in_in_minutes: int = Field(default=30, ge=1, le=720)


class CheckInRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)
    extend_minutes: int | None = Field(default=None, ge=5, le=240)


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


@router.post("", status_code=status.HTTP_201_CREATED)
async def start_safety_session(
    payload: StartSessionRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    due = datetime.now(timezone.utc) + timedelta(minutes=payload.check_in_in_minutes)
    sess = SafetySession(
        tenant_id=principal.tenant_id,
        member_id=principal.user_id,
        title=payload.title,
        destination_label=payload.destination_label,
        status="ACTIVE",
        check_in_due_at=due,
    )
    db.add(sess)
    await db.flush()
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="SAFETY_SESSION_STARTED",
        resource_type="SAFETY_SESSION",
        resource_id=sess.id,
    )
    await db.commit()
    return {
        "id": sess.id,
        "title": sess.title,
        "destination_label": sess.destination_label,
        "status": sess.status,
        "check_in_due_at": sess.check_in_due_at.isoformat(),
    }


@router.get("")
async def list_my_sessions(
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(SafetySession)
            .where(
                SafetySession.tenant_id == principal.tenant_id,
                SafetySession.member_id == principal.user_id,
            )
            .order_by(desc(SafetySession.created_at))
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": s.id,
                "title": s.title,
                "destination_label": s.destination_label,
                "status": s.status,
                "check_in_due_at": s.check_in_due_at.isoformat(),
                "last_check_in_at": s.last_check_in_at.isoformat() if s.last_check_in_at else None,
                "linked_incident_id": s.linked_incident_id,
            }
            for s in rows
        ]
    }


@router.post("/{session_id}/check-ins")
async def record_check_in(
    session_id: str,
    payload: CheckInRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    sess = (
        await db.execute(
            select(SafetySession).where(
                SafetySession.id == session_id,
                SafetySession.tenant_id == principal.tenant_id,
                SafetySession.member_id == principal.user_id,
            )
        )
    ).scalar_one_or_none()
    if sess is None:
        raise HTTPException(status_code=404, detail="Safety session not found")
    if sess.status != "ACTIVE":
        raise HTTPException(status_code=409, detail=f"Session is '{sess.status}'")

    now = datetime.now(timezone.utc)
    ci = SafetyCheckIn(
        tenant_id=principal.tenant_id,
        session_id=sess.id,
        member_id=principal.user_id,
        status="OK",
        note=payload.note,
        recorded_at=now,
    )
    db.add(ci)
    sess.last_check_in_at = now
    if payload.extend_minutes:
        sess.check_in_due_at = now + timedelta(minutes=payload.extend_minutes)
    await db.commit()
    return {
        "check_in_id": ci.id,
        "session_id": sess.id,
        "check_in_due_at": sess.check_in_due_at.isoformat(),
        "recorded_at": now.isoformat(),
    }


@router.post("/{session_id}/complete")
async def complete_session(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    sess = (
        await db.execute(
            select(SafetySession).where(
                SafetySession.id == session_id,
                SafetySession.tenant_id == principal.tenant_id,
                SafetySession.member_id == principal.user_id,
            )
        )
    ).scalar_one_or_none()
    if sess is None:
        raise HTTPException(status_code=404, detail="Safety session not found")
    sess.status = "COMPLETED"
    sess.completed_at = datetime.now(timezone.utc)
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="SAFETY_SESSION_COMPLETED",
        resource_type="SAFETY_SESSION",
        resource_id=sess.id,
    )
    await db.commit()
    return {"id": sess.id, "status": sess.status}


@router.post("/{session_id}/evaluate-missed")
async def evaluate_missed_checkin(
    session_id: str,
    force_overdue_for_test: bool = False,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """Trigger P2 missed check-in workflow (never auto-dispatches police)."""
    settings = get_settings()
    sess = (
        await db.execute(
            select(SafetySession).where(
                SafetySession.id == session_id,
                SafetySession.tenant_id == principal.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if sess is None:
        raise HTTPException(status_code=404, detail="Safety session not found")
    if sess.status != "ACTIVE":
        return {"status": sess.status, "incident_id": sess.linked_incident_id}

    is_overdue = _ensure_aware(sess.check_in_due_at) < datetime.now(timezone.utc)
    if not is_overdue and not (force_overdue_for_test and settings.simulation_mode):
        return {"status": "STILL_WITHIN_WINDOW", "check_in_due_at": sess.check_in_due_at.isoformat()}

    incident = Incident(
        tenant_id=sess.tenant_id,
        member_id=sess.member_id,
        incident_type="SAFETY_CHECK_MISSED",
        severity="P2",
        state=IncidentState.RECEIVED.value,
        delivery_state=DeliveryState.SERVER_RECEIVED.value,
        communication_preference="text_only",
        is_simulated=settings.simulation_mode,
        summary=f"Missed check-in for session '{sess.title}' — does not assume assault.",
    )
    db.add(incident)
    await db.flush()
    await attach_playbook(db, tenant_id=sess.tenant_id, incident_id=incident.id, severity="P2")
    sess.status = "MISSED_CHECKIN"
    sess.linked_incident_id = incident.id
    db.add(
        OutboxEvent(
            tenant_id=sess.tenant_id,
            incident_id=incident.id,
            event_id=sess.id,
            topic="emergency.checkin.missed",
            payload_json={
                "incident_id": incident.id,
                "tenant_id": sess.tenant_id,
                "severity": "P2",
                "event_type": "SAFETY_CHECK_MISSED",
            },
        )
    )
    await record_audit(
        db,
        tenant_id=sess.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="MISSED_CHECKIN_ESCALATED_TO_P2",
        resource_type="INCIDENT",
        resource_id=incident.id,
    )
    await db.commit()
    return {
        "session_id": sess.id,
        "status": "MISSED_CHECKIN",
        "incident_id": incident.id,
        "severity": "P2",
        "notice": "Escalated to P2 review workflow. No automatic police dispatch performed.",
    }
