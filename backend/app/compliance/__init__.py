"""Multi-country configuration (UK active, India guarded), DSRs, and billing webhook stub."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.compliance.retention import run_evidence_retention
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import AUDIT_READ_ROLES, Principal, Role, get_current_principal, require_roles
from app.models import BillingWebhookEvent, DataSubjectRequest

router = APIRouter(tags=["Compliance, Country Config & Billing"])

COUNTRY_CONFIGS: dict[str, dict] = {
    "GB": {
        "country_code": "GB",
        "name": "United Kingdom",
        "emergency_numbers": ["999", "112"],
        "default_locale": "en-GB",
        "currency": "GBP",
        "data_protection_framework": "UK GDPR & Data Protection Act 2018",
        "data_residency_region": "eu-west-2 (AWS London)",
        "standards_for_review": ["BS 8484", "BS 9518"],
        "active_for_pilot_prep": True,
        "direct_government_api": False,
    },
    "IN": {
        "country_code": "IN",
        "name": "India",
        "emergency_numbers": ["112"],
        "default_locale": "en-IN",
        "currency": "INR",
        "data_protection_framework": "Digital Personal Data Protection Act 2023 (DPDP Act)",
        "data_residency_region": "TBD — subject to legal & infrastructure approval",
        "standards_for_review": ["ERSS / 112 stakeholder alignment"],
        "active_for_pilot_prep": False,
        "direct_government_api": False,
    },
}


@router.get("/config/countries/{country_code}")
async def get_country_config(country_code: str):
    settings = get_settings()
    code = country_code.upper()
    if code not in COUNTRY_CONFIGS:
        raise HTTPException(status_code=404, detail="Unsupported country code")
    cfg = dict(COUNTRY_CONFIGS[code])
    if code == "IN" and not settings.india_activation_enabled:
        cfg["activation_status"] = "DISABLED_PENDING_APPROVAL"
    else:
        cfg["activation_status"] = "ENABLED_FOR_SANDBOX"
    return cfg


class DSRInput(BaseModel):
    request_type: str = Field(pattern="^(ACCESS|EXPORT|ERASURE|RECTIFICATION)$")
    notes: str = Field(default="", max_length=1000)


@router.post("/compliance/dsr", status_code=status.HTTP_201_CREATED)
async def submit_data_subject_request(
    payload: DSRInput,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    dsr = DataSubjectRequest(
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        request_type=payload.request_type,
        status="SUBMITTED",
        notes=payload.notes,
    )
    db.add(dsr)
    await db.flush()
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action=f"DSR_SUBMITTED_{payload.request_type}",
        resource_type="DSR",
        resource_id=dsr.id,
    )
    await db.commit()
    return {
        "id": dsr.id,
        "request_type": dsr.request_type,
        "status": dsr.status,
        "notice": "Erasure respects active authorised legal holds.",
    }


@router.get("/compliance/dsr")
async def list_data_subject_requests(
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(DataSubjectRequest).where(DataSubjectRequest.tenant_id == principal.tenant_id)
    if not principal.has_role(AUDIT_READ_ROLES):
        stmt = stmt.where(DataSubjectRequest.user_id == principal.user_id)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "items": [
            {
                "id": r.id,
                "user_id": r.user_id,
                "request_type": r.request_type,
                "status": r.status,
                "notes": r.notes,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


class RetentionRunRequest(BaseModel):
    retention_days: int = Field(default=90, ge=0, le=3650)
    dry_run: bool = True


@router.post("/compliance/retention/run")
async def execute_retention_job(
    payload: RetentionRunRequest,
    principal: Principal = Depends(
        require_roles(frozenset({Role.COMPLIANCE_AUDITOR, Role.SECURITY_ADMIN}))
    ),
    db: AsyncSession = Depends(get_db),
):
    return await run_evidence_retention(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        retention_days=payload.retention_days,
        dry_run=payload.dry_run,
    )


class BillingWebhookPayload(BaseModel):
    provider_event_id: str = Field(min_length=4, max_length=128)
    event_type: str = Field(min_length=3, max_length=100)


@router.post("/billing/webhooks/stripe-sandbox")
async def stripe_sandbox_webhook(
    payload: BillingWebhookPayload,
    db: AsyncSession = Depends(get_db),
):
    """Idempotent billing webhook — completely decoupled from emergency ingestion."""
    existing = (
        await db.execute(
            select(BillingWebhookEvent).where(
                BillingWebhookEvent.provider_event_id == payload.provider_event_id
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return {"status": "ALREADY_PROCESSED", "provider_event_id": existing.provider_event_id}

    ev = BillingWebhookEvent(
        provider_event_id=payload.provider_event_id,
        event_type=payload.event_type,
    )
    db.add(ev)
    await db.commit()
    return {
        "status": "PROCESSED_SANDBOX",
        "provider_event_id": ev.provider_event_id,
        "safety_note": "Billing failures NEVER suspend active emergency SOS access.",
    }
