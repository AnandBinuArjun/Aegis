# Testing and verification plan

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Test matrix
| ID | Scenario | Expected result |
|---|---|---|
| Q01 | duplicate SOS | one incident, same receipt |
| Q02 | DB outage | no false receipt, visible failure |
| Q03 | queue outage | committed outbox retained, alarm |
| Q04 | cross-tenant request | denied, no disclosure |
| Q05 | revoked guardian | subsequent access denied |
| Q06 | partner timeout | handoff unconfirmed, operator alerted |
| Q07 | AI outage | SOS unaffected |
| Q08 | evidence mutation | verification fails |
| Q09 | watch disconnected | clear failure/fallback |
| Q10 | accessibility | critical actions usable with assistive tech |
| Q11 | concurrent operators | version conflict, no lost action |
| Q12 | restore | reconcile committed events and measure loss |
## Strategy
Unit state-machine tests, API contract tests, integration with real test DB, device lab, load and chaos tests, security penetration test, safeguarding tabletop and supervised pilot. All simulated alerts labelled; no live emergency calls during automated tests.
## Evidence
Record build SHA, environment, test data, commands, expected/actual, logs with redaction, reviewer and defect ID. No fabricated pass results. Trace P01–P09 to tests before release.
