"""Guardians & Consent: invite, accept, scoped time-limited grants, immediate revocation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.core.database import get_db
from app.core.security import Principal, get_current_principal
from app.models import ConsentRecord, GuardianRelationship, SharingGrant

router = APIRouter(prefix="/guardians", tags=["Guardians & Consent"])


class InviteGuardianRequest(BaseModel):
    guardian_email: EmailStr
    display_name: str = Field(min_length=2, max_length=160)
    scope: str = Field(
        default="ACTIVE_INCIDENT_ONLY",
        pattern="^(ACTIVE_INCIDENT_ONLY|JOURNEY_SESSION|CHECK_IN_ALERTS)$",
    )
    expires_in_hours: int = Field(default=168, ge=1, le=720)


class CreateShareGrantRequest(BaseModel):
    guardian_relationship_id: str
    resource_type: str = Field(pattern="^(INCIDENT|SAFETY_SESSION)$")
    resource_id: str
    scope: str = Field(default="STATUS_AND_LOCATION", pattern="^(STATUS_ONLY|STATUS_AND_LOCATION)$")
    expires_in_minutes: int = Field(default=60, ge=5, le=1440)


class RecordConsentRequest(BaseModel):
    purpose: str = Field(min_length=3, max_length=100)
    granted: bool
    policy_version: str = Field(default="0.1", max_length=32)


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


@router.post("/invite", status_code=status.HTTP_201_CREATED)
async def invite_guardian(
    payload: InviteGuardianRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    expires_at = datetime.now(timezone.utc) + timedelta(hours=payload.expires_in_hours)
    existing = (
        await db.execute(
            select(GuardianRelationship).where(
                GuardianRelationship.tenant_id == principal.tenant_id,
                GuardianRelationship.member_id == principal.user_id,
                GuardianRelationship.guardian_email == payload.guardian_email.lower(),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.scope = payload.scope
        existing.status = "PENDING_CONSENT"
        existing.expires_at = expires_at
        existing.revoked_at = None
        rel = existing
    else:
        rel = GuardianRelationship(
            tenant_id=principal.tenant_id,
            member_id=principal.user_id,
            guardian_email=payload.guardian_email.lower(),
            display_name=payload.display_name.strip(),
            scope=payload.scope,
            status="PENDING_CONSENT",
            expires_at=expires_at,
        )
        db.add(rel)
    await db.flush()
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="GUARDIAN_INVITED",
        resource_type="GUARDIAN_RELATIONSHIP",
        resource_id=rel.id,
        metadata={"scope": rel.scope},
    )
    await db.commit()
    return {
        "id": rel.id,
        "guardian_email": rel.guardian_email,
        "display_name": rel.display_name,
        "scope": rel.scope,
        "status": rel.status,
        "expires_at": rel.expires_at.isoformat(),
    }


@router.post("/{relationship_id}/accept")
async def accept_guardian_invitation(
    relationship_id: str,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    rel = (
        await db.execute(
            select(GuardianRelationship).where(
                GuardianRelationship.id == relationship_id,
                GuardianRelationship.tenant_id == principal.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if rel is None:
        raise HTTPException(status_code=404, detail="Guardian invitation not found")
    if rel.status == "REVOKED":
        raise HTTPException(status_code=403, detail="Guardian invitation has been revoked")
    if _ensure_aware(rel.expires_at) < datetime.now(timezone.utc):
        rel.status = "EXPIRED"
        await db.commit()
        raise HTTPException(status_code=410, detail="Guardian invitation has expired")

    rel.guardian_user_id = principal.user_id
    rel.status = "ACTIVE"
    rel.accepted_at = datetime.now(timezone.utc)
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="GUARDIAN_CONSENT_ACCEPTED",
        resource_type="GUARDIAN_RELATIONSHIP",
        resource_id=rel.id,
    )
    await db.commit()
    return {"id": rel.id, "status": rel.status, "accepted_at": rel.accepted_at.isoformat()}


@router.post("/{relationship_id}/revoke")
async def revoke_guardian(
    relationship_id: str,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    rel = (
        await db.execute(
            select(GuardianRelationship).where(
                GuardianRelationship.id == relationship_id,
                GuardianRelationship.tenant_id == principal.tenant_id,
                GuardianRelationship.member_id == principal.user_id,
            )
        )
    ).scalar_one_or_none()
    if rel is None:
        raise HTTPException(status_code=404, detail="Guardian relationship not found")

    now = datetime.now(timezone.utc)
    rel.status = "REVOKED"
    rel.revoked_at = now

    # Immediately revoke every active sharing grant tied to this relationship.
    grants = (
        await db.execute(
            select(SharingGrant).where(
                SharingGrant.guardian_relationship_id == rel.id,
                SharingGrant.revoked_at.is_(None),
            )
        )
    ).scalars().all()
    for g in grants:
        g.revoked_at = now

    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="GUARDIAN_REVOKED",
        resource_type="GUARDIAN_RELATIONSHIP",
        resource_id=rel.id,
        metadata={"grants_revoked": len(grants)},
    )
    await db.commit()
    return {"id": rel.id, "status": "REVOKED", "grants_revoked": len(grants)}


@router.get("")
async def list_guardians(
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(GuardianRelationship).where(
                GuardianRelationship.tenant_id == principal.tenant_id,
                GuardianRelationship.member_id == principal.user_id,
            )
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": r.id,
                "guardian_email": r.guardian_email,
                "display_name": r.display_name,
                "scope": r.scope,
                "status": r.status,
                "expires_at": r.expires_at.isoformat(),
                "revoked_at": r.revoked_at.isoformat() if r.revoked_at else None,
            }
            for r in rows
        ]
    }


@router.post("/shares", status_code=status.HTTP_201_CREATED)
async def create_sharing_grant(
    payload: CreateShareGrantRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    rel = (
        await db.execute(
            select(GuardianRelationship).where(
                GuardianRelationship.id == payload.guardian_relationship_id,
                GuardianRelationship.tenant_id == principal.tenant_id,
                GuardianRelationship.member_id == principal.user_id,
            )
        )
    ).scalar_one_or_none()
    if rel is None or rel.status != "ACTIVE" or rel.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active consented guardian relationship required before sharing",
        )

    grant = SharingGrant(
        tenant_id=principal.tenant_id,
        member_id=principal.user_id,
        guardian_relationship_id=rel.id,
        resource_type=payload.resource_type,
        resource_id=payload.resource_id,
        scope=payload.scope,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=payload.expires_in_minutes),
    )
    db.add(grant)
    await db.flush()
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="SHARING_GRANT_CREATED",
        resource_type=payload.resource_type,
        resource_id=payload.resource_id,
        metadata={"grant_id": grant.id, "scope": grant.scope},
    )
    await db.commit()
    return {
        "id": grant.id,
        "resource_type": grant.resource_type,
        "resource_id": grant.resource_id,
        "scope": grant.scope,
        "expires_at": grant.expires_at.isoformat(),
    }


@router.delete("/shares/{grant_id}")
async def revoke_sharing_grant(
    grant_id: str,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    grant = (
        await db.execute(
            select(SharingGrant).where(
                SharingGrant.id == grant_id,
                SharingGrant.tenant_id == principal.tenant_id,
                SharingGrant.member_id == principal.user_id,
            )
        )
    ).scalar_one_or_none()
    if grant is None:
        raise HTTPException(status_code=404, detail="Sharing grant not found")
    grant.revoked_at = datetime.now(timezone.utc)
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="SHARING_GRANT_REVOKED",
        resource_type=grant.resource_type,
        resource_id=grant.resource_id,
        metadata={"grant_id": grant.id},
    )
    await db.commit()
    return {"id": grant.id, "revoked_at": grant.revoked_at.isoformat()}


@router.post("/consents", status_code=status.HTTP_201_CREATED)
async def record_consent(
    payload: RecordConsentRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    rec = ConsentRecord(
        tenant_id=principal.tenant_id,
        subject_id=principal.user_id,
        purpose=payload.purpose,
        granted=payload.granted,
        policy_version=payload.policy_version,
        revoked_at=None if payload.granted else datetime.now(timezone.utc),
    )
    db.add(rec)
    await db.flush()
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="CONSENT_RECORDED",
        resource_type="CONSENT",
        resource_id=rec.id,
        metadata={"purpose": rec.purpose, "granted": rec.granted},
    )
    await db.commit()
    return {"id": rec.id, "purpose": rec.purpose, "granted": rec.granted}
