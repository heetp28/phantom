from typing import Any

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
    ) -> None:
        super().__init__()
        self.messages = messages
        self.model_name = model_name
        self.attach_project = attach_project
        self.attach_system = attach_system
        self.attach_knowledge = attach_knowledge

    def run(self) -> None:
        try:
            for token in stream_ai_chat(
                messages=self.messages,
                model_name=self.model_name,
                attach_project=self.attach_project,
                attach_system=self.attach_system,
                attach_knowledge=self.attach_knowledge,
            ):
                self.chunk_received.emit(token)
        finally:
            self.stream_finished.emit()


class AIPage(QWidget):
    """Phantom AI developer cockpit assistant interface."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._messages: list[dict[str, str]] = []
        self._worker: AIChatWorker | None = None
        self._current_assistant_item: QListWidgetItem | None = None
        self._current_assistant_text: str = ""
        self._build_ui()
        self.check_status()

    def _build_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(14)

        # Header
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Phantom AI Cockpit")
        title.setObjectName("headerTitle")
        subtitle = QLabel("Contextual developer assistant powered by local LLMs with offline diagnostic fallback")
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
        self.model_combo.setMinimumWidth(140)
        header.addWidget(self.model_combo)

        btn_refresh_status = QPushButton("Check Connection")
        btn_refresh_status.clicked.connect(self.check_status)
        header.addWidget(btn_refresh_status)
        main_layout.addLayout(header)

        # Context Toggles Card
        ctx_card = QFrame()
        ctx_card.setObjectName("card")
        cc_layout = QHBoxLayout(ctx_card)
        cc_layout.setContentsMargins(12, 8, 12, 8)

        cc_layout.addWidget(QLabel("Context Injection:"))
        self.chk_proj = QCheckBox("Coding Projects")
        self.chk_proj.setChecked(True)
        self.chk_sys = QCheckBox("System Telemetry & Ports")
        self.chk_sys.setChecked(True)
        self.chk_kno = QCheckBox("College Knowledge Base")
        self.chk_kno.setChecked(True)

        for chk in (self.chk_proj, self.chk_sys, self.chk_kno):
            cc_layout.addWidget(chk)
        cc_layout.addStretch()

        btn_clear = QPushButton("Clear Chat")
        btn_clear.clicked.connect(self._clear_chat)
        cc_layout.addWidget(btn_clear)
        main_layout.addWidget(ctx_card)

        # Chat Stream Area
        self.chat_list = QListWidget()
        self.chat_list.setStyleSheet("background-color: #11141c; font-size: 13px;")
        main_layout.addWidget(self.chat_list, 1)

        # Quick Suggestion Chips
        chips_layout = QHBoxLayout()
        chips_layout.setSpacing(6)
        chips = [
            "What projects do I have?",
            "Inspect system load & dev ports",
            "Are any servers running?",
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
        self.prompt_input.setPlaceholderText("Ask Phantom AI about projects, open dev ports, system metrics, or paste an error...")
        self.prompt_input.setStyleSheet("font-size: 13px; padding: 10px;")
        self.prompt_input.returnPressed.connect(self._on_send_clicked)

        self.btn_send = QPushButton("Send")
        self.btn_send.setObjectName("primary")
        self.btn_send.clicked.connect(self._on_send_clicked)

        input_row.addWidget(self.prompt_input, 1)
        input_row.addWidget(self.btn_send)
        main_layout.addLayout(input_row)

        # Greeting message
        self._append_message("assistant", "Hello! I am Phantom AI. I have full context of your local projects, open ports, and system metrics. How can I assist you today?")

    def check_status(self) -> None:
        """Check if local Ollama daemon is active and update available models."""
        online, models = check_ollama_status()
        self.model_combo.clear()

        if online:
            self.status_pill.setText("● Ollama Online")
            self.status_pill.setObjectName("pillSuccess")
            for m in models:
                self.model_combo.addItem(m, m)
            if not models:
                self.model_combo.addItem("llama3", "llama3")
        else:
            self.status_pill.setText("● Offline Diagnostic Mode")
            self.status_pill.setObjectName("pill")
            self.model_combo.addItem("Built-in Diagnostic Engine", "offline")

        self.status_pill.style().unpolish(self.status_pill)
        self.status_pill.style().polish(self.status_pill)

    def _append_message(self, role: str, content: str) -> QListWidgetItem:
        prefix = "👤 USER:" if role == "user" else "🤖 PHANTOM AI:"
        color = "#a78bfa" if role == "assistant" else "#38bdf8"

        lbl = QLabel(f"<b style='color:{color};'>{prefix}</b><br><div style='line-height:1.4;'>{content.replace(chr(10), '<br>')}</div>")
        lbl.setTextFormat(Qt.TextFormat.RichText)
        lbl.setWordWrap(True)
        lbl.setContentsMargins(10, 10, 10, 10)

        item = QListWidgetItem()
        item.setSizeHint(lbl.sizeHint())
        self.chat_list.addItem(item)
        self.chat_list.setItemWidget(item, lbl)
        self.chat_list.scrollToBottom()
        return item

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
        self._current_assistant_item = self._append_message("assistant", "...")

        selected_model = self.model_combo.currentData()
        self._worker = AIChatWorker(
            messages=list(self._messages),
            model_name=selected_model if selected_model != "offline" else None,
            attach_project=self.chk_proj.isChecked(),
            attach_system=self.chk_sys.isChecked(),
            attach_knowledge=self.chk_kno.isChecked(),
        )
        self._worker.chunk_received.connect(self._on_token_received)
        self._worker.stream_finished.connect(self._on_stream_finished)
        self._worker.start()

    def _on_token_received(self, token: str) -> None:
        self._current_assistant_text += token
        if self._current_assistant_item:
            lbl = QLabel(
                f"<b style='color:#a78bfa;'>🤖 PHANTOM AI:</b><br>"
                f"<div style='line-height:1.4;'>{self._current_assistant_text.replace(chr(10), '<br>')}</div>"
            )
            lbl.setTextFormat(Qt.TextFormat.RichText)
            lbl.setWordWrap(True)
            lbl.setContentsMargins(10, 10, 10, 10)
            self._current_assistant_item.setSizeHint(lbl.sizeHint())
            self.chat_list.setItemWidget(self._current_assistant_item, lbl)
            self.chat_list.scrollToBottom()

    def _on_stream_finished(self) -> None:
        self.btn_send.setEnabled(True)
        if self._current_assistant_text:
            self._messages.append({"role": "assistant", "content": self._current_assistant_text})

    def _clear_chat(self) -> None:
        self._messages.clear()
        self.chat_list.clear()
        self._append_message("assistant", "Chat history cleared. How can I help you?")
