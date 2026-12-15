"""Hardened WebSocket authentication tickets and connection hub for AEGIS Command.

Security controls:
- Short-lived (30s), single-use opaque tickets issued via authenticated POST /api/v1/auth/ws-ticket.
  No long-lived bearer JWTs in WebSocket URL query strings.
- Strict origin allowlist validation before WebSocket.accept().
- Per-tenant and per-user connection caps.
- Immediate disconnect on session revocation.
- Minimised broadcast payloads (no coordinates, no personal identifiers).
"""

from __future__ import annotations

import json
import secrets
import threading
import time
from dataclasses import asdict, dataclass
from typing import Any

from fastapi import WebSocket

WS_TICKET_TTL_SECONDS = 30
MAX_CONNECTIONS_PER_TENANT = 100
MAX_CONNECTIONS_PER_USER = 5
MAX_WS_MESSAGE_BYTES = 1024


@dataclass(frozen=True)
class WebSocketTicket:
    user_id: str
    tenant_id: str
    role: str
    session_id: str
    expires_at: float


class RedisWebSocketTicketStore:
    """Atomic multi-instance WebSocket ticket store backed by Redis (`SET EX` + `GETDEL`).

    Allows Instance A to issue a single-use 30s ticket consumed atomically by Instance B.
    """

    def __init__(self, redis_client: Any, ttl_seconds: int = WS_TICKET_TTL_SECONDS) -> None:
        self._redis = redis_client
        self._ttl = ttl_seconds

    def issue(self, *, user_id: str, tenant_id: str, role: str, session_id: str) -> tuple[str, int]:
        raw = secrets.token_urlsafe(32)
        payload = json.dumps(
            {
                "user_id": user_id,
                "tenant_id": tenant_id,
                "role": role,
                "session_id": session_id,
                "expires_at": time.time() + self._ttl,
            }
        )
        self._redis.set(f"aegis:wst:{raw}", payload, ex=self._ttl)
        return raw, self._ttl

    def consume(self, ticket: str | None) -> WebSocketTicket | None:
        if not ticket:
            return None
        key = f"aegis:wst:{ticket}"
        raw = self._redis.getdel(key)
        if not raw:
            return None
        data = json.loads(raw)
        if float(data["expires_at"]) <= time.time():
            return None
        return WebSocketTicket(
            user_id=data["user_id"],
            tenant_id=data["tenant_id"],
            role=data["role"],
            session_id=data["session_id"],
            expires_at=float(data["expires_at"]),
        )


class WebSocketTicketStore:
    def __init__(self, ttl_seconds: int = WS_TICKET_TTL_SECONDS) -> None:
        self._ttl = ttl_seconds
        self._tickets: dict[str, WebSocketTicket] = {}
        self._lock = threading.Lock()

    def issue(self, *, user_id: str, tenant_id: str, role: str, session_id: str) -> tuple[str, int]:
        raw = secrets.token_urlsafe(32)
        now = time.monotonic()
        with self._lock:
            # Prune expired entries opportunistically
            expired = [k for k, v in self._tickets.items() if v.expires_at <= now]
            for k in expired:
                self._tickets.pop(k, None)
            self._tickets[raw] = WebSocketTicket(
                user_id=user_id,
                tenant_id=tenant_id,
                role=role,
                session_id=session_id,
                expires_at=now + self._ttl,
            )
        return raw, self._ttl

    def consume(self, ticket: str | None) -> WebSocketTicket | None:
        if not ticket:
            return None
        now = time.monotonic()
        with self._lock:
            entry = self._tickets.pop(ticket, None)
        if entry is None or entry.expires_at <= now:
            return None
        return entry

    def reset(self) -> None:
        with self._lock:
            self._tickets.clear()


@dataclass
class TrackedConnection:
    ws: WebSocket
    tenant_id: str
    user_id: str
    session_id: str


class SecureCommandWebSocketHub:
    def __init__(self) -> None:
        self._connections: dict[str, list[TrackedConnection]] = {}

    def can_connect(self, tenant_id: str, user_id: str) -> bool:
        tenant_conns = self._connections.get(tenant_id, [])
        if len(tenant_conns) >= MAX_CONNECTIONS_PER_TENANT:
            return False
        user_count = sum(1 for c in tenant_conns if c.user_id == user_id)
        return user_count < MAX_CONNECTIONS_PER_USER

    def register(self, ws: WebSocket, tenant_id: str, user_id: str, session_id: str) -> TrackedConnection:
        conn = TrackedConnection(ws=ws, tenant_id=tenant_id, user_id=user_id, session_id=session_id)
        self._connections.setdefault(tenant_id, []).append(conn)
        return conn

    def disconnect(self, conn: TrackedConnection) -> None:
        conns = self._connections.get(conn.tenant_id)
        if conns and conn in conns:
            conns.remove(conn)

    async def revoke_session(self, session_id: str) -> int:
        closed = 0
        for tenant_id, conns in list(self._connections.items()):
            to_close = [c for c in conns if c.session_id == session_id]
            for c in to_close:
                self.disconnect(c)
                try:
                    await c.ws.close(code=1008, reason="Session revoked")
                except Exception:
                    pass
                closed += 1
        return closed

    async def broadcast(self, tenant_id: str, message: dict[str, Any]) -> None:
        # Minimise payload: never include raw coordinates or user email/name in broadcasts.
        safe_keys = {"type", "incident_id", "severity", "incident_type", "state", "delivery_state", "version", "is_simulated"}
        safe_msg = {k: v for k, v in message.items() if k in safe_keys}
        conns = list(self._connections.get(tenant_id, []))
        for c in conns:
            try:
                await c.ws.send_json(safe_msg)
            except Exception:
                self.disconnect(c)

    def count_for_tenant(self, tenant_id: str) -> int:
        return len(self._connections.get(tenant_id, []))


ws_ticket_store: Any = WebSocketTicketStore()
ws_hub = SecureCommandWebSocketHub()


def get_ws_ticket_store() -> Any:
    return ws_ticket_store


def set_ws_ticket_store(store: Any) -> None:
    global ws_ticket_store
    ws_ticket_store = store


def reset_ws_ticket_store() -> None:
    global ws_ticket_store
    ws_ticket_store = WebSocketTicketStore()
