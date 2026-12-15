"""Phase 18 deterministic cross-instance WebSocket Pub/Sub tests (no external Redis needed)."""

from __future__ import annotations

import pytest

from app.incidents.ws_security import SecureCommandWebSocketHub


@pytest.mark.asyncio
async def test_cross_instance_broadcast_minimisation_echo_and_revocation():
    bus: list[str] = []

    hub_a = SecureCommandWebSocketHub(instance_id="inst-a")
    hub_b = SecureCommandWebSocketHub(instance_id="inst-b")
    hub_a.set_publisher(bus.append)
    hub_b.set_publisher(bus.append)

    msgs_b: list[dict] = []
    msgs_other_tenant: list[dict] = []
    closed_b: list[int] = []

    class FakeWS:
        def __init__(self, sink, closed_sink=None):
            self._sink = sink
            self._closed = closed_sink

        async def send_json(self, msg):
            self._sink.append(msg)

        async def close(self, code=1000, reason=""):
            if self._closed is not None:
                self._closed.append(code)

    hub_b.register(FakeWS(msgs_b, closed_b), "tenant-a", "op-b", "sess-rev-1")
    hub_b.register(FakeWS(msgs_other_tenant), "tenant-b", "op-other", "sess-other")

    # 1. Broadcast on Instance A -> delivered to Tenant A on Instance B only, minimised
    await hub_a.broadcast(
        "tenant-a",
        {
            "type": "INCIDENT_RECEIVED",
            "incident_id": "inc-18",
            "severity": "P0",
            "latitude": 51.5,
            "longitude": -0.1,
            "email": "secret@synthetic.example.org",
        },
    )
    assert len(bus) == 1
    # Self-origin echo on A is ignored
    assert await hub_a.handle_remote_envelope(bus[0]) is False
    # Remote delivery on B succeeds for Tenant A ONLY
    assert await hub_b.handle_remote_envelope(bus[0]) is True
    assert len(msgs_b) == 1
    assert msgs_b[0]["incident_id"] == "inc-18"
    assert "latitude" not in msgs_b[0]
    assert "email" not in msgs_b[0]
    assert msgs_other_tenant == []

    # 2. Revoke session on Instance A -> closes socket on Instance B
    await hub_a.revoke_session("sess-rev-1")
    assert len(bus) == 2
    assert await hub_b.handle_remote_envelope(bus[1]) is True
    assert closed_b == [1008]
    assert hub_b.count_for_tenant("tenant-a") == 0
    assert hub_b.count_for_tenant("tenant-b") == 1
