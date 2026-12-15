# Technical Risk Register

**Version:** 0.1 | **Status:** Proposed baseline register.

| ID | Risk | Likelihood | Impact | Mitigation | Owner | Status |
|---|---|---|---|---|---|---|
| TR-01 | Loss of SOS event between HTTP commit and queue publish | Medium | Critical | Transactional outbox committed atomically with incident & event; durable worker polls & retries | CTO | Planned (Phase 3) |
| TR-02 | Cross-tenant data exposure via missing filter / IDOR | Medium | Critical | Mandatory `tenant_id` scoping on every service query, composite checks, PostgreSQL RLS DDL, negative tests | Security Architect | Planned (Phase 2) |
| TR-03 | False reassurance ("help is on the way" on server receipt) | High | Critical | Separate `delivery_state` from `incident_state`; explicit UI copy; never claim dispatch without confirmation | UX / Safety Lead | Planned (Phase 3-4) |
| TR-04 | Device spoofing / replay attack submitting forged SOS | Medium | High | Per-device Ed25519 signature verification, nonce + sequence tracking, idempotency keys, device revocation | Security Architect | Planned (Phase 3) |
| TR-05 | SQLite vs PostgreSQL behavioral divergence (locking, RLS, PostGIS) | Medium | High | Test locally on SQLite, verify migrations & RLS policies on PostgreSQL in CI (`docker-compose.yml` / GitHub Actions) | Backend Lead | Open |
| TR-06 | Missing physical mobile/watch hardware validation | High | High | Clearly label mobile/wearable code as unvalidated scaffold; require real-device lab before pilot | Mobile Lead | Open / Blocker |
| TR-07 | Partner monitoring API unavailable / uncontracted | High | Critical | Adapter pattern with simulated partner; live dispatch disabled by hard guard | COO / CTO | Open / Blocker |
| TR-08 | Evidence tampering or unlawful indefinite retention | Low | High | SHA-256 verification, immutable custody log, separate derived previews, legal holds + retention jobs | Privacy / Forensics | Planned (Phase 6) |
| TR-09 | Coerced guardian enrollment or abusive partner tracking | Medium | Critical | Purpose- and time-limited sharing grants, immediate revocation, no permanent tracking, specialist review | Safeguarding Lead | Planned (Phase 2) |
| TR-10 | AI hallucination or outage suppressing emergency alert | Low | Critical | Deterministic rule-based routing; AI strictly optional & isolated; kill switch | AI Lead | Planned (Phase 3) |
