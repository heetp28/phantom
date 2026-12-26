import json
import os
from pathlib import Path
import subprocess
import threading
from typing import Any
import webbrowser

from phantom.core.config import get_data_directory
from phantom.core.database import (
    add_launcher_item as db_add_launcher_item,
    delete_launcher_item as db_delete_launcher_item,
    get_launcher_items as db_get_launcher_items,
    get_setting,
    log_activity,
    set_setting,
)
from phantom.core.logging import get_logger

logger = get_logger("launcher")

DEFAULT_CATEGORIES = ("URLs", "Files", "Apps", "Other")


def get_directory_json_path() -> Path:
    """Resolve directory.json path in current workspace or app data directory."""
    # Check local workspace root first
    local_json = Path("directory.json")
    if local_json.is_file():
        return local_json.resolve()

    # Check Phantom data directory
    app_data_json = get_data_directory() / "directory.json"
    return app_data_json


def get_default_workspace() -> str:
    """Return the configured default workspace/directory."""
    return get_setting("launcher_default_path", "")


def set_default_workspace(path: str) -> None:
    """Set the default workspace folder."""
    set_setting("launcher_default_path", path.strip())
    log_activity("Updated Default Workspace", path.strip())
    # Update directory.json if available
    export_to_directory_json()


def get_all_launcher_items() -> dict[str, dict[str, str]]:
    """Return categorized dictionary of all bookmarks: {URLs: {}, Files: {}, Apps: {}, Other: {}}."""
    items_by_cat: dict[str, dict[str, str]] = {cat: {} for cat in DEFAULT_CATEGORIES}

    # Query from database
    db_rows = db_get_launcher_items()
    if not db_rows:
        # Check if directory.json exists and import from it
        sync_launcher_with_directory_json()
        db_rows = db_get_launcher_items()

    for row in db_rows:
        cat = row["category"]
        if cat not in items_by_cat:
            items_by_cat[cat] = {}
        items_by_cat[cat][row["name"]] = row["target"]

    return items_by_cat


def add_launcher_bookmark(category: str, name: str, target: str) -> tuple[bool, str]:
    """Add a new launcher item and persist across database and directory.json."""
    if not name or not target:
        return False, "Bookmark name and target path/URL cannot be empty."

    category_clean = category.strip()
    if category_clean not in DEFAULT_CATEGORIES:
        category_clean = "Other"

    name_clean = name.strip()
    target_clean = target.strip()

    try:
        db_add_launcher_item(category_clean, name_clean, target_clean)
        log_activity("Added Bookmark", f"[{category_clean}] {name_clean} -> {target_clean}")
        export_to_directory_json()
        return True, f"Bookmark '{name_clean}' added to {category_clean}."
    except Exception as exc:
        logger.error("Failed adding launcher bookmark: %s", exc)
        return False, str(exc)


def remove_launcher_bookmark(category: str, name: str) -> tuple[bool, str]:
    """Remove a launcher item from database and directory.json."""
    try:
        deleted = db_delete_launcher_item(category.strip(), name.strip())
        if deleted:
            log_activity("Removed Bookmark", f"[{category}] {name}")
            export_to_directory_json()
            return True, f"Bookmark '{name}' removed."
        return False, f"Bookmark '{name}' not found."
    except Exception as exc:
        logger.error("Failed removing launcher bookmark: %s", exc)
        return False, str(exc)


def launch_bookmark(category: str, name: str) -> tuple[bool, str]:
    """Execute/open a bookmarked item."""
    items = get_all_launcher_items()
    cat_items = items.get(category, {})
    if name not in cat_items:
        return False, f"Bookmark '{name}' not found in category '{category}'."

    target = cat_items[name]
    return launch_target(target, category)


def launch_target(target: str, category: str = "URLs") -> tuple[bool, str]:
    """Open a URL, file, application, or directory target."""
    if not target:
        return False, "Target is empty."

    try:
        if category == "URLs" or target.startswith(("http://", "https://", "ftp://")):
            webbrowser.open(target)
            log_activity("Opened URL", target)
            return True, f"Opened URL {target}"

        # Files, Apps, or directories
        if os.path.exists(target):
            os.startfile(target)
            log_activity(f"Launched {category}", target)
            return True, f"Launched {target}"
        elif category == "Apps":
            import shutil
            exe_name = target.split()[0] if target.strip() else ""
            if shutil.which(exe_name):
                subprocess.Popen(target, shell=True)
                log_activity("Launched Command", target)
                return True, f"Executed command {target}"

        return False, f"Target does not exist on disk or PATH: {target}"
    except Exception as exc:
        logger.error("Failed launching target '%s': %s", target, exc)
        return False, f"Could not launch {target}: {exc}"


def launch_default_workspace() -> tuple[bool, str]:
    """Open the configured default workspace directory."""
    default_path = get_default_workspace()
    if not default_path:
        return False, "No default workspace directory has been set."

    if os.path.exists(default_path):
        os.startfile(default_path)
        log_activity("Opened Default Workspace", default_path)
        return True, f"Opened default workspace: {default_path}"
    return False, f"Default workspace directory does not exist: {default_path}"


def sync_launcher_with_directory_json() -> None:
    """Import bookmarks and default workspace from directory.json into SQLite."""
    json_path = get_directory_json_path()
    if not json_path.is_file():
        # Provide default starter bookmarks if completely new
        starter_bookmarks = [
            ("URLs", "Google", "https://www.google.com/"),
            ("URLs", "GitHub", "https://github.com/"),
            ("Apps", "Notepad", "notepad.exe"),
        ]
        for cat, name, target in starter_bookmarks:
            try:
                db_add_launcher_item(cat, name, target)
            except Exception:
                pass
        export_to_directory_json()
        return

    try:
        content = json_path.read_text(encoding="utf-8")
        data = json.loads(content)
        if isinstance(data, list) and len(data) >= 2:
            categories = data[0]
            default_info = data[1]

            if isinstance(categories, dict):
                for cat, items in categories.items():
                    if isinstance(items, dict):
                        for name, target in items.items():
                            if isinstance(name, str) and isinstance(target, str):
                                db_add_launcher_item(cat, name, target)

            if isinstance(default_info, dict) and "Default" in default_info:
                if not get_default_workspace() and default_info["Default"]:
                    set_setting("launcher_default_path", default_info["Default"])
    except Exception as exc:
        logger.warning("Could not sync with directory.json: %s", exc)


def export_to_directory_json() -> None:
    """Export current SQLite bookmarks to directory.json format for ProjectOpener compatibility."""
    json_path = get_directory_json_path()
    categories = get_all_launcher_items()
    default_path = get_default_workspace()

    data = [categories, {"Default": default_path}]
    try:
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(data, indent=4), encoding="utf-8")
    except Exception as exc:
        logger.warning("Could not export to directory.json at %s: %s", json_path, exc)
