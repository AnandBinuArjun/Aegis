# API contracts

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Conventions
HTTPS JSON, /v1, OIDC access token, tenant derived from verified membership, UUID identifiers, UTC RFC3339 timestamps. Idempotency-Key required for event creation. Reject unknown event types and excessive payloads. Never trust client severity as final classification.
| Method | Route | Actor | Result |
|---|---|---|---|
| POST | /v1/events | enrolled device | 202 after durable commit |
| GET | /v1/incidents/{id} | scoped member/operator | current state |
| POST | /v1/incidents/{id}/actions | assigned operator | audited transition |
| POST | /v1/consents | member | scoped grant |
| DELETE | /v1/consents/{id} | member | revoke |
| POST | /v1/evidence/uploads | authorised member | short-lived upload grant |
| POST | /v1/evidence/{id}/complete | uploader | verification pending |
| POST | /v1/partner/callbacks | authenticated partner | idempotent receipt |
## Example event
```json
{"event_id":"550e8400-e29b-41d4-a716-446655440000","type":"SOS","occurred_at":"2026-12-15T12:00:00Z","device_id":"device-test-01","location":null,"schema_version":1}
```
Response: incident_id, event_id, status=RECEIVED, received_at. Duplicate identical request returns original receipt; same key with different body returns 409. 401 invalid auth, 403 denied scope, 422 invalid schema, 429 abuse limit, 503 unavailable. Emergency retry policy must not silently discard valid alerts. Partner callback signatures, replay window and credentials require contract-specific specification.
## Transition rules
RECEIVED → ACKNOWLEDGED → ASSESSED → HANDOFF_REQUESTED → HANDOFF_CONFIRMED → CLOSED; escalation may occur before assessment; failed handoff stays open. Record actor, reason, version and timestamp; optimistic concurrency returns 409.
