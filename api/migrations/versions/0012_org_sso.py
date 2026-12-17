"""Company login (SAML) for Enterprise organizations, brokered by Keycloak (ADR-0023).

The customer's identity provider talks SAML to Keycloak; the API keeps talking OIDC to
Keycloak and learns which provider was used from the `idp` claim. `org_sso` ties one Keycloak
identity provider (its alias) to one organization and the e-mail domains it may assert:

- login: `/auth/login?sso=<e-mail>` finds the alias by domain and sends `kc_idp_hint`;
- callback: an identity from that provider must have an e-mail in those domains, so a
  customer's IdP can never sign someone in as an address of another company;
- `required`: members of the organization must arrive through that provider;
- `idp_mfa`: the contract says the customer's IdP enforces MFA, so a login through it counts
  as MFA for that organization only.

Only the operator CLI (migrator) writes `org_sso`. Members read their organization's row.

Revision ID: 0012
Revises: 0011
"""

from alembic import op

revision = "0012"
down_revision = "0011"

UPGRADE = r"""
CREATE TABLE org_sso (
  org_id      uuid PRIMARY KEY REFERENCES organization(id),
  idp_alias   text NOT NULL UNIQUE CHECK (idp_alias ~ '^[a-z0-9][a-z0-9-]{1,62}$'),
  domains     text[] NOT NULL CHECK (cardinality(domains) BETWEEN 1 AND 20),
  required    boolean NOT NULL DEFAULT false,
  idp_mfa     boolean NOT NULL DEFAULT false,
  updated_by  text NOT NULL,
  updated_at  timestamptz NOT NULL DEFAULT now()
);

-- Domains are lower case and belong to one organization only.
CREATE OR REPLACE FUNCTION acp_org_sso_check() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d text;
BEGIN
  FOREACH d IN ARRAY NEW.domains LOOP
    IF d !~ '^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$' THEN
      RAISE EXCEPTION 'invalid domain %', d;
    END IF;
  END LOOP;
  IF EXISTS (SELECT 1 FROM org_sso s WHERE s.org_id <> NEW.org_id AND s.domains && NEW.domains) THEN
    RAISE EXCEPTION 'domain already used by another organization' USING ERRCODE = 'unique_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER org_sso_check BEFORE INSERT OR UPDATE ON org_sso
  FOR EACH ROW EXECUTE FUNCTION acp_org_sso_check();

ALTER TABLE org_sso ENABLE ROW LEVEL SECURITY;
ALTER TABLE org_sso FORCE ROW LEVEL SECURITY;
CREATE POLICY org_sso_tenant_select ON org_sso FOR SELECT USING (org_id = acp_current_org());
CREATE POLICY org_sso_definer ON org_sso USING (acp_is_definer()) WITH CHECK (acp_is_definer());
CREATE POLICY org_sso_org_purge ON org_sso FOR DELETE USING (org_id = acp_purge_org());
CREATE POLICY org_sso_org_purge_select ON org_sso FOR SELECT USING (org_id = acp_purge_org());
GRANT SELECT ON org_sso TO acp_app;

-- Lookups before any organization is known (login, callback): the alias for a domain, the
-- domains of an alias. Nothing else of org_sso is reachable this way.
CREATE FUNCTION acp_sso_alias(p_domain text) RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT idp_alias FROM org_sso WHERE lower(p_domain) = ANY(domains)
$$;
CREATE FUNCTION acp_sso_domains(p_alias text) RETURNS text[]
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT domains FROM org_sso WHERE idp_alias = p_alias
$$;
REVOKE ALL ON FUNCTION acp_sso_alias(text), acp_sso_domains(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION acp_sso_alias(text), acp_sso_domains(text) TO acp_app;

-- The Keycloak identity provider used for the login, when it was brokered.
ALTER TABLE user_session ADD COLUMN idp text CHECK (length(idp) <= 64);
"""

DOWNGRADE = """
ALTER TABLE user_session DROP COLUMN idp;
DROP FUNCTION acp_sso_domains(text);
DROP FUNCTION acp_sso_alias(text);
DROP TABLE org_sso;
DROP FUNCTION acp_org_sso_check();
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
