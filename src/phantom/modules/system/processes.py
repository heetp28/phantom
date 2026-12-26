import os
from typing import Any

import psutil

from phantom.core.database import log_activity
from phantom.core.events import bus
from phantom.core.logging import get_logger

logger = get_logger("processes")

COMMON_DEV_PORTS = {
    3000: "React / Next.js / Node",
    3001: "Dev Server Alt",
    4200: "Angular",
    5000: "Flask / .NET / Python",
    5173: "Vite / Vue / Svelte",
    5174: "Vite Alt",
    8000: "Django / FastAPI / PHP",
    8080: "Java / Spring / Tomcat",
    8765: "Phantom Companion API",
    8888: "Jupyter Notebook",
    9000: "SonarQube / PHP-FPM",
    11434: "Ollama Local LLM",
}


def get_top_processes(limit: int = 50, sort_by: str = "cpu", use_cache: bool = True) -> list[dict[str, Any]]:
    """Return active system processes sorted by CPU or memory usage."""
    from phantom.modules.system.monitor import system_monitor

    if use_cache:
        cached = system_monitor.get_cached_processes()
        if cached is not None:
            if sort_by == "memory":
                cached.sort(key=lambda x: x["memory_mb"], reverse=True)
            else:
                cached.sort(key=lambda x: x["cpu_percent"], reverse=True)
            return cached[:limit]

    procs = []
    current_pid = os.getpid()

    for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent", "memory_info", "status"]):
        try:
            info = p.info
            mem_info = info.get("memory_info")
            mem_mb = round(mem_info.rss / (1024 * 1024), 1) if mem_info else 0.0

            procs.append({
                "pid": info["pid"],
                "name": info["name"] or "Unknown",
                "cpu_percent": round(info.get("cpu_percent") or 0.0, 1),
                "memory_percent": round(info.get("memory_percent") or 0.0, 1),
                "memory_mb": mem_mb,
                "status": info.get("status") or "running",
                "is_self": info["pid"] == current_pid,
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    if sort_by == "memory":
        procs.sort(key=lambda x: x["memory_mb"], reverse=True)
    else:
        procs.sort(key=lambda x: x["cpu_percent"], reverse=True)

    return procs[:limit]


def get_listening_ports(use_cache: bool = True) -> list[dict[str, Any]]:
    """Inspect active TCP/UDP listening ports and identify development servers."""
    from phantom.modules.system.monitor import system_monitor

    if use_cache:
        cached = system_monitor.get_cached_ports()
        if cached is not None:
            return list(cached)

    ports = []
    seen = set()

    try:
        connections = psutil.net_connections(kind="inet")
    except (psutil.AccessDenied, Exception) as exc:
        logger.warning("Could not query net_connections: %s", exc)
        return []

    for conn in connections:
        if conn.status == "LISTEN" and conn.laddr:
            port = conn.laddr.port
            ip = conn.laddr.ip

            key = (ip, port)
            if key in seen:
                continue
            seen.add(key)

            proc_name = "System"
            proc_pid = conn.pid or 0

            if proc_pid:
                try:
                    proc_name = psutil.Process(proc_pid).name()
                except Exception:
                    pass

            is_dev = port in COMMON_DEV_PORTS or port >= 3000
            dev_desc = COMMON_DEV_PORTS.get(port, "Custom Service" if is_dev else "Standard Service")

            ports.append({
                "port": port,
                "ip": ip,
                "pid": proc_pid,
                "process_name": proc_name,
                "is_dev": is_dev,
                "description": dev_desc,
                "url": f"http://localhost:{port}" if port not in (0, 80, 443) else f"http://localhost",
            })

    ports.sort(key=lambda x: (not x["is_dev"], x["port"]))
    return ports


def kill_process(pid: int, force: bool = False) -> bool:
    """Terminate a process by PID."""
    if pid == os.getpid():
        raise ValueError("Cannot terminate Phantom's own process.")

    try:
        proc = psutil.Process(pid)
        name = proc.name()

        if force:
            proc.kill()
        else:
            proc.terminate()

        log_activity("Terminated Process", f"{name} (PID: {pid})")
        return True
    except psutil.NoSuchProcess:
        return True
    except psutil.AccessDenied as exc:
        raise PermissionError(f"Access denied terminating process {pid}: Administrator rights required.") from exc
    except Exception as exc:
        logger.error("Failed to kill process %d: %s", pid, exc)
        raise


def free_port(port: int, force: bool = True) -> tuple[bool, str]:
    """Find and terminate any process occupying the target local port."""
    if port <= 0:
        return False, "Invalid port number."

    ports = get_listening_ports(use_cache=False)
    target_procs = [p for p in ports if p["port"] == port and p["pid"]]

    if not target_procs:
        return False, f"No active process found listening on port {port}."

    freed = []
    for tp in target_procs:
        pid = tp["pid"]
        proc_name = tp["process_name"]
        try:
            kill_process(pid, force=force)
            freed.append(f"{proc_name} (PID: {pid})")
        except Exception as exc:
            return False, f"Failed to free port {port}: {exc}"

    summary = f"Freed port {port} by terminating {', '.join(freed)}."
    log_activity("Freed Port", summary)
    bus.publish("port_freed", {"port": port, "summary": summary})
    return True, summary
