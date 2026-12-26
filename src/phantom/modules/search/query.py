from typing import Any

from phantom.core.database import db_session
from phantom.core.logging import get_logger

logger = get_logger("search_query")


def search_all(
    query_text: str,
    project_filter: str | None = None,
    extension_filter: str | None = None,
    category: str = "all",
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Execute unified search across file index and knowledge base using FTS5."""
    clean_query = query_text.strip()
    if not clean_query:
        return []

    # Clean query string for FTS5 (escape special tokens or quotes)
    fts_query = clean_query.replace('"', '""')
    # If not a phrase, match tokens
    if not (fts_query.startswith('"') and fts_query.endswith('"')):
        # Split terms and join with AND
        words = [w for w in fts_query.split() if w]
        if words:
            fts_query = " ".join(f'"{w}"' for w in words)
        else:
            return []

    results: list[dict[str, Any]] = []

    with db_session() as conn:
        # 1. Search Code & Project Files (unless category is docs-only)
        if category in ("all", "code"):
            conditions = ["file_search_index MATCH ?"]
            params: list[Any] = [fts_query]

            if project_filter:
                conditions.append("project_name = ?")
                params.append(project_filter)

            if extension_filter:
                ext = extension_filter if extension_filter.startswith(".") else f".{extension_filter}"
                conditions.append("extension = ?")
                params.append(ext.lower())

            sql = f"""
                SELECT
                    path,
                    name,
                    extension,
                    project_name,
                    snippet(file_search_index, 4, '<mark>', '</mark>', '...', 25) AS preview
                FROM file_search_index
                WHERE {' AND '.join(conditions)}
                ORDER BY rank
                LIMIT ?
            """
            params.append(limit)

            try:
                rows = conn.execute(sql, params).fetchall()
                for row in rows:
                    results.append({
                        "type": "file",
                        "title": row["name"],
                        "subtitle": f"{row['project_name']} · {row['extension']}",
                        "path": row["path"],
                        "snippet": row["preview"] or "(Match found in filename or symbols)",
                        "project": row["project_name"],
                    })
            except Exception as exc:
                logger.warning("FTS search error on file index: %s", exc)

        # 2. Search Knowledge Base (unless category is code-only)
        if category in ("all", "docs"):
            try:
                k_sql = """
                    SELECT
                        kd.file_path,
                        kd.title,
                        kd.subject,
                        kfts.page,
                        snippet(knowledge_fts, 5, '<mark>', '</mark>', '...', 25) AS preview
                    FROM knowledge_fts kfts
                    JOIN knowledge_documents kd ON kfts.doc_id = kd.id
                    WHERE knowledge_fts MATCH ?
                    ORDER BY rank
                    LIMIT ?
                """
                k_rows = conn.execute(k_sql, (fts_query, limit)).fetchall()
                for kr in k_rows:
                    results.append({
                        "type": "knowledge",
                        "title": kr["title"],
                        "subtitle": f"Subject: {kr['subject']} · Page {kr['page']}",
                        "path": kr["file_path"],
                        "snippet": kr["preview"] or "(Match in knowledge document)",
                        "project": "Knowledge Base",
                    })
            except Exception as exc:
                logger.warning("FTS search error on knowledge base: %s", exc)

    return results[:limit]
