"""Idempotent GitHub Labels, Milestones, and 18 Issues setup script for `Georgekon4002/pythiasql`.

Incorporates all approved team decisions (19 Dec 2026):
- Course: Information Management Systems (NTUA)
- Improved Method: Self-Correction with Execution Feedback (max 1 retry)
- Qwen3 Thinking Policy: `think=False`, `temperature=0.0` for main runs; `think=True` vs `think=False` in 10-Q pilot
- Canonical Machine: George's AMD Ryzen 5 7430U (16 GB RAM); Vicky's dev machine: Intel Core i5-1135G7 (8 GB RAM, Python 3.15.3)
- Custom Dataset Target DB: BIRD `formula_1` (30+ dual-dialect complex queries)
- Team GitHub Handles: `Georgekon4002` (George) and `VickyPoly` (Vicky)
- Recalibrated Schedule: 19 Dec 2026 -> 14 Jan 2027 (+ 4-day submission buffer to 18 Jan 2027)

Usage:
    python scripts/setup_github_project.py --dry-run
    python scripts/setup_github_project.py --apply
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_SLUG = "Georgekon4002/pythiasql"

LABELS: list[tuple[str, str, str]] = [
    ("LLM", "1D76DB", "Local Ollama LLM integration, Qwen3-4B & Phi-4-mini configuration"),
    ("Database", "0052CC", "SQLite & PostgreSQL adapters, schema inspection & read-only safety"),
    ("Dataset", "5319E7", "BIRD Mini-Dev, Spider 1.0 dev & Custom formula_1 dataset preparation"),
    ("Agent", "0E8A16", "Prompt engineering, SQL extraction & Execution-Feedback Self-Correction"),
    ("Evaluation", "FBCA04", "Execution Accuracy (EX), result normalization & error taxonomy"),
    ("Statistics", "D93F0B", "Bootstrap 95% CIs, paired McNemar tests & latency percentiles"),
    ("Documentation", "0075CA", "README, methodology, dialect study & final academic report"),
    ("Infrastructure", "BFDADC", "Packaging, dependencies, Docker, telemetry & checkpoint runner"),
    ("Bug", "D73A4A", "Defects, regressions or cross-dialect execution failures"),
    ("Critical-Path", "B60205", "Blocking critical-path deliverable"),
    ("Reproducibility", "C2E0C6", "Seeds, pinned environments, Docker & end-to-end verification"),
]

MILESTONES: list[tuple[str, str, str]] = [
    (
        "M1: Foundation, Contracts & Speed Pilot",
        "2026-12-22T23:59:59Z",
        "Package skeleton, shared Pydantic contracts, read-only SQLite/PostgreSQL adapters, hardware report & mandatory 10-question CPU speed pilot (think=False vs think=True).",
    ),
    (
        "M2: Datasets, Gold Validation & Core Agent",
        "2026-12-28T23:59:59Z",
        "BIRD-150 & Spider-100 SEED=42 manifests, 400 Gold SQL verification, Zero-Shot + 1-Retry Self-Correction agent & EX result-set normalizer.",
    ),
    (
        "M3: Custom formula_1 Dataset, Runner & Zero-Shot Runs",
        "2027-01-03T23:59:59Z",
        "32 dual-dialect complex queries on BIRD formula_1, resumable JSONL checkpoint runner & full Zero-Shot baseline execution on canonical Ryzen 5 7430U.",
    ),
    (
        "M4: Self-Correction Runs, Statistics & Error Analysis",
        "2027-01-09T23:59:59Z",
        "Full 1-Retry Self-Correction runs, 1 cold + 5 warm timing benchmark, Bootstrap 95% CIs, paired McNemar tests & 5-category dialect/error study.",
    ),
    (
        "M5: Reproducibility, Final Report & Submission",
        "2027-01-14T23:59:59Z",
        "Dockerfile & clean-clone audit on Vicky's laptop, final Information Management Systems report, v1.0.0-llmsql1 Git tag & 4-day buffer ahead of 18 Jan 2027 deadline.",
    ),
]


@dataclass(frozen=True)
class IssueDef:
    code: str
    title: str
    milestone: str
    labels: tuple[str, ...]
    owner: str
    reviewer: str
    priority: str
    effort: str
    dependencies: str
    target_date: str
    scope: str
    acceptance: str


ISSUES: list[IssueDef] = [
    IssueDef(
        code="ISS-01",
        title="[ISS-01] Initialize Python Package Skeleton, Cross-Version Dependencies & Repo Hygiene",
        milestone=MILESTONES[0][0],
        labels=("Infrastructure", "Critical-Path", "Reproducibility"),
        owner="Georgekon4002",
        reviewer="VickyPoly",
        priority="P0-Critical",
        effort="4h",
        dependencies="None",
        target_date="2026-12-20",
        scope="Scaffold `src/pythiasql/`, `tests/`, `.env.example`, `pyproject.toml` (`requires-python >= 3.12` supporting George's Python 3.14.6 and Vicky's Python 3.15.3), and `requirements.txt` while preserving Iteration-0 LLM transcripts.",
        acceptance="- Fresh virtual environment install + `pytest` passes on both George's (16 GB, Py 3.14.6) and Vicky's (8 GB, Py 3.15.3) Windows 11 machines.\n- Preliminary `qwen3-4b/` and `phi4-mini/` outputs remain intact.",
    ),
    IssueDef(
        code="ISS-02",
        title="[ISS-02] Define Shared Pydantic Data Contracts, Abstract Interfaces & Config Loader",
        milestone=MILESTONES[0][0],
        labels=("Agent", "Infrastructure", "Critical-Path"),
        owner="Georgekon4002",
        reviewer="VickyPoly",
        priority="P0-Critical",
        effort="5h",
        dependencies="ISS-01",
        target_date="2026-12-20",
        scope="Implement immutable Pydantic v2 contracts in `contracts.py`, environment/YAML configuration in `config.py` (`SEED=42`, `num_ctx=4096` RAM safeguard for 8 GB machines), and abstract `DatabaseAdapter` / `LLMClient` protocols.",
        acceptance="- JSONL round-trip serialization unit tests pass.\n- Both team members code strictly against `contracts.py` interfaces.",
    ),
    IssueDef(
        code="ISS-03",
        title="[ISS-03] Automate PostgreSQL `Pythia` Read-Only Provisioning & Hardware/Software Report",
        milestone=MILESTONES[0][0],
        labels=("Database", "Infrastructure", "Reproducibility"),
        owner="VickyPoly",
        reviewer="Georgekon4002",
        priority="P0-Critical",
        effort="5h",
        dependencies="ISS-01",
        target_date="2026-12-21",
        scope="Provide `scripts/setup_postgres.py`, `scripts/sql/init_pythia.sql`, `docker-compose.yml`, and `scripts/collect_hw_info.py` capturing CPU, AVX2/AVX-512 SIMD flags, RAM, SSD, OS, Python/SQLite/PostgreSQL/Ollama versions, and model digests.",
        acceptance="- `pythia_reader` role connects with `default_transaction_read_only=on` and `statement_timeout='30s'`.\n- `docs/hardware_software_report.md` generated on canonical Ryzen 5 7430U workstation.",
    ),
    IssueDef(
        code="ISS-04",
        title="[ISS-04] Implement Read-Only SQLite & PostgreSQL Adapters, DDL Inspector & SQLGlot Safety Gate",
        milestone=MILESTONES[0][0],
        labels=("Database", "Critical-Path"),
        owner="VickyPoly",
        reviewer="Georgekon4002",
        priority="P0-Critical",
        effort="8h",
        dependencies="ISS-02, ISS-03",
        target_date="2026-12-22",
        scope="Implement `SQLiteAdapter` (`mode=ro` URI + progress-handler timeout), `PostgresAdapter` (per-DB schema `search_path` inside `Pythia` + read-only transaction + 30s timeout), deterministic DDL/PK/FK extractor, and `safety.py` (`sqlglot` single-SELECT gate).",
        acceptance="- `test_safety.py` and `test_adapters.py` verify DDL extraction, read-only `SELECT` execution, hard query timeouts, and 100% blocking of `DROP`/`DELETE`/`INSERT`/writable-CTE/`SELECT INTO`/multi-statement SQL.",
    ),
    IssueDef(
        code="ISS-05",
        title="[ISS-05] Implement Ollama Client & Run Mandatory 10-Question CPU Speed Calibration Pilot",
        milestone=MILESTONES[0][0],
        labels=("LLM", "Critical-Path"),
        owner="Georgekon4002",
        reviewer="VickyPoly",
        priority="P0-Critical",
        effort="7h",
        dependencies="ISS-02",
        target_date="2026-12-22",
        scope="Implement `OllamaClient` (`temperature=0.0`, `seed=42`, `num_ctx=4096`, `think` toggle, token & duration telemetry) and run the mandatory 10-question speed pilot comparing `phi4-mini:latest`, `qwen3:4b (think=False)`, and `qwen3:4b (think=True)` on George's Ryzen 5 7430U.",
        acceptance="- Empirical speed, token count, and CPU/RAM telemetry saved to `results/pilot_10q/`.\n- Batch runtime budget verified for Milestones 3 and 4.",
    ),
    IssueDef(
        code="ISS-06",
        title="[ISS-06] Ingest BIRD Mini-Dev (150 Stratified) & Spider 1.0 Dev (100 Stratified) with Frozen Manifests",
        milestone=MILESTONES[1][0],
        labels=("Dataset", "Reproducibility", "Critical-Path"),
        owner="VickyPoly",
        reviewer="Georgekon4002",
        priority="P0-Critical",
        effort="8h",
        dependencies="ISS-04",
        target_date="2026-12-26",
        scope="Build `scripts/setup_datasets.py` and `sampler.py` (`SEED=42`) to import BIRD Mini-Dev SQLite + PostgreSQL schemas into `Pythia.<db_id>`, load Spider 1.0 dev SQLite DBs, and commit frozen manifests `data/manifests/bird_minidev_150.json` and `data/manifests/spider_dev_100.json`.",
        acceptance="- Re-running `sampler.py` produces byte-identical manifests.\n- All 150 BIRD `question_id`s match 1:1 between SQLite and PostgreSQL.",
    ),
    IssueDef(
        code="ISS-07",
        title="[ISS-07] Verify All 400 Benchmark Gold SQL Queries Across SQLite & PostgreSQL",
        milestone=MILESTONES[1][0],
        labels=("Dataset", "Database", "Critical-Path"),
        owner="VickyPoly",
        reviewer="Georgekon4002",
        priority="P0-Critical",
        effort="6h",
        dependencies="ISS-06",
        target_date="2026-12-27",
        scope="Implement `scripts/validate_gold_sql.py` executing 150 BIRD SQLite + 150 BIRD PostgreSQL + 100 Spider SQLite Gold queries through the read-only adapters to confirm zero execution/encoding failures prior to LLM runs.",
        acceptance="- 400/400 Gold queries execute cleanly within 30s timeout and log baseline Gold DB execution latency.",
    ),
    IssueDef(
        code="ISS-08",
        title="[ISS-08] Finalize Zero-Shot & 1-Retry Execution-Feedback Prompt Templates & SQL Extractor",
        milestone=MILESTONES[1][0],
        labels=("Agent", "LLM", "Critical-Path"),
        owner="Georgekon4002",
        reviewer="VickyPoly",
        priority="P0-Critical",
        effort="8h",
        dependencies="ISS-04, ISS-05",
        target_date="2026-12-27",
        scope="Finalize dialect-specific prompt templates (`prompts.py`, supporting BIRD `evidence` hints and 1-retry RDBMS error feedback) and deterministic `extractor.py` verified against Iteration-0 transcripts and malformed LLM edge cases.",
        acceptance="- `test_extractor.py` passes 100% on `qwen3-4b/first_response.txt`, `phi4-mini/first_response.txt`, XML `<think>`, markdown fences, and trailing prose.",
    ),
    IssueDef(
        code="ISS-09",
        title="[ISS-09] Wire End-to-End TextToSQLAgent Orchestrator & `psutil` Resource Telemetry",
        milestone=MILESTONES[1][0],
        labels=("Agent", "Evaluation", "Critical-Path"),
        owner="Georgekon4002",
        reviewer="VickyPoly",
        priority="P0-Critical",
        effort="8h",
        dependencies="ISS-08",
        target_date="2026-12-28",
        scope="Integrate `TextToSQLAgent` (`orchestrator.py`) with `ResourceMonitor` (`telemetry.py`) to record decomposed wall-clock latency (`T_llm`, `T_db`, `T_e2e`), token usage, and CPU % / peak RSS MB across Zero-Shot and Self-Correction.",
        acceptance="- Integration test executes end-to-end across SQLite and PostgreSQL fixtures and emits schema-valid `EvaluationRecord` JSONL entries.",
    ),
    IssueDef(
        code="ISS-10",
        title="[ISS-10] Validate Cross-Dialect Execution Accuracy (EX) Result-Set Normalizer",
        milestone=MILESTONES[1][0],
        labels=("Evaluation", "Database", "Critical-Path"),
        owner="VickyPoly",
        reviewer="Georgekon4002",
        priority="P0-Critical",
        effort="7h",
        dependencies="ISS-04, ISS-07",
        target_date="2026-12-28",
        scope="Harden and verify `normalizer.py` across `Decimal` vs `float` rounding (`1e-6`), `date`/`datetime` vs ISO strings, `NULL`s, column-alias independence, and `sqlglot`-detected top-level `ORDER BY` vs multiset comparison.",
        acceptance="- `test_normalizer.py` covers 20+ cross-dialect equivalence/inequivalence cases; verified on BIRD-150 SQLite vs PostgreSQL Gold result sets.",
    ),
    IssueDef(
        code="ISS-11",
        title="[ISS-11] Author & Dual-Dialect Validate Custom Complex Dataset (32 Queries on BIRD `formula_1`)",
        milestone=MILESTONES[2][0],
        labels=("Dataset", "Database", "Critical-Path"),
        owner="VickyPoly",
        reviewer="Georgekon4002",
        priority="P0-Critical",
        effort="10h",
        dependencies="ISS-07, ISS-10",
        target_date="2026-12-31",
        scope="Author 32 original complex questions over BIRD `formula_1` stratified across 3 complexity tiers covering multi-table joins (3-5 tables), nested subqueries, `GROUP BY`/`HAVING` aggregations, and window functions (`RANK`, `DENSE_RANK`, `LAG`, `SUM() OVER`), with verified Gold SQL for both SQLite and PostgreSQL.",
        acceptance="- Committed `data/custom/custom_formula1_32.json` where 32/32 SQLite Gold queries and 32/32 PostgreSQL Gold queries execute cleanly and return identical normalized result sets.",
    ),
    IssueDef(
        code="ISS-12",
        title="[ISS-12] Build Crash-Resumable JSONL Experiment Runner & `1 Cold + 5 Warm` Timing Harness",
        milestone=MILESTONES[2][0],
        labels=("Infrastructure", "Evaluation", "Critical-Path"),
        owner="Georgekon4002",
        reviewer="VickyPoly",
        priority="P0-Critical",
        effort="8h",
        dependencies="ISS-09, ISS-10",
        target_date="2026-12-31",
        scope="Implement `runner/engine.py` and `scripts/run_experiment.py` with append-only JSONL checkpointing/resume, sequential closed-loop execution (`concurrency=1`), cold-start model eviction (`keep_alive=0`), and `N=5` warm-run repetition loop (`keep_alive='30m'`).",
        acceptance="- Interrupted batch resumes cleanly from last completed `item_id` without duplicate LLM calls.\n- Generated SQL persisted for every evaluated question.",
    ),
    IssueDef(
        code="ISS-13",
        title="[ISS-13] Execute Full Zero-Shot Baseline Suite (464 Instances x 2 Models on Canonical Machine)",
        milestone=MILESTONES[2][0],
        labels=("LLM", "Evaluation", "Critical-Path"),
        owner="Georgekon4002",
        reviewer="VickyPoly",
        priority="P0-Critical",
        effort="6h active (+ unattended CPU batch)",
        dependencies="ISS-07, ISS-11, ISS-12",
        target_date="2027-01-03",
        scope="Run full Zero-Shot baseline (`temperature=0`, `qwen3:4b` `think=False`, `phi4-mini:latest`) across Spider-100 (SQLite), BIRD-150 (SQLite + PostgreSQL), and Custom-`formula_1`-32 (SQLite + PostgreSQL) on George's canonical Ryzen 5 7430U under AC power.",
        acceptance="- Complete JSONL logs committed under `results/runs/zero_shot/` with 0 missing items.",
    ),
    IssueDef(
        code="ISS-14",
        title="[ISS-14] Execute 1-Retry Self-Correction Suite & `1 Cold + 5 Warm` Multi-Run Timing Benchmark",
        milestone=MILESTONES[3][0],
        labels=("Agent", "Evaluation", "Critical-Path"),
        owner="Georgekon4002",
        reviewer="VickyPoly",
        priority="P0-Critical",
        effort="6h active (+ unattended CPU batch)",
        dependencies="ISS-13",
        target_date="2027-01-06",
        scope="Run 1-Retry Execution-Feedback Self-Correction across all 464 instances x 2 models on George's canonical workstation, plus the dedicated `1 cold (discarded warm-up) + 5 warm` timing repeatability suite on the 30-question stratified timing subset.",
        acceptance="- Complete JSONL logs committed under `results/runs/self_correction/` and `results/runs/timing_5x/`.",
    ),
    IssueDef(
        code="ISS-15",
        title="[ISS-15] Implement Statistical Analysis Engine (Bootstrap 95% CIs, Paired McNemar & Percentiles)",
        milestone=MILESTONES[3][0],
        labels=("Statistics", "Evaluation"),
        owner="Georgekon4002",
        reviewer="VickyPoly",
        priority="P1-High",
        effort="8h",
        dependencies="ISS-14",
        target_date="2027-01-09",
        scope="Implement `statistics.py`, `plots.py`, and `scripts/analyze_results.py` computing 10,000-resample Bootstrap 95% CIs for EX (`SEED=42`), exact/chi2 paired McNemar tests (models, methods, dialects), latency `p50/p95/p99` & 5-run mean/median +- 95% CI, and publication figures.",
        acceptance="- Deterministic generation of `results/summaries/*.csv` and `results/figures/*.png` verified by `test_statistics.py`.",
    ),
    IssueDef(
        code="ISS-16",
        title="[ISS-16] Perform 5-Category Error Classification & SQLite vs PostgreSQL Dialect Analysis",
        milestone=MILESTONES[3][0],
        labels=("Evaluation", "Database", "Documentation"),
        owner="VickyPoly",
        reviewer="Georgekon4002",
        priority="P1-High",
        effort="9h",
        dependencies="ISS-14",
        target_date="2027-01-09",
        scope="Implement `error_taxonomy.py` classifying all `EX=0` failures into `joins`, `nesting`, `aggregation`, `schema_linking`, and `dialect_errors`, perform manual audit, and write `docs/dialect_comparison.md` (date functions, `LIMIT`, strict `GROUP BY`, quoting/case sensitivity, type casts).",
        acceptance="- 100% of failed predictions categorized and audited; concrete cross-dialect SQL failure & Self-Correction repair examples documented.",
    ),
    IssueDef(
        code="ISS-17",
        title="[ISS-17] Finalize `Dockerfile`, End-to-End CLI Scripts & Clean-Clone Reproducibility Audit",
        milestone=MILESTONES[4][0],
        labels=("Infrastructure", "Documentation", "Reproducibility", "Critical-Path"),
        owner="VickyPoly",
        reviewer="Georgekon4002",
        priority="P0-Critical",
        effort="8h",
        dependencies="ISS-15, ISS-16",
        target_date="2027-01-12",
        scope="Finalize `Dockerfile`, reproduction how-to scripts, `docs/hardware_software_report.md`, and comprehensive `README.md`. Perform a clean-clone verification on Vicky's Windows 11 laptop and Docker container.",
        acceptance="- Fresh clone + documented setup steps execute smoke test and regenerate all statistical tables/figures cleanly.",
    ),
    IssueDef(
        code="ISS-18",
        title="[ISS-18] Co-Author Final Report (`Information Management Systems`), Tag `v1.0.0-llmsql1` & Submit",
        milestone=MILESTONES[4][0],
        labels=("Documentation", "Statistics", "Critical-Path"),
        owner="Georgekon4002",
        reviewer="VickyPoly",
        priority="P0-Critical",
        effort="12h each",
        dependencies="ISS-15, ISS-16, ISS-17",
        target_date="2027-01-14",
        scope="Co-author the final NTUA Information Management Systems academic report covering methodology, hardware/software specs, EX + Bootstrap CIs, McNemar tests, 5x cold/warm latency percentiles & resources, dialect comparison, and 5-category error taxonomy. Tag `v1.0.0-llmsql1` and embed commit hash in report ahead of the 18 Jan 2027 deadline.",
        acceptance="- All `Instructions.pdf` Section 0 and Section 2 grading criteria verified; final tag & commit hash pushed and cited in PDF report.",
    ),
]


def resolve_gh_binary() -> str:
    found = shutil.which("gh")
    if found:
        return found
    win_default = Path(r"C:\Program Files\GitHub CLI\gh.exe")
    if win_default.is_file():
        return str(win_default)
    raise FileNotFoundError("GitHub CLI (`gh`) not found. Install via `winget install --id GitHub.cli`.")


def run_gh(gh_bin: str, args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        [gh_bin, *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} failed (code {proc.returncode}): {proc.stderr.strip()}")
    return proc


def format_issue_body(issue: IssueDef) -> str:
    return (
        f"## Scope & Description\n{issue.scope}\n\n"
        f"## Metadata\n"
        f"- **Course:** Information Management Systems (NTUA) — `LLMSQL1`\n"
        f"- **Primary Owner:** @{issue.owner}\n"
        f"- **Secondary Reviewer:** @{issue.reviewer}\n"
        f"- **Priority:** `{issue.priority}`\n"
        f"- **Estimated Effort:** `{issue.effort}`\n"
        f"- **Dependencies:** `{issue.dependencies}`\n"
        f"- **Target Completion Date:** `{issue.target_date}`\n\n"
        f"## Acceptance Criteria\n{issue.acceptance}\n"
    )


def apply_github_setup(gh_bin: str) -> int:
    auth = run_gh(gh_bin, ["auth", "status"], check=False)
    if auth.returncode != 0:
        print(
            "[ACTION REQUIRED] GitHub CLI is installed but not logged in yet.\n"
            f'Run:  "{gh_bin}" auth login\n'
            "Then re-run:  python scripts/setup_github_project.py --apply",
            file=sys.stderr,
        )
        return 2

    print(f"[1/3] Syncing {len(LABELS)} Labels on {REPO_SLUG}...")
    for name, color, desc in LABELS:
        run_gh(
            gh_bin,
            ["label", "create", name, "--repo", REPO_SLUG, "--color", color, "--description", desc, "--force"],
        )
        print(f"  [OK] Label: {name}")

    print(f"[2/3] Syncing {len(MILESTONES)} Milestones on {REPO_SLUG}...")
    existing_ms_proc = run_gh(gh_bin, ["api", f"repos/{REPO_SLUG}/milestones?state=all&per_page=100"])
    existing_ms = {m["title"]: m["number"] for m in json.loads(existing_ms_proc.stdout)}
    for title, due_on, desc in MILESTONES:
        if title in existing_ms:
            num = existing_ms[title]
            run_gh(
                gh_bin,
                [
                    "api",
                    "--method",
                    "PATCH",
                    f"repos/{REPO_SLUG}/milestones/{num}",
                    "-f",
                    f"title={title}",
                    "-f",
                    f"due_on={due_on}",
                    "-f",
                    f"description={desc}",
                ],
            )
            print(f"  [OK] Updated Milestone #{num}: {title}")
        else:
            created = run_gh(
                gh_bin,
                [
                    "api",
                    "--method",
                    "POST",
                    f"repos/{REPO_SLUG}/milestones",
                    "-f",
                    f"title={title}",
                    "-f",
                    f"due_on={due_on}",
                    "-f",
                    f"description={desc}",
                ],
            )
            num = json.loads(created.stdout)["number"]
            existing_ms[title] = num
            print(f"  [OK] Created Milestone #{num}: {title}")

    print(f"[3/3] Syncing {len(ISSUES)} Issues on {REPO_SLUG}...")
    existing_iss_proc = run_gh(
        gh_bin,
        ["issue", "list", "--repo", REPO_SLUG, "--state", "all", "--limit", "200", "--json", "number,title"],
    )
    existing_titles = {item["title"]: item["number"] for item in json.loads(existing_iss_proc.stdout)}

    for issue in ISSUES:
        if any(t.startswith(f"[{issue.code}]") for t in existing_titles):
            print(f"  [SKIP] Already exists: {issue.title}")
            continue

        body = format_issue_body(issue)
        base_cmd = [
            "issue",
            "create",
            "--repo",
            REPO_SLUG,
            "--title",
            issue.title,
            "--body",
            body,
            "--milestone",
            issue.milestone,
        ]
        for lbl in issue.labels:
            base_cmd.extend(["--label", lbl])

        # Attempt assigning directly; if collaborator invite for VickyPoly is still pending, retry without --assignee
        proc = run_gh(gh_bin, [*base_cmd, "--assignee", issue.owner], check=False)
        if proc.returncode != 0 and issue.owner != "Georgekon4002":
            print(
                f"  [WARN] Could not assign @{issue.owner} directly (ensure @{issue.owner} accepted collaborator invite); creating issue with owner in body..."
            )
            proc = run_gh(gh_bin, base_cmd, check=True)
        elif proc.returncode != 0:
            raise RuntimeError(f"Failed creating {issue.code}: {proc.stderr.strip()}")
        print(f"  [OK] Created {issue.code}: {proc.stdout.strip()}")

    print("[DONE] All GitHub Labels, Milestones, and 18 Issues are configured!")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision PythiaSQL GitHub Labels, Milestones & Issues.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="Validate payload and print summary without calling GitHub API.")
    group.add_argument("--apply", action="store_true", help="Create/update Labels, Milestones, and Issues on GitHub via `gh`.")
    args = parser.parse_args()

    if args.dry_run:
        print(f"[DRY-RUN] Repository: {REPO_SLUG}")
        print(f"[DRY-RUN] Labels ({len(LABELS)}): {', '.join(lbl[0] for lbl in LABELS)}")
        print(f"[DRY-RUN] Milestones ({len(MILESTONES)}):")
        for title, due, _ in MILESTONES:
            print(f"  - {title} (due {due})")
        print(f"[DRY-RUN] Issues ({len(ISSUES)}):")
        for iss in ISSUES:
            print(f"  - {iss.title} | Owner: @{iss.owner} | Reviewer: @{iss.reviewer} | Target: {iss.target_date}")
        return 0

    gh_bin = resolve_gh_binary()
    return apply_github_setup(gh_bin)


if __name__ == "__main__":
    raise SystemExit(main())
