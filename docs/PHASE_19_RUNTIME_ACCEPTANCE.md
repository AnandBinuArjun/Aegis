# Phase 19 Runtime Acceptance Report

**Date:** 2026-12-15 | **Base commit:** `b02a1faa71887d7f5d4f03698ec02eb6616c0996`  
**Phase 19 Status:** **`INCOMPLETE`** locally (real async Redis Pub/Sub subscriber lifecycle and real two-process FastAPI test + dedicated 7th CI job are implemented; pending push + CI execution and remaining restricted-role API PG / native mobile DB gates).  
**Safety Status:** **NOT READY FOR LIVE EMERGENCY USE** (`LIVE_EMERGENCY_INTEGRATIONS_ENABLED=false`).

## Changes Implemented
1. **P0-1 — Real Async Redis Pub/Sub Subscriber Lifecycle (`redis_client.py` + `main.py`):**
   - Added `_run_subscriber_loop()` using `redis.asyncio` subscribed to `aegis:ws:events`, automatically routing incoming messages to `await ws_hub.handle_remote_envelope()`.
   - Starts in FastAPI `lifespan` (`start_redis_subscriber()`) and shuts down gracefully (`stop_redis_subscriber()`).
   - Automatic reconnect/resubscribe with bounded backoff on interruption.
   - Added `get_redis_health()` exposed on `GET /ready` (`redis_subscriber_connected`, `redis_subscriber_errors`, `redis_subscriber_last_error`).
2. **P0-2 — Real Two-Process FastAPI Integration Test:**
   - Added [test_two_process_redis_ws.py](../backend/tests/test_two_process_redis_ws.py) launching two independent `uvicorn` processes (`8101` and `8102`) sharing PostgreSQL 16 + Redis 7.
   - Verifies `/ready` reports `redis_subscriber_connected=true` on both instances, ticket issued on A connects WS on B, SOS submitted on A arrives automatically on B (no manual `handle_remote_envelope()` calls), authoritative incident fetch succeeds on B, and logout on A closes the WS on B.
3. **P1-3 — Dedicated CI Job:**
   - Added `two-process-ws-integration` (7th job) to [.github/workflows/ci.yml](../.github/workflows/ci.yml) and `websockets>=12.0` to `dev` extras in [pyproject.toml](../backend/pyproject.toml).

## Exact Verification Matrix
| Check | Status | Evidence |
|---|---|---|
| Local WS & cross-instance deterministic tests | **PASSED** | `5 passed in 8.05s` (`test_phase18_cross_instance.py` + `test_phase13_security.py`) |
| Bandit SAST | **PASSED** | `0 High, 0 Medium` across `6,113` LOC (`10 Low`) |
| Two real `uvicorn` processes + live Redis 7 + PG 16 | **WIRED_IN_CI** | Runs on push in `two-process-ws-integration` |
| Full restricted-role PostgreSQL API workflows | **NOT_EXECUTED** | Next remaining P0 gap |
| Transactional mobile SQLite/SQLCipher DB & hardware tests | **NOT_EXECUTED** | Requires Expo native toolchain & physical devices |
| Live emergency approvals (G01–G15) | **BLOCKED / REQUIRES_HUMAN_APPROVAL** | Pen test, DPIA, safeguarding, legal, partner contract |
