"""Closed-loop Text-to-SQL Agent orchestrator supporting Zero-Shot and 1-Retry Self-Correction."""

from __future__ import annotations

import time
from datetime import datetime, timezone

from pythiasql.agent.prompts import build_self_correction_prompt, build_zero_shot_prompt
from pythiasql.contracts import (
    AttemptRecord,
    BenchmarkItem,
    ErrorCategory,
    EvaluationRecord,
    ModelSpec,
    PromptMethod,
)
from pythiasql.db.base import DatabaseAdapter
from pythiasql.evaluation.normalizer import compare_result_sets
from pythiasql.llm.base import LLMClient
from pythiasql.runner.telemetry import ResourceMonitor


class TextToSQLAgent:
    """Modular Text-to-SQL benchmarking agent connecting LLMClient and DatabaseAdapter."""

    def __init__(
        self,
        *,
        llm_client: LLMClient,
        db_adapter: DatabaseAdapter,
        query_timeout_seconds: float = 30.0,
        max_result_rows: int = 10_000,
    ) -> None:
        self._llm = llm_client
        self._db = db_adapter
        self._timeout = query_timeout_seconds
        self._max_rows = max_result_rows

    def evaluate_item(
        self,
        *,
        run_id: str,
        item: BenchmarkItem,
        model_spec: ModelSpec,
        method: PromptMethod,
        keep_alive: str | int = "30m",
        is_cold_run: bool = False,
        repetition_index: int = 1,
        gold_rows_override: list[list[object]] | None = None,
    ) -> EvaluationRecord:
        """Execute one closed-loop item evaluation and compute Execution Accuracy (EX)."""
        if item.dialect != self._db.dialect:
            raise ValueError(
                f"Dialect mismatch: item is {item.dialect.value}, adapter is {self._db.dialect.value}."
            )

        schema = self._db.get_schema(item.db_id)

        # Pre-fetch Gold SQL result set outside the agent timing boundary so gold execution
        # never pollutes the model's measured latency or CPU/RAM telemetry.
        if gold_rows_override is not None:
            gold_rows = gold_rows_override
            gold_ok = True
        else:
            gold_exec = self._db.execute_query(
                item.db_id,
                item.gold_sql,
                timeout_seconds=self._timeout,
                max_rows=self._max_rows,
            )
            gold_ok = gold_exec.success
            gold_rows = gold_exec.rows

        attempts: list[AttemptRecord] = []
        with ResourceMonitor(interval_seconds=0.2) as monitor:
            e2e_start_ns = time.perf_counter_ns()

            # Attempt 1: Zero-Shot generation + controlled RDBMS execution
            prompt_1 = build_zero_shot_prompt(
                schema=schema,
                question=item.question,
                evidence=item.evidence,
            )
            llm_1 = self._llm.generate_sql(model_spec, prompt_1, keep_alive=keep_alive)
            db_1 = self._db.execute_query(
                item.db_id,
                llm_1.extracted_sql,
                timeout_seconds=self._timeout,
                max_rows=self._max_rows,
            )
            attempts.append(
                AttemptRecord(
                    attempt_number=1,
                    prompt=prompt_1,
                    llm_metrics=llm_1,
                    db_result=db_1,
                )
            )

            # Attempt 2 (optional): 1-Retry Self-Correction ONLY when method == SELF_CORRECTION and Attempt 1 failed execution
            if method == PromptMethod.SELF_CORRECTION and not db_1.success:
                err_feedback = f"{db_1.error_type or 'DatabaseError'}: {db_1.error_message or 'Unknown error'}"
                prompt_2 = build_self_correction_prompt(
                    schema=schema,
                    question=item.question,
                    failed_sql=llm_1.extracted_sql or llm_1.raw_response[:500],
                    error_message=err_feedback,
                    evidence=item.evidence,
                )
                llm_2 = self._llm.generate_sql(model_spec, prompt_2, keep_alive=keep_alive)
                db_2 = self._db.execute_query(
                    item.db_id,
                    llm_2.extracted_sql,
                    timeout_seconds=self._timeout,
                    max_rows=self._max_rows,
                )
                attempts.append(
                    AttemptRecord(
                        attempt_number=2,
                        prompt=prompt_2,
                        llm_metrics=llm_2,
                        db_result=db_2,
                    )
                )

            total_wall_ms = round((time.perf_counter_ns() - e2e_start_ns) / 1_000_000.0, 3)

        resources = monitor.snapshot()
        final_attempt = attempts[-1]
        final_db = final_attempt.db_result

        ex_acc: bool | None = None
        err_cat = ErrorCategory.NONE
        if gold_ok:
            if final_db.success:
                ex_acc = compare_result_sets(
                    gold_rows=gold_rows,
                    pred_rows=final_db.rows,
                    gold_sql=item.gold_sql,
                    dialect=item.dialect,
                )
            else:
                ex_acc = False
                if not final_db.is_safe_readonly or final_db.timed_out:
                    err_cat = ErrorCategory.SAFETY_OR_TIMEOUT

        total_llm_ms = round(sum(a.llm_metrics.wall_time_ms for a in attempts), 3)
        total_db_ms = round(sum(a.db_result.execution_time_ms for a in attempts), 3)
        total_prompt_tok = sum(a.llm_metrics.prompt_tokens for a in attempts)
        total_comp_tok = sum(a.llm_metrics.completion_tokens for a in attempts)

        return EvaluationRecord(
            run_id=run_id,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            item_id=item.item_id,
            question_id=item.question_id,
            dataset=item.dataset,
            db_id=item.db_id,
            dialect=item.dialect,
            difficulty=item.difficulty,
            model_alias=model_spec.alias,
            model_tag=model_spec.ollama_tag,
            method=method,
            is_cold_run=is_cold_run,
            repetition_index=repetition_index,
            attempts=tuple(attempts),
            final_sql=final_attempt.llm_metrics.extracted_sql,
            execution_accuracy=ex_acc,
            error_category=err_cat,
            total_wall_time_ms=total_wall_ms,
            total_llm_time_ms=total_llm_ms,
            total_db_time_ms=total_db_ms,
            total_prompt_tokens=total_prompt_tok,
            total_completion_tokens=total_comp_tok,
            resources=resources,
        )
