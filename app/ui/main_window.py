"""Super-simple, large-font main window for two-way live voice translation."""

from __future__ import annotations

from datetime import datetime
import time

from PyQt6.QtCore import QRect, Qt, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.audio_capture import AudioCaptureController
from app.config_store import (
    ConfigStore,
    export_json,
    export_md,
    export_srt,
    export_txt,
    format_timestamp,
)
from app.i18n import UI_LANGUAGES, tr
from app.languages import LANGUAGES, get_language_label
from app.models import CaptionEntry
from app.pipeline import CaptionPipeline
from app.providers import is_provider_configured
from app.ui.floating_window import FloatingCaptionsWindow
from app.ui.settings_dialog import SettingsDialog
from app.ui.styles import MAIN_STYLESHEET
from app.ui.widgets import (
    AudioLevelMeter,
    ChipWidget,
    FlowLayout,
    MainCaptionCard,
    ToggleSwitch,
)


class MainWindow(QMainWindow):
    """Minimal, high-contrast live translator window."""

    def __init__(
        self,
        config_store: ConfigStore | None = None,
        skip_device_scan: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._store = config_store or ConfigStore()
        self._config = self._store.load()
        self._skip_device_scan = skip_device_scan

        self._session_start_mono = time.monotonic()
        self._state = "idle"  # "idle" | "listening"
        self._in_flight = 0
        self._entries: list[CaptionEntry] = []
        self._cards: list[MainCaptionCard] = []

        self._audio = AudioCaptureController(self)
        self._pipeline = CaptionPipeline(self._config, self)
        self._floating = FloatingCaptionsWindow(
            self._config.style,
            ui_language=self._config.ui_language,
            pair_label=self._current_pair_badge_text(),
        )

        self.setWindowTitle("LiveTranslate")
        self.resize(980, 680)
        self.setMinimumSize(820, 560)
        self.setStyleSheet(MAIN_STYLESHEET)

        self._build_ui()
        self._connect_signals()

        if self._config.style.main_geometry:
            self._restore_geometry(self._config.style.main_geometry)

        self._sync_ui_from_config()
        self._apply_ui_language()

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._update_status_pill)

        if self._config.style.floating_enabled:
            self._floating.show()

    def _ui(self, key: str, **kwargs: object) -> str:
        return tr(self._config.ui_language, key, **kwargs)

    def _current_pair_badge_text(self) -> str:
        if self._config.translation_mode == "two_way":
            return f"{get_language_label(self._config.lang_a)} ⇄ {get_language_label(self._config.lang_b)}"
        labels = [get_language_label(x) for x in self._config.effective_target_languages()]
        return " · ".join(labels[:3])

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- 1. Top Header ----
        header = QFrame()
        header.setObjectName("HeaderBar")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(18, 12, 18, 12)
        hl.setSpacing(12)

        self._brand_lbl = QLabel()
        self._brand_lbl.setObjectName("AppBrandTitle")
        hl.addWidget(self._brand_lbl)

        self._provider_pill = QPushButton()
        self._provider_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self._provider_pill.clicked.connect(lambda: self._open_settings(0))
        hl.addWidget(self._provider_pill)

        hl.addStretch(1)

        self._ui_lang_lbl = QLabel()
        self._ui_lang_lbl.setStyleSheet("color: #e2e8f0; font-size: 14px; font-weight: 600;")
        hl.addWidget(self._ui_lang_lbl)

        self._ui_lang_combo = QComboBox()
        self._ui_lang_combo.setObjectName("UiLangCombo")
        for code, name in UI_LANGUAGES:
            self._ui_lang_combo.addItem(name, code)
        self._ui_lang_combo.currentIndexChanged.connect(self._on_ui_lang_changed)
        hl.addWidget(self._ui_lang_combo)

        self._hdr_settings_btn = QPushButton()
        self._hdr_settings_btn.setObjectName("HeaderBtn")
        self._hdr_settings_btn.clicked.connect(lambda: self._open_settings(0))
        hl.addWidget(self._hdr_settings_btn)

        root.addWidget(header)

        # ---- 2. Simple Language Bar ----
        lang_bar = QFrame()
        lang_bar.setObjectName("LanguageBar")
        lb = QHBoxLayout(lang_bar)
        lb.setContentsMargins(18, 12, 18, 12)
        lb.setSpacing(12)

        self._mode_two_way_btn = QPushButton()
        self._mode_two_way_btn.setObjectName("ModeTabBtn")
        self._mode_two_way_btn.setCheckable(True)
        self._mode_two_way_btn.clicked.connect(lambda: self._set_translation_mode("two_way"))
        lb.addWidget(self._mode_two_way_btn)

        self._mode_multi_btn = QPushButton()
        self._mode_multi_btn.setObjectName("ModeTabBtn")
        self._mode_multi_btn.setCheckable(True)
        self._mode_multi_btn.clicked.connect(lambda: self._set_translation_mode("multi"))
        lb.addWidget(self._mode_multi_btn)

        self._lang_stack = QStackedWidget()

        # Page 0: Two-Way Pair
        p_two = QWidget()
        p2_lay = QHBoxLayout(p_two)
        p2_lay.setContentsMargins(0, 0, 0, 0)
        p2_lay.setSpacing(10)

        self._side_a_badge = QLabel("A")
        self._side_a_badge.setObjectName("SideABadge")
        p2_lay.addWidget(self._side_a_badge)

        self._lang_a_combo = QComboBox()
        self._lang_a_combo.setObjectName("PairCombo")
        self._lang_a_combo.addItems(LANGUAGES)
        self._lang_a_combo.currentTextChanged.connect(self._on_pair_changed)
        p2_lay.addWidget(self._lang_a_combo, 1)

        self._swap_btn = QPushButton("⇄")
        self._swap_btn.setObjectName("SwapBtn")
        self._swap_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._swap_btn.clicked.connect(self._on_swap_pair)
        p2_lay.addWidget(self._swap_btn)

        self._side_b_badge = QLabel("B")
        self._side_b_badge.setObjectName("SideBBadge")
        p2_lay.addWidget(self._side_b_badge)

        self._lang_b_combo = QComboBox()
        self._lang_b_combo.setObjectName("PairCombo")
        self._lang_b_combo.addItems(LANGUAGES)
        self._lang_b_combo.currentTextChanged.connect(self._on_pair_changed)
        p2_lay.addWidget(self._lang_b_combo, 1)
        self._lang_stack.addWidget(p_two)

        # Page 1: Multi-Language
        p_multi = QWidget()
        pm_lay = QHBoxLayout(p_multi)
        pm_lay.setContentsMargins(0, 0, 0, 0)
        pm_lay.setSpacing(8)

        self._multi_target_lbl = QLabel()
        self._multi_target_lbl.setStyleSheet("color: #0f172a; font-size: 14px; font-weight: 700;")
        pm_lay.addWidget(self._multi_target_lbl)

        self._target_chips_host = QWidget()
        self._target_chips_layout = FlowLayout(self._target_chips_host, margin=0, spacing=6)
        pm_lay.addWidget(self._target_chips_host, 1)

        self._target_combo = QComboBox()
        self._target_combo.setEditable(True)
        self._target_combo.addItems(LANGUAGES)
        self._target_add_btn = QPushButton()
        self._target_add_btn.setObjectName("DockActionBtn")
        self._target_add_btn.clicked.connect(self._on_add_target_language)
        pm_lay.addWidget(self._target_combo)
        pm_lay.addWidget(self._target_add_btn)
        self._lang_stack.addWidget(p_multi)

        lb.addWidget(self._lang_stack, 1)
        root.addWidget(lang_bar)

        # ---- 3. Conversation Area ----
        self._error_banner = QLabel("")
        self._error_banner.setObjectName("ErrorBanner")
        self._error_banner.setWordWrap(True)
        self._error_banner.setVisible(False)

        banner_wrap = QVBoxLayout()
        banner_wrap.setContentsMargins(20, 10, 20, 0)
        banner_wrap.addWidget(self._error_banner)
        root.addLayout(banner_wrap)

        self._scroll = QScrollArea()
        self._scroll.setObjectName("TranscriptScroll")
        self._scroll.setWidgetResizable(True)

        self._transcript_container = QWidget()
        self._transcript_container.setObjectName("TranscriptContainer")
        self._transcript_layout = QVBoxLayout(self._transcript_container)
        self._transcript_layout.setContentsMargins(20, 14, 20, 18)
        self._transcript_layout.setSpacing(12)

        self._empty_card = self._build_empty_state()
        self._transcript_layout.addWidget(self._empty_card)
        self._transcript_layout.addStretch(1)

        self._scroll.setWidget(self._transcript_container)
        root.addWidget(self._scroll, 1)

        # ---- 4. Minimal Bottom Control Bar ----
        dock = QFrame()
        dock.setObjectName("ControlDock")
        ctrl_row = QHBoxLayout(dock)
        ctrl_row.setContentsMargins(18, 12, 18, 12)
        ctrl_row.setSpacing(12)

        # Left: Speaker & Mic toggles + meters
        spk_wrap = QVBoxLayout()
        spk_wrap.setSpacing(4)
        spk_top = QHBoxLayout()
        spk_top.setSpacing(6)
        self._spk_lbl = QLabel()
        self._spk_lbl.setStyleSheet("color: #0f172a; font-size: 14px; font-weight: 700;")
        self._spk_switch = ToggleSwitch(True)
        self._spk_switch.toggled.connect(self._on_audio_toggle_changed)
        spk_top.addWidget(self._spk_lbl)
        spk_top.addWidget(self._spk_switch)
        spk_wrap.addLayout(spk_top)
        self._spk_meter = AudioLevelMeter()
        spk_wrap.addWidget(self._spk_meter)
        ctrl_row.addLayout(spk_wrap)

        mic_wrap = QVBoxLayout()
        mic_wrap.setSpacing(4)
        mic_top = QHBoxLayout()
        mic_top.setSpacing(6)
        self._mic_lbl = QLabel()
        self._mic_lbl.setStyleSheet("color: #0f172a; font-size: 14px; font-weight: 700;")
        self._mic_switch = ToggleSwitch(True)
        self._mic_switch.toggled.connect(self._on_audio_toggle_changed)
        mic_top.addWidget(self._mic_lbl)
        mic_top.addWidget(self._mic_switch)
        mic_wrap.addLayout(mic_top)
        self._mic_meter = AudioLevelMeter()
        mic_wrap.addWidget(self._mic_meter)
        ctrl_row.addLayout(mic_wrap)

        ctrl_row.addStretch(1)

        # Center: Single Start/Stop button + Status Pill
        self._start_stop_btn = QPushButton()
        self._start_stop_btn.setObjectName("PrimaryStartBtn")
        self._start_stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._start_stop_btn.clicked.connect(self._on_start_stop_clicked)
        ctrl_row.addWidget(self._start_stop_btn)

        self._side_status_pill = QFrame()
        self._side_status_pill.setObjectName("StatusPill")
        self._side_status_pill.setProperty("state", "idle")
        sp_lay = QHBoxLayout(self._side_status_pill)
        sp_lay.setContentsMargins(12, 6, 12, 6)
        self._side_status_lbl = QLabel()
        self._side_status_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #334155;")
        sp_lay.addWidget(self._side_status_lbl)
        ctrl_row.addWidget(self._side_status_pill)

        ctrl_row.addStretch(1)

        # Right: Captions, Pin Top, Export, Clear
        self._floating_lbl = QLabel()
        self._floating_lbl.setStyleSheet("color: #0f172a; font-size: 14px; font-weight: 600;")
        self._floating_switch = ToggleSwitch(True)
        self._floating_switch.toggled.connect(self._on_floating_toggled)
        ctrl_row.addWidget(self._floating_lbl)
        ctrl_row.addWidget(self._floating_switch)

        self._topmost_lbl = QLabel()
        self._topmost_lbl.setStyleSheet("color: #0f172a; font-size: 14px; font-weight: 600;")
        self._topmost_switch = ToggleSwitch(True)
        self._topmost_switch.toggled.connect(self._on_topmost_toggled)
        ctrl_row.addWidget(self._topmost_lbl)
        ctrl_row.addWidget(self._topmost_switch)

        self._export_btn = QPushButton()
        self._export_btn.setObjectName("DockActionBtn")
        self._export_menu = QMenu(self._export_btn)
        self._act_copy = self._export_menu.addAction("")
        self._act_copy.triggered.connect(self._on_copy_transcript)
        self._export_menu.addSeparator()
        self._act_txt = self._export_menu.addAction("")
        self._act_txt.triggered.connect(lambda: self._export_as("txt"))
        self._act_srt = self._export_menu.addAction("")
        self._act_srt.triggered.connect(lambda: self._export_as("srt"))
        self._act_md = self._export_menu.addAction("")
        self._act_md.triggered.connect(lambda: self._export_as("md"))
        self._act_json = self._export_menu.addAction("")
        self._act_json.triggered.connect(lambda: self._export_as("json"))
        self._export_btn.setMenu(self._export_menu)
        ctrl_row.addWidget(self._export_btn)

        self._clear_btn = QPushButton()
        self._clear_btn.setObjectName("DockActionBtn")
        self._clear_btn.clicked.connect(self._on_clear_captions)
        ctrl_row.addWidget(self._clear_btn)

        root.addWidget(dock)

    def _build_empty_state(self) -> QFrame:
        card = QFrame()
        card.setObjectName("EmptyStateCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(28, 28, 28, 28)
        lay.setSpacing(12)

        self._empty_title_lbl = QLabel()
        self._empty_title_lbl.setWordWrap(True)
        self._empty_title_lbl.setStyleSheet("color: #0f172a; font-size: 20px; font-weight: 700;")
        lay.addWidget(self._empty_title_lbl)

        self._empty_body_lbl = QLabel()
        self._empty_body_lbl.setWordWrap(True)
        self._empty_body_lbl.setStyleSheet("color: #334155; font-size: 16px; line-height: 1.5;")
        lay.addWidget(self._empty_body_lbl)

        btn_row = QHBoxLayout()
        self._empty_setup_btn = QPushButton()
        self._empty_setup_btn.setObjectName("PrimaryOutlineBtn")
        self._empty_setup_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._empty_setup_btn.clicked.connect(lambda: self._open_settings(0))
        btn_row.addWidget(self._empty_setup_btn)
        btn_row.addStretch(1)
        lay.addLayout(btn_row)
        return card

    def _connect_signals(self) -> None:
        self._audio.level_updated.connect(self._on_audio_level)
        self._audio.speech_state_changed.connect(self._on_speech_state)
        self._audio.segment_ready.connect(self._on_segment_ready)
        self._audio.error_occurred.connect(self._on_audio_error)

        self._pipeline.caption_ready.connect(self._on_caption_ready)
        self._pipeline.error_occurred.connect(self._on_pipeline_error)
        self._pipeline.busy_changed.connect(self._on_busy_changed)

        self._floating.always_on_top_toggled.connect(self._on_floating_pin_synced)
        self._floating.visibility_changed.connect(self._on_floating_closed)
        self._floating.style_changed.connect(self._on_floating_style_changed)

    def _apply_ui_language(self) -> None:
        self._brand_lbl.setText(self._ui("app_title"))
        self._hdr_settings_btn.setText(self._ui("btn_settings"))
        self._ui_lang_lbl.setText(self._ui("ui_lang_label"))

        self._mode_two_way_btn.setText(self._ui("mode_two_way"))
        self._mode_multi_btn.setText(self._ui("mode_multi"))
        self._swap_btn.setToolTip(self._ui("swap_tooltip"))
        self._multi_target_lbl.setText(self._ui("translate_into"))
        self._target_add_btn.setText(self._ui("add_btn"))

        self._spk_lbl.setText(self._ui("speaker_toggle"))
        self._mic_lbl.setText(self._ui("mic_toggle"))
        self._floating_lbl.setText(self._ui("floating_captions"))
        self._topmost_lbl.setText(self._ui("always_on_top"))

        self._export_btn.setText(self._ui("btn_export"))
        self._act_copy.setText(self._ui("act_copy_text"))
        self._act_txt.setText(self._ui("act_save_txt"))
        self._act_srt.setText(self._ui("act_save_srt"))
        self._act_md.setText(self._ui("act_save_md"))
        self._act_json.setText(self._ui("act_save_json"))
        self._clear_btn.setText(self._ui("btn_clear"))

        self._empty_title_lbl.setText(self._ui("empty_title"))
        self._empty_body_lbl.setText(self._ui("empty_body"))
        self._empty_setup_btn.setText(self._ui("btn_setup_ai"))

        self._update_controls_state()
        self._floating.apply_ui_language(self._config.ui_language, self._current_pair_badge_text())

    def _on_ui_lang_changed(self) -> None:
        code = str(self._ui_lang_combo.currentData() or "en")
        if code != self._config.ui_language:
            self._config.ui_language = code
            self._apply_ui_language()
            self._save_config()

    def _sync_ui_from_config(self) -> None:
        u_idx = self._ui_lang_combo.findData(self._config.ui_language)
        self._ui_lang_combo.blockSignals(True)
        self._ui_lang_combo.setCurrentIndex(max(0, u_idx))
        self._ui_lang_combo.blockSignals(False)

        is_two_way = self._config.translation_mode == "two_way"
        self._mode_two_way_btn.setChecked(is_two_way)
        self._mode_multi_btn.setChecked(not is_two_way)
        self._lang_stack.setCurrentIndex(0 if is_two_way else 1)

        self._lang_a_combo.blockSignals(True)
        self._lang_a_combo.setCurrentText(self._config.lang_a)
        self._lang_a_combo.blockSignals(False)

        self._lang_b_combo.blockSignals(True)
        self._lang_b_combo.setCurrentText(self._config.lang_b)
        self._lang_b_combo.blockSignals(False)

        self._refresh_provider_pill()
        self._rebuild_language_chips()

        self._spk_switch.blockSignals(True)
        self._spk_switch.setChecked(self._config.audio.capture_speaker)
        self._spk_switch.blockSignals(False)

        self._mic_switch.blockSignals(True)
        self._mic_switch.setChecked(self._config.audio.capture_mic)
        self._mic_switch.blockSignals(False)

        self._spk_meter.set_active_source(self._config.audio.capture_speaker)
        self._mic_meter.set_active_source(self._config.audio.capture_mic)

        self._floating_switch.blockSignals(True)
        self._floating_switch.setChecked(self._config.style.floating_enabled)
        self._floating_switch.blockSignals(False)

        self._topmost_switch.blockSignals(True)
        self._topmost_switch.setChecked(self._config.style.always_on_top)
        self._topmost_switch.blockSignals(False)

        self._floating.apply_ui_language(self._config.ui_language, self._current_pair_badge_text())

    def _set_translation_mode(self, mode: str) -> None:
        self._config.translation_mode = mode
        is_two_way = mode == "two_way"
        self._mode_two_way_btn.setChecked(is_two_way)
        self._mode_multi_btn.setChecked(not is_two_way)
        self._lang_stack.setCurrentIndex(0 if is_two_way else 1)
        self._pipeline.update_config(self._config)
        self._floating.apply_ui_language(self._config.ui_language, self._current_pair_badge_text())
        self._save_config()

    def _on_pair_changed(self) -> None:
        a = self._lang_a_combo.currentText().strip()
        b = self._lang_b_combo.currentText().strip()
        if not a or not b:
            return
        self._config.lang_a = a
        self._config.lang_b = b
        self._config.focus_pair_languages = True
        self._pipeline.update_config(self._config)
        self._floating.apply_ui_language(self._config.ui_language, self._current_pair_badge_text())
        self._save_config()

    def _on_swap_pair(self) -> None:
        a = self._lang_a_combo.currentText()
        b = self._lang_b_combo.currentText()
        self._lang_a_combo.blockSignals(True)
        self._lang_b_combo.blockSignals(True)
        self._lang_a_combo.setCurrentText(b)
        self._lang_b_combo.setCurrentText(a)
        self._lang_a_combo.blockSignals(False)
        self._lang_b_combo.blockSignals(False)
        self._on_pair_changed()

    def _refresh_provider_pill(self) -> None:
        ok, text = is_provider_configured(self._config)
        if ok:
            self._provider_pill.setObjectName("EnginePillOk")
            self._provider_pill.setText(f"● {text}")
        else:
            self._provider_pill.setObjectName("EnginePillWarn")
            self._provider_pill.setText(f"⚠ {text}")
        self._provider_pill.style().unpolish(self._provider_pill)
        self._provider_pill.style().polish(self._provider_pill)

    def _rebuild_language_chips(self) -> None:
        while self._target_chips_layout.count():
            item = self._target_chips_layout.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()

        can_remove = len(self._config.target_languages) > 1
        for lang in self._config.target_languages:
            chip = ChipWidget(lang, removable=can_remove)
            chip.removed.connect(self._remove_target_language)
            self._target_chips_layout.addWidget(chip)

    def _on_add_target_language(self) -> None:
        lang = self._target_combo.currentText().strip()
        if not lang or lang in self._config.target_languages:
            return
        self._config.target_languages.append(lang)
        self._rebuild_language_chips()
        self._pipeline.update_config(self._config)
        self._floating.apply_ui_language(self._config.ui_language, self._current_pair_badge_text())
        self._save_config()

    def _remove_target_language(self, lang: str) -> None:
        if len(self._config.target_languages) <= 1:
            return
        if lang in self._config.target_languages:
            self._config.target_languages.remove(lang)
            self._rebuild_language_chips()
            self._pipeline.update_config(self._config)
            self._floating.apply_ui_language(self._config.ui_language, self._current_pair_badge_text())
            self._save_config()

    def refresh_audio_devices(self) -> None:
        """Reload audio devices cleanly when needed."""
        if self._state == "listening":
            self._audio.start(self._config.audio, self._session_start_mono)

    def _on_audio_toggle_changed(self) -> None:
        self._config.audio.capture_speaker = self._spk_switch.isChecked()
        self._config.audio.capture_mic = self._mic_switch.isChecked()
        self._spk_meter.set_active_source(self._config.audio.capture_speaker)
        self._mic_meter.set_active_source(self._config.audio.capture_mic)
        self._save_config()

        if self._state == "listening":
            if not self._config.audio.capture_speaker and not self._config.audio.capture_mic:
                self._stop_capture()
            else:
                self._audio.start(self._config.audio, self._session_start_mono)

    def _on_start_stop_clicked(self) -> None:
        if self._state == "listening":
            self._stop_capture()
        else:
            self._start_capture()

    def _start_capture(self) -> None:
        self._error_banner.setVisible(False)
        ok, reason = is_provider_configured(self._config)
        if not ok:
            res = QMessageBox.information(
                self,
                "Setup Required",
                f"{reason}.\nOpen Settings now?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            )
            if res == QMessageBox.StandardButton.Yes:
                self._open_settings(0)
            return

        if not self._config.audio.capture_speaker and not self._config.audio.capture_mic:
            QMessageBox.warning(self, "No Audio Source", "Turn on Speaker or Mic first.")
            return

        self._session_start_mono = time.monotonic()
        self._pipeline.update_config(self._config)
        if not self._audio.start(self._config.audio, self._session_start_mono):
            return

        self._state = "listening"
        self._timer.start()
        self._update_controls_state()

    def _stop_capture(self) -> None:
        self._audio.stop()
        self._timer.stop()
        self._state = "idle"
        self._update_controls_state()

    def _on_floating_toggled(self, checked: bool) -> None:
        self._config.style.floating_enabled = checked
        if checked:
            self._floating.show()
            self._floating.raise_()
        else:
            self._floating.hide()
        self._save_config()

    def _on_floating_closed(self, visible: bool) -> None:
        self._config.style.floating_enabled = visible
        self._floating_switch.blockSignals(True)
        self._floating_switch.setChecked(visible)
        self._floating_switch.blockSignals(False)
        self._save_config()

    def _on_topmost_toggled(self, checked: bool) -> None:
        self._config.style.always_on_top = checked
        self._floating.set_always_on_top(checked)
        self._save_config()

    def _on_floating_pin_synced(self, checked: bool) -> None:
        self._config.style.always_on_top = checked
        self._topmost_switch.blockSignals(True)
        self._topmost_switch.setChecked(checked)
        self._topmost_switch.blockSignals(False)
        self._save_config()

    def _on_floating_style_changed(self) -> None:
        self._floating.export_style_into(self._config.style)
        self._save_config()

    def _update_controls_state(self) -> None:
        running = self._state == "listening"
        self._start_stop_btn.setText(self._ui("btn_stop") if running else self._ui("btn_start"))
        self._start_stop_btn.setObjectName("PrimaryStopBtn" if running else "PrimaryStartBtn")
        self._start_stop_btn.style().unpolish(self._start_stop_btn)
        self._start_stop_btn.style().polish(self._start_stop_btn)
        self._floating.set_live_status(self._state)
        self._update_status_pill()

    def _update_status_pill(self) -> None:
        if self._state == "idle":
            pill_state = "idle"
            txt = self._ui("status_ready")
            color = "#334155"
        elif self._in_flight > 0:
            pill_state = "listening"
            txt = self._ui("status_translating")
            color = "#166534"
        else:
            elapsed = format_timestamp(max(0.0, time.monotonic() - self._session_start_mono))[3:]
            pill_state = "waiting"
            txt = self._ui("status_listening", elapsed=elapsed)
            color = "#991b1b"

        self._side_status_pill.setProperty("state", pill_state)
        self._side_status_pill.style().unpolish(self._side_status_pill)
        self._side_status_pill.style().polish(self._side_status_pill)
        self._side_status_lbl.setText(txt)
        self._side_status_lbl.setStyleSheet(f"font-size: 14px; font-weight: 700; color: {color};")

    def _on_audio_level(self, source: str, level: float) -> None:
        if source == "speaker":
            self._spk_meter.set_level(level)
        elif source == "mic":
            self._mic_meter.set_level(level)

    def _on_speech_state(self, source: str, speaking: bool) -> None:
        if source == "speaker":
            self._spk_meter.set_speaking(speaking)
        elif source == "mic":
            self._mic_meter.set_speaking(speaking)

    def _on_segment_ready(self, source: str, wav_bytes: bytes, duration_sec: float, session_ts: float) -> None:
        self._pipeline.submit_segment(source, wav_bytes, duration_sec, session_ts)

    def _on_audio_error(self, message: str) -> None:
        self._stop_capture()
        self._error_banner.setText(f"Audio error: {message}")
        self._error_banner.setVisible(True)

    def _on_caption_ready(self, entry: CaptionEntry) -> None:
        self._error_banner.setVisible(False)
        self.add_caption_entry(entry)

    def add_caption_entry(self, entry: CaptionEntry) -> None:
        """Insert a confirmed bilingual caption into both main timeline and floating overlay."""
        self._empty_card.setVisible(False)

        insert_pos = len(self._entries)
        for i in range(len(self._entries) - 1, -1, -1):
            if self._entries[i].timestamp_sec <= entry.timestamp_sec:
                insert_pos = i + 1
                break
            insert_pos = i

        self._entries.insert(insert_pos, entry)
        card = MainCaptionCard(entry)
        self._cards.insert(insert_pos, card)
        self._transcript_layout.insertWidget(insert_pos + 1, card)
        self._floating.add_caption(entry)

        QTimer.singleShot(
            20,
            lambda: self._scroll.verticalScrollBar().setValue(self._scroll.verticalScrollBar().maximum()),
        )

    def _on_pipeline_error(self, message: str) -> None:
        self._error_banner.setText(f"Translation error: {message}")
        self._error_banner.setVisible(True)

    def _on_busy_changed(self, count: int) -> None:
        self._in_flight = count
        self._update_status_pill()

    def _on_clear_captions(self) -> None:
        for card in self._cards:
            self._transcript_layout.removeWidget(card)
            card.deleteLater()
        self._cards.clear()
        self._entries.clear()
        self._empty_card.setVisible(True)
        self._floating.clear_captions()
        self._pipeline.reset_session()
        self._error_banner.setVisible(False)

    def _on_copy_transcript(self) -> None:
        if self._entries:
            QApplication.clipboard().setText(export_txt(self._entries))

    def _export_as(self, fmt: str) -> None:
        if not self._entries:
            QMessageBox.information(self, "Empty", "No captions to export yet.")
            return
        ext_map = {
            "txt": ("Text Files (*.txt)", export_txt),
            "md": ("Markdown Files (*.md)", export_md),
            "srt": ("SubRip Subtitles (*.srt)", export_srt),
            "json": ("JSON Files (*.json)", export_json),
        }
        filt, fn = ext_map[fmt]
        default_name = f"transcript_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{fmt}"
        path, _ = QFileDialog.getSaveFileName(self, "Export Transcript", default_name, filt)
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(fn(self._entries))

    def _open_settings(self, initial_tab: int = 0) -> None:
        self._floating.export_style_into(self._config.style)
        dlg = SettingsDialog(
            self._config,
            initial_tab=initial_tab,
            skip_device_scan=self._skip_device_scan,
            parent=self,
        )
        if dlg.exec():
            self._config = dlg.updated_config()
            self._pipeline.update_config(self._config)
            self._audio.update_vad_config(self._config.audio)
            self._floating.apply_style(self._config.style)
            self._sync_ui_from_config()
            self._save_config()
            if self._state == "listening":
                self._audio.start(self._config.audio, self._session_start_mono)

    def _restore_geometry(self, geom: list[int]) -> None:
        if len(geom) != 4:
            return
        rect = QRect(geom[0], geom[1], max(820, geom[2]), max(560, geom[3]))
        for screen in QGuiApplication.screens():
            if screen.availableGeometry().intersects(rect):
                self.setGeometry(rect)
                return

    def _save_config(self) -> None:
        try:
            self._store.save(self._config)
        except Exception:
            pass

    def closeEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        self._audio.stop()
        self._pipeline.shutdown()

        g = self.geometry()
        self._config.style.main_geometry = [g.x(), g.y(), g.width(), g.height()]
        self._floating.export_style_into(self._config.style)
        self._save_config()

        self._floating.hide()
        self._floating.deleteLater()
        super().closeEvent(event)
