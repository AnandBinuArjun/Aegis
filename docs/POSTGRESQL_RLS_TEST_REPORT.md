# PostgreSQL RLS Test Report

**Date:** 2026-12-15 | **Status:** Policy hardened; live PostgreSQL execution **PENDING** Docker/CI runner.

## Hardening Implemented
- `infrastructure/docker/postgres_rls.sql` updated to:
  - Create non-owner restricted role `aegis_app` (`NOINHERIT LOGIN`).
  - Revoke `DELETE`, `UPDATE`, `TRUNCATE` from `aegis_app` on `audit_events` and `chain_of_custody_events`.
  - Apply `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` across all 22 tenant-scoped tables (including `delivery_receipts`).
  - Use both `USING` and `WITH CHECK` policies with `NULLIF(current_setting('app.current_tenant_id', true), '')` so missing/empty tenant context **denies** all reads and writes.
- `backend/app/core/database.py`: `set_tenant_context()` sets `is_local=true` (transaction-scoped) and `reset_tenant_context()` clears context in `get_db()` cleanup to prevent connection-pool leakage.
- `backend/app/main.py`: runtime `Base.metadata.create_all()` disabled in `pilot`/`production`.
- `backend/migrations/versions/0002_phase12_hardening.py`: explicit Alembic expand migration (`delivery_receipts`, `outbox_events` lease columns, forward status normalisation).

## Verification Matrix
| Check | Status | Notes |
|---|---|---|
| `set_tenant_context("")` rejects empty tenant ID | Automatically tested | See `test_p1_set_tenant_context_rejects_empty` |
| API-level cross-tenant isolation & Org Admin restriction | Automatically tested | SQLite (`test_q04_cross_tenant_and_t04_admin_isolation`) |
| Live PostgreSQL `aegis_app` RLS enforcement | **NOT_EXECUTED LOCALLY** | Docker not installed on workstation; configured in `.github/workflows/ci.yml` (`postgres-migrations-and-rls`) |
