# Phase 20 Acceptance Report

**Date:** 2026-12-15 | **Base commit:** `393205dfb174a10c6f3d606bcdd6213266b5230d` (7/7 CI PASS)  
**Phase 20 Status:** **`INCOMPLETE`** locally (restricted-role API runtime architecture, `SECURITY DEFINER` identity bootstrap, `since_iso` resync cursor, and 8th CI job `restricted-role-api-e2e` are implemented; pending push + CI confirmation and native mobile SQLite/SQLCipher DB + hardware gates).  
**Safety Status:** **NOT READY FOR LIVE EMERGENCY USE** (`LIVE_EMERGENCY_INTEGRATIONS_ENABLED=false`).

## Changes Implemented
1. **P0 — Automatic Transaction-Scoped RLS Context:**
   - Updated [database.py](../backend/app/core/database.py) `get_db(request)` to extract the verified JWT `tid` claim and invoke `set_tenant_context(session, tid)` (`is_local=true`, reset on exit) before protected queries run.
   - Updated [security.py](../backend/app/core/security.py) `get_current_principal()` to establish tenant context inside `session.begin()` before querying `auth_sessions`.
   - Updated [main.py](../backend/app/main.py) `/ready` probe to stop querying tenant-RLS `outbox_events` without tenant context.
2. **P0 — Narrowly Scoped Identity-Bootstrap Functions:**
   - Added `aegis_lookup_login_membership(text, text)` and `aegis_lookup_session_tenant(text)` (`SECURITY DEFINER`, `SET search_path = public`, `EXECUTE` granted only to `aegis_app`) in [postgres_rls.sql](../infrastructure/docker/postgres_rls.sql) and wired into [identity/\_\_init\_\_.py](../backend/app/identity/__init__.py) — zero `BYPASSRLS` or superuser privileges for the application role.
3. **P0 — Real Restricted-Role API E2E Test & 8th CI Job:**
   - Created [test_restricted_role_api_e2e.py](../backend/tests/test_restricted_role_api_e2e.py) launching a real `uvicorn` server with `DATABASE_URL=postgresql+asyncpg://aegis_app:...` executing login, refresh, device registration, SOS, resync cursor, operator ACK, cross-tenant `404` denial, audit-chain verify, and logout revocation.
   - Added `restricted-role-api-e2e` (8th job) to [.github/workflows/ci.yml](../.github/workflows/ci.yml).
4. **P1 — Authoritative Resynchronisation Cursor:**
   - Added `since_iso` timestamp cursor to `GET /api/v1/incidents` in [incidents/\_\_init\_\_.py](../backend/app/incidents/__init__.py).

## Exact Verification Matrix
| Check | Command / Job | Status |
|---|---|---|
| Local E2E + Phase 12 regression suite | `python -m pytest -v backend/tests/test_aegis_e2e_and_security.py backend/tests/test_phase12_hardening.py` | **PASSED** (`16 passed in 49.89s`, 0 warnings) |
| Bandit SAST | `python -m bandit -r backend/app backend/workers -ll -f txt` | **PASSED** (`0 High, 0 Medium` across `6,163` LOC, `10 Low`) |
| Live restricted-role `aegis_app` FastAPI API workflow | CI `restricted-role-api-e2e` (8th job) | **WIRED_IN_CI** (runs on push) |
| Transactional mobile SQLite/SQLCipher DB & native builds | Pending Expo native toolchain & hardware | **NOT_EXECUTED** |
| Release gates G01–G15 | External reviews/contracts | **BLOCKED / REQUIRES_HUMAN_APPROVAL** |
