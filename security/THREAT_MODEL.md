# Threat model and abuse cases

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Assets and adversaries
Location, identity, safety plans, evidence, incident availability; abusive partners, compromised guardians, malicious insiders, fraudsters and external attackers. Trust boundaries: device/API, tenant, operator, partner and storage.
| ID | Threat | Mitigation | Verification |
|---|---|---|---|
| T01 | Coerced guardian enrollment | explicit scope, safe revocation, specialist review | coercion tabletop |
| T02 | Cross-tenant IDOR | scoped queries and RLS | negative API tests |
| T03 | Forged/replayed SOS | device auth, idempotency, anomaly review | replay test |
| T04 | Insider stalking | assignment access, audit, access review | unauthorised lookup test |
| T05 | Evidence tampering | digest, versioned custody, restricted export | mutation test |
| T06 | Queue denial of service | isolation, capacity, abuse controls, fallback | load/failure test |
| T07 | Notification disclosure | minimal content, safe channel preference | lock-screen review |
| T08 | Compromised partner | scoped credentials, signature validation, revoke | callback forgery test |
| T09 | AI false negative | deterministic SOS routing | model outage test |
## Residual risk
Device compromise, coercion and unavailable connectivity cannot be eliminated. Safety lead reviews mitigations with survivor advocates. No live release with unaccepted catastrophic hazard.
