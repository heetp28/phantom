import os
from pathlib import Path
from typing import Any

from phantom.core.config import IGNORE_DIRS
from phantom.core.database import db_session, log_activity
from phantom.core.events import bus
from phantom.core.logging import get_logger
from phantom.modules.projects.detector import detect_project_technologies, get_git_info

logger = get_logger("project_manager")


def add_project(path: str | Path, name: str | None = None) -> int:
    """Register a new project directory and auto-populate metadata."""
    project_path = Path(path).expanduser().resolve()
    if not project_path.is_dir():
        raise ValueError(f"Project directory does not exist: {project_path}")

    normalized_path = os.path.normcase(str(project_path))
    project_name = name or project_path.name

    # Inspect technology & git state
    tech = detect_project_technologies(project_path)
    git_info = get_git_info(project_path)

    with db_session() as conn:
        try:
            cursor = conn.execute("""
                INSERT INTO projects (name, path, language, framework, git_branch, git_dirty)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                project_name,
                normalized_path,
                tech.get("language", ""),
                tech.get("framework", ""),
                git_info.get("branch", ""),
                1 if git_info.get("is_dirty") else 0,
            ))
            project_id = cursor.lastrowid
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc):
                raise ValueError("This project folder is already registered.") from exc
            raise

    log_activity("Registered Project", f"{project_name} ({tech.get('language') or 'General'})")
    bus.publish("project_added", {"id": project_id, "name": project_name, "path": normalized_path})
    return project_id


def get_projects() -> list[dict[str, Any]]:
    """Return all registered projects with their tags, newest first."""
    with db_session() as conn:
        rows = conn.execute("""
            SELECT id, name, path, language, framework, git_branch, git_dirty, notes, created_at, updated_at
            FROM projects
            ORDER BY id DESC
        """).fetchall()

        projects = []
        for row in rows:
            p_dict = dict(row)
            # Fetch tags
            tags_rows = conn.execute(
                "SELECT tag FROM project_tags WHERE project_id = ?",
                (p_dict["id"],),
            ).fetchall()
            p_dict["tags"] = [t["tag"] for t in tags_rows]
            projects.append(p_dict)

        return projects


def get_project(project_id: int) -> dict[str, Any] | None:
    """Fetch a single project by ID."""
    with db_session() as conn:
        row = conn.execute("""
            SELECT id, name, path, language, framework, git_branch, git_dirty, notes, created_at, updated_at
            FROM projects
            WHERE id = ?
        """, (project_id,)).fetchone()

        if not row:
            return None

        p_dict = dict(row)
        tags_rows = conn.execute(
            "SELECT tag FROM project_tags WHERE project_id = ?",
            (project_id,),
        ).fetchall()
        p_dict["tags"] = [t["tag"] for t in tags_rows]
        return p_dict


def update_project(project_id: int, name: str | None = None, notes: str | None = None) -> None:
    """Update project user-configurable fields."""
    with db_session() as conn:
        if name is not None:
            conn.execute("UPDATE projects SET name = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (name, project_id))
        if notes is not None:
            conn.execute("UPDATE projects SET notes = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (notes, project_id))


def refresh_project_metadata(project_id: int) -> dict[str, Any] | None:
    """Re-scan tech and Git status for a registered project."""
    project = get_project(project_id)
    if not project:
        return None

    project_path = Path(project["path"])
    if not project_path.is_dir():
        return project

    tech = detect_project_technologies(project_path)
    git_info = get_git_info(project_path)

    with db_session() as conn:
        conn.execute("""
            UPDATE projects
            SET language = ?, framework = ?, git_branch = ?, git_dirty = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (
            tech.get("language", ""),
            tech.get("framework", ""),
            git_info.get("branch", ""),
            1 if git_info.get("is_dirty") else 0,
            project_id,
        ))

    return get_project(project_id)


def remove_project(project_id: int) -> None:
    """Unregister a project from Phantom without deleting filesystem files."""
    project = get_project(project_id)
    with db_session() as conn:
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))

    if project:
        log_activity("Removed Project", f"Project: {project['name']}")
        bus.publish("project_removed", {"id": project_id, "name": project["name"]})


def add_project_tag(project_id: int, tag: str) -> None:
    """Assign a tag to a project."""
    clean_tag = tag.strip().lower()
    if not clean_tag:
        return
    with db_session() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO project_tags (project_id, tag)
            VALUES (?, ?)
        """, (project_id, clean_tag))


def remove_project_tag(project_id: int, tag: str) -> None:
    """Remove a tag from a project."""
    with db_session() as conn:
        conn.execute("DELETE FROM project_tags WHERE project_id = ? AND tag = ?", (project_id, tag.strip().lower()))


def scan_directory_for_projects(root_dir: str | Path, max_depth: int = 2) -> list[Path]:
    """Scan directory recursively to discover candidate coding projects."""
    root = Path(root_dir).expanduser().resolve()
    if not root.is_dir():
        return []

    discovered = []
    signatures = {
        ".git", "package.json", "pyproject.toml", "requirements.txt",
        "cargo.toml", "go.mod", "pom.xml", "build.gradle"
    }

    def _walk(current: Path, depth: int):
        if depth > max_depth or current.name in IGNORE_DIRS:
            return

        try:
            entries = list(current.iterdir())
        except Exception:
            return

        names_lower = {e.name.lower() for e in entries}
        if any(sig in names_lower for sig in signatures) or any(e.suffix == ".csproj" for e in entries):
            if current != root:
                discovered.append(current)
                return  # Don't recurse deeper into an already recognized project

        for sub in entries:
            if sub.is_dir() and sub.name not in IGNORE_DIRS:
                _walk(sub, depth + 1)

    _walk(root, 0)
    return discovered
