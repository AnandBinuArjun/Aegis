"""Comprehensive functional, security, and safety-critical test suite for AEGIS HUMAN."""

from __future__ import annotations

import base64
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

# Force isolated test environment BEFORE importing app
TEST_DB_PATH = Path("./test_aegis_human.db")
TEST_EV_DIR = Path("./test_evidence_store")

os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["EVIDENCE_LOCAL_DIR"] = str(TEST_EV_DIR)
os.environ["LIVE_EMERGENCY_INTEGRATIONS_ENABLED"] = "false"
os.environ["INDIA_ACTIVATION_ENABLED"] = "false"
os.environ["AI_FEATURES_ENABLED"] = "false"
os.environ["SIMULATION_MODE"] = "true"
os.environ["PARTNER_CALLBACK_SECRET"] = "test-partner-callback-secret-123456"

from app.core.config import Settings, get_settings  # noqa: E402
from app.core.database import Base, get_engine, get_session_factory, reset_engine  # noqa: E402
from app.core.logging import redact_value  # noqa: E402
from app.core.rate_limit import rate_limiter  # noqa: E402
from app.core.security import compute_hmac_sha256, compute_totp  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import EvidenceObject, Incident, OutboxEvent  # noqa: E402
from app.seed import DEMO_PASSWORD, seed_synthetic_data  # noqa: E402
from workers.outbox_worker import process_pending_outbox  # noqa: E402


@pytest_asyncio.fixture(scope="function")
async def app_client():
    os.environ["ENVIRONMENT"] = "test"
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB_PATH.as_posix()}"
    os.environ["EVIDENCE_LOCAL_DIR"] = str(TEST_EV_DIR)
    os.environ["LIVE_EMERGENCY_INTEGRATIONS_ENABLED"] = "false"
    os.environ["INDIA_ACTIVATION_ENABLED"] = "false"
    os.environ["AI_FEATURES_ENABLED"] = "false"
    os.environ["SIMULATION_MODE"] = "true"
    os.environ["PARTNER_CALLBACK_SECRET"] = "test-partner-callback-secret-123456"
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
        yield client, factory

    await reset_engine()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


async def _login(client: AsyncClient, email: str, password: str = DEMO_PASSWORD) -> dict:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _auth_headers(token: str, **extra) -> dict:
    return {"Authorization": f"Bearer {token}", **extra}


def _generate_ed25519_keypair():
    priv = Ed25519PrivateKey.generate()
    pub_b64 = base64.b64encode(
        priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    ).decode("ascii")
    return priv, pub_b64


def _sign_event(priv: Ed25519PrivateKey, event_type: str, device_id: str, occurred_at: str, nonce: str, idem_key: str) -> str:
    msg = f"{event_type}|{device_id}|{occurred_at}|{nonce}|{idem_key}".encode("utf-8")
    return base64.b64encode(priv.sign(msg)).decode("ascii")


@pytest.mark.asyncio
async def test_health_and_safety_guards(app_client):
    client, _ = app_client
    h = await client.get("/health")
    assert h.status_code == 200
    assert h.json()["live_emergency_integrations_enabled"] is False
    assert h.json()["simulation_mode"] is True

    # Safety guard MUST refuse live emergency integrations in test/staging/local
    with pytest.raises(ValueError, match="SAFETY GUARD"):
        Settings(
            environment="staging",
            live_emergency_integrations_enabled=True,
            live_emergency_approval_token="anything",
        )


@pytest.mark.asyncio
async def test_e2e_signed_sos_lifecycle_and_audit_chain(app_client):
    """End-to-end milestone: Ed25519 device SOS -> durable commit -> outbox -> operator -> supervisor close -> verified audit chain."""
    client, factory = app_client
    alice = await _login(client, "alice.member@synthetic.example.org")
    op = await _login(client, "sam.operator@synthetic.example.org")
    sup = await _login(client, "claire.supervisor@synthetic.example.org")
    auditor = await _login(client, "auditor@synthetic.example.org")

    # 1. Register device with Ed25519 public key (client claiming VERIFIED gets downgraded to EXPERIMENTAL)
    priv, pub_b64 = _generate_ed25519_keypair()
    dev_resp = await client.post(
        "/api/v1/devices",
        headers=_auth_headers(alice["access_token"]),
        json={
            "device_name": "Alice Ed25519 Phone",
            "device_type": "IOS",
            "integration_tier": "VERIFIED",
            "public_key_b64": pub_b64,
        },
    )
    assert dev_resp.status_code == 201
    device = dev_resp.json()
    assert device["integration_tier"] == "EXPERIMENTAL"

    # 2. Submit signed SOS_ACTIVATED event (Q07: AI disabled, still works)
    occurred = datetime.now(timezone.utc).isoformat()
    nonce = "nonce-001"
    idem_key = "idem-sos-001"
    sig = _sign_event(priv, "SOS_ACTIVATED", device["id"], occurred, nonce, idem_key)

    ev_resp = await client.post(
        "/api/v1/events",
        headers=_auth_headers(alice["access_token"], **{"Idempotency-Key": idem_key}),
        json={
            "device_id": device["id"],
            "event_type": "SOS_ACTIVATED",
            "occurred_at": occurred,
            "location": {"latitude": 51.5074, "longitude": -0.1278, "accuracy_m": 15.0},
            "communication_preference": "silent",
            "nonce": nonce,
            "sequence_number": 1,
            "signature_b64": sig,
        },
    )
    assert ev_resp.status_code == 202, ev_resp.text
    ev_data = ev_resp.json()
    assert ev_data["severity"] == "P0"
    assert ev_data["incident_state"] == "RECEIVED"
    assert ev_data["delivery_state"] == "EVENT_PERSISTED"
    assert ev_data["signature_verified"] is True
    assert "does NOT indicate responder dispatch" in ev_data["notice"]

    incident_id = ev_data["incident_id"]

    # 3. Q01 Duplicate SOS returns same receipt, single incident
    dup_resp = await client.post(
        "/api/v1/events",
        headers=_auth_headers(alice["access_token"], **{"Idempotency-Key": idem_key}),
        json={
            "device_id": device["id"],
            "event_type": "SOS_ACTIVATED",
            "occurred_at": occurred,
            "location": {"latitude": 51.5074, "longitude": -0.1278, "accuracy_m": 15.0},
            "communication_preference": "silent",
            "nonce": nonce,
            "sequence_number": 1,
            "signature_b64": sig,
        },
    )
    assert dup_resp.status_code == 202
    assert dup_resp.json()["incident_id"] == incident_id
    assert dup_resp.json()["idempotent_replay"] is True

    # 4. Same idempotency key with DIFFERENT body returns 409
    conflict_resp = await client.post(
        "/api/v1/events",
        headers=_auth_headers(alice["access_token"], **{"Idempotency-Key": idem_key}),
        json={
            "device_id": device["id"],
            "event_type": "SOS_ACTIVATED",
            "occurred_at": occurred,
            "location": None,
            "nonce": "nonce-002",
            "sequence_number": 2,
            "signature_b64": _sign_event(priv, "SOS_ACTIVATED", device["id"], occurred, "nonce-002", idem_key),
        },
    )
    assert conflict_resp.status_code == 409

    # 5. Process durable outbox (queue worker moves RECEIVED -> QUEUED, SERVER_RECEIVED -> RESPONDER_NOTIFIED)
    async with factory() as session:
        summary = await process_pending_outbox(session)
        assert summary["processed"] == 1

    # 6. Operator acknowledges incident (version is 2 after outbox update)
    ack_resp = await client.post(
        f"/api/v1/incidents/{incident_id}/acknowledgements?expected_version=2",
        headers=_auth_headers(op["access_token"]),
    )
    assert ack_resp.status_code == 200, ack_resp.text
    assert ack_resp.json()["state"] == "ACKNOWLEDGED"
    assert ack_resp.json()["delivery_state"] == "RESPONDER_ACKNOWLEDGED"

    # 7. Q11 Concurrent stale version returns 409
    stale_resp = await client.post(
        f"/api/v1/incidents/{incident_id}/actions",
        headers=_auth_headers(op["access_token"]),
        json={"to_state": "RESOLVED", "action": "RESOLVE", "expected_version": 2},
    )
    assert stale_resp.status_code == 409

    # 8. Operator resolves (version 3 -> 4), cannot close P0 without supervisor role
    res_resp = await client.post(
        f"/api/v1/incidents/{incident_id}/actions",
        headers=_auth_headers(op["access_token"]),
        json={"to_state": "RESOLVED", "action": "RESOLVE", "reason": "Member confirmed safe", "expected_version": 3},
    )
    assert res_resp.status_code == 200

    deny_close = await client.post(
        f"/api/v1/incidents/{incident_id}/actions",
        headers=_auth_headers(op["access_token"]),
        json={"to_state": "CLOSED", "action": "CLOSE", "reason": "Closing", "expected_version": 4},
    )
    assert deny_close.status_code == 403

    # 9. Supervisor closes P0 and reviews
    close_resp = await client.post(
        f"/api/v1/incidents/{incident_id}/actions",
        headers=_auth_headers(sup["access_token"]),
        json={"to_state": "CLOSED", "action": "CLOSE", "reason": "Supervisor reviewed", "expected_version": 4},
    )
    assert close_resp.status_code == 200

    rev_resp = await client.post(
        f"/api/v1/incidents/{incident_id}/actions",
        headers=_auth_headers(sup["access_token"]),
        json={"to_state": "REVIEWED", "action": "POST_INCIDENT_REVIEW", "reason": "Complete", "expected_version": 5},
    )
    assert rev_resp.status_code == 200

    # 10. Auditor verifies tamper-evident hash chain
    chain_resp = await client.get(
        "/api/v1/audit/verify-chain",
        headers=_auth_headers(auditor["access_token"]),
    )
    assert chain_resp.status_code == 200
    assert chain_resp.json()["verified"] is True
    assert chain_resp.json()["entries_checked"] >= 5


@pytest.mark.asyncio
async def test_t03_replay_and_invalid_signature_rejected(app_client):
    client, _ = app_client
    alice = await _login(client, "alice.member@synthetic.example.org")
    priv, pub_b64 = _generate_ed25519_keypair()

    dev = (
        await client.post(
            "/api/v1/devices",
            headers=_auth_headers(alice["access_token"]),
            json={"device_name": "Signed Dev", "device_type": "ANDROID", "public_key_b64": pub_b64},
        )
    ).json()
    occurred = datetime.now(timezone.utc).isoformat()

    # Bad signature -> 401
    bad_sig = await client.post(
        "/api/v1/events",
        headers=_auth_headers(alice["access_token"], **{"Idempotency-Key": "k-bad-sig"}),
        json={
            "device_id": dev["id"],
            "event_type": "SOS_ACTIVATED",
            "occurred_at": occurred,
            "nonce": "n-1",
            "sequence_number": 1,
            "signature_b64": base64.b64encode(b"x" * 64).decode("ascii"),
        },
    )
    assert bad_sig.status_code == 401

    # Valid event
    ok_sig = _sign_event(priv, "SOS_ACTIVATED", dev["id"], occurred, "n-ok", "k-ok-1")
    ok = await client.post(
        "/api/v1/events",
        headers=_auth_headers(alice["access_token"], **{"Idempotency-Key": "k-ok-1"}),
        json={
            "device_id": dev["id"],
            "event_type": "SOS_ACTIVATED",
            "occurred_at": occurred,
            "nonce": "n-ok",
            "sequence_number": 5,
            "signature_b64": ok_sig,
        },
    )
    assert ok.status_code == 202

    # Replay same nonce with new idempotency key -> 409
    replay_nonce = await client.post(
        "/api/v1/events",
        headers=_auth_headers(alice["access_token"], **{"Idempotency-Key": "k-ok-2"}),
        json={
            "device_id": dev["id"],
            "event_type": "SOS_ACTIVATED",
            "occurred_at": occurred,
            "nonce": "n-ok",
            "sequence_number": 6,
            "signature_b64": _sign_event(priv, "SOS_ACTIVATED", dev["id"], occurred, "n-ok", "k-ok-2"),
        },
    )
    assert replay_nonce.status_code == 409

    # Non-increasing sequence number -> 409
    replay_seq = await client.post(
        "/api/v1/events",
        headers=_auth_headers(alice["access_token"], **{"Idempotency-Key": "k-ok-3"}),
        json={
            "device_id": dev["id"],
            "event_type": "SOS_ACTIVATED",
            "occurred_at": occurred,
            "nonce": "n-new",
            "sequence_number": 4,
            "signature_b64": _sign_event(priv, "SOS_ACTIVATED", dev["id"], occurred, "n-new", "k-ok-3"),
        },
    )
    assert replay_seq.status_code == 409


@pytest.mark.asyncio
async def test_q04_cross_tenant_and_t04_admin_isolation(app_client):
    client, _ = app_client
    alice = await _login(client, "alice.member@synthetic.example.org")
    bob = await _login(client, "bob.other@synthetic.example.org")
    op_b = await _login(client, "op.other@synthetic.example.org")
    org_admin = await _login(client, "nina.admin@synthetic.example.org")

    ev = await client.post(
        "/api/v1/events",
        headers=_auth_headers(alice["access_token"], **{"Idempotency-Key": "k-iso-1"}),
        json={
            "event_type": "SOS_ACTIVATED",
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "location": {"latitude": 51.5, "longitude": -0.1, "accuracy_m": 20},
        },
    )
    assert ev.status_code == 202
    inc_id = ev.json()["incident_id"]

    # Tenant B member & operator cannot see Tenant A incident (404, no disclosure)
    assert (await client.get(f"/api/v1/incidents/{inc_id}", headers=_auth_headers(bob["access_token"]))).status_code == 404
    assert (await client.get(f"/api/v1/incidents/{inc_id}", headers=_auth_headers(op_b["access_token"]))).status_code == 404

    # Org admin in SAME tenant does NOT get private incident details by default (403)
    assert (await client.get(f"/api/v1/incidents/{inc_id}", headers=_auth_headers(org_admin["access_token"]))).status_code == 403

    # Org admin CAN view aggregated analytics (no private coordinates)
    analytics = await client.get(
        "/api/v1/organisations/current/analytics",
        headers=_auth_headers(org_admin["access_token"]),
    )
    assert analytics.status_code == 200
    assert "latitude" not in json.dumps(analytics.json())


@pytest.mark.asyncio
async def test_q05_guardian_consent_and_immediate_revocation(app_client):
    client, _ = app_client
    alice = await _login(client, "alice.member@synthetic.example.org")
    maya = await _login(client, "maya.guardian@synthetic.example.org")

    # Alice creates incident
    inc_id = (
        await client.post(
            "/api/v1/events",
            headers=_auth_headers(alice["access_token"], **{"Idempotency-Key": "k-guard-1"}),
            json={"event_type": "SOS_ACTIVATED", "occurred_at": datetime.now(timezone.utc).isoformat()},
        )
    ).json()["incident_id"]

    # Before consent, guardian is denied
    assert (await client.get(f"/api/v1/incidents/{inc_id}", headers=_auth_headers(maya["access_token"]))).status_code == 403

    # Invite -> accept -> create time-limited grant
    inv = (
        await client.post(
            "/api/v1/guardians/invite",
            headers=_auth_headers(alice["access_token"]),
            json={
                "guardian_email": "maya.guardian@synthetic.example.org",
                "display_name": "Maya",
                "scope": "ACTIVE_INCIDENT_ONLY",
            },
        )
    ).json()
    acc = await client.post(
        f"/api/v1/guardians/{inv['id']}/accept",
        headers=_auth_headers(maya["access_token"]),
    )
    assert acc.status_code == 200

    grant = await client.post(
        "/api/v1/guardians/shares",
        headers=_auth_headers(alice["access_token"]),
        json={
            "guardian_relationship_id": inv["id"],
            "resource_type": "INCIDENT",
            "resource_id": inc_id,
            "expires_in_minutes": 30,
        },
    )
    assert grant.status_code == 201

    # Now guardian can read scoped incident
    assert (await client.get(f"/api/v1/incidents/{inc_id}", headers=_auth_headers(maya["access_token"]))).status_code == 200

    # Alice revokes guardian -> subsequent read immediately denied
    rev = await client.post(
        f"/api/v1/guardians/{inv['id']}/revoke",
        headers=_auth_headers(alice["access_token"]),
    )
    assert rev.status_code == 200
    assert rev.json()["grants_revoked"] == 1
    assert (await client.get(f"/api/v1/incidents/{inc_id}", headers=_auth_headers(maya["access_token"]))).status_code == 403


@pytest.mark.asyncio
async def test_q03_outbox_outage_retains_event_and_q06_partner_timeout(app_client):
    client, factory = app_client
    alice = await _login(client, "alice.member@synthetic.example.org")
    op = await _login(client, "sam.operator@synthetic.example.org")

    ev = (
        await client.post(
            "/api/v1/events",
            headers=_auth_headers(alice["access_token"], **{"Idempotency-Key": "k-outbox-1"}),
            json={"event_type": "SOS_ACTIVATED", "occurred_at": datetime.now(timezone.utc).isoformat()},
        )
    ).json()

    # Q03: Simulated queue outage keeps outbox event PENDING (never silently dropped)
    async with factory() as session:
        res = await process_pending_outbox(session, simulate_queue_outage=True)
        assert res["retried"] == 1
        assert res["processed"] == 0
        outbox = (
            await session.execute(select(OutboxEvent).where(OutboxEvent.incident_id == ev["incident_id"]))
        ).scalar_one()
        assert outbox.status == "PENDING"
        assert outbox.attempts == 1

    # Q06: Partner timeout leaves delivery_state DELIVERY_UNKNOWN
    ho = await client.post(
        f"/api/v1/incidents/{ev['incident_id']}/handoff",
        headers=_auth_headers(op["access_token"]),
        json={"simulate_timeout": True},
    )
    assert ho.status_code == 200
    assert ho.json()["confirmed"] is False
    assert ho.json()["delivery_state"] == "DELIVERY_UNKNOWN"


@pytest.mark.asyncio
async def test_q08_evidence_encryption_and_tamper_detection(app_client):
    client, factory = app_client
    alice = await _login(client, "alice.member@synthetic.example.org")
    reviewer = await _login(client, "dev.reviewer@synthetic.example.org")
    org_admin = await _login(client, "nina.admin@synthetic.example.org")

    # Upload text evidence
    up = await client.post(
        "/api/v1/evidence/upload",
        headers=_auth_headers(alice["access_token"]),
        files={"file": ("note.txt", b"Synthetic evidence content for test", "text/plain")},
    )
    assert up.status_code == 201, up.text
    ev_id = up.json()["evidence_id"]

    # Org admin denied restricted evidence access
    assert (await client.post(f"/api/v1/evidence/{ev_id}/verify", headers=_auth_headers(org_admin["access_token"]))).status_code == 403

    # Reviewer can verify intact evidence
    ver_ok = await client.post(
        f"/api/v1/evidence/{ev_id}/verify",
        headers=_auth_headers(reviewer["access_token"]),
    )
    assert ver_ok.status_code == 200
    assert ver_ok.json()["integrity_verified"] is True

    # Export manifest
    man = await client.get(
        f"/api/v1/evidence/{ev_id}/manifest",
        headers=_auth_headers(reviewer["access_token"]),
    )
    assert man.status_code == 200
    assert len(man.json()["custody_history"]) >= 2

    # Tamper encrypted file on disk -> verification detects tampering!
    async with factory() as session:
        row = (await session.execute(select(EvidenceObject).where(EvidenceObject.id == ev_id))).scalar_one()
        enc_path = TEST_EV_DIR / row.object_key
        data = bytearray(enc_path.read_bytes())
        data[-1] ^= 0xFF
        enc_path.write_bytes(bytes(data))

    ver_bad = await client.post(
        f"/api/v1/evidence/{ev_id}/verify",
        headers=_auth_headers(reviewer["access_token"]),
    )
    assert ver_bad.status_code == 200
    assert ver_bad.json()["integrity_verified"] is False
    assert ver_bad.json()["verification_state"] == "TAMPER_DETECTED"


@pytest.mark.asyncio
async def test_t08_partner_callback_signature_and_replay_window(app_client):
    client, _ = app_client
    alice = await _login(client, "alice.member@synthetic.example.org")
    ev = (
        await client.post(
            "/api/v1/events",
            headers=_auth_headers(alice["access_token"], **{"Idempotency-Key": "k-cb-1"}),
            json={"event_type": "SOS_ACTIVATED", "occurred_at": datetime.now(timezone.utc).isoformat()},
        )
    ).json()

    body = json.dumps(
        {
            "incident_id": ev["incident_id"],
            "tenant_id": alice["user"]["tenant_id"],
            "partner_reference": "sim-partner-ref-1",
            "status": "ACKNOWLEDGED",
        }
    ).encode("utf-8")
    ts = str(int(time.time()))
    secret = get_settings().partner_callback_secret

    # Forged signature -> 401
    bad = await client.post(
        "/api/v1/integrations/partner/callbacks",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-AEGIS-Timestamp": ts,
            "X-AEGIS-Signature": "deadbeef" * 8,
        },
    )
    assert bad.status_code == 401

    # Expired timestamp -> 401
    old_ts = str(int(time.time()) - 9999)
    old_sig = compute_hmac_sha256(secret, f"{old_ts}.".encode("utf-8") + body)
    expired = await client.post(
        "/api/v1/integrations/partner/callbacks",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-AEGIS-Timestamp": old_ts,
            "X-AEGIS-Signature": old_sig,
        },
    )
    assert expired.status_code == 401

    # Valid signature & timestamp -> 200
    good_sig = compute_hmac_sha256(secret, f"{ts}.".encode("utf-8") + body)
    good = await client.post(
        "/api/v1/integrations/partner/callbacks",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-AEGIS-Timestamp": ts,
            "X-AEGIS-Signature": good_sig,
        },
    )
    assert good.status_code == 200
    assert good.json()["delivery_state"] == "RESPONDER_ACKNOWLEDGED"


@pytest.mark.asyncio
async def test_refresh_rotation_reuse_detection_and_mfa(app_client):
    client, _ = app_client
    login_data = await _login(client, "alice.member@synthetic.example.org")
    first_refresh = login_data["refresh_token"]

    # Rotate once
    r1 = await client.post("/api/v1/auth/refresh", json={"refresh_token": first_refresh})
    assert r1.status_code == 200
    assert r1.json()["refresh_token"] != first_refresh

    # Reusing OLD refresh token triggers theft detection & revokes session
    reuse = await client.post("/api/v1/auth/refresh", json={"refresh_token": first_refresh})
    assert reuse.status_code == 401

    # Even previous valid access token is now rejected because session was revoked
    me = await client.get("/api/v1/auth/me", headers=_auth_headers(r1.json()["access_token"]))
    assert me.status_code == 401

    # Test TOTP MFA setup + verify
    fresh = await _login(client, "sam.operator@synthetic.example.org")
    setup = await client.post("/api/v1/auth/mfa/setup", headers=_auth_headers(fresh["access_token"]))
    assert setup.status_code == 200
    secret = setup.json()["secret_b32"]
    ver = await client.post(
        "/api/v1/auth/mfa/verify",
        headers=_auth_headers(fresh["access_token"]),
        json={"code": compute_totp(secret)},
    )
    assert ver.status_code == 200
    assert ver.json()["mfa_enabled"] is True


@pytest.mark.asyncio
async def test_safety_sessions_cyber_country_billing_and_log_redaction(app_client):
    client, _ = app_client
    alice = await _login(client, "alice.member@synthetic.example.org")

    # Safe journey -> missed check-in creates P2
    sess = (
        await client.post(
            "/api/v1/safety-sessions",
            headers=_auth_headers(alice["access_token"]),
            json={"title": "Walk home from library", "check_in_in_minutes": 15},
        )
    ).json()
    missed = await client.post(
        f"/api/v1/safety-sessions/{sess['id']}/evaluate-missed?force_overdue_for_test=true",
        headers=_auth_headers(alice["access_token"]),
    )
    assert missed.status_code == 200
    assert missed.json()["severity"] == "P2"

    # Cyber safety case
    cyber = await client.post(
        "/api/v1/cyber-safety/cases",
        headers=_auth_headers(alice["access_token"]),
        json={"category": "SUSPICIOUS_TRACKER", "description": "Received an unknown tracker alert while commuting."},
    )
    assert cyber.status_code == 201
    assert cyber.json()["severity"] == "P3"

    # Country config: UK enabled for sandbox, India disabled pending approval
    gb = (await client.get("/api/v1/config/countries/GB")).json()
    ind = (await client.get("/api/v1/config/countries/IN")).json()
    assert gb["emergency_numbers"] == ["999", "112"]
    assert ind["activation_status"] == "DISABLED_PENDING_APPROVAL"

    # Idempotent billing webhook
    b1 = await client.post(
        "/api/v1/billing/webhooks/stripe-sandbox",
        json={"provider_event_id": "evt_test_001", "event_type": "invoice.paid"},
    )
    b2 = await client.post(
        "/api/v1/billing/webhooks/stripe-sandbox",
        json={"provider_event_id": "evt_test_001", "event_type": "invoice.paid"},
    )
    assert b1.json()["status"] == "PROCESSED_SANDBOX"
    assert b2.json()["status"] == "ALREADY_PROCESSED"

    # Privacy-preserving log redaction
    assert redact_value("latitude", 51.5074) == "[REDACTED]"
    assert redact_value("password", "secret123") == "[REDACTED]"
    assert redact_value("msg", "Bearer eyJhbGciOi.abc.def") == "Bearer [REDACTED]"
