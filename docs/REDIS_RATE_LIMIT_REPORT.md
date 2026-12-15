# Redis Rate Limiting Report

**Date:** 2026-12-15 | **Module:** `backend/app/core/rate_limit.py`

- **Algorithm:** Atomic server-side Redis Lua sorted-set sliding window (`ZREMRANGEBYSCORE`, `ZCARD`, `ZADD`, `PEXPIRE`).
- **Key isolation:** Emergency endpoints use `emergency:{tenant}:{user}` separate from ordinary API traffic.
- **Outage policy:** If Redis becomes unreachable, increments `telemetry_backend_errors`, logs a privacy-safe warning, and falls back to the isolated in-memory limiter — **never** silently dropping legitimate SOS events.
- **Verification:**
  - `test_redis_sliding_window_backend_contract`: **PASSED** (deterministic Lua contract test).
  - `test_p5_rate_limiter_emergency_survives_backend_outage`: **PASSED**.
  - Live multi-instance Redis load test: **NOT_EXECUTED** (requires Redis container/host).
