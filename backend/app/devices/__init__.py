"""AEGIS Connect: device registration, capability discovery, health, Ed25519 keys, revocation."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.core.database import get_db
from app.core.security import Principal, get_current_principal
from app.models import Device

router = APIRouter(prefix="/devices", tags=["AEGIS Connect — Devices"])

ALLOWED_TIERS = {"SIMULATED", "EXPERIMENTAL", "VERIFIED"}


class RegisterDeviceRequest(BaseModel):
    device_name: str = Field(min_length=2, max_length=120)
    device_type: str = Field(
        default="SIMULATOR",
        pattern="^(IOS|ANDROID|APPLE_WATCH|WEAR_OS|BLE_BUTTON|IOT_GATEWAY|DESKTOP|PARTNER_APP|SIMULATOR)$",
    )
    integration_tier: str = Field(default="SIMULATED")
    os_version: str | None = Field(default=None, max_length=64)
    public_key_b64: str | None = Field(default=None, max_length=256)
    capabilities: dict = Field(
        default_factory=lambda: {
            "sos_button": True,
            "silent_sos": False,
            "location_optional": True,
            "background_guaranteed": False,
        }
    )


class HeartbeatRequest(BaseModel):
    battery_pct: int | None = Field(default=None, ge=0, le=100)
    connectivity_status: str = Field(default="ONLINE", max_length=32)


@router.post("", status_code=status.HTTP_201_CREATED)
async def register_device(
    payload: RegisterDeviceRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    tier = payload.integration_tier.upper()
    if tier not in ALLOWED_TIERS:
        raise HTTPException(status_code=422, detail="Invalid integration_tier")
    # Prevent clients from falsely claiming VERIFIED hardware certification.
    if tier == "VERIFIED":
        tier = "EXPERIMENTAL"

    device = Device(
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        device_name=payload.device_name,
        device_type=payload.device_type,
        integration_tier=tier,
        os_version=payload.os_version,
        public_key_b64=payload.public_key_b64,
        capabilities_json=payload.capabilities,
        last_seen_at=datetime.now(timezone.utc),
    )
    db.add(device)
    await db.flush()
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="DEVICE_REGISTERED",
        resource_type="DEVICE",
        resource_id=device.id,
        metadata={"device_type": device.device_type, "integration_tier": device.integration_tier},
    )
    await db.commit()
    return {
        "id": device.id,
        "device_name": device.device_name,
        "device_type": device.device_type,
        "integration_tier": device.integration_tier,
        "has_ed25519_key": bool(device.public_key_b64),
        "capabilities": device.capabilities_json,
        "revoked_at": None,
    }


@router.get("")
async def list_my_devices(
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(Device).where(
                Device.tenant_id == principal.tenant_id,
                Device.user_id == principal.user_id,
            )
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": d.id,
                "device_name": d.device_name,
                "device_type": d.device_type,
                "integration_tier": d.integration_tier,
                "os_version": d.os_version,
                "has_ed25519_key": bool(d.public_key_b64),
                "capabilities": d.capabilities_json,
                "battery_pct": d.battery_pct,
                "connectivity_status": d.connectivity_status,
                "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
                "revoked_at": d.revoked_at.isoformat() if d.revoked_at else None,
            }
            for d in rows
        ]
    }


@router.post("/{device_id}/heartbeat")
async def device_heartbeat(
    device_id: str,
    payload: HeartbeatRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    device = (
        await db.execute(
            select(Device).where(
                Device.id == device_id,
                Device.tenant_id == principal.tenant_id,
                Device.user_id == principal.user_id,
            )
        )
    ).scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    if device.revoked_at is not None:
        raise HTTPException(status_code=403, detail="Device has been revoked")
    device.battery_pct = payload.battery_pct
    device.connectivity_status = payload.connectivity_status
    device.last_seen_at = datetime.now(timezone.utc)
    await db.commit()
    return {"device_id": device.id, "status": "HEALTH_RECORDED"}


@router.post("/{device_id}/revoke")
async def revoke_device(
    device_id: str,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    device = (
        await db.execute(
            select(Device).where(
                Device.id == device_id,
                Device.tenant_id == principal.tenant_id,
                Device.user_id == principal.user_id,
            )
        )
    ).scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    if device.revoked_at is None:
        device.revoked_at = datetime.now(timezone.utc)
        await record_audit(
            db,
            tenant_id=principal.tenant_id,
            actor_id=principal.user_id,
            actor_role=principal.role.value,
            action="DEVICE_REVOKED",
            resource_type="DEVICE",
            resource_id=device.id,
        )
        await db.commit()
    return {"device_id": device.id, "revoked_at": device.revoked_at.isoformat()}
