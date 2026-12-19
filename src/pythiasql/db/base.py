"""Abstract database adapter interface for SQLite and PostgreSQL backends."""

from __future__ import annotations

from abc import ABC, abstractmethod

from pythiasql.contracts import DBExecutionResult, Dialect, SchemaMetadata


class DatabaseAdapter(ABC):
    """Common read-only database interface consumed by the Agent and Evaluation layers."""

    @property
    @abstractmethod
    def dialect(self) -> Dialect:
        """Return the SQL dialect handled by this adapter."""

    @abstractmethod
    def get_schema(self, db_id: str) -> SchemaMetadata:
        """Inspect and return deterministic CREATE TABLE DDL + PK/FK metadata for `db_id`."""

    @abstractmethod
    def execute_query(
        self,
        db_id: str,
        sql: str,
        *,
        timeout_seconds: float = 30.0,
        max_rows: int = 10_000,
    ) -> DBExecutionResult:
        """Validate read-only safety and execute `sql` against `db_id` with a hard timeout."""

    def close(self) -> None:
        """Release any held connection pools or resources."""
