# PythiaSQL — Local Text-to-SQL Benchmarking & Evaluation Framework (`LLMSQL1`)

**Course:** Information Management Systems  
**University:** National Technical University of Athens (NTUA)  
**Assigned Combination (`LLMSQL1`):** `Qwen3 (4B)`, `Phi-4-mini (3.8B)`, `SQLite`, `PostgreSQL`  
**Team:** George (`@Georgekon4002`) & Vicky (`@VickyPoly`)  
**Submission Deadline:** 18 January 2027

---

## 1. Overview

**PythiaSQL** is a reproducible Python experimental framework for evaluating local 4-bit quantized Large Language Models on natural-language-to-SQL generation across **SQLite** and **PostgreSQL** dialects.

### Approved Methodological Configuration
- **Local Open-Weight Models (via Ollama, `Q4_K_M` 4-bit):**
  - `qwen3:4b-instruct` (`Qwen3-4B-Instruct-2507`, 4.0B `Q4_K_M`, `temperature = 0.0`, `seed = 42` — non-thinking variant for primary fair comparison) and `qwen3:4b` (`Qwen3-4B-Thinking-2507`, 4.0B `Q4_K_M`, `think = True` — thinking variant benchmarked in the 10-question pilot)
  - `phi4-mini:latest` (`Phi-4-mini-instruct`, 3.8B `Q4_K_M`, `temperature = 0.0`, `seed = 42`)
  - Context window explicitly bounded to `num_ctx = 4096` so KV-cache memory runs reliably across both 16 GB and 8 GB RAM workstations.
- **Prompting Strategies:**
  1. **Zero-Shot Prompting** (dialect-aware DDL schema + optional domain `evidence` + question)
  2. **Self-Correction with Execution Feedback** (max **1 retry** returning the exact SQLite/PostgreSQL error message when Attempt 1 fails execution)
- **Benchmark Datasets (464 instances per `(model, method)` configuration):**
  1. **BIRD Mini-Dev:** 150 stratified questions (`simple`, `moderate`, `challenging`), executed on **both SQLite and PostgreSQL** (300 paired instances).
  2. **Spider 1.0 Dev:** 100 stratified baseline questions, executed on **SQLite only** (100 instances).
  3. **Custom Complex Dataset (`formula_1`):** ≥30 original queries over BIRD's `formula_1` database featuring multi-table joins, nested subqueries, `GROUP BY`/`HAVING` aggregations, and window functions, authored and validated for **both SQLite and PostgreSQL**.
- **Hardware Fairness Rule:** All reported timing, token throughput, and CPU/RAM telemetry runs execute exclusively on the **single canonical workstation** (George's AMD Ryzen 5 7430U, 6C/12T, AVX2, 16 GB RAM, NVMe SSD, Windows 11) in closed-loop sequential mode (`concurrency = 1`).

---

## 2. Quickstart Setup (George & Vicky)

### 2.1 Clone & Create Local Virtual Environment

```powershell
git clone https://github.com/Georgekon4002/pythiasql.git
cd pythiasql
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

- **On Python 3.14.x (Canonical Workstation):**
  ```powershell
  pip install -r requirements.txt
  pip install -e . --no-deps
  ```
- **On Python 3.15.x / 3.12+ (Secondary Dev Workstation, e.g., Vicky's Windows 11 Python 3.15.3):**
  ```powershell
  pip install -e ".[dev]"
  ```

### 2.2 Pull Pinned Local Ollama Models

```powershell
ollama pull qwen3:4b-instruct
ollama pull qwen3:4b
ollama pull phi4-mini:latest
ollama list
```

### 2.3 Configure PostgreSQL (`Pythia` Database)

1. Copy `.env.example` to `.env` and set your local `PYTHIA_POSTGRES_ADMIN_PASSWORD`:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Provision the least-privilege read-only role (`pythia_reader` with `default_transaction_read_only = on` and `statement_timeout = '30s'`):
   ```powershell
   python scripts/setup_postgres.py
   ```
   *(Alternatively, run containerized PostgreSQL via `docker compose up -d postgres`.)*

### 2.4 Verify Test Suite & Hardware Inventory

```powershell
pytest -v
python scripts/collect_hw_info.py
```

### 2.5 Run Sprint 1 Mandatory 10-Question Speed Calibration Pilot

```powershell
python scripts/run_pilot_10q.py
```
Outputs per-question JSONL traces and aggregated latency/token/accuracy summaries to `results/pilot_10q/pilot_summary.md`.

### 2.6 Sync GitHub Labels, Milestones & 18 Issues

Authenticate GitHub CLI once and run the idempotent provisioner:

```powershell
"C:\Program Files\GitHub CLI\gh.exe" auth login
python scripts/setup_github_project.py --apply
```

---

## 3. Repository Structure

- `src/pythiasql/contracts.py` — Immutable Pydantic v2 data models shared across all modules
- `src/pythiasql/config.py` — `.env` and YAML experiment configuration (`SEED = 42`)
- `src/pythiasql/db/` — Read-only `SQLiteAdapter`, `PostgresAdapter` (schema-isolated inside `Pythia`), and `sqlglot` AST safety gatekeeper (`safety.py`)
- `src/pythiasql/llm/` — Deterministic `OllamaClient` (`temperature = 0`, `think` control, prefill/eval token & duration metrics)
- `src/pythiasql/agent/` — Dialect-aware Zero-Shot & 1-Retry Self-Correction prompts, SQL extractor, and `TextToSQLAgent`
- `src/pythiasql/evaluation/` — Cross-dialect result-set normalizer & Execution Accuracy (`EX`) comparator
- `src/pythiasql/runner/` — `psutil` CPU & RSS memory telemetry monitor
- `scripts/` — Setup, hardware inventory, 10-question pilot, and GitHub project automation scripts
- `tests/` — Automated `pytest` suite (including regression tests on Iteration-0 transcripts in `qwen3-4b/` and `phi4-mini/`)
