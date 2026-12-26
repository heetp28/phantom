import os
from pathlib import Path
from typing import Callable

from phantom.core.config import IGNORE_DIRS
from phantom.core.database import db_session, log_activity
from phantom.core.events import bus
from phantom.core.logging import get_logger
from phantom.core.permissions import is_ignored_path, is_sensitive_file
from phantom.modules.projects.manager import get_projects

logger = get_logger("search_indexer")

INDEXABLE_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".scss",
    ".json", ".toml", ".yaml", ".yml", ".md", ".txt", ".rs", ".go",
    ".cs", ".java", ".sql", ".sh", ".bat", ".ps1", ".cpp", ".c", ".h"
}

MAX_FILE_SIZE_BYTES = 1024 * 1024  # 1 MB


def index_single_project(project_path: str | Path, project_name: str, progress_cb: Callable[[int, str], None] | None = None) -> dict[str, int]:
    """Scan and index all source files of a project into SQLite FTS5."""
    root = Path(project_path).resolve()
    if not root.is_dir():
        return {"files": 0, "errors": 0}

    indexed_count = 0
    error_count = 0

    with db_session() as conn:
        # Clear existing entries for this project
        conn.execute("DELETE FROM file_search_index WHERE project_name = ?", (project_name,))

        for parent, dirs, files in os.walk(root):
            # Prune ignored directories in-place
            dirs[:] = [d for d in dirs if d not in IGNORE_DIRS and not is_ignored_path(Path(parent) / d)]

            for file_name in files:
                file_path = Path(parent) / file_name

                if is_sensitive_file(file_path):
                    continue

                if file_path.suffix.lower() not in INDEXABLE_EXTENSIONS:
                    continue

                try:
                    if file_path.stat().st_size > MAX_FILE_SIZE_BYTES:
                        continue

                    content = file_path.read_text(encoding="utf-8", errors="ignore")
                    norm_path = os.path.normcase(str(file_path))

                    conn.execute("""
                        INSERT INTO file_search_index (path, name, extension, project_name, content)
                        VALUES (?, ?, ?, ?, ?)
                    """, (norm_path, file_name, file_path.suffix.lower(), project_name, content))

                    indexed_count += 1
                    if progress_cb and indexed_count % 20 == 0:
                        progress_cb(indexed_count, file_name)

                except Exception as exc:
                    error_count += 1
                    logger.debug("Failed indexing file %s: %s", file_path, exc)

    logger.info("Indexed project %s: %d files, %d errors", project_name, indexed_count, error_count)
    return {"files": indexed_count, "errors": error_count}


def index_all_projects(progress_cb: Callable[[int, str], None] | None = None) -> dict[str, int]:
    """Index all registered Phantom projects."""
    projects = get_projects()
    total_files = 0
    total_errors = 0

    for p in projects:
        res = index_single_project(p["path"], p["name"], progress_cb)
        total_files += res["files"]
        total_errors += res["errors"]

    log_activity("Completed Search Indexing", f"Indexed {total_files} files across {len(projects)} projects")
    bus.publish("indexing_completed", {"total_files": total_files, "total_errors": total_errors})
    return {"total_files": total_files, "total_errors": total_errors}
