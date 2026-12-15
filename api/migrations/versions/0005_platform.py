"""Platform roles, Owner console data and time-boxed consultant grants (IAM-04/05, OWN-01/02/05).

The Owner context (app.platform = 'owner', bound by the API only after checking an active
platform_owner role) can read organizations, contracts, grants, staff and per-org usage
counters. It has no policy on systems, assets, policies, members or audit events, so it
cannot read technical customer data even if bound by mistake.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"

UPGRADE = r"""
CREATE OR REPLACE FUNCTION acp_is_platform_owner() RETURNS boolean
LANGUAGE sql STABLE AS $$ SELECT coalesce(acp_setting('app.platform') = 'owner', false) $$;

-- True only inside SECURITY DEFINER functions below (they run as the schema owner) and for
-- the migrator itself. acp_app can never satisfy it.
CREATE OR REPLACE FUNCTION acp_is_definer() RETURNS boolean
LANGUAGE sql STABLE AS $$ SELECT current_user = 'acp_migrator' $$;

-- Platform staff. Not tenant members: a role here grants no organization access by itself.
CREATE TABLE platform_role (
  user_id     uuid NOT NULL REFERENCES app_user(id),
  role        text NOT NULL CHECK (role IN ('platform_owner', 'consultant')),
  granted_by  text NOT NULL,
  granted_at  timestamptz NOT NULL DEFAULT now(),
  revoked_at  timestamptz,
  revoked_by  text,
  PRIMARY KEY (user_id, role, granted_at)
);
CREATE UNIQUE INDEX platform_role_active ON platform_role (user_id, role) WHERE revoked_at IS NULL;

-- Commercial state, independent from access (OWN-02): suspending a contract never revokes members.
CREATE TABLE customer_contract (
  org_id      uuid PRIMARY KEY REFERENCES organization(id),
  status      text NOT NULL DEFAULT 'trial' CHECK (status IN ('trial', 'active', 'suspended', 'ended')),
  plan        text NOT NULL DEFAULT '' CHECK (length(plan) <= 100),
  starts_on   date,
  ends_on     date,
  notes       text NOT NULL DEFAULT '' CHECK (length(notes) <= 2000),
  version     integer NOT NULL DEFAULT 1,
  updated_by  uuid NOT NULL REFERENCES app_user(id),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  CHECK (ends_on IS NULL OR starts_on IS NULL OR ends_on >= starts_on)
);

-- Consultant access is granted by the customer, for a role and a bounded period (IAM-05).
CREATE TABLE consultant_grant (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id      uuid NOT NULL REFERENCES organization(id),
  user_id     uuid NOT NULL REFERENCES app_user(id),
  role        text NOT NULL CHECK (role IN ('appsec', 'auditor')),
  reason      text NOT NULL CHECK (length(reason) BETWEEN 10 AND 1000),
  granted_by  uuid NOT NULL REFERENCES app_user(id),
  created_at  timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz NOT NULL,
  revoked_at  timestamptz,
  revoked_by  uuid REFERENCES app_user(id),
  CHECK (expires_at > created_at AND expires_at <= created_at + interval '90 days')
);
CREATE UNIQUE INDEX consultant_grant_active ON consultant_grant (org_id, user_id) WHERE revoked_at IS NULL;

-- Usage counters per org, maintained by SECURITY DEFINER triggers (OWN-05).
-- Counts only: no names, no technical content.
CREATE TABLE org_usage (
  org_id            uuid PRIMARY KEY REFERENCES organization(id),
  members_active    integer NOT NULL DEFAULT 0,
  systems_active    integer NOT NULL DEFAULT 0,
  assets_active     integer NOT NULL DEFAULT 0,
  last_activity_at  timestamptz,
  updated_at        timestamptz NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION acp_refresh_usage(o uuid) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  INSERT INTO org_usage (org_id, members_active, systems_active, assets_active, updated_at)
  VALUES (o,
    (SELECT count(*) FROM membership WHERE org_id = o AND status = 'active'),
    (SELECT count(*) FROM system WHERE org_id = o AND status = 'active'),
    (SELECT count(*) FROM asset WHERE org_id = o AND status = 'active'),
    now())
  ON CONFLICT (org_id) DO UPDATE SET members_active = EXCLUDED.members_active,
    systems_active = EXCLUDED.systems_active, assets_active = EXCLUDED.assets_active,
    updated_at = now();
$$;
CREATE OR REPLACE FUNCTION acp_usage_trigger() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
  PERFORM acp_refresh_usage(CASE WHEN TG_OP = 'DELETE' THEN OLD.org_id ELSE NEW.org_id END);
  RETURN NULL;
END $$;
CREATE TRIGGER membership_usage AFTER INSERT OR UPDATE OR DELETE ON membership
  FOR EACH ROW EXECUTE FUNCTION acp_usage_trigger();
CREATE TRIGGER system_usage AFTER INSERT OR UPDATE OR DELETE ON system
  FOR EACH ROW EXECUTE FUNCTION acp_usage_trigger();
CREATE TRIGGER asset_usage AFTER INSERT OR UPDATE OR DELETE ON asset
  FOR EACH ROW EXECUTE FUNCTION acp_usage_trigger();
CREATE OR REPLACE FUNCTION acp_activity_trigger() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
  INSERT INTO org_usage (org_id, last_activity_at) VALUES (NEW.org_id, NEW.occurred_at)
  ON CONFLICT (org_id) DO UPDATE SET last_activity_at = EXCLUDED.last_activity_at;
  RETURN NULL;
END $$;
CREATE TRIGGER audit_event_activity AFTER INSERT ON audit_event
  FOR EACH ROW EXECUTE FUNCTION acp_activity_trigger();

-- Owner actions are audited separately from tenant audit logs.
CREATE TABLE platform_audit_event (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  actor       text NOT NULL,
  action      text NOT NULL,
  target      text,
  detail      jsonb NOT NULL DEFAULT '{}'::jsonb,
  occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER platform_audit_event_append_only BEFORE UPDATE OR DELETE ON platform_audit_event
  FOR EACH ROW EXECUTE FUNCTION acp_deny_mutation();

-- RLS ---------------------------------------------------------------------
ALTER TABLE platform_role ENABLE ROW LEVEL SECURITY;        ALTER TABLE platform_role FORCE ROW LEVEL SECURITY;
ALTER TABLE customer_contract ENABLE ROW LEVEL SECURITY;    ALTER TABLE customer_contract FORCE ROW LEVEL SECURITY;
ALTER TABLE consultant_grant ENABLE ROW LEVEL SECURITY;     ALTER TABLE consultant_grant FORCE ROW LEVEL SECURITY;
ALTER TABLE org_usage ENABLE ROW LEVEL SECURITY;            ALTER TABLE org_usage FORCE ROW LEVEL SECURITY;
ALTER TABLE platform_audit_event ENABLE ROW LEVEL SECURITY; ALTER TABLE platform_audit_event FORCE ROW LEVEL SECURITY;

-- platform_role: own rows (to know one's roles), all rows in Owner context.
CREATE POLICY platform_role_select ON platform_role FOR SELECT
  USING (user_id = acp_current_user() OR acp_is_platform_owner() OR acp_is_definer());
-- Owners grant consultants; only the migrator (CLI, break-glass) grants or revokes owners.
CREATE POLICY platform_role_insert ON platform_role FOR INSERT WITH CHECK (
  acp_is_definer() OR (acp_is_platform_owner() AND role = 'consultant'));
CREATE POLICY platform_role_update ON platform_role FOR UPDATE
  USING (acp_is_definer() OR (acp_is_platform_owner() AND role = 'consultant'))
  WITH CHECK (acp_is_definer() OR (acp_is_platform_owner() AND role = 'consultant'));

CREATE POLICY customer_contract_owner ON customer_contract
  USING (acp_is_platform_owner()) WITH CHECK (acp_is_platform_owner());

-- consultant_grant: the customer manages it; the consultant reads own; Owner reads all.
CREATE POLICY consultant_grant_select ON consultant_grant FOR SELECT USING (
  org_id = acp_current_org() OR user_id = acp_current_user() OR acp_is_platform_owner());
CREATE POLICY consultant_grant_insert ON consultant_grant FOR INSERT WITH CHECK (org_id = acp_current_org());
CREATE POLICY consultant_grant_update ON consultant_grant FOR UPDATE
  USING (org_id = acp_current_org()) WITH CHECK (org_id = acp_current_org());

-- org_usage: written only by the definer triggers; read by Owner.
CREATE POLICY org_usage_owner ON org_usage FOR SELECT USING (acp_is_platform_owner());

-- Definer-only read paths (usage counters and lookups); see acp_is_definer().
CREATE POLICY org_usage_definer ON org_usage USING (acp_is_definer()) WITH CHECK (acp_is_definer());
CREATE POLICY membership_definer_select ON membership FOR SELECT USING (acp_is_definer());
CREATE POLICY system_definer_select ON system FOR SELECT USING (acp_is_definer());
CREATE POLICY asset_definer_select ON asset FOR SELECT USING (acp_is_definer());
CREATE POLICY organization_definer_select ON organization FOR SELECT USING (acp_is_definer());
CREATE POLICY audit_event_definer_select ON audit_event FOR SELECT USING (acp_is_definer());
CREATE POLICY app_user_definer_select ON app_user FOR SELECT USING (acp_is_definer());

CREATE POLICY platform_audit_owner ON platform_audit_event
  USING (acp_is_platform_owner() OR acp_is_definer())
  WITH CHECK (acp_is_platform_owner() OR acp_is_definer());

-- organization: names for Owner; and for consultants with an active grant.
CREATE POLICY organization_platform_select ON organization FOR SELECT USING (acp_is_platform_owner());
CREATE POLICY organization_grantee_select ON organization FOR SELECT USING (
  EXISTS (SELECT 1 FROM consultant_grant g WHERE g.org_id = organization.id
          AND g.user_id = acp_current_user() AND g.revoked_at IS NULL AND g.expires_at > now()));

-- app_user: Owner sees platform staff only; a tenant sees consultants it granted.
CREATE POLICY app_user_staff_select ON app_user FOR SELECT USING (
  acp_is_platform_owner() AND EXISTS (SELECT 1 FROM platform_role r WHERE r.user_id = app_user.id));
CREATE POLICY app_user_grantee_select ON app_user FOR SELECT USING (
  EXISTS (SELECT 1 FROM consultant_grant g WHERE g.user_id = app_user.id AND g.org_id = acp_current_org()));

-- Lookups returning an id only, for rows outside the caller's visibility.
CREATE OR REPLACE FUNCTION acp_find_consultant(p_email text) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  -- Only callable meaningfully from an organization context (the API checks org admin).
  SELECT u.id FROM app_user u JOIN platform_role r ON r.user_id = u.id
   WHERE acp_current_org() IS NOT NULL AND lower(u.email) = lower(p_email)
     AND r.role = 'consultant' AND r.revoked_at IS NULL AND u.disabled_at IS NULL
     AND u.email_verified
$$;
CREATE OR REPLACE FUNCTION acp_find_user(p_email text) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  -- Owner context only: find a user (who signed in at least once) to grant a platform role.
  SELECT u.id FROM app_user u
   WHERE acp_is_platform_owner() AND lower(u.email) = lower(p_email) AND u.disabled_at IS NULL
     AND u.email_verified
   ORDER BY u.created_at LIMIT 1
$$;
REVOKE ALL ON FUNCTION acp_find_consultant(text), acp_find_user(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION acp_find_consultant(text), acp_find_user(text) TO acp_app;

SELECT acp_refresh_usage(id) FROM organization;
UPDATE org_usage u SET last_activity_at = (SELECT max(occurred_at) FROM audit_event a WHERE a.org_id = u.org_id);

GRANT SELECT, INSERT, UPDATE ON platform_role, customer_contract, consultant_grant TO acp_app;
GRANT SELECT ON org_usage TO acp_app;
GRANT SELECT, INSERT ON platform_audit_event TO acp_app;
GRANT SELECT ON alembic_version TO acp_app;
"""

DOWNGRADE = """
REVOKE SELECT ON alembic_version FROM acp_app;
DROP FUNCTION acp_find_consultant(text);
DROP FUNCTION acp_find_user(text);
DROP POLICY membership_definer_select ON membership;
DROP POLICY system_definer_select ON system;
DROP POLICY asset_definer_select ON asset;
DROP POLICY organization_definer_select ON organization;
DROP POLICY audit_event_definer_select ON audit_event;
DROP POLICY app_user_definer_select ON app_user;
DROP POLICY app_user_staff_select ON app_user;
DROP POLICY app_user_grantee_select ON app_user;
DROP POLICY organization_platform_select ON organization;
DROP POLICY organization_grantee_select ON organization;
DROP TRIGGER membership_usage ON membership;
DROP TRIGGER system_usage ON system;
DROP TRIGGER asset_usage ON asset;
DROP TRIGGER audit_event_activity ON audit_event;
DROP TABLE platform_audit_event, org_usage, consultant_grant, customer_contract, platform_role;
DROP FUNCTION acp_usage_trigger();
DROP FUNCTION acp_activity_trigger();
DROP FUNCTION acp_refresh_usage(uuid);
DROP FUNCTION acp_is_platform_owner();
DROP FUNCTION acp_is_definer();
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
