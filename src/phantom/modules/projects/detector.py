import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from phantom.core.config import IGNORE_DIRS


def detect_project_technologies(project_path: Path) -> dict[str, Any]:
    """Inspect project directory and identify language, frameworks, and entry points."""
    tech: dict[str, Any] = {
        "language": "Unknown",
        "framework": "",
        "package_manager": "",
        "entry_point": "",
        "has_docker": False,
        "config_files": [],
    }

    if not project_path.is_dir():
        return tech

    files_in_root = set()
    try:
        files_in_root = {p.name.lower() for p in project_path.iterdir() if p.is_file()}
    except Exception:
        return tech

    # Docker detection
    if "dockerfile" in files_in_root or "docker-compose.yml" in files_in_root or "compose.yaml" in files_in_root:
        tech["has_docker"] = True

    # 1. Python detection
    if any(f in files_in_root for f in ("pyproject.toml", "requirements.txt", "setup.py", "pipfile", "manage.py")):
        tech["language"] = "Python"
        if "pyproject.toml" in files_in_root:
            tech["package_manager"] = "pip/uv/poetry"
            tech["config_files"].append("pyproject.toml")
        elif "requirements.txt" in files_in_root:
            tech["package_manager"] = "pip"
            tech["config_files"].append("requirements.txt")
        elif "pipfile" in files_in_root:
            tech["package_manager"] = "pipenv"

        # Python framework inspection
        if "manage.py" in files_in_root:
            tech["framework"] = "Django"
            tech["entry_point"] = "manage.py"
        else:
            for entry in ("main.py", "app.py", "run.py", "server.py", "src/main.py", "src/app.py"):
                if (project_path / entry).is_file():
                    tech["entry_point"] = entry
                    break

        # Check for FastAPI / Flask in requirements or pyproject
        req_file = project_path / "requirements.txt"
        if req_file.is_file():
            try:
                content = req_file.read_text(encoding="utf-8", errors="ignore").lower()
                if "fastapi" in content:
                    tech["framework"] = "FastAPI"
                elif "flask" in content:
                    tech["framework"] = "Flask"
            except Exception:
                pass

        return tech

    # 2. JavaScript / TypeScript detection
    if "package.json" in files_in_root:
        tech["config_files"].append("package.json")
        is_ts = "tsconfig.json" in files_in_root or any((project_path / "src").glob("*.ts")) if (project_path / "src").is_dir() else False
        tech["language"] = "TypeScript" if is_ts else "JavaScript"

        # Check lockfiles
        if "pnpm-lock.yaml" in files_in_root:
            tech["package_manager"] = "pnpm"
        elif "yarn.lock" in files_in_root:
            tech["package_manager"] = "yarn"
        elif "bun.lockb" in files_in_root or "bun.lock" in files_in_root:
            tech["package_manager"] = "bun"
        else:
            tech["package_manager"] = "npm"

        # Check package.json dependencies for framework
        try:
            pkg_data = json.loads((project_path / "package.json").read_text(encoding="utf-8", errors="ignore"))
            deps = {**pkg_data.get("dependencies", {}), **pkg_data.get("devDependencies", {})}
            if "next" in deps:
                tech["framework"] = "Next.js"
            elif "react" in deps:
                tech["framework"] = "React"
            elif "vue" in deps:
                tech["framework"] = "Vue"
            elif "svelte" in deps or "@sveltejs/kit" in deps:
                tech["framework"] = "Svelte"
            elif "express" in deps:
                tech["framework"] = "Express"
            elif "@angular/core" in deps:
                tech["framework"] = "Angular"
        except Exception:
            pass

        for entry in ("src/index.ts", "src/index.js", "src/main.ts", "src/main.js", "index.ts", "index.js", "app.js"):
            if (project_path / entry).is_file():
                tech["entry_point"] = entry
                break

        return tech

    # 3. Rust detection
    if "cargo.toml" in files_in_root:
        tech["language"] = "Rust"
        tech["package_manager"] = "cargo"
        tech["config_files"].append("Cargo.toml")
        tech["entry_point"] = "src/main.rs" if (project_path / "src/main.rs").is_file() else "Cargo.toml"
        return tech

    # 4. Go detection
    if "go.mod" in files_in_root:
        tech["language"] = "Go"
        tech["package_manager"] = "go modules"
        tech["config_files"].append("go.mod")
        tech["entry_point"] = "main.go" if (project_path / "main.go").is_file() else "go.mod"
        return tech

    # 5. C# / .NET detection
    cs_projects = list(project_path.glob("*.csproj")) + list(project_path.glob("*.sln"))
    if cs_projects:
        tech["language"] = "C# / .NET"
        tech["package_manager"] = "nuget"
        tech["config_files"].append(cs_projects[0].name)
        tech["entry_point"] = "Program.cs" if (project_path / "Program.cs").is_file() else cs_projects[0].name
        return tech

    # 6. Java / Kotlin detection
    if "pom.xml" in files_in_root or "build.gradle" in files_in_root or "build.gradle.kts" in files_in_root:
        tech["language"] = "Java"
        tech["package_manager"] = "Maven" if "pom.xml" in files_in_root else "Gradle"
        tech["config_files"].append("pom.xml" if "pom.xml" in files_in_root else "build.gradle")
        return tech

    # 7. PHP detection
    if "composer.json" in files_in_root:
        tech["language"] = "PHP"
        tech["package_manager"] = "composer"
        tech["config_files"].append("composer.json")
        return tech

    # Fallback: check file extensions in project directory
    for item in project_path.iterdir():
        if item.is_file():
            if item.suffix == ".py":
                tech["language"] = "Python"
                if not tech["entry_point"]:
                    for cand in ("main.py", "app.py", "run.py", "manage.py", item.name):
                        if (project_path / cand).is_file():
                            tech["entry_point"] = cand
                            break
                break
            elif item.suffix in (".js", ".jsx"):
                tech["language"] = "JavaScript"
                break
            elif item.suffix in (".ts", ".tsx"):
                tech["language"] = "TypeScript"
                break
            elif item.suffix == ".html":
                tech["language"] = "HTML/Web"
                break

    return tech


def get_git_info(project_path: Path) -> dict[str, Any]:
    """Query Git repository status, branch, commit info, and uncommitted changes."""
    info: dict[str, Any] = {
        "is_git_repo": False,
        "branch": "",
        "is_dirty": False,
        "commit_hash": "",
        "commit_message": "",
        "commit_author": "",
        "commit_date": "",
        "remote_url": "",
    }

    git_dir = project_path / ".git"
    if not git_dir.exists():
        return info

    git_executable = shutil.which("git")
    if not git_executable:
        info["is_git_repo"] = True
        info["branch"] = "git-detected"
        return info

    info["is_git_repo"] = True

    # 1. Get current branch
    try:
        proc = subprocess.run(
            [git_executable, "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=str(project_path),
            capture_output=True,
            text=True,
            timeout=3,
        )
        if proc.returncode == 0:
            info["branch"] = proc.stdout.strip()
    except Exception:
        pass

    # 2. Check dirty status (uncommitted changes)
    try:
        proc = subprocess.run(
            [git_executable, "status", "--porcelain"],
            cwd=str(project_path),
            capture_output=True,
            text=True,
            timeout=3,
        )
        if proc.returncode == 0:
            info["is_dirty"] = bool(proc.stdout.strip())
    except Exception:
        pass

    # 3. Get latest commit info
    try:
        proc = subprocess.run(
            [git_executable, "log", "-1", "--format=%h%x09%an%x09%cr%x09%s"],
            cwd=str(project_path),
            capture_output=True,
            text=True,
            timeout=3,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            parts = proc.stdout.strip().split("\t")
            if len(parts) >= 4:
                info["commit_hash"] = parts[0]
                info["commit_author"] = parts[1]
                info["commit_date"] = parts[2]
                info["commit_message"] = parts[3]
    except Exception:
        pass

    # 4. Get remote URL
    try:
        proc = subprocess.run(
            [git_executable, "config", "--get", "remote.origin.url"],
            cwd=str(project_path),
            capture_output=True,
            text=True,
            timeout=3,
        )
        if proc.returncode == 0:
            info["remote_url"] = proc.stdout.strip()
    except Exception:
        pass

    return info


def get_git_commit_history(project_path: Path, limit: int = 10) -> list[dict[str, Any]]:
    """Fetch recent Git commit log entries."""
    commits = []
    git_dir = project_path / ".git"
    if not git_dir.exists():
        return commits

    git_executable = shutil.which("git")
    if not git_executable:
        return commits

    try:
        proc = subprocess.run(
            [git_executable, "log", f"-n{limit}", "--format=%h%x09%an%x09%cr%x09%s"],
            cwd=str(project_path),
            capture_output=True,
            text=True,
            timeout=4,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            for line in proc.stdout.strip().splitlines():
                parts = line.split("\t")
                if len(parts) >= 4:
                    commits.append({
                        "hash": parts[0],
                        "author": parts[1],
                        "relative_date": parts[2],
                        "message": parts[3],
                    })
    except Exception as exc:
        logger.debug("Failed getting git commit history for %s: %s", project_path, exc)

    return commits


def detect_available_scripts(project_path: Path) -> list[dict[str, Any]]:
    """Auto-detect runnable development tasks and scripts from project config files."""
    scripts = []
    if not project_path.is_dir():
        return scripts

    # 1. Inspect package.json
    pkg_file = project_path / "package.json"
    if pkg_file.is_file():
        try:
            data = json.loads(pkg_file.read_text(encoding="utf-8", errors="ignore"))
            pkg_scripts = data.get("scripts", {})
            for script_name, cmd in pkg_scripts.items():
                port = 0
                cmd_lower = cmd.lower()
                if "next" in cmd_lower:
                    port = 3000
                elif "vite" in cmd_lower:
                    port = 5173
                elif "3000" in cmd_lower:
                    port = 3000
                elif "8080" in cmd_lower:
                    port = 8080

                scripts.append({
                    "name": f"npm run {script_name}",
                    "command": f"npm run {script_name}",
                    "port": port,
                    "description": f"Defined in package.json: {cmd[:40]}",
                })
        except Exception:
            pass

    # 2. Inspect Python projects
    tech = detect_project_technologies(project_path)
    if tech.get("language") == "Python":
        fw = tech.get("framework")
        if fw == "FastAPI":
            scripts.append({
                "name": "FastAPI Dev Server",
                "command": "python -m uvicorn main:app --reload --port 8000",
                "port": 8000,
                "description": "FastAPI auto-reloading server",
            })
        elif fw == "Django":
            scripts.append({
                "name": "Django Dev Server",
                "command": "python manage.py runserver 8000",
                "port": 8000,
                "description": "Django built-in development server",
            })
        elif fw == "Flask":
            scripts.append({
                "name": "Flask Run",
                "command": "flask run --port 5000",
                "port": 5000,
                "description": "Flask development server",
            })
        elif tech.get("entry_point"):
            scripts.append({
                "name": f"Run {tech['entry_point']}",
                "command": f"python {tech['entry_point']}",
                "port": 0,
                "description": "Execute main Python entry point",
            })

        # Test command if tests exist
        if (project_path / "tests").is_dir() or any(project_path.glob("test_*.py")):
            scripts.append({
                "name": "Run Pytest Suite",
                "command": "pytest -v",
                "port": 0,
                "description": "Run automated Python tests",
            })

    # 3. Rust projects
    if (project_path / "Cargo.toml").is_file():
        scripts.append({
            "name": "Cargo Run",
            "command": "cargo run",
            "port": 0,
            "description": "Compile and run Rust binary",
        })
        scripts.append({
            "name": "Cargo Test",
            "command": "cargo test",
            "port": 0,
            "description": "Run Rust tests",
        })

    # 4. Go projects
    if (project_path / "go.mod").is_file():
        scripts.append({
            "name": "Go Run",
            "command": "go run .",
            "port": 0,
            "description": "Execute Go application",
        })

    # 5. .NET projects
    if list(project_path.glob("*.csproj")):
        scripts.append({
            "name": "Dotnet Watch Run",
            "command": "dotnet watch run",
            "port": 5000,
            "description": "Run .NET with hot reload",
        })

    return scripts

