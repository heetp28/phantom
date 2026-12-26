import os
from pathlib import Path

from phantom.core.config import IGNORE_DIRS, SENSITIVE_EXTENSIONS, SENSITIVE_FILE_PATTERNS


DANGEROUS_SYSTEM_PATHS = {
    Path("C:/"),
    Path("C:/Windows"),
    Path("C:/Program Files"),
    Path("C:/Program Files (x86)"),
    Path("/"),
    Path("/etc"),
    Path("/bin"),
    Path("/usr"),
}


def is_sensitive_file(path_input: str | Path) -> bool:
    """Check if a file contains sensitive data (keys, credentials, env vars)."""
    p = Path(path_input)
    name_lower = p.name.lower()

    if name_lower in {f.lower() for f in SENSITIVE_FILE_PATTERNS}:
        return True

    if p.suffix.lower() in SENSITIVE_EXTENSIONS:
        return True

    for pattern in (".env", "credential", "secret", "private_key"):
        if pattern in name_lower:
            return True

    return False


def is_ignored_path(path_input: str | Path) -> bool:
    """Check if any part of the path falls within an ignored directory."""
    p = Path(path_input)
    parts = set(p.parts)
    return bool(parts.intersection(IGNORE_DIRS))


def validate_safe_path(path_input: str | Path) -> tuple[bool, str]:
    """Ensure path exists and does not target critical system root paths."""
    try:
        resolved = Path(path_input).expanduser().resolve()
    except Exception as exc:
        return False, f"Invalid path format: {exc}"

    if not resolved.exists():
        return False, "Target path does not exist."

    for sys_path in DANGEROUS_SYSTEM_PATHS:
        try:
            if resolved == sys_path.resolve():
                return False, f"Operations directly on {sys_path} are restricted for safety."
        except Exception:
            continue

    return True, ""


def validate_backup_destination(source_input: str | Path, dest_input: str | Path) -> tuple[bool, str]:
    """Validate that source and destination directories for backup are safe."""
    s_valid, s_err = validate_safe_path(source_input)
    if not s_valid:
        return False, f"Backup source invalid: {s_err}"

    d_valid, d_err = validate_safe_path(dest_input)
    if not d_valid:
        return False, f"Backup destination invalid: {d_err}"

    s_res = Path(source_input).resolve()
    d_res = Path(dest_input).resolve()

    if s_res == d_res:
        return False, "Backup source and destination cannot be the exact same directory."

    try:
        d_res.relative_to(s_res)
        return False, "Backup destination cannot be inside the source directory to prevent recursion."
    except ValueError:
        pass

    return True, ""
