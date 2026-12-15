"""Minimal always-on-top dark floating captions overlay window."""

from __future__ import annotations

from PyQt6.QtCore import QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app import win32_utils
from app.i18n import tr
from app.models import CaptionEntry, CaptionStyleConfig
from app.ui.styles import FLOATING_STYLESHEET
from app.ui.widgets import FloatingCaptionRow


class FloatingCaptionsWindow(QWidget):
    """Resizable dark overlay window with optional always-on-top pinning."""

    always_on_top_toggled = pyqtSignal(bool)
    visibility_changed = pyqtSignal(bool)
    style_changed = pyqtSignal()

    def __init__(
        self,
        style: CaptionStyleConfig,
        ui_language: str = "en",
        pair_label: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("FloatingCaptionsRoot")
        self.setMinimumSize(420, 190)
        self.resize(780, 380)
        self.setStyleSheet(FLOATING_STYLESHEET)

        self._ui_lang = ui_language
        self._pair_label = pair_label
        self._always_on_top = bool(style.always_on_top)
        self._font_size = int(style.font_size)
        self._opacity = float(style.opacity)
        self._show_original = bool(style.show_original)
        self._show_source_badge = bool(style.show_source_badge)
        self._rows: list[FloatingCaptionRow] = []
        self._auto_scroll = True

        self._build_ui()
        self.apply_style(style)
        self.apply_ui_language(ui_language, pair_label)
        if style.floating_geometry:
            self._restore_geometry(style.floating_geometry)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        toolbar = QFrame()
        toolbar.setObjectName("FloatingToolbar")
        tb = QHBoxLayout(toolbar)
        tb.setContentsMargins(10, 7, 10, 7)
        tb.setSpacing(7)

        self._pair_pill = QLabel("")
        self._pair_pill.setStyleSheet(
            "background-color: #1f2937; color: #93c5fd; border: 1px solid #374151; "
            "border-radius: 6px; padding: 3px 10px; font-size: 13px; font-weight: 700;"
        )
        tb.addWidget(self._pair_pill)

        self._pin_btn = QPushButton()
        self._pin_btn.setObjectName("FloatToolBtn")
        self._pin_btn.setCheckable(True)
        self._pin_btn.setChecked(self._always_on_top)
        self._pin_btn.clicked.connect(self._on_pin_clicked)
        tb.addWidget(self._pin_btn)

        self._orig_btn = QPushButton()
        self._orig_btn.setObjectName("FloatToolBtn")
        self._orig_btn.setCheckable(True)
        self._orig_btn.setChecked(self._show_original)
        self._orig_btn.clicked.connect(self._on_orig_clicked)
        tb.addWidget(self._orig_btn)

        font_minus = QPushButton("A-")
        font_minus.setObjectName("FloatToolBtn")
        font_minus.setFixedWidth(36)
        font_minus.clicked.connect(lambda: self._adjust_font(-2))
        tb.addWidget(font_minus)

        font_plus = QPushButton("A+")
        font_plus.setObjectName("FloatToolBtn")
        font_plus.setFixedWidth(36)
        font_plus.clicked.connect(lambda: self._adjust_font(2))
        tb.addWidget(font_plus)

        tb.addStretch(1)

        self._status_dot = QLabel("●")
        self._status_dot.setStyleSheet("color: #6b7280; font-size: 16px;")
        tb.addWidget(self._status_dot)

        root.addWidget(toolbar)

        self._scroll = QScrollArea()
        self._scroll.setObjectName("FloatingScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.verticalScrollBar().valueChanged.connect(self._on_scroll_moved)

        self._container = QWidget()
        self._container.setObjectName("FloatingContainer")
        self._list_layout = QVBoxLayout(self._container)
        self._list_layout.setContentsMargins(8, 8, 8, 14)
        self._list_layout.setSpacing(4)

        self._empty_lbl = QLabel()
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_lbl.setWordWrap(True)
        self._empty_lbl.setStyleSheet("color: #9ca3af; font-size: 16px; padding: 32px;")
        self._list_layout.addWidget(self._empty_lbl)
        self._list_layout.addStretch(1)

        self._scroll.setWidget(self._container)
        root.addWidget(self._scroll, 1)

        self._jump_bar = QHBoxLayout()
        self._jump_bar.setContentsMargins(0, 0, 12, 8)
        self._jump_btn = QPushButton()
        self._jump_btn.setObjectName("JumpLatestBtn")
        self._jump_btn.setVisible(False)
        self._jump_btn.clicked.connect(self._scroll_to_bottom)
        self._jump_bar.addStretch(1)
        self._jump_bar.addWidget(self._jump_btn)
        root.addLayout(self._jump_bar)

    def apply_ui_language(self, ui_language: str, pair_label: str = "") -> None:
        self._ui_lang = ui_language
        if pair_label:
            self._pair_label = pair_label
        self.setWindowTitle(tr(ui_language, "floating_title"))
        self._pin_btn.setText(tr(ui_language, "floating_pin"))
        self._orig_btn.setText(tr(ui_language, "floating_orig"))
        self._empty_lbl.setText(tr(ui_language, "floating_empty"))
        self._jump_btn.setText(tr(ui_language, "jump_latest"))
        self._pair_pill.setText(self._pair_label)
        self._pair_pill.setVisible(bool(self._pair_label))

    def _on_pin_clicked(self, checked: bool) -> None:
        self.set_always_on_top(checked)
        self.always_on_top_toggled.emit(checked)

    def _on_orig_clicked(self, checked: bool) -> None:
        self._show_original = checked
        self._refresh_row_styles()
        self.style_changed.emit()

    def _adjust_font(self, delta: int) -> None:
        self._font_size = max(14, min(40, self._font_size + delta))
        self._refresh_row_styles()
        self.style_changed.emit()

    def _on_scroll_moved(self) -> None:
        bar = self._scroll.verticalScrollBar()
        at_bottom = bar.value() >= (bar.maximum() - 24)
        self._auto_scroll = at_bottom
        self._jump_btn.setVisible(not at_bottom and len(self._rows) > 0)

    def _scroll_to_bottom(self) -> None:
        bar = self._scroll.verticalScrollBar()
        bar.setValue(bar.maximum())
        self._auto_scroll = True
        self._jump_btn.setVisible(False)

    def _refresh_row_styles(self) -> None:
        for row in self._rows:
            row.update_style(self._font_size, self._show_original, self._show_source_badge)

    def apply_style(self, style: CaptionStyleConfig) -> None:
        self._font_size = int(style.font_size)
        self._opacity = float(style.opacity)
        self._show_original = bool(style.show_original)
        self._show_source_badge = bool(style.show_source_badge)
        self._orig_btn.blockSignals(True)
        self._orig_btn.setChecked(self._show_original)
        self._orig_btn.blockSignals(False)

        self.setWindowOpacity(self._opacity)
        self.set_always_on_top(style.always_on_top)
        self._refresh_row_styles()

    def export_style_into(self, style: CaptionStyleConfig) -> None:
        style.always_on_top = self._always_on_top
        style.font_size = self._font_size
        style.opacity = round(self._opacity, 2)
        style.show_original = self._show_original
        style.show_source_badge = self._show_source_badge
        g = self.geometry()
        style.floating_geometry = [g.x(), g.y(), g.width(), g.height()]

    def set_always_on_top(self, topmost: bool) -> None:
        self._always_on_top = bool(topmost)
        self._pin_btn.blockSignals(True)
        self._pin_btn.setChecked(self._always_on_top)
        self._pin_btn.blockSignals(False)
        if self.isVisible():
            win32_utils.set_window_topmost(int(self.winId()), self._always_on_top)

    def set_live_status(self, state: str) -> None:
        if state == "listening":
            self._status_dot.setStyleSheet("color: #ef4444; font-size: 16px;")
        else:
            self._status_dot.setStyleSheet("color: #6b7280; font-size: 16px;")

    def add_caption(self, entry: CaptionEntry) -> None:
        self._empty_lbl.setVisible(False)
        row = FloatingCaptionRow(
            entry=entry,
            font_size=self._font_size,
            show_original=self._show_original,
            show_source_badge=self._show_source_badge,
        )

        insert_pos = len(self._rows)
        for i in range(len(self._rows) - 1, -1, -1):
            if self._rows[i].entry.timestamp_sec <= entry.timestamp_sec:
                insert_pos = i + 1
                break
            insert_pos = i

        self._rows.insert(insert_pos, row)
        self._list_layout.insertWidget(insert_pos + 1, row)

        if self._auto_scroll:
            QTimer.singleShot(15, self._scroll_to_bottom)

    def clear_captions(self) -> None:
        for row in self._rows:
            self._list_layout.removeWidget(row)
            row.deleteLater()
        self._rows.clear()
        self._empty_lbl.setVisible(True)
        self._jump_btn.setVisible(False)

    def _restore_geometry(self, geom: list[int]) -> None:
        if len(geom) != 4:
            return
        rect = QRect(geom[0], geom[1], max(420, geom[2]), max(190, geom[3]))
        for screen in QGuiApplication.screens():
            if screen.availableGeometry().intersects(rect):
                self.setGeometry(rect)
                return

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        hwnd = int(self.winId())
        win32_utils.set_dark_titlebar(hwnd, True)
        win32_utils.set_window_topmost(hwnd, self._always_on_top)

    def closeEvent(self, event) -> None:  # noqa: N802
        event.ignore()
        self.hide()
        self.visibility_changed.emit(False)
