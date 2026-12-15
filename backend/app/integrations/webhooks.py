"""Webhook subscription management with SSRF protection and HMAC-SHA256 signing."""

from __future__ import annotations

import ipaddress
import time
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import Principal, Role, compute_hmac_sha256, require_roles
from app.models import WebhookSubscription

router = APIRouter(prefix="/integrations/webhooks", tags=["Integrations — Webhooks"])

WEBHOOK_ADMIN_ROLES = frozenset(
    {Role.ORGANISATION_ADMIN, Role.SECURITY_ADMIN, Role.INSTITUTIONAL_SECURITY_OFFICER}
)

BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "127.0.0.1",
        "::1",
        "metadata.google.internal",
        "169.254.169.254",
    }
)


def validate_webhook_url(raw_url: str) -> str:
    """Validate webhook target URL against SSRF (blocks non-HTTPS and private/metadata IPs)."""
    parsed = urlparse(raw_url.strip())
    if parsed.scheme.lower() != "https":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Webhook target_url must use https://",
        )
    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Webhook target_url must include a valid hostname",
        )
    if hostname in BLOCKED_HOSTNAMES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Webhook target hostname is blocked by SSRF policy",
        )
    try:
        ip = ipaddress.ip_address(hostname)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_unspecified
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Webhook target IP address is blocked by SSRF policy",
            )
    except ValueError:
        # Hostname is a DNS name rather than raw IP literal
        pass
    return raw_url.strip()


def sign_webhook_payload(raw_body: bytes, timestamp: int | None = None) -> tuple[str, str]:
    """Return (timestamp_str, hmac_sha256_hex) for outbound webhook verification."""
    ts = str(int(time.time()) if timestamp is None else timestamp)
    secret = get_settings().webhook_signing_secret
    sig = compute_hmac_sha256(secret, f"{ts}.".encode("utf-8") + raw_body)
    return ts, sig


class CreateWebhookRequest(BaseModel):
    target_url: str = Field(min_length=12, max_length=500)
    event_types: list[str] = Field(
        default_factory=lambda: ["INCIDENT_RECEIVED", "INCIDENT_ACKNOWLEDGED"]
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_webhook(
    payload: CreateWebhookRequest,
    principal: Principal = Depends(require_roles(WEBHOOK_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    safe_url = validate_webhook_url(payload.target_url)
    sub = WebhookSubscription(
        tenant_id=principal.tenant_id,
        target_url=safe_url,
        event_types_json=payload.event_types,
        is_active=True,
    )
    db.add(sub)
    await db.flush()
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="WEBHOOK_SUBSCRIPTION_CREATED",
        resource_type="WEBHOOK",
        resource_id=sub.id,
        metadata={"target_host": urlparse(safe_url).hostname},
    )
    await db.commit()
    return {
        "id": sub.id,
        "target_url": sub.target_url,
        "event_types": sub.event_types_json,
        "is_active": sub.is_active,
        "signature_header": "X-AEGIS-Signature",
        "timestamp_header": "X-AEGIS-Timestamp",
    }


@router.get("")
async def list_webhooks(
    principal: Principal = Depends(require_roles(WEBHOOK_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(WebhookSubscription).where(
                WebhookSubscription.tenant_id == principal.tenant_id
            )
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": w.id,
                "target_url": w.target_url,
                "event_types": w.event_types_json,
                "is_active": w.is_active,
                "created_at": w.created_at.isoformat(),
            }
            for w in rows
        ]
    }


@router.delete("/{webhook_id}")
async def delete_webhook(
    webhook_id: str,
    principal: Principal = Depends(require_roles(WEBHOOK_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    sub = (
        await db.execute(
            select(WebhookSubscription).where(
                WebhookSubscription.id == webhook_id,
                WebhookSubscription.tenant_id == principal.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if sub is None:
        raise HTTPException(status_code=404, detail="Webhook subscription not found")
    await db.delete(sub)
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="WEBHOOK_SUBSCRIPTION_DELETED",
        resource_type="WEBHOOK",
        resource_id=webhook_id,
    )
    await db.commit()
    return {"id": webhook_id, "deleted": True}
