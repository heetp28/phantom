import collections
import os
import shlex
import socket
import subprocess
import threading
import time
from typing import Any

from phantom.core.database import log_activity
from phantom.core.events import bus
from phantom.core.logging import get_logger
from phantom.modules.servers.profiles import get_launch_profile

logger = get_logger("server_manager")


def is_port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    """Check if a local TCP port is already actively bound."""
    if port <= 0:
        return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


class ServerProcess:
    """Encapsulates a managed server process and its log buffer."""

    def __init__(self, profile: dict[str, Any], max_log_lines: int = 500) -> None:
        self.profile = profile
        self.profile_id = profile["id"]
        self.name = profile["name"]
        self.port = profile["port"]
        self.process: subprocess.Popen | None = None
        self.status = "stopped"  # stopped, running, failed
        self.start_time: float | None = None
        self.exit_code: int | None = None
        self.logs: collections.deque[str] = collections.deque(maxlen=max_log_lines)
        self._threads: list[threading.Thread] = []

    def append_log(self, line: str) -> None:
        clean = line.rstrip("\r\n")
        timestamp = time.strftime("%H:%M:%S")
        formatted = f"[{timestamp}] {clean}"
        self.logs.append(formatted)
        bus.publish("server_log", {"profile_id": self.profile_id, "line": formatted})


class ServerManager:
    """Orchestrates development servers, captures live logs, and guards ports."""

    def __init__(self) -> None:
        self._servers: dict[int, ServerProcess] = {}
        self._lock = threading.Lock()

    def get_or_create_server(self, profile_id: int) -> ServerProcess:
        with self._lock:
            if profile_id not in self._servers:
                profile = get_launch_profile(profile_id)
                if not profile:
                    raise ValueError(f"Profile {profile_id} not found.")
                self._servers[profile_id] = ServerProcess(profile)
            return self._servers[profile_id]

    def start_server(self, profile_id: int) -> tuple[bool, str]:
        """Start a server process with port checks and output streaming."""
        server = self.get_or_create_server(profile_id)

        if server.status == "running" and server.process and server.process.poll() is None:
            return True, "Server is already running."

        # Port conflict detection
        if server.port > 0 and is_port_in_use(server.port):
            server.append_log(f"PORT CONFLICT: Port {server.port} is already in use by another process.")
            server.status = "failed"
            bus.publish("server_status_changed", {"profile_id": profile_id, "status": "failed"})
            return False, f"Port {server.port} is already in use by another application."

        profile = server.profile
        working_dir = profile.get("working_dir") or profile.get("project_path")
        cmd_str = profile["command"]

        env = os.environ.copy()
        if profile.get("env_vars"):
            for line in profile["env_vars"].splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip()

        try:
            # Use shell=True on Windows for command lines like 'npm run dev' or 'python app.py'
            server.append_log(f"Starting server: {cmd_str} (cwd: {working_dir})")
            proc = subprocess.Popen(
                cmd_str,
                cwd=working_dir,
                env=env,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP") else 0,
            )
            server.process = proc
            server.status = "running"
            server.start_time = time.time()
            server.exit_code = None

            # Stream reader thread
            def _reader():
                try:
                    for line in iter(proc.stdout.readline, ""):
                        if line:
                            server.append_log(line)
                    proc.stdout.close()
                except Exception as exc:
                    server.append_log(f"Reader error: {exc}")
                finally:
                    proc.wait()
                    server.exit_code = proc.returncode
                    server.status = "stopped" if proc.returncode == 0 else "failed"
                    server.append_log(f"Process terminated with exit code: {proc.returncode}")
                    bus.publish("server_status_changed", {"profile_id": profile_id, "status": server.status})

            t = threading.Thread(target=_reader, daemon=True)
            t.start()
            server._threads.append(t)

            log_activity("Started Server", f"{server.name} (Port: {server.port or 'N/A'})")
            bus.publish("server_status_changed", {"profile_id": profile_id, "status": "running"})
            return True, "Server started successfully."

        except Exception as exc:
            server.status = "failed"
            server.append_log(f"Failed to launch command: {exc}")
            logger.error("Failed to start server %d: %s", profile_id, exc)
            bus.publish("server_status_changed", {"profile_id": profile_id, "status": "failed"})
            return False, str(exc)

    def stop_server(self, profile_id: int) -> bool:
        """Gracefully stop a running server process."""
        with self._lock:
            server = self._servers.get(profile_id)
            if not server or not server.process or server.process.poll() is not None:
                if server:
                    server.status = "stopped"
                return True

            server.append_log("Stopping server...")
            try:
                # On Windows, kill process tree
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(server.process.pid)],
                    capture_output=True,
                    timeout=5,
                )
            except Exception:
                try:
                    server.process.terminate()
                    server.process.wait(timeout=2)
                except Exception:
                    server.process.kill()

            server.status = "stopped"
            log_activity("Stopped Server", f"{server.name}")
            bus.publish("server_status_changed", {"profile_id": profile_id, "status": "stopped"})
            return True

    def restart_server(self, profile_id: int) -> tuple[bool, str]:
        """Restart a server."""
        self.stop_server(profile_id)
        time.sleep(0.5)
        return self.start_server(profile_id)

    def get_server_status(self, profile_id: int) -> dict[str, Any]:
        """Query state and metrics of a server."""
        server = self.get_or_create_server(profile_id)
        is_running = server.status == "running" and server.process and server.process.poll() is None
        status_label = "running" if is_running else server.status

        uptime = int(time.time() - server.start_time) if (is_running and server.start_time) else 0

        return {
            "profile_id": profile_id,
            "name": server.name,
            "port": server.port,
            "status": status_label,
            "pid": server.process.pid if (is_running and server.process) else None,
            "uptime_seconds": uptime,
            "exit_code": server.exit_code,
            "logs": list(server.logs),
        }

    def get_active_servers(self) -> list[dict[str, Any]]:
        """Return list of all currently running server instances."""
        active = []
        with self._lock:
            for pid, s in self._servers.items():
                if s.status == "running" and s.process and s.process.poll() is None:
                    active.append({
                        "profile_id": pid,
                        "name": s.name,
                        "port": s.port,
                        "pid": s.process.pid,
                        "url": f"http://localhost:{s.port}" if s.port > 0 else "",
                    })
        return active

    def stop_all(self) -> None:
        """Stop all running servers during application shutdown."""
        with self._lock:
            pids = list(self._servers.keys())
        for pid in pids:
            self.stop_server(pid)


server_manager = ServerManager()
