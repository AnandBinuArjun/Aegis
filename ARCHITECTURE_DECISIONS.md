# Architecture Decision Records (ADR)

**Version:** 0.1 | **Status:** Proposed baseline decisions.

## ADR-001: Canonical Incident State Machine & Separate Delivery State
- **Context:** `AEGIS_HUMAN_STARTUP_CONCEPT.md` defines 8 states (`CREATED→...→CLOSED`), `engineering/API_CONTRACTS.md` defines 6 states (`RECEIVED→...→CLOSED`), and the Master Implementation Prompt defines 10 states (`RECEIVED`, `QUEUED`, `ACKNOWLEDGED`, `TRIAGE_IN_PROGRESS`, `RESPONSE_ASSIGNED`, `ESCALATED`, `RESPONSE_IN_PROGRESS`, `RESOLVED`, `CLOSED`, `REVIEWED`) plus separate delivery states.
- **Decision:** Adopt the 10-state incident lifecycle as canonical, with a strictly separate `delivery_state` enum (`LOCAL_PENDING`, `SERVER_RECEIVED`, `RESPONDER_NOTIFIED`, `RESPONDER_ACKNOWLEDGED`, `DELIVERY_FAILED`, `DELIVERY_UNKNOWN`).
- **Consequences:** Operators and users can never confuse server receipt with human responder acknowledgement. Critical (`P0`) incidents cannot auto-close on timeout.

## ADR-002: Monorepo Directory Structure
- **Context:** `REPOSITORY_SCAFFOLD.md` uses `services/core-api`, whereas the Master Prompt uses `backend/app/...`, `apps/command-dashboard`, `apps/personal-mobile`, `apps/website`, `apps/enterprise-portal`, `apps/guardian-portal`, `apps/admin-console`, `packages/...`, `integrations/...`, `infrastructure/...`.
- **Decision:** Adopt the Master Prompt monorepo layout while keeping existing spec directories (`product/`, `engineering/`, `security/`, `operations/`) intact.
- **Consequences:** All working specifications remain preserved with zero destructive deletions.

## ADR-003: API Versioning Prefix
- **Context:** Earlier docs used `/v1`; Master Prompt Section 14 specifies `/api/v1`.
- **Decision:** Serve all REST endpoints under `/api/v1` (with `/health` and `/ready` also available at root for container probes).

## ADR-004: ASEP v1.0 Event Naming & Backward Compatibility
- **Context:** `API_CONTRACTS.md` used `"SOS"`, Master Prompt specifies `"SOS_ACTIVATED"`, `"DURESS_ALERT"`, `"SAFETY_CHECK_MISSED"`, etc.
- **Decision:** Canonical event types use the Master Prompt enum names (`SOS_ACTIVATED`, etc.). Inbound `"SOS"` is mapped safely to `"SOS_ACTIVATED"` only with audit metadata noting the alias so an emergency alert is never rejected due to minor legacy naming.

## ADR-005: Visual Theme & WCAG 2.2 AA Contrast
- **Context:** `DESIGN_SYSTEM.md` lists navy `#142C46`, blue `#245DA8`, critical `#B42318`; Master Prompt lists navy `#0B1426`, blue `#2563EB`, teal `#0D9488`, white `#FFFFFF`, slate `#F8FAFC`/`#0F172A`/`#64748B`.
- **Decision:** Use the Master Prompt white-theme palette for the public website and personal-facing views, retain `#B42318` for critical severity indicators (always paired with icon + text label), and provide a dark-mode toggle on `AEGIS Command`.

## ADR-006: Modular Monolith, Database Portability & Simulated External Integrations
- **Context:** Production targets AWS London (`eu-west-2`), PostgreSQL/PostGIS, SQS, S3/KMS. This local engineering environment has Python 3.12 + SQLite (`aiosqlite`) and no Docker daemon or live AWS/partner credentials.
- **Decision:** Build the FastAPI backend as a modular monolith using SQLAlchemy 2.x async + Alembic with portable UUID/JSON/string column types that run natively on both PostgreSQL (via `asyncpg`, with `docker-compose.yml` + PostGIS) and SQLite (via `aiosqlite` for local execution and automated test suites). Isolate object storage, queues, monitoring partners, notifications, and billing behind clean adapter interfaces defaulting to clearly labelled local sandbox/simulator implementations. Guard live dispatch behind `LIVE_EMERGENCY_INTEGRATIONS_ENABLED=false` (hard fail if enabled without explicit approval token).
