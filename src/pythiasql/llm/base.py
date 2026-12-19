"""Abstract LLM client interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

from pythiasql.contracts import LLMGenerationMetrics, ModelSpec, PromptPayload


class LLMClient(ABC):
    """Common local LLM generation interface."""

    @abstractmethod
    def verify_model(self, model_spec: ModelSpec) -> str:
        """Confirm model is installed locally and return its resolved digest prefix."""

    @abstractmethod
    def generate_sql(
        self,
        model_spec: ModelSpec,
        prompt: PromptPayload,
        *,
        keep_alive: str | int = "30m",
    ) -> LLMGenerationMetrics:
        """Invoke the LLM deterministically and return SQL + timing/token telemetry."""

    @abstractmethod
    def unload_model(self, model_spec: ModelSpec) -> None:
        """Evict model weights from memory (`keep_alive=0`) to prepare a true cold-start run."""
