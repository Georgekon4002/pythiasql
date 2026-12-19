"""Tests for deterministic stratified sampling, manifest reproducibility, and the manifest loader."""

from __future__ import annotations

from pathlib import Path

import pytest

from pythiasql.contracts import DatasetName, Dialect, Difficulty
from pythiasql.datasets.loader import load_benchmark, load_manifest, sqlite_db_path
from pythiasql.datasets.sampler import (
    allocate_proportional,
    bird_text_mismatches,
    build_bird_items,
    build_spider_items,
    stratified_sample,
    write_manifest,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _bird_records(n: int = 40) -> tuple[list[dict], list[dict]]:
    difficulties = ["simple"] * 12 + ["moderate"] * 20 + ["challenging"] * 8
    sqlite, pg = [], []
    for qid in range(n):
        base = {
            "question_id": 1000 + qid,
            "db_id": f"db_{qid % 3}",
            "question": f"Question {qid}?",
            "evidence": "" if qid % 2 else f"hint {qid}",
            "difficulty": difficulties[qid],
        }
        sqlite.append({**base, "SQL": f"SELECT {qid}"})
        pg.append({**base, "SQL": f"SELECT {qid}::int"})
    return sqlite, pg


def test_allocate_proportional_sums_and_is_proportional() -> None:
    alloc = allocate_proportional({"simple": 148, "moderate": 248, "challenging": 102}, 150)
    assert sum(alloc.values()) == 150
    # 44.58 / 74.70 / 30.72 -> floors 44/74/30, the 2 leftovers go to the largest remainders (.72, .70)
    assert alloc == {"simple": 44, "moderate": 75, "challenging": 31}


def test_allocate_proportional_respects_minimum() -> None:
    alloc = allocate_proportional({"a": 100, "b": 1, "c": 2}, 10, min_per_stratum=1)
    assert sum(alloc.values()) == 10
    assert all(v >= 1 for v in alloc.values())


def test_allocate_proportional_rejects_oversampling() -> None:
    with pytest.raises(ValueError):
        allocate_proportional({"a": 3}, 4)


def test_stratified_sample_ignores_input_order() -> None:
    records = [{"id": i, "s": "x" if i % 3 else "y"} for i in range(60)]
    kwargs = dict(stratum_of=lambda r: r["s"], sort_key=lambda r: r["id"], total=20, seed=42)
    first = stratified_sample(records, **kwargs)
    second = stratified_sample(list(reversed(records)), **kwargs)
    assert first == second
    assert len(first) == 20
    assert [r["id"] for r in first] == sorted(r["id"] for r in first)


def test_stratified_sample_changes_with_seed() -> None:
    records = [{"id": i, "s": "x"} for i in range(100)]
    kwargs = dict(stratum_of=lambda r: r["s"], sort_key=lambda r: r["id"], total=10)
    assert stratified_sample(records, seed=1, **kwargs) != stratified_sample(records, seed=2, **kwargs)


def test_build_bird_items_pairs_dialects() -> None:
    sqlite, pg = _bird_records()
    items = build_bird_items(sqlite, pg, total=10, seed=42)
    assert len(items) == 20
    by_dialect = {d: [i for i in items if i.dialect == d] for d in Dialect}
    assert [i.question_id for i in by_dialect[Dialect.SQLITE]] == [i.question_id for i in by_dialect[Dialect.POSTGRESQL]]
    pg_item = by_dialect[Dialect.POSTGRESQL][0]
    assert pg_item.item_id.startswith("bird_pg_")
    assert pg_item.gold_sql.endswith("::int")
    assert {i.difficulty for i in items} <= {Difficulty.SIMPLE, Difficulty.MODERATE, Difficulty.CHALLENGING}
    assert all(i.evidence is None or i.evidence.startswith("hint") for i in items)


def test_build_bird_items_excludes_text_mismatches() -> None:
    sqlite, pg = _bird_records()
    pg[5] = {**pg[5], "question": "A different wording?"}
    pg[7] = {**pg[7], "evidence": "extra cast hint"}
    assert bird_text_mismatches(sqlite, pg) == [1005, 1007]
    items = build_bird_items(sqlite, pg, total=38, seed=42)
    assert {"bird_1005", "bird_1007"}.isdisjoint({i.question_id for i in items})


def test_build_bird_items_rejects_unpaired_questions() -> None:
    sqlite, pg = _bird_records()
    with pytest.raises(ValueError):
        build_bird_items(sqlite, pg[:-1], total=10)


def test_build_spider_items_covers_every_db() -> None:
    records = [{"db_id": f"db_{i % 20}", "question": f"q{i}", "query": f"SELECT {i}"} for i in range(400)]
    items = build_spider_items(records, total=100, seed=42)
    assert len(items) == 100
    assert len({i.db_id for i in items}) == 20
    assert all(i.dialect == Dialect.SQLITE and i.item_id.startswith("spider_sqlite_") for i in items)


def test_write_manifest_is_byte_reproducible_and_loadable(tmp_path: Path) -> None:
    sqlite, pg = _bird_records()
    paths = []
    for name in ("a.json", "b.json"):
        path = tmp_path / name
        write_manifest(
            path,
            dataset=DatasetName.BIRD_MINIDEV,
            items=build_bird_items(sqlite, pg, total=10, seed=42),
            seed=42,
            sampling={"method": "test"},
            sources={"x.json": "abc"},
        )
        paths.append(path)
    assert paths[0].read_bytes() == paths[1].read_bytes()
    assert b"\r\n" not in paths[0].read_bytes()
    assert len(load_manifest(paths[0])) == 20


def test_sqlite_db_path_layout() -> None:
    path = sqlite_db_path(DatasetName.SPIDER_DEV, "pets_1", data_dir=Path("data"))
    assert path.as_posix() == "data/raw/spider/database/pets_1/pets_1.sqlite"


@pytest.mark.parametrize(
    ("dataset", "items", "questions"),
    [(DatasetName.BIRD_MINIDEV, 300, 150), (DatasetName.SPIDER_DEV, 100, 100)],
)
def test_committed_manifests_are_complete(dataset: DatasetName, items: int, questions: int) -> None:
    loaded = load_benchmark(dataset, data_dir=REPO_ROOT / "data")
    assert len(loaded) == items
    assert len({i.question_id for i in loaded}) == questions
    if dataset == DatasetName.BIRD_MINIDEV:
        sqlite_ids = [i.question_id for i in loaded if i.dialect == Dialect.SQLITE]
        pg_ids = [i.question_id for i in loaded if i.dialect == Dialect.POSTGRESQL]
        assert sqlite_ids == pg_ids
