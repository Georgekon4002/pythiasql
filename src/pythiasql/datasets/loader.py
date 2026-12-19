"""Unified loader for the frozen benchmark manifests and their database files.

Manifests live in `data/manifests/` (committed). Raw databases live in `data/raw/`
(git-ignored, prepared by `scripts/setup_datasets.py`).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from pythiasql.contracts import BenchmarkItem, DatasetName, Dialect

MANIFEST_FILES: dict[DatasetName, str] = {
    DatasetName.BIRD_MINIDEV: "bird_minidev_150.json",
    DatasetName.SPIDER_DEV: "spider_dev_100.json",
}

# Location of each dataset's SQLite files under `data/raw/`: <root>/<db_id>/<db_id>.sqlite
SQLITE_DB_ROOTS: dict[DatasetName, Path] = {
    DatasetName.BIRD_MINIDEV: Path("bird_minidev") / "dev_databases",
    DatasetName.SPIDER_DEV: Path("spider") / "database",
    DatasetName.CUSTOM_FORMULA1: Path("bird_minidev") / "dev_databases",
}


def default_manifests_dir(data_dir: Path = Path("data")) -> Path:
    return data_dir / "manifests"


def load_manifest(path: Path) -> list[BenchmarkItem]:
    """Parse a manifest file and validate every item against the `BenchmarkItem` contract."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    items = [BenchmarkItem.model_validate(raw) for raw in payload["items"]]
    seen: set[str] = set()
    for item in items:
        if item.item_id in seen:
            raise ValueError(f"Duplicate item_id '{item.item_id}' in {path}.")
        seen.add(item.item_id)
    return items


def load_benchmark(
    dataset: DatasetName,
    *,
    dialect: Dialect | None = None,
    data_dir: Path = Path("data"),
) -> list[BenchmarkItem]:
    """Load one dataset's frozen manifest, optionally keeping a single dialect."""
    if dataset not in MANIFEST_FILES:
        raise KeyError(f"No frozen manifest registered for dataset '{dataset.value}'.")
    items = load_manifest(default_manifests_dir(data_dir) / MANIFEST_FILES[dataset])
    if dialect is not None:
        items = [item for item in items if item.dialect == dialect]
    return items


def sqlite_db_path(dataset: DatasetName, db_id: str, *, data_dir: Path = Path("data")) -> Path:
    """Return the expected SQLite file path for `db_id` of `dataset`."""
    return data_dir / "raw" / SQLITE_DB_ROOTS[dataset] / db_id / f"{db_id}.sqlite"


def sqlite_resolver(dataset: DatasetName, *, data_dir: Path = Path("data")) -> Callable[[str], Path]:
    """Return a `db_id -> Path` resolver suitable for `SQLiteAdapter(db_resolver=...)`."""
    return lambda db_id: sqlite_db_path(dataset, db_id, data_dir=data_dir)
