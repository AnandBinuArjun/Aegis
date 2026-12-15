"""Multi-tenant organisation management and memberships."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.core.database import get_db
from app.core.security import Principal, Role, get_current_principal, require_roles
from app.models import Incident, Organisation, OrganisationMembership, User

router = APIRouter(prefix="/organisations", tags=["Organisations & Enterprise"])

ORG_ADMIN_ROLES = frozenset({Role.ORGANISATION_ADMIN, Role.INSTITUTIONAL_SECURITY_OFFICER})


class UpdatePolicyRequest(BaseModel):
    coverage_hours: str = Field(min_length=4, max_length=200)
    response_policy: dict = Field(default_factory=dict)


@router.get("/current")
async def get_current_organisation(
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    org = (
        await db.execute(select(Organisation).where(Organisation.id == principal.tenant_id))
    ).scalar_one_or_none()
    if org is None:
        raise HTTPException(status_code=404, detail="Organisation not found")
    return {
        "id": org.id,
        "name": org.name,
        "slug": org.slug,
        "org_type": org.org_type,
        "country_code": org.country_code,
        "region": org.region,
        "coverage_hours": org.coverage_hours,
        "response_policy": org.response_policy_json,
        "subscription_plan": org.subscription_plan,
        "is_active": org.is_active,
    }


@router.patch("/current/policy")
async def update_policy(
    payload: UpdatePolicyRequest,
    principal: Principal = Depends(require_roles(ORG_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    org = (
        await db.execute(select(Organisation).where(Organisation.id == principal.tenant_id))
    ).scalar_one()
    org.coverage_hours = payload.coverage_hours
    org.response_policy_json = payload.response_policy
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="ORG_POLICY_UPDATED",
        resource_type="ORGANISATION",
        resource_id=org.id,
    )
    await db.commit()
    return {"status": "UPDATED", "coverage_hours": org.coverage_hours}


@router.get("/current/members")
async def list_members(
    principal: Principal = Depends(
        require_roles(ORG_ADMIN_ROLES | frozenset({Role.INCIDENT_SUPERVISOR}))
    ),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(OrganisationMembership, User)
            .join(User, User.id == OrganisationMembership.user_id)
            .where(OrganisationMembership.tenant_id == principal.tenant_id)
        )
    ).all()
    return {
        "tenant_id": principal.tenant_id,
        "items": [
            {
                "membership_id": m.id,
                "user_id": u.id,
                "full_name": u.full_name,
                "email": u.email,
                "role": m.role,
                "status": m.status,
            }
            for m, u in rows
        ],
    }


@router.get("/current/analytics")
async def get_aggregated_analytics(
    principal: Principal = Depends(
        require_roles(ORG_ADMIN_ROLES | frozenset({Role.INCIDENT_SUPERVISOR, Role.COMPLIANCE_AUDITOR}))
    ),
    db: AsyncSession = Depends(get_db),
):
    """Aggregated tenant analytics only — NEVER exposes individual private locations or evidence."""
    by_severity_rows = (
        await db.execute(
            select(Incident.severity, func.count(Incident.id))
            .where(Incident.tenant_id == principal.tenant_id)
            .group_by(Incident.severity)
        )
    ).all()
    by_state_rows = (
        await db.execute(
            select(Incident.state, func.count(Incident.id))
            .where(Incident.tenant_id == principal.tenant_id)
            .group_by(Incident.state)
        )
    ).all()
    member_count = (
        await db.execute(
            select(func.count(OrganisationMembership.id)).where(
                OrganisationMembership.tenant_id == principal.tenant_id,
                OrganisationMembership.status == "ACTIVE",
            )
        )
    ).scalar_one()
    return {
        "tenant_id": principal.tenant_id,
        "privacy_notice": "Aggregated counts only; no individual locations or evidence exposed.",
        "enrolled_members": member_count,
        "incidents_by_severity": {sev: cnt for sev, cnt in by_severity_rows},
        "incidents_by_state": {st: cnt for st, cnt in by_state_rows},
    }
