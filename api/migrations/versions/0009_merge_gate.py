"""Merge gate (ADR-0022): every policy check the customer's CI asks for on a pull request.

- gate_check: one evaluated scanner run against the effective policy of the repository.
  Append-only. Holds only metadata of the findings that a rule selected (no code, no secret).
  Findings and scans are NOT touched: a pull request never changes the default branch view.

Revision ID: 0009
Revises: 0008
"""

from alembic import op

revision = "0009"
down_revision = "0008"

UPGRADE = r"""
CREATE TABLE gate_check (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id              uuid NOT NULL REFERENCES organization(id),
  code_repository_id  uuid NOT NULL REFERENCES code_repository(id),
  asset_id            uuid NOT NULL REFERENCES asset(id),
  tool                text NOT NULL CHECK (length(tool) BETWEEN 1 AND 80),
  tool_version        text NOT NULL DEFAULT '' CHECK (length(tool_version) <= 80),
  branch              text NOT NULL CHECK (length(branch) BETWEEN 1 AND 200),
  commit_sha          text CHECK (commit_sha ~ '^[0-9a-f]{7,64}$'),
  decision            text NOT NULL CHECK (decision IN ('pass', 'block')),
  results_total       integer NOT NULL CHECK (results_total >= 0),
  blocking_count      integer NOT NULL CHECK (blocking_count >= 0),
  monitor_count       integer NOT NULL CHECK (monitor_count >= 0),
  items               jsonb NOT NULL DEFAULT '[]',
  actor               text NOT NULL,
  received_at         timestamptz NOT NULL DEFAULT now(),
  CHECK ((decision = 'block') = (blocking_count > 0))
);
CREATE INDEX gate_check_repo ON gate_check (org_id, received_at DESC);
CREATE TRIGGER gate_check_append_only BEFORE UPDATE OR DELETE ON gate_check
  FOR EACH ROW EXECUTE FUNCTION acp_deny_mutation();

CREATE OR REPLACE FUNCTION acp_gate_check_same_org() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM code_repository r WHERE r.id = NEW.code_repository_id
                 AND r.org_id = NEW.org_id AND r.asset_id = NEW.asset_id) THEN
    RAISE EXCEPTION 'code repository belongs to another organization';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER gate_check_same_org BEFORE INSERT ON gate_check
  FOR EACH ROW EXECUTE FUNCTION acp_gate_check_same_org();

ALTER TABLE gate_check ENABLE ROW LEVEL SECURITY;
ALTER TABLE gate_check FORCE ROW LEVEL SECURITY;
CREATE POLICY gate_check_isolation ON gate_check
  USING (org_id = acp_current_org()) WITH CHECK (org_id = acp_current_org());

GRANT SELECT, INSERT ON gate_check TO acp_app;
"""

DOWNGRADE = """
DROP TABLE gate_check;
DROP FUNCTION acp_gate_check_same_org();
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
