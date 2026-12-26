
import os
import shutil
import subprocess
from pathlib import Path

from phantom.database import get_connection, get_setting


def add_project(path: str) -> None:
    """Register an existing directory as a Phantom project."""
    project_path = Path(path).expanduser().resolve()

    if not project_path.is_dir():
        raise ValueError("Please select an existing project folder.")

    normalized_path = os.path.normcase(str(project_path))
    name = project_path.name

    try:
        with get_connection() as connection:
            connection.execute(
                "INSERT INTO projects (name, path) VALUES (?, ?)",
                (name, normalized_path),
            )
    except Exception as exc:
        if "UNIQUE constraint failed" in str(exc):
            raise ValueError("This project is already registered.") from exc
        raise


def get_projects() -> list[dict]:
    """Return registered projects, newest first."""
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT id, name, path, created_at
            FROM projects
            ORDER BY id DESC
        """).fetchall()

    return [dict(row) for row in rows]


def remove_project(project_id: int) -> None:
    """Remove a project from Phantom without deleting its files."""
    with get_connection() as connection:
        connection.execute(
            "DELETE FROM projects WHERE id = ?",
            (project_id,),
        )


def open_project_folder(path: str) -> None:
    """Open the project directory in Windows File Explorer."""
    project_path = Path(path)

    if not project_path.is_dir():
        raise ValueError("The project folder no longer exists.")

    os.startfile(str(project_path))


def open_project_in_vscode(path: str) -> None:
    """Open a project in VS Code."""
    project_path = Path(path)

    if not project_path.is_dir():
        raise ValueError("The project folder no longer exists.")

    configured_code = get_setting("vscode_path", "").strip()

    if configured_code:
        executable = Path(configured_code)
        if not executable.is_file():
            raise ValueError("The configured VS Code executable was not found.")
        command = [str(executable)]
    else:
        vscode = shutil.which("code.cmd") or shutil.which("code")

        if not vscode:
            raise ValueError(
                "VS Code was not found. Configure its executable "
                "in Phantom Settings, or install the 'code' command."
            )

        command = [vscode]

    subprocess.Popen(command + [str(project_path)])


def open_project_terminal(path: str) -> None:
    """Open a CMD terminal in the selected project directory."""
    project_path = Path(path)

    if not project_path.is_dir():
        raise ValueError("The project folder no longer exists.")

    subprocess.Popen(
        ["cmd.exe", "/K"],
        cwd=str(project_path),
        creationflags=subprocess.CREATE_NEW_CONSOLE,
    )
