"""Provision and verify the PostgreSQL `Pythia` database, `pythia_reader` role, and schema permissions.

Usage:
    python scripts/setup_postgres.py [--grant-schema <schema_name>] [--verify-only]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import psycopg
from psycopg import sql as pgsql

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pythiasql.config import EnvSettings


def provision_reader_role(settings: EnvSettings, extra_schemas: list[str]) -> None:
    admin_dsn = settings.build_postgres_dsn(admin=True)
    reader_user = settings.postgres_reader_user
    reader_pw = settings.postgres_reader_password

    with psycopg.connect(admin_dsn, autocommit=True, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT version();")
            pg_ver = cur.fetchone()[0]
            print(f"[OK] Connected as admin to '{settings.postgres_db}': {pg_ver}")

            cur.execute("SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = %s;", (reader_user,))
            if cur.fetchone() is None:
                cur.execute(
                    pgsql.SQL("CREATE ROLE {} LOGIN PASSWORD {};").format(
                        pgsql.Identifier(reader_user),
                        pgsql.Literal(reader_pw),
                    )
                )
                print(f"[OK] Created read-only role '{reader_user}'.")
            else:
                cur.execute(
                    pgsql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {};").format(
                        pgsql.Identifier(reader_user),
                        pgsql.Literal(reader_pw),
                    )
                )
                print(f"[OK] Verified/updated read-only role '{reader_user}'.")

            cur.execute(
                pgsql.SQL("ALTER ROLE {} SET default_transaction_read_only = on;").format(
                    pgsql.Identifier(reader_user)
                )
            )
            cur.execute(
                pgsql.SQL("ALTER ROLE {} SET statement_timeout = '30s';").format(
                    pgsql.Identifier(reader_user)
                )
            )
            cur.execute(
                pgsql.SQL("GRANT CONNECT ON DATABASE {} TO {};").format(
                    pgsql.Identifier(settings.postgres_db),
                    pgsql.Identifier(reader_user),
                )
            )

            # Discover all non-system schemas inside `Pythia` plus any explicitly requested schemas
            cur.execute(
                """
                SELECT schema_name
                FROM information_schema.schemata
                WHERE schema_name NOT IN ('pg_catalog', 'information_schema', 'pg_toast')
                  AND schema_name NOT LIKE 'pg_temp_%'
                  AND schema_name NOT LIKE 'pg_toast_temp_%';
                """
            )
            schemas = sorted({row[0] for row in cur.fetchall()} | set(extra_schemas))

            for schema_name in schemas:
                cur.execute(
                    pgsql.SQL("CREATE SCHEMA IF NOT EXISTS {};").format(
                        pgsql.Identifier(schema_name)
                    )
                )
                cur.execute(
                    pgsql.SQL("GRANT USAGE ON SCHEMA {} TO {};").format(
                        pgsql.Identifier(schema_name),
                        pgsql.Identifier(reader_user),
                    )
                )
                cur.execute(
                    pgsql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {};").format(
                        pgsql.Identifier(schema_name),
                        pgsql.Identifier(reader_user),
                    )
                )
                cur.execute(
                    pgsql.SQL(
                        "ALTER DEFAULT PRIVILEGES IN SCHEMA {} GRANT SELECT ON TABLES TO {};"
                    ).format(
                        pgsql.Identifier(schema_name),
                        pgsql.Identifier(reader_user),
                    )
                )
                print(f"[OK] Granted read-only SELECT privileges on schema '{schema_name}' to '{reader_user}'.")


def verify_reader_connection(settings: EnvSettings) -> None:
    reader_dsn = settings.build_postgres_dsn(admin=False)
    with psycopg.connect(reader_dsn, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute("SHOW default_transaction_read_only;")
            ro_flag = cur.fetchone()[0]
            cur.execute("SHOW statement_timeout;")
            timeout_flag = cur.fetchone()[0]
            print(
                f"[OK] Reader connection verified as '{settings.postgres_reader_user}' "
                f"(default_transaction_read_only={ro_flag}, statement_timeout={timeout_flag})."
            )


def main() -> int:
    parser = argparse.ArgumentParser(description="Configure PostgreSQL `Pythia` database for PythiaSQL.")
    parser.add_argument(
        "--grant-schema",
        action="append",
        default=[],
        help="Ensure schema exists and grant read-only access to `pythia_reader`.",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Only test reader connection without running admin DDL.",
    )
    args = parser.parse_args()

    settings = EnvSettings.from_env()
    try:
        if not args.verify_only:
            provision_reader_role(settings, args.grant_schema)
        verify_reader_connection(settings)
        return 0
    except psycopg.Error as exc:
        print(
            f"[ERROR] PostgreSQL connection failed: {exc}\n"
            "Ensure `.env` exists (copy from `.env.example`) with your local `PYTHIA_POSTGRES_ADMIN_PASSWORD`.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
