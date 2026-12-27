import os
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from phantom.modules.projects.launcher import open_folder
from phantom.modules.projects.manager import get_projects
from phantom.modules.search.indexer import index_all_projects
from phantom.modules.search.query import search_all


class IndexerWorker(QThread):
    """Background worker for FTS5 file indexing."""

    progress = Signal(int, str)
    finished_indexing = Signal(dict)

    def run(self) -> None:
        def _cb(count: int, filename: str) -> None:
            self.progress.emit(count, filename)

        res = index_all_projects(progress_cb=_cb)
        self.finished_indexing.emit(res)


class SearchPage(QWidget):
    """Universal FTS5 search interface for code, documents, and notes."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._current_category = "all"
        self._worker: IndexerWorker | None = None

        # Debounce timer for smooth typing
        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(220)
        self._debounce_timer.timeout.connect(self._run_search)

        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        # Header
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Universal Search")
        title.setObjectName("headerTitle")
        subtitle = QLabel("Full-text search across all codebases, documents, and study notes")
        subtitle.setObjectName("headerSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()

        self.btn_reindex = QPushButton("🔄 Re-index All Files")
        self.btn_reindex.clicked.connect(self._start_indexing)
        header.addWidget(self.btn_reindex)
        layout.addLayout(header)

        # Progress bar for indexing
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setTextVisible(True)
        layout.addWidget(self.progress_bar)

        # Search Controls Card
        search_card = QFrame()
        search_card.setObjectName("card")
        sc_layout = QVBoxLayout(search_card)
        sc_layout.setSpacing(10)

        # Main Input
        input_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search code, methods, classes, textbook chapters, or assignments...")
        self.search_input.setStyleSheet("font-size: 14px; padding: 10px;")
        self.search_input.textChanged.connect(self._on_search_query_changed)
        self.search_input.returnPressed.connect(self._run_search)

        btn_search = QPushButton("Search")
        btn_search.setObjectName("primary")
        btn_search.clicked.connect(self._run_search)

        input_row.addWidget(self.search_input, 1)
        input_row.addWidget(btn_search)
        sc_layout.addLayout(input_row)

        # Filters Row
        filters_row = QHBoxLayout()
        filters_row.setSpacing(8)

        # Category Buttons
        self.cat_btns: dict[str, QPushButton] = {}
        for cat_key, cat_label in (("all", "All Resources"), ("code", "Source Code"), ("docs", "Documents")):
            b = QPushButton(cat_label)
            b.setCheckable(True)
            if cat_key == "all":
                b.setChecked(True)
            b.clicked.connect(lambda checked=False, k=cat_key: self._set_category(k))
            filters_row.addWidget(b)
            self.cat_btns[cat_key] = b

        filters_row.addSpacing(16)
        filters_row.addWidget(QLabel("Project:"))
        self.project_filter = QComboBox()
        self.project_filter.addItem("All Projects", None)
        self.project_filter.currentIndexChanged.connect(self._run_search)
        filters_row.addWidget(self.project_filter)

        filters_row.addWidget(QLabel("Ext:"))
        self.ext_filter = QLineEdit()
        self.ext_filter.setPlaceholderText("e.g. py, ts, md")
        self.ext_filter.setMaximumWidth(90)
        self.ext_filter.textChanged.connect(self._run_search)
        filters_row.addWidget(self.ext_filter)

        filters_row.addStretch()
        sc_layout.addLayout(filters_row)
        layout.addWidget(search_card)

        # Results Counter
        self.results_info = QLabel("Type a query to search.")
        self.results_info.setStyleSheet("color: #64748b; font-size: 12px;")
        layout.addWidget(self.results_info)

        # Results List
        self.results_list = QListWidget()
        self.results_list.itemDoubleClicked.connect(self._open_result_item)
        layout.addWidget(self.results_list, 1)

        # Action Buttons
        act_row = QHBoxLayout()
        btn_open_file = QPushButton("Open File")
        btn_open_file.setObjectName("primary")
        btn_open_file.clicked.connect(self._open_selected_file)

        btn_open_folder = QPushButton("Open Containing Folder")
        btn_open_folder.clicked.connect(self._open_selected_folder)

        btn_copy_path = QPushButton("Copy Path")
        btn_copy_path.clicked.connect(self._copy_selected_path)

        act_row.addWidget(btn_open_file)
        act_row.addWidget(btn_open_folder)
        act_row.addWidget(btn_copy_path)
        act_row.addStretch()
        layout.addLayout(act_row)

        self.refresh_projects_dropdown()

    def refresh_projects_dropdown(self) -> None:
        """Populate project selector with all registered projects."""
        current = self.project_filter.currentData()
        self.project_filter.clear()
        self.project_filter.addItem("All Projects", None)

        projects = get_projects()
        for p in projects:
            self.project_filter.addItem(p["name"], p["name"])

        if current:
            idx = self.project_filter.findData(current)
            if idx >= 0:
                self.project_filter.setCurrentIndex(idx)

    def _set_category(self, cat_key: str) -> None:
        self._current_category = cat_key
        for k, b in self.cat_btns.items():
            b.setChecked(k == cat_key)
        self._run_search()

    def _on_search_query_changed(self, text: str) -> None:
        if len(text.strip()) >= 2:
            self._debounce_timer.start()
        elif not text.strip():
            self._debounce_timer.stop()
            self._run_search()

    def _run_search(self) -> None:
        query = self.search_input.text().strip()
        if not query:
            self.results_list.clear()
            self.results_info.setText("Type a query to search.")
            return

        proj = self.project_filter.currentData()
        ext = self.ext_filter.text().strip()

        start_t = time.perf_counter()
        results = search_all(
            query_text=query,
            project_filter=proj,
            extension_filter=ext if ext else None,
            category=self._current_category,
            limit=60,
        )
        elapsed_ms = (time.perf_counter() - start_t) * 1000

        self.results_list.clear()
        self.results_info.setText(f"Found {len(results)} matching entries in {elapsed_ms:.1f}ms for '{query}':")

        for r in results:
            clean_snippet = r['snippet'].replace('<mark>', '<span style="color:#f59e0b;font-weight:bold;">').replace('</mark>', '</span>')

            widget_text = f"<b>{r['title']}</b> <span style='color:#a78bfa;'>({r['subtitle']})</span><br>" \
                          f"<span style='color:#64748b;font-size:11px;'>{r['path']}</span><br>" \
                          f"<span style='color:#cbd5e1;'>{clean_snippet}</span>"

            lbl = QLabel(widget_text)
            lbl.setTextFormat(Qt.TextFormat.RichText)
            lbl.setWordWrap(True)
            lbl.setContentsMargins(8, 8, 8, 8)

            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, r["path"])
            item.setSizeHint(lbl.sizeHint())

            self.results_list.addItem(item)
            self.results_list.setItemWidget(item, lbl)

    def _copy_selected_path(self) -> None:
        path = self._get_selected_path()
        if path:
            clipboard = QGuiApplication.clipboard()
            clipboard.setText(path)
            QMessageBox.information(self, "Copied", f"Copied path to clipboard:\n{path}")

    def _get_selected_path(self) -> str | None:
        item = self.results_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _open_result_item(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self._open_file(path)

    def _open_selected_file(self) -> None:
        path = self._get_selected_path()
        if path:
            self._open_file(path)

    def _open_selected_folder(self) -> None:
        path = self._get_selected_path()
        if path:
            p = Path(path)
            parent = p.parent if p.is_file() else p
            open_folder(parent)

    def _open_file(self, file_path: str) -> None:
        p = Path(file_path)
        if not p.is_file():
            QMessageBox.warning(self, "Not Found", f"File no longer exists: {p}")
            return
        os.startfile(str(p))

    def _start_indexing(self) -> None:
        if self._worker and self._worker.isRunning():
            return

        self.btn_reindex.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)  # Indeterminate initially

        self._worker = IndexerWorker()
        self._worker.progress.connect(self._on_indexing_progress)
        self._worker.finished_indexing.connect(self._on_indexing_finished)
        self._worker.start()

    def _on_indexing_progress(self, count: int, current_file: str) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(min(count % 100, 100))
        self.progress_bar.setFormat(f"Indexed {count} files... ({current_file})")

    def _on_indexing_finished(self, summary: dict) -> None:
        self.btn_reindex.setEnabled(True)
        self.progress_bar.setVisible(False)
        QMessageBox.information(
            self,
            "Indexing Finished",
            f"Successfully indexed {summary.get('total_files', 0)} files into FTS5 index!",
        )
        self._run_search()


class SearchDialog(QWidget):
    """Floating Ctrl+K popup wrapper around SearchPage."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Dialog)
        self.setWindowTitle("Quick Search — Phantom (Ctrl+K)")
        self.resize(860, 600)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.page = SearchPage(self)
        layout.addWidget(self.page)

    def open_and_focus(self) -> None:
        self.page.refresh_projects_dropdown()
        self.show()
        self.raise_()
        self.activateWindow()
        self.page.search_input.setFocus()
        self.page.search_input.selectAll()
