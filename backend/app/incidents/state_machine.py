"""Explicit incident lifecycle state machine and separate delivery state model."""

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
    LOCAL_PENDING = "LOCAL_PENDING"
    SERVER_RECEIVED = "SERVER_RECEIVED"
    RESPONDER_NOTIFIED = "RESPONDER_NOTIFIED"
    RESPONDER_ACKNOWLEDGED = "RESPONDER_ACKNOWLEDGED"
    DELIVERY_FAILED = "DELIVERY_FAILED"
    DELIVERY_UNKNOWN = "DELIVERY_UNKNOWN"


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


# Legacy status documentation mapping (ADR-001)
LEGACY_STATE_MAPPING: dict[str, str] = {
    "CREATED": "RECEIVED",
    "ROUTED": "QUEUED",
    "ASSESSED": "TRIAGE_IN_PROGRESS",
    "HANDOFF_REQUESTED": "ESCALATED",
    "HANDOFF_CONFIRMED": "RESPONSE_IN_PROGRESS",
}
