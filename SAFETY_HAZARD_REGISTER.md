# Safety Hazard Register

**Version:** 0.1 | **Status:** Proposed baseline — requires safeguarding lead review before live pilot.

| Hazard ID | Hazard Description | Potential Harm | Engineering Control | Operational / Human Control | Status |
|---|---|---|---|---|---|
| HZ-01 | SOS silently lost before durable storage | Delayed or absent emergency help | Atomic DB commit + outbox before HTTP 202; explicit failure UI | Direct 999/112 call guidance; outage drill | `OPEN` |
| HZ-02 | User believes help is dispatched on server receipt | False reassurance during danger | Distinct `delivery_state` vs `incident_state`; copy review | Operator training & usability testing | `OPEN` |
| HZ-03 | Abusive partner gains live location | Stalking, coercive control, physical harm | Time-limited scoped grants, immediate revocation, access audit | Survivor-led abuse-case review | `OPEN` |
| HZ-04 | Unsafe lock-screen notification alerts abuser | Escalated risk to victim | Minimal notification text, user comms preference (`silent`) | Safeguarding specialist review | `OPEN` |
| HZ-05 | Coerced cancellation closes active emergency | Premature termination of response | Cancellation recorded as new event; `P0` never auto-closes | Supervisor review & coercion SOP | `OPEN` |
| HZ-06 | Untrained responder / vigilante dispatch | Physical confrontation / harm | Authorised role-based routing only; no volunteer dispatch | Contracted licensed partner only | `OPEN` |
| HZ-07 | AI outage or misclassification suppresses SOS | Missed critical emergency | Deterministic routing engine; zero AI dependency on SOS | Human-in-the-loop oversight | `OPEN` |
| HZ-08 | Billing failure suspends active emergency access | User abandoned during incident | Billing completely decoupled from ingestion & active incidents | Operational policy guarantee | `OPEN` |
| HZ-09 | Simulated test event reaches real emergency queue | Wasted emergency resources / panic | Hard `LIVE_EMERGENCY_INTEGRATIONS_ENABLED=false` guard; `is_simulated` flag | Separate sandbox accounts | `OPEN` |
