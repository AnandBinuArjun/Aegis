-- AEGIS HUMAN — PostgreSQL Row-Level Security (RLS) Policy Baseline
-- Apply to PostgreSQL 16+ after running Alembic migrations with a non-owner app role.
-- The backend sets app.current_tenant_id via set_config(..., true) on each request transaction.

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
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', tbl);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', tbl);
        EXECUTE format(
            'CREATE POLICY tenant_isolation_%I ON %I USING (tenant_id = current_setting(''app.current_tenant_id'', true))',
            tbl, tbl
        );
    END LOOP;
END $$;
