# PostgreSQL RLS Isolation Report

**Date:** 2026-12-15 | **Test File:** `backend/tests/test_postgres_rls_integration.py`

| Check | Status | Environment |
|---|---|---|
| Restricted `aegis_app` has no `SUPERUSER` or `BYPASSRLS` | `NOT_EXECUTED LOCALLY` / `CI_WIRED` | GitHub Actions PostgreSQL 16 + PostGIS |
| Missing `app.current_tenant_id` denies all reads | `NOT_EXECUTED LOCALLY` / `CI_WIRED` | GitHub Actions PostgreSQL 16 + PostGIS |
| Tenant A sees only Tenant A incidents | `NOT_EXECUTED LOCALLY` / `CI_WIRED` | GitHub Actions PostgreSQL 16 + PostGIS |
| Cross-tenant INSERT fails `WITH CHECK` | `NOT_EXECUTED LOCALLY` / `CI_WIRED` | GitHub Actions PostgreSQL 16 + PostGIS |
| Pooled connection does not leak tenant context | `NOT_EXECUTED LOCALLY` / `CI_WIRED` | GitHub Actions PostgreSQL 16 + PostGIS |
| `aegis_app` cannot `DELETE` from `audit_events` | `NOT_EXECUTED LOCALLY` / `CI_WIRED` | GitHub Actions PostgreSQL 16 + PostGIS |
| Empty tenant ID rejected by `set_tenant_context("")` | `PASSED` | Local pytest (`test_phase12_hardening.py`) |
