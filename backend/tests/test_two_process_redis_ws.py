"""P0-2: Real two-process FastAPI cross-instance integration test (PostgreSQL + Redis).

Starts two completely independent `uvicorn` processes (Instance A on 8101, Instance B on 8102).
Does NOT manually call `handle_remote_envelope()` — the real background Redis Pub/Sub
subscriber in each FastAPI lifespan must deliver broadcasts and revocations automatically.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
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


def _wait_ready(base_url: str, timeout_s: float = 20.0) -> dict:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"{base_url}/ready", timeout=2.0)
            if r.status_code == 200 and r.json().get("redis_subscriber_connected") is True:
                return r.json()
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Instance {base_url} did not report redis_subscriber_connected=true")


def _spawn_instance(port: int) -> subprocess.Popen:
    env = {
        **os.environ,
        "ENVIRONMENT": "local",
        "DATABASE_URL": PG_URL or "",
        "REDIS_URL": REDIS_URL or "",
        "LIVE_EMERGENCY_INTEGRATIONS_ENABLED": "false",
        "INDIA_ACTIVATION_ENABLED": "false",
        "AI_FEATURES_ENABLED": "false",
        "SIMULATION_MODE": "true",
    }
    return subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


@pytest.mark.asyncio
async def test_two_real_fastapi_processes_pubsub_and_revocation():
    import websockets

    proc_a = _spawn_instance(8101)
    proc_b = _spawn_instance(8102)
    url_a = "http://127.0.0.1:8101"
    url_b = "http://127.0.0.1:8102"
    try:
        ready_a = _wait_ready(url_a)
        ready_b = _wait_ready(url_b)
        assert ready_a["redis_subscriber_connected"] is True
        assert ready_b["redis_subscriber_connected"] is True

        async with httpx.AsyncClient(timeout=5.0) as client:
            # 1. Authenticate operator on Instance A
            op_login = await client.post(
                f"{url_a}/api/v1/auth/login",
                json={"email": "sam.operator@synthetic.example.org", "password": DEMO_PASSWORD},
            )
            assert op_login.status_code == 200
            op_token = op_login.json()["access_token"]
            tenant_id = op_login.json()["user"]["tenant_id"]

            # 2. Obtain single-use WS ticket from Instance A
            t_res = await client.post(
                f"{url_a}/api/v1/auth/ws-ticket",
                headers={"Authorization": f"Bearer {op_token}"},
            )
            assert t_res.status_code == 200
            ticket = t_res.json()["ticket"]

            # 3. Connect WebSocket to Instance B using ticket issued by Instance A
            ws_url = f"ws://127.0.0.1:8102/api/v1/ws/command/{tenant_id}?ticket={ticket}"
            async with websockets.connect(ws_url, open_timeout=5) as ws:
                # 4. Submit synthetic SOS on Instance A
                alice_login = await client.post(
                    f"{url_a}/api/v1/auth/login",
                    json={"email": "alice.member@synthetic.example.org", "password": DEMO_PASSWORD},
                )
                assert alice_login.status_code == 200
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
                assert sos.status_code == 202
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
                assert det.status_code == 200
                assert det.json()["delivery_state"] == "EVENT_PERSISTED"

                # 7. Revoke operator session on Instance A -> Instance B closes WebSocket!
                logout = await client.post(
                    f"{url_a}/api/v1/auth/logout",
                    headers={"Authorization": f"Bearer {op_token}"},
                )
                assert logout.status_code == 200

                with pytest.raises(websockets.exceptions.ConnectionClosed):
                    await asyncio.wait_for(ws.recv(), timeout=5.0)
    finally:
        proc_a.terminate()
        proc_b.terminate()
        proc_a.wait(timeout=5)
        proc_b.wait(timeout=5)
