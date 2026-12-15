# Phase 18 Acceptance Report

**Date:** 2026-12-15 | **Base commit:** `161f2366addeb83b07deb62e2b86fe7a096cc931`  
**Phase 18 Status:** **`INCOMPLETE`** locally (cross-instance Redis Pub/Sub WS fanout & revocation are implemented and deterministically verified locally; live Redis 7 Pub/Sub test runs on push in GitHub Actions; full restricted-role API Postgres suite, transactional native mobile DB, and hardware testing remain open).  
**Safety Status:** **NOT READY FOR LIVE EMERGENCY USE** (`LIVE_EMERGENCY_INTEGRATIONS_ENABLED=false`).

## Changes Implemented
1. **Cross-Instance WebSocket Pub/Sub (`ws_security.py` + `redis_client.py`):**
   - Added `instance_id`, `set_publisher()`, `minimise_payload()`, `_broadcast_local()`, `_revoke_local()`, and `handle_remote_envelope()` to `SecureCommandWebSocketHub` (with self-origin echo suppression and dropped-message telemetry).
   - Wired `ws_hub.set_publisher(...)` onto Redis channel `aegis:ws:events` inside `configure_redis_backends()` and cleared it in `close_redis_client()`.
2. **Tests Added:**
   - [test_phase18_cross_instance.py](../backend/tests/test_phase18_cross_instance.py) — deterministic cross-instance broadcast, payload minimisation, echo suppression, tenant isolation, and session revocation.
   - Added `test_live_redis_pubsub_cross_instance_broadcast_and_revocation` to [test_redis_live_integration.py](../backend/tests/test_redis_live_integration.py) for live Redis 7 CI execution.

## Exact Verification Matrix
| Check | Command / Job | Status |
|---|---|---|
| Deterministic cross-instance WS fanout & revocation | `python -m pytest -v backend/tests/test_phase18_cross_instance.py` | **PASSED** (`1 passed in 3.05s`) |
| Bandit SAST | `python -m bandit -r backend/app backend/workers -ll -f txt` | **PASSED** (`0 High, 0 Medium` across `6,012` LOC, `8 Low`) |
| Live Redis 7 Pub/Sub cross-instance test | CI `redis-multi-instance` | **WIRED_IN_CI** (runs on push) |
| Full restricted-role PostgreSQL API workflow | Pending dedicated harness | **NOT_EXECUTED** |
| Transactional mobile SQLite/SQLCipher DB & native builds | Pending Expo native toolchain & hardware | **NOT_EXECUTED** |
| Release gates G01–G15 | External reviews/contracts | **BLOCKED / REQUIRES_HUMAN_APPROVAL** |
