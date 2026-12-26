import re
from typing import Any

from phantom.core.database import db_session


def get_document_chunks(doc_id: int) -> list[dict[str, Any]]:
    """Retrieve all chunks with page citations for a document."""
    with db_session() as conn:
        rows = conn.execute("""
            SELECT id, page_number, content, tags
            FROM knowledge_chunks
            WHERE doc_id = ?
            ORDER BY page_number ASC, id ASC
        """, (doc_id,)).fetchall()
        return [dict(row) for row in rows]

def search_knowledge_chunks(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Search knowledge base chunks using FTS5."""
    clean = query.strip().replace('"', '""')
    if not clean:
        return []
    with db_session() as conn:
        try:
            rows = conn.execute("""
                SELECT doc_id, chunk_id, page AS page_number, title, subject, content
                FROM knowledge_fts
                WHERE knowledge_fts MATCH ?
                LIMIT ?
            """, (f'"{clean}"', limit)).fetchall()
            return [dict(r) for r in rows]
        except Exception:
            return []


def generate_study_summary(doc_id: int) -> dict[str, Any]:
    """Generate structured revision notes, outline, and key takeaways from document content."""
    chunks = get_document_chunks(doc_id)
    if not chunks:
        return {"summary": "No content available in document.", "key_points": []}

    all_text = " ".join([c["content"] for c in chunks])

    # Extract key concepts based on headings, capitalized definitions, and sentences
    sentences = [s.strip() for s in re.split(r"[.!?\n]+", all_text) if len(s.strip().split()) >= 6]

    # Select representative sentences across the document
    step = max(1, len(sentences) // 8)
    key_points = [sentences[i] for i in range(0, min(len(sentences), 8 * step), step)][:8]

    overview = (
        f"Document Overview:\n"
        f"• Total Pages: {max((c['page_number'] for c in chunks), default=1)}\n"
        f"• Total Content Sections: {len(chunks)}\n"
        f"• Core Themes: {', '.join(set([c['tags'] for c in chunks if c['tags']])) or 'General'}\n\n"
        f"Key Concept Highlights:\n"
        + "\n".join([f"• {pt}" for pt in key_points])
    )

    return {
        "summary": overview,
        "key_points": key_points,
        "page_count": max((c['page_number'] for c in chunks), default=1),
    }


def generate_flashcards(doc_id: int) -> list[dict[str, str]]:
    """Generate concept revision flashcards (front: question/concept, back: definition/answer)."""
    chunks = get_document_chunks(doc_id)
    cards: list[dict[str, str]] = []

    for chunk in chunks:
        lines = [line.strip() for line in chunk["content"].split("\n") if line.strip()]
        for line in lines:
            # Check for patterns like "Term: Definition" or "Term - Definition" or "What is..."
            if ":" in line and 10 < len(line) < 200:
                parts = line.split(":", 1)
                if len(parts[0].split()) <= 6:
                    cards.append({
                        "front": f"What is {parts[0].strip()}?",
                        "back": parts[1].strip(),
                        "citation": f"Page {chunk['page_number']}",
                    })
            elif " is " in line and 15 < len(line) < 180:
                parts = line.split(" is ", 1)
                if 1 <= len(parts[0].split()) <= 4:
                    cards.append({
                        "front": f"Define '{parts[0].strip()}':",
                        "back": f"It is {parts[1].strip()}",
                        "citation": f"Page {chunk['page_number']}",
                    })

        if len(cards) >= 12:
            break

    # Fallback cards if no strict definition syntax found
    if not cards and chunks:
        for idx, chunk in enumerate(chunks[:5]):
            first_sentence = chunk["content"].split(".")[0]
            cards.append({
                "front": f"Key takeaway from Section {idx + 1} (Page {chunk['page_number']})",
                "back": first_sentence.strip() or chunk["content"][:150],
                "citation": f"Page {chunk['page_number']}",
            })

    return cards[:10]


def generate_quiz(doc_id: int) -> list[dict[str, Any]]:
    """Generate self-testing review questions based on document text."""
    cards = generate_flashcards(doc_id)
    quiz: list[dict[str, Any]] = []

    for idx, card in enumerate(cards[:6]):
        quiz.append({
            "question_num": idx + 1,
            "question": card["front"],
            "expected_answer": card["back"],
            "citation": card["citation"],
        })

    return quiz
