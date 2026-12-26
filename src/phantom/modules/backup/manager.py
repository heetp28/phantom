import hashlib
import os
import time
import zipfile
from pathlib import Path
from typing import Any, Callable

from phantom.core.config import IGNORE_DIRS, get_backups_directory
from phantom.core.database import db_session, log_activity
from phantom.core.events import bus
from phantom.core.logging import get_logger
from phantom.core.permissions import is_ignored_path, is_sensitive_file, validate_backup_destination

logger = get_logger("backup_manager")


def calculate_sha256(file_path: Path) -> str:
    """Compute SHA256 checksum of an archive."""
    hasher = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(64 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


def create_backup_job(
    name: str,
    source: str | Path,
    destination: str | Path | None = None,
    schedule: str = "manual",
    retention_count: int = 5,
) -> int:
    """Register a persistent backup task."""
    s_path = Path(source).expanduser().resolve()
    d_path = Path(destination).expanduser().resolve() if destination else get_backups_directory()

    is_valid, err_msg = validate_backup_destination(s_path, d_path)
    if not is_valid:
        raise ValueError(err_msg)

    with db_session() as conn:
        cur = conn.execute("""
            INSERT INTO backup_jobs (name, source, destination, schedule, retention_count)
            VALUES (?, ?, ?, ?, ?)
        """, (name.strip(), str(s_path), str(d_path), schedule, retention_count))
        return cur.lastrowid


def get_backup_jobs() -> list[dict[str, Any]]:
    """Return all configured backup jobs."""
    with db_session() as conn:
        rows = conn.execute("""
            SELECT id, name, source, destination, schedule, retention_count, last_run, status, created_at
            FROM backup_jobs
            ORDER BY id DESC
        """).fetchall()
        return [dict(row) for row in rows]


def get_backup_job(job_id: int) -> dict[str, Any] | None:
    """Fetch a single backup job."""
    with db_session() as conn:
        row = conn.execute("SELECT * FROM backup_jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None


def delete_backup_job(job_id: int) -> None:
    """Remove a backup job configuration."""
    with db_session() as conn:
        conn.execute("DELETE FROM backup_jobs WHERE id = ?", (job_id,))


def execute_backup(
    job_id: int,
    progress_cb: Callable[[int, str], None] | None = None,
) -> dict[str, Any]:
    """Execute backup for a job, create compressed archive, compute SHA256, and enforce retention."""
    job = get_backup_job(job_id)
    if not job:
        raise ValueError(f"Backup job {job_id} not found.")

    source_dir = Path(job["source"]).resolve()
    dest_dir = Path(job["destination"]).resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)

    if not source_dir.is_dir():
        raise ValueError(f"Backup source directory no longer exists: {source_dir}")

    timestamp_str = time.strftime("%Y%m%d_%H%M%S")
    clean_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in job["name"])
    archive_name = f"backup_{clean_name}_{timestamp_str}.zip"
    archive_path = dest_dir / archive_name

    logger.info("Starting backup job '%s' -> %s", job["name"], archive_path)
    files_to_pack: list[tuple[Path, str]] = []

    for parent, dirs, files in os.walk(source_dir):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS and not is_ignored_path(Path(parent) / d)]
        for f in files:
            full_p = Path(parent) / f
            if not is_sensitive_file(full_p):
                rel_path = full_p.relative_to(source_dir)
                files_to_pack.append((full_p, str(rel_path)))

    total_files = len(files_to_pack)
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for idx, (src_file, arc_name) in enumerate(files_to_pack):
            try:
                zf.write(src_file, arc_name)
                if progress_cb and (idx % 15 == 0 or idx == total_files - 1):
                    progress_cb(int((idx + 1) / max(total_files, 1) * 100), src_file.name)
            except Exception as exc:
                logger.warning("Could not add %s to zip: %s", src_file, exc)

    size_bytes = archive_path.stat().st_size
    checksum = calculate_sha256(archive_path)

    # Record history
    with db_session() as conn:
        conn.execute("""
            INSERT INTO backup_history (job_id, archive_name, archive_path, size_bytes, file_count, checksum, status)
            VALUES (?, ?, ?, ?, ?, ?, 'completed')
        """, (job_id, archive_name, str(archive_path), size_bytes, total_files, checksum))

        conn.execute("""
            UPDATE backup_jobs
            SET last_run = CURRENT_TIMESTAMP, status = 'success'
            WHERE id = ?
        """, (job_id,))

    # Enforce retention policy
    retention_count = job.get("retention_count", 5)
    _prune_old_backups(job_id, retention_count)

    log_activity("Completed Backup", f"{job['name']} ({round(size_bytes / (1024*1024), 2)} MB, {total_files} files)")
    bus.publish("backup_completed", {"job_id": job_id, "archive_name": archive_name, "size_bytes": size_bytes})

    return {
        "archive_name": archive_name,
        "archive_path": str(archive_path),
        "size_bytes": size_bytes,
        "file_count": total_files,
        "checksum": checksum,
    }


def _prune_old_backups(job_id: int, retention_count: int) -> None:
    """Safely remove older backup archives that exceed retention limit."""
    with db_session() as conn:
        records = conn.execute("""
            SELECT id, archive_path
            FROM backup_history
            WHERE job_id = ?
            ORDER BY id DESC
        """, (job_id,)).fetchall()

        if len(records) > retention_count:
            excess = records[retention_count:]
            for rec in excess:
                p = Path(rec["archive_path"])
                try:
                    if p.is_file():
                        p.unlink()
                        logger.info("Pruned old backup file: %s", p)
                except Exception as exc:
                    logger.warning("Could not prune file %s: %s", p, exc)

                conn.execute("DELETE FROM backup_history WHERE id = ?", (rec["id"],))


def get_backup_history(job_id: int | None = None) -> list[dict[str, Any]]:
    """Return past backup execution records."""
    with db_session() as conn:
        if job_id is not None:
            rows = conn.execute("""
                SELECT h.*, j.name AS job_name
                FROM backup_history h
                LEFT JOIN backup_jobs j ON h.job_id = j.id
                WHERE h.job_id = ?
                ORDER BY h.id DESC
            """, (job_id,)).fetchall()
        else:
            rows = conn.execute("""
                SELECT h.*, j.name AS job_name
                FROM backup_history h
                LEFT JOIN backup_jobs j ON h.job_id = j.id
                ORDER BY h.id DESC
            """).fetchall()

        return [dict(row) for row in rows]


def restore_backup(archive_path: str | Path, target_dir: str | Path) -> dict[str, Any]:
    """Safely extract backup archive into target directory, preventing path traversal."""
    arc = Path(archive_path).resolve()
    target = Path(target_dir).resolve()
    target.mkdir(parents=True, exist_ok=True)

    if not arc.is_file():
        raise ValueError(f"Backup archive does not exist: {arc}")

    extracted_count = 0
    with zipfile.ZipFile(arc, "r") as zf:
        for member in zf.infolist():
            # Security: prevent path traversal (zip slip)
            extracted_path = target / member.filename
            try:
                extracted_path.resolve().relative_to(target.resolve())
            except ValueError:
                raise PermissionError(f"Attempted directory traversal detected in archive entry: {member.filename}")

            zf.extract(member, target)
            extracted_count += 1

    log_activity("Restored Backup", f"{arc.name} -> {target.name} ({extracted_count} items)")
    return {"target_dir": str(target), "files_restored": extracted_count}
