"""Integration tests for `SQLiteAdapter` read-only enforcement, DDL extraction, and query timeouts."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from pythiasql.db.sqlite_adapter import SQLiteAdapter


@pytest.fixture()
def sample_sqlite_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "mini_f1.sqlite"
    conn = sqlite3.connect(db_file)
    try:
        conn.executescript(
            """
            PRAGMA foreign_keys = ON;
            CREATE TABLE circuits (
                circuitId INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                country TEXT NOT NULL
            );
            CREATE TABLE races (
                raceId INTEGER PRIMARY KEY,
                year INTEGER NOT NULL,
                name TEXT NOT NULL,
                circuitId INTEGER NOT NULL,
                FOREIGN KEY (circuitId) REFERENCES circuits(circuitId)
            );
            INSERT INTO circuits VALUES (1, 'Autodromo Nazionale di Monza', 'Italy');
            INSERT INTO circuits VALUES (2, 'Silverstone Circuit', 'UK');
            INSERT INTO races VALUES (101, 2023, 'Italian Grand Prix', 1);
            INSERT INTO races VALUES (102, 2024, 'Italian Grand Prix', 1);
            INSERT INTO races VALUES (103, 2024, 'British Grand Prix', 2);
            """
        )
        conn.commit()
    finally:
        conn.close()
    return db_file


def test_sqlite_schema_introspection_is_deterministic(sample_sqlite_db: Path) -> None:
    adapter = SQLiteAdapter({"mini_f1": sample_sqlite_db})
    schema = adapter.get_schema("mini_f1")

    assert schema.db_id == "mini_f1"
    assert [t.name for t in schema.tables] == ["circuits", "races"]
    assert 'CREATE TABLE "circuits"' in schema.ddl_text
    assert 'FOREIGN KEY ("circuitId") REFERENCES "circuits"("circuitId")' in schema.ddl_text


def test_sqlite_executes_select_and_blocks_mutation(sample_sqlite_db: Path) -> None:
    adapter = SQLiteAdapter({"mini_f1": sample_sqlite_db})

    ok = adapter.execute_query(
        "mini_f1",
        "SELECT c.country, COUNT(*) AS cnt FROM races r JOIN circuits c ON r.circuitId = c.circuitId GROUP BY c.country ORDER BY cnt DESC;",
    )
    assert ok.success is True
    assert ok.rows == [["Italy", 2], ["UK", 1]]
    assert ok.execution_time_ms >= 0.0

    blocked = adapter.execute_query("mini_f1", "DELETE FROM races;")
    assert blocked.success is False
    assert blocked.is_safe_readonly is False
    assert blocked.error_type == "SafetyViolation"


def test_sqlite_enforces_hard_progress_handler_timeout(sample_sqlite_db: Path) -> None:
    adapter = SQLiteAdapter({"mini_f1": sample_sqlite_db})
    infinite_cte = (
        "WITH RECURSIVE spin(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM spin) "
        "SELECT COUNT(*) FROM spin WHERE x < 500000000;"
    )
    res = adapter.execute_query("mini_f1", infinite_cte, timeout_seconds=0.25)
    assert res.success is False
    assert res.timed_out is True
    assert res.error_type == "QueryTimeout"
