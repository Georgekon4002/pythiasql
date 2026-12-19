"""Download, extract, checksum and import BIRD Mini-Dev + Spider 1.0 Dev; build frozen manifests.

Steps (run all by default, or pick some with --steps):
    download   Fetch the upstream archives into data/raw/_archives/ (skipped if present).
    extract    Unpack only what PythiaSQL needs into data/raw/bird_minidev/ and data/raw/spider/.
    checksums  Record SHA-256 of archives and source JSON files in data/manifests/raw_sources.json.
    postgres   Import the BIRD PostgreSQL dump into database `Pythia`, one schema per db_id.
    manifests  Build data/manifests/bird_minidev_150.json and spider_dev_100.json (SEED = 42).
    verify     Check that every manifest db_id has its SQLite file and (BIRD) PostgreSQL schema.

Usage:
    python scripts/setup_datasets.py
    python scripts/setup_datasets.py --steps manifests verify
    python scripts/setup_datasets.py --steps postgres --force
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sqlite3
import sys
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pythiasql import DEFAULT_SEED
from pythiasql.config import EnvSettings
from pythiasql.contracts import DatasetName
from pythiasql.datasets.loader import MANIFEST_FILES, load_benchmark, sqlite_db_path
from pythiasql.datasets.sampler import (
    bird_text_mismatches,
    build_bird_items,
    build_spider_items,
    sha256_file,
    write_manifest,
)

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
ARCHIVE_DIR = RAW_DIR / "_archives"
MANIFEST_DIR = DATA_DIR / "manifests"
BIRD_DIR = RAW_DIR / "bird_minidev"
SPIDER_DIR = RAW_DIR / "spider"
BIRD_PG_DUMP = BIRD_DIR / "postgresql" / "BIRD_dev.sql"

ARCHIVES = {
    "minidev.zip": "https://bird-bench.oss-cn-beijing.aliyuncs.com/minidev.zip",
    "spider.zip": (
        "https://drive.usercontent.google.com/download"
        "?id=1403EGqzIDoHMdQF4c9Bkyl7dZLZ5Wt6J&export=download&confirm=t"
    ),
}

BIRD_SAMPLE_SIZE = 150
SPIDER_SAMPLE_SIZE = 100
STAGING_SCHEMA = "bird_staging"
ALL_STEPS = ("download", "extract", "checksums", "postgres", "manifests", "verify")


# --------------------------------------------------------------------------- download


def step_download() -> None:
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    for name, url in ARCHIVES.items():
        target = ARCHIVE_DIR / name
        if target.is_file() and target.stat().st_size > 0:
            print(f"[SKIP] {name} already downloaded ({target.stat().st_size:,} bytes).")
            continue
        print(f"[..] Downloading {name} ...")
        tmp = target.with_suffix(".part")
        with urllib.request.urlopen(url) as response, tmp.open("wb") as fh:
            shutil.copyfileobj(response, fh, length=1 << 20)
        tmp.replace(target)
        print(f"[OK] {name}: {target.stat().st_size:,} bytes.")


# --------------------------------------------------------------------------- extract


def _safe_extract(zf: zipfile.ZipFile, member: zipfile.ZipInfo, dest: Path) -> None:
    """Extract one archive member to `dest` (skipped if already extracted with the same size)."""
    if dest.exists() and dest.stat().st_size == member.file_size:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zf.open(member) as src, dest.open("wb") as out:
        shutil.copyfileobj(src, out, length=1 << 20)


def _member_relpath(name: str, prefix: str) -> PurePosixPath | None:
    if not name.startswith(prefix) or name.endswith("/"):
        return None
    rel = PurePosixPath(name[len(prefix):])
    if rel.name == ".DS_Store":
        return None
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError(f"Refusing suspicious archive member: {name}")
    return rel


def step_extract() -> None:
    bird_zip = ARCHIVE_DIR / "minidev.zip"
    spider_zip = ARCHIVE_DIR / "spider.zip"
    for path in (bird_zip, spider_zip):
        if not path.is_file():
            raise FileNotFoundError(f"{path} is missing: run the 'download' step first.")

    # BIRD Mini-Dev: question files, SQLite databases, PostgreSQL dump (MySQL files are skipped).
    bird_keep_files = {
        "mini_dev_sqlite.json",
        "mini_dev_postgresql.json",
        "mini_dev_sqlite_gold.sql",
        "mini_dev_postgresql_gold.sql",
        "dev_tables.json",
    }
    count = 0
    with zipfile.ZipFile(bird_zip) as zf:
        for member in zf.infolist():
            rel = _member_relpath(member.filename, "minidev/MINIDEV/")
            if rel is not None and (str(rel) in bird_keep_files or rel.parts[0] == "dev_databases"):
                _safe_extract(zf, member, BIRD_DIR / rel)
                count += 1
            rel = _member_relpath(member.filename, "minidev/MINIDEV_postgresql/")
            if rel is not None:
                _safe_extract(zf, member, BIRD_DIR / "postgresql" / rel)
                count += 1
    print(f"[OK] BIRD Mini-Dev: {count} files under {BIRD_DIR.relative_to(ROOT)}.")

    # Spider 1.0: dev questions, schemas, and only the 20 dev databases.
    with zipfile.ZipFile(spider_zip) as zf:
        dev_records = json.loads(zf.read("spider_data/dev.json").decode("utf-8"))
        dev_db_ids = {rec["db_id"] for rec in dev_records}
        count = 0
        for member in zf.infolist():
            rel = _member_relpath(member.filename, "spider_data/")
            if rel is None:
                continue
            keep = str(rel) in {"dev.json", "tables.json", "dev_gold.sql", "README.txt"} or (
                len(rel.parts) >= 3 and rel.parts[0] == "database" and rel.parts[1] in dev_db_ids
            )
            if keep:
                _safe_extract(zf, member, SPIDER_DIR / rel)
                count += 1
    print(f"[OK] Spider 1.0 Dev: {count} files ({len(dev_db_ids)} dev databases) under {SPIDER_DIR.relative_to(ROOT)}.")


# --------------------------------------------------------------------------- checksums


def step_checksums() -> None:
    tracked = [
        ARCHIVE_DIR / "minidev.zip",
        ARCHIVE_DIR / "spider.zip",
        BIRD_DIR / "mini_dev_sqlite.json",
        BIRD_DIR / "mini_dev_postgresql.json",
        BIRD_DIR / "dev_tables.json",
        BIRD_PG_DUMP,
        SPIDER_DIR / "dev.json",
        SPIDER_DIR / "tables.json",
    ]
    tracked += sorted((BIRD_DIR / "dev_databases").glob("*/*.sqlite"))
    tracked += sorted((SPIDER_DIR / "database").glob("*/*.sqlite"))

    checksums: dict[str, dict[str, object]] = {}
    for path in tracked:
        if not path.is_file():
            raise FileNotFoundError(f"{path} is missing: run the 'extract' step first.")
        rel = path.relative_to(RAW_DIR).as_posix()
        checksums[rel] = {"bytes": path.stat().st_size, "sha256": sha256_file(path)}
        print(f"  {checksums[rel]['sha256'][:16]}  {rel}")

    payload = {
        "description": "SHA-256 checksums of the upstream benchmark files under data/raw/ (git-ignored).",
        "download_urls": ARCHIVES,
        "files": checksums,
    }
    out = MANIFEST_DIR / "raw_sources.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes((json.dumps(payload, indent=2) + "\n").encode("utf-8"))
    print(f"[OK] Wrote {out.relative_to(ROOT)} ({len(checksums)} files).")


# --------------------------------------------------------------------------- postgres


def _bird_tables_by_db() -> dict[str, set[str]]:
    """Map each BIRD db_id to the lower-cased names of its tables (from dev_tables.json)."""
    tables = json.loads((BIRD_DIR / "dev_tables.json").read_text(encoding="utf-8"))
    return {entry["db_id"]: {t.lower() for t in entry["table_names_original"]} for entry in tables}


_SKIP_STATEMENT = re.compile(
    r"^(ALTER\s+\S+.*\s+OWNER\s+TO\s|GRANT\s|REVOKE\s|SELECT\s+pg_catalog\.set_config\('search_path')",
    re.IGNORECASE | re.DOTALL,
)


def _iter_dump(cur, dump_path: Path) -> tuple[int, int]:
    """Replay a plain-format pg_dump into STAGING_SCHEMA. Returns (statements, copied rows)."""
    statements = rows = 0
    buffer: list[str] = []
    with dump_path.open("rb") as fh:
        for raw in fh:
            line = raw.decode("utf-8")
            if not buffer and (not line.strip() or line.startswith("--")):
                continue
            buffer.append(line)
            if not line.rstrip().endswith(";"):
                continue
            stmt = "".join(buffer).strip()
            buffer.clear()
            if _SKIP_STATEMENT.match(stmt):
                continue
            stmt = stmt.replace("public.", f"{STAGING_SCHEMA}.")
            if stmt.upper().startswith("COPY ") and stmt.rstrip(";").rstrip().upper().endswith("FROM STDIN"):
                with cur.copy(stmt) as copy:
                    for data in fh:
                        if data in (b"\\.\n", b"\\.\r\n"):
                            break
                        copy.write(data)
                        rows += 1
            else:
                cur.execute(stmt)
            statements += 1
            if statements % 50 == 0:
                print(f"  ... {statements} statements, {rows:,} rows")
    if buffer:
        raise ValueError("Dump ended in the middle of a statement.")
    return statements, rows


def step_postgres(force: bool) -> None:
    import psycopg
    from psycopg import sql as pgsql

    if not BIRD_PG_DUMP.is_file():
        raise FileNotFoundError(f"{BIRD_PG_DUMP} is missing: run the 'extract' step first.")
    tables_by_db = _bird_tables_by_db()
    owner_of = {table: db for db, tables in tables_by_db.items() for table in tables}

    settings = EnvSettings.from_env(ROOT / ".env")
    with psycopg.connect(settings.build_postgres_dsn(admin=True), connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT table_schema, count(*) FROM information_schema.tables "
                "WHERE table_schema = ANY(%s) GROUP BY table_schema;",
                (sorted(tables_by_db),),
            )
            existing = dict(cur.fetchall())
            complete = all(existing.get(db, 0) == len(t) for db, t in tables_by_db.items())
            if complete and not force:
                print(f"[SKIP] All {len(tables_by_db)} BIRD schemas already loaded in '{settings.postgres_db}' (use --force to reload).")
                return

            print(f"[..] Importing {BIRD_PG_DUMP.name} into '{settings.postgres_db}' (this takes several minutes) ...")
            cur.execute(pgsql.SQL("DROP SCHEMA IF EXISTS {} CASCADE;").format(pgsql.Identifier(STAGING_SCHEMA)))
            cur.execute(pgsql.SQL("CREATE SCHEMA {};").format(pgsql.Identifier(STAGING_SCHEMA)))
            for db_id in sorted(tables_by_db):
                cur.execute(pgsql.SQL("DROP SCHEMA IF EXISTS {} CASCADE;").format(pgsql.Identifier(db_id)))
                cur.execute(pgsql.SQL("CREATE SCHEMA {};").format(pgsql.Identifier(db_id)))

            statements, rows = _iter_dump(cur, BIRD_PG_DUMP)
            print(f"[OK] Replayed {statements} statements, {rows:,} rows.")

            # Move every staged table (with its constraints, indexes and owned sequences) to its db_id schema.
            cur.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = %s ORDER BY table_name;",
                (STAGING_SCHEMA,),
            )
            staged = [r[0] for r in cur.fetchall()]
            unknown = [t for t in staged if t.lower() not in owner_of]
            if unknown:
                raise ValueError(f"Tables in the dump that belong to no BIRD db_id: {unknown}")
            for table in staged:
                cur.execute(
                    pgsql.SQL("ALTER TABLE {}.{} SET SCHEMA {};").format(
                        pgsql.Identifier(STAGING_SCHEMA),
                        pgsql.Identifier(table),
                        pgsql.Identifier(owner_of[table.lower()]),
                    )
                )
            cur.execute(pgsql.SQL("DROP SCHEMA {} CASCADE;").format(pgsql.Identifier(STAGING_SCHEMA)))

            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s;", (settings.postgres_reader_user,))
            if cur.fetchone() is None:
                print(f"[WARN] Role '{settings.postgres_reader_user}' not found: run scripts/setup_postgres.py to grant read access.")
            else:
                for db_id in sorted(tables_by_db):
                    for stmt in (
                        "GRANT USAGE ON SCHEMA {} TO {};",
                        "GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {};",
                    ):
                        cur.execute(
                            pgsql.SQL(stmt).format(
                                pgsql.Identifier(db_id), pgsql.Identifier(settings.postgres_reader_user)
                            )
                        )
        conn.commit()

    per_db = {db: sum(1 for t in staged if owner_of[t.lower()] == db) for db in sorted(tables_by_db)}
    for db_id, n in per_db.items():
        print(f"  {db_id:<28} {n:>2} tables")
    print(f"[OK] BIRD imported into {len(per_db)} schemas of '{settings.postgres_db}'.")


# --------------------------------------------------------------------------- manifests


def _source_hashes(*paths: Path) -> dict[str, str]:
    return {p.relative_to(RAW_DIR).as_posix(): sha256_file(p) for p in paths}


def step_manifests() -> None:
    bird_sqlite = BIRD_DIR / "mini_dev_sqlite.json"
    bird_pg = BIRD_DIR / "mini_dev_postgresql.json"
    spider_dev = SPIDER_DIR / "dev.json"

    sqlite_records = json.loads(bird_sqlite.read_text(encoding="utf-8"))
    pg_records = json.loads(bird_pg.read_text(encoding="utf-8"))
    excluded = bird_text_mismatches(sqlite_records, pg_records)
    bird_items = build_bird_items(sqlite_records, pg_records, total=BIRD_SAMPLE_SIZE, seed=DEFAULT_SEED)
    write_manifest(
        MANIFEST_DIR / MANIFEST_FILES[DatasetName.BIRD_MINIDEV],
        dataset=DatasetName.BIRD_MINIDEV,
        items=bird_items,
        seed=DEFAULT_SEED,
        sampling={
            "method": "proportional stratified by difficulty (largest remainder)",
            "questions": BIRD_SAMPLE_SIZE,
            "dialects": ["sqlite", "postgresql"],
            "population": len(sqlite_records) - len(excluded),
            "excluded_question_ids": excluded,
            "excluded_reason": "question or evidence text differs between mini_dev_sqlite.json and mini_dev_postgresql.json",
        },
        sources=_source_hashes(bird_sqlite, bird_pg),
    )
    print(f"[OK] {MANIFEST_FILES[DatasetName.BIRD_MINIDEV]}: {len(bird_items)} items.")

    spider_items = build_spider_items(
        json.loads(spider_dev.read_text(encoding="utf-8")),
        total=SPIDER_SAMPLE_SIZE,
        seed=DEFAULT_SEED,
        min_per_db=1,
    )
    write_manifest(
        MANIFEST_DIR / MANIFEST_FILES[DatasetName.SPIDER_DEV],
        dataset=DatasetName.SPIDER_DEV,
        items=spider_items,
        seed=DEFAULT_SEED,
        sampling={
            "method": "proportional stratified by db_id, at least 1 per database (largest remainder)",
            "questions": SPIDER_SAMPLE_SIZE,
            "dialects": ["sqlite"],
        },
        sources=_source_hashes(spider_dev),
    )
    print(f"[OK] {MANIFEST_FILES[DatasetName.SPIDER_DEV]}: {len(spider_items)} items.")


# --------------------------------------------------------------------------- verify


def step_verify(check_postgres: bool) -> None:
    problems: list[str] = []
    for dataset in (DatasetName.BIRD_MINIDEV, DatasetName.SPIDER_DEV):
        items = load_benchmark(dataset, data_dir=DATA_DIR)
        for db_id in sorted({i.db_id for i in items}):
            path = sqlite_db_path(dataset, db_id, data_dir=DATA_DIR)
            if not path.is_file():
                problems.append(f"{dataset.value}: missing SQLite file {path}")
                continue
            conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
            try:
                n = conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table';").fetchone()[0]
            finally:
                conn.close()
            if n == 0:
                problems.append(f"{dataset.value}: SQLite file {path} has no tables")
        print(f"[OK] {dataset.value}: {len(items)} items, SQLite files checked.")

    bird = load_benchmark(DatasetName.BIRD_MINIDEV, data_dir=DATA_DIR)
    by_dialect: dict[str, set[str]] = {}
    for item in bird:
        by_dialect.setdefault(item.dialect.value, set()).add(item.question_id)
    if by_dialect.get("sqlite") != by_dialect.get("postgresql"):
        problems.append("bird_minidev: SQLite and PostgreSQL question_id sets differ")
    else:
        print(f"[OK] bird_minidev: {len(by_dialect['sqlite'])} question_ids paired 1:1 across SQLite and PostgreSQL.")

    if check_postgres:
        import psycopg

        settings = EnvSettings.from_env(ROOT / ".env")
        expected = _bird_tables_by_db()
        with psycopg.connect(settings.build_postgres_dsn(admin=False), connect_timeout=5) as conn:
            with conn.cursor() as cur:
                for db_id in sorted({i.db_id for i in bird}):
                    cur.execute(
                        "SELECT lower(table_name) FROM information_schema.tables WHERE table_schema = %s;",
                        (db_id,),
                    )
                    found = {r[0] for r in cur.fetchall()}
                    if found != expected[db_id]:
                        problems.append(
                            f"postgres schema '{db_id}': missing {sorted(expected[db_id] - found)}, "
                            f"unexpected {sorted(found - expected[db_id])}"
                        )
        print("[OK] PostgreSQL schemas checked as the read-only role.")

    if problems:
        for p in problems:
            print(f"[FAIL] {p}", file=sys.stderr)
        raise SystemExit(1)
    print("[OK] Verification passed.")


# --------------------------------------------------------------------------- main


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--steps", nargs="+", choices=ALL_STEPS, default=list(ALL_STEPS))
    parser.add_argument("--force", action="store_true", help="Reload PostgreSQL schemas even if present.")
    parser.add_argument("--skip-postgres", action="store_true", help="Skip the PostgreSQL import and checks.")
    args = parser.parse_args()

    steps = [s for s in ALL_STEPS if s in args.steps]
    if args.skip_postgres:
        steps = [s for s in steps if s != "postgres"]
    for step in steps:
        print(f"\n=== {step} ===")
        if step == "download":
            step_download()
        elif step == "extract":
            step_extract()
        elif step == "checksums":
            step_checksums()
        elif step == "postgres":
            step_postgres(args.force)
        elif step == "manifests":
            step_manifests()
        elif step == "verify":
            step_verify(check_postgres=not args.skip_postgres)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
