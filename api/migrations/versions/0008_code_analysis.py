"""Code analysis from the customer's CI (ADR-0021): repositories, ingest tokens, scans, findings.

- org_entitlement: per-organization limits set by the platform Owner. The number of
  repositories with code analysis defaults to 1 (POC) when an organization has no row.
- code_repository: a repository asset enabled for code analysis. Enabling counts against
  the limit, enforced here by a trigger under a per-organization advisory lock.
- ingest_token: write-only credential the customer's CI uses to send SARIF for one repository.
  Only its SHA-256 is stored. Looked up through app.ingest_hash, like sessions.
- scan: one received report (append-only). Raw SARIF is never stored.
- finding: one normalized result per (repository asset, fingerprint), with lifecycle.
- finding_event: append-only history of each finding (detected, fixed, reopened, triaged).

Revision ID: 0008
Revises: 0007
"""

from alembic import op

revision = "0008"
down_revision = "0007"

UPGRADE = r"""
CREATE TABLE org_entitlement (
  org_id                uuid PRIMARY KEY REFERENCES organization(id),
  max_code_repositories integer NOT NULL DEFAULT 1 CHECK (max_code_repositories BETWEEN 0 AND 1000),
  version               integer NOT NULL DEFAULT 1,
  updated_by            uuid NOT NULL REFERENCES app_user(id),
  updated_at            timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE code_repository (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id          uuid NOT NULL REFERENCES organization(id),
  asset_id        uuid NOT NULL REFERENCES asset(id),
  default_branch  text NOT NULL DEFAULT 'main' CHECK (length(default_branch) BETWEEN 1 AND 200),
  enabled_at      timestamptz NOT NULL DEFAULT now(),
  enabled_by      uuid NOT NULL REFERENCES app_user(id),
  disabled_at     timestamptz,
  disabled_by     uuid REFERENCES app_user(id),
  disable_reason  text CHECK (length(disable_reason) <= 2000),
  last_scan_at    timestamptz,
  version         integer NOT NULL DEFAULT 1
);
CREATE UNIQUE INDEX code_repository_active ON code_repository (asset_id) WHERE disabled_at IS NULL;
CREATE INDEX code_repository_org ON code_repository (org_id);

CREATE TABLE ingest_token (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id              uuid NOT NULL REFERENCES organization(id),
  code_repository_id  uuid NOT NULL REFERENCES code_repository(id),
  token_hash          text NOT NULL UNIQUE CHECK (length(token_hash) = 64),
  prefix              text NOT NULL CHECK (length(prefix) BETWEEN 4 AND 20),
  created_by          uuid NOT NULL REFERENCES app_user(id),
  created_at          timestamptz NOT NULL DEFAULT now(),
  last_used_at        timestamptz,
  revoked_at          timestamptz,
  revoked_by          uuid REFERENCES app_user(id)
);
CREATE UNIQUE INDEX ingest_token_active ON ingest_token (code_repository_id) WHERE revoked_at IS NULL;

CREATE TABLE scan (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id              uuid NOT NULL REFERENCES organization(id),
  code_repository_id  uuid NOT NULL REFERENCES code_repository(id),
  asset_id            uuid NOT NULL REFERENCES asset(id),
  tool                text NOT NULL CHECK (length(tool) BETWEEN 1 AND 80),
  tool_version        text NOT NULL DEFAULT '' CHECK (length(tool_version) <= 80),
  categories          text[] NOT NULL DEFAULT '{}',
  source              text NOT NULL CHECK (source IN ('ci', 'upload')),
  actor               text NOT NULL,
  commit_sha          text CHECK (commit_sha ~ '^[0-9a-f]{7,64}$'),
  ref                 text CHECK (length(ref) <= 200),
  results_total       integer NOT NULL CHECK (results_total >= 0),
  new_count           integer NOT NULL DEFAULT 0,
  reopened_count      integer NOT NULL DEFAULT 0,
  fixed_count         integer NOT NULL DEFAULT 0,
  received_at         timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX scan_repo ON scan (code_repository_id, received_at DESC);
CREATE TRIGGER scan_append_only BEFORE UPDATE OR DELETE ON scan
  FOR EACH ROW EXECUTE FUNCTION acp_deny_mutation();

CREATE TABLE finding (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id            uuid NOT NULL REFERENCES organization(id),
  asset_id          uuid NOT NULL REFERENCES asset(id),
  fingerprint       text NOT NULL CHECK (length(fingerprint) = 64),
  tool              text NOT NULL CHECK (length(tool) BETWEEN 1 AND 80),
  category          text NOT NULL CHECK (category IN ('sast', 'secrets', 'sca', 'iac')),
  rule_id           text NOT NULL CHECK (length(rule_id) BETWEEN 1 AND 300),
  title             text NOT NULL CHECK (length(title) <= 500),
  message           text NOT NULL DEFAULT '' CHECK (length(message) <= 2000),
  severity          text NOT NULL CHECK (severity IN ('critical', 'high', 'medium', 'low', 'info')),
  path              text NOT NULL DEFAULT '' CHECK (length(path) <= 1000),
  start_line        integer CHECK (start_line > 0),
  end_line          integer CHECK (end_line > 0),
  cwe               text[] NOT NULL DEFAULT '{}',
  cve               text CHECK (length(cve) <= 100),
  package           text CHECK (length(package) <= 300),
  installed_version text CHECK (length(installed_version) <= 100),
  fixed_version     text CHECK (length(fixed_version) <= 300),
  help_uri          text CHECK (help_uri ~ '^https://' AND length(help_uri) <= 1000),
  status            text NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open', 'fixed', 'accepted_risk', 'false_positive')),
  first_seen_at     timestamptz NOT NULL DEFAULT now(),
  last_seen_at      timestamptz NOT NULL DEFAULT now(),
  first_scan_id     uuid NOT NULL REFERENCES scan(id),
  last_scan_id      uuid NOT NULL REFERENCES scan(id),
  fixed_at          timestamptz,
  triage_reason     text CHECK (length(triage_reason) <= 2000),
  triaged_by        uuid REFERENCES app_user(id),
  triaged_at        timestamptz,
  version           integer NOT NULL DEFAULT 1,
  UNIQUE (org_id, asset_id, fingerprint),
  CHECK ((status = 'fixed') = (fixed_at IS NOT NULL))
);
CREATE INDEX finding_org_status ON finding (org_id, status, severity);
CREATE INDEX finding_asset_tool ON finding (asset_id, tool, status);

CREATE TABLE finding_event (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  org_id      uuid NOT NULL REFERENCES organization(id),
  finding_id  uuid NOT NULL REFERENCES finding(id),
  kind        text NOT NULL CHECK (kind IN ('detected', 'fixed', 'reopened', 'triaged')),
  from_status text,
  to_status   text NOT NULL,
  reason      text CHECK (length(reason) <= 2000),
  actor       text NOT NULL,
  scan_id     uuid REFERENCES scan(id),
  occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX finding_event_finding ON finding_event (finding_id, id);
CREATE TRIGGER finding_event_append_only BEFORE UPDATE OR DELETE ON finding_event
  FOR EACH ROW EXECUTE FUNCTION acp_deny_mutation();

-- RLS ---------------------------------------------------------------------
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['code_repository','scan','finding','finding_event'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY %I ON %I USING (org_id = acp_current_org()) WITH CHECK (org_id = acp_current_org())', t || '_isolation', t);
  END LOOP;
END $$;

ALTER TABLE org_entitlement ENABLE ROW LEVEL SECURITY;
ALTER TABLE org_entitlement FORCE ROW LEVEL SECURITY;
-- Tenants read their own limits; only the Owner context (or the migrator) writes them.
CREATE POLICY org_entitlement_tenant_select ON org_entitlement FOR SELECT
  USING (org_id = acp_current_org());
CREATE POLICY org_entitlement_owner ON org_entitlement
  USING (acp_is_platform_owner() OR acp_is_definer())
  WITH CHECK (acp_is_platform_owner() OR acp_is_definer());

ALTER TABLE ingest_token ENABLE ROW LEVEL SECURITY;
ALTER TABLE ingest_token FORCE ROW LEVEL SECURITY;
CREATE POLICY ingest_token_isolation ON ingest_token
  USING (org_id = acp_current_org()) WITH CHECK (org_id = acp_current_org());
-- The ingest endpoint knows only the presented token: it finds its row by hash, then binds
-- the organization of that row. Nothing else is readable with the hash alone.
CREATE POLICY ingest_token_by_hash ON ingest_token FOR SELECT
  USING (token_hash = acp_setting('app.ingest_hash'));

-- Integrity ---------------------------------------------------------------
CREATE OR REPLACE FUNCTION acp_code_repository_check() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE lim integer; used integer;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM asset a WHERE a.id = NEW.asset_id AND a.org_id = NEW.org_id
                 AND a.kind = 'repository') THEN
    RAISE EXCEPTION 'code analysis needs a repository asset of the same organization';
  END IF;
  IF NEW.disabled_at IS NULL AND (TG_OP = 'INSERT' OR OLD.disabled_at IS NOT NULL) THEN
    -- Serialize enables per organization so two concurrent requests cannot both pass.
    PERFORM pg_advisory_xact_lock(hashtextextended('acp.code_repository:' || NEW.org_id::text, 0));
    SELECT COALESCE((SELECT max_code_repositories FROM org_entitlement WHERE org_id = NEW.org_id), 1)
      INTO lim;
    SELECT count(*) INTO used FROM code_repository
     WHERE org_id = NEW.org_id AND disabled_at IS NULL AND id <> NEW.id;
    IF used >= lim THEN
      RAISE EXCEPTION 'code repository limit reached' USING ERRCODE = 'check_violation',
        HINT = 'acp:repo_limit_reached';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER code_repository_check BEFORE INSERT OR UPDATE ON code_repository
  FOR EACH ROW EXECUTE FUNCTION acp_code_repository_check();

CREATE OR REPLACE FUNCTION acp_code_child_check() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_TABLE_NAME IN ('ingest_token', 'scan') THEN
    IF NOT EXISTS (SELECT 1 FROM code_repository r WHERE r.id = NEW.code_repository_id
                   AND r.org_id = NEW.org_id) THEN
      RAISE EXCEPTION 'code repository belongs to another organization';
    END IF;
  END IF;
  IF TG_TABLE_NAME IN ('scan', 'finding') THEN
    IF NOT EXISTS (SELECT 1 FROM asset a WHERE a.id = NEW.asset_id AND a.org_id = NEW.org_id) THEN
      RAISE EXCEPTION 'asset belongs to another organization';
    END IF;
  END IF;
  IF TG_TABLE_NAME = 'finding_event' THEN
    IF NOT EXISTS (SELECT 1 FROM finding f WHERE f.id = NEW.finding_id AND f.org_id = NEW.org_id) THEN
      RAISE EXCEPTION 'finding belongs to another organization';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER ingest_token_same_org BEFORE INSERT OR UPDATE ON ingest_token
  FOR EACH ROW EXECUTE FUNCTION acp_code_child_check();
CREATE TRIGGER scan_same_org BEFORE INSERT ON scan
  FOR EACH ROW EXECUTE FUNCTION acp_code_child_check();
CREATE TRIGGER finding_same_org BEFORE INSERT OR UPDATE ON finding
  FOR EACH ROW EXECUTE FUNCTION acp_code_child_check();
CREATE TRIGGER finding_event_same_org BEFORE INSERT ON finding_event
  FOR EACH ROW EXECUTE FUNCTION acp_code_child_check();

-- Owner usage counters (counts only) -----------------------------------------
ALTER TABLE org_usage ADD COLUMN code_repositories_active integer NOT NULL DEFAULT 0;
ALTER TABLE org_usage ADD COLUMN findings_open integer NOT NULL DEFAULT 0;
CREATE POLICY code_repository_definer_select ON code_repository FOR SELECT USING (acp_is_definer());
CREATE POLICY finding_definer_select ON finding FOR SELECT USING (acp_is_definer());

CREATE OR REPLACE FUNCTION acp_refresh_code_usage(o uuid) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  INSERT INTO org_usage (org_id, code_repositories_active, findings_open, updated_at)
  VALUES (o,
    (SELECT count(*) FROM code_repository WHERE org_id = o AND disabled_at IS NULL),
    (SELECT count(*) FROM finding WHERE org_id = o AND status = 'open'),
    now())
  ON CONFLICT (org_id) DO UPDATE SET
    code_repositories_active = EXCLUDED.code_repositories_active,
    findings_open = EXCLUDED.findings_open, updated_at = now();
$$;
CREATE OR REPLACE FUNCTION acp_code_usage_trigger() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
  PERFORM acp_refresh_code_usage(NEW.org_id);
  RETURN NULL;
END $$;
CREATE TRIGGER code_repository_usage AFTER INSERT OR UPDATE ON code_repository
  FOR EACH ROW EXECUTE FUNCTION acp_code_usage_trigger();
-- Scans and triage refresh the counters once per request, from the API, after the findings
-- are written (a row trigger on finding would run once per finding).
REVOKE ALL ON FUNCTION acp_refresh_code_usage(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION acp_refresh_code_usage(uuid) TO acp_app;

GRANT SELECT, INSERT, UPDATE ON org_entitlement TO acp_app;
GRANT SELECT, INSERT, UPDATE ON code_repository, ingest_token, finding TO acp_app;
GRANT SELECT, INSERT ON scan, finding_event TO acp_app;
"""

DOWNGRADE = """
DROP TRIGGER code_repository_usage ON code_repository;
DROP FUNCTION acp_code_usage_trigger();
DROP FUNCTION acp_refresh_code_usage(uuid);
ALTER TABLE org_usage DROP COLUMN code_repositories_active;
ALTER TABLE org_usage DROP COLUMN findings_open;
DROP TABLE finding_event, finding, scan, ingest_token, code_repository, org_entitlement;
DROP FUNCTION acp_code_child_check();
DROP FUNCTION acp_code_repository_check();
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
