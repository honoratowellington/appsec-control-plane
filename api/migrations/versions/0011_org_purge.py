"""Deleting an organization at the end of a contract (SEC-06, FECHAMENTO-v0.3 risk 6).

Only the operator CLI (`python -m acp.cli org delete`), with the migrator credentials, can
delete. Two conditions must hold for any row to go: the session is the migrator
(`acp_is_definer()`) and the transaction names the organization being deleted in
`app.purge_org`. The runtime role `acp_app` has no DELETE grant on these tables and can never
satisfy `acp_is_definer()`, so it gains nothing.

Append-only tables stay append-only for everything else. The platform audit is never deleted:
it keeps the record that the organization existed and was deleted, by whom and why.

Revision ID: 0011
Revises: 0010
"""

from alembic import op

revision = "0011"
down_revision = "0010"

UPGRADE = r"""
CREATE OR REPLACE FUNCTION acp_purge_org() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT CASE WHEN acp_is_definer() THEN acp_setting('app.purge_org')::uuid END
$$;

CREATE OR REPLACE FUNCTION acp_deny_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  -- The one exception: the migrator deleting the rows of the organization it is purging.
  IF TG_OP = 'DELETE' AND TG_TABLE_NAME <> 'platform_audit_event'
     AND acp_purge_org() IS NOT NULL THEN
    IF OLD.org_id = acp_purge_org() THEN
      RETURN OLD;
    END IF;
  END IF;
  RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
END $$;

-- Every tenant table (any table with org_id) can be read and deleted only for the purge.
DO $$
DECLARE t text;
BEGIN
  FOR t IN
    SELECT c.table_name FROM information_schema.columns c
    JOIN information_schema.tables tb ON tb.table_schema = c.table_schema
     AND tb.table_name = c.table_name AND tb.table_type = 'BASE TABLE'
    WHERE c.table_schema = 'public' AND c.column_name = 'org_id'
  LOOP
    EXECUTE format(
      'CREATE POLICY %I ON %I FOR DELETE USING (org_id = acp_purge_org())', t || '_org_purge', t);
    EXECUTE format(
      'CREATE POLICY %I ON %I FOR SELECT USING (org_id = acp_purge_org())', t || '_org_purge_select', t);
  END LOOP;
END $$;
CREATE POLICY organization_org_purge ON organization FOR DELETE USING (id = acp_purge_org());
CREATE POLICY organization_org_purge_select ON organization FOR SELECT USING (id = acp_purge_org());

-- People whose only organization was the deleted one: their account and sessions go too.
CREATE POLICY app_user_org_purge ON app_user FOR DELETE USING (acp_purge_org() IS NOT NULL);
CREATE POLICY user_session_org_purge ON user_session FOR DELETE USING (acp_purge_org() IS NOT NULL);
"""

DOWNGRADE = r"""
DROP POLICY user_session_org_purge ON user_session;
DROP POLICY app_user_org_purge ON app_user;
DROP POLICY organization_org_purge_select ON organization;
DROP POLICY organization_org_purge ON organization;
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT tablename, policyname FROM pg_policies
           WHERE schemaname = 'public' AND policyname LIKE '%\_org\_purge%'
             AND tablename NOT IN ('organization', 'app_user', 'user_session')
  LOOP
    EXECUTE format('DROP POLICY %I ON %I', r.policyname, r.tablename);
  END LOOP;
END $$;
CREATE OR REPLACE FUNCTION acp_deny_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_event is append-only';
END $$;
DROP FUNCTION acp_purge_org();
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
