# Hardware & Software Environment Report — PythiaSQL (`LLMSQL1`)

**Course:** Information Management Systems — National Technical University of Athens (NTUA)  
**Auto-Generated (UTC):** `2026-12-19T11:32:56.821911+00:00`  
**Git Commit at Capture:** `da1476f797bf78295e8a4abc4d3854c6ae02ed35`

---

## 1. Canonical Benchmark Workstation (All Reported Timing & Resource Measurements)

Per Section 0.1 and Section 0.6 of `Instructions.pdf`, **100% of reported latency, throughput, and CPU/RAM measurements are executed exclusively on this single canonical workstation** under AC power and sequential closed-loop execution (`concurrency = 1`):

| Specification | Measured Value |
| :--- | :--- |
| **CPU Model** | `AMD Ryzen 5 7430U with Radeon Graphics` (`AMD64`) |
| **Cores / Threads** | `6` physical cores / `12` logical threads |
| **SIMD Instruction Support** | `AVX, AVX2` |
| **Physical Memory (RAM)** | `15.4 GB` (`16,539,574,272` bytes) |
| **Primary Storage** | `Disk&Ven_NVMe&Prod_Micron_2400_MTFD (SSD, 475.2 GB)` |
| **Operating System** | `Windows-11-10.0.26300-SP0` (Build `10.0.26300`) |
| **Inference Backend** | Local CPU AVX2 inference via `ollama version is 0.40.21` (integrated Radeon iGPU has 512 MB shared VRAM) |

## 2. Secondary Development Workstation (Code, Datasets & Validation Only — Never Mixed in Timings)

| Team Member | CPU | RAM | OS | Python | Usage Policy |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **George** (Canonical) | AMD Ryzen 5 7430U (6C/12T, AVX2) | 16 GB | Windows 11 | `3.14.6` | All reported timing, token & EX benchmark runs |
| **Vicky** (Development) | Intel Core i5-1135G7 (4C/8T, AVX2/AVX-512) | 8 GB | Windows 11 | `3.15.3` | DB adapters, datasets, Gold SQL validation & error taxonomy |

*Memory Safeguard:* `ModelSpec.num_ctx` is explicitly bounded to `4096` tokens (vs Qwen3's 262K Modelfile default) so KV-cache allocation stays well within 8 GB RAM during local testing on Vicky's laptop while maintaining identical context settings on George's canonical workstation.

## 3. Database & Local LLM Runtimes

- **Python Runtime:** `3.14.6`
- **SQLite Engine (`sqlite3`):** `3.50.4` (read-only URI `mode=ro`, `PRAGMA query_only = ON`)
- **PostgreSQL Engine:** `postgres (PostgreSQL) 19.0` (database `Pythia`, isolated per-DB schemas, `default_transaction_read_only = on`)
- **Ollama Runtime:** `ollama version is 0.40.21`

### Local Quantized Open-Weight Models

| Ollama Tag | Local Digest | Size | Quantization |
| :--- | :--- | :--- | :--- |
| `qwen3:4b-instruct` | `0edcdef34593` | `2.33 GB` | `Q4_K_M` (4-bit) |
| `phi4-mini:latest` | `78fad5d182a7` | `2.32 GB` | `Q4_K_M` (4-bit) |
| `qwen3:4b` | `359d7dd4bcda` | `2.33 GB` | `Q4_K_M` (4-bit) |

## 4. Pinned Python Libraries

| Package | Installed Version |
| :--- | :--- |
| `ollama` | `0.6.3` |
| `psycopg` | `3.3.9` |
| `psycopg-binary` | `3.3.9` |
| `sqlglot` | `30.41.0` |
| `psutil` | `7.2.2` |
| `PyYAML` | `6.0.5` |
| `pydantic` | `2.14.4` |
| `numpy` | `2.5.5` |
| `pandas` | `3.1.1` |
| `scipy` | `1.18.1` |
| `statsmodels` | `0.15.0` |
| `matplotlib` | `3.11.2` |
| `pytest` | `9.2.0` |
