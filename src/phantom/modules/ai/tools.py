from typing import Any

from phantom.modules.knowledge.retrieval import search_knowledge_chunks
from phantom.modules.projects.manager import get_projects
from phantom.modules.servers.manager import server_manager
from phantom.modules.system.monitor import system_monitor
from phantom.modules.system.processes import get_listening_ports


def build_system_context() -> str:
    """Collect brief snapshot of current system health and open dev ports."""
    stats = system_monitor.get_snapshot()
    ports = get_listening_ports()
    dev_ports = [f"Port {p['port']} ({p['description']})" for p in ports if p["is_dev"]][:5]

    lines = [
        "Current System Health:",
        f"• CPU Load: {stats['cpu_percent']}%",
        f"• RAM Usage: {stats['ram_percent']}% ({stats['ram_used_gb']} GB / {stats['ram_total_gb']} GB)",
        f"• Network: ⭡ {stats['net_sent_kb_s']} KB/s | ⭣ {stats['net_recv_kb_s']} KB/s",
        f"• Dev Ports in Use: {', '.join(dev_ports) if dev_ports else 'None'}",
    ]
    return "\n".join(lines)


def build_projects_context() -> str:
    """Summarize registered projects and git state."""
    projects = get_projects()
    if not projects:
        return "No projects are currently registered in Phantom."

    lines = ["Registered Coding Projects:"]
    for p in projects[:8]:
        branch = f" [Git: {p.get('git_branch')}]" if p.get("git_branch") else ""
        dirty = " (uncommitted changes)" if p.get("git_dirty") else ""
        lines.append(f"• {p['name']} ({p.get('language') or 'Unknown'}{branch}{dirty}) - Path: {p['path']}")
    return "\n".join(lines)


def build_servers_context() -> str:
    """List active development servers."""
    active = server_manager.get_active_servers()
    if not active:
        return "No development servers are currently running in Phantom."

    lines = ["Active Development Servers:"]
    for s in active:
        lines.append(f"• {s['name']} (Port: {s['port'] or 'N/A'}, PID: {s['pid']})")
    return "\n".join(lines)


def build_knowledge_context(query: str = "") -> str:
    """Search knowledge base for relevant chunks if query exists."""
    if not query:
        return ""
    # Retrieve top 3 matching chunks
    results = search_knowledge_chunks(query, limit=3)
    if not results:
        return ""

    lines = ["Relevant Knowledge Base Excerpts:"]
    for r in results:
        lines.append(f"• [Page {r['page_number']}]: {r['content'][:250]}...")
    return "\n".join(lines)
