"""Tests for shared Pydantic data contracts and environment/experiment configuration."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from pythiasql import DEFAULT_SEED
from pythiasql.config import DEFAULT_LLMSQL1_MODELS, EnvSettings, ExperimentConfig
from pythiasql.contracts import (
    AttemptRecord,
    BenchmarkItem,
    DatasetName,
    DBExecutionResult,
    Dialect,
    Difficulty,
    EvaluationRecord,
    LLMGenerationMetrics,
    PromptMethod,
    PromptPayload,
)


def test_default_seed_and_llmsql1_models() -> None:
    assert DEFAULT_SEED == 42
    aliases = {m.alias for m in DEFAULT_LLMSQL1_MODELS}
    assert aliases == {"qwen3_4b", "phi4_mini"}
    for model in DEFAULT_LLMSQL1_MODELS:
        assert model.temperature == 0.0
        assert model.seed == 42
        assert model.think is False
        assert model.num_ctx == 4096


def test_contracts_are_immutable_and_jsonl_roundtrip() -> None:
    item = BenchmarkItem(
        item_id="bird_sq_0001",
        question_id="q_0001",
        dataset=DatasetName.BIRD_MINIDEV,
        db_id="formula_1",
        dialect=Dialect.SQLITE,
        question="How many circuits are located in Italy?",
        evidence="country = 'Italy'",
        gold_sql="SELECT COUNT(*) FROM circuits WHERE country = 'Italy'",
        difficulty=Difficulty.SIMPLE,
    )
    with pytest.raises(ValidationError):
        item.question = "Mutated"  # type: ignore[misc]

    record = EvaluationRecord(
        run_id="test_run",
        timestamp_utc="2026-12-19T12:00:00+00:00",
        item_id=item.item_id,
        question_id=item.question_id,
        dataset=item.dataset,
        db_id=item.db_id,
        dialect=item.dialect,
        difficulty=item.difficulty,
        model_alias="qwen3_4b",
        model_tag="qwen3:4b",
        method=PromptMethod.ZERO_SHOT,
        attempts=(
            AttemptRecord(
                attempt_number=1,
                prompt=PromptPayload(
                    system_prompt="sys",
                    user_prompt="usr",
                    method=PromptMethod.ZERO_SHOT,
                    attempt_number=1,
                    dialect=Dialect.SQLITE,
                ),
                llm_metrics=LLMGenerationMetrics(
                    model_tag="qwen3:4b",
                    raw_response="SELECT COUNT(*) FROM circuits WHERE country = 'Italy';",
                    extracted_sql="SELECT COUNT(*) FROM circuits WHERE country = 'Italy'",
                    wall_time_ms=1200.5,
                    prompt_tokens=210,
                    completion_tokens=14,
                ),
                db_result=DBExecutionResult(
                    dialect=Dialect.SQLITE,
                    db_id="formula_1",
                    executed_sql="SELECT COUNT(*) FROM circuits WHERE country = 'Italy'",
                    success=True,
                    execution_time_ms=1.2,
                    row_count=1,
                    columns=("COUNT(*)",),
                    rows=[[4]],
                ),
            ),
        ),
        final_sql="SELECT COUNT(*) FROM circuits WHERE country = 'Italy'",
        execution_accuracy=True,
        total_wall_time_ms=1202.0,
        total_llm_time_ms=1200.5,
        total_db_time_ms=1.2,
        total_prompt_tokens=210,
        total_completion_tokens=14,
    )
    jsonl_line = record.model_dump_json()
    restored = EvaluationRecord.model_validate_json(jsonl_line)
    assert restored == record


def test_env_settings_and_yaml_config_loading(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PYTHIA_POSTGRES_DB", raising=False)
    dotenv = tmp_path / ".env"
    dotenv.write_text("PYTHIA_POSTGRES_DB=PythiaCustom\nPYTHIA_POSTGRES_PORT=5433\n", encoding="utf-8")
    env = EnvSettings.from_env(dotenv)
    assert env.postgres_db == "PythiaCustom"
    assert env.postgres_port == 5433
    assert "dbname=PythiaCustom" in env.build_postgres_dsn(admin=False)

    cfg_yaml = tmp_path / "exp.yaml"
    cfg_yaml.write_text(
        "experiment_id: sprint1_test\nwarm_repetitions: 5\ninclude_cold_warmup: true\n",
        encoding="utf-8",
    )
    cfg = ExperimentConfig.from_yaml(cfg_yaml)
    assert cfg.experiment_id == "sprint1_test"
    assert cfg.warm_repetitions == 5
    assert cfg.include_cold_warmup is True
    assert cfg.seed == 42
