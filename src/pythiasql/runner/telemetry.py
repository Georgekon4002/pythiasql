"""Background CPU and RSS memory telemetry monitor using `psutil`."""

from __future__ import annotations

import os
import threading
import time
from types import TracebackType

import psutil

from pythiasql.contracts import ResourceTelemetry


class ResourceMonitor:
    """Context manager sampling system CPU % and agent/Ollama process RSS during inference & execution."""

    def __init__(self, interval_seconds: float = 0.25) -> None:
        self._interval = interval_seconds
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._cpu_samples: list[float] = []
        self._peak_agent_mb: float = 0.0
        self._peak_ollama_mb: float = 0.0
        self._self_proc = psutil.Process(os.getpid())

    def _measure_ollama_rss_mb(self) -> float:
        total_bytes = 0
        for proc in psutil.process_iter(["name", "memory_info"]):
            try:
                name = (proc.info.get("name") or "").lower()
                if "ollama" in name or "llama" in name:
                    mem = proc.info.get("memory_info")
                    if mem is not None:
                        total_bytes += int(mem.rss)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return total_bytes / (1024.0 * 1024.0)

    def _sample_loop(self) -> None:
        psutil.cpu_percent(interval=None)
        while not self._stop_event.is_set():
            cpu = psutil.cpu_percent(interval=None)
            self._cpu_samples.append(float(cpu))
            try:
                agent_mb = self._self_proc.memory_info().rss / (1024.0 * 1024.0)
                self._peak_agent_mb = max(self._peak_agent_mb, agent_mb)
            except psutil.Error:
                pass
            ollama_mb = self._measure_ollama_rss_mb()
            self._peak_ollama_mb = max(self._peak_ollama_mb, ollama_mb)
            self._stop_event.wait(self._interval)

    def __enter__(self) -> ResourceMonitor:
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._sample_loop, daemon=True)
        self._thread.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        # Capture at least one final snapshot if the wrapped block completed faster than interval
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        if not self._cpu_samples:
            self._cpu_samples.append(float(psutil.cpu_percent(interval=0.05)))
        try:
            self._peak_agent_mb = max(
                self._peak_agent_mb,
                self._self_proc.memory_info().rss / (1024.0 * 1024.0),
            )
        except psutil.Error:
            pass
        self._peak_ollama_mb = max(self._peak_ollama_mb, self._measure_ollama_rss_mb())

    def snapshot(self) -> ResourceTelemetry:
        valid_cpu = [c for c in self._cpu_samples if c >= 0.0]
        mean_cpu = round(sum(valid_cpu) / len(valid_cpu), 2) if valid_cpu else 0.0
        peak_cpu = round(max(valid_cpu), 2) if valid_cpu else 0.0
        return ResourceTelemetry(
            mean_cpu_percent=mean_cpu,
            peak_cpu_percent=peak_cpu,
            peak_agent_rss_mb=round(self._peak_agent_mb, 2),
            peak_ollama_rss_mb=round(self._peak_ollama_mb, 2),
            sample_count=len(self._cpu_samples),
        )
