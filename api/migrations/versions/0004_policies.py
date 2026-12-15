"""Policy Center (desired policy only, ADR-0013): scoped policies with immutable versions.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"

UPGRADE = r"""
CREATE TABLE policy (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id          uuid NOT NULL REFERENCES organization(id),
  scope_type      text NOT NULL CHECK (scope_type IN ('org','system','asset')),
  -- NULL for the organization scope; system or asset id otherwise.
  scope_id        uuid,
  current_version integer NOT NULL DEFAULT 0,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  CHECK ((scope_type = 'org') = (scope_id IS NULL))
);
CREATE UNIQUE INDEX policy_scope ON policy (org_id, scope_type, COALESCE(scope_id, '00000000-0000-0000-0000-000000000000'::uuid));

CREATE TABLE policy_version (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  org_id      uuid NOT NULL REFERENCES organization(id),
  policy_id   uuid NOT NULL REFERENCES policy(id),
  version     integer NOT NULL CHECK (version >= 1),
  rules       jsonb NOT NULL,
  comment     text NOT NULL DEFAULT '' CHECK (length(comment) <= 2000),
  created_by  uuid NOT NULL REFERENCES app_user(id),
  created_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (policy_id, version)
);
CREATE TRIGGER policy_version_append_only
  BEFORE UPDATE OR DELETE ON policy_version
  FOR EACH ROW EXECUTE FUNCTION acp_deny_mutation();

CREATE OR REPLACE FUNCTION acp_policy_scope_check() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.scope_type = 'system' THEN
    IF NOT EXISTS (SELECT 1 FROM system s WHERE s.id = NEW.scope_id AND s.org_id = NEW.org_id) THEN
      RAISE EXCEPTION 'policy scope belongs to another organization';
    END IF;
  ELSIF NEW.scope_type = 'asset' THEN
    IF NOT EXISTS (SELECT 1 FROM asset a WHERE a.id = NEW.scope_id AND a.org_id = NEW.org_id) THEN
      RAISE EXCEPTION 'policy scope belongs to another organization';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER policy_scope_check BEFORE INSERT OR UPDATE ON policy
  FOR EACH ROW EXECUTE FUNCTION acp_policy_scope_check();

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['policy','policy_version'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY %I ON %I USING (org_id = acp_current_org()) WITH CHECK (org_id = acp_current_org())', t || '_isolation', t);
  END LOOP;
END $$;

GRANT SELECT, INSERT, UPDATE ON policy TO acp_app;
GRANT SELECT, INSERT ON policy_version TO acp_app;
"""

DOWNGRADE = """
DROP TABLE policy_version, policy;
DROP FUNCTION acp_policy_scope_check();
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
