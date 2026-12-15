"""AEGIS Connect — Synthetic Ed25519 Device Simulator CLI.

Submits explicitly simulated, cryptographically signed ASEP v1.0 SOS events
to a local AEGIS HUMAN backend sandbox. NEVER connects to live emergency services.
"""

from __future__ import annotations

import argparse
import base64
import uuid
from datetime import datetime, timezone

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def main() -> None:
    parser = argparse.ArgumentParser(description="AEGIS HUMAN synthetic SOS device simulator")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--email", default="alice.member@synthetic.example.org")
    parser.add_argument("--password", default="AegisSandbox!Password2026")
    parser.add_argument("--event-type", default="SOS_ACTIVATED")
    args = parser.parse_args()

    priv = Ed25519PrivateKey.generate()
    pub_b64 = base64.b64encode(
        priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    ).decode("ascii")

    with httpx.Client(base_url=args.base_url, timeout=10.0) as client:
        login = client.post("/api/v1/auth/login", json={"email": args.email, "password": args.password})
        login.raise_for_status()
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        dev = client.post(
            "/api/v1/devices",
            headers=headers,
            json={
                "device_name": "CLI Synthetic Device",
                "device_type": "SIMULATOR",
                "integration_tier": "SIMULATED",
                "public_key_b64": pub_b64,
            },
        )
        dev.raise_for_status()
        device_id = dev.json()["id"]

        occurred = datetime.now(timezone.utc).isoformat()
        nonce = uuid.uuid4().hex
        idem_key = f"sim-{uuid.uuid4().hex}"
        msg = f"{args.event_type}|{device_id}|{occurred}|{nonce}|{idem_key}".encode("utf-8")
        sig_b64 = base64.b64encode(priv.sign(msg)).decode("ascii")

        resp = client.post(
            "/api/v1/events",
            headers={**headers, "Idempotency-Key": idem_key},
            json={
                "device_id": device_id,
                "event_type": args.event_type,
                "trigger_source": "SIMULATOR_CLI",
                "occurred_at": occurred,
                "location": {"latitude": 51.5074, "longitude": -0.1278, "accuracy_m": 25.0},
                "communication_preference": "silent",
                "nonce": nonce,
                "sequence_number": 1,
                "signature_b64": sig_b64,
            },
        )
        print(f"HTTP {resp.status_code}:", resp.json())


if __name__ == "__main__":
    main()
