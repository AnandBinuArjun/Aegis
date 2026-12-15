# Concurrency Test Report

**Date:** 2026-12-15

## Scenarios Covered
1. **Multi-worker outbox claiming (`test_p2_outbox_concurrent_claim_lease_recovery_and_dlq_requeue`):** Worker 1 claims an outbox row; Worker 2 receives 0 rows. Expiring Worker 1's lease allows Worker 3 to recover and claim the row.
2. **Concurrent audit hash-chain appends (`test_p6_concurrent_audit_chain_has_no_forks`):** 10 concurrent `record_audit()` calls execute via `asyncio.gather()` under the same tenant; `GET /api/v1/audit/verify-chain` confirms zero forks. On PostgreSQL, `pg_advisory_xact_lock` provides cross-process serialization.
3. **Concurrent operator optimistic locking (`test_e2e_signed_sos_lifecycle_and_audit_chain`):** Stale `expected_version` returns HTTP `409 Conflict`.
4. **Rate-limiter backend outage resilience (`test_p5_rate_limiter_emergency_survives_backend_outage`):** Simulated Redis failure increments outage telemetry and applies fallback without blocking emergency SOS.

> **Limitation:** PostgreSQL multi-process `FOR UPDATE SKIP LOCKED` and `pg_advisory_xact_lock` concurrency require execution on a live PostgreSQL 16 host (not available on this Docker-less Windows workstation).
