"""Dialect-aware prompt construction for Zero-Shot and Execution-Feedback Self-Correction."""

from __future__ import annotations

from pythiasql.contracts import Dialect, PromptMethod, PromptPayload, SchemaMetadata

_DIALECT_GUIDANCE: dict[Dialect, str] = {
    Dialect.SQLITE: (
        "Target SQL dialect: SQLite.\n"
        "- Quote identifiers containing spaces or special characters with double quotes (\"col\") or backticks.\n"
        "- Use SQLite date/time functions (e.g., STRFTIME, DATE, JULIANDAY) when manipulating dates.\n"
        "- Ensure floating-point division uses CAST(... AS REAL) or * 1.0 when dividing integers."
    ),
    Dialect.POSTGRESQL: (
        "Target SQL dialect: PostgreSQL.\n"
        "- Quote mixed-case or special-character identifiers strictly with double quotes (\"col\"), NEVER backticks.\n"
        "- Enforce strict PostgreSQL GROUP BY rules: every non-aggregated SELECT column must appear in GROUP BY.\n"
        "- Use PostgreSQL date/type syntax (e.g., EXTRACT, TO_CHAR, DATE_TRUNC, CAST(... AS NUMERIC))."
    ),
}


def build_zero_shot_prompt(
    *,
    schema: SchemaMetadata,
    question: str,
    evidence: str | None = None,
) -> PromptPayload:
    """Build the deterministic baseline Zero-Shot prompt for SQLite or PostgreSQL."""
    dialect_label = "SQLite" if schema.dialect == Dialect.SQLITE else "PostgreSQL"
    system_prompt = (
        f"You are a precise {dialect_label} Text-to-SQL generator.\n"
        "Given a relational database schema and a natural-language question, write exactly ONE valid "
        f"read-only {dialect_label} SELECT query (using WITH CTEs if needed) that answers the question.\n"
        "Return ONLY the SQL query without explanations, comments, or markdown code fences.\n\n"
        f"{_DIALECT_GUIDANCE[schema.dialect]}"
    )

    sections = [
        f"Database Schema ({schema.db_id}):\n{schema.ddl_text}",
    ]
    if evidence and evidence.strip():
        sections.append(f"External Domain Knowledge / Hints:\n{evidence.strip()}")
    sections.append(f"Question:\n{question.strip()}\n\nSQL:")

    return PromptPayload(
        system_prompt=system_prompt,
        user_prompt="\n\n".join(sections),
        method=PromptMethod.ZERO_SHOT,
        attempt_number=1,
        dialect=schema.dialect,
    )


def build_self_correction_prompt(
    *,
    schema: SchemaMetadata,
    question: str,
    failed_sql: str,
    error_message: str,
    evidence: str | None = None,
) -> PromptPayload:
    """Build the 1-retry Execution-Feedback Self-Correction prompt after an RDBMS execution error."""
    dialect_label = "SQLite" if schema.dialect == Dialect.SQLITE else "PostgreSQL"
    system_prompt = (
        f"You are a precise {dialect_label} Text-to-SQL debugging agent.\n"
        f"Your previous {dialect_label} SQL query failed execution against the database.\n"
        "Inspect the database schema, the original question, your failed SQL query, and the exact "
        f"{dialect_label} error message, then output ONE corrected read-only {dialect_label} SELECT query.\n"
        "Return ONLY the corrected SQL query without explanations, comments, or markdown code fences.\n\n"
        f"{_DIALECT_GUIDANCE[schema.dialect]}"
    )

    sections = [
        f"Database Schema ({schema.db_id}):\n{schema.ddl_text}",
    ]
    if evidence and evidence.strip():
        sections.append(f"External Domain Knowledge / Hints:\n{evidence.strip()}")
    sections.extend(
        [
            f"Question:\n{question.strip()}",
            f"Previous Failed SQL:\n{failed_sql.strip()}",
            f"Database Error Message:\n{error_message.strip()}",
            "Corrected SQL:",
        ]
    )

    return PromptPayload(
        system_prompt=system_prompt,
        user_prompt="\n\n".join(sections),
        method=PromptMethod.SELF_CORRECTION,
        attempt_number=2,
        dialect=schema.dialect,
    )
