# Event Delivery Reliability Report

**Date:** 2026-12-15

## Delivery Semantics Corrected (Priority 0)
Explicit 8-stage delivery model in `backend/app/incidents/state_machine.py` with persisted `delivery_receipts` rows:
1. `EVENT_PERSISTED` (durable DB commit before HTTP 202)
2. `EVENT_QUEUED` (outbox event claimed by worker)
3. `DISPATCH_ATTEMPTED` (worker attempting outbound transport)
4. `TRANSPORT_ACCEPTED` (provider/simulator accepted transport — **NOT** human delivery)
5. `DELIVERY_CONFIRMED` (verified provider delivery receipt callback)
6. `RESPONDER_ACKNOWLEDGED` (explicit human operator/authorised responder acknowledgement)
7. `DELIVERY_FAILED`
8. `DELIVERY_UNKNOWN` (timeout or uncertain outcome)

Simulated notifications now write `TRANSPORT_ACCEPTED_SIMULATED` and never set `RESPONDER_NOTIFIED` or `RESPONDER_ACKNOWLEDGED`.

## Outbox Hardening (Priority 2)
- Atomic claiming (`SELECT ... FOR UPDATE SKIP LOCKED` on PostgreSQL; conditional check-and-set `UPDATE` on SQLite).
- Lease ownership (`lease_owner`, `lease_expires_at`, `claimed_at`) enabling crash recovery when a worker dies mid-flight.
- Exponential backoff with bounded jitter and dead-letter transition.
- Administrative recovery endpoint: `POST /api/v1/system/outbox/{outbox_id}/requeue` (audited).
- Stuck P0/P1 reconciliation endpoint: `POST /api/v1/system/reconcile-stuck`.
