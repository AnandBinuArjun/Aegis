# Database schema baseline

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Logical entities
| Table | Key fields |
|---|---|
| tenants | id, name, region, coverage_policy_id |
| users | id, identity_subject, status |
| memberships | tenant_id, user_id, role |
| devices | id, tenant_id, user_id, public_key, revoked_at |
| incidents | id, tenant_id, member_id, state, version, opened_at |
| events | id, tenant_id, incident_id, device_id, type, received_at, payload_digest |
| consents | id, tenant_id, subject_id, grantee_id, scope, expires_at, revoked_at |
| locations | id, tenant_id, incident_id, geography, accuracy_m, captured_at |
| evidence | id, tenant_id, incident_id, object_key, sha256, verification_state |
| incident_actions | id, tenant_id, incident_id, actor_id, action, reason, created_at |
| outbox | id, tenant_id, event_id, published_at, attempts |
| audit_events | id, tenant_id, actor_id, resource_id, action, timestamp |
## Constraints
Composite tenant foreign keys prevent cross-tenant references. Unique device/event id and idempotency key scoped to principal. Row-level security with non-owner application role and explicit tenant context; test pool reuse. Index incident state/time and outbox unpublished age. Encrypt sensitive fields where justified; avoid sensitive payloads in audit metadata.
## Lifecycle
Retention jobs honour approved legal holds; deletion includes derived data and object versions subject to backup expiry. Migrations reviewed and tested on synthetic data; use expand/contract changes. This is a logical schema, not executable DDL.
