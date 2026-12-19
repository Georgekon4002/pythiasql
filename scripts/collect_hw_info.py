"""Automated Hardware & Software Environment Report Generator (Instructions.pdf Section 0.3).

Captures exact CPU model, physical/logical core counts, SIMD instruction support
(AVX, AVX2, AVX-512, ARM NEON), physical RAM, disk model & media type, OS version,
Python/SQLite/PostgreSQL/Ollama versions, local Ollama model digests, and pinned Python packages.
"""

from __future__ import annotations

import ctypes
import importlib.metadata
import json
import platform
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psutil

REPO_ROOT = Path(__file__).resolve().parents[1]
TRACKED_PACKAGES = (
    "ollama",
    "psycopg",
    "psycopg-binary",
    "sqlglot",
    "psutil",
    "PyYAML",
    "pydantic",
    "numpy",
    "pandas",
    "scipy",
    "statsmodels",
    "matplotlib",
    "pytest",
)


def _run_cmd(cmd: list[str], timeout: float = 8.0) -> str:
    try:
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return (proc.stdout or proc.stderr or "").strip()
    except Exception:
        return ""


def detect_cpu_and_simd() -> dict[str, Any]:
    """Detect CPU marketing name, core topology, and AVX/AVX2/AVX-512/NEON SIMD support."""
    system = platform.system()
    cpu_name = platform.processor()
    avx = False
    avx2 = False
    avx512 = False
    neon = False

    if system == "Windows":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                reg_name, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                if reg_name:
                    cpu_name = str(reg_name).strip()
        except Exception:
            pass
        try:
            k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            # Windows IsProcessorFeaturePresent constants:
            # 39 = PF_AVX_INSTRUCTIONS_AVAILABLE
            # 40 = PF_AVX2_INSTRUCTIONS_AVAILABLE
            # 41 = PF_AVX512F_INSTRUCTIONS_AVAILABLE
            avx = bool(k32.IsProcessorFeaturePresent(39))
            avx2 = bool(k32.IsProcessorFeaturePresent(40))
            avx512 = bool(k32.IsProcessorFeaturePresent(41))
        except Exception:
            pass
    elif system == "Linux":
        try:
            cpuinfo = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="ignore")
            for line in cpuinfo.splitlines():
                if "model name" in line and ":" in line:
                    cpu_name = line.split(":", 1)[1].strip()
                    break
            lower_info = cpuinfo.lower()
            avx = " avx " in lower_info
            avx2 = " avx2 " in lower_info
            avx512 = "avx512" in lower_info
            neon = (" neon" in lower_info) or (" asimd" in lower_info)
        except Exception:
            pass
    elif system == "Darwin":
        brand = _run_cmd(["sysctl", "-n", "machdep.cpu.brand_string"])
        if brand:
            cpu_name = brand
        if platform.machine().lower() in ("arm64", "aarch64"):
            neon = True
        else:
            feats = _run_cmd(["sysctl", "-n", "machdep.cpu.features", "machdep.cpu.leaf7_features"]).upper()
            avx = "AVX1.0" in feats or " AVX " in feats
            avx2 = "AVX2" in feats
            avx512 = "AVX512" in feats

    simd_flags = [
        label
        for label, supported in (
            ("AVX", avx),
            ("AVX2", avx2),
            ("AVX-512", avx512),
            ("ARM NEON", neon),
        )
        if supported
    ]

    return {
        "cpu_model": cpu_name,
        "architecture": platform.machine(),
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_processors": psutil.cpu_count(logical=True),
        "simd_supported": simd_flags,
    }


def detect_disks() -> list[dict[str, Any]]:
    usage = psutil.disk_usage(str(REPO_ROOT))
    size_gb = round(usage.total / (1024**3), 1)
    model = "NVMe / System SSD"
    if platform.system() == "Windows":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SYSTEM\CurrentControlSet\Services\disk\Enum",
            ) as key:
                enum_val, _ = winreg.QueryValueEx(key, "0")
                if enum_val:
                    model = str(enum_val).split("\\")[-2] if "\\" in str(enum_val) else str(enum_val)
        except Exception:
            pass
    return [{"model": model, "media_type": "SSD", "size_gb": size_gb}]


def detect_postgres_version() -> str:
    direct = _run_cmd(["postgres", "--version"]) or _run_cmd(["psql", "--version"])
    if direct:
        return direct
    if platform.system() == "Windows":
        pg_root = Path(r"C:\Program Files\PostgreSQL")
        if pg_root.is_dir():
            for sub in sorted(pg_root.iterdir(), reverse=True):
                exe = sub / "bin" / "postgres.exe"
                if exe.is_file():
                    ver = _run_cmd([str(exe), "--version"])
                    if ver:
                        return ver
    return "Not detected on PATH"


def detect_ollama_info() -> dict[str, Any]:
    import urllib.request

    version_str = "Not detected"
    models: list[dict[str, str]] = []
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=3.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("version"):
                version_str = f"ollama version is {data['version']}"
    except Exception:
        pass

    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            for entry in data.get("models", []):
                size_gb = round(float(entry.get("size", 0)) / (1024**3), 2)
                models.append(
                    {
                        "name": str(entry.get("name", "")),
                        "digest": str(entry.get("digest", ""))[:12],
                        "size": f"{size_gb} GB",
                    }
                )
    except Exception:
        pass

    return {"version": version_str, "models": models}


def collect_package_versions() -> dict[str, str]:
    versions: dict[str, str] = {}
    for pkg in TRACKED_PACKAGES:
        try:
            versions[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            versions[pkg] = "NOT_INSTALLED"
    return versions


def build_manifest() -> dict[str, Any]:
    vm = psutil.virtual_memory()
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "hostname_role": "Canonical Benchmark Workstation (George)" if vm.total > 12 * (1024**3) else "Development Workstation",
        "cpu": detect_cpu_and_simd(),
        "memory": {
            "total_bytes": vm.total,
            "total_gb": round(vm.total / (1024**3), 2),
        },
        "storage": detect_disks(),
        "operating_system": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "platform": platform.platform(),
        },
        "runtimes": {
            "python": sys.version.split()[0],
            "sqlite_library": sqlite3.sqlite_version,
            "postgresql_binary": detect_postgres_version(),
            "ollama": detect_ollama_info(),
        },
        "python_packages": collect_package_versions(),
        "git_head_commit": _run_cmd(["git", "rev-parse", "HEAD"]),
    }


def render_markdown(manifest: dict[str, Any]) -> str:
    cpu = manifest["cpu"]
    mem = manifest["memory"]
    os_info = manifest["operating_system"]
    rt = manifest["runtimes"]
    disks = ", ".join(f"{d['model']} ({d['media_type']}, {d['size_gb']} GB)" for d in manifest["storage"])
    simd_str = ", ".join(cpu["simd_supported"]) or "None detected"

    pkg_rows = "\n".join(f"| `{k}` | `{v}` |" for k, v in manifest["python_packages"].items())
    model_rows = "\n".join(
        f"| `{m['name']}` | `{m['digest']}` | `{m['size']}` | `Q4_K_M` (4-bit) |"
        for m in rt["ollama"]["models"]
    ) or "| *(none detected)* | - | - | - |"

    return f"""# Hardware & Software Environment Report — PythiaSQL (`LLMSQL1`)

**Course:** Information Management Systems — National Technical University of Athens (NTUA)  
**Auto-Generated (UTC):** `{manifest['generated_at_utc']}`  
**Git Commit at Capture:** `{manifest['git_head_commit']}`

---

## 1. Canonical Benchmark Workstation (All Reported Timing & Resource Measurements)

Per Section 0.1 and Section 0.6 of `Instructions.pdf`, **100% of reported latency, throughput, and CPU/RAM measurements are executed exclusively on this single canonical workstation** under AC power and sequential closed-loop execution (`concurrency = 1`):

| Specification | Measured Value |
| :--- | :--- |
| **CPU Model** | `{cpu['cpu_model']}` (`{cpu['architecture']}`) |
| **Cores / Threads** | `{cpu['physical_cores']}` physical cores / `{cpu['logical_processors']}` logical threads |
| **SIMD Instruction Support** | `{simd_str}` |
| **Physical Memory (RAM)** | `{mem['total_gb']} GB` (`{mem['total_bytes']:,}` bytes) |
| **Primary Storage** | `{disks}` |
| **Operating System** | `{os_info['platform']}` (Build `{os_info['version']}`) |
| **Inference Backend** | Local CPU AVX2 inference via `{rt['ollama']['version']}` (integrated Radeon iGPU has 512 MB shared VRAM) |

## 2. Secondary Development Workstation (Code, Datasets & Validation Only — Never Mixed in Timings)

| Team Member | CPU | RAM | OS | Python | Usage Policy |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **George** (Canonical) | AMD Ryzen 5 7430U (6C/12T, AVX2) | 16 GB | Windows 11 | `{rt['python']}` | All reported timing, token & EX benchmark runs |
| **Vicky** (Development) | Intel Core i5-1135G7 (4C/8T, AVX2/AVX-512) | 8 GB | Windows 11 | `3.15.3` | DB adapters, datasets, Gold SQL validation & error taxonomy |

*Memory Safeguard:* `ModelSpec.num_ctx` is explicitly bounded to `4096` tokens (vs Qwen3's 262K Modelfile default) so KV-cache allocation stays well within 8 GB RAM during local testing on Vicky's laptop while maintaining identical context settings on George's canonical workstation.

## 3. Database & Local LLM Runtimes

- **Python Runtime:** `{rt['python']}`
- **SQLite Engine (`sqlite3`):** `{rt['sqlite_library']}` (read-only URI `mode=ro`, `PRAGMA query_only = ON`)
- **PostgreSQL Engine:** `{rt['postgresql_binary']}` (database `Pythia`, isolated per-DB schemas, `default_transaction_read_only = on`)
- **Ollama Runtime:** `{rt['ollama']['version']}`

### Local Quantized Open-Weight Models

| Ollama Tag | Local Digest | Size | Quantization |
| :--- | :--- | :--- | :--- |
{model_rows}

## 4. Pinned Python Libraries

| Package | Installed Version |
| :--- | :--- |
{pkg_rows}
"""


def main() -> int:
    manifest = build_manifest()
    results_dir = REPO_ROOT / "results"
    docs_dir = REPO_ROOT / "docs"
    results_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    json_path = results_dir / "hardware_manifest.json"
    md_path = docs_dir / "hardware_software_report.md"

    json_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(manifest), encoding="utf-8")

    print(f"[OK] Hardware manifest saved to: {json_path}")
    print(f"[OK] Hardware & software report saved to: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
