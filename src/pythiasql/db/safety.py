"""Read-only SQL safety gatekeeper for untrusted LLM-generated queries.

Defense-in-depth Layer 1 (pre-execution):
1. Lexical single-statement and forbidden-keyword verification (blocks writable CTEs,
   DDL/DML, administrative commands, and stacked injections even if SQL has syntax errors).
2. SQLGlot AST inspection (verifies top-level SELECT / set-operation and blocks `SELECT ... INTO`
   and embedded mutation expressions).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from pythiasql.contracts import Dialect

_SQLGLOT_DIALECT_MAP: dict[Dialect, str] = {
    Dialect.SQLITE: "sqlite",
    Dialect.POSTGRESQL: "postgres",
}

# Strip single-quoted strings, double-quoted identifiers, backtick identifiers, and SQL comments
# before scanning for prohibited statement keywords or semicolons.
_LITERAL_OR_COMMENT_RE = re.compile(
    r"""
    '(?:''|[^'])*'          | # single-quoted string literal
    "(?:""|[^"])*"          | # double-quoted identifier
    `(?:``|[^`])*`          | # backtick identifier
    --[^\r\n]*              | # single-line comment
    /\*[\s\S]*?\*/            # block comment
    """,
    re.VERBOSE,
)

_FORBIDDEN_KEYWORDS_RE = re.compile(
    r"\b("
    r"INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|REPLACE|MERGE|"
    r"GRANT|REVOKE|ATTACH|DETACH|PRAGMA|COPY|VACUUM|REINDEX|ANALYZE|"
    r"CALL|EXEC|EXECUTE|DO|SET|RESET|SHOW|LISTEN|NOTIFY|LOAD|DISCARD|"
    r"BEGIN|START|COMMIT|ROLLBACK|SAVEPOINT|LOCK"
    r")\b",
    re.IGNORECASE,
)

_ALLOWED_START_RE = re.compile(r"^\s*(SELECT|WITH|VALUES)\b", re.IGNORECASE)

_ALLOWED_ROOT_TYPES = (
    exp.Select,
    exp.Union,
    exp.Intersect,
    exp.Except,
    exp.Subquery,
)

_FORBIDDEN_AST_TYPES: tuple[type[exp.Expression], ...] = tuple(
    cls
    for cls in (
        getattr(exp, "Insert", None),
        getattr(exp, "Update", None),
        getattr(exp, "Delete", None),
        getattr(exp, "Drop", None),
        getattr(exp, "Alter", None),
        getattr(exp, "Create", None),
        getattr(exp, "Command", None),
        getattr(exp, "Pragma", None),
        getattr(exp, "Copy", None),
        getattr(exp, "Transaction", None),
        getattr(exp, "Commit", None),
        getattr(exp, "Rollback", None),
        getattr(exp, "Grant", None),
        getattr(exp, "Revoke", None),
        getattr(exp, "Merge", None),
        getattr(exp, "TruncateTable", None),
        getattr(exp, "Into", None),
    )
    if cls is not None
)


@dataclass(frozen=True)
class SQLSafetyResult:
    """Outcome of read-only safety validation."""

    is_safe: bool
    normalized_sql: str
    reason: str | None = None


def _strip_literals_and_comments(sql: str) -> str:
    return _LITERAL_OR_COMMENT_RE.sub(" ", sql)


def validate_readonly_sql(sql: str, dialect: Dialect = Dialect.SQLITE) -> SQLSafetyResult:
    """Verify that `sql` is a single read-only query (`SELECT` / `WITH ... SELECT`)."""
    if not sql or not sql.strip():
        return SQLSafetyResult(is_safe=False, normalized_sql="", reason="Empty SQL query.")

    cleaned = sql.strip()
    scrubbed = _strip_literals_and_comments(cleaned).strip()
    if not scrubbed:
        return SQLSafetyResult(is_safe=False, normalized_sql="", reason="SQL contains only comments.")

    # Reject internal semicolons (multi-statement stacking) after removing trailing semicolon(s).
    scrubbed_no_trailing = scrubbed.rstrip(";").strip()
    if ";" in scrubbed_no_trailing:
        return SQLSafetyResult(
            is_safe=False,
            normalized_sql=cleaned,
            reason="Multiple SQL statements (stacked semicolons) are prohibited.",
        )

    if not _ALLOWED_START_RE.match(scrubbed_no_trailing):
        return SQLSafetyResult(
            is_safe=False,
            normalized_sql=cleaned,
            reason="Query must begin with SELECT or WITH.",
        )

    forbidden_match = _FORBIDDEN_KEYWORDS_RE.search(scrubbed_no_trailing)
    if forbidden_match:
        kw = forbidden_match.group(1).upper()
        return SQLSafetyResult(
            is_safe=False,
            normalized_sql=cleaned,
            reason=f"Prohibited write/administrative SQL keyword detected: {kw}.",
        )

    # Normalize to single trailing semicolonless query string for consistent DB execution.
    normalized = cleaned.rstrip().rstrip(";").strip()

    sg_dialect = _SQLGLOT_DIALECT_MAP[dialect]
    try:
        statements = [stmt for stmt in sqlglot.parse(normalized, read=sg_dialect) if stmt is not None]
    except SqlglotError:
        # Lexical checks above already confirmed single-statement SELECT/WITH with zero DDL/DML tokens.
        # Allow syntactically flawed SELECT queries through to the read-only DB session so the RDBMS
        # emits its native dialect error message for Execution-Feedback Self-Correction.
        return SQLSafetyResult(is_safe=True, normalized_sql=normalized)

    if len(statements) != 1:
        return SQLSafetyResult(
            is_safe=False,
            normalized_sql=normalized,
            reason=f"Expected exactly 1 SQL statement, found {len(statements)}.",
        )

    root = statements[0]
    if not isinstance(root, _ALLOWED_ROOT_TYPES):
        return SQLSafetyResult(
            is_safe=False,
            normalized_sql=normalized,
            reason=f"Disallowed top-level SQL construct: {type(root).__name__}.",
        )

    for node in root.walk():
        if _FORBIDDEN_AST_TYPES and isinstance(node, _FORBIDDEN_AST_TYPES):
            return SQLSafetyResult(
                is_safe=False,
                normalized_sql=normalized,
                reason=f"Disallowed SQL AST expression detected: {type(node).__name__}.",
            )

    return SQLSafetyResult(is_safe=True, normalized_sql=normalized)
