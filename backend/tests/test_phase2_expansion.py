"""Phase 2 expansion tests: retention + legal holds, webhooks/SSRF, storage adapter,
device revocation, cancellation non-deletion, emergency rate-limit isolation, legacy alias."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

TEST_DB_PATH = Path("./test_aegis_phase2.db")
TEST_EV_DIR = Path("./test_evidence_store_p2")

os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["EVIDENCE_LOCAL_DIR"] = str(TEST_EV_DIR)
os.environ["LIVE_EMERGENCY_INTEGRATIONS_ENABLED"] = "false"
os.environ["INDIA_ACTIVATION_ENABLED"] = "false"
os.environ["AI_FEATURES_ENABLED"] = "false"
os.environ["SIMULATION_MODE"] = "true"

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, get_engine, get_session_factory, reset_engine  # noqa: E402
from app.core.rate_limit import rate_limiter  # noqa: E402
from app.evidence.storage import S3KmsStorageAdapter  # noqa: E402
from app.integrations.webhooks import sign_webhook_payload  # noqa: E402
from app.main import create_app  # noqa: E402
from app.seed import DEMO_PASSWORD, seed_synthetic_data  # noqa: E402


@pytest_asyncio.fixture(scope="function")
async def client_p2():
    os.environ["ENVIRONMENT"] = "test"
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB_PATH.as_posix()}"
    os.environ["EVIDENCE_LOCAL_DIR"] = str(TEST_EV_DIR)
    os.environ["LIVE_EMERGENCY_INTEGRATIONS_ENABLED"] = "false"
    os.environ["INDIA_ACTIVATION_ENABLED"] = "false"
    os.environ["AI_FEATURES_ENABLED"] = "false"
    os.environ["SIMULATION_MODE"] = "true"
    get_settings.cache_clear()
    rate_limiter.reset()
    await reset_engine()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = get_session_factory(engine)
    async with factory() as session:
        await seed_synthetic_data(session)

    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client

    await reset_engine()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


async def _login(client: AsyncClient, email: str) -> dict:
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()


def _hdr(token: str, **extra) -> dict:
    return {"Authorization": f"Bearer {token}", **extra}


@pytest.mark.asyncio
async def test_retention_preserves_legal_hold_and_deletes_unheld(client_p2: AsyncClient):
    alice = await _login(client_p2, "alice.member@synthetic.example.org")
    reviewer = await _login(client_p2, "dev.reviewer@synthetic.example.org")
    auditor = await _login(client_p2, "auditor@synthetic.example.org")

    held_id = (
        await client_p2.post(
            "/api/v1/evidence/upload",
            headers=_hdr(alice["access_token"]),
            files={"file": ("held.txt", b"Preserve under legal hold", "text/plain")},
        )
    ).json()["evidence_id"]
    free_id = (
        await client_p2.post(
            "/api/v1/evidence/upload",
            headers=_hdr(alice["access_token"]),
            files={"file": ("free.txt", b"Eligible for retention purge", "text/plain")},
        )
    ).json()["evidence_id"]

    # Apply legal hold to held_id
    lh = await client_p2.post(
        f"/api/v1/evidence/{held_id}/legal-hold",
        headers=_hdr(reviewer["access_token"]),
        json={"reason": "Ongoing safeguarding investigation"},
    )
    assert lh.status_code == 200

    # Dry run (retention_days=0 includes both)
    dry = await client_p2.post(
        "/api/v1/compliance/retention/run",
        headers=_hdr(auditor["access_token"]),
        json={"retention_days": 0, "dry_run": True},
    )
    assert dry.status_code == 200
    assert free_id in dry.json()["eligible_ids"]
    assert held_id in dry.json()["skipped_legal_hold_ids"]
    assert dry.json()["deleted_ids"] == []

    # Execute retention purge -> ONLY unheld record deleted, held preserved
    exec_res = await client_p2.post(
        "/api/v1/compliance/retention/run",
        headers=_hdr(auditor["access_token"]),
        json={"retention_days": 0, "dry_run": False},
    )
    assert exec_res.status_code == 200
    assert free_id in exec_res.json()["deleted_ids"]
    assert held_id not in exec_res.json()["deleted_ids"]

    # S3 adapter refuses unconfigured instantiation explicitly
    with pytest.raises(RuntimeError, match="not configured"):
        S3KmsStorageAdapter()


@pytest.mark.asyncio
async def test_webhook_crud_ssrf_blocking_and_signing(client_p2: AsyncClient):
    admin = await _login(client_p2, "nina.admin@synthetic.example.org")
    member = await _login(client_p2, "alice.member@synthetic.example.org")

    # Member cannot manage webhooks
    deny = await client_p2.post(
        "/api/v1/integrations/webhooks",
        headers=_hdr(member["access_token"]),
        json={"target_url": "https://example.org/hook"},
    )
    assert deny.status_code == 403

    # SSRF targets rejected (HTTP, localhost, AWS metadata IP)
    for bad_url in [
        "http://example.org/insecure",
        "https://localhost/internal",
        "https://169.254.169.254/latest/meta-data/",
        "https://127.0.0.1:8000/health",
    ]:
        r = await client_p2.post(
            "/api/v1/integrations/webhooks",
            headers=_hdr(admin["access_token"]),
            json={"target_url": bad_url},
        )
        assert r.status_code == 422, f"Expected SSRF rejection for {bad_url}"

    # Valid HTTPS webhook accepted, listed, and deleted
    created = await client_p2.post(
        "/api/v1/integrations/webhooks",
        headers=_hdr(admin["access_token"]),
        json={"target_url": "https://partner.example.org/aegis-events"},
    )
    assert created.status_code == 201
    wh_id = created.json()["id"]

    listed = await client_p2.get("/api/v1/integrations/webhooks", headers=_hdr(admin["access_token"]))
    assert any(item["id"] == wh_id for item in listed.json()["items"])

    deleted = await client_p2.delete(
        f"/api/v1/integrations/webhooks/{wh_id}", headers=_hdr(admin["access_token"])
    )
    assert deleted.status_code == 200

    ts, sig = sign_webhook_payload(b'{"event":"test"}')
    assert ts.isdigit() and len(sig) == 64


@pytest.mark.asyncio
async def test_device_revocation_cancellation_alias_and_dsr(client_p2: AsyncClient):
    alice = await _login(client_p2, "alice.member@synthetic.example.org")
    auditor = await _login(client_p2, "auditor@synthetic.example.org")

    # 1. Register -> heartbeat -> revoke -> subsequent SOS blocked with 403
    dev = (
        await client_p2.post(
            "/api/v1/devices",
            headers=_hdr(alice["access_token"]),
            json={"device_name": "Temp Test Phone", "device_type": "SIMULATOR"},
        )
    ).json()
    hb = await client_p2.post(
        f"/api/v1/devices/{dev['id']}/heartbeat",
        headers=_hdr(alice["access_token"]),
        json={"battery_pct": 82, "connectivity_status": "ONLINE"},
    )
    assert hb.status_code == 200
    assert (await client_p2.post(f"/api/v1/devices/{dev['id']}/revoke", headers=_hdr(alice["access_token"]))).status_code == 200
    blocked_sos = await client_p2.post(
        "/api/v1/events",
        headers=_hdr(alice["access_token"], **{"Idempotency-Key": "k-revoked-dev"}),
        json={
            "device_id": dev["id"],
            "event_type": "SOS_ACTIVATED",
            "occurred_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    assert blocked_sos.status_code == 403

    # 2. Legacy alias "SOS" normalises to "SOS_ACTIVATED" without dropping emergency alert
    alias_ev = await client_p2.post(
        "/api/v1/events",
        headers=_hdr(alice["access_token"], **{"Idempotency-Key": "k-alias-sos"}),
        json={"event_type": "SOS", "occurred_at": datetime.now(timezone.utc).isoformat()},
    )
    assert alias_ev.status_code == 202
    assert alias_ev.json()["event_type"] == "SOS_ACTIVATED"
    assert alias_ev.json()["severity"] == "P0"

    # 3. Cancellation request does NOT delete or auto-close P0
    inc_id = alias_ev.json()["incident_id"]
    cancel = await client_p2.post(
        f"/api/v1/incidents/{inc_id}/cancel-request",
        headers=_hdr(alice["access_token"]),
        json={"reason": "Triggered by mistake during test"},
    )
    assert cancel.status_code == 200
    assert cancel.json()["cancellation_requested"] is True
    assert cancel.json()["state"] == "RECEIVED"

    # 4. DSR submit & list
    dsr = await client_p2.post(
        "/api/v1/compliance/dsr",
        headers=_hdr(alice["access_token"]),
        json={"request_type": "ACCESS", "notes": "Requesting copy of account data"},
    )
    assert dsr.status_code == 201
    dsr_list = await client_p2.get("/api/v1/compliance/dsr", headers=_hdr(auditor["access_token"]))
    assert dsr_list.status_code == 200
    assert len(dsr_list.json()["items"]) == 1


def test_rate_limiter_emergency_bucket_isolation():
    rate_limiter.reset()
    # Exhaust general bucket
    for _ in range(3):
        rate_limiter.check("general:tenant1:user1", limit=3, window_seconds=60)
    with pytest.raises(HTTPException) as exc:
        rate_limiter.check("general:tenant1:user1", limit=3, window_seconds=60)
    assert exc.value.status_code == 429

    # Emergency bucket remains unaffected
    rate_limiter.check("emergency:tenant1:user1", limit=3, window_seconds=60)
