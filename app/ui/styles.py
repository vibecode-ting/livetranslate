"""Application QSS themes and explicit light palette to defeat Windows Dark Mode bugs."""

from __future__ import annotations

from PyQt6.QtGui import QColor, QPalette

FONT_STACK = (
    '"Pyidaungsu", "Myanmar Text", "Microsoft YaHei UI", '
    '"Microsoft JhengHei UI", "Segoe UI", sans-serif'
)


def apply_light_palette(app) -> None:
    """Apply an explicit light palette across Active, Inactive, and Disabled roles."""
    pal = QPalette()
    roles = [
        (QPalette.ColorRole.Window, "#f4f6fb"),
        (QPalette.ColorRole.WindowText, "#0f172a"),
        (QPalette.ColorRole.Base, "#ffffff"),
        (QPalette.ColorRole.AlternateBase, "#f8fafc"),
        (QPalette.ColorRole.Text, "#0f172a"),
        (QPalette.ColorRole.Button, "#ffffff"),
        (QPalette.ColorRole.ButtonText, "#0f172a"),
        (QPalette.ColorRole.BrightText, "#ffffff"),
        (QPalette.ColorRole.ToolTipBase, "#1e293b"),
        (QPalette.ColorRole.ToolTipText, "#ffffff"),
        (QPalette.ColorRole.Highlight, "#2563eb"),
        (QPalette.ColorRole.HighlightedText, "#ffffff"),
        (QPalette.ColorRole.PlaceholderText, "#64748b"),
    ]
    for group in (
        QPalette.ColorGroup.Active,
        QPalette.ColorGroup.Inactive,
    ):
        for role, color in roles:
            pal.setColor(group, role, QColor(color))

    # Disabled group
    for role, color in roles:
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(color))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, QColor("#94a3b8"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#94a3b8"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#94a3b8"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base, QColor("#f1f5f9"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Button, QColor("#f1f5f9"))

    app.setPalette(pal)


MAIN_STYLESHEET = f"""
* {{
    font-family: {FONT_STACK};
}}

QMainWindow {{
    background-color: #f4f6fb;
    color: #0f172a;
}}

QLabel {{
    color: #0f172a;
}}

QToolTip {{
    background-color: #1e293b;
    color: #ffffff;
    border: 1px solid #334155;
    padding: 4px 8px;
    font-size: 13px;
}}

QMessageBox {{
    background-color: #ffffff;
    color: #0f172a;
}}
QMessageBox QLabel {{
    color: #0f172a;
    font-size: 14px;
}}
QMessageBox QPushButton {{
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    padding: 6px 16px;
    font-size: 14px;
    font-weight: 600;
    min-width: 76px;
}}
QMessageBox QPushButton:hover {{
    background-color: #eff6ff;
    border-color: #3b82f6;
}}

QMenu {{
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    padding: 4px;
    font-size: 14px;
}}
QMenu::item {{
    color: #0f172a;
    padding: 7px 22px 7px 14px;
    border-radius: 5px;
}}
QMenu::item:selected {{
    background-color: #2563eb;
    color: #ffffff;
}}

/* Top Bar */
QFrame#HeaderBar {{
    background-color: #162044;
    color: #ffffff;
    border-bottom: 1px solid #253469;
}}
QLabel#AppBrandTitle {{
    color: #ffffff;
    font-size: 19px;
    font-weight: 700;
}}
QPushButton#EnginePillOk {{
    background-color: #1e3166;
    color: #e0f2fe;
    border: 1px solid #3b559e;
    border-radius: 16px;
    padding: 6px 14px;
    font-size: 14px;
    font-weight: 600;
}}
QPushButton#EnginePillOk:hover {{
    background-color: #274085;
    color: #ffffff;
}}
QPushButton#EnginePillWarn {{
    background-color: #542814;
    color: #fde68a;
    border: 1px solid #d97706;
    border-radius: 16px;
    padding: 6px 14px;
    font-size: 14px;
    font-weight: 600;
}}
QPushButton#EnginePillWarn:hover {{
    background-color: #6e351a;
}}
QPushButton#HeaderBtn {{
    background-color: #223063;
    color: #ffffff;
    border: 1px solid #35498f;
    border-radius: 8px;
    padding: 6px 14px;
    font-size: 14px;
    font-weight: 600;
}}
QPushButton#HeaderBtn:hover {{
    background-color: #2d4082;
}}
QComboBox#UiLangCombo {{
    background-color: #223063;
    color: #ffffff;
    border: 1px solid #35498f;
    border-radius: 8px;
    padding: 5px 12px;
    font-size: 14px;
    font-weight: 600;
    min-height: 24px;
}}
QComboBox#UiLangCombo QAbstractItemView {{
    background-color: #ffffff;
    color: #0f172a;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
    border: 1px solid #cbd5e1;
    font-size: 14px;
    padding: 4px;
}}

/* Language Bar */
QFrame#LanguageBar {{
    background-color: #ffffff;
    border-bottom: 1px solid #dbe3ef;
}}
QPushButton#ModeTabBtn {{
    background-color: #f1f5f9;
    color: #334155;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 6px 14px;
    font-size: 14px;
    font-weight: 700;
}}
QPushButton#ModeTabBtn:checked {{
    background-color: #1e3a8a;
    color: #ffffff;
    border-color: #1e3a8a;
}}
QLabel#SideABadge {{
    background-color: #ccfbf1;
    color: #0f766e;
    border: 1px solid #99f6e4;
    border-radius: 6px;
    padding: 4px 10px;
    font-size: 13px;
    font-weight: 700;
}}
QLabel#SideBBadge {{
    background-color: #dbeafe;
    color: #1d4ed8;
    border: 1px solid #bfdbfe;
    border-radius: 6px;
    padding: 4px 10px;
    font-size: 13px;
    font-weight: 700;
}}
QComboBox {{
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    padding: 5px 10px;
    font-size: 14px;
}}
QComboBox QAbstractItemView {{
    background-color: #ffffff;
    color: #0f172a;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
    border: 1px solid #cbd5e1;
    font-size: 14px;
    padding: 4px;
}}
QComboBox#PairCombo {{
    background-color: #f8fafc;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 16px;
    font-weight: 700;
    min-height: 36px;
}}
QComboBox#PairCombo:hover {{
    border-color: #3b82f6;
}}
QPushButton#SwapBtn {{
    background-color: #eff6ff;
    color: #1d4ed8;
    border: 1px solid #bfdbfe;
    border-radius: 18px;
    font-size: 17px;
    font-weight: 700;
    min-width: 38px;
    min-height: 36px;
}}
QPushButton#SwapBtn:hover {{
    background-color: #dbeafe;
}}

/* Transcript Feed */
QScrollArea#TranscriptScroll {{
    background-color: #f4f6fb;
    border: none;
}}
QWidget#TranscriptContainer {{
    background-color: #f4f6fb;
}}
QFrame#MainCaptionCard {{
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
}}
QFrame#EmptyStateCard {{
    background-color: #ffffff;
    border: 1px dashed #cbd5e1;
    border-radius: 14px;
}}
QPushButton#PrimaryOutlineBtn {{
    background-color: #2563eb;
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 10px 18px;
    font-size: 15px;
    font-weight: 700;
}}
QPushButton#PrimaryOutlineBtn:hover {{
    background-color: #1d4ed8;
}}
QLabel#ErrorBanner {{
    background-color: #fef2f2;
    color: #991b1b;
    border: 1px solid #fecaca;
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 13px;
    font-weight: 600;
}}

/* Bottom Minimal Control Bar */
QFrame#ControlDock {{
    background-color: #ffffff;
    border-top: 1px solid #dbe3ef;
}}
QPushButton#PrimaryStartBtn {{
    background-color: #2563eb;
    color: #ffffff;
    border: none;
    border-radius: 10px;
    padding: 10px 24px;
    font-size: 16px;
    font-weight: 700;
    min-height: 42px;
}}
QPushButton#PrimaryStartBtn:hover {{
    background-color: #1d4ed8;
}}
QPushButton#PrimaryStopBtn {{
    background-color: #dc2626;
    color: #ffffff;
    border: none;
    border-radius: 10px;
    padding: 10px 24px;
    font-size: 16px;
    font-weight: 700;
    min-height: 42px;
}}
QPushButton#PrimaryStopBtn:hover {{
    background-color: #b91c1c;
}}
QPushButton#DockActionBtn {{
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 7px 14px;
    font-size: 14px;
    font-weight: 600;
}}
QPushButton#DockActionBtn:hover {{
    background-color: #f1f5f9;
    border-color: #94a3b8;
}}
QPushButton#DockActionBtn:disabled {{
    color: #94a3b8;
    background-color: #f8fafc;
}}

QFrame#StatusPill {{
    border-radius: 8px;
    padding: 5px 12px;
}}
QFrame#StatusPill[state="idle"] {{
    background-color: #f1f5f9;
    border: 1px solid #cbd5e1;
}}
QFrame#StatusPill[state="waiting"] {{
    background-color: #fee2e2;
    border: 1px solid #fca5a5;
}}
QFrame#StatusPill[state="listening"] {{
    background-color: #dcfce7;
    border: 1px solid #86efac;
}}
"""

FLOATING_STYLESHEET = f"""
* {{
    font-family: {FONT_STACK};
}}
QWidget#FloatingCaptionsRoot {{
    background-color: #15171b;
    color: #ffffff;
}}
QFrame#FloatingToolbar {{
    background-color: #1c1f26;
    border-bottom: 1px solid #2b303a;
}}
QLabel {{
    color: #f8fafc;
}}
QPushButton#FloatToolBtn {{
    background-color: #262a34;
    color: #f1f5f9;
    border: 1px solid #353b48;
    border-radius: 6px;
    padding: 4px 10px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton#FloatToolBtn:hover {{
    background-color: #323846;
    color: #ffffff;
}}
QPushButton#FloatToolBtn:checked {{
    background-color: #2563eb;
    color: #ffffff;
    border-color: #3b82f6;
}}
QScrollArea#FloatingScroll {{
    background-color: #15171b;
    border: none;
}}
QWidget#FloatingContainer {{
    background-color: #15171b;
}}
QFrame#FloatingCaptionRow {{
    background-color: transparent;
    border-bottom: 1px solid #22262f;
}}
QPushButton#JumpLatestBtn {{
    background-color: #2563eb;
    color: #ffffff;
    border: none;
    border-radius: 12px;
    padding: 5px 14px;
    font-size: 13px;
    font-weight: 700;
}}
QPushButton#JumpLatestBtn:hover {{
    background-color: #1d4ed8;
}}
"""

DIALOG_STYLESHEET = f"""
* {{
    font-family: {FONT_STACK};
}}
QDialog {{
    background-color: #f4f6fb;
    color: #0f172a;
}}
QWidget {{
    color: #0f172a;
}}
QLabel {{
    color: #0f172a;
    font-size: 14px;
}}
QCheckBox {{
    color: #0f172a;
    font-size: 14px;
    spacing: 8px;
}}
QTabWidget::pane {{
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    top: -1px;
}}
QTabBar::tab {{
    background-color: #e2e8f0;
    color: #334155;
    border: 1px solid #cbd5e1;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 8px 18px;
    font-size: 14px;
    font-weight: 600;
    margin-right: 4px;
}}
QTabBar::tab:selected {{
    background-color: #ffffff;
    color: #1d4ed8;
    font-weight: 700;
}}
QTabBar::tab:hover:!selected {{
    background-color: #f1f5f9;
    color: #0f172a;
}}
QGroupBox {{
    font-size: 14px;
    font-weight: 700;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    margin-top: 12px;
    padding-top: 14px;
    background-color: #ffffff;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 6px;
    color: #0f172a;
}}
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit {{
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    padding: 6px 10px;
    font-size: 14px;
    min-height: 22px;
}}
QComboBox QAbstractItemView {{
    background-color: #ffffff;
    color: #0f172a;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
    border: 1px solid #cbd5e1;
    font-size: 14px;
    padding: 6px;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{
    border-color: #2563eb;
}}
QPushButton {{
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    padding: 7px 14px;
    font-size: 14px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: #f1f5f9;
}}
QPushButton:disabled {{
    color: #94a3b8;
    background-color: #f8fafc;
}}
QPushButton#SavePrimaryBtn {{
    background-color: #2563eb;
    color: #ffffff;
    border: none;
    padding: 8px 18px;
    font-weight: 700;
}}
QPushButton#SavePrimaryBtn:hover {{
    background-color: #1d4ed8;
}}
QProgressBar {{
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    text-align: center;
    background-color: #e2e8f0;
    color: #0f172a;
    font-size: 13px;
    font-weight: 600;
    height: 22px;
}}
QProgressBar::chunk {{
    background-color: #2563eb;
    border-radius: 6px;
}}
QToolTip {{
    background-color: #1e293b;
    color: #ffffff;
    border: 1px solid #334155;
    padding: 4px 8px;
    font-size: 13px;
}}
"""
