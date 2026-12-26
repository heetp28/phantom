from phantom.modules.system.monitor import system_monitor
from phantom.modules.system.processes import get_listening_ports, get_top_processes


def test_system_monitor_snapshot():
    snapshot = system_monitor.get_snapshot()

    assert "cpu_percent" in snapshot
    assert "ram_percent" in snapshot
    assert "ram_total_gb" in snapshot
    assert "ram_used_gb" in snapshot
    assert "uptime_seconds" in snapshot
    assert "disks" in snapshot

    assert 0 <= snapshot["cpu_percent"] <= 100
    assert 0 <= snapshot["ram_percent"] <= 100
    assert snapshot["ram_total_gb"] > 0


def test_process_listing():
    procs = get_top_processes(limit=10)
    assert len(procs) > 0

    first = procs[0]
    assert "pid" in first
    assert "name" in first
    assert "cpu_percent" in first
    assert "memory_mb" in first


def test_listening_ports():
    ports = get_listening_ports()
    assert isinstance(ports, list)
    for p in ports[:5]:
        assert "port" in p
        assert "process_name" in p
        assert "is_dev" in p
        assert "url" in p
