"""Identity: users, memberships, invitations, sessions, OIDC login state.

All tables use FORCE ROW LEVEL SECURITY. Rows are reachable only through
transaction-local settings that the API derives from authenticated context:
  app.org_id            active organization (membership verified by the API)
  app.user_id           authenticated user
  app.session_hash      SHA-256 of the presented session cookie
  app.login_state_hash  SHA-256 of the OIDC state parameter
  app.oidc_iss/sub      issuer and subject of a verified ID token
  app.invite_hash       SHA-256 of a presented invitation token

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"

UPGRADE = r"""
CREATE OR REPLACE FUNCTION acp_setting(name text) RETURNS text
LANGUAGE sql STABLE AS $$ SELECT NULLIF(current_setting(name, true), '') $$;

CREATE OR REPLACE FUNCTION acp_current_user() RETURNS uuid
LANGUAGE sql STABLE AS $$ SELECT acp_setting('app.user_id')::uuid $$;

ALTER TABLE organization ADD COLUMN mfa_required boolean NOT NULL DEFAULT true;

CREATE TABLE app_user (
  id            uuid PRIMARY KEY,
  issuer        text NOT NULL,
  subject       text NOT NULL,
  email         text NOT NULL CHECK (length(email) <= 320),
  email_verified boolean NOT NULL DEFAULT false,
  display_name  text NOT NULL DEFAULT '' CHECK (length(display_name) <= 200),
  created_at    timestamptz NOT NULL DEFAULT now(),
  disabled_at   timestamptz,
  UNIQUE (issuer, subject)
);
CREATE INDEX app_user_email ON app_user (lower(email));

CREATE TABLE membership (
  org_id      uuid NOT NULL REFERENCES organization(id),
  user_id     uuid NOT NULL REFERENCES app_user(id),
  role        text NOT NULL CHECK (role IN ('org_admin','appsec','developer','auditor','billing')),
  status      text NOT NULL DEFAULT 'active' CHECK (status IN ('active','revoked')),
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  version     integer NOT NULL DEFAULT 1,
  PRIMARY KEY (org_id, user_id)
);
CREATE INDEX membership_user ON membership (user_id);

CREATE TABLE invitation (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id       uuid NOT NULL REFERENCES organization(id),
  email        text NOT NULL CHECK (length(email) <= 320),
  role         text NOT NULL CHECK (role IN ('org_admin','appsec','developer','auditor','billing')),
  token_hash   text NOT NULL UNIQUE,
  invited_by   uuid NOT NULL REFERENCES app_user(id),
  created_at   timestamptz NOT NULL DEFAULT now(),
  expires_at   timestamptz NOT NULL,
  accepted_at  timestamptz,
  accepted_by  uuid REFERENCES app_user(id),
  revoked_at   timestamptz
);
CREATE INDEX invitation_org ON invitation (org_id, created_at DESC);

CREATE TABLE user_session (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  token_hash  text NOT NULL UNIQUE,
  csrf_hash   text NOT NULL,
  user_id     uuid NOT NULL REFERENCES app_user(id),
  amr         text[] NOT NULL DEFAULT '{}',
  created_at  timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz NOT NULL,
  revoked_at  timestamptz
);
CREATE INDEX user_session_user ON user_session (user_id);

CREATE TABLE oidc_login (
  state_hash    text PRIMARY KEY,
  nonce         text NOT NULL,
  code_verifier text NOT NULL,
  next_path     text NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now(),
  expires_at    timestamptz NOT NULL,
  consumed_at   timestamptz
);

-- RLS ---------------------------------------------------------------------
ALTER TABLE app_user ENABLE ROW LEVEL SECURITY;      ALTER TABLE app_user FORCE ROW LEVEL SECURITY;
ALTER TABLE membership ENABLE ROW LEVEL SECURITY;    ALTER TABLE membership FORCE ROW LEVEL SECURITY;
ALTER TABLE invitation ENABLE ROW LEVEL SECURITY;    ALTER TABLE invitation FORCE ROW LEVEL SECURITY;
ALTER TABLE user_session ENABLE ROW LEVEL SECURITY;  ALTER TABLE user_session FORCE ROW LEVEL SECURITY;
ALTER TABLE oidc_login ENABLE ROW LEVEL SECURITY;    ALTER TABLE oidc_login FORCE ROW LEVEL SECURITY;

-- app_user: self, users sharing the active org, or the identity being signed in.
CREATE POLICY app_user_select ON app_user FOR SELECT USING (
  id = acp_current_user()
  OR (issuer = acp_setting('app.oidc_iss') AND subject = acp_setting('app.oidc_sub'))
  OR EXISTS (SELECT 1 FROM membership m WHERE m.user_id = app_user.id AND m.org_id = acp_current_org())
);
CREATE POLICY app_user_insert ON app_user FOR INSERT WITH CHECK (
  id = acp_current_user() AND issuer = acp_setting('app.oidc_iss') AND subject = acp_setting('app.oidc_sub')
);
CREATE POLICY app_user_update ON app_user FOR UPDATE USING (id = acp_current_user())
  WITH CHECK (id = acp_current_user());

-- membership: rows of the active org, plus the user's own rows (to list their orgs).
CREATE POLICY membership_select ON membership FOR SELECT
  USING (org_id = acp_current_org() OR user_id = acp_current_user());
CREATE POLICY membership_insert ON membership FOR INSERT WITH CHECK (org_id = acp_current_org());
CREATE POLICY membership_update ON membership FOR UPDATE
  USING (org_id = acp_current_org()) WITH CHECK (org_id = acp_current_org());

-- invitation: active org, or the single row matching a presented token.
CREATE POLICY invitation_select ON invitation FOR SELECT
  USING (org_id = acp_current_org() OR token_hash = acp_setting('app.invite_hash'));
CREATE POLICY invitation_insert ON invitation FOR INSERT WITH CHECK (org_id = acp_current_org());
CREATE POLICY invitation_update ON invitation FOR UPDATE
  USING (org_id = acp_current_org()) WITH CHECK (org_id = acp_current_org());

-- user_session: the presented cookie, or the user's own sessions.
CREATE POLICY user_session_select ON user_session FOR SELECT
  USING (token_hash = acp_setting('app.session_hash') OR user_id = acp_current_user());
CREATE POLICY user_session_insert ON user_session FOR INSERT WITH CHECK (user_id = acp_current_user());
CREATE POLICY user_session_update ON user_session FOR UPDATE
  USING (token_hash = acp_setting('app.session_hash') OR user_id = acp_current_user());

-- oidc_login: only the row matching the presented state.
CREATE POLICY oidc_login_all ON oidc_login
  USING (state_hash = acp_setting('app.login_state_hash'))
  WITH CHECK (state_hash = acp_setting('app.login_state_hash'));

-- organization: also visible (read-only) to its active members, to list their orgs.
CREATE POLICY organization_member_select ON organization FOR SELECT USING (
  EXISTS (SELECT 1 FROM membership m WHERE m.org_id = organization.id
          AND m.user_id = acp_current_user() AND m.status = 'active')
);

-- Membership removal of users from another org must not be possible even for
-- members of the active org: covered by membership_update's org_id check.

GRANT SELECT, INSERT, UPDATE ON app_user, membership, invitation, user_session, oidc_login TO acp_app;
"""

DOWNGRADE = """
DROP POLICY organization_member_select ON organization;
DROP TABLE oidc_login, user_session, invitation, membership, app_user;
ALTER TABLE organization DROP COLUMN mfa_required;
DROP FUNCTION acp_current_user();
DROP FUNCTION acp_setting(text);
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
