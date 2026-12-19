"""Read-only SQLite database adapter with hard progress-handler timeouts and DDL introspection."""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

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


def _quote_ident(name: str) -> str:
    escaped = name.replace('"', '""')
    return f'"{escaped}"'


class SQLiteAdapter(DatabaseAdapter):
    """Read-only SQLite adapter enforcing URI `mode=ro`, `PRAGMA query_only=ON`, and hard timeouts."""

    def __init__(self, db_resolver: dict[str, Path] | Callable[[str], Path]) -> None:
        self._resolver = db_resolver
        self._schema_cache: dict[str, SchemaMetadata] = {}

    @property
    def dialect(self) -> Dialect:
        return Dialect.SQLITE

    def resolve_db_path(self, db_id: str) -> Path:
        if callable(self._resolver):
            path = self._resolver(db_id)
        else:
            if db_id not in self._resolver:
                raise KeyError(f"Unknown SQLite db_id '{db_id}'.")
            path = self._resolver[db_id]
        resolved = path.resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"SQLite database file not found for '{db_id}': {resolved}")
        return resolved

    def _connect_readonly(self, db_path: Path) -> sqlite3.Connection:
        # Convert Windows/POSIX path cleanly into an RFC-compliant SQLite read-only file URI.
        posix_path = db_path.as_posix()
        if not posix_path.startswith("/"):
            posix_path = "/" + posix_path
        encoded_path = quote(posix_path, safe="/:")
        uri = f"file:{encoded_path}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=5.0)
        conn.execute("PRAGMA query_only = ON;")
        return conn

    def get_schema(self, db_id: str) -> SchemaMetadata:
        if db_id in self._schema_cache:
            return self._schema_cache[db_id]

        db_path = self.resolve_db_path(db_id)
        conn = self._connect_readonly(db_path)
        try:
            cur = conn.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
                ORDER BY LOWER(name), name;
                """
            )
            table_names = [row[0] for row in cur.fetchall()]

            tables: list[TableSpec] = []
            ddl_blocks: list[str] = []

            for table_name in table_names:
                q_table = _quote_ident(table_name)
                col_rows = conn.execute(f"PRAGMA table_info({q_table});").fetchall()
                fk_rows = conn.execute(f"PRAGMA foreign_key_list({q_table});").fetchall()

                columns: list[ColumnSpec] = []
                pk_ordered: list[tuple[int, str]] = []
                col_lines: list[str] = []

                for _, col_name, col_type, notnull, _dflt, pk_idx in col_rows:
                    dtype = (col_type or "TEXT").strip()
                    is_pk = bool(pk_idx and pk_idx > 0)
                    is_nn = bool(notnull)
                    columns.append(
                        ColumnSpec(
                            name=col_name,
                            data_type=dtype,
                            not_null=is_nn,
                            is_primary_key=is_pk,
                        )
                    )
                    if is_pk:
                        pk_ordered.append((int(pk_idx), col_name))

                    line = f"  {_quote_ident(col_name)} {dtype}"
                    if is_nn:
                        line += " NOT NULL"
                    col_lines.append(line)

                pk_ordered.sort(key=lambda item: item[0])
                pks = tuple(name for _, name in pk_ordered)
                if pks:
                    pk_cols_sql = ", ".join(_quote_ident(pk) for pk in pks)
                    col_lines.append(f"  PRIMARY KEY ({pk_cols_sql})")

                fks: list[ForeignKeySpec] = []
                for fk in fk_rows:
                    # PRAGMA foreign_key_list columns: (id, seq, table, from, to, on_update, on_delete, match)
                    ref_table, from_col, to_col = fk[2], fk[3], fk[4]
                    if from_col and ref_table:
                        target_col = to_col or ""
                        fks.append(
                            ForeignKeySpec(
                                from_column=from_col,
                                to_table=ref_table,
                                to_column=target_col,
                            )
                        )
                        if target_col:
                            col_lines.append(
                                f"  FOREIGN KEY ({_quote_ident(from_col)}) "
                                f"REFERENCES {_quote_ident(ref_table)}({_quote_ident(target_col)})"
                            )

                body = ",\n".join(col_lines)
                ddl_blocks.append(f"CREATE TABLE {q_table} (\n{body}\n);")
                tables.append(
                    TableSpec(
                        name=table_name,
                        columns=tuple(columns),
                        primary_keys=pks,
                        foreign_keys=tuple(fks),
                    )
                )

            metadata = SchemaMetadata(
                db_id=db_id,
                dialect=Dialect.SQLITE,
                tables=tuple(tables),
                ddl_text="\n\n".join(ddl_blocks),
            )
            self._schema_cache[db_id] = metadata
            return metadata
        finally:
            conn.close()

    def execute_query(
        self,
        db_id: str,
        sql: str,
        *,
        timeout_seconds: float = 30.0,
        max_rows: int = 10_000,
    ) -> DBExecutionResult:
        safety = validate_readonly_sql(sql, Dialect.SQLITE)
        if not safety.is_safe:
            return DBExecutionResult(
                dialect=Dialect.SQLITE,
                db_id=db_id,
                executed_sql=sql,
                success=False,
                is_safe_readonly=False,
                error_type="SafetyViolation",
                error_message=safety.reason,
            )

        db_path = self.resolve_db_path(db_id)
        conn = self._connect_readonly(db_path)
        timed_out = False
        deadline = time.perf_counter() + timeout_seconds

        def _progress_watchdog() -> int:
            nonlocal timed_out
            if time.perf_counter() > deadline:
                timed_out = True
                return 1
            return 0

        conn.set_progress_handler(_progress_watchdog, 5_000)
        start_ns = time.perf_counter_ns()
        try:
            cur = conn.execute(safety.normalized_sql)
            columns = tuple(desc[0] for desc in (cur.description or ()))
            fetched = cur.fetchmany(max_rows)
            elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
            rows = [list(row) for row in fetched]
            return DBExecutionResult(
                dialect=Dialect.SQLITE,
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
        except sqlite3.OperationalError as exc:
            elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
            if timed_out or "interrupted" in str(exc).lower():
                return DBExecutionResult(
                    dialect=Dialect.SQLITE,
                    db_id=db_id,
                    executed_sql=safety.normalized_sql,
                    success=False,
                    is_safe_readonly=True,
                    timed_out=True,
                    execution_time_ms=round(elapsed_ms, 3),
                    error_type="QueryTimeout",
                    error_message=f"SQLite query exceeded {timeout_seconds:.1f}s timeout.",
                )
            return DBExecutionResult(
                dialect=Dialect.SQLITE,
                db_id=db_id,
                executed_sql=safety.normalized_sql,
                success=False,
                is_safe_readonly=True,
                timed_out=False,
                execution_time_ms=round(elapsed_ms, 3),
                error_type=type(exc).__name__,
                error_message=str(exc),
            )
        except sqlite3.Error as exc:
            elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
            return DBExecutionResult(
                dialect=Dialect.SQLITE,
                db_id=db_id,
                executed_sql=safety.normalized_sql,
                success=False,
                is_safe_readonly=True,
                timed_out=False,
                execution_time_ms=round(elapsed_ms, 3),
                error_type=type(exc).__name__,
                error_message=str(exc),
            )
        finally:
            conn.set_progress_handler(None, 0)
            conn.close()
