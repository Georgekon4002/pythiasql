# Sprint 1 Mandatory 10-Question Speed Calibration Report (`ISS-05`)

**Course:** Information Management Systems (NTUA) — `LLMSQL1`  
**Canonical Workstation:** AMD Ryzen 5 7430U (6C/12T, AVX2, 16 GB RAM, NVMe SSD, Windows 11)  
**Calibration Schema:** 13-table `formula_1`-scale relational SQLite schema (`4098` DDL chars, PK/FK constraints enabled)  
**Decoding Settings:** `temperature = 0.0`, `seed = 42`, `num_ctx = 4096`, sequential closed-loop (`concurrency = 1`), 1 discarded warm-up call per model prior to the 10 timed questions.

---

## 1. Empirical 10-Question Benchmark Results (Warm Steady-State)

| Model Configuration | Questions | Execution Accuracy (EX) | Mean +- SD Latency | `p50` | `p95` | `p99` | Mean Prefill / Eval | Mean Prompt / Output Tokens | Eval Speed (tok/s) | Mean CPU % | Peak Ollama RSS |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **phi4-mini:latest (Non-Thinking, Zero-Shot)** | 10 | **6/10 (60.0%)** | 10.31 +- 4.96s | **10.44s** | 17.48s | 18.2s | 1.11s / 8.83s | 1328.4 / **73.5** | 8.31 | 51.9% | 2678.1 MB |
| **qwen3:4b-instruct (Non-Thinking, Zero-Shot)** | 10 | **9/10 (90.0%)** | 12.03 +- 4.87s | **13.1s** | 17.64s | 18.1s | 1.45s / 10.28s | 1340.7 / **86.5** | 8.44 | 54.2% | 5313.4 MB |
| **qwen3:4b (Thinking-2507, think=True, max 1536 tok)** | 10 | **0/10 (0.0%)** | 198.09 +- 2.61s | **197.69s** | 202.35s | 203.73s | 1.5s / 196.17s | 1342.7 / **1536** | 7.83 | 68.4% | 3886.2 MB |

---

## 2. Key Architectural Conclusions & Experiment Runtime Budget

1. **Critical Empirical Discovery — Ollama `qwen3:4b-instruct` (Non-Thinking) vs `qwen3:4b` (Thinking-2507):**
   - In Ollama `0.40.21`, the bare `qwen3:4b` tag (`359d7dd4bcda`) maps to Alibaba's `Qwen3-4B-Thinking-2507` checkpoint whose Modelfile template hardcodes `<|im_start|>assistant\n<think>\n` unconditionally (ignoring `think=False` and generating hundreds of reasoning tokens on every query, `~198.09s/query`).
   - Official `qwen3:4b-instruct` (`Qwen3-4B-Instruct-2507`, 4.0B `Q4_K_M`) is Alibaba's matched non-thinking 4B checkpoint, emitting concise direct SQL in `~12.03s/query` — achieving true non-thinking parity with `phi4-mini:latest` (`~10.31s/query`).
   - Using `qwen3:4b` (Thinking) across Zero-Shot + Self-Correction would consume **~58.72 hours** for Qwen3 alone, whereas `qwen3:4b-instruct` completes in a fraction of the time while preserving optional `qwen3:4b (think=True)` for targeted ablation.
2. **Projected Full Benchmark Machine-Time Budget (464 Instances: BIRD-150 x 2 + Spider-100 + Custom-32 x 2):**
   - **Milestone 3 — Full Zero-Shot Suite (Both Models, 928 total calls):** `~2.88 hours`
   - **Milestone 4 — Full 1-Retry Self-Correction Suite (~30% error-retry rate):** `~3.74 hours`
   - **Milestone 4 — Dedicated `1 Cold + 5 Warm` Multi-Run Timing Suite (30 Stratified Instances x 2 Dialects/Methods):** `~2.23 hours`
   - **Total Projected Canonical CPU Machine Time:** **`~8.8 hours`** (well within the official `1-2 days` machine-time target in `Instructions.pdf` Section 0.1).
