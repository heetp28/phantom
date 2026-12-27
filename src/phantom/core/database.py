import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator

from phantom.core.config import get_database_path
from phantom.core.logging import get_logger

logger = get_logger("database")


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Create a SQLite connection with named-row support and foreign keys enabled."""
    target_path = Path(db_path) if db_path else get_database_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(str(target_path), timeout=15.0)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


@contextmanager
def db_session(db_path: Path | str | None = None) -> Generator[sqlite3.Connection, None, None]:
    """Context manager for atomic database operations with automatic commit/rollback."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception as exc:
        conn.rollback()
        logger.error("Database transaction rolled back due to error: %s", exc)
        raise
    finally:
        conn.close()


def _column_exists(cursor: sqlite3.Cursor, table_name: str, column_name: str) -> bool:
    """Check if a column exists in a given table."""
    cursor.execute(f"PRAGMA table_info({table_name})")
    columns = [row["name"] for row in cursor.fetchall()]
    return column_name in columns


def initialize_database(db_path: Path | str | None = None) -> None:
    """Create all Phantom tables, FTS5 indexes, and run migrations."""
    logger.info("Initializing Phantom database schema...")
    with db_session(db_path) as conn:
        # 1. Projects table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                path TEXT NOT NULL UNIQUE,
                language TEXT DEFAULT '',
                framework TEXT DEFAULT '',
                git_branch TEXT DEFAULT '',
                git_dirty INTEGER DEFAULT 0,
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Migration check for existing v0.1 installations
        cur = conn.cursor()
        for col, col_type in [
            ("language", "TEXT DEFAULT ''"),
            ("framework", "TEXT DEFAULT ''"),
            ("git_branch", "TEXT DEFAULT ''"),
            ("git_dirty", "INTEGER DEFAULT 0"),
            ("notes", "TEXT DEFAULT ''"),
            ("updated_at", "TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP"),
        ]:
            if not _column_exists(cur, "projects", col):
                conn.execute(f"ALTER TABLE projects ADD COLUMN {col} {col_type}")

        # 2. Project Tags table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS project_tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                tag TEXT NOT NULL,
                UNIQUE(project_id, tag)
            )
        """)

        # 3. Launch Profiles table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS launch_profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                command TEXT NOT NULL,
                working_dir TEXT DEFAULT '',
                port INTEGER DEFAULT 0,
                env_vars TEXT DEFAULT '',
                auto_restart INTEGER DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 4. Settings table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)

        # 5. Activity Log table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS activity_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                action TEXT NOT NULL,
                details TEXT DEFAULT ''
            )
        """)

        # 5b. Quick Launcher & Bookmarks table (ProjectOpener Integration)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS launcher_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                name TEXT NOT NULL,
                target TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(category, name)
            )
        """)

        # 6. Trusted Controller Devices table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS controller_trusted_devices (
                device_id TEXT PRIMARY KEY,
                device_name TEXT NOT NULL,
                token TEXT NOT NULL,
                paired_at REAL NOT NULL DEFAULT 0.0
            )
        """)

        # 7. Knowledge Base tables
        conn.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_path TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                subject TEXT DEFAULT 'General',
                file_type TEXT NOT NULL,
                page_count INTEGER DEFAULT 1,
                chunk_count INTEGER DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc_id INTEGER NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
                page_number INTEGER DEFAULT 1,
                content TEXT NOT NULL,
                tags TEXT DEFAULT ''
            )
        """)

        # 8. FTS5 Virtual Tables
        conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS file_search_index USING fts5(
                path,
                name,
                extension,
                project_name,
                content,
                tokenize='porter unicode61'
            )
        """)

        conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
                doc_id UNINDEXED,
                chunk_id UNINDEXED,
                page UNINDEXED,
                title,
                subject,
                content,
                tokenize='porter unicode61'
            )
        """)

    logger.info("Database schema initialized successfully.")


# Settings Helpers
def get_setting(key: str, default: str = "", db_path: Path | str | None = None) -> str:
    """Retrieve an application setting value."""
    with db_session(db_path) as conn:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?",
            (key,),
        ).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str, db_path: Path | str | None = None) -> None:
    """Save or update an application setting."""
    with db_session(db_path) as conn:
        conn.execute("""
            INSERT INTO settings (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """, (key, value))


# Activity Log Helpers
def log_activity(action: str, details: str = "", db_path: Path | str | None = None) -> None:
    """Record an action to the user-facing activity log."""
    try:
        with db_session(db_path) as conn:
            conn.execute(
                "INSERT INTO activity_log (action, details) VALUES (?, ?)",
                (action, details),
            )
    except Exception as exc:
        logger.error("Failed to write to activity_log: %s", exc)


def get_recent_activity(limit: int = 20, db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Fetch recent activity log records, newest first."""
    with db_session(db_path) as conn:
        rows = conn.execute("""
            SELECT id, timestamp, action, details
            FROM activity_log
            ORDER BY id DESC
            LIMIT ?
        """, (limit,)).fetchall()
        return [dict(row) for row in rows]


# Launcher Bookmarks Helpers (ProjectOpener Integration)
def get_launcher_items(category: str | None = None, db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Fetch launcher bookmark items optionally filtered by category."""
    with db_session(db_path) as conn:
        if category:
            rows = conn.execute(
                "SELECT id, category, name, target, created_at FROM launcher_items WHERE category = ? ORDER BY name ASC",
                (category,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, category, name, target, created_at FROM launcher_items ORDER BY category ASC, name ASC"
            ).fetchall()
        return [dict(r) for r in rows]


def add_launcher_item(category: str, name: str, target: str, db_path: Path | str | None = None) -> int:
    """Add or update a launcher bookmark item."""
    with db_session(db_path) as conn:
        cursor = conn.execute("""
            INSERT INTO launcher_items (category, name, target)
            VALUES (?, ?, ?)
            ON CONFLICT(category, name) DO UPDATE SET target = excluded.target
        """, (category.strip(), name.strip(), target.strip()))
        return cursor.lastrowid or 0


def delete_launcher_item(category: str, name: str, db_path: Path | str | None = None) -> bool:
    """Delete a launcher bookmark item by category and name."""
    with db_session(db_path) as conn:
        cur = conn.execute("DELETE FROM launcher_items WHERE category = ? AND name = ?", (category, name))
        return cur.rowcount > 0


def delete_launcher_item_by_id(item_id: int, db_path: Path | str | None = None) -> bool:
    """Delete a launcher bookmark item by primary key."""
    with db_session(db_path) as conn:
        cur = conn.execute("DELETE FROM launcher_items WHERE id = ?", (item_id,))
        return cur.rowcount > 0


# Controller Trusted Devices Helpers
def get_trusted_devices(db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Return all paired controller devices stored in SQLite."""
    with db_session(db_path) as conn:
        rows = conn.execute(
            "SELECT device_id, device_name, token, paired_at FROM controller_trusted_devices ORDER BY paired_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def upsert_trusted_device(
    device_id: str,
    device_name: str,
    token: str,
    paired_at: float,
    db_path: Path | str | None = None,
) -> None:
    """Insert or update a paired controller device in SQLite."""
    with db_session(db_path) as conn:
        conn.execute("""
            INSERT INTO controller_trusted_devices (device_id, device_name, token, paired_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(device_id) DO UPDATE SET
                device_name = excluded.device_name,
                token = excluded.token,
                paired_at = excluded.paired_at
        """, (device_id, device_name, token, paired_at))


def delete_trusted_device(device_id: str, db_path: Path | str | None = None) -> bool:
    """Delete a paired controller device from SQLite."""
    with db_session(db_path) as conn:
        cur = conn.execute("DELETE FROM controller_trusted_devices WHERE device_id = ?", (device_id,))
        return cur.rowcount > 0
