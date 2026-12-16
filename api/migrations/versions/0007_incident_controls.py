"""Incident controls for the operator CLI (SEC-06, SEC-08).

Containment needs two writes the runtime role must never have: disabling an account and
revoking every session of a user. Both run only through `python -m acp.cli` with the migrator
credentials, like platform roles (ADR-0019). The policies below open exactly those rows to the
definer (`acp_is_definer()`); `acp_app` gains nothing.

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"

UPGRADE = r"""
CREATE POLICY user_session_definer_select ON user_session FOR SELECT USING (acp_is_definer());
CREATE POLICY user_session_definer_update ON user_session FOR UPDATE
  USING (acp_is_definer()) WITH CHECK (acp_is_definer());
CREATE POLICY app_user_definer_update ON app_user FOR UPDATE
  USING (acp_is_definer()) WITH CHECK (acp_is_definer());
"""

DOWNGRADE = """
DROP POLICY app_user_definer_update ON app_user;
DROP POLICY user_session_definer_update ON user_session;
DROP POLICY user_session_definer_select ON user_session;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
