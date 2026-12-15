-- AEGIS HUMAN — Hardened PostgreSQL Row-Level Security (RLS) Policy
-- Phase 12: Non-owner restricted role (aegis_app), FORCE RLS, USING + WITH CHECK,
-- safe NULLIF check so missing app.current_tenant_id DENIES all access.
-- Apply after `alembic upgrade head`.

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'aegis_app') THEN
        CREATE ROLE aegis_app NOINHERIT LOGIN PASSWORD 'CHANGE_ME_USE_SECRETS_MANAGER';
    END IF;
END $$;

GRANT USAGE ON SCHEMA public TO aegis_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO aegis_app;
REVOKE DELETE, UPDATE, TRUNCATE ON TABLE audit_events FROM aegis_app;
REVOKE DELETE, UPDATE, TRUNCATE ON TABLE chain_of_custody_events FROM aegis_app;

DO $$
DECLARE
    tbl text;
    tenant_tables text[] := ARRAY[
        'organisation_memberships',
        'auth_sessions',
        'devices',
        'guardian_relationships',
        'sharing_grants',
        'consent_records',
        'safety_sessions',
        'safety_check_ins',
        'incidents',
        'safety_events',
        'location_samples',
        'incident_transitions',
        'outbox_events',
        'delivery_receipts',
        'playbook_executions',
        'notifications',
        'evidence_objects',
        'chain_of_custody_events',
        'cyber_safety_cases',
        'audit_events',
        'webhook_subscriptions',
        'data_subject_requests'
    ];
BEGIN
    FOREACH tbl IN ARRAY tenant_tables LOOP
        IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = tbl) THEN
            EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', tbl);
            EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', tbl);
            EXECUTE format('DROP POLICY IF EXISTS tenant_isolation_%I ON %I', tbl, tbl);
            EXECUTE format(
                'CREATE POLICY tenant_isolation_%I ON %I ' ||
                'USING (tenant_id = NULLIF(current_setting(''app.current_tenant_id'', true), '''')) ' ||
                'WITH CHECK (tenant_id = NULLIF(current_setting(''app.current_tenant_id'', true), ''''))',
                tbl, tbl
            );
        END IF;
    END LOOP;
END $$;
