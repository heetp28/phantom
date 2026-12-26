import collections
import threading
import time
from typing import Any

import psutil

from phantom.core.logging import get_logger

logger = get_logger("system_monitor")


class SystemMonitor:
    """Collects system telemetry in a dedicated background worker to keep the UI at 60 FPS."""

    def __init__(self, history_len: int = 60) -> None:
        self.history_len = history_len
        self.cpu_history: collections.deque[float] = collections.deque(maxlen=history_len)
        self.ram_history: collections.deque[float] = collections.deque(maxlen=history_len)
        self._last_net_io: Any = None
        self._last_net_time: float = 0.0

        self._cached_snapshot: dict[str, Any] | None = None
        self._cached_ports: list[dict[str, Any]] | None = None
        self._cached_procs: list[dict[str, Any]] | None = None
        self._last_snapshot_time: float = 0.0
        self._last_ports_time: float = 0.0
        self._last_procs_time: float = 0.0

        self._lock = threading.Lock()
        self._running = False
        self._worker_thread: threading.Thread | None = None

        # Take initial measurement
        try:
            self._cached_snapshot = self._compute_snapshot()
        except Exception:
            pass

        self.start_background_sampler()

    def start_background_sampler(self) -> None:
        """Start the background telemetry thread."""
        with self._lock:
            if self._running:
                return
            self._running = True
            self._worker_thread = threading.Thread(target=self._sampling_loop, daemon=True, name="PhantomTelemetryWorker")
            self._worker_thread.start()

    def stop_background_sampler(self) -> None:
        """Stop background sampling."""
        with self._lock:
            self._running = False

    def _sampling_loop(self) -> None:
        """Background thread loop that samples telemetry without blocking the UI."""
        from phantom.modules.system.processes import get_listening_ports, get_top_processes

        while self._running:
            try:
                # 1. Update hardware snapshot every 1.2 seconds
                now = time.time()
                snap = self._compute_snapshot()
                with self._lock:
                    self._cached_snapshot = snap
                    self._last_snapshot_time = now

                # 2. Update dev ports every 3.0 seconds
                if now - self._last_ports_time >= 3.0:
                    ports = get_listening_ports(use_cache=False)
                    with self._lock:
                        self._cached_ports = ports
                        self._last_ports_time = now

                # 3. Update top processes every 2.5 seconds
                if now - self._last_procs_time >= 2.5:
                    procs = get_top_processes(limit=40, use_cache=False)
                    with self._lock:
                        self._cached_procs = procs
                        self._last_procs_time = now

            except Exception as exc:
                logger.debug("Telemetry sampling error: %s", exc)

            time.sleep(1.2)

    def _compute_snapshot(self) -> dict[str, Any]:
        """Compute instantaneous system metrics."""
        cpu_percent = psutil.cpu_percent(interval=None)
        cpu_cores = psutil.cpu_percent(interval=None, percpu=True)
        self.cpu_history.append(cpu_percent)

        mem = psutil.virtual_memory()
        ram_percent = mem.percent
        self.ram_history.append(ram_percent)

        now = time.time()
        net_io = psutil.net_io_counters()
        bytes_sent_rate = 0.0
        bytes_recv_rate = 0.0

        if self._last_net_io is not None and self._last_net_time > 0:
            elapsed = max(now - self._last_net_time, 0.001)
            bytes_sent_rate = (net_io.bytes_sent - self._last_net_io.bytes_sent) / elapsed
            bytes_recv_rate = (net_io.bytes_recv - self._last_net_io.bytes_recv) / elapsed

        self._last_net_io = net_io
        self._last_net_time = now

        disks = []
        for part in psutil.disk_partitions(all=False):
            try:
                usage = psutil.disk_usage(part.mountpoint)
                disks.append({
                    "device": part.device,
                    "mountpoint": part.mountpoint,
                    "total_gb": round(usage.total / (1024 ** 3), 1),
                    "used_gb": round(usage.used / (1024 ** 3), 1),
                    "free_gb": round(usage.free / (1024 ** 3), 1),
                    "percent": usage.percent,
                })
            except (PermissionError, OSError):
                continue

        boot_time = psutil.boot_time()
        uptime_seconds = int(now - boot_time)

        return {
            "cpu_percent": cpu_percent,
            "cpu_cores": cpu_cores,
            "cpu_history": list(self.cpu_history),
            "ram_percent": ram_percent,
            "ram_total_gb": round(mem.total / (1024 ** 3), 1),
            "ram_used_gb": round(mem.used / (1024 ** 3), 1),
            "ram_free_gb": round(mem.available / (1024 ** 3), 1),
            "ram_history": list(self.ram_history),
            "net_sent_kb_s": round(bytes_sent_rate / 1024, 1),
            "net_recv_kb_s": round(bytes_recv_rate / 1024, 1),
            "disks": disks,
            "uptime_seconds": uptime_seconds,
        }

    def get_snapshot(self, force_fresh: bool = False) -> dict[str, Any]:
        """Return telemetry snapshot instantaneously from cache."""
        with self._lock:
            if not force_fresh and self._cached_snapshot is not None:
                return dict(self._cached_snapshot)
        # Fallback if no cache exists
        snap = self._compute_snapshot()
        with self._lock:
            self._cached_snapshot = snap
        return snap

    def get_cached_ports(self) -> list[dict[str, Any]] | None:
        """Return cached listening ports if available."""
        with self._lock:
            return list(self._cached_ports) if self._cached_ports is not None else None

    def get_cached_processes(self) -> list[dict[str, Any]] | None:
        """Return cached processes if available."""
        with self._lock:
            return list(self._cached_procs) if self._cached_procs is not None else None


# Global singleton
system_monitor = SystemMonitor()
