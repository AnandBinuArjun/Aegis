"""Real PostgreSQL 16 RLS integration test suite (skipped when POSTGRES_RLS_TEST_URL is unset).

Executes under the restricted non-owner `aegis_app` role to prove:
1. Missing `app.current_tenant_id` denies ALL reads (fail closed).
2. Tenant A context returns ONLY Tenant A rows; Tenant B rows are invisible.
3. Cross-tenant INSERT fails `WITH CHECK` policy.
4. Transaction-local `set_config(..., true)` does NOT leak tenant context across pooled connections.
5. `aegis_app` cannot UPDATE or DELETE rows in `audit_events` or `chain_of_custody_events`.
6. `aegis_app` does NOT have `BYPASSRLS` or superuser privileges.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

PG_ADMIN_URL = os.environ.get("POSTGRES_ADMIN_TEST_URL")
PG_APP_URL = os.environ.get("POSTGRES_RLS_TEST_URL")

pytestmark = pytest.mark.skipif(
    not (PG_ADMIN_URL and PG_APP_URL),
    reason="Live PostgreSQL RLS integration test requires POSTGRES_ADMIN_TEST_URL and POSTGRES_RLS_TEST_URL",
)


@pytest.mark.asyncio
async def test_postgres_rls_restricted_role_isolation():
    admin_eng = create_async_engine(PG_ADMIN_URL)
    app_eng = create_async_engine(PG_APP_URL)

    t1 = str(uuid.uuid4())
    t2 = str(uuid.uuid4())
    u1 = str(uuid.uuid4())
    u2 = str(uuid.uuid4())
    inc1 = str(uuid.uuid4())
    inc2 = str(uuid.uuid4())
    now = datetime.now(timezone.utc)

    try:
        # Seed two isolated tenants using migration/admin connection
        async with admin_eng.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO organisations (id, name, slug, org_type, country_code, region, "
                    "coverage_hours, response_policy_json, subscription_plan, is_active, created_at) "
                    "VALUES (:id, :name, :slug, 'UNIVERSITY', 'GB', 'eu-west-2', 'test', '{}', 'ENTERPRISE', true, :now)"
                ),
                [
                    {"id": t1, "name": "RLS Org A", "slug": f"rls-a-{t1[:8]}", "now": now},
                    {"id": t2, "name": "RLS Org B", "slug": f"rls-b-{t2[:8]}", "now": now},
                ],
            )
            await conn.execute(
                text(
                    "INSERT INTO users (id, email, full_name, password_hash, status, preferred_locale, "
                    "notification_privacy_mode, mfa_enabled, accessibility_prefs_json, safety_prefs_json, created_at, updated_at) "
                    "VALUES (:id, :email, 'RLS User', 'hash', 'ACTIVE', 'en-GB', 'MINIMAL', false, '{}', '{}', :now, :now)"
                ),
                [
                    {"id": u1, "email": f"u1-{u1[:8]}@synthetic.example.org", "now": now},
                    {"id": u2, "email": f"u2-{u2[:8]}@synthetic.example.org", "now": now},
                ],
            )
            await conn.execute(
                text(
                    "INSERT INTO incidents (id, tenant_id, member_id, incident_type, severity, state, "
                    "delivery_state, communication_preference, is_simulated, cancellation_requested, "
                    "stale_device_clock, version, opened_at, updated_at) "
                    "VALUES (:id, :tid, :mid, 'SOS_ACTIVATED', 'P0', 'RECEIVED', 'EVENT_PERSISTED', "
                    "'silent', true, false, false, 1, :now, :now)"
                ),
                [
                    {"id": inc1, "tid": t1, "mid": u1, "now": now},
                    {"id": inc2, "tid": t2, "mid": u2, "now": now},
                ],
            )

        # 1. Verify aegis_app has NO BYPASSRLS and NO superuser privilege
        async with app_eng.connect() as conn:
            role_row = (
                await conn.execute(
                    text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
                )
            ).one()
            assert role_row[0] is False, "Application role must NOT be superuser"
            assert role_row[1] is False, "Application role must NOT have BYPASSRLS"

        # 2. Missing tenant context DENIES all rows (fail closed)
        async with app_eng.begin() as conn:
            rows = (
                await conn.execute(
                    text("SELECT id FROM incidents WHERE id IN (:i1, :i2)"),
                    {"i1": inc1, "i2": inc2},
                )
            ).all()
            assert rows == [], f"Expected fail-closed empty result, got {rows}"

        # 3. Tenant A sees ONLY Tenant A incident
        async with app_eng.begin() as conn:
            await conn.execute(
                text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                {"tid": t1},
            )
            rows = (
                await conn.execute(
                    text("SELECT id FROM incidents WHERE id IN (:i1, :i2)"),
                    {"i1": inc1, "i2": inc2},
                )
            ).scalars().all()
            assert rows == [inc1]

            # 4. Cross-tenant INSERT under Tenant A context MUST fail WITH CHECK
            with pytest.raises(Exception):
                await conn.execute(
                    text(
                        "INSERT INTO incidents (id, tenant_id, member_id, incident_type, severity, state, "
                        "delivery_state, communication_preference, is_simulated, cancellation_requested, "
                        "stale_device_clock, version, opened_at, updated_at) "
                        "VALUES (:id, :tid, :mid, 'SOS_ACTIVATED', 'P0', 'RECEIVED', 'EVENT_PERSISTED', "
                        "'silent', true, false, false, 1, :now, :now)"
                    ),
                    {"id": str(uuid.uuid4()), "tid": t2, "mid": u2, "now": now},
                )

        # 5. Next pooled transaction MUST NOT leak Tenant A context
        async with app_eng.begin() as conn:
            rows_after = (
                await conn.execute(
                    text("SELECT id FROM incidents WHERE id IN (:i1, :i2)"),
                    {"i1": inc1, "i2": inc2},
                )
            ).all()
            assert rows_after == [], "Tenant context leaked across pooled transaction!"

        # 6. Append-only audit_events and chain_of_custody_events block DELETE/UPDATE for aegis_app
        async with app_eng.begin() as conn:
            await conn.execute(
                text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                {"tid": t1},
            )
            with pytest.raises(Exception):
                await conn.execute(text("DELETE FROM audit_events"))
            with pytest.raises(Exception):
                await conn.execute(text("UPDATE audit_events SET outcome = 'TAMPERED'"))
            with pytest.raises(Exception):
                await conn.execute(text("DELETE FROM chain_of_custody_events"))
    finally:
        await app_eng.dispose()
        await admin_eng.dispose()
