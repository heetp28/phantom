from pathlib import Path
import os

APP_NAME = "Phantom"
APP_VERSION = "1.0.0"
APP_SUBTITLE = "Personal Developer Cockpit"

DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "llama3"

# Directories ignored by universal search, tech detection, and scanners
IGNORE_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "target",
    "bin",
    "obj",
    ".idea",
    ".vscode",
    ".pytest_cache",
    ".mypy_cache",
}

# Sensitive files that should never be indexed or exposed
SENSITIVE_FILE_PATTERNS = {
    ".env",
    ".env.local",
    ".env.production",
    "id_rsa",
    "id_rsa.pub",
    "id_ed25519",
    "credentials.json",
    "service_account.json",
    "service-account.json",
}

SENSITIVE_EXTENSIONS = {
    ".pem",
    ".key",
    ".pfx",
    ".p12",
    ".kdbx",
}


def get_data_directory() -> Path:
    """Return Phantom's persistent application-data directory."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        base = Path(local_app_data)
    else:
        base = Path.home() / ".local" / "share"

    data_dir = base / "Phantom"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_logs_directory() -> Path:
    """Return Phantom's log files directory."""
    logs_dir = get_data_directory() / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    return logs_dir


def get_database_path() -> Path:
    """Return Phantom's SQLite database file path."""
    return get_data_directory() / "phantom.db"
