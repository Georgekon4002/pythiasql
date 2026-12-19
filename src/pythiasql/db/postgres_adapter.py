"""Read-only PostgreSQL database adapter supporting per-benchmark schema isolation in `Pythia`."""

from __future__ import annotations

import time
from collections.abc import Callable

import psycopg
from psycopg import sql as pgsql

from pythiasql.contracts import (
    ColumnSpec,
    DBExecutionResult,
    Dialect,
    ForeignKeySpec,
    SchemaMetadata,
    TableSpec,
)
from pythiasql.db.base import DatabaseAdapter
from pythiasql.db.safety import validate_readonly_sql


def _quote_pg_ident(name: str) -> str:
    escaped = name.replace('"', '""')
    return f'"{escaped}"'


class PostgresAdapter(DatabaseAdapter):
    """Read-only PostgreSQL adapter isolating each benchmark `db_id` via PostgreSQL schema `search_path`."""

    def __init__(
        self,
        dsn: str,
        *,
        schema_mapper: Callable[[str], str] | None = None,
    ) -> None:
        self._dsn = dsn
        self._schema_mapper = schema_mapper or (lambda db_id: db_id)
        self._schema_cache: dict[str, SchemaMetadata] = {}

    @property
    def dialect(self) -> Dialect:
        return Dialect.POSTGRESQL

    def resolve_schema_name(self, db_id: str) -> str:
        return self._schema_mapper(db_id)

    def ping(self) -> str:
        """Return PostgreSQL `SELECT version();` string or raise connection error."""
        with psycopg.connect(self._dsn, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT version();")
                row = cur.fetchone()
                return str(row[0]) if row else ""

    def get_schema(self, db_id: str) -> SchemaMetadata:
        if db_id in self._schema_cache:
            return self._schema_cache[db_id]

        pg_schema = self.resolve_schema_name(db_id)
        with psycopg.connect(self._dsn, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute("SET default_transaction_read_only = on;")
                cur.execute(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = %s AND table_type = 'BASE TABLE'
                    ORDER BY LOWER(table_name), table_name;
                    """,
                    (pg_schema,),
                )
                table_names = [row[0] for row in cur.fetchall()]
                if not table_names:
                    raise ValueError(
                        f"No tables found in PostgreSQL schema '{pg_schema}' for db_id='{db_id}'."
                    )

                # Fetch primary keys across the schema
                cur.execute(
                    """
                    SELECT kcu.table_name, kcu.column_name, kcu.ordinal_position
                    FROM information_schema.table_constraints tc
                    JOIN information_schema.key_column_usage kcu
                      ON tc.constraint_name = kcu.constraint_name
                     AND tc.table_schema = kcu.table_schema
                     AND tc.table_name = kcu.table_name
                    WHERE tc.table_schema = %s
                      AND tc.constraint_type = 'PRIMARY KEY'
                    ORDER BY kcu.table_name, kcu.ordinal_position;
                    """,
                    (pg_schema,),
                )
                pks_by_table: dict[str, list[str]] = {}
                for tbl, col, _pos in cur.fetchall():
                    pks_by_table.setdefault(tbl, []).append(col)

                # Fetch foreign keys across the schema
                cur.execute(
                    """
                    SELECT
                        kcu.table_name,
                        kcu.column_name,
                        ccu.table_name AS foreign_table_name,
                        ccu.column_name AS foreign_column_name
                    FROM information_schema.table_constraints AS tc
                    JOIN information_schema.key_column_usage AS kcu
                      ON tc.constraint_name = kcu.constraint_name
                     AND tc.table_schema = kcu.table_schema
                    JOIN information_schema.constraint_column_usage AS ccu
                      ON ccu.constraint_name = tc.constraint_name
                     AND ccu.table_schema = tc.table_schema
                    WHERE tc.constraint_type = 'FOREIGN KEY'
                      AND tc.table_schema = %s
                    ORDER BY kcu.table_name, kcu.ordinal_position;
                    """,
                    (pg_schema,),
                )
                fks_by_table: dict[str, list[ForeignKeySpec]] = {}
                for tbl, from_col, to_tbl, to_col in cur.fetchall():
                    fks_by_table.setdefault(tbl, []).append(
                        ForeignKeySpec(
                            from_column=from_col,
                            to_table=to_tbl,
                            to_column=to_col,
                        )
                    )

                tables: list[TableSpec] = []
                ddl_blocks: list[str] = []

                for table_name in table_names:
                    cur.execute(
                        """
                        SELECT column_name, data_type, udt_name, is_nullable
                        FROM information_schema.columns
                        WHERE table_schema = %s AND table_name = %s
                        ORDER BY ordinal_position;
                        """,
                        (pg_schema, table_name),
                    )
                    col_rows = cur.fetchall()
                    pks = tuple(pks_by_table.get(table_name, ()))
                    pk_set = set(pks)
                    fks = tuple(fks_by_table.get(table_name, ()))

                    columns: list[ColumnSpec] = []
                    col_lines: list[str] = []
                    for col_name, data_type, udt_name, is_nullable in col_rows:
                        dtype = (udt_name if data_type == "USER-DEFINED" else data_type).upper()
                        not_null = is_nullable == "NO"
                        columns.append(
                            ColumnSpec(
                                name=col_name,
                                data_type=dtype,
                                not_null=not_null,
                                is_primary_key=(col_name in pk_set),
                            )
                        )
                        line = f"  {_quote_pg_ident(col_name)} {dtype}"
                        if not_null:
                            line += " NOT NULL"
                        col_lines.append(line)

                    if pks:
                        pk_sql = ", ".join(_quote_pg_ident(c) for c in pks)
                        col_lines.append(f"  PRIMARY KEY ({pk_sql})")

                    for fk in fks:
                        col_lines.append(
                            f"  FOREIGN KEY ({_quote_pg_ident(fk.from_column)}) "
                            f"REFERENCES {_quote_pg_ident(fk.to_table)}({_quote_pg_ident(fk.to_column)})"
                        )

                    body = ",\n".join(col_lines)
                    ddl_blocks.append(f"CREATE TABLE {_quote_pg_ident(table_name)} (\n{body}\n);")
                    tables.append(
                        TableSpec(
                            name=table_name,
                            columns=tuple(columns),
                            primary_keys=pks,
                            foreign_keys=fks,
                        )
                    )

                metadata = SchemaMetadata(
                    db_id=db_id,
                    dialect=Dialect.POSTGRESQL,
                    tables=tuple(tables),
                    ddl_text="\n\n".join(ddl_blocks),
                )
                self._schema_cache[db_id] = metadata
                return metadata

    def execute_query(
        self,
        db_id: str,
        sql: str,
        *,
        timeout_seconds: float = 30.0,
        max_rows: int = 10_000,
    ) -> DBExecutionResult:
        safety = validate_readonly_sql(sql, Dialect.POSTGRESQL)
        if not safety.is_safe:
            return DBExecutionResult(
                dialect=Dialect.POSTGRESQL,
                db_id=db_id,
                executed_sql=sql,
                success=False,
                is_safe_readonly=False,
                error_type="SafetyViolation",
                error_message=safety.reason,
            )

        pg_schema = self.resolve_schema_name(db_id)
        timeout_ms = max(100, int(timeout_seconds * 1000))
        start_ns = time.perf_counter_ns()
        try:
            with psycopg.connect(self._dsn, connect_timeout=5) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        pgsql.SQL("SET search_path TO {}, public;").format(
                            pgsql.Identifier(pg_schema)
                        )
                    )
                    cur.execute(pgsql.SQL("SET statement_timeout = {};").format(pgsql.Literal(timeout_ms)))
                    cur.execute("SET default_transaction_read_only = on;")

                    eval_start_ns = time.perf_counter_ns()
                    cur.execute(safety.normalized_sql)
                    columns = tuple(desc.name for desc in (cur.description or ()))
                    fetched = cur.fetchmany(max_rows)
                    elapsed_ms = (time.perf_counter_ns() - eval_start_ns) / 1_000_000.0
                    rows = [list(row) for row in fetched]
                    return DBExecutionResult(
                        dialect=Dialect.POSTGRESQL,
                        db_id=db_id,
                        executed_sql=safety.normalized_sql,
                        success=True,
                        is_safe_readonly=True,
                        timed_out=False,
                        execution_time_ms=round(elapsed_ms, 3),
                        row_count=len(rows),
                        columns=columns,
                        rows=rows,
                    )
        except psycopg.errors.QueryCanceled as exc:
            elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
            return DBExecutionResult(
                dialect=Dialect.POSTGRESQL,
                db_id=db_id,
                executed_sql=safety.normalized_sql,
                success=False,
                is_safe_readonly=True,
                timed_out=True,
                execution_time_ms=round(elapsed_ms, 3),
                error_type="QueryTimeout",
                error_message=str(exc).strip(),
            )
        except psycopg.Error as exc:
            elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
            return DBExecutionResult(
                dialect=Dialect.POSTGRESQL,
                db_id=db_id,
                executed_sql=safety.normalized_sql,
                success=False,
                is_safe_readonly=True,
                timed_out=False,
                execution_time_ms=round(elapsed_ms, 3),
                error_type=type(exc).__name__,
                error_message=str(exc).strip(),
            )
