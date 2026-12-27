from pathlib import Path
from typing import Any

from phantom.modules.knowledge.importer import get_documents
from phantom.modules.knowledge.retrieval import get_document_chunks, search_knowledge_chunks
from phantom.modules.projects.detector import get_git_commit_history
from phantom.modules.projects.manager import get_project, get_projects
from phantom.modules.servers.manager import server_manager
from phantom.modules.servers.profiles import get_launch_profiles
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


def build_projects_context(project_id: int | None = None) -> str:
    """Summarize all registered projects, or provide deep context for one selected project."""
    if project_id is not None:
        p = get_project(project_id)
        if not p:
            return "Selected project was not found."

        branch = p.get("git_branch") or "None"
        dirty = " (uncommitted changes)" if p.get("git_dirty") else ""
        lines = [
            f"Focused Project: {p['name']}",
            f"• Language: {p.get('language') or 'Unknown'} | Framework: {p.get('framework') or 'None'}",
            f"• Git Branch: {branch}{dirty}",
            f"• Path: {p['path']}",
        ]
        if p.get("notes"):
            lines.append(f"• Notes: {p['notes'][:400]}")

        profiles = get_launch_profiles(project_id)
        if profiles:
            prof_txt = ", ".join(f"{pr['name']} ({pr['command']})" for pr in profiles[:5])
            lines.append(f"• Launch Profiles: {prof_txt}")

        commits = get_git_commit_history(Path(p["path"]), limit=5)
        if commits:
            lines.append("• Recent Git Commits:")
            for c in commits:
                lines.append(f"  - {c['hash']} ({c['relative_date']}): {c['message']}")

        readme_path = Path(p["path"]) / "README.md"
        if readme_path.is_file():
            try:
                readme = readme_path.read_text(encoding="utf-8", errors="ignore").strip()
                if readme:
                    lines.append(f"• README Excerpt:\n{readme[:800]}")
            except Exception:
                pass
        return "\n".join(lines)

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


def build_knowledge_context(query: str = "", doc_id: int | None = None, limit: int = 5) -> str:
    """Retrieve labeled, well-sized excerpts from stored documents (optionally scoped to one doc)."""
    if doc_id is not None:
        docs = {d["id"]: d for d in get_documents()}
        doc = docs.get(doc_id)
        doc_title = doc["title"] if doc else f"Document #{doc_id}"
        doc_subject = doc.get("subject", "General") if doc else "General"
        chunks = get_document_chunks(doc_id)
        if not chunks:
            return f"No extracted content available for '{doc_title}'."

        selected = chunks[:limit]
        lines = [f"Focused Document: {doc_title} ({doc_subject})"]
        for c in selected:
            excerpt = c["content"].strip()[:900]
            lines.append(f"• [{doc_title} · Page {c['page_number']}]: {excerpt}")
        return "\n".join(lines)

    if not query.strip():
        return ""

    results = search_knowledge_chunks(query, limit=limit)
    if not results:
        return ""

    lines = ["Relevant Stored Document Excerpts:"]
    for r in results:
        title = r.get("title") or "Document"
        subject = r.get("subject") or "General"
        page = r.get("page_number", 1)
        excerpt = r["content"].strip()[:900]
        lines.append(f"• [{title} · {subject} · Page {page}]: {excerpt}")
    return "\n".join(lines)
