# AEGIS HUMAN — Implementation Plan

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.  
**Last updated:** 2026-12-15

UK adult institutional pilot first; India expansion requires separate approval. Direct emergency calling must remain available; never promise rescue.

## Repository Audit Summary

Before implementation, all 24 existing Markdown specifications were read across root, `product/`, `engineering/`, `security/`, and `operations/`.

- **Existing code:** None (specification-only baseline).
- **Local toolchain:** Python 3.12.10 (`fastapi`, `sqlalchemy`, `alembic`, `aiosqlite`, `asyncpg`, `cryptography`, `PyJWT`, `pytest`, `bandit`, `pip_audit`, `cyclonedx-python-lib`), Node.js v26.13.0, Git. Docker, `pnpm`, and `ruff` are not installed on this workstation.
- **Contradictions resolved:** See [ARCHITECTURE_DECISIONS.md](ARCHITECTURE_DECISIONS.md) (ADR-001 through ADR-006).
- **Hard blockers for live deployment:** Monitoring partner contract, independent penetration test, DPIA sign-off, safeguarding specialist review, legal/insurance review, physical device lab testing.

## Phased Execution Plan

| Phase | Scope | Status | Key Deliverables |
|---|---|---|---|
| **Phase 0** | Repository audit & planning | `IN_PROGRESS` | `IMPLEMENTATION_PLAN.md`, `REQUIREMENTS_TRACEABILITY_MATRIX.md`, `ARCHITECTURE_DECISIONS.md`, `DEVELOPMENT_PROGRESS.md`, `TECHNICAL_RISK_REGISTER.md`, `DEPENDENCY_REGISTER.md`, `SAFETY_HAZARD_REGISTER.md`, `RELEASE_READINESS.md` |
| **Phase 1** | Monorepo foundation, backend core, DB schema, Alembic migrations, Docker Compose, CI/CD | `NOT_STARTED` | `backend/`, `packages/`, `docker-compose.yml`, `.env.example`, `.github/workflows/`, `infrastructure/` |
| **Phase 2** | Security foundation: OIDC-compatible JWT/MFA/refresh rotation, RBAC, tenant isolation, audit logging, consent | `NOT_STARTED` | `identity/`, `organisations/`, `audit/`, `guardians/` |
| **Phase 3** | ASEP v1.0 emergency event engine, Ed25519/HMAC device signatures, idempotency, transactional outbox, incident state machine, deterministic playbooks, simulated notifications/monitoring | `NOT_STARTED` | `devices/`, `incidents/`, `orchestration/`, `notifications/`, `workers/`, `integrations/simulators/` |
| **Phase 4** | AEGIS Command operator console (live incident queue, detail, assignment, escalation, timeline, audit, keyboard nav, dark/light theme) | `NOT_STARTED` | `apps/command-dashboard/` |
| **Phase 5** | AEGIS Personal mobile app source (Expo/React Native TS scaffold + core screens: SOS, delivery status, direct call, journeys, check-ins, guardians, devices, privacy) | `NOT_STARTED` | `apps/personal-mobile/` |
| **Phase 6** | AEGIS Evidence (encrypted upload, quarantine, SHA-256, chain of custody, export manifest, legal holds), Enterprise portal & Digital safety (AEGIS Cyber) | `NOT_STARTED` | `evidence/`, `cyber_safety/`, `apps/enterprise-portal/`, `apps/guardian-portal/`, `apps/admin-console/` |
| **Phase 7** | Device Integration SDK & Simulator (`packages/device-sdk`, `integrations/simulators`) | `NOT_STARTED` | TypeScript/Python SDK contracts, CLI/scripted SOS simulator |
| **Phase 8** | Public website (clean white theme, accessible, SEO/metadata, transparent status badges) | `NOT_STARTED` | `apps/website/` |
| **Phase 9** | Automated testing: functional, security (IDOR, cross-tenant, replay, tampering, privilege escalation), safety-critical failure injection, static security scan | `NOT_STARTED` | `backend/tests/`, `tests/`, `SECURITY_TEST_REPORT.md` |
| **Phase 10** | Documentation updates, Mermaid diagrams, OpenAPI export, pilot readiness package | `NOT_STARTED` | Updated core docs, `PILOT_DEPLOYMENT_GUIDE.md`, `KNOWN_LIMITATIONS.md`, `PRODUCTION_READINESS_REPORT.md` |
| **Phase 11** | Deferred future expansion (BLE mesh, smart rings, vehicles, Safe Network live ops, India activation, autonomous AI) | `DEFERRED` | Documented only behind disabled-by-default feature flags |

## End-to-End Engineering Milestone

A simulated/registered personal device activates an `SOS_ACTIVATED` event → authenticated & validated via ASEP v1.0 → durably committed to database + transactional outbox → incident created (`RECEIVED`, `P0`) → worker processes outbox → simulated notification/monitoring adapter runs → authorised operator acknowledges & transitions incident → full tamper-evident audit trail recorded. Core path operates with AI, billing, and analytics disabled.
