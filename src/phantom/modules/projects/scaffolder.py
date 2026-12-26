import os
from pathlib import Path
import shutil
import subprocess
from typing import Any

from phantom.core.database import log_activity
from phantom.core.logging import get_logger
from phantom.modules.projects.manager import add_project

logger = get_logger("scaffolder")

INVALID_PATH_CHARS = '<>:"/\\|?*'


def validate_project_name(name: str) -> tuple[bool, str]:
    """Check if a project name contains invalid Windows filesystem characters."""
    name_clean = name.strip()
    if not name_clean:
        return False, "Project name cannot be empty."

    for char in INVALID_PATH_CHARS:
        if char in name_clean:
            return False, f"Project name cannot contain invalid character: '{char}'"

    return True, ""


def scaffold_project(
    base_path: Path | str,
    project_name: str,
    project_type: str = "Python",
    create_src: bool = True,
    create_public: bool = False,
    create_docs: bool = True,
    create_data: bool = False,
    create_test: bool = True,
    create_readme: bool = True,
    create_env: bool = True,
    init_git: bool = True,
    register_in_phantom: bool = True,
    open_in_explorer: bool = False,
) -> tuple[bool, str, Path | None]:
    """Scaffold a new project directory with templates, optional Git repo, and Phantom registration."""
    is_valid, msg = validate_project_name(project_name)
    if not is_valid:
        return False, msg, None

    base_dir = Path(base_path).resolve()
    if not base_dir.is_dir():
        return False, f"Base directory does not exist: {base_dir}", None

    project_dir = base_dir / project_name.strip()
    if project_dir.exists():
        return False, f"Target directory already exists: {project_dir}", None

    try:
        project_dir.mkdir(parents=True, exist_ok=True)

        # 1. Directory Structure
        if create_src:
            (project_dir / "src").mkdir(exist_ok=True)
        if create_public:
            (project_dir / "public").mkdir(exist_ok=True)
        if create_docs:
            (project_dir / "docs").mkdir(exist_ok=True)
        if create_data:
            (project_dir / "data").mkdir(exist_ok=True)
        if create_test:
            (project_dir / "test").mkdir(exist_ok=True)

        target_code_dir = (project_dir / "src") if create_src else project_dir

        # 2. Boilerplate Code Templates
        p_type = project_type.strip().lower()
        if "python" in p_type:
            (target_code_dir / "main.py").write_text(
                'def main():\n    print("Hello from Phantom & ProjectOpener!")\n\n\nif __name__ == "__main__":\n    main()\n',
                encoding="utf-8",
            )
        elif "java" in p_type:
            (target_code_dir / "Main.java").write_text(
                'public class Main {\n    public static void main(String[] args) {\n        System.out.println("Hello World");\n    }\n}\n',
                encoding="utf-8",
            )
        elif p_type == "c":
            (target_code_dir / "main.c").write_text(
                '#include <stdio.h>\n\nint main() {\n    printf("Hello, World\\n");\n    return 0;\n}\n',
                encoding="utf-8",
            )
        elif "c++" in p_type or "cpp" in p_type:
            (target_code_dir / "main.cpp").write_text(
                '#include <iostream>\n\nint main() {\n    std::cout << "Hello World" << std::endl;\n    return 0;\n}\n',
                encoding="utf-8",
            )
        elif "web" in p_type:
            web_dir = (project_dir / "public") if create_public else project_dir
            (web_dir / "index.html").write_text(
                f'<!DOCTYPE html>\n<html lang="en">\n<head>\n    <meta charset="UTF-8">\n    <title>{project_name}</title>\n</head>\n<body>\n    <h1>Hello from {project_name}</h1>\n</body>\n</html>\n',
                encoding="utf-8",
            )
        elif "node" in p_type:
            (project_dir / "package.json").write_text(
                f'{{\n  "name": "{project_name.lower().replace(" ", "-")}",\n  "version": "1.0.0",\n  "scripts": {{\n    "start": "node src/index.js"\n  }}\n}}\n',
                encoding="utf-8",
            )
            (target_code_dir / "index.js").write_text('console.log("Hello Node.js");\n', encoding="utf-8")

        # 3. Standard Project Files
        if create_readme:
            (project_dir / "README.md").write_text(
                f"# {project_name}\n\nBootstrapped with Phantom Developer Cockpit (ProjectOpener Engine).\n\n## Tech Stack\n- {project_type}\n",
                encoding="utf-8",
            )

        if create_env:
            (project_dir / ".env").write_text(
                "# Environment Variables\nPORT=8000\nENV=development\n",
                encoding="utf-8",
            )

        # 4. Git Initialization
        if init_git:
            git_exe = shutil.which("git")
            if git_exe:
                try:
                    subprocess.run([git_exe, "init"], cwd=str(project_dir), check=True, capture_output=True, text=True)
                    (project_dir / ".gitignore").write_text(
                        "test/\n.env\ndata/\n__pycache__/\nnode_modules/\n.venv/\n*.pyc\n",
                        encoding="utf-8",
                    )
                    subprocess.run([git_exe, "add", "."], cwd=str(project_dir), check=True, capture_output=True, text=True)
                    subprocess.run(
                        [
                            git_exe,
                            "-c", "user.name=Phantom",
                            "-c", "user.email=phantom@cockpit.local",
                            "commit",
                            "-m", "Initial commit from Phantom project scaffolder",
                        ],
                        cwd=str(project_dir),
                        check=True,
                        capture_output=True,
                        text=True,
                    )
                except Exception as exc:
                    logger.warning("Git initialization error on %s: %s", project_dir, exc)

        # 5. Register in Phantom's Project Manager
        proj_id = None
        if register_in_phantom:
            try:
                proj_id = add_project(project_dir)
            except Exception as exc:
                logger.warning("Could not auto-register project in Phantom database: %s", exc)

        log_activity("Scaffolded Project", f"{project_name} ({project_type}) at {project_dir}")

        if open_in_explorer:
            try:
                os.startfile(str(project_dir))
            except Exception:
                pass

        return True, f"Successfully created project '{project_name}'.", project_dir

    except Exception as exc:
        logger.error("Failed scaffolding project '%s': %s", project_name, exc)
        return False, f"Failed to scaffold project: {exc}", None


def scaffold_new_file(
    parent_dir: Path | str,
    file_name: str,
    open_after: bool = False,
) -> tuple[bool, str, Path | None]:
    """Create a new code or text file in the specified directory."""
    dir_path = Path(parent_dir).resolve()
    if not dir_path.is_dir():
        return False, f"Directory does not exist: {dir_path}", None

    file_path = dir_path / file_name.strip()
    if file_path.exists():
        return False, f"File already exists: {file_path}", None

    try:
        file_path.touch()
        log_activity("Created File", str(file_path))

        if open_after:
            try:
                os.startfile(str(dir_path))
            except Exception:
                pass

        return True, f"Created file {file_path.name}", file_path
    except Exception as exc:
        logger.error("Failed creating file %s: %s", file_path, exc)
        return False, str(exc), None
