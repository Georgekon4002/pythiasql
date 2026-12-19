"""Ollama Python SDK integration for Qwen3 (4B) and Phi-4-mini (3.8B)."""

from __future__ import annotations

import time
from typing import Any

import ollama

from pythiasql.agent.extractor import extract_sql_from_response
from pythiasql.contracts import LLMGenerationMetrics, ModelSpec, PromptPayload
from pythiasql.llm.base import LLMClient


def _ns_to_ms(ns_val: int | float | None) -> float:
    if not ns_val:
        return 0.0
    return round(float(ns_val) / 1_000_000.0, 3)


class OllamaClient(LLMClient):
    """Deterministic Ollama adapter capturing wall-clock, prefill/eval durations, and tokens."""

    def __init__(self, host: str = "http://127.0.0.1:11434", timeout_seconds: float = 600.0) -> None:
        self._host = host
        self._client = ollama.Client(host=host, timeout=timeout_seconds)
        self._digest_cache: dict[str, str] = {}

    def list_local_models(self) -> dict[str, str]:
        """Return mapping of local model name -> 12-char digest prefix."""
        resp = self._client.list()
        models_raw = getattr(resp, "models", None) or resp.get("models", [])
        catalog: dict[str, str] = {}
        for entry in models_raw:
            name = getattr(entry, "model", None) or getattr(entry, "name", None) or entry.get("name", "")
            digest = getattr(entry, "digest", None) or entry.get("digest", "")
            short_digest = str(digest)[:12] if digest else ""
            if name:
                catalog[str(name)] = short_digest
        return catalog

    def verify_model(self, model_spec: ModelSpec) -> str:
        if model_spec.ollama_tag in self._digest_cache:
            return self._digest_cache[model_spec.ollama_tag]

        catalog = self.list_local_models()
        resolved_digest: str | None = catalog.get(model_spec.ollama_tag)
        if resolved_digest is None and ":" not in model_spec.ollama_tag:
            resolved_digest = catalog.get(f"{model_spec.ollama_tag}:latest")

        if resolved_digest is None:
            available = ", ".join(sorted(catalog.keys())) or "<none>"
            raise RuntimeError(
                f"Required Ollama model '{model_spec.ollama_tag}' is not installed locally. "
                f"Installed models: {available}"
            )

        self._digest_cache[model_spec.ollama_tag] = resolved_digest
        return resolved_digest

    def unload_model(self, model_spec: ModelSpec) -> None:
        """Send an empty keep_alive=0 request so Ollama evicts model weights from RAM."""
        self._client.generate(
            model=model_spec.ollama_tag,
            prompt="",
            keep_alive=0,
        )

    def generate_sql(
        self,
        model_spec: ModelSpec,
        prompt: PromptPayload,
        *,
        keep_alive: str | int = "30m",
    ) -> LLMGenerationMetrics:
        digest = self.verify_model(model_spec)

        messages = [
            {"role": "system", "content": prompt.system_prompt},
            {"role": "user", "content": prompt.user_prompt},
        ]
        options: dict[str, Any] = {
            "temperature": model_spec.temperature,
            "seed": model_spec.seed,
            "num_ctx": model_spec.num_ctx,
            "num_predict": model_spec.num_predict,
        }

        chat_kwargs: dict[str, Any] = {
            "model": model_spec.ollama_tag,
            "messages": messages,
            "options": options,
            "keep_alive": keep_alive,
            "stream": False,
        }
        if model_spec.supports_thinking:
            chat_kwargs["think"] = model_spec.think

        start_ns = time.perf_counter_ns()
        response = self._client.chat(**chat_kwargs)
        wall_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 3)

        msg = getattr(response, "message", None)
        if msg is not None:
            raw_content = getattr(msg, "content", "") or ""
            native_thinking = getattr(msg, "thinking", None)
        else:
            msg_dict = response.get("message", {})
            raw_content = msg_dict.get("content", "") or ""
            native_thinking = msg_dict.get("thinking")

        extracted = extract_sql_from_response(
            raw_content,
            external_thinking=native_thinking,
        )

        load_ns = getattr(response, "load_duration", None) or (
            response.get("load_duration") if isinstance(response, dict) else 0
        )
        prompt_eval_ns = getattr(response, "prompt_eval_duration", None) or (
            response.get("prompt_eval_duration") if isinstance(response, dict) else 0
        )
        eval_ns = getattr(response, "eval_duration", None) or (
            response.get("eval_duration") if isinstance(response, dict) else 0
        )
        prompt_tokens = int(
            getattr(response, "prompt_eval_count", None)
            or (response.get("prompt_eval_count") if isinstance(response, dict) else 0)
            or 0
        )
        completion_tokens = int(
            getattr(response, "eval_count", None)
            or (response.get("eval_count") if isinstance(response, dict) else 0)
            or 0
        )

        eval_sec = float(eval_ns) / 1_000_000_000.0 if eval_ns else 0.0
        tok_per_sec = round(completion_tokens / eval_sec, 2) if eval_sec > 0 else 0.0

        return LLMGenerationMetrics(
            model_tag=model_spec.ollama_tag,
            model_digest=digest,
            raw_response=raw_content,
            extracted_sql=extracted.sql,
            thinking_trace=extracted.thinking_trace,
            wall_time_ms=wall_ms,
            load_duration_ms=_ns_to_ms(load_ns),
            prompt_eval_duration_ms=_ns_to_ms(prompt_eval_ns),
            eval_duration_ms=_ns_to_ms(eval_ns),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            tokens_per_second=tok_per_sec,
            think_enabled=bool(model_spec.supports_thinking and model_spec.think),
            temperature=model_spec.temperature,
            seed=model_spec.seed,
        )
