# Security & Automated Test Report

**Date:** 2026-12-15 | **Environment:** Local Windows 11 sandbox, Python 3.12.10, SQLite (`aiosqlite`)  
**Status:** Automated unit/integration/security tests executed with real recorded outputs. **Not** a substitute for independent penetration testing or PostgreSQL/physical-device validation.

## 1. Automated Pytest Suite

**Command:** `python -m pytest -v backend/tests/`  
**Result:** **14 passed, 0 failed** in `74.00s` (1 deprecation warning: `HTTP_422_UNPROCESSABLE_ENTITY`)

| Test | Verification Target | Result |
|---|---|---|
| `test_health_and_safety_guards` | Hard deployment guard blocks `LIVE_EMERGENCY_INTEGRATIONS_ENABLED=true` in dev/test/staging | `PASSED` |
| `test_e2e_signed_sos_lifecycle_and_audit_chain` | End-to-end Ed25519 SOS → Q01 idempotency & 409 mismatch → outbox worker → operator ack → Q11 optimistic lock 409 → P0 close requires Supervisor → tamper-evident audit chain verified | `PASSED` |
| `test_t03_replay_and_invalid_signature_rejected` | Invalid Ed25519 signature (401), replayed nonce (409), non-increasing sequence (409) | `PASSED` |
| `test_q04_cross_tenant_and_t04_admin_isolation` | Tenant B read denied (404), same-tenant Org Admin denied private incident detail (403), Org Admin aggregated analytics contains no coordinates | `PASSED` |
| `test_q05_guardian_consent_and_immediate_revocation` | Unconsented guardian denied (403), accepted + granted access works, revocation immediately blocks access (403) | `PASSED` |
| `test_q03_outbox_outage_retains_event_and_q06_partner_timeout` | Outbox stays `PENDING` on simulated queue outage; partner timeout sets `delivery_state=DELIVERY_UNKNOWN` | `PASSED` |
| `test_q08_evidence_encryption_and_tamper_detection` | AES-256-GCM upload, Org Admin denied (403), reviewer SHA-256 verify OK, manifest export, ciphertext bit-flip detected as `TAMPER_DETECTED` | `PASSED` |
| `test_t08_partner_callback_signature_and_replay_window` | Forged HMAC rejected (401), expired timestamp rejected (401), valid signed callback accepted (`RESPONDER_ACKNOWLEDGED`) | `PASSED` |
| `test_refresh_rotation_reuse_detection_and_mfa` | Rotating refresh token, reuse detection revokes entire session (401 on access token), RFC 6238 TOTP MFA setup & verify | `PASSED` |
| `test_safety_sessions_cyber_country_billing_and_log_redaction` | Missed check-in → P2, AEGIS Cyber P3 case, GB (`999`/`112`) vs IN (`DISABLED_PENDING_APPROVAL`), idempotent billing webhook, sensitive-field log redaction | `PASSED` |
| `test_retention_preserves_legal_hold_and_deletes_unheld` | Retention dry-run & execution preserve `legal_hold=True`, soft-delete expired unheld evidence; unconfigured `S3KmsStorageAdapter` refuses instantiation | `PASSED` |
| `test_webhook_crud_ssrf_blocking_and_signing` | Role check (403), SSRF blocking (HTTP, localhost, `169.254.169.254`, `127.0.0.1`), HTTPS webhook CRUD, HMAC-SHA256 signing | `PASSED` |
| `test_device_revocation_cancellation_alias_and_dsr` | Device heartbeat + revocation blocks subsequent SOS (403), legacy `"SOS"` normalises to `"SOS_ACTIVATED"`, cancellation request keeps P0 open, DSR submit & list | `PASSED` |
| `test_rate_limiter_emergency_bucket_isolation` | Exhausting general rate-limit bucket does not block emergency SOS bucket | `PASSED` |

## 2. Static Application Security Testing (Bandit)

**Command:** `python -m bandit -r backend/app backend/workers -ll -f txt`  
**Result:** **0 High, 0 Medium** issues identified across `5,040` lines of code (`3 Low` informational findings, `0` skipped lines/files).
*(Resolved Bandit B104 on `webhooks.py` by using `ip.is_unspecified` instead of hardcoded `"0.0.0.0"` in the SSRF blocklist.)*

## 3. OpenAPI Specification Export

**Command:** `python -c "import json, sys; sys.path.insert(0, 'backend'); from app.main import app; ..."`  
**Result:** `docs/openapi.json` exported cleanly with **55 paths**.

## 4. Defect Found & Resolved During Testing
- Initial test run failed 9/10 logins with HTTP 422 because `email-validator` 2.4.0 rejects the reserved `.local` TLD in Pydantic `EmailStr`. Fixed synthetic fixtures to use `@synthetic.example.org`; re-ran suite and achieved 10/10 pass.

## 5. Remaining Security & Testing Gaps
- PostgreSQL 16 + PostGIS + Row-Level Security (`postgres_rls.sql`) not yet executed against a live Postgres container (Docker not installed locally).
- No independent penetration test, OWASP ZAP dynamic scan, k6 load test, Playwright E2E browser test, or physical mobile/wearable device test has been performed.
