# Benchmark Datasets (`ISS-06`)

PythiaSQL evaluates on two public benchmarks. Raw files are **not** committed (`data/raw/` is git-ignored); only the frozen sample manifests and the checksums of the upstream files are.

| Dataset | Upstream source | License | Used | Dialects |
| :--- | :--- | :--- | :--- | :--- |
| **BIRD Mini-Dev** | [bird-bench/mini_dev](https://github.com/bird-bench/mini_dev) (`minidev.zip`) | CC BY-SA 4.0 | 150 of 498 questions, 11 databases | SQLite + PostgreSQL |
| **Spider 1.0 Dev** | [Yale LILY Spider](https://yale-lily.github.io/spider) (`spider_data.zip`) | CC BY-SA 4.0 | 100 of 1,034 questions, 20 databases | SQLite |

> Citations: Li et al., *Can LLM Already Serve as a Database Interface? A BIg Bench for Large-Scale Database Grounded Text-to-SQLs* (NeurIPS 2023); Yu et al., *Spider: A Large-Scale Human-Labeled Dataset for Complex and Cross-Domain Semantic Parsing and Text-to-SQL Task* (EMNLP 2018).

## Reproducing the setup

```powershell
python scripts/setup_datasets.py                    # download, extract, checksum, import into PostgreSQL, build manifests, verify
python scripts/setup_datasets.py --skip-postgres    # SQLite only (no PostgreSQL needed)
python scripts/setup_datasets.py --steps manifests  # rebuild the manifests only
```

| Output | Committed | Content |
| :--- | :---: | :--- |
| `data/raw/bird_minidev/` | no | `mini_dev_{sqlite,postgresql}.json`, `dev_tables.json`, `dev_databases/<db_id>/<db_id>.sqlite`, `postgresql/BIRD_dev.sql` |
| `data/raw/spider/` | no | `dev.json`, `tables.json`, `database/<db_id>/<db_id>.sqlite` (the 20 dev databases only) |
| `data/manifests/raw_sources.json` | yes | Download URLs and SHA-256 of every upstream file used |
| `data/manifests/bird_minidev_150.json` | yes | 300 `BenchmarkItem`s (150 questions × 2 dialects) |
| `data/manifests/spider_dev_100.json` | yes | 100 `BenchmarkItem`s |

## PostgreSQL layout

The upstream BIRD PostgreSQL dump puts all 75 tables of the 11 databases into `public`. `setup_datasets.py` replays it into a staging schema and then moves each table into a schema named after its `db_id` inside database `Pythia` (`Pythia.formula_1.races`, `Pythia.financial.loan`, ...). Primary keys, foreign keys and sequences move with their tables. `PostgresAdapter` selects the database with `SET search_path TO <db_id>`, so the unqualified table names in BIRD's PostgreSQL gold SQL resolve unchanged. The read-only role `pythia_reader` is granted `USAGE` + `SELECT` on every schema.

## Sampling (SEED = 42)

Both samples use **proportional stratified sampling** with the largest-remainder method, implemented in `src/pythiasql/datasets/sampler.py`. Records are sorted by ID inside each stratum and strata are visited in name order before drawing with `random.Random(42)`, so the result does not depend on file order. Re-running the sampler produces byte-identical manifests (no timestamps, LF line endings).

- **BIRD Mini-Dev — stratified by difficulty.** 44 simple / 75 moderate / 31 challenging. Each sampled question yields two items with the same `question_id` (`bird_0042`) and dialect-specific `item_id`s (`bird_sqlite_0042`, `bird_pg_0042`), which makes the SQLite-vs-PostgreSQL McNemar test paired.
- **Spider 1.0 Dev — stratified by database.** At least 1 question per dev database, the rest proportional to each database's size. Spider has no question IDs, so the 0-based position in `dev.json` is used (`spider_0042`).

### Excluded BIRD questions

Upstream `mini_dev_postgresql.json` differs from `mini_dev_sqlite.json` in the **question or evidence text** of 11 questions: typo fixes (e.g. *"AustChineseralian Grand Prix"* in the SQLite file) and extra PostgreSQL-only hints such as *"cast the consumption into float"*. Keeping them would give the model different inputs per dialect and confound the dialect comparison, so they are excluded from the sampling pool (489 of 498 remain). Their IDs are listed in the manifest under `sampling.excluded_question_ids`:

`402, 682, 765, 937, 964, 988, 1175, 1476, 1498, 1524, 1526`
