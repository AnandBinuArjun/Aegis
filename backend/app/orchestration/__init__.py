"""Deterministic rules-based severity & playbook orchestration engine.

Zero AI dependency on the critical SOS path. AI (when enabled) is strictly advisory
and can never suppress, downgrade, or auto-close an emergency incident.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import PlaybookExecution, ResponsePlaybook

# Canonical ASEP v1.0 event type -> deterministic severity
EVENT_SEVERITY_MAP: dict[str, str] = {
    "SOS_ACTIVATED": "P0",
    "DURESS_ALERT": "P0",
    "SAFETY_CHECK_MISSED": "P2",
    "DEVICE_DISCONNECTED": "P2",
    "DIGITAL_THREAT_REPORTED": "P3",
    "SAFETY_SESSION_STARTED": "P4",
    "SAFETY_SESSION_COMPLETED": "P4",
    "LOCATION_UPDATED": "P4",
    "EVIDENCE_SUBMITTED": "P4",
}

EVENT_TYPE_ALIASES: dict[str, str] = {
    "SOS": "SOS_ACTIVATED",
    "PANIC": "SOS_ACTIVATED",
}

DEFAULT_PLAYBOOKS: list[dict] = [
    {
        "code": "PB-P0-SOS",
        "title": "P0 Explicit Emergency SOS",
        "severity": "P0",
        "steps": [
            "Route immediately to active trained operator queue (no guardian wait).",
            "Display direct UK 999/112 emergency call fallback option to user.",
            "Respect user communication_preference (e.g. silent).",
            "Escalate to contracted monitoring partner if within coverage.",
            "Record acknowledgement and handoff outcome separately from server receipt.",
            "Require authorised human review before closure; never auto-close.",
        ],
    },
    {
        "code": "PB-P1-THREAT",
        "title": "P1 Credible Threat / Urgent Safeguarding",
        "severity": "P1",
        "steps": [
            "Assign priority human assessment.",
            "Do NOT contact alleged abuser or request confrontation.",
            "Offer safeguarding specialist referral and approved escalation.",
        ],
    },
    {
        "code": "PB-P2-CHECKIN",
        "title": "P2 Missed Safety Check-in",
        "severity": "P2",
        "steps": [
            "Attempt agreed safe contact method.",
            "Follow institutional check-in escalation policy.",
            "Document uncertainty; do not assume assault without evidence.",
        ],
    },
    {
        "code": "PB-P3-DIGITAL",
        "title": "P3 Digital Safety Concern",
        "severity": "P3",
        "steps": [
            "Provide safe-device guidance without alerting potential abuser.",
            "Offer UK specialist support referrals.",
            "Allow optional consent-based evidence upload.",
        ],
    },
]


def normalise_event_type(raw_event_type: str) -> tuple[str, str | None]:
    upper = raw_event_type.strip().upper()
    if upper in EVENT_TYPE_ALIASES:
        canonical = EVENT_TYPE_ALIASES[upper]
        return canonical, f"Mapped legacy alias '{upper}' -> '{canonical}'"
    return upper, None


def classify_severity(canonical_event_type: str) -> str:
    """Deterministic classification — client-supplied severity is never trusted."""
    return EVENT_SEVERITY_MAP.get(canonical_event_type, "P2")


async def seed_default_playbooks(session: AsyncSession) -> None:
    existing = (await session.execute(select(ResponsePlaybook.code))).scalars().all()
    existing_set = set(existing)
    for pb in DEFAULT_PLAYBOOKS:
        if pb["code"] not in existing_set:
            session.add(
                ResponsePlaybook(
                    code=pb["code"],
                    title=pb["title"],
                    severity=pb["severity"],
                    version=1,
                    steps_json=pb["steps"],
                    approved_by="BASELINE_TEMPLATE_REQUIRES_SAFEGUARDING_SIGNOFF",
                    is_active=True,
                )
            )
    await session.flush()


async def attach_playbook(
    session: AsyncSession,
    *,
    tenant_id: str,
    incident_id: str,
    severity: str,
) -> PlaybookExecution | None:
    pb = (
        await session.execute(
            select(ResponsePlaybook)
            .where(ResponsePlaybook.severity == severity, ResponsePlaybook.is_active.is_(True))
            .order_by(ResponsePlaybook.version.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if pb is None:
        return None
    execution = PlaybookExecution(
        tenant_id=tenant_id,
        incident_id=incident_id,
        playbook_id=pb.id,
        playbook_code=pb.code,
        status="ACTIVE",
        executed_steps_json=[{"step": s, "completed": False} for s in pb.steps_json],
    )
    session.add(execution)
    await session.flush()
    return execution


def optional_ai_advisory_summary(incident_type: str, severity: str) -> dict:
    """Isolated optional AI assistance stub. Strictly disabled by default."""
    settings = get_settings()
    if not settings.ai_features_enabled:
        return {"enabled": False, "source": "DETERMINISTIC_FALLBACK"}
    return {
        "enabled": True,
        "advisory_only": True,
        "model_version": "sandbox-stub-v0",
        "disclaimer": "Generated suggestion only. Never overrides operator or SOS routing.",
        "suggested_summary": f"Review {incident_type} classified deterministically as {severity}.",
    }
