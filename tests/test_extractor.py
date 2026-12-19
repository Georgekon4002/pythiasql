"""Tests for SQL extraction, including real Iteration-0 transcripts saved in the repository."""

from __future__ import annotations

from pathlib import Path

from pythiasql.agent.extractor import extract_sql_from_response
from pythiasql.contracts import Dialect
from pythiasql.db.safety import validate_readonly_sql

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_extracts_clean_sql_from_iteration0_qwen3_transcript() -> None:
    qwen_file = REPO_ROOT / "qwen3-4b" / "first_response.txt"
    raw = qwen_file.read_text(encoding="utf-8")
    result = extract_sql_from_response(raw)

    assert result.thinking_trace is not None
    assert "We are given two tables: customers and orders" in result.thinking_trace
    assert "Thinking..." not in result.sql
    assert result.sql.upper().startswith("SELECT")
    assert "HAVING SUM(ORDERS.AMOUNT) > 1000" in " ".join(result.sql.upper().split())
    assert validate_readonly_sql(result.sql, Dialect.SQLITE).is_safe


def test_extracts_clean_sql_from_iteration0_phi4_mini_transcript() -> None:
    phi_file = REPO_ROOT / "phi4-mini" / "first_response.txt"
    raw = phi_file.read_text(encoding="utf-8")
    result = extract_sql_from_response(raw)

    assert result.thinking_trace is None
    assert "```" not in result.sql
    assert result.sql.upper().startswith("SELECT C.CITY")
    assert "ORDER BY TOTAL_AMOUNT DESC" in result.sql.upper()
    assert validate_readonly_sql(result.sql, Dialect.SQLITE).is_safe


def test_handles_xml_think_tags_and_markdown_fences_and_trailing_prose() -> None:
    raw = (
        "<think>\nLet's join races and circuits.\n</think>\n"
        "Here is the PostgreSQL query:\n"
        "```postgresql\n"
        "WITH italian_circuits AS (\n"
        "  SELECT circuit_id FROM circuits WHERE country = 'Italy'\n"
        ")\n"
        "SELECT COUNT(*) FROM races r JOIN italian_circuits ic ON r.circuit_id = ic.circuit_id;\n"
        "```\n"
        "This counts all races held in Italy."
    )
    out = extract_sql_from_response(raw)
    assert out.thinking_trace == "Let's join races and circuits."
    assert out.sql.startswith("WITH italian_circuits AS")
    assert not out.sql.endswith(";")
    assert "This counts" not in out.sql


def test_preserves_semicolons_inside_string_literals() -> None:
    raw = "SQL: SELECT name FROM drivers WHERE note = 'pole; fastest lap' ORDER BY name; -- explanation"
    out = extract_sql_from_response(raw)
    assert out.sql == "SELECT name FROM drivers WHERE note = 'pole; fastest lap' ORDER BY name"


def test_ignores_english_with_and_select_words_in_leaked_prose() -> None:
    raw = (
        'Looking at the table with columns like "circuitId" and "country", we should select count(*) from it.\n\n'
        'So the SQL query would be: SELECT COUNT(*) FROM "circuits" WHERE "country" = \'Italy\';\n'
        "Wait, let me double check."
    )
    out = extract_sql_from_response(raw)
    assert out.sql == 'SELECT COUNT(*) FROM "circuits" WHERE "country" = \'Italy\''

