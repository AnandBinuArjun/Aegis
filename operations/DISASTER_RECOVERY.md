# Reliability and disaster recovery

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Proposed targets
Backend availability 99.9% monthly; RTO 60 minutes and RPO 5 minutes for general platform recovery, subject to validation. These targets are not acceptable substitutes for immediate emergency fallback. Committed alert durability requires separate testing.
## Controls
Multi-AZ database, encrypted point-in-time recovery, queue age alarms, outbox replay, independent status channel, on-call rotation, tested notification fallback. Do not advertise multi-region failover until tested and privacy-reviewed.
## Runbook
Detect → declare severity → inform operators → display degraded status → activate approved manual partner process → restore → reconcile every pending event → review. Avoid blind replay of stale emergency notifications; operator reviews context.
## Exercises
Quarterly restore and partner outage drill; measure actual RTO/RPO, event reconciliation and communication. Record failures and corrective actions.
