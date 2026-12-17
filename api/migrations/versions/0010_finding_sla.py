"""Remediation deadlines (SLA) per severity, per organization.

- finding_sla: days to fix an open finding, counted from when it was first seen. NULL means
  "no deadline" for that severity. Organizations without a row use the defaults in the API
  (critical 7, high 30, medium 90, low 180, info none), common practice in AppSec programs.

Revision ID: 0010
Revises: 0009
"""

from alembic import op

revision = "0010"
down_revision = "0009"

UPGRADE = r"""
CREATE TABLE finding_sla (
  org_id         uuid PRIMARY KEY REFERENCES organization(id),
  critical_days  integer CHECK (critical_days BETWEEN 1 AND 3650),
  high_days      integer CHECK (high_days BETWEEN 1 AND 3650),
  medium_days    integer CHECK (medium_days BETWEEN 1 AND 3650),
  low_days       integer CHECK (low_days BETWEEN 1 AND 3650),
  info_days      integer CHECK (info_days BETWEEN 1 AND 3650),
  version        integer NOT NULL DEFAULT 1,
  updated_by     uuid NOT NULL REFERENCES app_user(id),
  updated_at     timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE finding_sla ENABLE ROW LEVEL SECURITY;
ALTER TABLE finding_sla FORCE ROW LEVEL SECURITY;
CREATE POLICY finding_sla_isolation ON finding_sla
  USING (org_id = acp_current_org()) WITH CHECK (org_id = acp_current_org());
GRANT SELECT, INSERT, UPDATE ON finding_sla TO acp_app;

CREATE INDEX finding_event_org_time ON finding_event (org_id, occurred_at);
"""

DOWNGRADE = """
DROP INDEX finding_event_org_time;
DROP TABLE finding_sla;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
