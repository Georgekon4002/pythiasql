"""Shared immutable data contracts across all PythiaSQL layers.

This module is the formal integration boundary between:
- George's modules (LLM client, Prompt engine, Agent orchestrator, Runner, Statistics)
- Vicky's modules (Database adapters, Dataset ingestion, Gold SQL verification, EX normalizer, Error taxonomy)
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Dialect(str, Enum):
    """Supported relational SQL dialects for LLMSQL1."""

    SQLITE = "sqlite"
    POSTGRESQL = "postgresql"


class DatasetName(str, Enum):
    """Supported benchmark and calibration datasets."""

    BIRD_MINIDEV = "bird_minidev"
    SPIDER_DEV = "spider_dev"
    CUSTOM_FORMULA1 = "custom_formula1"
    PILOT_10Q = "pilot_10q"


class Difficulty(str, Enum):
    """Question complexity labels across BIRD, Spider, and Custom datasets."""

    SIMPLE = "simple"
    MODERATE = "moderate"
    CHALLENGING = "challenging"
    BASELINE = "baseline"
    TIER1_JOIN_AGG = "tier1_join_agg"
    TIER2_NESTED = "tier2_nested"
    TIER3_WINDOW = "tier3_window"


class PromptMethod(str, Enum):
    """Prompting methods evaluated in LLMSQL1."""

    ZERO_SHOT = "zero_shot"
    SELF_CORRECTION = "self_correction"


class ErrorCategory(str, Enum):
    """Mandatory 5-category error taxonomy from Instructions.pdf Section 2.5."""

    NONE = "none"
    JOINS = "joins"
    NESTING = "nesting"
    AGGREGATION = "aggregation"
    SCHEMA_LINKING = "schema_linking"
    DIALECT_ERRORS = "dialect_errors"
    SAFETY_OR_TIMEOUT = "safety_or_timeout"


class BenchmarkItem(BaseModel):
    """Single natural-language-to-SQL benchmark instance."""

    model_config = ConfigDict(frozen=True)

    item_id: str = Field(..., description="Globally unique deterministic item ID (e.g. 'bird_pg_0042').")
    question_id: str = Field(..., description="Dialect-agnostic question ID for paired statistical tests.")
    dataset: DatasetName
    db_id: str = Field(..., description="Target database identifier (e.g. 'formula_1').")
    dialect: Dialect
    question: str
    evidence: str | None = Field(default=None, description="Optional external domain hint (BIRD evidence).")
    gold_sql: str
    difficulty: Difficulty = Difficulty.BASELINE


class ColumnSpec(BaseModel):
    """Relational column metadata."""

    model_config = ConfigDict(frozen=True)

    name: str
    data_type: str
    not_null: bool = False
    is_primary_key: bool = False


class ForeignKeySpec(BaseModel):
    """Foreign-key relationship metadata."""

    model_config = ConfigDict(frozen=True)

    from_column: str
    to_table: str
    to_column: str


class TableSpec(BaseModel):
    """Relational table schema metadata."""

    model_config = ConfigDict(frozen=True)

    name: str
    columns: tuple[ColumnSpec, ...] = ()
    primary_keys: tuple[str, ...] = ()
    foreign_keys: tuple[ForeignKeySpec, ...] = ()


class SchemaMetadata(BaseModel):
    """Canonical schema representation injected into LLM prompts."""

    model_config = ConfigDict(frozen=True)

    db_id: str
    dialect: Dialect
    tables: tuple[TableSpec, ...] = ()
    ddl_text: str = Field(..., description="Deterministic CREATE TABLE DDL string.")


class ModelSpec(BaseModel):
    """Pinned local Ollama model specification."""

    model_config = ConfigDict(frozen=True)

    alias: str = Field(..., description="Short identifier (e.g. 'qwen3_4b', 'phi4_mini').")
    ollama_tag: str = Field(..., description="Exact Ollama model tag (e.g. 'qwen3:4b', 'phi4-mini:latest').")
    expected_digest: str | None = Field(default=None, description="Expected 12-char or full digest prefix.")
    quantization: str = "Q4_K_M"
    supports_thinking: bool = False
    think: bool = False
    temperature: float = 0.0
    seed: int = 42
    num_ctx: int = Field(
        default=4096,
        description="Context window cap to bound KV-cache RAM across 8 GB and 16 GB workstations.",
    )
    num_predict: int = Field(default=512, description="Maximum output tokens per generation.")


class PromptPayload(BaseModel):
    """Constructed prompt sent to an LLM."""

    model_config = ConfigDict(frozen=True)

    system_prompt: str
    user_prompt: str
    method: PromptMethod
    attempt_number: int = 1
    dialect: Dialect


class LLMGenerationMetrics(BaseModel):
    """Output and timing/token telemetry of a single LLM call."""

    model_config = ConfigDict(frozen=True)

    model_tag: str
    model_digest: str | None = None
    raw_response: str
    extracted_sql: str
    thinking_trace: str | None = None
    wall_time_ms: float
    load_duration_ms: float = 0.0
    prompt_eval_duration_ms: float = 0.0
    eval_duration_ms: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    tokens_per_second: float = 0.0
    think_enabled: bool = False
    temperature: float = 0.0
    seed: int = 42


class DBExecutionResult(BaseModel):
    """Outcome of validating and executing a SQL query against SQLite or PostgreSQL."""

    model_config = ConfigDict(frozen=True)

    dialect: Dialect
    db_id: str
    executed_sql: str
    success: bool
    is_safe_readonly: bool = True
    timed_out: bool = False
    execution_time_ms: float = 0.0
    row_count: int = 0
    columns: tuple[str, ...] = ()
    rows: list[list[Any]] = Field(default_factory=list)
    error_type: str | None = None
    error_message: str | None = None


class ResourceTelemetry(BaseModel):
    """Process-level CPU and memory telemetry during an evaluation item."""

    model_config = ConfigDict(frozen=True)

    mean_cpu_percent: float = 0.0
    peak_cpu_percent: float = 0.0
    peak_agent_rss_mb: float = 0.0
    peak_ollama_rss_mb: float = 0.0
    sample_count: int = 0


class AttemptRecord(BaseModel):
    """Full audit trace of a single generation + execution attempt."""

    model_config = ConfigDict(frozen=True)

    attempt_number: int
    prompt: PromptPayload
    llm_metrics: LLMGenerationMetrics
    db_result: DBExecutionResult


class EvaluationRecord(BaseModel):
    """Complete JSONL-serializable experimental record for one item evaluation."""

    model_config = ConfigDict(frozen=True)

    run_id: str
    timestamp_utc: str
    item_id: str
    question_id: str
    dataset: DatasetName
    db_id: str
    dialect: Dialect
    difficulty: Difficulty
    model_alias: str
    model_tag: str
    method: PromptMethod
    is_cold_run: bool = False
    repetition_index: int = 1
    attempts: tuple[AttemptRecord, ...]
    final_sql: str
    execution_accuracy: bool | None = None
    error_category: ErrorCategory = ErrorCategory.NONE
    total_wall_time_ms: float
    total_llm_time_ms: float
    total_db_time_ms: float
    total_prompt_tokens: int
    total_completion_tokens: int
    resources: ResourceTelemetry = Field(default_factory=ResourceTelemetry)
