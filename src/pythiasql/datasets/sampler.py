"""Deterministic (SEED = 42) stratified sampling and frozen manifest generation.

The two public builders turn the raw upstream benchmark JSON files into lists of
`BenchmarkItem` contracts:

- `build_bird_items`: BIRD Mini-Dev, stratified by difficulty (simple / moderate /
  challenging). Every sampled question is emitted twice, once per dialect, with the
  same `question_id` so SQLite and PostgreSQL results can be paired (McNemar).
- `build_spider_items`: Spider 1.0 Dev, stratified across its 20 dev databases
  (SQLite only).

`write_manifest` serializes the result so that re-running the sampler produces a
byte-identical file (no timestamps, fixed key order, LF line endings).
"""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Callable, Hashable, Iterable, Sequence
from pathlib import Path
from typing import Any, TypeVar

from pythiasql import DEFAULT_SEED
from pythiasql.contracts import BenchmarkItem, DatasetName, Dialect, Difficulty

T = TypeVar("T")

MANIFEST_FORMAT_VERSION = 1

_BIRD_DIFFICULTY = {
    "simple": Difficulty.SIMPLE,
    "moderate": Difficulty.MODERATE,
    "challenging": Difficulty.CHALLENGING,
}

_DIALECT_TAG = {Dialect.SQLITE: "sqlite", Dialect.POSTGRESQL: "pg"}


def allocate_proportional(
    stratum_sizes: dict[str, int],
    total: int,
    *,
    min_per_stratum: int = 0,
) -> dict[str, int]:
    """Split `total` draws across strata proportionally to their sizes.

    Uses the largest-remainder (Hamilton) method. Ties are broken by stratum name so
    the result never depends on dict ordering. `min_per_stratum` guarantees every
    stratum is represented before the remainder is shared out proportionally.
    """
    population = sum(stratum_sizes.values())
    if total > population:
        raise ValueError(f"Cannot draw {total} items from a population of {population}.")
    if min_per_stratum * len(stratum_sizes) > total:
        raise ValueError(
            f"min_per_stratum={min_per_stratum} over {len(stratum_sizes)} strata exceeds total={total}."
        )

    allocation = {name: min(min_per_stratum, size) for name, size in stratum_sizes.items()}
    remaining = total - sum(allocation.values())
    spare = {name: stratum_sizes[name] - allocation[name] for name in stratum_sizes}
    spare_total = sum(spare.values())
    if remaining == 0 or spare_total == 0:
        return allocation

    quotas = {name: remaining * spare[name] / spare_total for name in spare}
    for name, quota in quotas.items():
        allocation[name] += int(quota)

    leftover = total - sum(allocation.values())
    # Largest fractional remainder first; stratum name breaks ties deterministically.
    order = sorted(quotas, key=lambda n: (-(quotas[n] - int(quotas[n])), n))
    for name in order:
        if leftover == 0:
            break
        if allocation[name] < stratum_sizes[name]:
            allocation[name] += 1
            leftover -= 1
    return allocation


def stratified_sample(
    records: Iterable[T],
    *,
    stratum_of: Callable[[T], str],
    sort_key: Callable[[T], Hashable],
    total: int,
    seed: int = DEFAULT_SEED,
    min_per_stratum: int = 0,
) -> list[T]:
    """Draw `total` records, stratified by `stratum_of`, reproducibly for a given `seed`.

    Records are sorted by `sort_key` inside each stratum before drawing, and strata are
    visited in sorted order, so the input order of `records` never affects the output.
    The returned list is sorted by `sort_key`.
    """
    groups: dict[str, list[T]] = {}
    for record in records:
        groups.setdefault(stratum_of(record), []).append(record)
    for members in groups.values():
        members.sort(key=sort_key)

    allocation = allocate_proportional(
        {name: len(members) for name, members in groups.items()},
        total,
        min_per_stratum=min_per_stratum,
    )

    rng = random.Random(seed)
    sampled: list[T] = []
    for name in sorted(groups):
        sampled.extend(rng.sample(groups[name], allocation[name]))
    sampled.sort(key=sort_key)
    return sampled


def _clean_evidence(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _index_bird_pair(
    sqlite_records: Sequence[dict[str, Any]],
    postgresql_records: Sequence[dict[str, Any]],
) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    sqlite_by_id = {int(r["question_id"]): r for r in sqlite_records}
    pg_by_id = {int(r["question_id"]): r for r in postgresql_records}
    if set(pg_by_id) != set(sqlite_by_id):
        missing_pg = sorted(set(sqlite_by_id) - set(pg_by_id))[:10]
        missing_sqlite = sorted(set(pg_by_id) - set(sqlite_by_id))[:10]
        raise ValueError(
            "BIRD SQLite and PostgreSQL question sets differ "
            f"(missing in PG: {missing_pg}, missing in SQLite: {missing_sqlite})."
        )
    for qid, s_rec in sqlite_by_id.items():
        for field in ("db_id", "difficulty"):
            if s_rec[field] != pg_by_id[qid][field]:
                raise ValueError(f"BIRD question {qid}: field '{field}' differs between SQLite and PostgreSQL.")
    return sqlite_by_id, pg_by_id


def bird_text_mismatches(
    sqlite_records: Sequence[dict[str, Any]],
    postgresql_records: Sequence[dict[str, Any]],
) -> list[int]:
    """Return question IDs whose `question` or `evidence` text differs between the two dialect files.

    Upstream BIRD Mini-Dev edited a few PostgreSQL questions/evidence (typo fixes, extra
    casting hints). Such questions would give the model different inputs per dialect, so
    they are excluded from the paired sample.
    """
    sqlite_by_id, pg_by_id = _index_bird_pair(sqlite_records, postgresql_records)
    return sorted(
        qid
        for qid, s_rec in sqlite_by_id.items()
        if str(s_rec["question"]).strip() != str(pg_by_id[qid]["question"]).strip()
        or _clean_evidence(s_rec.get("evidence")) != _clean_evidence(pg_by_id[qid].get("evidence"))
    )


def build_bird_items(
    sqlite_records: Sequence[dict[str, Any]],
    postgresql_records: Sequence[dict[str, Any]],
    *,
    total: int = 150,
    seed: int = DEFAULT_SEED,
) -> list[BenchmarkItem]:
    """Sample `total` BIRD Mini-Dev questions and emit one SQLite + one PostgreSQL item each.

    `sqlite_records` / `postgresql_records` are the parsed `mini_dev_sqlite.json` and
    `mini_dev_postgresql.json` files, matched by `question_id`. Questions whose text or
    evidence differs between the two files (see `bird_text_mismatches`) are left out, so
    both items of a pair always share the same question and evidence; only gold SQL differs.
    """
    sqlite_by_id, pg_by_id = _index_bird_pair(sqlite_records, postgresql_records)
    excluded = set(bird_text_mismatches(sqlite_records, postgresql_records))
    pool = [rec for qid, rec in sqlite_by_id.items() if qid not in excluded]

    sampled = stratified_sample(
        pool,
        stratum_of=lambda r: str(r["difficulty"]),
        sort_key=lambda r: int(r["question_id"]),
        total=total,
        seed=seed,
    )

    items: list[BenchmarkItem] = []
    for s_rec in sampled:
        qid = int(s_rec["question_id"])
        for dialect, rec in ((Dialect.SQLITE, s_rec), (Dialect.POSTGRESQL, pg_by_id[qid])):
            items.append(
                BenchmarkItem(
                    item_id=f"bird_{_DIALECT_TAG[dialect]}_{qid:04d}",
                    question_id=f"bird_{qid:04d}",
                    dataset=DatasetName.BIRD_MINIDEV,
                    db_id=str(rec["db_id"]),
                    dialect=dialect,
                    question=str(rec["question"]).strip(),
                    evidence=_clean_evidence(rec.get("evidence")),
                    gold_sql=str(rec["SQL"]).strip(),
                    difficulty=_BIRD_DIFFICULTY[str(rec["difficulty"])],
                )
            )
    return items


def build_spider_items(
    dev_records: Sequence[dict[str, Any]],
    *,
    total: int = 100,
    seed: int = DEFAULT_SEED,
    min_per_db: int = 1,
) -> list[BenchmarkItem]:
    """Sample `total` Spider 1.0 Dev questions stratified by `db_id` (SQLite only).

    Spider's `dev.json` has no question IDs, so the 0-based position in that file is
    used as the stable ID (`spider_0042`).
    """
    indexed = list(enumerate(dev_records))
    sampled = stratified_sample(
        indexed,
        stratum_of=lambda pair: str(pair[1]["db_id"]),
        sort_key=lambda pair: pair[0],
        total=total,
        seed=seed,
        min_per_stratum=min_per_db,
    )
    return [
        BenchmarkItem(
            item_id=f"spider_sqlite_{idx:04d}",
            question_id=f"spider_{idx:04d}",
            dataset=DatasetName.SPIDER_DEV,
            db_id=str(rec["db_id"]),
            dialect=Dialect.SQLITE,
            question=str(rec["question"]).strip(),
            evidence=None,
            gold_sql=str(rec["query"]).strip(),
            difficulty=Difficulty.BASELINE,
        )
        for idx, rec in sampled
    ]


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    """Return the hex SHA-256 digest of a file, streamed in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def summarize_items(items: Sequence[BenchmarkItem]) -> dict[str, Any]:
    """Count items per dialect, difficulty and database (sorted keys, for the manifest header)."""

    def count(key: Callable[[BenchmarkItem], str]) -> dict[str, int]:
        out: dict[str, int] = {}
        for item in items:
            out[key(item)] = out.get(key(item), 0) + 1
        return dict(sorted(out.items()))

    return {
        "items": len(items),
        "questions": len({item.question_id for item in items}),
        "by_dialect": count(lambda i: i.dialect.value),
        "by_difficulty": count(lambda i: i.difficulty.value),
        "by_db_id": count(lambda i: i.db_id),
    }


def write_manifest(
    path: Path,
    *,
    dataset: DatasetName,
    items: Sequence[BenchmarkItem],
    seed: int,
    sampling: dict[str, Any],
    sources: dict[str, str],
) -> None:
    """Write a frozen, byte-reproducible manifest JSON file."""
    payload = {
        "manifest_version": MANIFEST_FORMAT_VERSION,
        "dataset": dataset.value,
        "seed": seed,
        "sampling": sampling,
        "sources": dict(sorted(sources.items())),
        "counts": summarize_items(items),
        "items": [item.model_dump(mode="json") for item in items],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    path.write_bytes(text.encode("utf-8"))
