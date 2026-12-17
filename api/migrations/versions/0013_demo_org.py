"""Demonstration organizations (fictitious data for presentations).

`organization.demo` marks an organization created by `python -m acp.cli demo create`. The web
shows a banner on it, and the operator can recreate it without an ended contract. Only the
migrator can set or change the flag: a customer can never turn a real organization into a
demonstration (which would relax the deletion checks) or hide the banner.

Revision ID: 0013
Revises: 0012
"""

from alembic import op

revision = "0013"
down_revision = "0012"

UPGRADE = r"""
ALTER TABLE organization ADD COLUMN demo boolean NOT NULL DEFAULT false;

CREATE OR REPLACE FUNCTION acp_org_demo_check() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (TG_OP = 'INSERT' AND NEW.demo OR TG_OP = 'UPDATE' AND NEW.demo IS DISTINCT FROM OLD.demo)
     AND NOT acp_is_definer() THEN
    RAISE EXCEPTION 'only the operator marks demonstration organizations';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER organization_demo_check BEFORE INSERT OR UPDATE ON organization
  FOR EACH ROW EXECUTE FUNCTION acp_org_demo_check();
"""

DOWNGRADE = """
DROP TRIGGER organization_demo_check ON organization;
DROP FUNCTION acp_org_demo_check();
ALTER TABLE organization DROP COLUMN demo;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
