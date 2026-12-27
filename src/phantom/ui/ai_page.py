from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from phantom.modules.ai.provider import check_ollama_status, stream_ai_chat
from phantom.modules.knowledge.importer import get_documents
from phantom.modules.projects.manager import get_projects


class OllamaStatusWorker(QThread):
    """Background check for local Ollama availability so UI never stalls."""

    status_ready = Signal(bool, list)

    def __init__(self, force_refresh: bool = False) -> None:
        super().__init__()
        self.force_refresh = force_refresh

    def run(self) -> None:
        online, models = check_ollama_status(force_refresh=self.force_refresh)
        self.status_ready.emit(online, models)


class AIChatWorker(QThread):
    """Background thread for streaming AI responses token-by-token."""

    chunk_received = Signal(str)
    stream_finished = Signal()

    def __init__(
        self,
        messages: list[dict[str, str]],
        model_name: str | None,
        attach_project: bool,
        attach_system: bool,
        attach_knowledge: bool,
        project_id: int | None = None,
        doc_id: int | None = None,
    ) -> None:
        super().__init__()
        self.messages = messages
        self.model_name = model_name
        self.attach_project = attach_project
        self.attach_system = attach_system
        self.attach_knowledge = attach_knowledge
        self.project_id = project_id
        self.doc_id = doc_id

    def run(self) -> None:
        try:
            for token in stream_ai_chat(
                messages=self.messages,
                model_name=self.model_name,
                attach_project=self.attach_project,
                attach_system=self.attach_system,
                attach_knowledge=self.attach_knowledge,
                project_id=self.project_id,
                doc_id=self.doc_id,
            ):
                self.chunk_received.emit(token)
        finally:
            self.stream_finished.emit()


class AIPage(QWidget):
    """Phantom AI assistant with async Ollama checks and project/document focus."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._messages: list[dict[str, str]] = []
        self._worker: AIChatWorker | None = None
        self._status_worker: OllamaStatusWorker | None = None
        self._current_assistant_item: QListWidgetItem | None = None
        self._current_assistant_label: QLabel | None = None
        self._current_assistant_text: str = ""
        self._build_ui()
        self.refresh_focus_lists()
        self.check_status(force_refresh=False)

    def _build_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(14)

        # Header
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Phantom AI Cockpit")
        title.setObjectName("headerTitle")
        subtitle = QLabel("Fast local assistant for your projects, servers, and stored documents")
        subtitle.setObjectName("headerSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()

        self.status_pill = QLabel("Checking Ollama...")
        self.status_pill.setObjectName("pill")
        header.addWidget(self.status_pill)

        header.addWidget(QLabel("Model:"))
        self.model_combo = QComboBox()
        self.model_combo.setMinimumWidth(160)
        self.model_combo.addItem("Built-in Diagnostic Engine", "offline")
        header.addWidget(self.model_combo)

        btn_refresh_status = QPushButton("Check Connection")
        btn_refresh_status.clicked.connect(lambda: self.check_status(force_refresh=True))
        header.addWidget(btn_refresh_status)
        main_layout.addLayout(header)

        # Context Toggles & Focus Card
        ctx_card = QFrame()
        ctx_card.setObjectName("card")
        ctx_outer = QVBoxLayout(ctx_card)
        ctx_outer.setContentsMargins(12, 10, 12, 10)
        ctx_outer.setSpacing(8)

        cc_row = QHBoxLayout()
        cc_row.addWidget(QLabel("Context:"))
        self.chk_proj = QCheckBox("Coding Projects")
        self.chk_proj.setChecked(True)
        self.chk_sys = QCheckBox("System & Ports")
        self.chk_sys.setChecked(True)
        self.chk_kno = QCheckBox("Stored Documents")
        self.chk_kno.setChecked(True)

        for chk in (self.chk_proj, self.chk_sys, self.chk_kno):
            cc_row.addWidget(chk)
        cc_row.addStretch()

        btn_clear = QPushButton("Clear Chat")
        btn_clear.clicked.connect(self._clear_chat)
        cc_row.addWidget(btn_clear)
        ctx_outer.addLayout(cc_row)

        focus_row = QHBoxLayout()
        focus_row.setSpacing(10)
        focus_row.addWidget(QLabel("Project Focus:"))
        self.project_combo = QComboBox()
        self.project_combo.setMinimumWidth(180)
        focus_row.addWidget(self.project_combo, 1)

        focus_row.addWidget(QLabel("Document Focus:"))
        self.doc_combo = QComboBox()
        self.doc_combo.setMinimumWidth(180)
        focus_row.addWidget(self.doc_combo, 1)

        ctx_outer.addLayout(focus_row)
        main_layout.addWidget(ctx_card)

        # Chat Stream Area
        self.chat_list = QListWidget()
        self.chat_list.setStyleSheet("background-color: #11141c; font-size: 13px;")
        main_layout.addWidget(self.chat_list, 1)

        # Quick Suggestion Chips
        chips_layout = QHBoxLayout()
        chips_layout.setSpacing(6)
        chips = [
            "Summarize focused project",
            "Summarize focused document",
            "Inspect system load & dev ports",
            "Diagnose port conflict errors",
        ]
        for chip in chips:
            btn_chip = QPushButton(chip)
            btn_chip.setStyleSheet("background-color: #171b26; font-size: 11px; padding: 4px 10px; border-radius: 12px;")
            btn_chip.clicked.connect(lambda checked=False, t=chip: self._send_prompt(t))
            chips_layout.addWidget(btn_chip)
        chips_layout.addStretch()
        main_layout.addLayout(chips_layout)

        # Input Row
        input_row = QHBoxLayout()
        self.prompt_input = QLineEdit()
        self.prompt_input.setPlaceholderText("Ask about a project, recent commits, server error, or stored document...")
        self.prompt_input.setStyleSheet("font-size: 13px; padding: 10px;")
        self.prompt_input.returnPressed.connect(self._on_send_clicked)

        self.btn_send = QPushButton("Send")
        self.btn_send.setObjectName("primary")
        self.btn_send.clicked.connect(self._on_send_clicked)

        input_row.addWidget(self.prompt_input, 1)
        input_row.addWidget(self.btn_send)
        main_layout.addLayout(input_row)

        self._append_message(
            "assistant",
            "Hello! I am Phantom AI. Pick a Project or Document above for focused answers, or ask about system health and ports.",
        )

    def refresh_focus_lists(self) -> None:
        """Reload registered projects and stored documents into focus dropdowns."""
        cur_proj = self.project_combo.currentData()
        self.project_combo.clear()
        self.project_combo.addItem("All Projects (overview)", None)
        for p in get_projects():
            self.project_combo.addItem(p["name"], p["id"])
        if cur_proj is not None:
            idx = self.project_combo.findData(cur_proj)
            if idx >= 0:
                self.project_combo.setCurrentIndex(idx)

        cur_doc = self.doc_combo.currentData()
        self.doc_combo.clear()
        self.doc_combo.addItem("All Documents (search)", None)
        for d in get_documents():
            label = f"{d['title']} ({d.get('subject', 'General')})"
            self.doc_combo.addItem(label, d["id"])
        if cur_doc is not None:
            idx = self.doc_combo.findData(cur_doc)
            if idx >= 0:
                self.doc_combo.setCurrentIndex(idx)

    def check_status(self, force_refresh: bool = False) -> None:
        """Check local Ollama availability asynchronously without blocking the UI thread."""
        self.refresh_focus_lists()
        if self._status_worker and self._status_worker.isRunning():
            return

        self._status_worker = OllamaStatusWorker(force_refresh=force_refresh)
        self._status_worker.status_ready.connect(self._on_status_ready)
        self._status_worker.start()

    def _on_status_ready(self, online: bool, models: list[str]) -> None:
        self.model_combo.clear()
        if online:
            self.status_pill.setText("● Ollama Online")
            self.status_pill.setObjectName("pillSuccess")
            for m in models:
                self.model_combo.addItem(m, m)
            if not models:
                self.model_combo.addItem("llama3.2:3b", "llama3.2:3b")
        else:
            self.status_pill.setText("● Offline Diagnostic Mode")
            self.status_pill.setObjectName("pill")
            self.model_combo.addItem("Built-in Diagnostic Engine", "offline")

        self.status_pill.style().unpolish(self.status_pill)
        self.status_pill.style().polish(self.status_pill)

    def ask_prompt(self, prompt: str, project_id: int | None = None, doc_id: int | None = None) -> None:
        """Public helper allowing other pages to send a focused prompt to Phantom AI."""
        self.refresh_focus_lists()
        if project_id is not None:
            idx = self.project_combo.findData(project_id)
            if idx >= 0:
                self.project_combo.setCurrentIndex(idx)
            self.chk_proj.setChecked(True)
        if doc_id is not None:
            idx = self.doc_combo.findData(doc_id)
            if idx >= 0:
                self.doc_combo.setCurrentIndex(idx)
            self.chk_kno.setChecked(True)
        self._send_prompt(prompt)

    def _format_message_html(self, role: str, content: str) -> str:
        prefix = "👤 USER:" if role == "user" else "🤖 PHANTOM AI:"
        color = "#a78bfa" if role == "assistant" else "#38bdf8"
        return f"<b style='color:{color};'>{prefix}</b><br><div style='line-height:1.4;'>{content.replace(chr(10), '<br>')}</div>"

    def _append_message(self, role: str, content: str) -> tuple[QListWidgetItem, QLabel]:
        lbl = QLabel(self._format_message_html(role, content))
        lbl.setTextFormat(Qt.TextFormat.RichText)
        lbl.setWordWrap(True)
        lbl.setContentsMargins(10, 10, 10, 10)

        item = QListWidgetItem()
        item.setSizeHint(lbl.sizeHint())
        self.chat_list.addItem(item)
        self.chat_list.setItemWidget(item, lbl)
        self.chat_list.scrollToBottom()
        return item, lbl

    def _on_send_clicked(self) -> None:
        text = self.prompt_input.text().strip()
        if text:
            self._send_prompt(text)

    def _send_prompt(self, prompt: str) -> None:
        if self._worker and self._worker.isRunning():
            return

        self.prompt_input.clear()
        self._append_message("user", prompt)
        self._messages.append({"role": "user", "content": prompt})

        self.btn_send.setEnabled(False)
        self._current_assistant_text = ""
        self._current_assistant_item, self._current_assistant_label = self._append_message("assistant", "...")

        selected_model = self.model_combo.currentData()
        self._worker = AIChatWorker(
            messages=list(self._messages),
            model_name=selected_model if selected_model != "offline" else None,
            attach_project=self.chk_proj.isChecked(),
            attach_system=self.chk_sys.isChecked(),
            attach_knowledge=self.chk_kno.isChecked(),
            project_id=self.project_combo.currentData(),
            doc_id=self.doc_combo.currentData(),
        )
        self._worker.chunk_received.connect(self._on_token_received)
        self._worker.stream_finished.connect(self._on_stream_finished)
        self._worker.start()

    def _on_token_received(self, token: str) -> None:
        self._current_assistant_text += token
        if self._current_assistant_item and self._current_assistant_label:
            # Update label in-place to avoid allocating a new widget per streamed token
            self._current_assistant_label.setText(self._format_message_html("assistant", self._current_assistant_text))
            self._current_assistant_item.setSizeHint(self._current_assistant_label.sizeHint())
            self.chat_list.scrollToBottom()

    def _on_stream_finished(self) -> None:
        self.btn_send.setEnabled(True)
        if self._current_assistant_text:
            self._messages.append({"role": "assistant", "content": self._current_assistant_text})

    def _clear_chat(self) -> None:
        self._messages.clear()
        self.chat_list.clear()
        self._append_message("assistant", "Chat history cleared. How can I help you?")
