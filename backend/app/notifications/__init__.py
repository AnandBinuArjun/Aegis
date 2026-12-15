"""Minimal privacy-preserving notification adapter (simulated locally).

Creating a notification row records TRANSPORT_ACCEPTED_SIMULATED — never human acknowledgement.
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Notification


async def send_minimal_notification(
    session: AsyncSession,
    *,
    tenant_id: str,
    incident_id: str,
    recipient_ref: str,
    channel: str,
    severity: str,
    communication_preference: str = "silent",
) -> Notification:
    """Send privacy-safe alert with NO precise location or sensitive text on lock screen."""
    settings = get_settings()
    if communication_preference == "silent":
        preview = f"AEGIS safety alert ({severity}) requires secure review in app."
    else:
        preview = f"AEGIS incident {incident_id[:8]} ({severity}) — open securely to view."

    if settings.notification_provider_mode == "simulated":
        status_value = "TRANSPORT_ACCEPTED_SIMULATED"
        is_sim = True
        provider_ref = f"sim-transport-{uuid.uuid4().hex[:12]}"
        err = None
    else:
        status_value = "DELIVERY_UNKNOWN"
        is_sim = False
        provider_ref = None
        err = "Live notification provider not configured; operator fallback required."

    notif = Notification(
        tenant_id=tenant_id,
        incident_id=incident_id,
        recipient_ref=recipient_ref,
        channel=channel,
        privacy_level="MINIMAL",
        message_preview=preview,
        status=status_value,
        is_simulated=is_sim,
        provider_ref=provider_ref,
        error_detail=err,
    )
    session.add(notif)
    await session.flush()
    return notif
