# AEGIS Safety Event Protocol (ASEP v1.0)

**Version:** 1.0 | **Status:** Implemented in backend sandbox (`backend/app/incidents/`) and formalised in [asep-v1.0.schema.json](../packages/event-contracts/asep-v1.0.schema.json).

## Security Principles
- **Untrusted client payloads:** Identity (`member_id`), tenant (`tenant_id`), and final `severity` are always derived server-side from verified credentials and deterministic rules.
- **Location optional:** Emergency events (`SOS_ACTIVATED`, `DURESS_ALERT`) must be accepted when `location: null`.
- **Durable commit before acknowledgement:** HTTP `202 Accepted` is returned only after the `Incident`, `SafetyEvent`, `IncidentTransition`, `OutboxEvent`, and `AuditEvent` are atomically committed.
- **Replay & tamper protection:**
  - `Idempotency-Key` header deduplicates retries (identical payload returns original receipt; mismatched payload returns `409 Conflict`).
  - Enrolled devices with an Ed25519 public key must sign `"{event_type}|{device_id}|{occurred_at_iso}|{nonce}|{idempotency_key}"`.
  - Per-device `nonce` uniqueness and strictly increasing `sequence_number` prevent replay attacks.
- **Legacy alias policy:** `"SOS"` and `"PANIC"` map to `"SOS_ACTIVATED"` with an explicit `alias_note` so an emergency alert is never dropped due to minor client naming differences.

## Event Lifecycle

```mermaid
flowchart LR
    Device["Registered Device (Ed25519)"] -->|POST /api/v1/events| API["FastAPI Ingestion"]
    API -->|Verify JWT + Key + Nonce + Idempotency| DB[("PostgreSQL / SQLite\nIncident + Event + Outbox + Audit")]
    DB -->|202 Accepted\nSERVER_RECEIVED| Device
    DB --> Worker["Outbox Worker"]
    Worker -->|RESPONDER_NOTIFIED| Command["AEGIS Command Console"]
    Worker -->|Simulated / Contracted| Partner["Monitoring Partner Adapter"]
    Command -->|ACK (optimistic lock)| DB
```

## Incident State Machine vs Delivery State

```mermaid
stateDiagram-v2
    [*] --> RECEIVED
    RECEIVED --> QUEUED
    RECEIVED --> ACKNOWLEDGED
    QUEUED --> ACKNOWLEDGED
    ACKNOWLEDGED --> TRIAGE_IN_PROGRESS
    ACKNOWLEDGED --> RESPONSE_ASSIGNED
    ACKNOWLEDGED --> ESCALATED
    TRIAGE_IN_PROGRESS --> RESPONSE_ASSIGNED
    TRIAGE_IN_PROGRESS --> ESCALATED
    RESPONSE_ASSIGNED --> RESPONSE_IN_PROGRESS
    ESCALATED --> RESPONSE_IN_PROGRESS
    RESPONSE_IN_PROGRESS --> RESOLVED
    ACKNOWLEDGED --> RESOLVED
    RESOLVED --> CLOSED : Supervisor required for P0
    CLOSED --> REVIEWED
```

`delivery_state` (`LOCAL_PENDING`, `SERVER_RECEIVED`, `RESPONDER_NOTIFIED`, `RESPONDER_ACKNOWLEDGED`, `DELIVERY_FAILED`, `DELIVERY_UNKNOWN`) is strictly separate from `incident_state`. Never display "help is on the way" merely because `SERVER_RECEIVED` is returned.
