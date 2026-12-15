# Local Development Guide

**Version:** 0.1 | **Status:** Sandbox / synthetic development only.

## Prerequisites
- Python 3.12+ (for backend, tests, and device simulator)
- Node.js 20+ (optional for future Next.js/Expo workspace packages)
- Docker & Docker Compose (optional — required for PostgreSQL 16 + PostGIS + Redis stack)

## Quick Start (Standalone Python + SQLite)

From repository root (`AEGIS_HUMAN_ENGINEERING/`):

```powershell
# Windows PowerShell
cd backend
python -m pip install -e ".[dev]"
python -m app.seed
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```bash
# Linux / macOS
cd backend
python3 -m pip install -e ".[dev]"
python3 -m app.seed
python3 -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Quick Start (Docker Compose — PostgreSQL/PostGIS + Redis)

```bash
cp .env.example .env
docker compose up --build
```

PostgreSQL automatically applies `infrastructure/docker/postgres_rls.sql` on initial database creation.

## Synthetic Test Accounts (LOCAL DEVELOPMENT ONLY)

Password for all synthetic accounts: `AegisSandbox!Password2026`

| Email | Role | Tenant |
|---|---|---|
| `alice.member@synthetic.example.org` | `PERSONAL_USER` | `demo-university-uk` |
| `maya.guardian@synthetic.example.org` | `GUARDIAN` | `demo-university-uk` |
| `sam.operator@synthetic.example.org` | `SAFETY_OPERATOR` | `demo-university-uk` |
| `claire.supervisor@synthetic.example.org` | `INCIDENT_SUPERVISOR` | `demo-university-uk` |
| `dev.reviewer@synthetic.example.org` | `EVIDENCE_REVIEWER` | `demo-university-uk` |
| `nina.admin@synthetic.example.org` | `ORGANISATION_ADMIN` | `demo-university-uk` |
| `auditor@synthetic.example.org` | `COMPLIANCE_AUDITOR` | `demo-university-uk` |
| `bob.other@synthetic.example.org` | `PERSONAL_USER` | `partner-campus-b` |
| `op.other@synthetic.example.org` | `SAFETY_OPERATOR` | `partner-campus-b` |

## Simulate a Signed SOS Event

```bash
python integrations/simulators/device_simulator.py --base-url http://127.0.0.1:8000
```

## Open the UIs
- **AEGIS Command (Operator Console):** open `apps/command-dashboard/index.html` in a browser (sign in with `sam.operator@synthetic.example.org`).
- **Public Website:** open `apps/website/index.html` in a browser.
- **Interactive OpenAPI Docs:** `http://127.0.0.1:8000/docs` (exported statically at `docs/openapi.json`).

## Running Automated Tests

```bash
cd backend
python -m pytest -v
```
