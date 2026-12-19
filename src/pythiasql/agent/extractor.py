"""Deterministic SQL extraction from raw local LLM responses.

Handles quirks empirically observed in `qwen3:4b` and `phi4-mini:latest`:
1. `<think>...</think>` XML reasoning blocks (closed or truncated).
2. Interactive CLI `Thinking... ...done thinking.` reasoning transcripts (`qwen3-4b/first_response.txt`).
3. Markdown code fences ```` ```sql ... ``` ```` (closed or unclosed, as in `phi4-mini/first_response.txt`).
4. Interactive REPL prompts (`>>> ...`, `... `) if evaluating saved transcripts.
5. Leading labels (`SQL:`, `Query:`, `Answer:`) and trailing explanatory prose after `;`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_XML_THINK_CLOSED_RE = re.compile(r"<think>([\s\S]*?)</think>", re.IGNORECASE)
_XML_THINK_UNCLOSED_RE = re.compile(r"<think>([\s\S]*)$", re.IGNORECASE)
_CLI_THINK_CLOSED_RE = re.compile(r"(?:^|\n)Thinking\.\.\.([\s\S]*?)\.\.\.done thinking\.", re.IGNORECASE)
_CLI_THINK_UNCLOSED_RE = re.compile(r"(?:^|\n)Thinking\.\.\.([\s\S]*)$", re.IGNORECASE)

_MARKDOWN_FENCE_CLOSED_RE = re.compile(
    r"```(?:sql|sqlite|postgresql|postgres|psql)?\s*\r?\n([\s\S]*?)```",
    re.IGNORECASE,
)
_MARKDOWN_FENCE_UNCLOSED_RE = re.compile(
    r"```(?:sql|sqlite|postgresql|postgres|psql)?\s*\r?\n([\s\S]*)$",
    re.IGNORECASE,
)

_LEADING_LABEL_RE = re.compile(r"^\s*(?:SQL\s*Query|SQL|Query|Answer|Final\s*SQL)\s*:\s*", re.IGNORECASE)
# Match true SQL CTE `WITH [RECURSIVE] ident AS (` or `SELECT ...` (not English "with columns like...")
_TRUE_SQL_ANCHOR_RE = re.compile(
    r"""
    (?:
        \bWITH\s+(?:RECURSIVE\s+)?[A-Za-z_"`\[][A-Za-z0-9_"`\]\.]*\s*(?:\([^)]*\))?\s+AS\s*\(
        |
        \bSELECT\s+(?:DISTINCT\s+|ALL\s+)?(?:[\w\*"`\(\[]+)[\s\S]*?\bFROM\b
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)


@dataclass(frozen=True)
class ExtractedSQLOutput:
    """Structured result of stripping reasoning/markdown from a raw LLM response."""

    sql: str
    thinking_trace: str | None = None


def _strip_repl_echo_if_present(raw: str) -> str:
    """If input is a saved Ollama CLI transcript starting with `>>> `, strip the echoed prompt lines."""
    lines = raw.splitlines()
    if not lines or not lines[0].lstrip().startswith(">>> "):
        return raw
    idx = 0
    while idx < len(lines) and (
        lines[idx].startswith(">>> ") or lines[idx].startswith("... ") or lines[idx].strip() == "..."
    ):
        idx += 1
    return "\n".join(lines[idx:])


def _extract_first_statement_up_to_semicolon(text: str) -> str:
    """Return text up to the first unquoted semicolon (if present), else full text."""
    in_single = False
    in_double = False
    in_backtick = False
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "'" and not in_double and not in_backtick:
            if in_single and i + 1 < n and text[i + 1] == "'":
                i += 2
                continue
            in_single = not in_single
        elif ch == '"' and not in_single and not in_backtick:
            if in_double and i + 1 < n and text[i + 1] == '"':
                i += 2
                continue
            in_double = not in_double
        elif ch == "`" and not in_single and not in_double:
            in_backtick = not in_backtick
        elif ch == ";" and not in_single and not in_double and not in_backtick:
            return text[:i].strip()
        i += 1
    return text.strip()


def extract_sql_from_response(
    raw_response: str,
    *,
    external_thinking: str | None = None,
) -> ExtractedSQLOutput:
    """Deterministically isolate a single executable SQL query from raw model output."""
    if not raw_response:
        return ExtractedSQLOutput(sql="", thinking_trace=external_thinking)

    working = _strip_repl_echo_if_present(raw_response)
    thinking_parts: list[str] = []
    if external_thinking and external_thinking.strip():
        thinking_parts.append(external_thinking.strip())

    # 1. Strip XML <think>...</think> blocks
    for match in _XML_THINK_CLOSED_RE.finditer(working):
        thinking_parts.append(match.group(1).strip())
    working = _XML_THINK_CLOSED_RE.sub("", working)

    unclosed_xml = _XML_THINK_UNCLOSED_RE.search(working)
    if unclosed_xml:
        thinking_parts.append(unclosed_xml.group(1).strip())
        working = _XML_THINK_UNCLOSED_RE.sub("", working)

    # 2. Strip Ollama CLI `Thinking... ...done thinking.` blocks
    for match in _CLI_THINK_CLOSED_RE.finditer(working):
        thinking_parts.append(match.group(1).strip())
    working = _CLI_THINK_CLOSED_RE.sub("\n", working)

    unclosed_cli = _CLI_THINK_UNCLOSED_RE.search(working)
    if unclosed_cli:
        thinking_parts.append(unclosed_cli.group(1).strip())
        working = _CLI_THINK_UNCLOSED_RE.sub("", working)

    working = working.strip()

    # 3. Unwrap Markdown code fences (prefer last SQL block if multiple exist, or first closed/unclosed)
    closed_fences = _MARKDOWN_FENCE_CLOSED_RE.findall(working)
    if closed_fences:
        working = closed_fences[-1].strip()
    else:
        unclosed_fence = _MARKDOWN_FENCE_UNCLOSED_RE.search(working)
        if unclosed_fence:
            working = unclosed_fence.group(1).strip()

    # Remove stray backticks if model wrapped single-line SQL in inline `SELECT ...`
    if working.startswith("`") and working.endswith("`") and not working.startswith("``"):
        working = working[1:-1].strip()

    working = _LEADING_LABEL_RE.sub("", working).strip()

    # 4. Anchor on genuine SQL `WITH cte AS (` or `SELECT ... FROM` if conversational prose preceded the query.
    # If conversational prose contains draft fragments before a final SQL statement, pick the last anchor
    # that begins at start-of-line or after `: `, or fall back to the first valid SQL anchor.
    if not re.match(r"^\s*(?:SELECT\b|WITH\s+(?:RECURSIVE\s+)?[A-Za-z_\"`\[])", working, re.IGNORECASE):
        matches = list(_TRUE_SQL_ANCHOR_RE.finditer(working))
        if matches:
            chosen = matches[0]
            for m in matches:
                prefix = working[: m.start()]
                if not prefix or prefix.endswith("\n") or prefix.rstrip().endswith(":"):
                    chosen = m
            working = working[chosen.start() :].strip()

    # 5. Trim at first unquoted semicolon so trailing prose is discarded
    extracted = _extract_first_statement_up_to_semicolon(working)

    # Normalize internal line endings
    extracted = "\n".join(line.rstrip() for line in extracted.splitlines()).strip()
    joined_thinking = "\n\n".join(part for part in thinking_parts if part) or None
    return ExtractedSQLOutput(sql=extracted, thinking_trace=joined_thinking)
