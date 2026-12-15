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

-- Narrowly scoped SECURITY DEFINER identity-bootstrap functions (Phase 20 P0).
-- Allows restricted `aegis_app` to authenticate /login and /refresh WITHOUT BYPASSRLS
-- or table-wide read access to `organisation_memberships` / `auth_sessions`.
CREATE OR REPLACE FUNCTION aegis_lookup_login_membership(p_user_id text, p_org_slug text DEFAULT NULL)
RETURNS TABLE (
    tenant_id text,
    role text,
    org_name text,
    org_slug text
)
LANGUAGE sql
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT m.tenant_id, m.role, o.name AS org_name, o.slug AS org_slug
    FROM organisation_memberships m
    JOIN organisations o ON o.id = m.tenant_id
    WHERE m.user_id = p_user_id
      AND m.status = 'ACTIVE'
      AND (p_org_slug IS NULL OR o.slug = p_org_slug)
    LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION aegis_lookup_session_tenant(p_refresh_hash text)
RETURNS text
LANGUAGE sql
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT tenant_id
    FROM auth_sessions
    WHERE refresh_token_hash = p_refresh_hash
       OR previous_refresh_hash = p_refresh_hash
    LIMIT 1;
$$;

REVOKE ALL ON FUNCTION aegis_lookup_login_membership(text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION aegis_lookup_session_tenant(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION aegis_lookup_login_membership(text, text) TO aegis_app;
GRANT EXECUTE ON FUNCTION aegis_lookup_session_tenant(text) TO aegis_app;
