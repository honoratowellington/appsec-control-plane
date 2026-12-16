#!/usr/bin/env bash
# Production roles. Runs once, when the PostgreSQL volume is created (docker-entrypoint-initdb.d).
# Same model as db/init/01-roles.sql (ADR-0005), with passwords from deploy/.env, plus a
# separate database and role for Keycloak.
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username postgres --dbname acp \
  -v mig="$ACP_MIGRATOR_DB_PASSWORD" -v app="$ACP_APP_DB_PASSWORD" \
  -v kc="$ACP_KEYCLOAK_DB_PASSWORD" <<'SQL'
CREATE ROLE acp_migrator LOGIN PASSWORD :'mig' NOSUPERUSER NOBYPASSRLS;
CREATE ROLE acp_app LOGIN PASSWORD :'app' NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
ALTER DATABASE acp OWNER TO acp_migrator;
REVOKE ALL ON DATABASE acp FROM PUBLIC;
GRANT CONNECT ON DATABASE acp TO acp_app, acp_migrator;
ALTER SCHEMA public OWNER TO acp_migrator;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO acp_app;

CREATE ROLE keycloak LOGIN PASSWORD :'kc' NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
CREATE DATABASE keycloak OWNER keycloak;
REVOKE ALL ON DATABASE keycloak FROM PUBLIC;
GRANT CONNECT ON DATABASE keycloak TO keycloak;
SQL
