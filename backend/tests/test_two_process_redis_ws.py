"""P0-2: Real two-process FastAPI cross-instance integration test (PostgreSQL + Redis).

Deterministic startup sequence (zero schema races):
- Alembic migrations and synthetic seeding run ONCE before this test starts.
- Both uvicorn instances run with `ENVIRONMENT=staging` and `AUTO_CREATE_SCHEMA=false`.
- Subprocess stdout/stderr logs are captured and printed immediately on early exit or failure.
- Does NOT manually call `handle_remote_envelope()` — the real background Redis Pub/Sub
  subscriber in each FastAPI lifespan delivers broadcasts and revocations automatically.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

PG_URL = os.environ.get("TWO_PROCESS_DB_URL")
REDIS_URL = os.environ.get("TWO_PROCESS_REDIS_URL")

pytestmark = pytest.mark.skipif(
    not (PG_URL and REDIS_URL),
    reason="Two-process test requires TWO_PROCESS_DB_URL and TWO_PROCESS_REDIS_URL",
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEMO_PASSWORD = "AegisSandbox!Password2026"


def _read_log(log_path: Path) -> str:
    try:
        return log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
    except Exception as exc:
        return f"<unable to read log {log_path}: {exc}>"


def _wait_ready(base_url: str, proc: subprocess.Popen, log_path: Path, timeout_s: float = 20.0) -> dict:
    deadline = time.monotonic() + timeout_s
    last_body = ""
    while time.monotonic() < deadline:
        exit_code = proc.poll()
        if exit_code is not None:
            raise RuntimeError(
                f"Instance {base_url} terminated early with exit_code={exit_code}.\n"
                f"--- subprocess log ({log_path}) ---\n{_read_log(log_path)}"
            )
        try:
            r = httpx.get(f"{base_url}/ready", timeout=2.0)
            last_body = r.text
            if r.status_code == 200 and r.json().get("redis_subscriber_connected") is True:
                return r.json()
        except Exception as exc:
            last_body = repr(exc)
        time.sleep(0.25)
    raise RuntimeError(
        f"Instance {base_url} did not report redis_subscriber_connected=true "
        f"(last={last_body}).\n--- subprocess log ({log_path}) ---\n{_read_log(log_path)}"
    )


def _spawn_instance(port: int, log_path: Path) -> tuple[subprocess.Popen, object]:
    env = {
        **os.environ,
        "ENVIRONMENT": "staging",
        "AUTO_CREATE_SCHEMA": "false",
        "DATABASE_URL": PG_URL or "",
        "REDIS_URL": REDIS_URL or "",
        "JWT_SECRET_KEY": "ci-only-shared-two-process-jwt-secret-key-0123456789abcdef",
        "EVIDENCE_MASTER_KEY_B64": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        "WEBHOOK_SIGNING_SECRET": "ci-only-shared-webhook-signing-secret-0123456789abcdef",
        "PARTNER_CALLBACK_SECRET": "ci-only-shared-partner-callback-secret-0123456789abcdef",
        "LIVE_EMERGENCY_INTEGRATIONS_ENABLED": "false",
        "INDIA_ACTIVATION_ENABLED": "false",
        "AI_FEATURES_ENABLED": "false",
        "SIMULATION_MODE": "true",
    }
    log_fh = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=log_fh,
        stderr=subprocess.STDOUT,
    )
    return proc, log_fh


@pytest.mark.asyncio
async def test_two_real_fastapi_processes_pubsub_and_revocation():
    import websockets

    tmp_dir = Path(tempfile.gettempdir())
    log_a = tmp_dir / "aegis_instance_8101.log"
    log_b = tmp_dir / "aegis_instance_8102.log"

    proc_a, fh_a = _spawn_instance(8101, log_a)
    proc_b, fh_b = _spawn_instance(8102, log_b)
    url_a = "http://127.0.0.1:8101"
    url_b = "http://127.0.0.1:8102"
    try:
        ready_a = _wait_ready(url_a, proc_a, log_a)
        ready_b = _wait_ready(url_b, proc_b, log_b)
        assert ready_a["redis_subscriber_connected"] is True
        assert ready_b["redis_subscriber_connected"] is True

        async with httpx.AsyncClient(timeout=5.0) as client:
            # 1. Authenticate operator on Instance A
            op_login = await client.post(
                f"{url_a}/api/v1/auth/login",
                json={"email": "sam.operator@synthetic.example.org", "password": DEMO_PASSWORD},
            )
            assert op_login.status_code == 200, op_login.text
            op_token = op_login.json()["access_token"]
            tenant_id = op_login.json()["user"]["tenant_id"]

            # 2. Obtain single-use WS ticket from Instance A
            t_res = await client.post(
                f"{url_a}/api/v1/auth/ws-ticket",
                headers={"Authorization": f"Bearer {op_token}"},
            )
            assert t_res.status_code == 200, t_res.text
            ticket = t_res.json()["ticket"]

            # 3. Connect WebSocket to Instance B using ticket issued by Instance A
            ws_url = f"ws://127.0.0.1:8102/api/v1/ws/command/{tenant_id}?ticket={ticket}"
            async with websockets.connect(ws_url, open_timeout=5) as ws:
                # 4. Submit synthetic SOS on Instance A
                alice_login = await client.post(
                    f"{url_a}/api/v1/auth/login",
                    json={"email": "alice.member@synthetic.example.org", "password": DEMO_PASSWORD},
                )
                assert alice_login.status_code == 200, alice_login.text
                alice_token = alice_login.json()["access_token"]
                sos = await client.post(
                    f"{url_a}/api/v1/events",
                    headers={
                        "Authorization": f"Bearer {alice_token}",
                        "Idempotency-Key": f"two-proc-{int(time.time())}",
                    },
                    json={
                        "event_type": "SOS_ACTIVATED",
                        "occurred_at": datetime.now(timezone.utc).isoformat(),
                    },
                )
                assert sos.status_code == 202, sos.text
                inc_id = sos.json()["incident_id"]

                # 5. Operator on Instance B AUTOMATICALLY receives minimised event via Redis Pub/Sub
                raw_msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
                event = json.loads(raw_msg)
                assert event["type"] == "INCIDENT_RECEIVED"
                assert event["incident_id"] == inc_id
                assert "latitude" not in event
                assert "email" not in event

                # 6. Authoritative incident retrieval works on Instance B
                det = await client.get(
                    f"{url_b}/api/v1/incidents/{inc_id}",
                    headers={"Authorization": f"Bearer {op_token}"},
                )
                assert det.status_code == 200, det.text
                assert det.json()["delivery_state"] == "EVENT_PERSISTED"

                # 7. Revoke operator session on Instance A -> Instance B closes WebSocket!
                logout = await client.post(
                    f"{url_a}/api/v1/auth/logout",
                    headers={"Authorization": f"Bearer {op_token}"},
                )
                assert logout.status_code == 200, logout.text

                with pytest.raises(websockets.exceptions.ConnectionClosed):
                    await asyncio.wait_for(ws.recv(), timeout=5.0)
    finally:
        for p in (proc_a, proc_b):
            p.terminate()
        for p in (proc_a, proc_b):
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        for fh in (fh_a, fh_b):
            fh.close()
