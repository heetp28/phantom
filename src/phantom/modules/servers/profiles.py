from typing import Any

from phantom.core.database import db_session


def add_launch_profile(
    project_id: int,
    name: str,
    command: str,
    working_dir: str = "",
    port: int = 0,
    env_vars: str = "",
    auto_restart: bool = False,
) -> int:
    """Save a reusable development launch configuration."""
    with db_session() as conn:
        cursor = conn.execute("""
            INSERT INTO launch_profiles (
                project_id, name, command, working_dir, port, env_vars, auto_restart
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            project_id,
            name.strip(),
            command.strip(),
            working_dir.strip(),
            port,
            env_vars.strip(),
            1 if auto_restart else 0,
        ))
        return cursor.lastrowid


def get_launch_profiles(project_id: int | None = None) -> list[dict[str, Any]]:
    """Fetch launch profiles, optionally filtered by project."""
    with db_session() as conn:
        if project_id is not None:
            rows = conn.execute("""
                SELECT lp.*, p.name AS project_name, p.path AS project_path
                FROM launch_profiles lp
                JOIN projects p ON lp.project_id = p.id
                WHERE lp.project_id = ?
                ORDER BY lp.id ASC
            """, (project_id,)).fetchall()
        else:
            rows = conn.execute("""
                SELECT lp.*, p.name AS project_name, p.path AS project_path
                FROM launch_profiles lp
                JOIN projects p ON lp.project_id = p.id
                ORDER BY lp.id ASC
            """).fetchall()

        return [dict(row) for row in rows]


def get_launch_profile(profile_id: int) -> dict[str, Any] | None:
    """Fetch a single launch configuration by ID."""
    with db_session() as conn:
        row = conn.execute("""
            SELECT lp.*, p.name AS project_name, p.path AS project_path
            FROM launch_profiles lp
            JOIN projects p ON lp.project_id = p.id
            WHERE lp.id = ?
        """, (profile_id,)).fetchone()
        return dict(row) if row else None


def update_launch_profile(
    profile_id: int,
    name: str | None = None,
    command: str | None = None,
    working_dir: str | None = None,
    port: int | None = None,
    env_vars: str | None = None,
    auto_restart: bool | None = None,
) -> None:
    """Update an existing launch configuration."""
    with db_session() as conn:
        current = get_launch_profile(profile_id)
        if not current:
            raise ValueError(f"Launch profile {profile_id} does not exist.")

        conn.execute("""
            UPDATE launch_profiles
            SET name = ?, command = ?, working_dir = ?, port = ?, env_vars = ?, auto_restart = ?
            WHERE id = ?
        """, (
            name if name is not None else current["name"],
            command if command is not None else current["command"],
            working_dir if working_dir is not None else current["working_dir"],
            port if port is not None else current["port"],
            env_vars if env_vars is not None else current["env_vars"],
            (1 if auto_restart else 0) if auto_restart is not None else current["auto_restart"],
            profile_id,
        ))


def delete_launch_profile(profile_id: int) -> None:
    """Delete a launch configuration."""
    with db_session() as conn:
        conn.execute("DELETE FROM launch_profiles WHERE id = ?", (profile_id,))


def auto_generate_profiles_for_project(project_id: int) -> list[dict[str, Any]]:
    """Inspect project files and auto-create recommended launch profiles."""
    from pathlib import Path
    from phantom.modules.projects.detector import detect_available_scripts
    from phantom.modules.projects.manager import get_project

    project = get_project(project_id)
    if not project:
        return []

    project_path = Path(project["path"])
    scripts = detect_available_scripts(project_path)
    existing = get_launch_profiles(project_id)
    existing_commands = {p["command"].strip().lower() for p in existing}

    created = []
    for sc in scripts:
        cmd_clean = sc["command"].strip()
        if cmd_clean.lower() not in existing_commands:
            pid = add_launch_profile(
                project_id=project_id,
                name=sc["name"],
                command=cmd_clean,
                working_dir=str(project_path),
                port=sc.get("port", 0),
            )
            created.append({**sc, "id": pid})
            existing_commands.add(cmd_clean.lower())

    return created
