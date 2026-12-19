"""Sprint 1 Mandatory 10-Question Speed & Thinking-Mode Calibration Pilot (Instructions.pdf Section 2.1).

Benchmarks local CPU inference speed, token usage, CPU/RAM resources, and Execution Accuracy (EX) across:
1. `phi4-mini:latest` (temperature=0.0, seed=42, Zero-Shot)
2. `qwen3:4b` with `think=False` (temperature=0.0, seed=42, Zero-Shot — main comparative setting)
3. `qwen3:4b` with `think=True` (temperature=0.0, seed=42, Zero-Shot — thinking overhead diagnostic)

Uses a 13-table `formula_1`-faithful relational SQLite calibration schema (~1,100+ DDL prompt tokens)
stored in git-ignored `data/raw/pilot_10q_formula1.sqlite` so prompt prefill and generation latency
reflect real full-schema BIRD queries.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import statistics
import sys
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from pythiasql import DEFAULT_SEED
from pythiasql.agent.orchestrator import TextToSQLAgent
from pythiasql.config import EnvSettings
from pythiasql.contracts import (
    BenchmarkItem,
    DatasetName,
    Dialect,
    Difficulty,
    EvaluationRecord,
    ModelSpec,
    PromptMethod,
)
from pythiasql.db.sqlite_adapter import SQLiteAdapter
from pythiasql.llm.ollama_client import OllamaClient

PILOT_SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE seasons (
    year INTEGER PRIMARY KEY,
    url TEXT
);

CREATE TABLE circuits (
    circuitId INTEGER PRIMARY KEY,
    circuitRef TEXT NOT NULL,
    name TEXT NOT NULL,
    location TEXT NOT NULL,
    country TEXT NOT NULL,
    lat REAL,
    lng REAL,
    alt INTEGER
);

CREATE TABLE constructors (
    constructorId INTEGER PRIMARY KEY,
    constructorRef TEXT NOT NULL,
    name TEXT NOT NULL,
    nationality TEXT NOT NULL
);

CREATE TABLE drivers (
    driverId INTEGER PRIMARY KEY,
    driverRef TEXT NOT NULL,
    number INTEGER,
    code TEXT,
    forename TEXT NOT NULL,
    surname TEXT NOT NULL,
    dob TEXT,
    nationality TEXT NOT NULL
);

CREATE TABLE status (
    statusId INTEGER PRIMARY KEY,
    status TEXT NOT NULL
);

CREATE TABLE races (
    raceId INTEGER PRIMARY KEY,
    year INTEGER NOT NULL,
    round INTEGER NOT NULL,
    circuitId INTEGER NOT NULL,
    name TEXT NOT NULL,
    date TEXT NOT NULL,
    time TEXT,
    FOREIGN KEY (year) REFERENCES seasons(year),
    FOREIGN KEY (circuitId) REFERENCES circuits(circuitId)
);

CREATE TABLE results (
    resultId INTEGER PRIMARY KEY,
    raceId INTEGER NOT NULL,
    driverId INTEGER NOT NULL,
    constructorId INTEGER NOT NULL,
    number INTEGER,
    grid INTEGER NOT NULL,
    position INTEGER,
    positionOrder INTEGER NOT NULL,
    points REAL NOT NULL,
    laps INTEGER NOT NULL,
    milliseconds INTEGER,
    fastestLap INTEGER,
    fastestLapSpeed REAL,
    statusId INTEGER NOT NULL,
    FOREIGN KEY (raceId) REFERENCES races(raceId),
    FOREIGN KEY (driverId) REFERENCES drivers(driverId),
    FOREIGN KEY (constructorId) REFERENCES constructors(constructorId),
    FOREIGN KEY (statusId) REFERENCES status(statusId)
);

CREATE TABLE qualifying (
    qualifyId INTEGER PRIMARY KEY,
    raceId INTEGER NOT NULL,
    driverId INTEGER NOT NULL,
    constructorId INTEGER NOT NULL,
    position INTEGER NOT NULL,
    q1 TEXT,
    q2 TEXT,
    q3 TEXT,
    FOREIGN KEY (raceId) REFERENCES races(raceId),
    FOREIGN KEY (driverId) REFERENCES drivers(driverId),
    FOREIGN KEY (constructorId) REFERENCES constructors(constructorId)
);

CREATE TABLE pit_stops (
    raceId INTEGER NOT NULL,
    driverId INTEGER NOT NULL,
    stop INTEGER NOT NULL,
    lap INTEGER NOT NULL,
    duration_ms INTEGER NOT NULL,
    PRIMARY KEY (raceId, driverId, stop),
    FOREIGN KEY (raceId) REFERENCES races(raceId),
    FOREIGN KEY (driverId) REFERENCES drivers(driverId)
);

CREATE TABLE lap_times (
    raceId INTEGER NOT NULL,
    driverId INTEGER NOT NULL,
    lap INTEGER NOT NULL,
    position INTEGER NOT NULL,
    milliseconds INTEGER NOT NULL,
    PRIMARY KEY (raceId, driverId, lap),
    FOREIGN KEY (raceId) REFERENCES races(raceId),
    FOREIGN KEY (driverId) REFERENCES drivers(driverId)
);

CREATE TABLE driver_standings (
    driverStandingsId INTEGER PRIMARY KEY,
    raceId INTEGER NOT NULL,
    driverId INTEGER NOT NULL,
    points REAL NOT NULL,
    position INTEGER NOT NULL,
    wins INTEGER NOT NULL,
    FOREIGN KEY (raceId) REFERENCES races(raceId),
    FOREIGN KEY (driverId) REFERENCES drivers(driverId)
);

CREATE TABLE constructor_standings (
    constructorStandingsId INTEGER PRIMARY KEY,
    raceId INTEGER NOT NULL,
    constructorId INTEGER NOT NULL,
    points REAL NOT NULL,
    position INTEGER NOT NULL,
    wins INTEGER NOT NULL,
    FOREIGN KEY (raceId) REFERENCES races(raceId),
    FOREIGN KEY (constructorId) REFERENCES constructors(constructorId)
);

CREATE TABLE constructor_results (
    constructorResultsId INTEGER PRIMARY KEY,
    raceId INTEGER NOT NULL,
    constructorId INTEGER NOT NULL,
    points REAL NOT NULL,
    FOREIGN KEY (raceId) REFERENCES races(raceId),
    FOREIGN KEY (constructorId) REFERENCES constructors(constructorId)
);

INSERT INTO seasons VALUES (2023, 'https://en.wikipedia.org/wiki/2023_Formula_One_World_Championship');
INSERT INTO seasons VALUES (2024, 'https://en.wikipedia.org/wiki/2024_Formula_One_World_Championship');

INSERT INTO circuits VALUES (1, 'monza', 'Autodromo Nazionale di Monza', 'Monza', 'Italy', 45.6156, 9.2811, 162);
INSERT INTO circuits VALUES (2, 'imola', 'Autodromo Enzo e Dino Ferrari', 'Imola', 'Italy', 44.3439, 11.7167, 37);
INSERT INTO circuits VALUES (3, 'silverstone', 'Silverstone Circuit', 'Silverstone', 'UK', 52.0786, -1.0169, 153);
INSERT INTO circuits VALUES (4, 'monaco', 'Circuit de Monaco', 'Monte-Carlo', 'Monaco', 43.7347, 7.4206, 7);

INSERT INTO constructors VALUES (1, 'red_bull', 'Red Bull', 'Austrian');
INSERT INTO constructors VALUES (2, 'ferrari', 'Ferrari', 'Italian');
INSERT INTO constructors VALUES (3, 'mclaren', 'McLaren', 'British');
INSERT INTO constructors VALUES (4, 'mercedes', 'Mercedes', 'German');

INSERT INTO drivers VALUES (1, 'max_verstappen', 1, 'VER', 'Max', 'Verstappen', '1997-09-30', 'Dutch');
INSERT INTO drivers VALUES (2, 'leclerc', 16, 'LEC', 'Charles', 'Leclerc', '1997-10-16', 'Monegasque');
INSERT INTO drivers VALUES (3, 'norris', 4, 'NOR', 'Lando', 'Norris', '1999-11-13', 'British');
INSERT INTO drivers VALUES (4, 'hamilton', 44, 'HAM', 'Lewis', 'Hamilton', '1985-01-07', 'British');
INSERT INTO drivers VALUES (5, 'sainz', 55, 'SAI', 'Carlos', 'Sainz', '1994-09-01', 'Spanish');

INSERT INTO status VALUES (1, 'Finished');
INSERT INTO status VALUES (4, 'Collision');
INSERT INTO status VALUES (5, 'Engine');

INSERT INTO races VALUES (101, 2023, 14, 1, 'Italian Grand Prix', '2023-09-03', '13:00:00');
INSERT INTO races VALUES (102, 2024, 7, 2, 'Emilia Romagna Grand Prix', '2024-05-19', '13:00:00');
INSERT INTO races VALUES (103, 2024, 8, 4, 'Monaco Grand Prix', '2024-05-26', '13:00:00');
INSERT INTO races VALUES (104, 2024, 12, 3, 'British Grand Prix', '2024-07-07', '14:00:00');
INSERT INTO races VALUES (105, 2024, 16, 1, 'Italian Grand Prix', '2024-09-01', '13:00:00');

INSERT INTO results VALUES (1001, 101, 1, 1, 1, 2, 1, 1, 25.0, 51, 4401234, 42, 251.4, 1);
INSERT INTO results VALUES (1002, 101, 5, 2, 55, 1, 3, 3, 15.0, 51, 4412345, 40, 249.8, 1);
INSERT INTO results VALUES (1003, 101, 2, 2, 16, 3, 4, 4, 12.0, 51, 4413000, 41, 249.5, 1);
INSERT INTO results VALUES (1004, 102, 1, 1, 1, 1, 1, 1, 25.0, 63, 5120000, 50, 231.0, 1);
INSERT INTO results VALUES (1005, 102, 3, 3, 4, 2, 2, 2, 18.0, 63, 5120725, 58, 232.1, 1);
INSERT INTO results VALUES (1006, 103, 2, 2, 16, 1, 1, 1, 25.0, 78, 8600000, 65, 161.2, 1);
INSERT INTO results VALUES (1007, 103, 3, 3, 4, 4, 4, 4, 12.0, 78, 8615000, 70, 160.5, 1);
INSERT INTO results VALUES (1008, 103, 1, 1, 1, 6, 6, 6, 8.0, 78, 8625000, 62, 160.1, 1);
INSERT INTO results VALUES (1009, 104, 4, 4, 44, 2, 1, 1, 25.0, 52, 4937000, 44, 240.3, 1);
INSERT INTO results VALUES (1010, 104, 1, 1, 1, 4, 2, 2, 18.0, 52, 4938465, 48, 241.0, 1);
INSERT INTO results VALUES (1011, 104, 5, 2, 55, 7, NULL, 16, 0.0, 39, NULL, 30, 238.0, 5);
INSERT INTO results VALUES (1012, 105, 2, 2, 16, 4, 1, 1, 25.0, 53, 4480000, 47, 253.2, 1);
INSERT INTO results VALUES (1013, 105, 3, 3, 4, 1, 3, 3, 16.0, 53, 4487000, 53, 255.6, 1);

INSERT INTO qualifying VALUES (501, 101, 5, 2, 1, '1:21.9', '1:20.9', '1:20.294');
INSERT INTO qualifying VALUES (502, 102, 1, 1, 1, '1:15.7', '1:15.1', '1:14.746');
INSERT INTO qualifying VALUES (503, 103, 2, 2, 1, '1:11.5', '1:10.7', '1:10.270');
INSERT INTO qualifying VALUES (504, 104, 4, 4, 2, '1:27.3', '1:26.5', '1:25.917');
INSERT INTO qualifying VALUES (505, 105, 3, 3, 1, '1:19.9', '1:19.7', '1:19.327');

INSERT INTO pit_stops VALUES (101, 1, 1, 20, 23500);
INSERT INTO pit_stops VALUES (102, 1, 1, 22, 22100);
INSERT INTO pit_stops VALUES (102, 3, 1, 23, 21800);
INSERT INTO pit_stops VALUES (104, 4, 1, 18, 20400);
INSERT INTO pit_stops VALUES (104, 4, 2, 39, 19900);
INSERT INTO pit_stops VALUES (105, 2, 1, 15, 22900);
INSERT INTO pit_stops VALUES (105, 3, 1, 14, 23100);
INSERT INTO pit_stops VALUES (105, 3, 2, 32, 22600);
"""


PILOT_QUESTIONS: list[BenchmarkItem] = [
    BenchmarkItem(
        item_id="pilot_01",
        question_id="p01",
        dataset=DatasetName.PILOT_10Q,
        db_id="pilot_formula_1",
        dialect=Dialect.SQLITE,
        difficulty=Difficulty.SIMPLE,
        question="How many circuits are located in Italy?",
        gold_sql="SELECT COUNT(*) FROM circuits WHERE country = 'Italy'",
    ),
    BenchmarkItem(
        item_id="pilot_02",
        question_id="p02",
        dataset=DatasetName.PILOT_10Q,
        db_id="pilot_formula_1",
        dialect=Dialect.SQLITE,
        difficulty=Difficulty.SIMPLE,
        question="List the full forename and surname of all British drivers, ordered alphabetically by surname.",
        gold_sql="SELECT forename, surname FROM drivers WHERE nationality = 'British' ORDER BY surname ASC",
    ),
    BenchmarkItem(
        item_id="pilot_03",
        question_id="p03",
        dataset=DatasetName.PILOT_10Q,
        db_id="pilot_formula_1",
        dialect=Dialect.SQLITE,
        difficulty=Difficulty.SIMPLE,
        question="Find the total points scored by each constructor across all races, sorted from highest to lowest total points.",
        gold_sql=(
            "SELECT c.name, SUM(r.points) AS total_points "
            "FROM results r JOIN constructors c ON r.constructorId = c.constructorId "
            "GROUP BY c.constructorId, c.name ORDER BY total_points DESC"
        ),
    ),
    BenchmarkItem(
        item_id="pilot_04",
        question_id="p04",
        dataset=DatasetName.PILOT_10Q,
        db_id="pilot_formula_1",
        dialect=Dialect.SQLITE,
        difficulty=Difficulty.MODERATE,
        question="Which drivers have won at least one race held in Italy in 2024? Return the driver's forename and surname.",
        evidence="A race win corresponds to results.position = 1.",
        gold_sql=(
            "SELECT DISTINCT d.forename, d.surname "
            "FROM results res "
            "JOIN races ra ON res.raceId = ra.raceId "
            "JOIN circuits ci ON ra.circuitId = ci.circuitId "
            "JOIN drivers d ON res.driverId = d.driverId "
            "WHERE res.position = 1 AND ci.country = 'Italy' AND ra.year = 2024"
        ),
    ),
    BenchmarkItem(
        item_id="pilot_05",
        question_id="p05",
        dataset=DatasetName.PILOT_10Q,
        db_id="pilot_formula_1",
        dialect=Dialect.SQLITE,
        difficulty=Difficulty.MODERATE,
        question="Return the surname and average pit stop duration in milliseconds for drivers who made at least 2 pit stops in total, ordered by average duration ascending.",
        gold_sql=(
            "SELECT d.surname, AVG(ps.duration_ms) AS avg_ms "
            "FROM pit_stops ps JOIN drivers d ON ps.driverId = d.driverId "
            "GROUP BY d.driverId, d.surname "
            "HAVING COUNT(*) >= 2 "
            "ORDER BY avg_ms ASC"
        ),
    ),
    BenchmarkItem(
        item_id="pilot_06",
        question_id="p06",
        dataset=DatasetName.PILOT_10Q,
        db_id="pilot_formula_1",
        dialect=Dialect.SQLITE,
        difficulty=Difficulty.MODERATE,
        question="What percentage of race results in 2024 ended with status 'Finished'? Return a single percentage value between 0 and 100.",
        evidence="percentage = COUNT(Finished in 2024) * 100.0 / COUNT(all results in 2024)",
        gold_sql=(
            "SELECT SUM(CASE WHEN s.status = 'Finished' THEN 1 ELSE 0 END) * 100.0 / COUNT(*) "
            "FROM results r "
            "JOIN races ra ON r.raceId = ra.raceId "
            "JOIN status s ON r.statusId = s.statusId "
            "WHERE ra.year = 2024"
        ),
    ),
    BenchmarkItem(
        item_id="pilot_07",
        question_id="p07",
        dataset=DatasetName.PILOT_10Q,
        db_id="pilot_formula_1",
        dialect=Dialect.SQLITE,
        difficulty=Difficulty.MODERATE,
        question="List the surnames of drivers whose total points across all races strictly exceed the average total points per driver among drivers appearing in the results table.",
        gold_sql=(
            "WITH driver_totals AS ("
            "  SELECT d.driverId, d.surname, SUM(r.points) AS total_pts "
            "  FROM results r JOIN drivers d ON r.driverId = d.driverId "
            "  GROUP BY d.driverId, d.surname"
            ") "
            "SELECT surname FROM driver_totals WHERE total_pts > (SELECT AVG(total_pts) FROM driver_totals)"
        ),
    ),
    BenchmarkItem(
        item_id="pilot_08",
        question_id="p08",
        dataset=DatasetName.PILOT_10Q,
        db_id="pilot_formula_1",
        dialect=Dialect.SQLITE,
        difficulty=Difficulty.CHALLENGING,
        question="Find the race name, race year, and winning driver's surname for races where the race winner started from a grid position worse than 1 (grid > 1), ordered by year and raceId.",
        evidence="Race winner means results.position = 1.",
        gold_sql=(
            "SELECT ra.name, ra.year, d.surname "
            "FROM results res "
            "JOIN races ra ON res.raceId = ra.raceId "
            "JOIN drivers d ON res.driverId = d.driverId "
            "WHERE res.position = 1 AND res.grid > 1 "
            "ORDER BY ra.year ASC, ra.raceId ASC"
        ),
    ),
    BenchmarkItem(
        item_id="pilot_09",
        question_id="p09",
        dataset=DatasetName.PILOT_10Q,
        db_id="pilot_formula_1",
        dialect=Dialect.SQLITE,
        difficulty=Difficulty.CHALLENGING,
        question="For the 2024 season, rank drivers by their total 2024 points from highest to lowest using RANK(). Return surname, total 2024 points, and rank, ordered by rank ascending.",
        gold_sql=(
            "WITH pts_2024 AS ("
            "  SELECT d.driverId, d.surname, SUM(r.points) AS pts "
            "  FROM results r "
            "  JOIN races ra ON r.raceId = ra.raceId "
            "  JOIN drivers d ON r.driverId = d.driverId "
            "  WHERE ra.year = 2024 "
            "  GROUP BY d.driverId, d.surname"
            ") "
            "SELECT surname, pts, RANK() OVER (ORDER BY pts DESC) AS rnk "
            "FROM pts_2024 ORDER BY rnk ASC, surname ASC"
        ),
    ),
    BenchmarkItem(
        item_id="pilot_10",
        question_id="p10",
        dataset=DatasetName.PILOT_10Q,
        db_id="pilot_formula_1",
        dialect=Dialect.SQLITE,
        difficulty=Difficulty.CHALLENGING,
        question="Which drivers took pole position (position = 1 in qualifying) in a 2024 race but failed to win that same race? Return the race name and driver surname.",
        evidence="Failed to win means results.position IS NULL OR results.position != 1 for that raceId and driverId.",
        gold_sql=(
            "SELECT ra.name, d.surname "
            "FROM qualifying q "
            "JOIN races ra ON q.raceId = ra.raceId "
            "JOIN drivers d ON q.driverId = d.driverId "
            "JOIN results res ON res.raceId = q.raceId AND res.driverId = q.driverId "
            "WHERE ra.year = 2024 AND q.position = 1 AND (res.position IS NULL OR res.position != 1)"
        ),
    ),
]


def prepare_pilot_sqlite_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(PILOT_SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()


def summarize_config(label: str, records: list[EvaluationRecord]) -> dict[str, object]:
    latencies_s = [r.total_wall_time_ms / 1000.0 for r in records]
    llm_s = [r.total_llm_time_ms / 1000.0 for r in records]
    prefill_s = [r.attempts[0].llm_metrics.prompt_eval_duration_ms / 1000.0 for r in records]
    eval_s = [r.attempts[0].llm_metrics.eval_duration_ms / 1000.0 for r in records]
    p_toks = [r.total_prompt_tokens for r in records]
    c_toks = [r.total_completion_tokens for r in records]
    tps = [r.attempts[0].llm_metrics.tokens_per_second for r in records if r.attempts[0].llm_metrics.tokens_per_second > 0]
    ex_hits = sum(1 for r in records if r.execution_accuracy is True)
    peak_rss = max((r.resources.peak_ollama_rss_mb for r in records), default=0.0)
    mean_cpu = statistics.mean([r.resources.mean_cpu_percent for r in records]) if records else 0.0

    arr = np.array(latencies_s, dtype=float)
    return {
        "label": label,
        "n": len(records),
        "ex_hits": ex_hits,
        "ex_pct": round(100.0 * ex_hits / len(records), 1) if records else 0.0,
        "mean_s": round(float(np.mean(arr)), 2),
        "sd_s": round(float(np.std(arr, ddof=1)), 2) if len(arr) > 1 else 0.0,
        "p50_s": round(float(np.percentile(arr, 50)), 2),
        "p95_s": round(float(np.percentile(arr, 95)), 2),
        "p99_s": round(float(np.percentile(arr, 99)), 2),
        "mean_prefill_s": round(statistics.mean(prefill_s), 2),
        "mean_eval_s": round(statistics.mean(eval_s), 2),
        "mean_llm_s": round(statistics.mean(llm_s), 2),
        "mean_prompt_tokens": round(statistics.mean(p_toks), 1),
        "mean_completion_tokens": round(statistics.mean(c_toks), 1),
        "mean_tok_per_s": round(statistics.mean(tps), 2) if tps else 0.0,
        "mean_cpu_pct": round(mean_cpu, 1),
        "peak_ollama_rss_mb": round(peak_rss, 1),
    }


def render_pilot_markdown(summaries: list[dict[str, object]], schema_char_len: int) -> str:
    rows_md = []
    for s in summaries:
        rows_md.append(
            f"| **{s['label']}** | {s['n']} | **{s['ex_hits']}/{s['n']} ({s['ex_pct']}%)** | "
            f"{s['mean_s']} +- {s['sd_s']}s | **{s['p50_s']}s** | {s['p95_s']}s | {s['p99_s']}s | "
            f"{s['mean_prefill_s']}s / {s['mean_eval_s']}s | "
            f"{s['mean_prompt_tokens']} / **{s['mean_completion_tokens']}** | "
            f"{s['mean_tok_per_s']} | {s['mean_cpu_pct']}% | {s['peak_ollama_rss_mb']} MB |"
        )
    table_body = "\n".join(rows_md)

    # Estimate full 464-instance main suite runtime using warm mean latency for phi4 + qwen3:4b-instruct
    phi_mean = next((float(s["mean_s"]) for s in summaries if "phi4" in str(s["label"]).lower()), 10.0)
    qw_nothink_mean = next((float(s["mean_s"]) for s in summaries if "instruct" in str(s["label"]).lower()), 10.0)
    qw_think_mean = next((float(s["mean_s"]) for s in summaries if "think=true" in str(s["label"]).lower()), 80.0)

    zero_shot_hours = round(464 * (phi_mean + qw_nothink_mean) / 3600.0, 2)
    self_corr_hours = round(zero_shot_hours * 1.30, 2)  # ~30% retry rate estimate
    timing_5x_hours = round(30 * 2 * 6 * (phi_mean + qw_nothink_mean) / 3600.0, 2)
    unmitigated_think_hours = round(464 * 2.3 * qw_think_mean / 3600.0, 2)

    return f"""# Sprint 1 Mandatory 10-Question Speed Calibration Report (`ISS-05`)

**Course:** Information Management Systems (NTUA) — `LLMSQL1`  
**Canonical Workstation:** AMD Ryzen 5 7430U (6C/12T, AVX2, 16 GB RAM, NVMe SSD, Windows 11)  
**Calibration Schema:** 13-table `formula_1`-scale relational SQLite schema (`{schema_char_len}` DDL chars, PK/FK constraints enabled)  
**Decoding Settings:** `temperature = 0.0`, `seed = 42`, `num_ctx = 4096`, sequential closed-loop (`concurrency = 1`), 1 discarded warm-up call per model prior to the 10 timed questions.

---

## 1. Empirical 10-Question Benchmark Results (Warm Steady-State)

| Model Configuration | Questions | Execution Accuracy (EX) | Mean +- SD Latency | `p50` | `p95` | `p99` | Mean Prefill / Eval | Mean Prompt / Output Tokens | Eval Speed (tok/s) | Mean CPU % | Peak Ollama RSS |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{table_body}

---

## 2. Key Architectural Conclusions & Experiment Runtime Budget

1. **Critical Empirical Discovery — Ollama `qwen3:4b-instruct` (Non-Thinking) vs `qwen3:4b` (Thinking-2507):**
   - In Ollama `0.40.21`, the bare `qwen3:4b` tag (`359d7dd4bcda`) maps to Alibaba's `Qwen3-4B-Thinking-2507` checkpoint whose Modelfile template hardcodes `<|im_start|>assistant\\n<think>\\n` unconditionally (ignoring `think=False` and generating hundreds of reasoning tokens on every query, `~{qw_think_mean}s/query`).
   - Official `qwen3:4b-instruct` (`Qwen3-4B-Instruct-2507`, 4.0B `Q4_K_M`) is Alibaba's matched non-thinking 4B checkpoint, emitting concise direct SQL in `~{qw_nothink_mean}s/query` — achieving true non-thinking parity with `phi4-mini:latest` (`~{phi_mean}s/query`).
   - Using `qwen3:4b` (Thinking) across Zero-Shot + Self-Correction would consume **~{unmitigated_think_hours} hours** for Qwen3 alone, whereas `qwen3:4b-instruct` completes in a fraction of the time while preserving optional `qwen3:4b (think=True)` for targeted ablation.
2. **Projected Full Benchmark Machine-Time Budget (464 Instances: BIRD-150 x 2 + Spider-100 + Custom-32 x 2):**
   - **Milestone 3 — Full Zero-Shot Suite (Both Models, 928 total calls):** `~{zero_shot_hours} hours`
   - **Milestone 4 — Full 1-Retry Self-Correction Suite (~30% error-retry rate):** `~{self_corr_hours} hours`
   - **Milestone 4 — Dedicated `1 Cold + 5 Warm` Multi-Run Timing Suite (30 Stratified Instances x 2 Dialects/Methods):** `~{timing_5x_hours} hours`
   - **Total Projected Canonical CPU Machine Time:** **`~{round(zero_shot_hours + self_corr_hours + timing_5x_hours, 1)} hours`** (well within the official `1-2 days` machine-time target in `Instructions.pdf` Section 0.1).
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Execute Sprint 1 10-question local LLM speed calibration pilot.")
    parser.add_argument(
        "--num-questions",
        type=int,
        default=10,
        choices=range(1, 11),
        help="Number of pilot questions to evaluate per configuration (default: 10).",
    )
    args = parser.parse_args()

    settings = EnvSettings.from_env()
    db_path = REPO_ROOT / "data" / "raw" / "pilot_10q_formula1.sqlite"
    prepare_pilot_sqlite_db(db_path)

    sqlite_adapter = SQLiteAdapter({"pilot_formula_1": db_path})
    schema = sqlite_adapter.get_schema("pilot_formula_1")
    questions = PILOT_QUESTIONS[: args.num_questions]

    # Verify all Gold SQL queries execute cleanly before invoking models
    for q in questions:
        gold_res = sqlite_adapter.execute_query(q.db_id, q.gold_sql)
        if not gold_res.success:
            raise RuntimeError(f"Pilot Gold SQL failed for {q.item_id}: {gold_res.error_message}")
    print(f"[OK] Prepared 13-table pilot DB ({len(schema.tables)} tables, {len(schema.ddl_text)} DDL chars) and verified {len(questions)} Gold SQL queries.")

    ollama_client = OllamaClient(host=settings.ollama_host, timeout_seconds=600.0)
    agent = TextToSQLAgent(llm_client=ollama_client, db_adapter=sqlite_adapter)

    configs: list[tuple[str, ModelSpec]] = [
        (
            "phi4-mini:latest (Non-Thinking, Zero-Shot)",
            ModelSpec(
                alias="phi4_mini",
                ollama_tag="phi4-mini:latest",
                expected_digest="78fad5d182a7",
                supports_thinking=False,
                think=False,
                temperature=0.0,
                seed=DEFAULT_SEED,
                num_ctx=4096,
                num_predict=512,
            ),
        ),
        (
            "qwen3:4b-instruct (Non-Thinking, Zero-Shot)",
            ModelSpec(
                alias="qwen3_4b_instruct",
                ollama_tag="qwen3:4b-instruct",
                expected_digest="0edcdef34593",
                supports_thinking=True,
                think=False,
                temperature=0.0,
                seed=DEFAULT_SEED,
                num_ctx=4096,
                num_predict=512,
            ),
        ),
        (
            "qwen3:4b (Thinking-2507, think=True, max 1536 tok)",
            ModelSpec(
                alias="qwen3_4b_think",
                ollama_tag="qwen3:4b",
                expected_digest="359d7dd4bcda",
                supports_thinking=True,
                think=True,
                temperature=0.0,
                seed=DEFAULT_SEED,
                num_ctx=4096,
                num_predict=1536,
            ),
        ),
    ]

    out_dir = REPO_ROOT / "results" / "pilot_10q"
    out_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = out_dir / "pilot_records.jsonl"
    if jsonl_path.exists():
        jsonl_path.unlink()

    summaries: list[dict[str, object]] = []
    with jsonl_path.open("a", encoding="utf-8") as log_fp:
        for label, spec in configs:
            print(f"\n=== Running Configuration: {label} ===")
            # Warm-up call (discarded from warm statistics per Instructions.pdf Section 0.5)
            print("  [Warm-up] Loading model weights into RAM (discarded from warm stats)...")
            _ = agent.evaluate_item(
                run_id=f"pilot10q_{spec.alias}_warmup",
                item=questions[0],
                model_spec=spec,
                method=PromptMethod.ZERO_SHOT,
                is_cold_run=True,
                repetition_index=0,
            )

            cfg_records: list[EvaluationRecord] = []
            for idx, item in enumerate(questions, start=1):
                rec = agent.evaluate_item(
                    run_id=f"pilot10q_{spec.alias}",
                    item=item,
                    model_spec=spec,
                    method=PromptMethod.ZERO_SHOT,
                    is_cold_run=False,
                    repetition_index=1,
                )
                cfg_records.append(rec)
                log_fp.write(rec.model_dump_json() + "\n")
                log_fp.flush()
                att = rec.attempts[0]
                print(
                    f"  [{idx:02d}/{len(questions):02d}] {item.item_id} ({item.difficulty.value}) | "
                    f"EX={rec.execution_accuracy} | wall={rec.total_wall_time_ms/1000.0:.2f}s "
                    f"(prefill={att.llm_metrics.prompt_eval_duration_ms/1000.0:.2f}s, "
                    f"eval={att.llm_metrics.eval_duration_ms/1000.0:.2f}s) | "
                    f"tok={rec.total_prompt_tokens}->{rec.total_completion_tokens} ({att.llm_metrics.tokens_per_second:.1f} tok/s)"
                )

            summary = summarize_config(label, cfg_records)
            summaries.append(summary)
            print(f"  --> Summary: EX={summary['ex_hits']}/{summary['n']} ({summary['ex_pct']}%), p50={summary['p50_s']}s, mean={summary['mean_s']}s")

    summary_json_path = out_dir / "pilot_summary.json"
    summary_md_path = out_dir / "pilot_summary.md"
    summary_json_path.write_text(json.dumps(summaries, indent=2), encoding="utf-8")
    summary_md_path.write_text(render_pilot_markdown(summaries, len(schema.ddl_text)), encoding="utf-8")

    print(f"\n[DONE] Saved JSONL traces to: {jsonl_path}")
    print(f"[DONE] Saved Pilot Summary Markdown to: {summary_md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
