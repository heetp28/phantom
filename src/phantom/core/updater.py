"""Permission-gated auto-updater for Phantom Cockpit.

Checks a remote `version.json` manifest (with fallback to the GitHub Releases
API). Never downloads or modifies files until the user explicitly approves.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import re
import subprocess
import urllib.error
import urllib.request
import webbrowser

from phantom.core.config import APP_VERSION

DEFAULT_REPO = "heetp28/phantom"
DEFAULT_UPDATE_MANIFEST_URL = (
    f"https://raw.githubusercontent.com/{DEFAULT_REPO}/main/version.json"
)
DEFAULT_RELEASES_API_URL = (
    f"https://api.github.com/repos/{DEFAULT_REPO}/releases/latest"
)
DEFAULT_RELEASES_PAGE_URL = f"https://github.com/{DEFAULT_REPO}/releases/latest"


@dataclass(frozen=True)
class UpdateCheckResult:
    status: str  # "update_available" | "up_to_date" | "error"
    current_version: str
    latest_version: str = ""
    notes: str = ""
    download_url: str = DEFAULT_RELEASES_PAGE_URL
    source: str = ""
    error: str = ""


def parse_version(raw: str) -> tuple[int, ...]:
    """Parse semantic version strings like 'v1.2.3' or '1.2.3+4' into ints."""
    cleaned = (raw or "").strip().lstrip("vV")
    core = cleaned.split("+", 1)[0].split("-", 1)[0]
    parts = [int(p) for p in re.findall(r"\d+", core)]
    return tuple(parts) if parts else (0,)


def is_newer_version(remote: str, current: str) -> bool:
    """Return True if *remote* represents a strictly newer version than *current*."""
    r = parse_version(remote)
    c = parse_version(current)
    max_len = max(len(r), len(c))
    r_pad = r + (0,) * (max_len - len(r))
    c_pad = c + (0,) * (max_len - len(c))
    return r_pad > c_pad


def _fetch_json(url: str, timeout: float = 6.0) -> dict:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": f"PhantomCockpit/{APP_VERSION}",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Unexpected JSON response format.")
    return data


def check_for_cockpit_update(
    manifest_url: str = DEFAULT_UPDATE_MANIFEST_URL,
    current_version: str = APP_VERSION,
    timeout: float = 6.0,
) -> UpdateCheckResult:
    """Check *manifest_url* for a newer Phantom Cockpit version.

    Falls back to the GitHub Releases API if the manifest is unavailable.
    """
    url = (manifest_url or DEFAULT_UPDATE_MANIFEST_URL).strip()
    errors: list[str] = []

    # 1. Try version.json manifest
    try:
        data = _fetch_json(url, timeout=timeout)
        entry = data.get("cockpit", data)
        latest = str(entry.get("version", "")).strip()
        notes = str(entry.get("notes", "")).strip()
        dl_url = str(entry.get("url", DEFAULT_RELEASES_PAGE_URL)).strip()
        if latest:
            if is_newer_version(latest, current_version):
                return UpdateCheckResult(
                    status="update_available",
                    current_version=current_version,
                    latest_version=latest,
                    notes=notes,
                    download_url=dl_url or DEFAULT_RELEASES_PAGE_URL,
                    source="version.json",
                )
            return UpdateCheckResult(
                status="up_to_date",
                current_version=current_version,
                latest_version=latest,
                notes=notes,
                download_url=dl_url or DEFAULT_RELEASES_PAGE_URL,
                source="version.json",
            )
    except Exception as exc:
        errors.append(f"Manifest: {exc}")

    # 2. Fallback: GitHub Releases latest API
    try:
        rel = _fetch_json(DEFAULT_RELEASES_API_URL, timeout=timeout)
        latest = str(rel.get("tag_name", "")).strip()
        notes = str(rel.get("body", "")).strip()
        dl_url = str(rel.get("html_url", DEFAULT_RELEASES_PAGE_URL)).strip()
        if latest:
            if is_newer_version(latest, current_version):
                return UpdateCheckResult(
                    status="update_available",
                    current_version=current_version,
                    latest_version=latest,
                    notes=notes[:600],
                    download_url=dl_url or DEFAULT_RELEASES_PAGE_URL,
                    source="github_release",
                )
            return UpdateCheckResult(
                status="up_to_date",
                current_version=current_version,
                latest_version=latest,
                notes=notes[:600],
                download_url=dl_url or DEFAULT_RELEASES_PAGE_URL,
                source="github_release",
            )
    except Exception as exc:
        errors.append(f"Releases API: {exc}")

    return UpdateCheckResult(
        status="error",
        current_version=current_version,
        error=" | ".join(errors) or "Could not reach update server.",
    )


def get_repo_root() -> Path:
    """Return the Phantom Cockpit repository root directory."""
    return Path(__file__).resolve().parents[3]


def apply_update(download_url: str = DEFAULT_RELEASES_PAGE_URL) -> tuple[bool, str]:
    """Attempt a safe fast-forward `git pull`; otherwise open *download_url*.

    Refuses to overwrite uncommitted local changes so user work is never lost.
    """
    repo_root = get_repo_root()
    if (repo_root / ".git").exists():
        try:
            dirty = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if dirty.returncode == 0 and not dirty.stdout.strip():
                pull = subprocess.run(
                    ["git", "pull", "--ff-only"],
                    cwd=str(repo_root),
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                if pull.returncode == 0:
                    return True, (
                        "Updated successfully via git pull!\n"
                        "Please restart Phantom Cockpit to apply the new version."
                    )
                err = (pull.stderr or pull.stdout).strip()
                webbrowser.open(download_url or DEFAULT_RELEASES_PAGE_URL)
                return False, (
                    f"Automatic git pull failed ({err or 'non-fast-forward'}).\n"
                    "Opened the release page in your browser instead."
                )
            else:
                webbrowser.open(download_url or DEFAULT_RELEASES_PAGE_URL)
                return False, (
                    "You have uncommitted local changes, so Phantom won't overwrite them.\n"
                    "Opened the release page in your browser instead."
                )
        except Exception:
            pass

    webbrowser.open(download_url or DEFAULT_RELEASES_PAGE_URL)
    return False, "Opened the latest release page in your browser."
