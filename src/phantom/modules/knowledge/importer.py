import os
from pathlib import Path
from typing import Any

from phantom.core.database import db_session, log_activity
from phantom.core.events import bus
from phantom.core.logging import get_logger

logger = get_logger("knowledge_importer")


def extract_pdf_pages(file_path: Path) -> list[tuple[int, str]]:
    """Extract page number and text from a PDF file using PyMuPDF."""
    pages = []
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(str(file_path))
        for page_idx in range(len(doc)):
            page = doc[page_idx]
            text = page.get_text()
            if text.strip():
                pages.append((page_idx + 1, text.strip()))
        doc.close()
    except Exception as exc:
        logger.error("PyMuPDF failed on %s: %s", file_path, exc)
        raise ValueError(f"Could not read PDF: {exc}") from exc
    return pages


def extract_docx_pages(file_path: Path) -> list[tuple[int, str]]:
    """Extract text from Word .docx file using python-docx."""
    pages = []
    try:
        import docx
        doc = docx.Document(str(file_path))
        full_text = []
        for p in doc.paragraphs:
            if p.text.strip():
                full_text.append(p.text.strip())

        # Group paragraphs into synthetic pages (~300 words per page)
        words: list[str] = []
        page_num = 1
        for para in full_text:
            words.extend(para.split())
            if len(words) >= 300:
                pages.append((page_num, " ".join(words)))
                words = []
                page_num += 1
        if words:
            pages.append((page_num, " ".join(words)))
    except Exception as exc:
        logger.error("python-docx failed on %s: %s", file_path, exc)
        raise ValueError(f"Could not read Word document: {exc}") from exc
    return pages


def extract_text_pages(file_path: Path) -> list[tuple[int, str]]:
    """Extract text from markdown or text file."""
    content = file_path.read_text(encoding="utf-8", errors="ignore").strip()
    if not content:
        return []
    # Split by major headings (#) or chunks
    sections = [s.strip() for s in content.split("\n# ") if s.strip()]
    if not sections:
        return [(1, content)]
    return [(idx + 1, f"# {sec}" if not sec.startswith("#") else sec) for idx, sec in enumerate(sections)]


def import_document(file_path: str | Path, subject: str = "General", custom_title: str | None = None) -> int:
    """Import a study document into the College Knowledge Base and index chunks."""
    p = Path(file_path).resolve()
    if not p.is_file():
        raise ValueError(f"Document file not found: {p}")

    ext = p.suffix.lower()
    title = custom_title.strip() if custom_title else p.stem

    if ext == ".pdf":
        pages = extract_pdf_pages(p)
        file_type = "PDF"
    elif ext in (".docx", ".doc"):
        pages = extract_docx_pages(p)
        file_type = "Word"
    elif ext in (".md", ".txt"):
        pages = extract_text_pages(p)
        file_type = "Markdown" if ext == ".md" else "Text"
    else:
        raise ValueError(f"Unsupported document format: {ext} (supported: .pdf, .docx, .md, .txt)")

    if not pages:
        raise ValueError("Document contains no extractable text.")

    norm_path = os.path.normcase(str(p))

    with db_session() as conn:
        # Check if already imported
        existing = conn.execute("SELECT id FROM knowledge_documents WHERE file_path = ?", (norm_path,)).fetchone()
        if existing:
            # Delete old chunks
            conn.execute("DELETE FROM knowledge_documents WHERE id = ?", (existing["id"],))

        cursor = conn.execute("""
            INSERT INTO knowledge_documents (file_path, title, subject, file_type, page_count, chunk_count)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (norm_path, title, subject.strip(), file_type, len(pages), len(pages)))
        doc_id = cursor.lastrowid

        # Insert chunks and FTS entries
        for page_num, text_chunk in pages:
            cur_chunk = conn.execute("""
                INSERT INTO knowledge_chunks (doc_id, page_number, content, tags)
                VALUES (?, ?, ?, ?)
            """, (doc_id, page_num, text_chunk, subject))
            chunk_id = cur_chunk.lastrowid

            conn.execute("""
                INSERT INTO knowledge_fts (doc_id, chunk_id, page, title, subject, content)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (doc_id, chunk_id, page_num, title, subject, text_chunk))

    log_activity("Imported Study Doc", f"{title} ({len(pages)} pages) -> {subject}")
    bus.publish("document_imported", {"doc_id": doc_id, "title": title, "subject": subject})
    return doc_id


def get_documents() -> list[dict[str, Any]]:
    """Return all imported study documents."""
    with db_session() as conn:
        rows = conn.execute("""
            SELECT id, file_path, title, subject, file_type, page_count, chunk_count, created_at
            FROM knowledge_documents
            ORDER BY id DESC
        """).fetchall()
        return [dict(row) for row in rows]


def delete_document(doc_id: int) -> None:
    """Delete a knowledge document and its associated chunks/indexes."""
    with db_session() as conn:
        doc = conn.execute("SELECT title FROM knowledge_documents WHERE id = ?", (doc_id,)).fetchone()
        conn.execute("DELETE FROM knowledge_documents WHERE id = ?", (doc_id,))
        conn.execute("DELETE FROM knowledge_fts WHERE doc_id = ?", (doc_id,))

    if doc:
        log_activity("Deleted Study Doc", doc["title"])
        bus.publish("document_deleted", {"doc_id": doc_id})
