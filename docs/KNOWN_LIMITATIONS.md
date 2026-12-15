# Known Limitations

**Version:** 0.1 | **Last updated:** 2026-12-15

1. **No live emergency service or monitoring partner integration:** All dispatch, partner handoffs, and notifications run exclusively against local sandbox simulators. `LIVE_EMERGENCY_INTEGRATIONS_ENABLED` is hard-blocked in `local`, `test`, and `staging`.
2. **Database divergence in local host:** This development host does not have Docker installed, so automated tests execute against SQLite (`aiosqlite`). A CI job (`postgres-migrations-and-rls` in `.github/workflows/ci.yml`) is now configured to test Alembic upgrade/downgrade, `postgres_rls.sql`, and the full pytest suite on PostgreSQL 16 + PostGIS, but it has not yet run on a Docker-enabled runner.
3. **Physical mobile & wearable hardware unverified:** `apps/personal-mobile/App.tsx` is a source scaffold only. Background execution, push notification delivery, Watch pairing, BLE buttons, and battery-saver behaviour have not been tested on physical iOS/Android devices.
4. **No independent penetration test, DPIA approval, safeguarding sign-off, or legal/insurance review completed:** Mandatory release gates G01–G15 in [RELEASE_READINESS.md](../RELEASE_READINESS.md) remain open.
5. **In-memory rate limiter:** Current `SlidingWindowRateLimiter` is single-process only. Replace with Redis-backed distributed limiter before multi-instance deployment.
6. **Lightweight evidence malware screening:** Current upload quarantine checks MIME type, size limit, executable headers, and EICAR test string. Production requires an isolated scanning engine (e.g., ClamAV / managed cloud scanner) in a quarantined S3 bucket.
7. **Evidence storage adapter:** Pluggable `EvidenceStorageAdapter` (`backend/app/evidence/storage.py`) is implemented; `LocalEncryptedStorageAdapter` is active for dev/test. `S3KmsStorageAdapter` refuses unconfigured instantiation until AWS S3/KMS credentials and `boto3` are provisioned for staging/pilot.
8. **No AI inference integration:** `AI_FEATURES_ENABLED` defaults to `false`; `optional_ai_advisory_summary` is a deterministic stub with zero external model calls.
9. **India expansion disabled:** Country config for India (`IN`) is prepared architecturally, but `INDIA_ACTIVATION_ENABLED=false` pending legal, DPDP Act 2023, and local partner review.
10. **Cryptographic audit chain concurrency:** Per-tenant hash chain reads latest `entry_hash` inside the request transaction. Under high concurrent writes on PostgreSQL, add an advisory lock or serialized append queue to guarantee strictly linear chaining without forks.
