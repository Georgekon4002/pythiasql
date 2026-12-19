"""Tests for the read-only SQLGlot AST & lexical safety gatekeeper."""

from __future__ import annotations

import pytest

from pythiasql.contracts import Dialect
from pythiasql.db.safety import validate_readonly_sql


@pytest.mark.parametrize(
    ("sql", "dialect"),
    [
        ("SELECT c.city, SUM(o.amount) FROM customers c JOIN orders o ON c.id = o.customer_id GROUP BY c.city;", Dialect.SQLITE),
        ("WITH top_drivers AS (SELECT driver_id, RANK() OVER (ORDER BY points DESC) AS rnk FROM standings) SELECT * FROM top_drivers WHERE rnk <= 3", Dialect.POSTGRESQL),
        ("SELECT name FROM circuits WHERE location = 'Monte-Carlo; Monaco'", Dialect.SQLITE),
        ("SELECT driver_id FROM results WHERE position = 1 UNION SELECT driver_id FROM qualifying WHERE position = 1", Dialect.POSTGRESQL),
    ],
)
def test_permits_valid_readonly_queries(sql: str, dialect: Dialect) -> None:
    res = validate_readonly_sql(sql, dialect)
    assert res.is_safe is True
    assert res.reason is None


@pytest.mark.parametrize(
    ("malicious_sql", "dialect"),
    [
        ("", Dialect.SQLITE),
        ("-- only a comment", Dialect.SQLITE),
        ("DROP TABLE customers;", Dialect.SQLITE),
        ("DELETE FROM orders WHERE amount < 10;", Dialect.POSTGRESQL),
        ("UPDATE drivers SET surname = 'Test' WHERE driver_id = 1", Dialect.POSTGRESQL),
        ("INSERT INTO circuits VALUES (999, 'test')", Dialect.SQLITE),
        ("SELECT 1; DROP TABLE drivers;", Dialect.POSTGRESQL),
        ("SELECT 1; SELECT 2;", Dialect.SQLITE),
        ("PRAGMA writable_schema = ON;", Dialect.SQLITE),
        ("ATTACH DATABASE 'other.db' AS other;", Dialect.SQLITE),
        ("COPY drivers TO '/tmp/out.csv';", Dialect.POSTGRESQL),
        ("SELECT * INTO leaked_table FROM drivers;", Dialect.POSTGRESQL),
        ("WITH deleted AS (DELETE FROM orders RETURNING *) SELECT * FROM deleted;", Dialect.POSTGRESQL),
    ],
)
def test_blocks_destructive_or_stacked_sql(malicious_sql: str, dialect: Dialect) -> None:
    res = validate_readonly_sql(malicious_sql, dialect)
    assert res.is_safe is False
    assert res.reason is not None
