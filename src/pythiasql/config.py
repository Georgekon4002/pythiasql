"""Configuration management for PythiaSQL environment and experiments."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from pythiasql import DEFAULT_SEED
from pythiasql.contracts import Dialect, ModelSpec, PromptMethod


def load_dotenv_file(dotenv_path: Path | None = None) -> dict[str, str]:
    """Minimal dependency-free .env loader that populates unset os.environ keys."""
    path = dotenv_path or Path(".env")
    loaded: dict[str, str] = {}
    if not path.is_file():
        return loaded
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key:
            loaded[key] = value
            os.environ.setdefault(key, value)
    return loaded


class EnvSettings(BaseModel):
    """Runtime connection and directory settings loaded from environment / .env."""

    model_config = ConfigDict(frozen=True)

    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    postgres_db: str = "Pythia"
    postgres_admin_user: str = "postgres"
    postgres_admin_password: str = "changeme"
    postgres_reader_user: str = "pythia_reader"
    postgres_reader_password: str = "pythia_readonly_local"
    ollama_host: str = "http://127.0.0.1:11434"
    data_dir: Path = Path("data")

    @classmethod
    def from_env(cls, dotenv_path: Path | None = None) -> EnvSettings:
        load_dotenv_file(dotenv_path)
        return cls(
            postgres_host=os.getenv("PYTHIA_POSTGRES_HOST", "127.0.0.1"),
            postgres_port=int(os.getenv("PYTHIA_POSTGRES_PORT", "5432")),
            postgres_db=os.getenv("PYTHIA_POSTGRES_DB", "Pythia"),
            postgres_admin_user=os.getenv("PYTHIA_POSTGRES_ADMIN_USER", "postgres"),
            postgres_admin_password=os.getenv("PYTHIA_POSTGRES_ADMIN_PASSWORD", "changeme"),
            postgres_reader_user=os.getenv("PYTHIA_POSTGRES_READER_USER", "pythia_reader"),
            postgres_reader_password=os.getenv("PYTHIA_POSTGRES_READER_PASSWORD", "pythia_readonly_local"),
            ollama_host=os.getenv("PYTHIA_OLLAMA_HOST", "http://127.0.0.1:11434"),
            data_dir=Path(os.getenv("PYTHIA_DATA_DIR", "data")),
        )

    def build_postgres_dsn(self, *, admin: bool = False) -> str:
        user = self.postgres_admin_user if admin else self.postgres_reader_user
        password = self.postgres_admin_password if admin else self.postgres_reader_password
        return (
            f"host={self.postgres_host} "
            f"port={self.postgres_port} "
            f"dbname={self.postgres_db} "
            f"user={user} "
            f"password={password}"
        )


DEFAULT_LLMSQL1_MODELS: tuple[ModelSpec, ...] = (
    ModelSpec(
        alias="qwen3_4b",
        ollama_tag="qwen3:4b-instruct",
        expected_digest="0edcdef34593",
        quantization="Q4_K_M",
        supports_thinking=True,
        think=False,
        temperature=0.0,
        seed=DEFAULT_SEED,
        num_ctx=4096,
        num_predict=512,
    ),
    ModelSpec(
        alias="phi4_mini",
        ollama_tag="phi4-mini:latest",
        expected_digest="78fad5d182a7",
        quantization="Q4_K_M",
        supports_thinking=False,
        think=False,
        temperature=0.0,
        seed=DEFAULT_SEED,
        num_ctx=4096,
        num_predict=512,
    ),
)


class ExperimentConfig(BaseModel):
    """Declarative YAML configuration for an experimental or timing run."""

    model_config = ConfigDict(frozen=True)

    experiment_id: str
    description: str = ""
    seed: int = DEFAULT_SEED
    models: tuple[ModelSpec, ...] = DEFAULT_LLMSQL1_MODELS
    dialects: tuple[Dialect, ...] = (Dialect.SQLITE, Dialect.POSTGRESQL)
    methods: tuple[PromptMethod, ...] = (PromptMethod.ZERO_SHOT, PromptMethod.SELF_CORRECTION)
    query_timeout_seconds: float = 30.0
    max_result_rows: int = 10_000
    warm_repetitions: int = Field(default=1, ge=1)
    include_cold_warmup: bool = False
    keep_alive: str = "30m"

    @classmethod
    def from_yaml(cls, path: Path) -> ExperimentConfig:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        return cls.model_validate(raw)
