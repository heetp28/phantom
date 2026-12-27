from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from phantom.modules.knowledge.importer import (
    delete_document,
    get_documents,
    import_document,
)
from phantom.modules.knowledge.retrieval import (
    generate_flashcards,
    generate_quiz,
    generate_study_summary,
    get_document_chunks,
)


class KnowledgePage(QWidget):
    """College Knowledge Base, study note parser, and flashcard generator."""

    def __init__(
        self,
        ai_callback: Callable[..., None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._selected_doc_id: int | None = None
        self._deck_cards: list[dict[str, Any]] = []
        self._deck_idx: int = 0
        self._deck_flipped: bool = False
        self._mastered: set[int] = set()
        self.ai_callback = ai_callback

        self._build_ui()
        self.refresh_documents()

    def _build_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(14)

        # Header
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Document Summary & Stored Documents")
        title.setObjectName("headerTitle")
        subtitle = QLabel("Import PDFs, slides, and notes. Extract text and auto-generate summaries and flashcards.")
        subtitle.setObjectName("headerSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()

        btn_import = QPushButton("+ Import Document")
        btn_import.setObjectName("primary")
        btn_import.clicked.connect(self._import_document_dialog)

        btn_refresh = QPushButton("Refresh Library")
        btn_refresh.clicked.connect(self.refresh_documents)

        header.addWidget(btn_import)
        header.addWidget(btn_refresh)
        main_layout.addLayout(header)

        # Splitter: Documents Library (Left) vs Study Assistant Tabs (Right)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(8)

        # Left: Library Table
        lib_box = QFrame()
        lib_box.setObjectName("card")
        lib_layout = QVBoxLayout(lib_box)
        lib_layout.setContentsMargins(12, 12, 12, 12)

        lib_header = QLabel("Document Catalog")
        lib_header.setStyleSheet("font-size: 14px; font-weight: 700; color: #f1f5f9;")
        lib_layout.addWidget(lib_header)

        self.docs_table = QTableWidget()
        self.docs_table.setColumnCount(5)
        self.docs_table.setHorizontalHeaderLabels(["Title", "Subject", "Format", "Pages", "Chunks"])
        self.docs_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.docs_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.docs_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.docs_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.docs_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.docs_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.docs_table.itemSelectionChanged.connect(self._on_document_selected)
        lib_layout.addWidget(self.docs_table)

        btn_del = QPushButton("Delete Document")
        btn_del.setObjectName("danger")
        btn_del.clicked.connect(self._delete_selected_doc)
        lib_layout.addWidget(btn_del)
        splitter.addWidget(lib_box)

        # Right: Study Assistant Tabs
        right_box = QFrame()
        right_box.setObjectName("card")
        rb_layout = QVBoxLayout(right_box)
        rb_layout.setContentsMargins(12, 12, 12, 12)

        self.doc_title_lbl = QLabel("Study Tools: (Select a document)")
        self.doc_title_lbl.setStyleSheet("font-size: 14px; font-weight: 800; color: #a78bfa;")
        rb_layout.addWidget(self.doc_title_lbl)

        self.tabs = QTabWidget()

        # Tab 1: Revision Summary
        tab_summary = QWidget()
        ts_layout = QVBoxLayout(tab_summary)
        self.summary_text = QTextEdit()
        self.summary_text.setReadOnly(True)
        ts_layout.addWidget(self.summary_text)
        btn_ai_sum = QPushButton("🤖 Summarize with Phantom AI")
        btn_ai_sum.setObjectName("primary")
        btn_ai_sum.clicked.connect(self._ask_ai_summary)
        ts_layout.addWidget(btn_ai_sum)
        self.tabs.addTab(tab_summary, "📖 Revision Summary")

        # Tab 2: Interactive Flashcards Deck
        tab_cards = QWidget()
        tc_layout = QVBoxLayout(tab_cards)

        self.deck_card = QFrame()
        self.deck_card.setObjectName("card")
        self.deck_card.setStyleSheet("background-color: #1a1e2b; border: 2px solid #2d3548; border-radius: 12px; padding: 14px;")
        dc_layout = QVBoxLayout(self.deck_card)

        self.deck_progress = QLabel("Card 0 of 0")
        self.deck_progress.setStyleSheet("color: #818cf8; font-weight: bold; font-size: 11px;")
        dc_layout.addWidget(self.deck_progress)

        self.deck_side_lbl = QLabel("FRONT (QUESTION)")
        self.deck_side_lbl.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: 700;")
        dc_layout.addWidget(self.deck_side_lbl)

        self.deck_text = QLabel("Select a document to load study flashcards.")
        self.deck_text.setWordWrap(True)
        self.deck_text.setStyleSheet("font-size: 15px; font-weight: 600; color: #f8fafc; margin: 12px 0;")
        self.deck_text.setMinimumHeight(60)
        dc_layout.addWidget(self.deck_text)

        self.deck_citation = QLabel("")
        self.deck_citation.setStyleSheet("color: #64748b; font-size: 11px;")
        dc_layout.addWidget(self.deck_citation)

        deck_btns = QHBoxLayout()
        btn_deck_prev = QPushButton("◀ Prev")
        btn_deck_prev.clicked.connect(self._deck_prev)
        btn_deck_flip = QPushButton("🔄 Flip Card")
        btn_deck_flip.setObjectName("primary")
        btn_deck_flip.clicked.connect(self._deck_flip)
        btn_deck_know = QPushButton("✅ Mastered")
        btn_deck_know.setObjectName("success")
        btn_deck_know.clicked.connect(self._deck_mark_mastered)
        btn_deck_next = QPushButton("Next ▶")
        btn_deck_next.clicked.connect(self._deck_next)

        for b in (btn_deck_prev, btn_deck_flip, btn_deck_know, btn_deck_next):
            deck_btns.addWidget(b)
        dc_layout.addLayout(deck_btns)
        tc_layout.addWidget(self.deck_card)

        tc_layout.addWidget(QLabel("All Document Cards:"))
        self.flashcards_list = QListWidget()
        tc_layout.addWidget(self.flashcards_list, 1)
        self.tabs.addTab(tab_cards, "⚡ Flashcards Deck")

        # Tab 3: Self Quiz
        tab_quiz = QWidget()
        tq_layout = QVBoxLayout(tab_quiz)
        self.quiz_list = QListWidget()
        tq_layout.addWidget(self.quiz_list)
        self.tabs.addTab(tab_quiz, "📝 Quiz Questions")

        # Tab 4: Page Chunks
        tab_chunks = QWidget()
        tchk_layout = QVBoxLayout(tab_chunks)
        self.chunks_list = QListWidget()
        tchk_layout.addWidget(self.chunks_list)
        self.tabs.addTab(tab_chunks, "📄 Raw Text by Page")

        rb_layout.addWidget(self.tabs)
        splitter.addWidget(right_box)

        splitter.setSizes([450, 550])
        main_layout.addWidget(splitter, 1)

    def refresh_documents(self) -> None:
        """Load imported documents into catalog table."""
        docs = get_documents()
        self.docs_table.setRowCount(len(docs))

        for row_idx, d in enumerate(docs):
            title_item = QTableWidgetItem(d["title"])
            title_item.setData(Qt.ItemDataRole.UserRole, d["id"])
            subj_item = QTableWidgetItem(d["subject"])
            fmt_item = QTableWidgetItem(d["file_type"])
            pages_item = QTableWidgetItem(str(d["page_count"]))
            chunks_item = QTableWidgetItem(str(d["chunk_count"]))

            self.docs_table.setItem(row_idx, 0, title_item)
            self.docs_table.setItem(row_idx, 1, subj_item)
            self.docs_table.setItem(row_idx, 2, fmt_item)
            self.docs_table.setItem(row_idx, 3, pages_item)
            self.docs_table.setItem(row_idx, 4, chunks_item)

        if self.docs_table.rowCount() > 0 and self._selected_doc_id is None:
            self.docs_table.selectRow(0)

    def _on_document_selected(self) -> None:
        row = self.docs_table.currentRow()
        if row < 0:
            return

        item = self.docs_table.item(row, 0)
        if not item:
            return

        doc_id = item.data(Qt.ItemDataRole.UserRole)
        self._selected_doc_id = doc_id
        doc_title = item.text()
        self.doc_title_lbl.setText(f"Study Tools: {doc_title}")

        # 1. Load Summary
        sum_data = generate_study_summary(doc_id)
        self.summary_text.setText(sum_data["summary"])

        # 2. Load Flashcards
        cards = generate_flashcards(doc_id)
        self._deck_cards = cards
        self._deck_idx = 0
        self._deck_flipped = False
        self._mastered.clear()
        self._render_current_card()

        self.flashcards_list.clear()
        for c in cards:
            card_item = QListWidgetItem(
                f"FRONT: {c['front']}\n"
                f"BACK:  {c['back']}\n"
                f"[{c['citation']}]"
            )
            self.flashcards_list.addItem(card_item)

        # 3. Load Quiz
        quiz = generate_quiz(doc_id)
        self.quiz_list.clear()
        for q in quiz:
            q_item = QListWidgetItem(
                f"Q{q['question_num']}: {q['question']}\n"
                f"Answer: {q['expected_answer']}\n"
                f"[{q['citation']}]"
            )
            self.quiz_list.addItem(q_item)

        # 4. Load Chunks
        chunks = get_document_chunks(doc_id)
        self.chunks_list.clear()
        for chk in chunks:
            chk_item = QListWidgetItem(f"[Page {chk['page_number']}]\n{chk['content'][:300]}...")
            self.chunks_list.addItem(chk_item)

    def _import_document_dialog(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Study Material (PDF, Word, or Markdown)",
            str(Path.home()),
            "Study Files (*.pdf *.docx *.md *.txt);;All Files (*)",
        )
        if not file_path:
            return

        subject, ok = QInputDialog.getText(
            self,
            "Assign Subject",
            "Enter subject or course tag (e.g. CS101, Data Structures, Operating Systems):",
            text="General",
        )
        if not ok or not subject.strip():
            subject = "General"

        try:
            doc_id = import_document(file_path, subject=subject.strip())
            self.refresh_documents()
            QMessageBox.information(self, "Import Successful", "Document imported and indexed into study library!")
        except Exception as exc:
            QMessageBox.critical(self, "Import Error", str(exc))

    def _ask_ai_summary(self) -> None:
        if not self.ai_callback:
            return
        if self._selected_doc_id is None:
            QMessageBox.information(self, "Select Document", "Please select a document first.")
            return
        self.ai_callback(
            "Summarize this focused document with key definitions, takeaways, and page citations.",
            doc_id=self._selected_doc_id,
        )

    def _delete_selected_doc(self) -> None:
        if self._selected_doc_id is None:
            return

        reply = QMessageBox.question(self, "Delete Document", "Remove this document and all its indexed pages?")
        if reply == QMessageBox.StandardButton.Yes:
            delete_document(self._selected_doc_id)
            self._selected_doc_id = None
            self.refresh_documents()
            self.summary_text.clear()
            self.flashcards_list.clear()
            self.quiz_list.clear()
            self.chunks_list.clear()
            self._deck_cards.clear()
            self._render_current_card()

    def _render_current_card(self) -> None:
        if not self._deck_cards:
            self.deck_progress.setText("Card 0 of 0")
            self.deck_side_lbl.setText("NO CARDS")
            self.deck_text.setText("Select a document to load study flashcards.")
            self.deck_citation.setText("")
            return

        total = len(self._deck_cards)
        idx = self._deck_idx
        card = self._deck_cards[idx]
        mastered_count = len(self._mastered)

        self.deck_progress.setText(f"Card {idx + 1} of {total} · Mastered: {mastered_count}/{total}")

        if not self._deck_flipped:
            self.deck_side_lbl.setText("FRONT (CONCEPT / QUESTION)")
            self.deck_side_lbl.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: 700;")
            self.deck_text.setText(card["front"])
            self.deck_citation.setText(card.get("citation", ""))
        else:
            self.deck_side_lbl.setText("BACK (DEFINITION / ANSWER)")
            self.deck_side_lbl.setStyleSheet("color: #34d399; font-size: 11px; font-weight: 700;")
            self.deck_text.setText(card["back"])
            self.deck_citation.setText(f"Citation: {card.get('citation', '')}")

    def _deck_prev(self) -> None:
        if self._deck_cards:
            self._deck_idx = (self._deck_idx - 1) % len(self._deck_cards)
            self._deck_flipped = False
            self._render_current_card()

    def _deck_next(self) -> None:
        if self._deck_cards:
            self._deck_idx = (self._deck_idx + 1) % len(self._deck_cards)
            self._deck_flipped = False
            self._render_current_card()

    def _deck_flip(self) -> None:
        if self._deck_cards:
            self._deck_flipped = not self._deck_flipped
            self._render_current_card()

    def _deck_mark_mastered(self) -> None:
        if self._deck_cards:
            self._mastered.add(self._deck_idx)
            self._deck_next()
