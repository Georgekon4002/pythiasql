-- PythiaSQL PostgreSQL Initialization Script (Database: `Pythia`)
-- Creates least-privilege read-only role `pythia_reader` and helper privileges
-- so benchmark databases imported as isolated schemas (`Pythia.<db_id>`) are strictly read-only.

DO
$do$
BEGIN
   IF NOT EXISTS (
      SELECT FROM pg_catalog.pg_roles
      WHERE  rolname = 'pythia_reader') THEN

      CREATE ROLE pythia_reader LOGIN PASSWORD 'pythia_readonly_local';
   END IF;
END
$do$;

ALTER ROLE pythia_reader SET default_transaction_read_only = on;
ALTER ROLE pythia_reader SET statement_timeout = '30s';
