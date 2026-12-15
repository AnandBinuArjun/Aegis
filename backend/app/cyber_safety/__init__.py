"""AEGIS Cyber: digital personal safety case management & specialist UK referrals."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.core.database import get_db
from app.core.security import Principal, get_current_principal
from app.models import CyberSafetyCase

router = APIRouter(prefix="/cyber-safety", tags=["AEGIS Cyber — Digital Safety"])

SAFE_GUIDANCE: dict[str, list[str]] = {
    "SUSPICIOUS_TRACKER": [
        "Do NOT confront anyone or immediately disable the device if doing so could increase your risk.",
        "Use your phone OS built-in unknown tracker alerts where supported (iOS/Android).",
        "If safe, consider seeking specialist advice before removing a suspected tracker.",
    ],
    "CYBERSTALKING": [
        "Preserve screenshots or URLs with consent before blocking accounts.",
        "Review account login activity from a safe, trusted device.",
        "Enable MFA with an authenticator app or passkey where safe.",
    ],
    "INTIMATE_IMAGE_ABUSE": [
        "Do not feel pressured to handle this alone — specialist support is available.",
        "Preserve evidence metadata safely without sharing originals unnecessarily.",
    ],
    "DEFAULT": [
        "If you are in immediate physical danger, call 999 or 112 directly.",
        "Avoid making device changes that might alert an abuser without a safety plan.",
        "AEGIS does NOT claim unrestricted OS-level stalkerware detection.",
    ],
}

UK_REFERRALS = [
    {
        "name": "National Cyber Security Centre (NCSC) Guidance",
        "url": "https://www.ncsc.gov.uk/",
        "scope": "Account security & cyber resilience guidance (UK)",
    },
    {
        "name": "Police Non-Emergency / Emergency",
        "contact": "101 (non-emergency) / 999 or 112 (immediate danger)",
        "scope": "UK public emergency services (no direct AEGIS API dispatch)",
    },
]


class CreateCyberCaseRequest(BaseModel):
    category: str = Field(
        pattern="^(CYBERSTALKING|IMPERSONATION|DOXXING|INTIMATE_IMAGE_ABUSE|SUSPICIOUS_TRACKER|HARASSMENT)$"
    )
    description: str = Field(min_length=10, max_length=2000)


@router.post("/cases", status_code=status.HTTP_201_CREATED)
async def create_cyber_case(
    payload: CreateCyberCaseRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    guidance = SAFE_GUIDANCE.get(payload.category, SAFE_GUIDANCE["DEFAULT"])
    case = CyberSafetyCase(
        tenant_id=principal.tenant_id,
        member_id=principal.user_id,
        category=payload.category,
        severity="P3",
        status="OPEN",
        description=payload.description,
        safe_guidance_json=guidance,
        referrals_json=UK_REFERRALS,
    )
    db.add(case)
    await db.flush()
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="CYBER_SAFETY_CASE_CREATED",
        resource_type="CYBER_CASE",
        resource_id=case.id,
        metadata={"category": case.category},
    )
    await db.commit()
    return {
        "id": case.id,
        "category": case.category,
        "severity": case.severity,
        "status": case.status,
        "safe_guidance": case.safe_guidance_json,
        "specialist_referrals": case.referrals_json,
        "limitations_notice": (
            "AEGIS does not scan other people's devices or guarantee detection of all stalkerware. "
            "No private content is sent to external AI services."
        ),
    }


@router.get("/cases")
async def list_my_cyber_cases(
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(CyberSafetyCase)
            .where(
                CyberSafetyCase.tenant_id == principal.tenant_id,
                CyberSafetyCase.member_id == principal.user_id,
            )
            .order_by(desc(CyberSafetyCase.created_at))
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": c.id,
                "category": c.category,
                "severity": c.severity,
                "status": c.status,
                "safe_guidance": c.safe_guidance_json,
                "specialist_referrals": c.referrals_json,
                "created_at": c.created_at.isoformat(),
            }
            for c in rows
        ]
    }
