"""Systems and asset inventory (AST-01..06, IAM-03).

- system: business/audit unit, with criticality, data classification and owners.
- asset: globally unique per (org, provider, external_id); components point to a parent repo.
- system_asset: versioned M:N links (unlinking closes the row, history is kept).
- system_owner_event: append-only ownership history (AST-05).
- system_assignment: developer scope by system (IAM-03).

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"

UPGRADE = r"""
CREATE TABLE system (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id               uuid NOT NULL REFERENCES organization(id),
  name                 text NOT NULL CHECK (length(name) BETWEEN 1 AND 200),
  description          text NOT NULL DEFAULT '' CHECK (length(description) <= 2000),
  criticality          text NOT NULL DEFAULT 'unclassified'
                       CHECK (criticality IN ('unclassified','low','medium','high','critical')),
  data_classification  text NOT NULL DEFAULT 'unclassified'
                       CHECK (data_classification IN ('unclassified','public','internal','confidential','restricted')),
  business_owner_id    uuid REFERENCES app_user(id),
  technical_owner_id   uuid REFERENCES app_user(id),
  status               text NOT NULL DEFAULT 'active' CHECK (status IN ('active','decommissioned')),
  decommissioned_at    timestamptz,
  decommission_reason  text CHECK (length(decommission_reason) <= 2000),
  created_at           timestamptz NOT NULL DEFAULT now(),
  updated_at           timestamptz NOT NULL DEFAULT now(),
  version              integer NOT NULL DEFAULT 1,
  CHECK ((status = 'decommissioned') = (decommissioned_at IS NOT NULL))
);
CREATE UNIQUE INDEX system_org_name ON system (org_id, lower(name)) WHERE status = 'active';

CREATE TABLE asset (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id           uuid NOT NULL REFERENCES organization(id),
  kind             text NOT NULL CHECK (kind IN ('repository','component','application','api','workload')),
  provider         text NOT NULL DEFAULT 'manual' CHECK (provider IN ('manual','github','gitlab','azure_devops','bitbucket')),
  external_id      text NOT NULL CHECK (length(external_id) BETWEEN 1 AND 500),
  name             text NOT NULL CHECK (length(name) BETWEEN 1 AND 300),
  parent_id        uuid REFERENCES asset(id),
  path             text CHECK (length(path) <= 500),
  -- Coverage is independent from lifecycle (AST-06). Nothing is monitored before v0.4.
  coverage         text NOT NULL DEFAULT 'not_monitored'
                   CHECK (coverage IN ('not_monitored','monitored','stale','disconnected')),
  status           text NOT NULL DEFAULT 'active' CHECK (status IN ('active','retired')),
  retired_at       timestamptz,
  retire_reason    text CHECK (length(retire_reason) <= 2000),
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  version          integer NOT NULL DEFAULT 1,
  UNIQUE (org_id, provider, external_id),
  CHECK ((kind = 'component') = (parent_id IS NOT NULL)),
  CHECK ((status = 'retired') = (retired_at IS NOT NULL))
);
CREATE INDEX asset_org_kind ON asset (org_id, kind);

CREATE TABLE system_asset (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  org_id      uuid NOT NULL REFERENCES organization(id),
  system_id   uuid NOT NULL REFERENCES system(id),
  asset_id    uuid NOT NULL REFERENCES asset(id),
  linked_at   timestamptz NOT NULL DEFAULT now(),
  linked_by   uuid NOT NULL REFERENCES app_user(id),
  unlinked_at timestamptz,
  unlinked_by uuid REFERENCES app_user(id)
);
CREATE UNIQUE INDEX system_asset_active ON system_asset (system_id, asset_id) WHERE unlinked_at IS NULL;
CREATE INDEX system_asset_asset ON system_asset (asset_id);

CREATE TABLE system_owner_event (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  org_id      uuid NOT NULL REFERENCES organization(id),
  system_id   uuid NOT NULL REFERENCES system(id),
  owner_kind  text NOT NULL CHECK (owner_kind IN ('business','technical')),
  user_id     uuid REFERENCES app_user(id),
  changed_by  uuid NOT NULL REFERENCES app_user(id),
  changed_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX system_owner_event_system ON system_owner_event (system_id, changed_at);
CREATE TRIGGER system_owner_event_append_only
  BEFORE UPDATE OR DELETE ON system_owner_event
  FOR EACH ROW EXECUTE FUNCTION acp_deny_mutation();

CREATE TABLE system_assignment (
  org_id      uuid NOT NULL REFERENCES organization(id),
  system_id   uuid NOT NULL REFERENCES system(id),
  user_id     uuid NOT NULL REFERENCES app_user(id),
  assigned_at timestamptz NOT NULL DEFAULT now(),
  assigned_by uuid NOT NULL REFERENCES app_user(id),
  PRIMARY KEY (system_id, user_id)
);
CREATE INDEX system_assignment_user ON system_assignment (org_id, user_id);

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['system','asset','system_asset','system_owner_event','system_assignment'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY %I ON %I USING (org_id = acp_current_org()) WITH CHECK (org_id = acp_current_org())', t || '_isolation', t);
  END LOOP;
END $$;

-- Composite integrity: links and assignments never cross organizations.
CREATE OR REPLACE FUNCTION acp_same_org_check() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.system_id IS NOT NULL AND NOT EXISTS (
       SELECT 1 FROM system s WHERE s.id = NEW.system_id AND s.org_id = NEW.org_id) THEN
    RAISE EXCEPTION 'system belongs to another organization';
  END IF;
  IF TG_TABLE_NAME = 'system_asset' THEN
    IF NOT EXISTS (SELECT 1 FROM asset a WHERE a.id = NEW.asset_id AND a.org_id = NEW.org_id) THEN
      RAISE EXCEPTION 'asset belongs to another organization';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER system_asset_same_org BEFORE INSERT OR UPDATE ON system_asset
  FOR EACH ROW EXECUTE FUNCTION acp_same_org_check();
CREATE TRIGGER system_assignment_same_org BEFORE INSERT OR UPDATE ON system_assignment
  FOR EACH ROW EXECUTE FUNCTION acp_same_org_check();

CREATE OR REPLACE FUNCTION acp_asset_parent_check() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.parent_id IS NOT NULL AND NOT EXISTS (
       SELECT 1 FROM asset p WHERE p.id = NEW.parent_id AND p.org_id = NEW.org_id AND p.kind = 'repository') THEN
    RAISE EXCEPTION 'component parent must be a repository of the same organization';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER asset_parent_check BEFORE INSERT OR UPDATE ON asset
  FOR EACH ROW EXECUTE FUNCTION acp_asset_parent_check();

GRANT SELECT, INSERT, UPDATE ON system, asset, system_asset TO acp_app;
GRANT SELECT, INSERT ON system_owner_event TO acp_app;
GRANT SELECT, INSERT, DELETE ON system_assignment TO acp_app;
"""

DOWNGRADE = """
DROP TABLE system_assignment, system_owner_event, system_asset, asset, system;
DROP FUNCTION acp_same_org_check();
DROP FUNCTION acp_asset_parent_check();
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
