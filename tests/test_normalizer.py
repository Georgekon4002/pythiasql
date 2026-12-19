"""Tests for cross-dialect result-set normalization and Execution Accuracy (EX)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pythiasql.contracts import Dialect
from pythiasql.evaluation.normalizer import compare_result_sets, gold_sql_has_top_level_order_by


def test_decimal_float_and_date_iso_equivalence() -> None:
    pg_rows = [
        ["Monza", Decimal("305.2500"), date(2024, 9, 1), datetime(2024, 9, 1, 15, 0, 0)],
        ["Spa", Decimal("308.0520"), date(2024, 7, 28), datetime(2024, 7, 28, 15, 0, 0)],
    ]
    sqlite_rows = [
        ["Spa", 308.052, "2024-07-28", "2024-07-28 15:00:00"],
        ["Monza", 305.25, "2024-09-01", "2024-09-01 15:00:00"],
    ]

    # Without ORDER BY in Gold SQL, row order should not matter (multiset equivalence)
    gold_unordered = "SELECT circuit_name, distance_km, race_date, start_ts FROM race_summary"
    assert compare_result_sets(
        gold_rows=pg_rows,
        pred_rows=sqlite_rows,
        gold_sql=gold_unordered,
        dialect=Dialect.POSTGRESQL,
    )


def test_respects_top_level_order_by_but_ignores_subquery_order_by() -> None:
    rows_a = [["Verstappen", 575], ["Perez", 285]]
    rows_b = [["Perez", 285], ["Verstappen", 575]]

    ordered_gold = "SELECT surname, points FROM standings ORDER BY points DESC"
    assert gold_sql_has_top_level_order_by(ordered_gold, Dialect.SQLITE) is True
    assert (
        compare_result_sets(
            gold_rows=rows_a,
            pred_rows=rows_b,
            gold_sql=ordered_gold,
            dialect=Dialect.SQLITE,
        )
        is False
    )

    subquery_only_order = (
        "SELECT surname, points FROM (SELECT surname, points FROM standings ORDER BY points DESC LIMIT 2) t"
    )
    assert gold_sql_has_top_level_order_by(subquery_only_order, Dialect.SQLITE) is False
    assert (
        compare_result_sets(
            gold_rows=rows_a,
            pred_rows=rows_b,
            gold_sql=subquery_only_order,
            dialect=Dialect.SQLITE,
        )
        is True
    )


def test_preserves_duplicate_row_multiplicities() -> None:
    gold = [["Italy"], ["Italy"], ["UK"]]
    pred_wrong_multiset = [["Italy"], ["UK"], ["UK"]]
    assert (
        compare_result_sets(
            gold_rows=gold,
            pred_rows=pred_wrong_multiset,
            gold_sql="SELECT country FROM circuits",
        )
        is False
    )
