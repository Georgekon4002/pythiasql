"""Evaluation layer: cross-dialect result-set normalization, EX accuracy, statistics, and errors."""

from pythiasql.evaluation.normalizer import (
    compare_result_sets,
    gold_sql_has_top_level_order_by,
    normalize_row,
    normalize_scalar,
)

__all__ = [
    "compare_result_sets",
    "gold_sql_has_top_level_order_by",
    "normalize_row",
    "normalize_scalar",
]
