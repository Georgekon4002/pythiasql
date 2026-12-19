"""Cross-dialect Result-Set Normalizer and Execution Accuracy (EX) comparator.

Ensures fair Execution Accuracy (EX) across SQLite and PostgreSQL:
- Unifies numeric types (`int`, `float`, `Decimal`) to rounded floats (`ndigits=6`) so
  PostgreSQL `Decimal('120.5000')` matches SQLite `120.5`.
- Unifies `datetime.date` / `datetime.datetime` objects (PostgreSQL `psycopg`) with
  ISO-8601 date/timestamp strings (SQLite `TEXT` storage).
- Ignores column alias differences by comparing positional value tuples.
- Uses SQLGlot AST inspection on Gold SQL: if Gold SQL contains a top-level `ORDER BY`,
  compares rows as an ordered list; otherwise compares as a multiset (`collections.Counter`)
  so storage-engine physical scan order never causes false negatives.
"""

from __future__ import annotations

import math
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from pythiasql.contracts import Dialect

_SQLGLOT_DIALECT_MAP: dict[Dialect, str] = {
    Dialect.SQLITE: "sqlite",
    Dialect.POSTGRESQL: "postgres",
}


def normalize_scalar(value: Any, *, float_precision: int = 6) -> Any:
    """Convert heterogeneous Python DB driver scalars into a hashable canonical form."""
    if value is None:
        return None
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, (int, float, Decimal)):
        num = float(value)
        if math.isnan(num):
            return "__NAN__"
        if math.isinf(num):
            return "__POS_INF__" if num > 0 else "__NEG_INF__"
        rounded = round(num, float_precision)
        # Normalize -0.0 to 0.0
        if rounded == 0.0:
            rounded = 0.0
        return rounded
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).hex()
    if isinstance(value, str):
        return value.strip()
    return str(value)


def normalize_row(row: list[Any] | tuple[Any, ...], *, float_precision: int = 6) -> tuple[Any, ...]:
    """Normalize a single database row into a hashable canonical tuple."""
    return tuple(normalize_scalar(cell, float_precision=float_precision) for cell in row)


def gold_sql_has_top_level_order_by(gold_sql: str, dialect: Dialect = Dialect.SQLITE) -> bool:
    """Inspect Gold SQL AST to determine whether row order is semantically required."""
    if not gold_sql or not gold_sql.strip():
        return False
    sg_dialect = _SQLGLOT_DIALECT_MAP[dialect]
    try:
        parsed = sqlglot.parse_one(gold_sql.strip().rstrip(";"), read=sg_dialect)
    except SqlglotError:
        # Conservative lexical fallback: check if ORDER BY appears outside parentheses at tail
        upper = gold_sql.upper()
        return "ORDER BY" in upper
    if isinstance(parsed, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        return parsed.args.get("order") is not None
    return False


def compare_result_sets(
    *,
    gold_rows: list[list[Any]] | list[tuple[Any, ...]],
    pred_rows: list[list[Any]] | list[tuple[Any, ...]],
    gold_sql: str,
    dialect: Dialect = Dialect.SQLITE,
    float_precision: int = 6,
) -> bool:
    """Compute Execution Accuracy (EX) equivalence between Gold and Predicted result sets."""
    if len(gold_rows) != len(pred_rows):
        return False
    if not gold_rows and not pred_rows:
        return True

    norm_gold = [normalize_row(r, float_precision=float_precision) for r in gold_rows]
    norm_pred = [normalize_row(r, float_precision=float_precision) for r in pred_rows]

    if len(norm_gold[0]) != len(norm_pred[0]):
        return False

    if gold_sql_has_top_level_order_by(gold_sql, dialect):
        return norm_gold == norm_pred

    return Counter(norm_gold) == Counter(norm_pred)
