-- Development only. Runs once when the local PostgreSQL volume is created.
-- acp_migrator owns the schema; acp_app is the runtime role without BYPASSRLS (ADR-0005).
CREATE ROLE acp_migrator LOGIN PASSWORD 'acp_migrator_dev' NOSUPERUSER NOBYPASSRLS;
CREATE ROLE acp_app LOGIN PASSWORD 'acp_app_dev' NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
ALTER DATABASE acp OWNER TO acp_migrator;
GRANT CONNECT ON DATABASE acp TO acp_app;
\connect acp
ALTER SCHEMA public OWNER TO acp_migrator;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO acp_app;
