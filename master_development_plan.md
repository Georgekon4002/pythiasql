# PythiaSQL — Master Development Plan & Technical Architecture
**Assignment:** `LLMSQL1` — Comparative Evaluation of Local Text-to-SQL Generation (`Qwen3 4B`, `Phi-4-mini 3.8B`, `SQLite`, `PostgreSQL`)  
**Institution:** National Technical University of Athens (NTUA)  
**Team:** George & Vicky  
**Repository:** https://github.com/Georgekon4002/pythiasql  
**Planning Date:** 7 December 2026 | **Internal Feature & Experiment Freeze:** 10 January 2027 | **Hard Submission Deadline:** 18 January 2027

---

## 1. Executive Summary

### 1.1 What We Are Building
**PythiaSQL** is a reproducible, scientifically rigorous Python benchmarking and evaluation framework for local Text-to-SQL generation under assignment specification **LLMSQL1** ([Instructions.pdf](file:///c:/Users/georg/Desktop/pythiasql/Instructions.pdf)). Rather than an interactive chatbot, PythiaSQL is a controlled experimental harness that:
1. Connects natural-language questions and live relational schemas to two local 4-bit quantized open-weight LLMs (**Qwen3 4B** and **Phi-4-mini 3.8B**) via **Ollama** at deterministic decoding (`temperature = 0`).
2. Compares **Zero-Shot Prompting** against an improved agentic strategy (**Execution-Feedback Self-Correction with 1 Retry**) across two relational database engines with distinct SQL dialects (**SQLite** and **PostgreSQL**).
3. Evaluates **460 benchmark query instances per `(model, method)` configuration** across three datasets:
   - **BIRD Mini-Dev**: 150 difficulty-stratified questions executed on **both SQLite and PostgreSQL** (300 dialect-paired instances).
   - **Spider 1.0 Dev**: 100 stratified baseline questions executed on **SQLite only** (100 instances).
   - **Custom Complex Dataset**: ≥30 original multi-join, nested, aggregation, and window-function questions authored over one BIRD database and validated on **both SQLite and PostgreSQL** (≥60 dialect-paired instances).
4. Produces statistically defensible empirical metrics: **Execution Accuracy (EX)** via normalized result-set equivalence (never SQL string comparison), **10,000-resample Bootstrap 95% Confidence Intervals**, **paired McNemar significance tests**, **multi-run latency distributions (`p50`, `p95`, `p99`, mean/median ± 95% CI across `N = 5` warm runs vs discarded cold start)**, **token throughput**, **CPU/RAM telemetry**, and a **5-category error & SQL dialect analysis**.

### 1.2 Current Project State (Empirical Audit Summary)
Inspection of the local workspace (`c:\Users\georg\Desktop\pythiasql`), Git history (`HEAD` at commit `f467fdc`), and host environment confirms that **foundational workstation setup is operational on George's machine**, while **software engineering implementation has not yet started**:
- **Operational locally:** Windows 11 Home on an **AMD Ryzen 5 7430U** (6 cores / 12 threads, Zen 3 AVX2, 16 GB RAM, 512 GB NVMe SSD — integrated Radeon graphics with 512 MB dedicated VRAM, meaning inference is **CPU-bound**); **Ollama 0.40.21** with `qwen3:4b` (`Q4_K_M`, 2.5 GB) and `phi4-mini:latest` (`Q4_K_M`, 2.5 GB); **PostgreSQL 19.0** (`postgresql-x64-19` running); local `.venv` (**Python 3.14.6**) with `ollama`, `psycopg`, `pandas`, `scipy`, `statsmodels`, `matplotlib`, `pydantic`, and `pytest` pre-installed.
- **Missing in repository:** Zero `.py` source files, no package layout, no root `.gitignore`, no `requirements.txt` / `pyproject.toml` / `Dockerfile`, no benchmark datasets or database loaders, and `phi4-mini/first_response.txt` is currently untracked in Git.

> [!WARNING]
> **Critical Findings Flagged Between Existing Setup and Official Specification ([Instructions.pdf](file:///c:/Users/georg/Desktop/pythiasql/Instructions.pdf)):**
> 1. **`qwen3:4b` Thinking Mode & Default Temperature Trap:** Inspection of `ollama show qwen3:4b` and [first_response.txt](file:///c:/Users/georg/Desktop/pythiasql/qwen3-4b/first_response.txt#L21-L435) reveals that `qwen3:4b` defaults to **`thinking: true`** and **`temperature: 0.6`**. On a trivial 2-table prompt, Qwen3 generated **415 lines (~3,000 tokens) of internal monologue** before emitting a 2-line query. Running 1,840+ queries with unconstrained thinking on CPU would take **60–100+ hours**, violate the mandatory **`temperature = 0`** requirement, and create an apples-to-oranges comparison against non-thinking `phi4-mini`. Our LLM adapter **must** explicitly pass `options={"temperature": 0.0, "seed": 42}` and `think=False` for the primary comparative runs (calibrated first on the mandatory 10-question speed pilot).
> 2. **Markdown Fence Leakage in `phi4-mini`:** In [first_response.txt](file:///c:/Users/georg/Desktop/pythiasql/phi4-mini/first_response.txt#L21-L27), `phi4-mini` ignored *"no markdown"* and emitted ```` ```sql ````. Deterministic SQL extraction and read-only AST validation are mandatory before execution.
> 3. **Single PostgreSQL `Pythia` DB vs Multi-Database BIRD Benchmark:** BIRD Mini-Dev spans **11 distinct databases**. Rather than mixing all tables into `public` inside `Pythia`, we will map each BIRD database to an **isolated PostgreSQL schema inside `Pythia`** (`SET search_path TO <db_id>;`)—preserving your `Pythia` database while preventing table name collisions.
> 4. **Timing Repetitions (`N >= 5`) vs Deterministic `temperature = 0` Compute Budget:** [Instructions.pdf](file:///c:/Users/georg/Desktop/pythiasql/Instructions.pdf) Section 0.5 requires `>= 5` timing runs per measurement while explicitly noting *"Deterministic quality metrics (e.g., accuracy at temperature 0) need not be repeated."* Repeating all ~2,000 LLM calls 5 times on CPU would exceed 100 hours. Instead, we will execute (a) **1 full deterministic pass** over all 460 instances × 2 models × 2 methods for EX accuracy and single-pass telemetry, plus (b) a dedicated **`1 cold + 5 warm` multi-run timing & resource benchmark** over a stratified representative subset (30 instances across complexity tiers and dialects) on a **single canonical machine** (since timings from George's and Vicky's different laptops must never be mixed).
> 5. **Course Title Alignment:** [README.md](file:///c:/Users/georg/Desktop/pythiasql/README.md#L1-L2) lists *"Advanced Topics in Database Systems (9th Semester ECE NTUA)"*, whereas the project brief cites *"Information Systems Analysis and Design / Information Management Systems"*. Confirm the exact header before finalizing the report.

### 1.3 Recommended Implementation Strategy
- **Contract-First Parallelism:** Lock shared Python data contracts (`BenchmarkQuestion`, `SchemaMetadata`, `LLMResponse`, `ExecutionResult`, `EvaluationRecord`) by **Day 3 (Dec 10)** so George (LLM/Agent/Runner/Stats) and Vicky (DB Adapters/Datasets/Gold SQL/EX Normalizer/Error Taxonomy) develop in parallel without merge conflicts.
- **Recommended Improved Method:** **Self-Correction with Execution Feedback (max 1 retry on RDBMS error)**. It directly tests agentic RDBMS integration and SQLite- vs-PostgreSQL dialect recovery while adding only ~25% extra LLM compute (retrying only failed executions) rather than doubling prompt calls on every question.
- **Schedule Discipline:** Reach **100% code, benchmark execution, and draft report completion by 10 January 2027 (Week 5)**, preserving an **8-day safety buffer (11–18 January 2027)** for clean-room reproducibility verification and final submission checks.

---

## 2. Repository & Environment Audit

### 2.1 Verification Scope (Local vs Remote)
- **Inspected Locally (`c:\Users\georg\Desktop\pythiasql`):** Full directory tree, file contents, `.venv` packages, Git commit graph, `git ls-remote origin`, Ollama model manifests, PostgreSQL Windows service, and hardware specifications.
- **Verified Remotely via Git Protocol:** Confirmed `origin` (`https://github.com/Georgekon4002/pythiasql.git`) has a single branch `main` at commit `f467fdc065a555dd9edfecb42ed0caefe890621c` with zero tags or secondary branches.
- **Not Verified Remotely:** GitHub web UI settings (existing GitHub Projects boards, Issues, branch protection rules) because the GitHub CLI (`gh`) is not currently installed on George's machine.

### 2.2 Inventory of Existing Files & Host Setup

| Path / Asset | Status | Audit Findings | Action Plan |
| :--- | :--- | :--- | :--- |
| [Instructions.pdf](file:///c:/Users/georg/Desktop/pythiasql/Instructions.pdf) | Tracked (`f467fdc`) | Official 3-page excerpt (Section 0 p. 2, Section 2 pp. 5–6). Authoritative spec. | **Retain** in `docs/Instructions.pdf` (or root) as immutable reference. |
| [README.md](file:///c:/Users/georg/Desktop/pythiasql/README.md#L1-L2) | Tracked (`27650bc`) | 2-line stub placeholder. | **Expand** into full academic & reproducibility guide in Milestone 5. |
| [first_response.txt](file:///c:/Users/georg/Desktop/pythiasql/qwen3-4b/first_response.txt#L1-L438) | Tracked (`f467fdc`) | Interactive CLI transcript (`qwen3:4b`) on toy `customers`/`orders` schema. Proves Ollama works; exposes 415-line `Thinking...` overhead & `temperature=0.6` default. | **Preserve** untouched under `experiments/preliminary/qwen3-4b/` (or current folder) as Iteration-0 evidence; add unit test reproducing parser stripping of `Thinking...` blocks. |
| [first_response.txt](file:///c:/Users/georg/Desktop/pythiasql/phi4-mini/first_response.txt#L1-L27) | **Untracked** | Interactive CLI transcript (`phi4-mini:latest`) on same toy prompt. Emits unclosed ```` ```sql ```` fence + valid SQLite JOIN/GROUP BY/HAVING query. | **Commit & Preserve** alongside `qwen3-4b/first_response.txt`; add unit test verifying markdown fence stripping. |
| `.venv/` | Local-only (self-ignored via `.venv/.gitignore`) | Python `3.14.6` virtual environment with 39 packages (`ollama 0.6.3`, `psycopg 3.3.9`, `pandas 3.1.1`, `scipy 1.18.1`, `statsmodels 0.15.0`, `matplotlib 3.11.2`, `pydantic 2.14.4`, `pytest 9.2.0`, plus pre-release `wrapt 2.6.0.dev1`). | **Keep local**; export clean cross-machine `pyproject.toml` + `requirements.txt` (excluding `.dev` pre-releases) and add root `.gitignore`. |
| Ollama Models | Local host (`0.40.21`) | `qwen3:4b` (ID `359d7dd4bcda`, 4.0B, `Q4_K_M`, 262K ctx) and `phi4-mini:latest` (ID `78fad5d182a7`, 3.8B, `Q4_K_M`, 131K ctx). | **Record exact digests** in config & Hardware/Software Report so Vicky pulls identical model digests. |
| PostgreSQL `19.0` | Local host (`Running`) | Windows service `postgresql-x64-19` active (`C:\Program Files\PostgreSQL\19\bin`); `psql` not currently in system `PATH`. | Document `PATH` / `.env` connection URI setup (`POSTGRES_DSN`) for both Windows laptops. |

### 2.3 What Is Missing
1. **Repository Infrastructure:** Root `.gitignore`, `.env.example`, `pyproject.toml`, pinned `requirements.txt`, `Dockerfile` / `docker-compose.yml`, and automated `pytest` suite.
2. **Dataset & Schema Infrastructure:** Automated download/checksum scripts for BIRD Mini-Dev (SQLite + PostgreSQL) and Spider 1.0 Dev (SQLite), stratified sampling scripts (`SEED = 42`), PostgreSQL schema loader into `Pythia`, and the ≥30-question dual-dialect Custom Dataset.
3. **Core Framework Modules:** Modular Python package (`src/pythiasql/`) covering LLM client, DB adapters, read-only SQL sanitizer, prompt builders, agent loop, EX comparator, experiment runner with checkpointing, statistical analyzer, and error classifier.

---

## 3. Technical Architecture

### 3.1 System Component & Data-Flow Diagram

```mermaid
flowchart TD
    subgraph Datasets["1. Dataset & Schema Layer (Vicky)"]
        M1["Frozen Manifests (SEED=42): BIRD-150, Spider-100, Custom-30"]
        DB_SQ["SQLite Benchmark DBs (Read-Only URI mode=ro)"]
        DB_PG["PostgreSQL 19 'Pythia' DB (Isolated Schemas + Read-Only Role)"]
    end

    subgraph Agent["2. Agent & Prompt Layer (George)"]
        SI["Schema Inspector (DDL + PK/FK + Types)"]
        PB["Prompt Strategy (Zero-Shot | Execution-Feedback 1-Retry)"]
        EX_SQL["SQL Extractor & AST Safety Gate (SQLGlot Read-Only Check)"]
    end

    subgraph LLMLayer["3. Local LLM Layer (George)"]
        OL["Ollama Adapter (temp=0, seed=42, Qwen3 think=False)"]
        M_QW["qwen3:4b (Q4_K_M, ID: 359d7dd4bcda)"]
        M_PH["phi4-mini:latest (Q4_K_M, ID: 78fad5d182a7)"]
    end

    subgraph EvalLayer["4. Evaluation & Statistics Layer (Shared)"]
        NORM["Result-Set Normalizer (Float/Decimal, Date/ISO, Order/Multiset)"]
        EX_CMP["Execution Accuracy (EX) Comparator"]
        ERR["5-Category Error & Dialect Classifier"]
        STAT["Bootstrap 95% CI, Paired McNemar, Latency p50/p95/p99"]
    end

    subgraph Runner["5. Experiment & Telemetry Layer (George)"]
        RUN["Checkpointed Runner (Closed-Loop, Concurrency=1)"]
        TEL["Telemetry Collector (Wall-Clock ns, Tokens, psutil CPU/RSS)"]
        LOG["Immutable JSONL Logs + Summary CSVs + Plots"]
    end

    M1 --> RUN
    RUN --> SI
    DB_SQ --> SI
    DB_PG --> SI
    SI --> PB
    PB --> OL
    OL --> M_QW
    OL --> M_PH
    OL --> EX_SQL
    EX_SQL --> DB_SQ
    EX_SQL --> DB_PG
    DB_SQ -->|"SQL Error (1-Retry Feedback)"| PB
    DB_PG -->|"SQL Error (1-Retry Feedback)"| PB
    DB_SQ --> NORM
    DB_PG --> NORM
    NORM --> EX_CMP
    EX_CMP --> ERR
    TEL --> LOG
    EX_CMP --> LOG
    ERR --> LOG
    LOG --> STAT
```

### 3.2 Component Responsibilities & Key Engineering Contracts

1. **Dataset Layer (`pythiasql.datasets`) — Owner: Vicky**
   - Loads frozen JSON manifests (`bird_minidev_150.json`, `spider_dev_100.json`, `custom_bird_30.json`) generated once with `SEED = 42`.
   - Exposes every benchmark item through a unified immutable `BenchmarkItem` model (`item_id`, `dataset`, `db_id`, `dialect`, `question`, `evidence`, `gold_sql`, `difficulty`).
   - Preserves BIRD's `evidence` domain hints uniformly across SQLite and PostgreSQL so domain formulas are never lost.

2. **Database Layer (`pythiasql.db`) — Owner: Vicky**
   - Abstract `DatabaseAdapter` protocol implemented by `SQLiteAdapter` and `PostgresAdapter`.
   - **Schema Introspection:** Extracts canonical `CREATE TABLE` DDL (columns, types, `PRIMARY KEY`, `FOREIGN KEY` constraints, and optional 3 sample cell values per column) in deterministic alphabetical/schema order so prompts are 100% reproducible.
   - ** PostgreSQL Isolation inside `Pythia`:** Maps each BIRD `db_id` to schema `Pythia.<db_id>` and sets `SET search_path TO <db_id>;` on connection startup.
   - **Security & Resource Guardrails (Untrusted SQL):**
     - Pre-execution AST check via `sqlglot`: permits **only** a single read-only `SELECT` / `WITH ... SELECT` statement; rejects `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `COPY`, `ATTACH`, `PRAGMA` writes, and multi-statement strings.
     - `SQLiteAdapter`: connects via `file:<path>?mode=ro` (`uri=True`) and enforces a **30-second hard timeout** via `sqlite3.Connection.set_progress_handler`.
     - `PostgresAdapter`: connects as least-privilege `pythia_reader` (`SELECT`-only grants) with session flags `SET default_transaction_read_only = on; SET statement_timeout = '30s';`.

3. **LLM Layer (`pythiasql.llm`) — Owner: George**
   - Unified `LLMClient` wrapping `ollama.Client` (`http://127.0.0.1:11434`).
   - Enforces `options={"temperature": 0.0, "seed": 42, "num_ctx": 8192, "num_predict": 512}` and explicit `think=False` for `qwen3:4b` (configurable via YAML for targeted thinking-mode ablation on the 10-question pilot).
   - Captures Ollama's native nanosecond metrics (`load_duration`, `prompt_eval_duration`, `eval_duration`, `prompt_eval_count`, `eval_count`) alongside Python `time.perf_counter_ns()` wall-clock latency.

4. **Agent & Prompting Layer (`pythiasql.agent`) — Owner: George**
   - **Dialect-Aware Zero-Shot Prompt:** Injects target dialect rules explicitly (`SQLite` vs `PostgreSQL`), canonical DDL schema, external `evidence` (if present), and natural-language question.
   - **Recommended Improved Method — Self-Correction with Execution Feedback (1 Retry):**
     - *Why selected over Few-Shot and Schema Pruning:* Few-shot inflates prompt prefill tokens on every single query (costly on CPU) and risks example-selection bias across dialects; Schema Pruning either doubles LLM calls (if LLM-pruned) or introduces retrieval-recall ceiling errors (if heuristic/embedding-pruned). **Execution-Feedback Self-Correction** invokes a second LLM pass **only when Attempt 1 fails execution or AST validation** (~20–35% of queries), returning the exact SQLite/PostgreSQL diagnostic error message for **at most 1 repair attempt**, directly evaluating cross-dialect error recovery!
   - **Deterministic SQL Sanitizer:** Strips `<think>...</think>` or `Thinking... ...done thinking.` transcripts, unwraps ```` ```sql ... ``` ```` fences, removes leading `SQL:` labels, trims trailing commentary after `;`, and validates single-statement read-only syntax.

5. **Evaluation & Statistical Layer (`pythiasql.evaluation`) — Shared (Vicky: EX & Error Taxonomy; George: Statistics & Plots)**
   - **Cross-Dialect Result-Set Normalizer (`EX`):**
     - Converts `Decimal`, `int`, and `float` values to canonical rounded floats (`round(float(v), 6)`); normalizes `datetime.date` / `datetime.datetime` objects to ISO-8601 strings (`YYYY-MM-DD`); preserves `None` (`NULL`).
     - Inspects Gold SQL via `sqlglot`: if Gold SQL contains a top-level `ORDER BY`, compares results as an **ordered sequence of row tuples**; otherwise compares as an **order-insensitive multiset (`collections.Counter`)** so physical scan order differences between SQLite and PostgreSQL never trigger false negatives.
   - **Statistical Suite:**
     - **Bootstrap 95% CIs (`B = 10,000`, `SEED = 42`)** for EX overall and stratified by difficulty (`simple`, `moderate`, `challenging` / custom tiers).
     - **Paired McNemar Test** (exact binomial when discordant count $b + c < 25$, continuity-corrected otherwise) across paired observations: (1) `Qwen3` vs `Phi-4-mini`, (2) `Zero-Shot` vs `Self-Correction`, and (3) `SQLite` vs `PostgreSQL` on identical BIRD-150 and Custom-30 questions.
   - **5-Category Error Classifier:** Rule-assisted AST + DB-exception tagger with human verification export covering the mandatory categories: `joins`, `nesting`, `aggregation`, `schema_linking`, and `dialect_errors`.

6. **Experiment & Telemetry Layer (`pythiasql.experiments`) — Owner: George**
   - Closed-loop sequential runner (`concurrency = 1`) with **per-item JSONL append-only checkpointing** (if a 10-hour laptop run is interrupted at query #312, restarting resumes cleanly at query #313!).
   - Background `psutil` sampler recording CPU % and RSS memory (MB) of the Ollama runner, Python agent, and PostgreSQL backend.
   - Dedicated **Timing Repeatability Harness**: runs `1 cold run (keep_alive=0, recorded & discarded as warm-up) + 5 warm runs (keep_alive="30m")` on the stratified timing benchmark to report `p50`, `p95`, `p99`, median, mean, SD, and 95% CIs.

### 3.3 Recommended Project Directory Structure

```text
pythiasql/
├── .env.example                    # Template for POSTGRES_DSN, OLLAMA_HOST, DATA_DIR
├── .gitignore                      # Excludes .venv, data/raw, *.sqlite, __pycache__, .env
├── Dockerfile                      # Reproducible Python runner container
├── docker-compose.yml              # Optional containerized PostgreSQL 19 + runner setup
├── pyproject.toml                  # Package metadata, pytest config, ruff config
├── requirements.txt                # Exact pinned cross-platform package versions
├── README.md                       # Complete setup, dataset prep & reproduction guide
├── docs/
│   ├── Instructions.pdf            # Official assignment specification
│   ├── hardware_software_report.md # CPU, SIMD (AVX2), RAM, SSD, OS, digests & versions
│   ├── dialect_comparison.md       # Empirical SQLite vs PostgreSQL dialect findings
│   └── methodology.md              # Measurement boundaries, cold/warm protocol, seeds
├── experiments/
│   ├── preliminary/                # Preserved Iteration-0 outputs (qwen3-4b & phi4-mini)
│   └── configs/                    # Declarative YAML configs (pilot_10, main_suite, timing_5x)
├── data/
│   ├── manifests/                  # Committed frozen subsets: bird_150.json, spider_100.json
│   ├── custom/                     # Committed custom_bird_30.json (SQLite + PG gold SQL)
│   └── raw/                        # Git-ignored downloaded BIRD & Spider DB files/dumps
├── results/
│   ├── runs/                       # Immutable timestamped JSONL per-question outputs + SQL
│   ├── summaries/                  # Aggregated CSV tables (EX, CIs, McNemar p-values, latency)
│   └── figures/                    # Generated publication-grade PDF/PNG plots for report
├── scripts/
│   ├── collect_hw_info.py          # Auto-generates hardware & software version manifest
│   ├── setup_datasets.py           # Verifies/imports Spider & BIRD into SQLite + PG 'Pythia'
│   ├── validate_gold_sql.py        # Verifies 100% of gold queries execute & match across dialects
│   ├── run_experiment.py           # CLI entry point for accuracy & 5x timing runs
│   └── analyze_results.py          # Computes Bootstrap CIs, McNemar tests, plots & error sheets
├── src/
│   └── pythiasql/
│       ├── __init__.py
│       ├── config.py               # Pydantic experiment & environment settings
│       ├── contracts.py            # Shared immutable data models (George <-> Vicky boundary)
│       ├── db/
│       │   ├── base.py             # DatabaseAdapter protocol
│       │   ├── sqlite_adapter.py   # Read-only URI mode + progress-handler timeout
│       │   ├── postgres_adapter.py # psycopg3 read-only role + schema search_path + timeout
│       │   └── safety.py           # SQLGlot single-statement read-only AST validator
│       ├── datasets/
│       │   ├── loader.py           # Unified loader for BIRD-150, Spider-100, Custom-30
│       │   └── sampler.py          # Deterministic SEED=42 stratified sampler
│       ├── llm/
│       │   ├── base.py             # LLMClient protocol
│       │   └── ollama_client.py    # Ollama SDK wrapper (temp=0, think=False, token telemetry)
│       ├── agent/
│       │   ├── prompts.py          # Dialect-aware Zero-Shot & Execution-Feedback templates
│       │   ├── extractor.py        # Strips <think>, Thinking..., ```sql fences, trailing text
│       │   └── orchestrator.py     # Closed-loop NL -> Prompt -> LLM -> Validate -> DB -> Retry
│       ├── evaluation/
│       │   ├── normalizer.py       # Cross-dialect row/scalar normalizer & EX comparator
│       │   ├── error_taxonomy.py   # 5-category AST + DB error classifier
│       │   ├── statistics.py       # Bootstrap 95% CIs, paired McNemar, p50/p95/p99
│       │   └── plots.py            # Accuracy, latency percentile & dialect error visualizations
│       └── runner/
│           ├── telemetry.py        # psutil CPU/RAM process monitor + wall-clock timers
│           └── engine.py           # Resumable JSONL checkpoint runner + cold/warm 5x loop
└── tests/
    ├── test_extractor.py           # Tests against actual qwen3-4b & phi4-mini first_response.txt!
    ├── test_safety.py              # Verifies DROP/DELETE/multi-statement queries are blocked
    ├── test_normalizer.py          # Tests Decimal vs float, date vs ISO str, ORDER BY vs multiset
    ├── test_adapters.py            # Integration tests on fixture SQLite & PostgreSQL schemas
    └── test_statistics.py          # Verifies McNemar exact/chi2 & seeded bootstrap determinism
```

---

## 4. Technology Stack & Environment Specification

### 4.1 Required & Supporting Python Packages

| Package | Recommended Version | Status in George's `.venv` | Role in PythiaSQL |
| :--- | :--- | :--- | :--- |
| `ollama` | `==0.6.3` | Installed (`0.6.3`) | Official Ollama Python client with `think` control & nanosecond metrics |
| `psycopg[binary]` | `==3.3.9` | Installed (`3.3.9`) | PostgreSQL 19 adapter supporting server-side timeouts & read-only sessions |
| `sqlglot` | `>=26.0,<28.0` (pin exact on install) | **Not installed yet** | Read-only AST validation, `ORDER BY` detection, AST error classification & dialect linting |
| `psutil` | `>=6.1,<8.0` (pin exact on install) | **Not installed yet** | Cross-platform CPU % and RSS memory telemetry for Ollama, Python & Postgres processes |
| `pyyaml` | `>=6.0.2,<7.0` (pin exact on install) | **Not installed yet** | Declarative experiment YAML configuration loading |
| `pydantic` | `==2.14.4` | Installed (`2.14.4`) | Strict validation for shared data contracts and JSONL logs |
| `numpy` | `==2.5.5` | Installed (`2.5.5`) | Numerical arrays, percentile (`p50/p95/p99`) calculations & fixed `Generator(PCG64(42))` |
| `pandas` | `==3.1.1` | Installed (`3.1.1`) | Tabular result aggregation and summary CSV/LaTeX table export |
| `scipy` | `==1.18.1` | Installed (`1.18.1`) | `scipy.stats.bootstrap` for 10,000-resample 95% confidence intervals |
| `statsmodels` | `==0.15.0` | Installed (`0.15.0`) | `mcnemar(..., exact=True)` paired statistical significance testing |
| `matplotlib` | `==3.11.2` | Installed (`3.11.2`) | Publication-grade figures (EX with CI error bars, latency CDF/boxplots, error breakdown) |
| `pytest` | `==9.2.0` | Installed (`9.2.0`) | Unit and integration testing across all layers |

> [!IMPORTANT]
> **Cross-Machine Python Compatibility Note (George vs Vicky vs Docker):**  
> George's local `.venv` currently runs **Python 3.14.6** and pulled a pre-release transitive package (`wrapt==2.6.0.dev1`). Before locking `requirements.txt`, check Vicky's Python version: target **`Python >= 3.12`** across both laptops (ideally matching the exact same minor release, e.g., both on Python 3.12.x or 3.13.x or 3.14.x), declare direct dependencies cleanly in `pyproject.toml`, and pin only stable release versions in `requirements.txt` so `pip install -r requirements.txt` succeeds identically on George's Windows PC, Vicky's PC, and the Linux `Dockerfile`.

### 4.2 Canonical Reference Hardware & Model Configuration
- **Canonical Benchmark Machine (George's Workstation — for all reported timings):**
  - **CPU:** AMD Ryzen 5 7430U (6 physical cores / 12 logical threads, Zen 3 microarchitecture)
  - **SIMD Support:** AVX, AVX2, FMA3 (no AVX-512)
  - **RAM:** 16.0 GB DDR4 (`16,539,574,272` bytes)
  - **Storage:** Micron 2400 512 GB NVMe M.2 SSD (`MTFDKBA512QFM`)
  - **GPU:** Integrated AMD Radeon Graphics (512 MB shared aperture; inference executes via CPU AVX2 backend)
  - **OS:** Microsoft Windows 11 Home (Build `26300`)
- **Pinned Local LLM Specifications (Ollama `0.40.21`):**
  1. **`qwen3:4b`** — Digest `359d7dd4bcda`, 4.0B parameters, `Q4_K_M` (4-bit k-quant medium, 2.5 GB), Apache-2.0 license. Non-default overrides required: `temperature = 0.0`, `seed = 42`, `think = False` (documented explicitly per Section 0.6 of [Instructions.pdf](file:///c:/Users/georg/Desktop/pythiasql/Instructions.pdf)).
  2. **`phi4-mini:latest`** — Digest `78fad5d182a7`, 3.8B parameters (`phi3` arch), `Q4_K_M` (4-bit k-quant medium, 2.5 GB), Microsoft MIT license. Non-default overrides required: `temperature = 0.0`, `seed = 42`.
- **Database Engines:**
  1. **SQLite:** Built-in Python `sqlite3` module (record exact `sqlite3.sqlite_version` via `collect_hw_info.py`), accessed strictly via `mode=ro` URI.
  2. **PostgreSQL:** `PostgreSQL 19.0` (`postgresql-x64-19`), database `Pythia`, with isolated per-benchmark schemas (`Pythia.<db_id>`) and dedicated read-only user `pythia_reader`.

---

## 5. Detailed Division of Responsibilities

To eliminate duplicated code and integration friction, **every module has one Primary Owner and one Secondary Reviewer** (via mandatory Pull Request review before merging into `main`).

| Domain | Primary Owner | Secondary Reviewer | Core Deliverables |
| :--- | :--- | :--- | :--- |
| **Package Skeleton, Contracts & Config** | **George** | **Vicky** | `pyproject.toml`, `requirements.txt`, `.gitignore`, `contracts.py`, `config.py` |
| **Ollama Client & 10-Question Speed Pilot** | **George** | **Vicky** | `ollama_client.py`, `collect_hw_info.py`, 10-question pilot speed report (`think=False` vs `think=True`) |
| **Prompt Strategies, Extractor & Agent Loop** | **George** | **Vicky** | `prompts.py` (Zero-Shot + 1-Retry Execution Feedback), `extractor.py`, `orchestrator.py` |
| **Experiment Runner & System Telemetry** | **George** | **Vicky** | `engine.py` (JSONL checkpointing, `1 cold + 5 warm` harness), `telemetry.py` (`psutil`) |
| **Statistical Engine & Visualizations** | **George** | **Vicky** | `statistics.py` (Bootstrap 95% CIs, paired McNemar, `p50/p95/p99`), `plots.py` |
| **PostgreSQL & SQLite Infrastructure** | **Vicky** | **George** | `Pythia` schema setup script, `pythia_reader` role, `docker-compose.yml`, `Dockerfile` |
| **Database Adapters, Schema DDL & Safety** | **Vicky** | **George** | `sqlite_adapter.py`, `postgres_adapter.py`, deterministic DDL inspector, `safety.py` (`sqlglot`) |
| **BIRD-150 & Spider-100 Preparation** | **Vicky** | **George** | `setup_datasets.py`, `sampler.py` (`SEED=42` frozen manifests), `validate_gold_sql.py` |
| **Custom Complex Dataset (≥30 Questions)** | **Vicky** | **George** | `custom_bird_30.json` (32 dual-dialect questions with joins, nesting, aggregation & windows) |
| **EX Normalizer, Error Taxonomy & Dialect Study** | **Vicky** | **George** | `normalizer.py`, `error_taxonomy.py`, manual audit & `docs/dialect_comparison.md` |
| **Canonical Benchmark Execution & Report** | **Shared** | **Shared** | George executes canonical machine timing runs; both co-author report, README & presentation |

### Integration Contract Rules
1. **Branch & PR Workflow:** Short-lived feature branches (`feat/iss-04-db-adapters`, `feat/iss-08-prompts`) merged via PR after `pytest` passes and the partner approves.
2. **Single Source of Truth for Schemas & Items:** George's prompt builder never queries raw SQLite/Postgres directly—it consumes `DatabaseAdapter.get_schema_ddl(db_id)` and `BenchmarkItem` defined in `contracts.py`.
3. **Never Commit Raw Datasets or Weights:** Only manifests (`data/manifests/*.json`), custom questions (`data/custom/*.json`), scripts, and compact JSONL/CSV experiment outputs are committed.

---

## 6. GitHub Projects & Issues Proposal

> [!NOTE]
> Per your instructions, **no remote GitHub Issues, Milestones, Labels, or Project boards have been created yet**. Once you approve this proposal, we can either automate creation via `gh` CLI in minutes or copy-paste from the issue specifications below.

### 6.1 Recommended GitHub Project Board (`PythiaSQL — LLMSQL1 Roadmap`)
- **Template:** GitHub Projects v2 (Board View grouped by `Status` + Table View grouped by `Milestone` + Roadmap View by `Target Date`).
- **Workflow Status Columns:**
  1. `Backlog` — Planned and scoped, waiting on milestone start or upstream dependency.
  2. `Ready` — All dependencies satisfied; acceptance criteria clear; ready to branch.
  3. `In Progress` — Active development on feature branch (`max 2` active items per person).
  4. `In Review` — Pull Request opened; awaiting partner code review.
  5. `Testing` — Verifying against unit/integration suite or pilot data on both machines.
  6. `Done` — Merged to `main`, verified, and artifacts committed.
- **Custom Fields:** `Priority` (`P0-Critical`, `P1-High`, `P2-Medium`), `Effort (hrs)` (number), `Reviewer` (`George`, `Vicky`), `Critical Path` (`Yes`, `No`).
- **Standardized Labels:**
  - Component labels: `LLM`, `Database`, `Dataset`, `Agent`, `Evaluation`, `Statistics`, `Documentation`, `Infrastructure`
  - Type/status labels: `Bug`, `Critical-Path`, `Reproducibility`
- **Milestones:**
  - `M1: Foundation, Contracts & Speed Pilot` (Due: **13 Dec 2026**)
  - `M2: Datasets, Gold Validation & Core Agent` (Due: **20 Dec 2026**)
  - `M3: Custom Dataset, Runner & Baseline Runs` (Due: **27 Dec 2026**)
  - `M4: Improved Runs, Statistics & Error Analysis` (Due: **03 Jan 2027**)
  - `M5: Reproducibility, Final Report & Submission` (Due: **10 Jan 2027**; Hard Buffer Deadline: **18 Jan 2027**)

### 6.2 Critical-Path Dependency Graph

```mermaid
flowchart LR
    I01["ISS-01: Repo Skeleton"] --> I02["ISS-02: Contracts"]
    I01 --> I03["ISS-03: PG/SQLite Setup"]
    I02 --> I04["ISS-04: DB Adapters & Safety"]
    I03 --> I04
    I02 --> I05["ISS-05: Ollama & 10-Q Pilot"]
    I04 --> I06["ISS-06: BIRD-150 & Spider-100"]
    I06 --> I07["ISS-07: Gold SQL Validation"]
    I04 --> I08["ISS-08: Prompts & Extractor"]
    I05 --> I08
    I08 --> I09["ISS-09: Agent & Telemetry"]
    I04 --> I10["ISS-10: EX Normalizer"]
    I07 --> I11["ISS-11: Custom-30 Dataset"]
    I09 --> I12["ISS-12: Runner & 5x Harness"]
    I10 --> I12
    I07 --> I13["ISS-13: Zero-Shot Runs"]
    I11 --> I13
    I12 --> I13
    I13 --> I14["ISS-14: Self-Correction & 5x Timing"]
    I14 --> I15["ISS-15: Stats & Plots"]
    I14 --> I16["ISS-16: Error & Dialect Study"]
    I15 --> I17["ISS-17: Docker & Repro Audit"]
    I16 --> I18["ISS-18: Final Report & Tag v1.0.0"]
    I17 --> I18
```

### 6.3 Complete Actionable GitHub Issue Specifications (18 Issues)

#### Milestone 1 — `M1: Foundation, Contracts & Speed Pilot` (7–13 Dec 2026)

* **`ISS-01` — Initialize Python Package Structure, Root `.gitignore` & Cross-Machine Dependencies**
  - **Component / Labels:** `Infrastructure`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `4h`
  - **Owner:** George | **Reviewer:** Vicky | **Dependencies:** None | **Target Date:** `2026-12-09`
  - **Scope:** Create `src/pythiasql/` package layout, `tests/`, root `.gitignore`, `.env.example`, `pyproject.toml`, and pinned `requirements.txt` (adding `sqlglot`, `psutil`, `pyyaml` and removing `.dev` pre-release pins); commit existing untracked `phi4-mini/first_response.txt` without altering preliminary outputs.
  - **Acceptance Criteria:** Fresh `venv` creation + `pip install -r requirements.txt` + `pytest` succeeds with 0 errors on both George's and Vicky's computers; `git status` is clean; preliminary files preserved.

* **`ISS-02` — Define Shared Data Contracts, Experiment Config Schema & JSONL Log Format**
  - **Component / Labels:** `Agent`, `Infrastructure`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `5h`
  - **Owner:** George | **Reviewer:** Vicky | **Dependencies:** `ISS-01` | **Target Date:** `2026-12-10`
  - **Scope:** Implement Pydantic v2 models in `contracts.py` (`BenchmarkItem`, `SchemaInfo`, `PromptPayload`, `LLMGenerationMetrics`, `DBExecutionResult`, `EvaluationRecord`) and YAML config loader in `config.py` with global `SEED = 42`.
  - **Acceptance Criteria:** Unit tests validate serialization/deserialization to JSONL; both team members sign off on the `DatabaseAdapter` and `LLMClient` abstract interfaces in `db/base.py` and `llm/base.py`.

* **`ISS-03` — Automate PostgreSQL (`Pythia`) Role/Schema Provisioning & Hardware Info Script**
  - **Component / Labels:** `Database`, `Infrastructure`, `Reproducibility` | **Priority:** `P0-Critical` | **Effort:** `5h`
  - **Owner:** Vicky | **Reviewer:** George | **Dependencies:** `ISS-01` | **Target Date:** `2026-12-10`
  - **Scope:** Create SQL/Python setup script that configures PostgreSQL `Pythia` database, least-privilege read-only user `pythia_reader`, `.env` DSN setup guide, optional `docker-compose.yml` for PostgreSQL 19, and `scripts/collect_hw_info.py` (logging CPU, cores, AVX2/SIMD flags, RAM, SSD, OS, Python, SQLite, Postgres, and Ollama digests).
  - **Acceptance Criteria:** Both George and Vicky can connect to `Pythia` via `psycopg` using `.env`; `collect_hw_info.py` generates `docs/hardware_software_report.md` baseline data automatically.

* **`ISS-04` — Implement SQLite & PostgreSQL Read-Only Adapters, Schema Inspector & AST Safety Gate**
  - **Component / Labels:** `Database`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `8h`
  - **Owner:** Vicky | **Reviewer:** George | **Dependencies:** `ISS-02`, `ISS-03` | **Target Date:** `2026-12-12`
  - **Scope:** Implement `SQLiteAdapter` (`mode=ro` URI + 30s progress-handler timeout), `PostgresAdapter` (`search_path` per `db_id` + `default_transaction_read_only = on` + `statement_timeout = '30s'`), deterministic `CREATE TABLE` DDL + FK extractor, and `safety.py` (`sqlglot` single-SELECT validator).
  - **Acceptance Criteria:** Integration tests prove (a) `SELECT` queries return rows and execution time in ms, (b) `DROP`/`DELETE`/`UPDATE`/multi-statement injections are blocked pre-execution and by DB permissions, and (c) infinite cross-join queries time out cleanly at 30s without crashing Python.

* **`ISS-05` — Implement Ollama LLM Adapter & Execute Mandatory 10-Question Speed Calibration Pilot**
  - **Component / Labels:** `LLM`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `7h`
  - **Owner:** George | **Reviewer:** Vicky | **Dependencies:** `ISS-02` | **Target Date:** `2026-12-13`
  - **Scope:** Implement `OllamaClient` enforcing `temperature=0.0`, `seed=42`, exact model digest verification (`qwen3:4b`, `phi4-mini:latest`), explicit `think=False` flag, and token/duration capture. Run the mandatory **10-question speed test** ([Instructions.pdf](file:///c:/Users/georg/Desktop/pythiasql/Instructions.pdf) Section 2.1) comparing `phi4-mini`, `qwen3:4b (think=False)`, and `qwen3:4b (think=True)` on real schemas.
  - **Acceptance Criteria:** Saved pilot telemetry in `results/pilot_10q/` establishing empirical sec/query on George's Ryzen 5 7430U and finalizing exact batch wall-clock budget for Milestones 3–4.

---

#### Milestone 2 — `M2: Datasets, Gold Validation & Core Agent` (14–20 Dec 2026)

* **`ISS-06` — Build BIRD Mini-Dev (150 Stratified) & Spider 1.0 Dev (100 Stratified) Ingestion Pipeline**
  - **Component / Labels:** `Dataset`, `Reproducibility`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `8h`
  - **Owner:** Vicky | **Reviewer:** George | **Dependencies:** `ISS-04` | **Target Date:** `2026-12-16`
  - **Scope:** Implement `scripts/setup_datasets.py` to verify local BIRD Mini-Dev (`mini_dev_sqlite.json`, `mini_dev_postgresql.json`, SQLite DBs, and PostgreSQL dump load into `Pythia` schemas) and Spider 1.0 (`dev.json`, `tables.json`, 20 dev SQLite DBs). Implement `sampler.py` (`SEED = 42`) producing committed manifests `data/manifests/bird_minidev_150.json` (stratified by `simple`/`moderate`/`challenging`, identical `question_id`s across SQLite & PG) and `data/manifests/spider_dev_100.json` (stratified across the 20 dev DBs).
  - **Acceptance Criteria:** Re-running `sampler.py` produces byte-identical JSON manifests; all 150 BIRD question IDs match 1:1 between SQLite and PostgreSQL variants; licensing attributions (MIT / CC BY-SA 4.0) documented.

* **`ISS-07` — Execute Gold SQL Verification Suite Across All 400 Benchmark Instances**
  - **Component / Labels:** `Dataset`, `Database`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `6h`
  - **Owner:** Vicky | **Reviewer:** George | **Dependencies:** `ISS-06` | **Target Date:** `2026-12-18`
  - **Scope:** Implement `scripts/validate_gold_sql.py` executing every Gold SQL in `bird_minidev_150` (150 SQLite + 150 PostgreSQL) and `spider_dev_100` (100 SQLite) through the read-only adapters, verifying zero syntax/execution errors, non-timeout completion, and cross-dialect Gold result parity on BIRD-150.
  - **Acceptance Criteria:** 400/400 benchmark Gold queries execute cleanly; any upstream BIRD PostgreSQL dump encoding/schema quirks are documented and fixed in `setup_datasets.py` before LLM testing starts.

* **`ISS-08` — Implement Dialect-Aware Prompt Engine (`Zero-Shot` + `1-Retry Self-Correction`) & SQL Extractor**
  - **Component / Labels:** `Agent`, `LLM`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `8h`
  - **Owner:** George | **Reviewer:** Vicky | **Dependencies:** `ISS-04`, `ISS-05` | **Target Date:** `2026-12-17`
  - **Scope:** Implement `prompts.py` (Zero-Shot template with explicit dialect header, DDL schema, and optional `evidence`; Execution-Feedback template appending failed SQL + exact RDBMS error string) and `extractor.py` (handling `<think>...</think>`, CLI `Thinking... ...done thinking.`, ```` ```sql ```` fences, and trailing prose).
  - **Acceptance Criteria:** Unit tests in `test_extractor.py` pass 100% against the real [qwen3-4b/first_response.txt](file:///c:/Users/georg/Desktop/pythiasql/qwen3-4b/first_response.txt#L1-L438), [phi4-mini/first_response.txt](file:///c:/Users/georg/Desktop/pythiasql/phi4-mini/first_response.txt#L1-L27), and 15 adversarial malformed outputs.

* **`ISS-09` — Build End-to-End Text-to-SQL Agent Orchestrator & `psutil` Resource Telemetry**
  - **Component / Labels:** `Agent`, `Evaluation`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `8h`
  - **Owner:** George | **Reviewer:** Vicky | **Dependencies:** `ISS-08` | **Target Date:** `2026-12-19`
  - **Scope:** Implement `orchestrator.py` wiring `BenchmarkItem -> Schema DDL -> Prompt -> OllamaClient -> Extractor/Safety -> DatabaseAdapter -> [Optional 1-Retry on Error]` and `telemetry.py` capturing decomposed latency ($T_{\text{prompt}}, T_{\text{llm}}, T_{\text{db}}, T_{\text{e2e}}$), token counts, and background `psutil` CPU % / peak RSS MB.
  - **Acceptance Criteria:** End-to-end integration test runs 5 SQLite and 5 PostgreSQL questions across both models and both strategies, writing complete validated `EvaluationRecord` JSONL lines.

* **`ISS-10` — Implement Execution Accuracy (EX) Result-Set Normalizer & Equivalence Comparator**
  - **Component / Labels:** `Evaluation`, `Database`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `7h`
  - **Owner:** Vicky | **Reviewer:** George | **Dependencies:** `ISS-04`, `ISS-07` | **Target Date:** `2026-12-20`
  - **Scope:** Implement `normalizer.py` handling `Decimal` vs `float` rounding (`1e-6`), `date`/`datetime` vs ISO strings, `NULL`s, column-alias independence, `sqlglot`-detected `ORDER BY` sequence matching vs `Counter` multiset matching, and empty-result edge cases.
  - **Acceptance Criteria:** Unit tests cover 20+ cross-dialect equivalence and inequivalence edge cases; cross-checking BIRD-150 SQLite Gold results vs PostgreSQL Gold results yields expected equivalence rate (>98%, with any upstream benchmark discrepancies flagged).

---

#### Milestone 3 — `M3: Custom Dataset, Runner & Baseline Runs` (21–27 Dec 2026 — Holiday-Adjusted)

* **`ISS-11` — Author & Validate Custom Complex Dataset (≥30 Dual-Dialect Questions on 1 BIRD DB)**
  - **Component / Labels:** `Dataset`, `Database`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `10h`
  - **Owner:** Vicky | **Reviewer:** George | **Dependencies:** `ISS-07`, `ISS-10` | **Target Date:** `2026-12-23`
  - **Scope:** Select one relational-rich BIRD Mini-Dev database (recommended: `financial` or `formula_1`) and author **32 original complex questions** stratified across 3 complexity tiers incorporating multi-table joins (3–5 tables), correlated/uncorrelated nested subqueries, `GROUP BY`/`HAVING` aggregations, date arithmetic, and window functions (`RANK`, `DENSE_RANK`, `LAG`, `SUM() OVER`). Write and verify Gold SQL for **both SQLite and PostgreSQL** (using `sqlglot` only as a drafting aid, followed by live execution verification).
  - **Acceptance Criteria:** Committed `data/custom/custom_bird_30.json` where 32/32 SQLite Gold queries and 32/32 PostgreSQL Gold queries execute cleanly, return non-trivial result sets, and match 100% under `normalizer.py`.

* **`ISS-12` — Implement Checkpointed Experiment Runner & `1 Cold + 5 Warm` Multi-Run Timing Harness**
  - **Component / Labels:** `Infrastructure`, `Evaluation`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `8h`
  - **Owner:** George | **Reviewer:** Vicky | **Dependencies:** `ISS-09`, `ISS-10` | **Target Date:** `2026-12-23`
  - **Scope:** Build `engine.py` and `scripts/run_experiment.py` supporting YAML-driven batch execution, crash-safe JSONL resume by `(run_id, item_id, attempt)`, model unloading (`keep_alive=0`) for cold-start measurement, and `N = 5` warm-run repetition loops (`keep_alive="30m"`) in closed-loop sequential mode (`concurrency = 1`).
  - **Acceptance Criteria:** Killing and restarting a test run mid-batch resumes without duplicating completed items; generated SQL for every single question is persisted permanently per [Instructions.pdf](file:///c:/Users/georg/Desktop/pythiasql/Instructions.pdf) p. 6.

* **`ISS-13` — Execute Full Zero-Shot Baseline Suite (460 Instances × 2 Models on Canonical Hardware)**
  - **Component / Labels:** `LLM`, `Evaluation`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `6h active` (+ ~10–14h unattended CPU time during Christmas break)
  - **Owner:** George | **Reviewer:** Vicky | **Dependencies:** `ISS-07`, `ISS-11`, `ISS-12` | **Target Date:** `2026-12-27`
  - **Scope:** Execute Zero-Shot evaluation on George's canonical Ryzen 5 7430U workstation (AC power, High-Performance power profile, background apps closed) across Spider-100 (SQLite), BIRD-150 (SQLite + PG), and Custom-32 (SQLite + PG) for both `qwen3:4b` and `phi4-mini:latest` (`924` total queries).
  - **Acceptance Criteria:** Complete, validated JSONL logs committed under `results/runs/zero_shot/` with 0 missing items and sanity-checked EX rates.

---

#### Milestone 4 — `M4: Improved Runs, Statistics & Error Analysis` (28 Dec 2026 – 3 Jan 2027 — Holiday-Adjusted)

* **`ISS-14` — Execute Self-Correction Benchmark Suite & `1 Cold + 5 Warm` Timing Repeatability Runs**
  - **Component / Labels:** `Agent`, `Evaluation`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `6h active` (+ ~14–18h unattended CPU time over New Year window)
  - **Owner:** George | **Reviewer:** Vicky | **Dependencies:** `ISS-13` | **Target Date:** `2026-12-30`
  - **Scope:** Execute the 1-Retry Execution-Feedback Self-Correction suite across all 464 instances × 2 models on George's canonical workstation, followed by the dedicated **`1 cold + 5 warm` timing repeatability suite** on the stratified 30-question timing benchmark across models, methods, and dialects.
  - **Acceptance Criteria:** Complete JSONL logs committed under `results/runs/self_correction/` and `results/runs/timing_5x/` with cold warm-up runs explicitly tagged and separated from the 5 warm runs.

* **`ISS-15` — Implement Statistical Analysis Suite (Bootstrap 95% CIs, Paired McNemar, Percentiles & Figures)**
  - **Component / Labels:** `Statistics`, `Evaluation` | **Priority:** `P1-High` | **Effort:** `8h`
  - **Owner:** George | **Reviewer:** Vicky | **Dependencies:** `ISS-14` | **Target Date:** `2027-01-03`
  - **Scope:** Implement `statistics.py`, `plots.py`, and `scripts/analyze_results.py` producing: (a) EX + 10,000-resample Bootstrap 95% CIs (`SEED=42`) per dataset/difficulty/dialect, (b) exact/chi2 paired McNemar $p$-values & contingency tables (`Qwen3 vs Phi-4`, `Zero-Shot vs Self-Correction`, `SQLite vs PostgreSQL`), (c) latency `p50`, `p95`, `p99` + 5-run mean/median ± 95% CI, token & CPU/RSS tables, and (d) publication-ready charts with clearly labeled error bars.
  - **Acceptance Criteria:** Automated script regenerates all CSV/Markdown tables in `results/summaries/` and plots in `results/figures/` deterministically from raw JSONL logs, backed by unit tests in `test_statistics.py`.

* **`ISS-16` — Perform 5-Category Error Classification & SQLite vs PostgreSQL Dialect Analysis**
  - **Component / Labels:** `Evaluation`, `Database`, `Documentation` | **Priority:** `P1-High` | **Effort:** `9h`
  - **Owner:** Vicky | **Reviewer:** George | **Dependencies:** `ISS-14` | **Target Date:** `2027-01-03`
  - **Scope:** Implement `error_taxonomy.py` (categorizing every `EX = 0` prediction into `joins`, `nesting`, `aggregation`, `schema_linking`, `dialect_errors` using DB error codes + `sqlglot` AST diff against Gold SQL), manually audit stratified error samples + all Custom-32 failures, and author `docs/dialect_comparison.md` covering empirical differences in date functions, `LIMIT`, `GROUP BY` strictness, identifier case sensitivity/quoting, type casting, and Self-Correction recovery rates per error category.
  - **Acceptance Criteria:** 100% of failed queries assigned verified error categories; summary error-by-category tables and concrete SQLite-vs-PostgreSQL SQL failure/repair examples documented.

---

#### Milestone 5 — `M5: Reproducibility, Final Report & Submission` (4–10 Jan 2027 + Buffer 11–18 Jan 2027)

* **`ISS-17` — Finalize `Dockerfile`, Clean-Machine Reproducibility Audit, Hardware Report & `README.md`**
  - **Component / Labels:** `Infrastructure`, `Documentation`, `Reproducibility`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `8h`
  - **Owner:** Vicky | **Reviewer:** George | **Dependencies:** `ISS-15`, `ISS-16` | **Target Date:** `2027-01-07`
  - **Scope:** Finalize `Dockerfile` & `docker-compose.yml`, end-to-end reproduction CLI scripts (`--smoke-test` 5-query verifier + full reproduction commands), complete `docs/hardware_software_report.md`, and comprehensive `README.md`. Execute a clean-clone verification test on Vicky's machine (and Docker) from scratch.
  - **Acceptance Criteria:** Cloning the repo into a fresh directory and following `README.md` step-by-step sets up DBs, runs the smoke test end-to-end, and regenerates 100% of statistical tables and plots without manual fixes.

* **`ISS-18` — Write Final Academic Report, Verify Compliance Checklist, Tag `v1.0.0` & Prepare Presentation**
  - **Component / Labels:** `Documentation`, `Statistics`, `Critical-Path` | **Priority:** `P0-Critical` | **Effort:** `12h each`
  - **Owner:** George (Co-Author: Vicky) | **Reviewer:** Vicky | **Dependencies:** `ISS-15`, `ISS-16`, `ISS-17` | **Target Date:** `2027-01-10` (Buffer Verification: `2027-01-16`; Hard Submission: `2027-01-18`)
  - **Scope:** Co-author final academic report covering experimental methodology, hardware/software specs, speed calibration, EX + Bootstrap CIs, McNemar tests, cold/warm 5x latency percentiles (`p50/p95/p99`) & resource usage, SQLite vs PostgreSQL dialect analysis, 5-category error breakdown, and threats to validity. Tag final verified commit (`v1.0.0-llmsql1`) and record exact commit hash + repository URL in the report PDF.
  - **Acceptance Criteria:** Every single bullet of Section 0 and Section 2 in [Instructions.pdf](file:///c:/Users/georg/Desktop/pythiasql/Instructions.pdf) checked off; final commit hash embedded in submitted report matches remote `origin/main` tag.

---

## 7. Complete Implementation Timeline (7 Dec 2026 – 18 Jan 2027)

| Week & Dates | Milestone Goal | George's Assignments | Vicky's Assignments | Key Deliverables & Gate Checks |
| :--- | :--- | :--- | :--- | :--- |
| **Week 1**<br>7–13 Dec 2026 | **`M1`: Foundation & Speed Pilot** | `ISS-01` Repo skeleton & deps;<br>`ISS-02` Shared contracts;<br>`ISS-05` Ollama client & **10-Q speed pilot** | `ISS-03` Postgres `Pythia` setup & HW info script;<br>`ISS-04` SQLite/PG read-only adapters, DDL & `sqlglot` safety | **Gate 1 (Dec 13):** `contracts.py` frozen; DB adapters pass safety tests; 10-Q CPU speed measured (`think=False` verified). |
| **Week 2**<br>14–20 Dec 2026 | **`M2`: Datasets & Core Agent** | `ISS-08` Zero-Shot + Self-Correction prompts & SQL extractor;<br>`ISS-09` Agent loop & `psutil` telemetry | `ISS-06` BIRD-150 & Spider-100 ingestion + `SEED=42` manifests;<br>`ISS-07` 400 Gold SQL validation;<br>`ISS-10` EX normalizer | **Gate 2 (Dec 20):** All 400 benchmark Gold SQLs verified on SQLite & PG; end-to-end 10-query dry run passes EX pipeline. |
| **Week 3**<br>21–27 Dec 2026<br>*(Christmas Adjusted)* | **`M3`: Custom Set & Zero-Shot Runs** | `ISS-12` Resumable runner & 5x warm/cold harness (by Dec 23);<br>`ISS-13` Launch unattended Zero-Shot runs (Dec 24–27) | `ISS-11` Author & dual-dialect validate **32 Custom Complex Questions** (by Dec 23);<br>Review preliminary Zero-Shot outputs | **Gate 3 (Dec 27):** Light human load Dec 24–26 while laptop runs unattended Zero-Shot batch (`924` queries logged). |
| **Week 4**<br>28 Dec – 3 Jan<br>*(New Year Adjusted)* | **`M4`: Self-Correction, Stats & Errors** | `ISS-14` Unattended Self-Correction + `1 cold + 5 warm` timing runs (Dec 28–30);<br>`ISS-15` Bootstrap CIs, McNemar & plots (Jan 2–3) | `ISS-16` 5-category error classifier, manual audit of failures & SQLite-vs-PG dialect report (Dec 29–30, Jan 2–3) | **Gate 4 (Jan 3):** 100% of LLM experiments finished **15 days before hard deadline**; statistical tables & error counts complete. |
| **Week 5**<br>4–10 Jan 2027 | **`M5`: Reproducibility & Complete Draft** | Co-author Academic Report (Arch, LLM/Agent, Latency/Resource & Statistical sections) (`ISS-18`); review Docker/README | `ISS-17` Clean-clone reproducibility audit, `Dockerfile` & `README.md`;<br>Co-author Academic Report (Datasets, DB Dialects & Error Analysis) | **Gate 5 (Jan 10 — Internal Completion Target):** Feature, experiment & full report complete; clean-clone test passed. |
| **Week 6 (Buffer)**<br>11–18 Jan 2027 | **Verification, Polish & Final Submission** | Cross-check numbers/figures vs repo logs; cut final Git tag `v1.0.0-llmsql1`; embed commit hash in report; build slides | Independent reproduction check from tagged commit; proofread report against [Instructions.pdf](file:///c:/Users/georg/Desktop/pythiasql/Instructions.pdf) rubric; build slides | **Final Submission (on or before 18 Jan 2027):** Zero last-minute experiment risk; 8 full days of contingency buffer. |

---

## 8. First Implementation Sprint (Week 1: First 8 Tasks in Execution Order)

Once you approve this plan, execute these **8 concrete Sprint 1 tasks** between **7 December and 13 December 2026**:

1. **Task 1.1 — Align Python Minor Version & Lock Environment (`ISS-01`, George + Vicky, Sequential Kickoff — Day 1)**
   - *Action:* Check Vicky's installed Python version (`python --version`), create root `.gitignore`, commit untracked [phi4-mini/first_response.txt](file:///c:/Users/georg/Desktop/pythiasql/phi4-mini/first_response.txt), add `pyproject.toml` + clean `requirements.txt` (`ollama`, `psycopg[binary]`, `sqlglot`, `psutil`, `pyyaml`, `pydantic`, `numpy`, `pandas`, `scipy`, `statsmodels`, `matplotlib`, `pytest`).
   - *Definition of Done:* Both George and Vicky pull `main`, install into their local `.venv`, and run `pytest` successfully.

2. **Task 1.2 — Freeze Shared Interfaces & Data Contracts (`ISS-02`, George, Sequential — Day 2)**
   - *Action:* Implement `src/pythiasql/contracts.py`, `db/base.py`, and `llm/base.py` with unit tests.
   - *Definition of Done:* PR reviewed and merged by Vicky so Tasks 1.3–1.7 run **in parallel**.

3. **Task 1.3 — Configure `Pythia` Read-Only Role & Schema Isolation (`ISS-03`, Vicky, Parallel Track A — Days 2–3)**
   - *Action:* Write setup script configuring `pythia_reader` role and isolated schema creation inside PostgreSQL `Pythia`; verify `psycopg` connectivity via `.env`.
   - *Definition of Done:* Both laptops connect to their local `Pythia` PostgreSQL instance cleanly via `.env`.

4. **Task 1.4 — Automated Hardware & Software Inventory Script (`ISS-03`, Vicky, Parallel Track A — Day 3)**
   - *Action:* Implement `scripts/collect_hw_info.py` capturing CPU, AVX2 support, RAM, SSD model, OS build, Python/SQLite/PostgreSQL versions, and `ollama list` model digests (`359d7dd4bcda`, `78fad5d182a7`).
   - *Definition of Done:* JSON + Markdown hardware manifest generated on George's canonical benchmark machine.

5. **Task 1.5 — Implement `OllamaClient` with Deterministic Overrides (`ISS-05`, George, Parallel Track B — Days 3–4)**
   - *Action:* Build `ollama_client.py` enforcing `temperature=0.0`, `seed=42`, `think=False`, and extracting token counts and nanosecond durations.
   - *Definition of Done:* Unit/smoke test confirms `qwen3:4b` returns concise SQL in `<5` seconds on the toy `customers`/`orders` schema instead of 415 lines of `Thinking...`.

6. **Task 1.6 — Implement Read-Only `SQLiteAdapter`, `PostgresAdapter` & `sqlglot` Gatekeeper (`ISS-04`, Vicky, Parallel Track A — Days 4–5)**
   - *Action:* Implement both database adapters with `mode=ro` / `default_transaction_read_only=on`, 30s timeouts, deterministic DDL extraction, and `safety.py`.
   - *Definition of Done:* `test_adapters.py` and `test_safety.py` pass 100% on both SQLite and PostgreSQL fixtures.

7. **Task 1.7 — Download Raw Spider 1.0 & BIRD Mini-Dev Locally (`ISS-06` prep, Vicky, Parallel Track A — Days 5–6)**
   - *Action:* Download official Spider 1.0 dev and BIRD Mini-Dev (SQLite + PostgreSQL) archives into git-ignored `data/raw/` and record SHA-256 checksums + directory layout for `setup_datasets.py`.
   - *Definition of Done:* Raw benchmark files present locally and checksummed; sample BIRD schema imported into `Pythia`.

8. **Task 1.8 — Run Mandatory 10-Question Speed Calibration Pilot (`ISS-05`, George + Vicky, Convergence Gate — Day 7 / Dec 13)**
   - *Action:* Measure end-to-end speed of `qwen3:4b (think=False)`, `qwen3:4b (think=True, capped)`, and `phi4-mini:latest` across 10 real BIRD/Spider schemas on George's Ryzen 5 7430U.
   - *Definition of Done:* Empirical latency report committed (`results/pilot_10q/summary.md`), validating exact batch runtime schedule for Weeks 3–4.

---

## 9. Risk Assessment & Mitigation Matrix

| Risk Category | Severity | Likelihood | Concrete Technical Cause | Mitigation Strategy |
| :--- | :--- | :--- | :--- | :--- |
| **1. `qwen3:4b` Runaway Inference Time** | **Critical** | **Certain (if unmitigated)** | Default `thinking=true` + `temp=0.6` produced 415 lines on a 2-table schema ([first_response.txt](file:///c:/Users/georg/Desktop/pythiasql/qwen3-4b/first_response.txt#L21-L435)); wide BIRD schemas on CPU would take 3–6 min/query. | Explicitly pass `think=False` and `options={"temperature": 0.0, "seed": 42, "num_predict": 512}` via Ollama SDK; validate in Week 1 10-question pilot. |
| **2. CPU Thermal Throttling & Incomparable Timings** | **High** | **High** | Laptop CPUs throttle on battery or under background load; mixing timings from George's and Vicky's laptops violates [Instructions.pdf](file:///c:/Users/georg/Desktop/pythiasql/Instructions.pdf) Section 0.1. | Run **all** reported benchmarks on **one canonical workstation** (George's Ryzen 5 7430U) plugged into AC power, Windows High-Performance plan, `concurrency=1`, background apps closed. |
| **3. BIRD PostgreSQL Dump Import & Dialect Quirks** | **High** | **Medium** | Upstream BIRD PostgreSQL dumps sometimes have CSV encoding (`UTF8` vs `LATIN1`), case-sensitive double-quoted column names (`"Free Meal Count (K-12)"`), or schema collisions inside one DB. | Dedicate `ISS-06` & `ISS-07` in Week 2 to automated schema isolation (`Pythia.<db_id>`) and **100% Gold SQL execution validation** before running any LLM experiments. |
| **4. False Negatives in Execution Accuracy (EX)** | **High** | **Medium** | PostgreSQL returns `Decimal('12.50')` and `datetime.date(2026,1,1)` while SQLite returns `12.5` and `'2026-01-01'`; unordered queries return rows in different physical scan orders. | Build `normalizer.py` (`ISS-10`) normalizing numeric types to rounded floats, dates to ISO strings, and comparing as `Counter` multisets unless Gold SQL has top-level `ORDER BY`. |
| **5. Destructive or Hanging Model-Generated SQL** | **Medium** | **Medium** | 4B models can emit `DROP TABLE` or unconstrained 6-table Cartesian `JOIN`s that lock PostgreSQL/SQLite for hours during an overnight run. | Triple protection: `sqlglot` single-SELECT AST gate + read-only DB credentials/URI + hard **30-second per-query statement timeout**. |
| **6. Statistical Invalidity / Unpaired Samples** | **High** | **Low** | Comparing SQLite on 150 random BIRD questions against PostgreSQL on a *different* 150 questions invalidates paired McNemar testing. | Freeze deterministic `SEED=42` manifests (`ISS-06`) so SQLite and PostgreSQL evaluate the **exact same 150 BIRD + 32 Custom question IDs**, enabling valid paired McNemar tests across models, methods, and dialects. |
| **7. Holiday & Laptop Crash Deadline Risk** | **High** | **Medium** | Christmas/New Year interrupts active coding; an uncheckpointed 12-hour batch crash loses full nights of CPU compute. | Append-only per-query JSONL checkpointing (`ISS-12`) allows instant resume; schedule unattended runs over holiday breaks; complete all deliverables by **10 Jan 2027** (8-day buffer before **18 Jan 2027**). |

---

## 10. Questions & Decisions Requiring Team Sign-Off

### 10.1 Blocking Decisions (Needed Before Starting Sprint 1 & Creating GitHub Issues)
1. **Improved Prompting Method Approval:** Do you approve **Self-Correction with Execution Feedback (max 1 retry with RDBMS error message)** as our primary improved method over Few-Shot and Schema Pruning?
2. **`qwen3:4b` Thinking Mode Policy:** Do you approve running **`think=False`** at `temperature = 0` for all full-benchmark comparative runs (ensuring parity with `phi4-mini` and feasible CPU runtime), while documenting `think=False` vs `think=True` speed/accuracy on the initial 10-question pilot?
3. **Canonical Benchmark Machine & Vicky's Specs:** Do you confirm **George's AMD Ryzen 5 7430U (16 GB RAM, NVMe SSD)** as the single canonical machine for all reported timing/resource runs, and what **OS + Python version** is Vicky currently running so we align `requirements.txt` cleanly?
4. **Custom Dataset Target BIRD Database:** Between **`financial`** (8 tables: loans, accounts, transactions, cards, clients, districts — clean dates/numerics) and **`formula_1`** (13 tables: races, drivers, lap times, standings — rich window rankings), which BIRD database does Vicky prefer for the ≥30 custom queries?
5. **GitHub Automation Approval:** Once you review this plan, would you like us to install/authenticate GitHub CLI (`gh`) and automatically create the **Labels, 5 Milestones, and 18 Issues** on `Georgekon4002/pythiasql` (noting whether Vicky's GitHub username should be assigned directly)?

### 10.2 Optional / Non-Blocking Clarifications
1. **Official Course Header for Report & README:** Should the final report header cite *"Information Systems Analysis and Design / Information Management Systems"* (from your brief) or *"Advanced Topics in Database Systems (9th Semester ECE NTUA)"* (currently in [README.md](file:///c:/Users/georg/Desktop/pythiasql/README.md#L2))?
2. **Optional `think=True` Micro-Ablation:** If Week 4 finishes ahead of schedule, would you like an optional bonus section evaluating `qwen3:4b (think=True)` solely on the 32-question Custom Complex Dataset to see whether chain-of-thought helps on window functions and nested queries despite its latency cost?
