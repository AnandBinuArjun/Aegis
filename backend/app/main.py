"""AEGIS HUMAN FastAPI modular monolith entrypoint."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import router as audit_router
from app.compliance import router as compliance_router
from app.core.config import get_settings
from app.core.database import Base, get_db, get_engine, get_session_factory
from app.core.logging import configure_logging, correlation_id_var, get_logger
from app.core.redis_client import (
    close_redis_client,
    configure_redis_backends,
    get_redis_health,
    start_redis_subscriber,
    stop_redis_subscriber,
)
from app.core.security import OPERATOR_ROLES, Principal, require_roles
from app.cyber_safety import router as cyber_router
from app.devices import router as devices_router
from app.evidence import router as evidence_router
from app.guardians import router as guardians_router
from app.identity import router as identity_router
from app.incidents import router as incidents_router
from app.integrations import router as integrations_router
from app.integrations.webhooks import router as webhooks_router
from app.models import Incident, OutboxEvent
from app.orchestration import seed_default_playbooks
from app.organisations import router as organisations_router
from app.safety_sessions import router as safety_sessions_router
from app.seed import seed_synthetic_data
from workers.outbox_worker import find_stuck_incidents, process_pending_outbox

logger = get_logger("main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging("DEBUG" if settings.debug else "INFO")
    engine = get_engine()
    is_sqlite = settings.database_url.startswith("sqlite")
    if (is_sqlite and settings.environment in ("local", "test")) or settings.auto_create_schema:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    factory = get_session_factory(engine)
    async with factory() as session:
        if is_sqlite and settings.environment in ("local", "test"):
            await seed_default_playbooks(session)
        if is_sqlite and settings.environment == "local":
            await seed_synthetic_data(session)
        await session.commit()
    configure_redis_backends()
    await start_redis_subscriber()
    logger.info(
        "AEGIS HUMAN API started",
        extra={
            "structured_data": {
                "environment": settings.environment,
                "live_emergency_enabled": settings.live_emergency_integrations_enabled,
                "simulation_mode": settings.simulation_mode,
                "ai_features_enabled": settings.ai_features_enabled,
                "india_activation_enabled": settings.india_activation_enabled,
            }
        },
    )
    yield
    await stop_redis_subscriber()
    close_redis_client()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "AEGIS HUMAN — Human Safety Intelligence & Response Network API. "
            "Proposed engineering baseline (sandbox/simulated only). "
            "Not validated for live emergency use. Direct emergency calling (999/112) must remain available."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Correlation-ID", "X-AEGIS-Signature", "X-AEGIS-Timestamp"],
    )

    @app.middleware("http")
    async def security_and_correlation_middleware(request: Request, call_next):
        cid = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        token = correlation_id_var.set(cid)
        try:
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = cid
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response.headers["Cache-Control"] = "no-store"
            return response
        finally:
            correlation_id_var.reset(token)

    @app.get("/health", tags=["System"])
    async def health():
        return {
            "status": "ok",
            "service": settings.app_name,
            "version": settings.app_version,
            "environment": settings.environment,
            "simulation_mode": settings.simulation_mode,
            "live_emergency_integrations_enabled": settings.live_emergency_integrations_enabled,
        }

    @app.get("/ready", tags=["System"])
    async def ready(db: AsyncSession = Depends(get_db)):
        try:
            await db.execute(text("SELECT 1"))
            pending_outbox = (
                await db.execute(
                    select(func.count(OutboxEvent.id)).where(OutboxEvent.status == "PENDING")
                )
            ).scalar_one()
            dead_letter = (
                await db.execute(
                    select(func.count(OutboxEvent.id)).where(OutboxEvent.status == "DEAD_LETTER")
                )
            ).scalar_one()
            return {
                "status": "ready",
                "database": "connected",
                "outbox_pending": pending_outbox,
                "outbox_dead_letter": dead_letter,
                "ai_features_enabled": settings.ai_features_enabled,
                **get_redis_health(),
            }
        except Exception:
            return JSONResponse(
                status_code=503,
                content={"status": "unavailable", "database": "error"},
            )

    @app.get(f"{settings.api_prefix}/system/metrics", tags=["System"])
    async def system_metrics(
        principal: Principal = Depends(require_roles(OPERATOR_ROLES)),
        db: AsyncSession = Depends(get_db),
    ):
        total_incidents = (
            await db.execute(
                select(func.count(Incident.id)).where(Incident.tenant_id == principal.tenant_id)
            )
        ).scalar_one()
        unack_p0 = (
            await db.execute(
                select(func.count(Incident.id)).where(
                    Incident.tenant_id == principal.tenant_id,
                    Incident.severity == "P0",
                    Incident.acknowledged_at.is_(None),
                )
            )
        ).scalar_one()
        pending_outbox = (
            await db.execute(
                select(func.count(OutboxEvent.id)).where(
                    OutboxEvent.tenant_id == principal.tenant_id,
                    OutboxEvent.status == "PENDING",
                )
            )
        ).scalar_one()
        return {
            "tenant_id": principal.tenant_id,
            "total_incidents": total_incidents,
            "unacknowledged_p0_count": unack_p0,
            "outbox_pending_count": pending_outbox,
            "simulation_mode": settings.simulation_mode,
        }

    @app.post(f"{settings.api_prefix}/system/outbox/process", tags=["System"])
    async def trigger_outbox_processing(
        principal: Principal = Depends(require_roles(OPERATOR_ROLES)),
        db: AsyncSession = Depends(get_db),
    ):
        return await process_pending_outbox(db)

    @app.post(f"{settings.api_prefix}/system/reconcile-stuck", tags=["System"])
    async def reconcile_stuck_incidents(
        stale_after_seconds: int = 120,
        principal: Principal = Depends(require_roles(OPERATOR_ROLES)),
        db: AsyncSession = Depends(get_db),
    ):
        stuck = await find_stuck_incidents(
            db, tenant_id=principal.tenant_id, stale_after_seconds=stale_after_seconds
        )
        return {
            "tenant_id": principal.tenant_id,
            "stale_after_seconds": stale_after_seconds,
            "stuck_count": len(stuck),
            "items": stuck,
        }

    @app.post(f"{settings.api_prefix}/system/outbox/{{outbox_id}}/requeue", tags=["System"])
    async def requeue_dead_letter(
        outbox_id: str,
        principal: Principal = Depends(require_roles(OPERATOR_ROLES)),
        db: AsyncSession = Depends(get_db),
    ):
        from datetime import datetime, timezone
        from fastapi import HTTPException
        from app.audit import record_audit

        item = (
            await db.execute(
                select(OutboxEvent).where(
                    OutboxEvent.id == outbox_id,
                    OutboxEvent.tenant_id == principal.tenant_id,
                )
            )
        ).scalar_one_or_none()
        if item is None:
            raise HTTPException(status_code=404, detail="Outbox event not found")
        if item.status != "DEAD_LETTER":
            raise HTTPException(status_code=409, detail=f"Outbox event is '{item.status}', not DEAD_LETTER")
        item.status = "PENDING"
        item.attempts = 0
        item.lease_owner = None
        item.lease_expires_at = None
        item.next_attempt_at = datetime.now(timezone.utc)
        await record_audit(
            db,
            tenant_id=principal.tenant_id,
            actor_id=principal.user_id,
            actor_role=principal.role.value,
            action="OUTBOX_DLQ_REQUEUED",
            resource_type="OUTBOX",
            resource_id=item.id,
        )
        await db.commit()
        return {"outbox_id": item.id, "status": "PENDING"}

    prefix = settings.api_prefix
    app.include_router(identity_router, prefix=prefix)
    app.include_router(organisations_router, prefix=prefix)
    app.include_router(devices_router, prefix=prefix)
    app.include_router(incidents_router, prefix=prefix)
    app.include_router(guardians_router, prefix=prefix)
    app.include_router(safety_sessions_router, prefix=prefix)
    app.include_router(evidence_router, prefix=prefix)
    app.include_router(cyber_router, prefix=prefix)
    app.include_router(integrations_router, prefix=prefix)
    app.include_router(webhooks_router, prefix=prefix)
    app.include_router(audit_router, prefix=prefix)
    app.include_router(compliance_router, prefix=prefix)

    return app


app = create_app()
