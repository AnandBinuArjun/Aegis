# Product requirements document

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Scope
Adults enrolled in a UK institutional pilot; iOS/Android app, one validated watch integration, guardian invitations, time-limited journey sessions, incident console, evidence uploads and partner handoff. Exclude children, autonomous assault detection, public responder dispatch and custom hardware.
## Actors
Member, guardian, operator, supervisor, tenant administrator, privacy administrator, partner service. Guardians are not automatically entitled to location.
## Requirements
| ID | Requirement | Acceptance |
|---|---|---|
| P01 | Explicit SOS | Available without navigating menus; accessible alternative; event survives retry |
| P02 | Delivery status | Distinguish queued, server received, operator acknowledged, handoff and closed |
| P03 | Consent | Invite, accept, scope, expire and revoke; revoked tokens fail subsequent requests |
| P04 | Journey | User sets deadline; missed check-in triggers configured workflow, not automatic police dispatch |
| P05 | Console | Assign incident, record actions, escalate and audit every transition |
| P06 | Evidence | Explicit capture/upload, digest verification and authorised export |
| P07 | Coverage | Show coverage and failure states; direct native emergency call always available |
| P08 | Accessibility | Screen reader, large text, non-colour status, keyboard console |
| P09 | Tenant isolation | Cross-tenant reads and writes denied in API and database tests |
## Proposed pilot metrics
Measure durable delivery success by network condition, p95 acknowledgement latency, operator response time, false alerts, missed events, revocation latency and user comprehension. Initial engineering targets: p95 server receipt under 2 seconds on supported healthy networks; 99.9% monthly backend availability target, not an end-to-end guarantee. Operations SLA requires partner agreement.
## Exit criteria
Signed pilot agreement, trained operators, approved safety case, DPIA, independent test results, accessibility review and successful failure drills.
