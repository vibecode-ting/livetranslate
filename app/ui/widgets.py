"""Reusable UI widgets: toggle switch, level meter, chips, flow layout, large-font caption cards."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, QRect, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter
from PyQt6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.config_store import format_timestamp
from app.languages import (
    get_language_badge,
    get_language_label,
    is_same_language,
    matches_conversation_language,
)
from app.models import CaptionEntry


class ToggleSwitch(QAbstractButton):
    """Smooth pill toggle switch."""

    def __init__(self, checked: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(40, 22)

    def sizeHint(self) -> QSize:
        return QSize(40, 22)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect()
        track_color = (
            QColor("#2563eb")
            if self.isChecked()
            else QColor("#94a3b8") if self.isEnabled() else QColor("#cbd5e1")
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track_color)
        p.drawRoundedRect(0, 0, rect.width(), rect.height(), rect.height() / 2, rect.height() / 2)

        knob_d = rect.height() - 4
        knob_x = rect.width() - knob_d - 2 if self.isChecked() else 2
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(knob_x, 2, knob_d, knob_d)
        p.end()


class AudioLevelMeter(QWidget):
    """Compact horizontal level meter."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._level = 0.0
        self._speaking = False
        self._enabled_source = True
        self.setFixedSize(76, 10)

    def set_level(self, level: float, speaking: bool | None = None) -> None:
        self._level = max(0.0, min(1.0, float(level)))
        if speaking is not None:
            self._speaking = speaking
        self.update()

    def set_speaking(self, speaking: bool) -> None:
        self._speaking = speaking
        self.update()

    def set_active_source(self, active: bool) -> None:
        self._enabled_source = active
        if not active:
            self._level = 0.0
            self._speaking = False
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#e2e8f0"))
        p.drawRoundedRect(0, 1, w, h - 2, 4, 4)

        if self._enabled_source and self._level > 0.005:
            fill_w = max(4, int(w * self._level))
            fill_color = QColor("#16a34a") if self._speaking else QColor("#3b82f6")
            p.setBrush(fill_color)
            p.drawRoundedRect(0, 1, fill_w, h - 2, 4, 4)
        p.end()


class FlowLayout(QLayout):
    """Wrapping layout for multi-language chips."""

    def __init__(self, parent: QWidget | None = None, margin: int = 0, spacing: int = 6) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self.setContentsMargins(margin, margin, margin, margin)
        self.setSpacing(spacing)

    def __del__(self) -> None:
        item = self.takeAt(0)
        while item:
            item = self.takeAt(0)

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientation:  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        size += QSize(m.left() + m.right(), m.top() + m.bottom())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        m = self.contentsMargins()
        eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x = eff.x()
        y = eff.y()
        line_height = 0
        sp = self.spacing()

        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + sp
            if next_x - sp > eff.right() and line_height > 0:
                x = eff.x()
                y = y + line_height + sp
                next_x = x + hint.width() + sp
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())

        return y + line_height - rect.y() + m.bottom()


class ChipWidget(QFrame):
    """Compact removable language pill."""

    removed = pyqtSignal(str)

    def __init__(self, text: str, removable: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.text = text
        self.setStyleSheet(
            "QFrame { background-color: #e0e7ff; border: 1px solid #a5b4fc; border-radius: 7px; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 3, 7 if removable else 10, 3)
        layout.setSpacing(5)

        lbl = QLabel(text)
        lbl.setStyleSheet("color: #1e3a8a; font-size: 14px; font-weight: 700; border: none; background: transparent;")
        layout.addWidget(lbl)

        if removable:
            btn = QPushButton("×")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedSize(16, 16)
            btn.setStyleSheet(
                "QPushButton { color: #2563eb; background: transparent; border: none; font-size: 14px; font-weight: 700; padding: 0px; }"
                "QPushButton:hover { color: #1e3a8a; }"
            )
            btn.clicked.connect(lambda: self.removed.emit(self.text))
            layout.addWidget(btn)

        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)


def _split_bilingual_lines(entry: CaptionEntry) -> tuple[str, list[tuple[str, str]]]:
    """Return (spoken_line, translation_lines) ordered so spoken text isn't duplicated."""
    items = [(lang, text.strip()) for lang, text in entry.translations.items() if text and text.strip()]
    orig = entry.original_text.strip()

    if len(items) >= 2:
        other_langs = [lang for lang, _ in items]
        spoken_idx: int | None = None
        for idx, (lang, _) in enumerate(items):
            other = next((o for o in other_langs if o != lang), "")
            if matches_conversation_language(
                entry.detected_language_code,
                entry.detected_language_name,
                lang,
                other_lang=other,
                text=orig,
            ):
                spoken_idx = idx
                break

        if spoken_idx is not None:
            spoken_lang, spoken_txt = items[spoken_idx]
            others = [(l, t) for i, (l, t) in enumerate(items) if i != spoken_idx]
            return f"[{get_language_label(spoken_lang)}] {spoken_txt or orig}", others

        return orig, items

    if len(items) == 1:
        lang, txt = items[0]
        same = is_same_language(entry.detected_language_code, entry.detected_language_name, lang)
        if same and txt.lower() == orig.lower():
            return "", [(lang, txt)]
        return orig, [(lang, txt)]

    return "", [("", orig)]


def _side_accent(side: str) -> tuple[str, str, str]:
    """Return (border_color, pill_bg, pill_fg) for speaker side 'a', 'b', or 'other'."""
    if side == "a":
        return "#0d9488", "#ccfbf1", "#0f766e"
    if side == "b":
        return "#2563eb", "#dbeafe", "#1d4ed8"
    return "#7c3aed", "#ede9fe", "#5b21b6"


class MainCaptionCard(QFrame):
    """Clean, large-font bilingual transcript card."""

    def __init__(self, entry: CaptionEntry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.entry = entry
        self.setObjectName("MainCaptionCard")
        accent, pill_bg, pill_fg = _side_accent(entry.speaker_side)
        self.setStyleSheet(
            f"QFrame#MainCaptionCard {{ background-color: #ffffff; border: 1px solid #e2e8f0; "
            f"border-left: 5px solid {accent}; border-radius: 12px; }}"
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 14)
        outer.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(8)

        src_icon = "🔊" if entry.source == "speaker" else "🎤"
        det_badge = get_language_badge(entry.detected_language_code, entry.detected_language_name)
        dir_text = f"{src_icon} {det_badge}"
        if len(entry.translations) >= 2:
            labels = [get_language_label(k) for k in entry.translations.keys()]
            if entry.speaker_side == "a" and len(labels) >= 2:
                dir_text = f"{src_icon} {labels[0]} → {labels[1]}"
            elif entry.speaker_side == "b" and len(labels) >= 2:
                dir_text = f"{src_icon} {labels[1]} → {labels[0]}"
            else:
                dir_text = f"{src_icon} {det_badge} → {' / '.join(labels)}"

        pill = QLabel(dir_text)
        pill.setStyleSheet(
            f"background-color: {pill_bg}; color: {pill_fg}; "
            "border-radius: 6px; padding: 3px 10px; font-size: 13px; font-weight: 700; border: none;"
        )
        hdr.addWidget(pill)
        hdr.addStretch(1)

        ts_lbl = QLabel(format_timestamp(entry.timestamp_sec))
        ts_lbl.setStyleSheet("color: #64748b; font-size: 12px; font-family: Consolas, monospace; border: none;")
        hdr.addWidget(ts_lbl)
        outer.addLayout(hdr)

        spoken_line, trans_lines = _split_bilingual_lines(entry)

        if spoken_line:
            orig_lbl = QLabel(spoken_line)
            orig_lbl.setWordWrap(True)
            orig_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            orig_lbl.setStyleSheet(
                "color: #334155; font-size: 17px; padding-top: 3px; padding-bottom: 3px; border: none;"
            )
            outer.addWidget(orig_lbl)

        for lang, txt in trans_lines:
            prefix = f"[{get_language_label(lang)}] " if lang and (len(trans_lines) > 1 or spoken_line) else ""
            t_lbl = QLabel(f"{prefix}{txt}")
            t_lbl.setWordWrap(True)
            t_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            t_lbl.setStyleSheet(
                "color: #0f172a; font-size: 22px; font-weight: 700; "
                "padding-top: 3px; padding-bottom: 4px; border: none;"
            )
            outer.addWidget(t_lbl)


class FloatingCaptionRow(QFrame):
    """Dark compact bilingual row in the always-on-top overlay."""

    def __init__(
        self,
        entry: CaptionEntry,
        font_size: int = 22,
        show_original: bool = True,
        show_source_badge: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.entry = entry
        self.setObjectName("FloatingCaptionRow")

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(12, 9, 12, 11)
        self._layout.setSpacing(4)

        self._top_row = QHBoxLayout()
        self._top_row.setContentsMargins(0, 0, 0, 0)
        self._top_row.setSpacing(8)

        badge_code = get_language_badge(entry.detected_language_code, entry.detected_language_name)
        src_icon = "🔊" if entry.source == "speaker" else "🎤"
        self._badge_lbl = QLabel(f"{badge_code} {src_icon}")
        if entry.speaker_side == "a":
            badge_style = (
                "background-color: #163b39; color: #5eead4; border: 1px solid #26635f; "
                "border-radius: 5px; padding: 2px 7px; font-size: 12px; font-weight: 700;"
            )
        elif entry.speaker_side == "b":
            badge_style = (
                "background-color: #1e3252; color: #93c5fd; border: 1px solid #2f4e7d; "
                "border-radius: 5px; padding: 2px 7px; font-size: 12px; font-weight: 700;"
            )
        else:
            badge_style = (
                "background-color: #2c2447; color: #c4b5fd; border: 1px solid #44376e; "
                "border-radius: 5px; padding: 2px 7px; font-size: 12px; font-weight: 700;"
            )
        self._badge_lbl.setStyleSheet(badge_style)
        self._badge_lbl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._top_row.addWidget(self._badge_lbl, 0, Qt.AlignmentFlag.AlignTop)

        spoken_line, trans_lines = _split_bilingual_lines(entry)
        self._orig_relevant = bool(spoken_line)
        self._orig_lbl = QLabel(spoken_line or entry.original_text)
        self._orig_lbl.setWordWrap(True)
        self._orig_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._top_row.addWidget(self._orig_lbl, 1)
        self._layout.addLayout(self._top_row)

        self._trans_labels: list[QLabel] = []
        for lang, txt in trans_lines:
            prefix = f"[{get_language_label(lang)}] " if lang and len(trans_lines) > 1 else ""
            lbl = QLabel(f"{prefix}{txt}")
            lbl.setWordWrap(True)
            lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self._layout.addWidget(lbl)
            self._trans_labels.append(lbl)

        self.update_style(font_size, show_original, show_source_badge)

    def update_style(self, font_size: int, show_original: bool, show_source_badge: bool) -> None:
        self._badge_lbl.setVisible(show_source_badge)
        show_orig_now = show_original and self._orig_relevant and bool(self.entry.original_text.strip())
        self._orig_lbl.setVisible(show_orig_now)

        orig_size = max(14, font_size - 4)
        self._orig_lbl.setStyleSheet(
            f"color: #d1d5db; font-size: {orig_size}px; padding-top: 2px; padding-bottom: 2px;"
        )

        for lbl in self._trans_labels:
            font = QFont()
            font.setPointSize(font_size)
            font.setBold(True)
            lbl.setFont(font)
            lbl.setStyleSheet(
                f"color: #ffffff; font-size: {font_size}px; font-weight: 700; "
                "padding-top: 2px; padding-bottom: 4px;"
            )
