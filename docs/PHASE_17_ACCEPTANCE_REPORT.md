# Phase 17 Acceptance Report

**Date:** 2026-12-15 | **Base commit:** `56b14688af9cb4f3335080517ec176fc7fde936e`  
**Phase 17 Status:** **`INCOMPLETE`** locally (new runtime Redis WS ticket wiring, live Playwright browser login→SOS→ACK E2E, and PostgreSQL backup/restore drill are implemented and wired into CI; pending push + CI run and external mobile/pilot approvals).  
**Safety Status:** **NOT READY FOR LIVE EMERGENCY USE** (`LIVE_EMERGENCY_INTEGRATIONS_ENABLED=false`).

## Changes Implemented in Phase 17
1. **P0 — Wired `RedisWebSocketTicketStore` into Runtime:**
   - Added `get_ws_ticket_store()` / `set_ws_ticket_store()` / `reset_ws_ticket_store()` in [ws_security.py](../backend/app/incidents/ws_security.py).
   - Wired `set_ws_ticket_store(RedisWebSocketTicketStore(client))` into `configure_redis_backends()` in [redis_client.py](../backend/app/core/redis_client.py).
   - Updated [identity/\_\_init\_\_.py](../backend/app/identity/__init__.py) and [incidents/\_\_init\_\_.py](../backend/app/incidents/__init__.py) to call `get_ws_ticket_store()`.
   - Updated [test_redis_live_integration.py](../backend/tests/test_redis_live_integration.py) to verify the real `configure_redis_backends()` → `get_ws_ticket_store()` runtime path against Redis 7.
2. **P1 — Full Live Playwright Browser E2E:**
   - Expanded [test_command_dashboard_playwright.py](../tests/e2e/test_command_dashboard_playwright.py) with `test_command_dashboard_live_login_sos_and_ack` (starts real `uvicorn` backend + static web server with explicit `CORS_ALLOWED_ORIGINS`, submits synthetic SOS, logs in via browser UI, opens incident, verifies `EVENT_PERSISTED`, clicks **Acknowledge**, asserts `RESPONDER_ACKNOWLEDGED`).
   - Added `pip install "./backend"` in CI `playwright-browser-e2e` job.
3. **P2 — PostgreSQL Backup & Restore Drill in CI:**
   - Added `pg_dump` → `CREATE DATABASE aegis_restore_check` → restore → row-count parity + measured duration check inside `postgres-migrations-and-rls` in [.github/workflows/ci.yml](../.github/workflows/ci.yml).

## Verification Matrix
| Check | Status | Notes |
|---|---|---|
| Bandit SAST | **PASSED** | `0 High, 0 Medium` across `5,933` LOC (`8 Low`) |
| `test_phase13_security.py` + `test_phase14_reliability.py` | **PASSED** | See latest pytest output (8 tests) |
| Live Redis runtime `RedisWebSocketTicketStore` | **WIRED_IN_CI** | Runs on push in `redis-multi-instance` |
| Live Playwright login → SOS → ACK | **WIRED_IN_CI** | Runs on push in `playwright-browser-e2e` |
| PostgreSQL `pg_dump` / restore drill | **WIRED_IN_CI** | Runs on push in `postgres-migrations-and-rls` |
| Transactional mobile SQLite/SQLCipher DB & native builds | **NOT_EXECUTED** | Requires Expo native toolchain & physical devices |
| Live emergency approvals (G01–G15) | **BLOCKED / REQUIRES_HUMAN_APPROVAL** | Pen test, DPIA, safeguarding, legal, partner contract |
