from collections import deque
from pathlib import Path
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPaintEvent,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from phantom.core.database import log_activity


class BlackboardOverlay(QWidget):
    """Fullscreen screen annotator and chalkboard with transparent screen overlay, undo/redo, and toolbar."""

    COLORS = {
        "Red": QColor("#ef4444"),
        "Yellow": QColor("#eab308"),
        "Green": QColor("#22c55e"),
        "Blue": QColor("#3b82f6"),
        "Cyan": QColor("#06b6d4"),
        "Magenta": QColor("#d946ef"),
        "White": QColor("#f8fafc"),
        "Orange": QColor("#f97316"),
    }

    BRUSH_SIZES = [2, 4, 6, 8, 12, 16, 20, 24, 32]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Phantom Screen Annotator & Blackboard")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._bg_mode = "blackboard"  # "blackboard", "whiteboard", "transparent", "freeze"
        self._freeze_image: QImage | None = None

        self._image: QImage | None = None
        self._last_point = QPoint()
        self._is_drawing = False

        self._current_color_name = "Red"
        self._current_color = self.COLORS["Red"]
        self._current_brush_size = 6
        self._is_erasing = False

        # Undo / Redo image stacks (stores transparent stroke layers)
        self._undo_stack: deque[QImage] = deque(maxlen=30)
        self._redo_stack: deque[QImage] = deque(maxlen=30)

        self._build_toolbar()

    def _init_canvas(self) -> None:
        """Initialize transparent drawing stroke image buffer."""
        if self._image is None or self._image.size() != self.size():
            self._image = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
            self._image.fill(Qt.GlobalColor.transparent)
            self._save_undo_state()

    def _save_undo_state(self) -> None:
        """Push a snapshot of the current drawing strokes to the undo stack."""
        if self._image:
            self._undo_stack.append(self._image.copy())
            self._redo_stack.clear()

    def _build_toolbar(self) -> None:
        """Build floating aesthetic dark toolbar on top right."""
        toolbar_frame = QFrame(self)
        toolbar_frame.setStyleSheet("""
            QFrame {
                background-color: rgba(18, 18, 24, 235);
                border: 1px solid #334155;
                border-radius: 10px;
                padding: 6px;
            }
            QLabel {
                color: #94a3b8;
                font-size: 11px;
                font-weight: 700;
            }
            QComboBox {
                background-color: #0f172a;
                color: #f1f5f9;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QPushButton {
                background-color: #1e293b;
                color: #f8fafc;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 5px 10px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #334155;
            }
            QPushButton#btnHighlight {
                background-color: #6d28d9;
                border-color: #7c3aed;
            }
            QPushButton#btnHighlight:hover {
                background-color: #7c3aed;
            }
            QPushButton#btnDanger {
                background-color: #7f1d1d;
                border-color: #991b1b;
            }
            QPushButton#btnDanger:hover {
                background-color: #991b1b;
            }
        """)

        layout = QHBoxLayout(toolbar_frame)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(6)

        # Title
        title_lbl = QLabel("🎨 ANNOTATOR")
        title_lbl.setStyleSheet("color: #a78bfa; font-weight: 800; font-size: 11px; margin-right: 2px;")
        layout.addWidget(title_lbl)

        # Quick Screen / Board Toggle
        self.btn_screen_toggle = QPushButton("👁️ Screen Mode (T)")
        self.btn_screen_toggle.setObjectName("btnHighlight")
        self.btn_screen_toggle.setToolTip("Toggle transparent screen drawing mode (Hot-key: T)")
        self.btn_screen_toggle.clicked.connect(self.toggle_screen_mode)
        layout.addWidget(self.btn_screen_toggle)

        # Background mode dropdown
        self.bg_combo = QComboBox()
        self.bg_combo.addItems([
            "⬛ Chalkboard",
            "⬜ Whiteboard",
            "👁️ Transparent Screen",
            "📸 Freeze Screen",
        ])
        self.bg_combo.currentIndexChanged.connect(self._on_bg_combo_changed)
        layout.addWidget(self.bg_combo)

        # Tool selector (Draw / Erase)
        self.tool_combo = QComboBox()
        self.tool_combo.addItems(["🖌️ Draw", "🧹 Erase"])
        self.tool_combo.currentIndexChanged.connect(self._on_tool_changed)
        layout.addWidget(self.tool_combo)

        # Color selector
        self.color_combo = QComboBox()
        self.color_combo.addItems(list(self.COLORS.keys()))
        self.color_combo.currentTextChanged.connect(self._on_color_changed)
        layout.addWidget(self.color_combo)

        # Size selector
        self.size_combo = QComboBox()
        for sz in self.BRUSH_SIZES:
            self.size_combo.addItem(f"{sz} px", sz)
        self.size_combo.setCurrentIndex(2)  # 6 px
        self.size_combo.currentIndexChanged.connect(self._on_size_changed)
        layout.addWidget(self.size_combo)

        # Undo / Redo
        btn_undo = QPushButton("↶ Undo")
        btn_undo.setToolTip("Undo last stroke (Ctrl+Z)")
        btn_undo.clicked.connect(self.undo)
        layout.addWidget(btn_undo)

        btn_redo = QPushButton("↷ Redo")
        btn_redo.setToolTip("Redo stroke (Ctrl+Y)")
        btn_redo.clicked.connect(self.redo)
        layout.addWidget(btn_redo)

        # Clear
        btn_clear = QPushButton("Clear")
        btn_clear.setToolTip("Clear all strokes (C)")
        btn_clear.clicked.connect(self.clear_canvas)
        layout.addWidget(btn_clear)

        # Save snapshot
        btn_save = QPushButton("Save PNG")
        btn_save.clicked.connect(self.save_snapshot)
        layout.addWidget(btn_save)

        # Close
        btn_exit = QPushButton("Exit (Esc)")
        btn_exit.setObjectName("btnDanger")
        btn_exit.clicked.connect(self.close)
        layout.addWidget(btn_exit)

        self.toolbar = toolbar_frame

    def toggle_screen_mode(self) -> None:
        """Toggle between opaque chalkboard and transparent screen annotation mode."""
        if self._bg_mode in ("blackboard", "whiteboard"):
            self.set_background_mode("transparent")
        else:
            self.set_background_mode("blackboard")

    def set_background_mode(self, mode: str) -> None:
        """Switch canvas background mode while preserving all drawing strokes."""
        self._bg_mode = mode

        # Update button text & combo index
        if mode == "transparent":
            self.btn_screen_toggle.setText("⬛ Chalkboard (T)")
            self.bg_combo.blockSignals(True)
            self.bg_combo.setCurrentIndex(2)
            self.bg_combo.blockSignals(False)
        elif mode == "freeze":
            self._capture_screen()
            self.btn_screen_toggle.setText("⬛ Chalkboard (T)")
            self.bg_combo.blockSignals(True)
            self.bg_combo.setCurrentIndex(3)
            self.bg_combo.blockSignals(False)
        elif mode == "whiteboard":
            self.btn_screen_toggle.setText("👁️ Screen Mode (T)")
            self.bg_combo.blockSignals(True)
            self.bg_combo.setCurrentIndex(1)
            self.bg_combo.blockSignals(False)
        else:  # blackboard
            self.btn_screen_toggle.setText("👁️ Screen Mode (T)")
            self.bg_combo.blockSignals(True)
            self.bg_combo.setCurrentIndex(0)
            self.bg_combo.blockSignals(False)

        self.update()

    def _on_bg_combo_changed(self, idx: int) -> None:
        modes = ["blackboard", "whiteboard", "transparent", "freeze"]
        if 0 <= idx < len(modes):
            self.set_background_mode(modes[idx])

    def _capture_screen(self) -> None:
        """Capture screenshot of the desktop beneath for freeze mode."""
        screen = QGuiApplication.primaryScreen()
        if screen:
            self._freeze_image = screen.grabWindow(0).toImage()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._init_canvas()
        if hasattr(self, "toolbar"):
            tb_size = self.toolbar.sizeHint()
            self.toolbar.setGeometry(self.width() - tb_size.width() - 24, 20, tb_size.width(), tb_size.height())

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # 1. Background layer
        if self._bg_mode == "blackboard":
            painter.fillRect(self.rect(), QColor("#0a0a0c"))
        elif self._bg_mode == "whiteboard":
            painter.fillRect(self.rect(), QColor("#f8fafc"))
        elif self._bg_mode == "freeze" and self._freeze_image:
            painter.drawImage(0, 0, self._freeze_image)
        elif self._bg_mode == "transparent":
            # 1/255 alpha fill ensures Windows captures mouse events across the whole screen,
            # while remaining 100% transparent to the eye
            painter.fillRect(self.rect(), QColor(0, 0, 0, 1))

        # 2. Drawings / strokes layer
        if self._image:
            painter.drawImage(0, 0, self._image)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._save_undo_state()
            self._last_point = event.pos()
            self._is_drawing = True
            self._draw_to_point(event.pos())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if (event.buttons() & Qt.MouseButton.LeftButton) and self._is_drawing:
            self._draw_to_point(event.pos())

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._is_drawing:
            self._is_drawing = False

    def _draw_to_point(self, end_point: QPoint) -> None:
        if not self._image:
            return

        painter = QPainter(self._image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        size = self._current_brush_size * 2 if self._is_erasing else self._current_brush_size

        if self._is_erasing:
            # Erase strokes back to transparent
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            pen = QPen(
                Qt.GlobalColor.transparent,
                size,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        else:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            pen = QPen(
                self._current_color,
                size,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )

        painter.setPen(pen)
        painter.drawLine(self._last_point, end_point)
        self._last_point = end_point
        painter.end()

        self.update()

    def undo(self) -> None:
        """Revert the last stroke."""
        if self._undo_stack and self._image:
            self._redo_stack.append(self._image.copy())
            self._image = self._undo_stack.pop()
            self.update()

    def redo(self) -> None:
        """Reapply an undone stroke."""
        if self._redo_stack and self._image:
            self._undo_stack.append(self._image.copy())
            self._image = self._redo_stack.pop()
            self.update()

    def clear_canvas(self) -> None:
        """Clear all strokes back to transparent."""
        if self._image:
            self._save_undo_state()
            self._image.fill(Qt.GlobalColor.transparent)
            self.update()

    def save_snapshot(self) -> None:
        """Composite background and annotations and save to PNG image."""
        if not self._image:
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Annotated Screen Sketch",
            str(Path.home() / "Pictures" / "screen_annotation.png"),
            "PNG Images (*.png);;All Files (*)",
        )
        if file_path:
            # Composite background and drawing into final image
            composite = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
            cp = QPainter(composite)
            cp.setRenderHint(QPainter.RenderHint.Antialiasing, True)

            if self._bg_mode == "blackboard":
                cp.fillRect(self.rect(), QColor("#0a0a0c"))
            elif self._bg_mode == "whiteboard":
                cp.fillRect(self.rect(), QColor("#f8fafc"))
            elif self._bg_mode == "freeze" and self._freeze_image:
                cp.drawImage(0, 0, self._freeze_image)
            elif self._bg_mode == "transparent":
                screen = QGuiApplication.primaryScreen()
                if screen:
                    cp.drawImage(0, 0, screen.grabWindow(0).toImage())
                else:
                    cp.fillRect(self.rect(), QColor("#0a0a0c"))

            if self._image:
                cp.drawImage(0, 0, self._image)
            cp.end()

            composite.save(file_path, "PNG")
            log_activity("Saved Screen Annotation", file_path)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)

        if key == Qt.Key.Key_Escape:
            self.close()
        elif key == Qt.Key.Key_T and not ctrl:
            self.toggle_screen_mode()
        elif key == Qt.Key.Key_F and not ctrl:
            self.set_background_mode("freeze")
        elif key == Qt.Key.Key_Z and ctrl:
            self.undo()
        elif key == Qt.Key.Key_Y and ctrl:
            self.redo()
        elif key == Qt.Key.Key_C and not ctrl:
            self.clear_canvas()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        """Close blackboard overlay and reset singleton without terminating Phantom."""
        global _active_blackboard
        _active_blackboard = None
        event.accept()

    def _on_tool_changed(self, idx: int) -> None:
        self._is_erasing = (idx == 1)
        self.color_combo.setEnabled(not self._is_erasing)

    def _on_color_changed(self, name: str) -> None:
        self._current_color_name = name
        self._current_color = self.COLORS.get(name, self.COLORS["Red"])

    def _on_size_changed(self, idx: int) -> None:
        self._current_brush_size = self.size_combo.currentData()


_active_blackboard: BlackboardOverlay | None = None


def open_blackboard(mode: str = "blackboard") -> BlackboardOverlay:
    """Show the blackboard screen annotator in fullscreen."""
    global _active_blackboard
    if _active_blackboard is not None and _active_blackboard.isVisible():
        _active_blackboard.set_background_mode(mode)
        _active_blackboard.activateWindow()
        return _active_blackboard

    bb = BlackboardOverlay()
    bb.set_background_mode(mode)
    bb.showFullScreen()
    _active_blackboard = bb
    log_activity("Opened Blackboard", f"Mode: {mode}")
    return bb
