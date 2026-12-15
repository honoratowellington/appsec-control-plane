"""Purge expired login states and sessions (bounded storage for unauthenticated /auth/login).

`/auth/login` is public and writes one `oidc_login` row per call. Without cleanup the table
grows without bound. The runtime role still has no DELETE grant: it can only call
`acp_purge_expired_auth`, which runs as the schema owner and removes a bounded batch of rows
that can no longer be used. The DELETE policies apply only to the owner role, and only to
dead rows, so RLS keeps every live row out of reach (ADR-0005, ADR-0015).

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"

UPGRADE = r"""
CREATE INDEX oidc_login_expires ON oidc_login (expires_at);
CREATE INDEX user_session_expires ON user_session (expires_at);

CREATE POLICY oidc_login_purge ON oidc_login FOR DELETE TO CURRENT_USER
  USING (expires_at < now() OR consumed_at IS NOT NULL);
CREATE POLICY oidc_login_purge_select ON oidc_login FOR SELECT TO CURRENT_USER
  USING (expires_at < now() OR consumed_at IS NOT NULL);
-- Sessions are kept one day past expiry/revocation for incident investigation.
CREATE POLICY user_session_purge ON user_session FOR DELETE TO CURRENT_USER
  USING (expires_at < now() - interval '1 day' OR revoked_at < now() - interval '1 day');
CREATE POLICY user_session_purge_select ON user_session FOR SELECT TO CURRENT_USER
  USING (expires_at < now() - interval '1 day' OR revoked_at < now() - interval '1 day');

CREATE FUNCTION acp_purge_expired_auth(batch integer DEFAULT 200) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
  n integer := least(greatest(batch, 1), 1000);
  removed integer;
  removed_sessions integer;
BEGIN
  DELETE FROM oidc_login WHERE state_hash IN (
    SELECT state_hash FROM oidc_login
    WHERE expires_at < now() OR consumed_at IS NOT NULL
    LIMIT n);
  GET DIAGNOSTICS removed = ROW_COUNT;
  DELETE FROM user_session WHERE id IN (
    SELECT id FROM user_session
    WHERE expires_at < now() - interval '1 day' OR revoked_at < now() - interval '1 day'
    LIMIT n);
  GET DIAGNOSTICS removed_sessions = ROW_COUNT;
  RETURN removed + removed_sessions;
END $$;
REVOKE ALL ON FUNCTION acp_purge_expired_auth(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION acp_purge_expired_auth(integer) TO acp_app;
"""

DOWNGRADE = """
DROP FUNCTION acp_purge_expired_auth(integer);
DROP POLICY user_session_purge_select ON user_session;
DROP POLICY user_session_purge ON user_session;
DROP POLICY oidc_login_purge_select ON oidc_login;
DROP POLICY oidc_login_purge ON oidc_login;
DROP INDEX user_session_expires;
DROP INDEX oidc_login_expires;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
