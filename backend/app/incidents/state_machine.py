"""Explicit incident lifecycle state machine and 8-stage auditable delivery state model.

CRITICAL SAFETY INVARIANT:
- HTTP 202, a DB notification row, or queue publication NEVER equals RESPONDER_ACKNOWLEDGED.
- Do NOT display "help is on the way" until an authorised responder confirms an applicable response.
"""

from __future__ import annotations

import enum


class IncidentState(str, enum.Enum):
    RECEIVED = "RECEIVED"
    QUEUED = "QUEUED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    TRIAGE_IN_PROGRESS = "TRIAGE_IN_PROGRESS"
    RESPONSE_ASSIGNED = "RESPONSE_ASSIGNED"
    ESCALATED = "ESCALATED"
    RESPONSE_IN_PROGRESS = "RESPONSE_IN_PROGRESS"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"
    REVIEWED = "REVIEWED"


class DeliveryState(str, enum.Enum):
    # Client-side only (never persisted as authoritative server delivery)
    LOCAL_PENDING = "LOCAL_PENDING"
    # 1. Durably persisted in DB (HTTP 202 returned only after commit)
    EVENT_PERSISTED = "EVENT_PERSISTED"
    # 2. Claimed / placed on processing queue
    EVENT_QUEUED = "EVENT_QUEUED"
    # 3. Worker attempted outbound notification/partner dispatch
    DISPATCH_ATTEMPTED = "DISPATCH_ATTEMPTED"
    # 4. Transport/provider accepted request (NOT human receipt or delivery!)
    TRANSPORT_ACCEPTED = "TRANSPORT_ACCEPTED"
    # 5. Provider returned delivery confirmation receipt where supported
    DELIVERY_CONFIRMED = "DELIVERY_CONFIRMED"
    # 6. Human operator or authorised responder explicitly acknowledged
    RESPONDER_ACKNOWLEDGED = "RESPONDER_ACKNOWLEDGED"
    # 7. Delivery failed
    DELIVERY_FAILED = "DELIVERY_FAILED"
    # 8. Delivery outcome unknown (e.g., timeout, worker crash mid-flight)
    DELIVERY_UNKNOWN = "DELIVERY_UNKNOWN"

    # Legacy compatibility aliases (mapped in docs/EVENT_PROTOCOL.md)
    SERVER_RECEIVED = "SERVER_RECEIVED"
    RESPONDER_NOTIFIED = "RESPONDER_NOTIFIED"


# States considered "intermediate / potentially stuck" for P0/P1 reconciliation
INTERMEDIATE_DELIVERY_STATES = frozenset(
    {
        DeliveryState.EVENT_PERSISTED.value,
        DeliveryState.EVENT_QUEUED.value,
        DeliveryState.DISPATCH_ATTEMPTED.value,
        DeliveryState.TRANSPORT_ACCEPTED.value,
        DeliveryState.DELIVERY_UNKNOWN.value,
        DeliveryState.SERVER_RECEIVED.value,
        DeliveryState.RESPONDER_NOTIFIED.value,
    }
)


ALLOWED_TRANSITIONS: dict[IncidentState, frozenset[IncidentState]] = {
    IncidentState.RECEIVED: frozenset(
        {
            IncidentState.QUEUED,
            IncidentState.ACKNOWLEDGED,
            IncidentState.ESCALATED,
        }
    ),
    IncidentState.QUEUED: frozenset(
        {
            IncidentState.ACKNOWLEDGED,
            IncidentState.ESCALATED,
        }
    ),
    IncidentState.ACKNOWLEDGED: frozenset(
        {
            IncidentState.TRIAGE_IN_PROGRESS,
            IncidentState.RESPONSE_ASSIGNED,
            IncidentState.ESCALATED,
            IncidentState.RESPONSE_IN_PROGRESS,
            IncidentState.RESOLVED,
        }
    ),
    IncidentState.TRIAGE_IN_PROGRESS: frozenset(
        {
            IncidentState.RESPONSE_ASSIGNED,
            IncidentState.ESCALATED,
            IncidentState.RESPONSE_IN_PROGRESS,
            IncidentState.RESOLVED,
        }
    ),
    IncidentState.RESPONSE_ASSIGNED: frozenset(
        {
            IncidentState.ESCALATED,
            IncidentState.RESPONSE_IN_PROGRESS,
            IncidentState.RESOLVED,
        }
    ),
    IncidentState.ESCALATED: frozenset(
        {
            IncidentState.ACKNOWLEDGED,
            IncidentState.RESPONSE_ASSIGNED,
            IncidentState.RESPONSE_IN_PROGRESS,
            IncidentState.RESOLVED,
        }
    ),
    IncidentState.RESPONSE_IN_PROGRESS: frozenset(
        {
            IncidentState.ESCALATED,
            IncidentState.RESOLVED,
        }
    ),
    IncidentState.RESOLVED: frozenset(
        {
            IncidentState.CLOSED,
            IncidentState.ESCALATED,
        }
    ),
    IncidentState.CLOSED: frozenset(
        {
            IncidentState.REVIEWED,
        }
    ),
    IncidentState.REVIEWED: frozenset(),
}


def can_transition(from_state: str, to_state: str) -> bool:
    try:
        src = IncidentState(from_state)
        dst = IncidentState(to_state)
    except ValueError:
        return False
    return dst in ALLOWED_TRANSITIONS.get(src, frozenset())


LEGACY_STATE_MAPPING: dict[str, str] = {
    "CREATED": "RECEIVED",
    "ROUTED": "QUEUED",
    "ASSESSED": "TRIAGE_IN_PROGRESS",
    "HANDOFF_REQUESTED": "ESCALATED",
    "HANDOFF_CONFIRMED": "RESPONSE_IN_PROGRESS",
    "SERVER_RECEIVED": "EVENT_PERSISTED",
    "RESPONDER_NOTIFIED": "TRANSPORT_ACCEPTED",
}
