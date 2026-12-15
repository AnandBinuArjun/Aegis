# Requirements Traceability Matrix

**Version:** 0.1 | **Status:** Living engineering tracker (updated each phase).

| Req ID | Source | Requirement | Implementation Target | Verification Test(s) | Status |
|---|---|---|---|---|---|
| P01 | PRD | Explicit SOS without navigating menus; accessible; survives retry | `backend/app/incidents/`, `apps/personal-mobile/`, `packages/event-contracts/` | `test_e2e_signed_sos_lifecycle_and_audit_chain` | `TESTED` |
| P02 | PRD | Distinct delivery status (queued, received, acknowledged, handoff, closed) | `backend/app/incidents/state_machine.py`, `apps/command-dashboard/` | `test_e2e_signed_sos_lifecycle_and_audit_chain` | `TESTED` |
| P03 | PRD | Consent: invite, accept, scope, expire, revoke; revoked fails immediately | `backend/app/guardians/` | `test_q05_guardian_consent_and_immediate_revocation` | `TESTED` |
| P04 | PRD | Safe journey deadline; missed check-in triggers policy workflow, no auto police dispatch | `backend/app/safety_sessions/`, `backend/app/orchestration/` | `test_safety_sessions_cyber_country_billing_and_log_redaction` | `TESTED` |
| P05 | PRD | Console: assign incident, record actions, escalate, audit every transition | `backend/app/incidents/`, `apps/command-dashboard/` | `test_e2e_signed_sos_lifecycle_and_audit_chain` | `TESTED` |
| P06 | PRD | Evidence: explicit upload, SHA-256 verification, chain of custody, controlled export | `backend/app/evidence/` | `test_q08_evidence_encryption_and_tamper_detection` | `TESTED` |
| P07 | PRD | Coverage & failure states; direct native emergency call (999/112) always available | `apps/personal-mobile/`, `apps/command-dashboard/`, `backend/app/compliance/` | `test_safety_sessions_cyber_country_billing_and_log_redaction` | `TESTED` |
| P08 | PRD | Accessibility: screen reader, large text, non-colour status, keyboard console | `apps/command-dashboard/`, `apps/website/`, `apps/personal-mobile/` | Manual real-device assistive-tech review pending | `IMPLEMENTED` |
| P09 | PRD | Tenant isolation: cross-tenant reads/writes denied | `backend/app/core/security.py`, `infrastructure/docker/postgres_rls.sql` | `test_q04_cross_tenant_and_t04_admin_isolation` | `TESTED` |
| Q01 | TESTING | Duplicate SOS yields one incident and same receipt | `backend/app/incidents/__init__.py` | `test_e2e_signed_sos_lifecycle_and_audit_chain` | `TESTED` |
| Q02 | TESTING | DB outage produces no false receipt | `backend/app/incidents/__init__.py` | Atomic commit before 202 (live DB outage drill pending) | `IMPLEMENTED` |
| Q03 | TESTING | Queue outage retains outbox record | `backend/workers/outbox_worker.py` | `test_q03_outbox_outage_retains_event_and_q06_partner_timeout` | `TESTED` |
| Q04 | TESTING | Cross-tenant request denied without disclosure | All API routers | `test_q04_cross_tenant_and_t04_admin_isolation` | `TESTED` |
| Q05 | TESTING | Revoked guardian denied on subsequent requests | `backend/app/guardians/__init__.py` | `test_q05_guardian_consent_and_immediate_revocation` | `TESTED` |
| Q06 | TESTING | Partner timeout leaves handoff unconfirmed & alerts operator | `backend/app/integrations/__init__.py` | `test_q03_outbox_outage_retains_event_and_q06_partner_timeout` | `TESTED` |
| Q07 | TESTING | AI outage leaves SOS pipeline unaffected | `backend/app/incidents/__init__.py` | `test_e2e_signed_sos_lifecycle_and_audit_chain` | `TESTED` |
| Q08 | TESTING | Evidence mutation fails digest verification | `backend/app/evidence/__init__.py` | `test_q08_evidence_encryption_and_tamper_detection` | `TESTED` |
| Q09 | TESTING | Disconnected watch shows clear failure/fallback | `packages/device-sdk/index.ts` | Physical watch hardware pending | `NOT_STARTED` |
| Q10 | TESTING | Critical actions usable with assistive tech | `apps/command-dashboard/`, `apps/website/` | Real-device assistive-tech test pending | `IMPLEMENTED` |
| Q11 | TESTING | Concurrent operator edits trigger 409 optimistic lock conflict | `backend/app/incidents/__init__.py` | `test_e2e_signed_sos_lifecycle_and_audit_chain` | `TESTED` |
| Q12 | TESTING | Recovery reconciles committed events | `backend/workers/outbox_worker.py` | DR restore exercise on Postgres pending | `IMPLEMENTED` |
| T01 | THREAT_MODEL | Coerced guardian enrollment mitigation | `backend/app/guardians/__init__.py` | `test_q05_guardian_consent_and_immediate_revocation` | `TESTED` |
| T02 | THREAT_MODEL | Cross-tenant IDOR mitigation | All routers + scoped queries | `test_q04_cross_tenant_and_t04_admin_isolation` | `TESTED` |
| T03 | THREAT_MODEL | Forged/replayed SOS mitigation | `backend/app/incidents/__init__.py` | `test_t03_replay_and_invalid_signature_rejected` | `TESTED` |
| T04 | THREAT_MODEL | Insider stalking mitigation | `backend/app/incidents/__init__.py`, `audit/` | `test_q04_cross_tenant_and_t04_admin_isolation` | `TESTED` |
| T05 | THREAT_MODEL | Evidence tampering mitigation | `backend/app/evidence/__init__.py` | `test_q08_evidence_encryption_and_tamper_detection` | `TESTED` |
| T06 | THREAT_MODEL | Queue DoS isolation | `backend/app/core/rate_limit.py`, outbox | Load test (k6) pending | `IMPLEMENTED` |
| T07 | THREAT_MODEL | Notification disclosure minimisation | `backend/app/notifications/__init__.py` | Privacy-safe minimal preview implemented | `IMPLEMENTED` |
| T08 | THREAT_MODEL | Compromised partner callback forgery | `backend/app/integrations/__init__.py` | `test_t08_partner_callback_signature_and_replay_window` | `TESTED` |
| T09 | THREAT_MODEL | AI false negative prevention | `backend/app/orchestration/__init__.py` | `test_e2e_signed_sos_lifecycle_and_audit_chain` | `TESTED` |
