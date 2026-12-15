"""P0: Real FastAPI API workflow test running under restricted non-owner `aegis_app` role.

Unlike direct SQL RLS tests, this launches an actual uvicorn FastAPI process whose
DATABASE_URL is `aegis_app` (NO superuser, NO BYPASSRLS, non-owner) and executes real
HTTP API workflows across two isolated tenants.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

RESTRICTED_DB_URL = os.environ.get("RESTRICTED_API_DB_URL")

pytestmark = pytest.mark.skipif(
    not RESTRICTED_DB_URL,
    reason="Restricted-role API E2E test requires RESTRICTED_API_DB_URL",
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEMO_PASSWORD = "AegisSandbox!Password2026"


def _wait_ready(base_url: str, proc: subprocess.Popen, log_path: Path, timeout_s: float = 20.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            log_text = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
            raise RuntimeError(f"Restricted-role API exited early ({proc.returncode}):\n{log_text}")
        try:
            if httpx.get(f"{base_url}/ready", timeout=2.0).status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.25)
    log_text = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
    raise RuntimeError(f"Restricted-role API not ready:\n{log_text}")


@pytest.mark.asyncio
async def test_restricted_aegis_app_full_api_workflow():
    log_path = Path(tempfile.gettempdir()) / "aegis_restricted_api_8201.log"
    env = {
        **os.environ,
        "ENVIRONMENT": "staging",
        "AUTO_CREATE_SCHEMA": "false",
        "DATABASE_URL": RESTRICTED_DB_URL or "",
        "REDIS_URL": "",
        "JWT_SECRET_KEY": "ci-only-restricted-api-jwt-secret-key-0123456789abcdef",
        "EVIDENCE_MASTER_KEY_B64": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        "WEBHOOK_SIGNING_SECRET": "ci-only-restricted-api-webhook-secret-0123456789abcdef",
        "PARTNER_CALLBACK_SECRET": "ci-only-restricted-api-partner-secret-0123456789abcdef",
        "LIVE_EMERGENCY_INTEGRATIONS_ENABLED": "false",
        "INDIA_ACTIVATION_ENABLED": "false",
        "AI_FEATURES_ENABLED": "false",
        "SIMULATION_MODE": "true",
    }
    log_fh = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8201"],
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=log_fh,
        stderr=subprocess.STDOUT,
    )
    base = "http://127.0.0.1:8201"
    try:
        _wait_ready(base, proc, log_path)
        async with httpx.AsyncClient(timeout=5.0) as client:
            # 1. Login across Tenant A and Tenant B under restricted aegis_app
            alice = (
                await client.post(
                    f"{base}/api/v1/auth/login",
                    json={"email": "alice.member@synthetic.example.org", "password": DEMO_PASSWORD},
                )
            )
            assert alice.status_code == 200, alice.text
            alice_tok = alice.json()["access_token"]
            alice_ref = alice.json()["refresh_token"]

            op_a = (
                await client.post(
                    f"{base}/api/v1/auth/login",
                    json={"email": "sam.operator@synthetic.example.org", "password": DEMO_PASSWORD},
                )
            )
            assert op_a.status_code == 200, op_a.text
            op_a_tok = op_a.json()["access_token"]

            auditor = (
                await client.post(
                    f"{base}/api/v1/auth/login",
                    json={"email": "auditor@synthetic.example.org", "password": DEMO_PASSWORD},
                )
            )
            assert auditor.status_code == 200, auditor.text
            aud_tok = auditor.json()["access_token"]

            bob = (
                await client.post(
                    f"{base}/api/v1/auth/login",
                    json={"email": "bob.other@synthetic.example.org", "password": DEMO_PASSWORD},
                )
            )
            assert bob.status_code == 200, bob.text
            bob_tok = bob.json()["access_token"]

            # 2. Refresh token rotation under RLS (SECURITY DEFINER lookup)
            ref = await client.post(
                f"{base}/api/v1/auth/refresh", json={"refresh_token": alice_ref}
            )
            assert ref.status_code == 200, ref.text
            alice_tok = ref.json()["access_token"]

            # 3. Device registration
            dev = await client.post(
                f"{base}/api/v1/devices",
                headers={"Authorization": f"Bearer {alice_tok}"},
                json={"device_name": "RLS Restricted Phone", "device_type": "SIMULATOR"},
            )
            assert dev.status_code == 201, dev.text

            # 4. Synthetic SOS submission
            sos_time = datetime.now(timezone.utc).isoformat()
            sos = await client.post(
                f"{base}/api/v1/events",
                headers={
                    "Authorization": f"Bearer {alice_tok}",
                    "Idempotency-Key": f"rls-api-{int(time.time())}",
                },
                json={"event_type": "SOS_ACTIVATED", "occurred_at": sos_time},
            )
            assert sos.status_code == 202, sos.text
            inc_id = sos.json()["incident_id"]
            assert sos.json()["delivery_state"] == "EVENT_PERSISTED"

            # 5. Incident resync cursor query & operator acknowledgement
            resync = await client.get(
                f"{base}/api/v1/incidents",
                params={"since_iso": "2020-01-01T00:00:00Z"},
                headers={"Authorization": f"Bearer {op_a_tok}"},
            )
            assert resync.status_code == 200, resync.text
            assert any(i["id"] == inc_id for i in resync.json()["items"])

            ack = await client.post(
                f"{base}/api/v1/incidents/{inc_id}/acknowledgements?expected_version=1",
                headers={"Authorization": f"Bearer {op_a_tok}"},
            )
            assert ack.status_code == 200, ack.text
            assert ack.json()["delivery_state"] == "RESPONDER_ACKNOWLEDGED"

            # 6. Cross-tenant API denial (Tenant B cannot read Tenant A incident)
            cross = await client.get(
                f"{base}/api/v1/incidents/{inc_id}",
                headers={"Authorization": f"Bearer {bob_tok}"},
            )
            assert cross.status_code == 404

            # 7. Audit hash-chain verification under restricted aegis_app
            chain = await client.get(
                f"{base}/api/v1/audit/verify-chain",
                headers={"Authorization": f"Bearer {aud_tok}"},
            )
            assert chain.status_code == 200, chain.text
            assert chain.json()["verified"] is True

            # 8. Logout revokes session; subsequent /me returns 401
            out = await client.post(
                f"{base}/api/v1/auth/logout",
                headers={"Authorization": f"Bearer {alice_tok}"},
            )
            assert out.status_code == 200
            me_after = await client.get(
                f"{base}/api/v1/auth/me",
                headers={"Authorization": f"Bearer {alice_tok}"},
            )
            assert me_after.status_code == 401
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        log_fh.close()
