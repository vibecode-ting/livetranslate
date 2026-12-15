"""Simplified, high-contrast Settings dialog (AI Engine, Audio, Captions)."""

from __future__ import annotations

from copy import deepcopy
import json

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.audio_capture import AudioDeviceManager
from app.local_engine import WHISPER_MODELS, get_local_manager
from app.models import (
    AppConfig,
    AudioDeviceInfo,
    CustomConfig,
    GeminiConfig,
    LocalModelConfig,
    OpenAIConfig,
)
from app.providers import (
    BaseProvider,
    CustomProvider,
    GeminiProvider,
    LocalProvider,
    OpenAIProvider,
)
from app.ui.local_models_dialog import LocalModelsDialog
from app.ui.styles import DIALOG_STYLESHEET


class ConnectionTestWorker(QThread):
    """Runs provider.test_connection() in a background thread."""

    finished_result = pyqtSignal(str, bool, str, int)

    def __init__(self, tag: str, provider: BaseProvider, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tag = tag
        self._provider = provider

    def run(self) -> None:
        try:
            ok, msg, latency = self._provider.test_connection()
            self.finished_result.emit(self._tag, ok, msg, latency)
        except Exception as exc:
            self.finished_result.emit(self._tag, False, str(exc), 0)


class GeminiModelsWorker(QThread):
    """Fetches available Gemini models in a background thread."""

    finished_models = pyqtSignal(list, str)

    def __init__(self, cfg: GeminiConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cfg = cfg

    def run(self) -> None:
        try:
            models = GeminiProvider(self._cfg).list_models()
            self.finished_models.emit(models, "")
        except Exception as exc:
            self.finished_models.emit([], str(exc))


class SettingsDialog(QDialog):
    """Clean 3-tab settings dialog with high-contrast light styling."""

    def __init__(
        self,
        config: AppConfig,
        initial_tab: int = 0,
        skip_device_scan: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.resize(660, 560)
        self.setStyleSheet(DIALOG_STYLESHEET)

        self._config = deepcopy(config)
        self._test_worker: ConnectionTestWorker | None = None
        self._models_worker: GeminiModelsWorker | None = None
        self._skip_device_scan = skip_device_scan

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        self._main_tabs = QTabWidget()
        self._main_tabs.addTab(self._build_ai_tab(), "AI Engine")
        self._main_tabs.addTab(self._build_audio_tab(), "Audio")
        self._main_tabs.addTab(self._build_captions_tab(), "Captions")
        self._main_tabs.setCurrentIndex(max(0, min(2, initial_tab)))
        root.addWidget(self._main_tabs, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save")
        save_btn.setObjectName("SavePrimaryBtn")
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        root.addLayout(btn_row)

        self._load_values()
        if not self._skip_device_scan:
            self._refresh_devices()

    def _make_key_row(self, placeholder: str = "API key...") -> tuple[QWidget, QLineEdit]:
        wrap = QWidget()
        row = QHBoxLayout(wrap)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        edit = QLineEdit()
        edit.setEchoMode(QLineEdit.EchoMode.Password)
        edit.setPlaceholderText(placeholder)
        toggle = QPushButton("Show")
        toggle.setCheckable(True)
        toggle.setFixedWidth(64)
        toggle.toggled.connect(
            lambda chk: (
                edit.setEchoMode(QLineEdit.EchoMode.Normal if chk else QLineEdit.EchoMode.Password),
                toggle.setText("Hide" if chk else "Show"),
            )
        )
        row.addWidget(edit, 1)
        row.addWidget(toggle)
        return wrap, edit

    def _make_browse_row(self, placeholder: str) -> tuple[QWidget, QLineEdit]:
        wrap = QWidget()
        row = QHBoxLayout(wrap)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        btn = QPushButton("Browse")
        btn.clicked.connect(
            lambda: edit.setText(
                QFileDialog.getExistingDirectory(self, "Select Model Folder", edit.text()) or edit.text()
            )
        )
        row.addWidget(edit, 1)
        row.addWidget(btn)
        return wrap, edit

    def _build_ai_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        top = QHBoxLayout()
        top.setSpacing(10)
        lbl = QLabel("Engine:")
        lbl.setStyleSheet("font-weight: 700; font-size: 15px;")
        self._active_provider_combo = QComboBox()
        self._active_provider_combo.addItem("Local Offline (Whisper + NLLB-200)", "local")
        self._active_provider_combo.addItem("Gemini (Google AI Studio)", "gemini")
        self._active_provider_combo.addItem("OpenAI", "openai")
        self._active_provider_combo.addItem("Custom API", "custom")
        self._active_provider_combo.currentIndexChanged.connect(self._on_engine_changed)
        top.addWidget(lbl)
        top.addWidget(self._active_provider_combo, 1)
        layout.addLayout(top)

        self._engine_stack = QStackedWidget()
        self._engine_stack.addWidget(self._build_local_panel())
        self._engine_stack.addWidget(self._build_gemini_panel())
        self._engine_stack.addWidget(self._build_openai_panel())
        self._engine_stack.addWidget(self._build_custom_panel())
        layout.addWidget(self._engine_stack, 1)
        return tab

    def _build_local_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self._loc_whisper_combo = QComboBox()
        for key, meta in WHISPER_MODELS.items():
            self._loc_whisper_combo.addItem(meta["label"], key)
        self._loc_whisper_combo.addItem("Custom Local Whisper Folder...", "custom")
        self._loc_whisper_combo.currentIndexChanged.connect(self._update_local_visibility)
        form.addRow("Speech Model:", self._loc_whisper_combo)

        self._loc_custom_w_lbl = QLabel("Whisper Folder:")
        self._loc_custom_w_row, self._loc_custom_w = self._make_browse_row("CTranslate2 Whisper folder")
        form.addRow(self._loc_custom_w_lbl, self._loc_custom_w_row)

        self._loc_backend = QComboBox()
        self._loc_backend.addItem("Offline NLLB-200 (No Internet)", "nllb")
        self._loc_backend.addItem("Hybrid: Local Whisper + Cloud", "cloud_hybrid")
        self._loc_backend.currentIndexChanged.connect(self._update_local_visibility)
        form.addRow("Translator:", self._loc_backend)

        self._loc_hybrid_lbl = QLabel("Cloud Provider:")
        self._loc_hybrid_combo = QComboBox()
        self._loc_hybrid_combo.addItem("Gemini (AI Studio)", "gemini")
        self._loc_hybrid_combo.addItem("OpenAI", "openai")
        self._loc_hybrid_combo.addItem("Custom API", "custom")
        form.addRow(self._loc_hybrid_lbl, self._loc_hybrid_combo)

        self._loc_threads = QSpinBox()
        self._loc_threads.setRange(1, 16)
        form.addRow("CPU Threads:", self._loc_threads)

        lay.addLayout(form)

        action_row = QHBoxLayout()
        dl_btn = QPushButton("Download Models...")
        dl_btn.setObjectName("SavePrimaryBtn")
        dl_btn.clicked.connect(self._open_local_models)
        self._loc_test_btn = QPushButton("Test")
        self._loc_test_btn.clicked.connect(lambda: self._run_test("local"))
        self._loc_test_lbl = QLabel("")
        self._loc_test_lbl.setWordWrap(True)
        action_row.addWidget(dl_btn)
        action_row.addWidget(self._loc_test_btn)
        action_row.addWidget(self._loc_test_lbl, 1)
        lay.addLayout(action_row)
        lay.addStretch(1)
        return panel

    def _build_gemini_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)
        key_row, self._gem_key = self._make_key_row("Enter AI Studio API key...")
        form.addRow("API Key:", key_row)

        model_row = QHBoxLayout()
        model_row.setSpacing(6)
        self._gem_model = QComboBox()
        self._gem_model.setEditable(True)
        self._gem_model.addItems(
            [
                "gemini-3.5-flash-lite",
                "gemini-3.5-flash",
                "gemini-3.8-flash",
                "gemini-4-hydrogen",
                "gemini-4-carbon",
            ]
        )
        self._gem_fetch_btn = QPushButton("↻")
        self._gem_fetch_btn.setFixedWidth(40)
        self._gem_fetch_btn.setToolTip("Fetch available models using API key")
        self._gem_fetch_btn.clicked.connect(self._fetch_gemini_models)
        model_row.addWidget(self._gem_model, 1)
        model_row.addWidget(self._gem_fetch_btn)
        form.addRow("Model:", model_row)

        self._gem_base_url = QLineEdit()
        self._gem_base_url.setPlaceholderText("https://generativelanguage.googleapis.com/v1beta")
        form.addRow("Base URL:", self._gem_base_url)
        lay.addLayout(form)

        test_row = QHBoxLayout()
        self._gem_test_btn = QPushButton("Test")
        self._gem_test_btn.clicked.connect(lambda: self._run_test("gemini"))
        self._gem_test_lbl = QLabel("")
        self._gem_test_lbl.setWordWrap(True)
        test_row.addWidget(self._gem_test_btn)
        test_row.addWidget(self._gem_test_lbl, 1)
        lay.addLayout(test_row)
        lay.addStretch(1)
        return panel

    def _build_openai_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)
        key_row, self._oai_key = self._make_key_row("sk-...")
        form.addRow("API Key:", key_row)

        self._oai_stt_model = QComboBox()
        self._oai_stt_model.setEditable(True)
        self._oai_stt_model.addItems(["gpt-4o-mini-transcribe", "gpt-4o-transcribe", "whisper-1"])
        form.addRow("Speech Model:", self._oai_stt_model)

        self._oai_trans_model = QComboBox()
        self._oai_trans_model.setEditable(True)
        self._oai_trans_model.addItems(["gpt-4o-mini", "gpt-4.1-mini", "gpt-4.1-nano", "gpt-4o"])
        form.addRow("Chat Model:", self._oai_trans_model)

        self._oai_base_url = QLineEdit()
        self._oai_base_url.setPlaceholderText("https://api.openai.com/v1")
        form.addRow("Base URL:", self._oai_base_url)
        lay.addLayout(form)

        test_row = QHBoxLayout()
        self._oai_test_btn = QPushButton("Test")
        self._oai_test_btn.clicked.connect(lambda: self._run_test("openai"))
        self._oai_test_lbl = QLabel("")
        self._oai_test_lbl.setWordWrap(True)
        test_row.addWidget(self._oai_test_btn)
        test_row.addWidget(self._oai_test_lbl, 1)
        lay.addLayout(test_row)
        lay.addStretch(1)
        return panel

    def _build_custom_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)

        form = QFormLayout()
        form.setSpacing(8)

        self._cust_mode = QComboBox()
        self._cust_mode.addItem("OpenAI-compatible (STT + Chat)", "openai_split")
        self._cust_mode.addItem("OpenAI Audio Chat (Single-step)", "openai_audio_chat")
        self._cust_mode.addItem("Gemini-compatible", "gemini_compat")
        self._cust_mode.currentIndexChanged.connect(self._update_custom_visibility)
        form.addRow("Mode:", self._cust_mode)

        self._cust_stt_url = QLineEdit()
        self._cust_stt_url.setPlaceholderText("https://api.groq.com/openai/v1")
        form.addRow("Base URL:", self._cust_stt_url)

        stt_key_row, self._cust_stt_key = self._make_key_row("Optional for local servers")
        form.addRow("API Key:", stt_key_row)

        self._cust_stt_model = QLineEdit()
        self._cust_stt_model.setPlaceholderText("whisper-large-v3-turbo")
        form.addRow("Model:", self._cust_stt_model)

        self._cust_same_chk = QCheckBox("Same URL & key for Translation")
        self._cust_same_chk.toggled.connect(self._update_custom_visibility)
        form.addRow("", self._cust_same_chk)

        self._cust_chat_url_lbl = QLabel("Chat URL:")
        self._cust_chat_url = QLineEdit()
        self._cust_chat_url.setPlaceholderText("http://localhost:11434/v1")
        form.addRow(self._cust_chat_url_lbl, self._cust_chat_url)

        self._cust_chat_key_lbl = QLabel("Chat Key:")
        self._cust_chat_key_row, self._cust_chat_key = self._make_key_row("Optional")
        form.addRow(self._cust_chat_key_lbl, self._cust_chat_key_row)

        self._cust_chat_model_lbl = QLabel("Chat Model:")
        self._cust_chat_model = QLineEdit()
        self._cust_chat_model.setPlaceholderText("llama-3.3-70b-versatile")
        form.addRow(self._cust_chat_model_lbl, self._cust_chat_model)

        self._cust_headers = QPlainTextEdit()
        self._cust_headers.setFixedHeight(48)
        self._cust_headers.setPlaceholderText('Optional headers JSON: {"X-Key": "val"}')
        form.addRow("Headers:", self._cust_headers)

        lay.addLayout(form)

        test_row = QHBoxLayout()
        self._cust_test_btn = QPushButton("Test")
        self._cust_test_btn.clicked.connect(lambda: self._run_test("custom"))
        self._cust_test_lbl = QLabel("")
        self._cust_test_lbl.setWordWrap(True)
        test_row.addWidget(self._cust_test_btn)
        test_row.addWidget(self._cust_test_lbl, 1)
        lay.addLayout(test_row)
        return panel

    def _build_audio_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(16, 18, 16, 16)
        lay.setSpacing(14)

        form = QFormLayout()
        form.setSpacing(12)

        spk_row = QHBoxLayout()
        self._spk_combo = QComboBox()
        refresh_btn = QPushButton("↻ Refresh")
        refresh_btn.clicked.connect(self._refresh_devices)
        spk_row.addWidget(self._spk_combo, 1)
        spk_row.addWidget(refresh_btn)
        form.addRow("Speaker Device:", spk_row)

        self._mic_combo = QComboBox()
        form.addRow("Mic Device:", self._mic_combo)

        sens_wrap = QWidget()
        s_lay = QHBoxLayout(sens_wrap)
        s_lay.setContentsMargins(0, 0, 0, 0)
        self._vad_slider = QSlider(Qt.Orientation.Horizontal)
        self._vad_slider.setRange(5, 50)
        self._vad_val_lbl = QLabel("0.015")
        self._vad_val_lbl.setFixedWidth(48)
        self._vad_slider.valueChanged.connect(lambda v: self._vad_val_lbl.setText(f"{v / 1000.0:.3f}"))
        s_lay.addWidget(self._vad_slider, 1)
        s_lay.addWidget(self._vad_val_lbl)
        form.addRow("Speech Sensitivity:", sens_wrap)

        self._silence_spin = QSpinBox()
        self._silence_spin.setRange(250, 3000)
        self._silence_spin.setSingleStep(50)
        self._silence_spin.setSuffix(" ms")
        form.addRow("Pause Delay:", self._silence_spin)

        lay.addLayout(form)
        lay.addStretch(1)
        return tab

    def _build_captions_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(16, 18, 16, 16)
        lay.setSpacing(14)

        form = QFormLayout()
        form.setSpacing(12)

        self._font_spin = QSpinBox()
        self._font_spin.setRange(14, 40)
        self._font_spin.setSuffix(" pt")
        form.addRow("Font Size:", self._font_spin)

        op_wrap = QWidget()
        op_lay = QHBoxLayout(op_wrap)
        op_lay.setContentsMargins(0, 0, 0, 0)
        self._opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self._opacity_slider.setRange(40, 100)
        self._opacity_val_lbl = QLabel("92%")
        self._opacity_val_lbl.setFixedWidth(44)
        self._opacity_slider.valueChanged.connect(lambda v: self._opacity_val_lbl.setText(f"{v}%"))
        op_lay.addWidget(self._opacity_slider, 1)
        op_lay.addWidget(self._opacity_val_lbl)
        form.addRow("Overlay Opacity:", op_wrap)

        self._show_orig_chk = QCheckBox("Show original spoken text")
        form.addRow("", self._show_orig_chk)

        lay.addLayout(form)
        lay.addStretch(1)
        return tab

    def _refresh_devices(self) -> None:
        try:
            speakers, mics = AudioDeviceManager.list_devices()
        except Exception:
            speakers, mics = [], []
        self._fill_device_combo(self._spk_combo, speakers, self._config.audio.speaker_device_name, "No speaker found")
        self._fill_device_combo(self._mic_combo, mics, self._config.audio.mic_device_name, "No mic found")

    @staticmethod
    def _fill_device_combo(
        combo: QComboBox,
        devices: list[AudioDeviceInfo],
        saved_name: str,
        empty_label: str,
    ) -> None:
        combo.clear()
        if not devices:
            combo.addItem(empty_label, "")
            return
        default_dev = next((d for d in devices if d.is_default), devices[0])
        combo.addItem(f"System default ({default_dev.name})", "")
        sel_idx = 0
        for i, dev in enumerate(devices, start=1):
            label = f"{dev.name} (Default)" if dev.is_default else dev.name
            combo.addItem(label, dev.name)
            if saved_name and dev.name == saved_name:
                sel_idx = i
        combo.setCurrentIndex(sel_idx)

    def _on_engine_changed(self, idx: int) -> None:
        if 0 <= idx <= 3:
            self._engine_stack.setCurrentIndex(idx)

    def _update_local_visibility(self) -> None:
        is_custom_w = self._loc_whisper_combo.currentData() == "custom"
        self._loc_custom_w_lbl.setVisible(is_custom_w)
        self._loc_custom_w_row.setVisible(is_custom_w)

        is_hybrid = self._loc_backend.currentData() == "cloud_hybrid"
        self._loc_hybrid_lbl.setVisible(is_hybrid)
        self._loc_hybrid_combo.setVisible(is_hybrid)

    def _update_custom_visibility(self) -> None:
        mode = self._cust_mode.currentData()
        is_split = mode == "openai_split"
        same = self._cust_same_chk.isChecked()

        self._cust_same_chk.setVisible(is_split)
        self._cust_chat_model_lbl.setVisible(is_split)
        self._cust_chat_model.setVisible(is_split)

        show_sep = is_split and not same
        self._cust_chat_url_lbl.setVisible(show_sep)
        self._cust_chat_url.setVisible(show_sep)
        self._cust_chat_key_lbl.setVisible(show_sep)
        self._cust_chat_key_row.setVisible(show_sep)

    def _open_local_models(self) -> None:
        dlg = LocalModelsDialog(self._collect_local(), parent=self)
        if dlg.exec():
            sel = dlg.selected_whisper_size()
            if self._loc_whisper_combo.currentData() != "custom":
                idx = self._loc_whisper_combo.findData(sel)
                if idx >= 0:
                    self._loc_whisper_combo.setCurrentIndex(idx)

    def _load_values(self) -> None:
        idx_map = {"local": 0, "gemini": 1, "openai": 2, "custom": 3}
        idx = idx_map.get(self._config.active_provider, 1)
        self._active_provider_combo.setCurrentIndex(idx)
        self._engine_stack.setCurrentIndex(idx)

        w_idx = self._loc_whisper_combo.findData(self._config.local.whisper_size)
        self._loc_whisper_combo.setCurrentIndex(max(0, w_idx))
        self._loc_custom_w.setText(self._config.local.custom_whisper_path)
        b_idx = self._loc_backend.findData(self._config.local.translation_backend)
        self._loc_backend.setCurrentIndex(max(0, b_idx))
        h_idx = self._loc_hybrid_combo.findData(self._config.local.hybrid_provider)
        self._loc_hybrid_combo.setCurrentIndex(max(0, h_idx))
        self._loc_threads.setValue(self._config.local.cpu_threads)
        self._update_local_visibility()

        self._gem_key.setText(self._config.gemini.api_key)
        self._gem_model.setCurrentText(self._config.gemini.model)
        self._gem_base_url.setText(self._config.gemini.base_url)

        self._oai_key.setText(self._config.openai.api_key)
        self._oai_stt_model.setCurrentText(self._config.openai.stt_model)
        self._oai_trans_model.setCurrentText(self._config.openai.translate_model)
        self._oai_base_url.setText(self._config.openai.base_url)

        m_idx = self._cust_mode.findData(self._config.custom.mode)
        self._cust_mode.setCurrentIndex(max(0, m_idx))
        self._cust_stt_url.setText(self._config.custom.stt_base_url)
        self._cust_stt_key.setText(self._config.custom.stt_api_key)
        self._cust_stt_model.setText(self._config.custom.stt_model)
        self._cust_same_chk.setChecked(self._config.custom.use_same_endpoint)
        self._cust_chat_url.setText(self._config.custom.chat_base_url)
        self._cust_chat_key.setText(self._config.custom.chat_api_key)
        self._cust_chat_model.setText(self._config.custom.chat_model)
        self._cust_headers.setPlainText(self._config.custom.extra_headers_json or "{}")
        self._update_custom_visibility()

        self._vad_slider.setValue(max(5, min(50, int(round(self._config.audio.vad_threshold * 1000)))))
        self._silence_spin.setValue(self._config.audio.silence_ms)

        self._font_spin.setValue(max(14, min(40, self._config.style.font_size)))
        self._opacity_slider.setValue(int(round(self._config.style.opacity * 100)))
        self._show_orig_chk.setChecked(self._config.style.show_original)

    def _collect_local(self) -> LocalModelConfig:
        return LocalModelConfig(
            whisper_size=str(self._loc_whisper_combo.currentData() or "small"),
            custom_whisper_path=self._loc_custom_w.text().strip(),
            translation_backend=str(self._loc_backend.currentData() or "nllb"),
            hybrid_provider=str(self._loc_hybrid_combo.currentData() or "gemini"),
            custom_nllb_path=self._config.local.custom_nllb_path,
            cpu_threads=self._loc_threads.value(),
            beam_size=self._config.local.beam_size,
        )

    def _collect_gemini(self) -> GeminiConfig:
        return GeminiConfig(
            api_key=self._gem_key.text().strip(),
            base_url=self._gem_base_url.text().strip() or "https://generativelanguage.googleapis.com/v1beta",
            model=self._gem_model.currentText().strip() or "gemini-3.5-flash-lite",
        )

    def _fetch_gemini_models(self) -> None:
        if self._models_worker and self._models_worker.isRunning():
            return
        cfg = self._collect_gemini()
        if not cfg.api_key.strip():
            self._gem_test_lbl.setStyleSheet("color: #dc2626; font-weight: 600;")
            self._gem_test_lbl.setText("✗ Enter your Gemini API key first.")
            return
        self._gem_fetch_btn.setEnabled(False)
        self._gem_test_lbl.setStyleSheet("color: #475569;")
        self._gem_test_lbl.setText("Fetching models...")
        self._models_worker = GeminiModelsWorker(cfg, self)
        self._models_worker.finished_models.connect(self._on_gemini_models_fetched)
        self._models_worker.start()

    def _on_gemini_models_fetched(self, models: list[str], err: str) -> None:
        self._gem_fetch_btn.setEnabled(True)
        if err:
            self._gem_test_lbl.setStyleSheet("color: #dc2626; font-weight: 600;")
            self._gem_test_lbl.setText(f"✗ {err}")
            return
        if not models:
            self._gem_test_lbl.setStyleSheet("color: #b45309; font-weight: 600;")
            self._gem_test_lbl.setText("No generateContent models returned.")
            return
        cur = self._gem_model.currentText().strip()
        self._gem_model.clear()
        self._gem_model.addItems(models)
        if cur in models:
            self._gem_model.setCurrentText(cur)
        else:
            self._gem_model.setCurrentText(models[0])
        self._gem_test_lbl.setStyleSheet("color: #16a34a; font-weight: 700;")
        self._gem_test_lbl.setText(f"✓ Loaded {len(models)} models")

    def _collect_openai(self) -> OpenAIConfig:
        return OpenAIConfig(
            api_key=self._oai_key.text().strip(),
            base_url=self._oai_base_url.text().strip() or "https://api.openai.com/v1",
            stt_model=self._oai_stt_model.currentText().strip() or "gpt-4o-mini-transcribe",
            translate_model=self._oai_trans_model.currentText().strip() or "gpt-4o-mini",
        )

    def _collect_custom(self) -> CustomConfig:
        return CustomConfig(
            mode=str(self._cust_mode.currentData() or "openai_split"),
            stt_base_url=self._cust_stt_url.text().strip(),
            stt_api_key=self._cust_stt_key.text().strip(),
            stt_model=self._cust_stt_model.text().strip(),
            use_same_endpoint=self._cust_same_chk.isChecked(),
            chat_base_url=self._cust_chat_url.text().strip(),
            chat_api_key=self._cust_chat_key.text().strip(),
            chat_model=self._cust_chat_model.text().strip(),
            extra_headers_json=self._cust_headers.toPlainText().strip() or "{}",
        )

    def _run_test(self, tag: str) -> None:
        if self._test_worker and self._test_worker.isRunning():
            return

        if tag == "local":
            tmp_cfg = deepcopy(self._config)
            tmp_cfg.local = self._collect_local()
            tmp_cfg.gemini = self._collect_gemini()
            tmp_cfg.openai = self._collect_openai()
            tmp_cfg.custom = self._collect_custom()
            provider: BaseProvider = LocalProvider(tmp_cfg)
            lbl, btn = self._loc_test_lbl, self._loc_test_btn
        elif tag == "gemini":
            provider = GeminiProvider(self._collect_gemini())
            lbl, btn = self._gem_test_lbl, self._gem_test_btn
        elif tag == "openai":
            provider = OpenAIProvider(self._collect_openai())
            lbl, btn = self._oai_test_lbl, self._oai_test_btn
        else:
            raw_headers = self._cust_headers.toPlainText().strip() or "{}"
            try:
                parsed = json.loads(raw_headers)
                if not isinstance(parsed, dict):
                    raise ValueError("Must be a JSON object")
            except Exception as exc:
                self._cust_test_lbl.setStyleSheet("color: #dc2626;")
                self._cust_test_lbl.setText(f"Invalid JSON: {exc}")
                return
            provider = CustomProvider(self._collect_custom())
            lbl, btn = self._cust_test_lbl, self._cust_test_btn

        btn.setEnabled(False)
        lbl.setStyleSheet("color: #475569;")
        lbl.setText("Testing...")

        self._test_worker = ConnectionTestWorker(tag, provider, self)
        self._test_worker.finished_result.connect(self._on_test_finished)
        self._test_worker.start()

    def _on_test_finished(self, tag: str, ok: bool, msg: str, latency_ms: int) -> None:
        btn_map = {
            "local": (self._loc_test_btn, self._loc_test_lbl),
            "gemini": (self._gem_test_btn, self._gem_test_lbl),
            "openai": (self._oai_test_btn, self._oai_test_lbl),
            "custom": (self._cust_test_btn, self._cust_test_lbl),
        }
        btn, lbl = btn_map[tag]
        btn.setEnabled(True)
        if ok and tag == "gemini" and self._test_worker and isinstance(self._test_worker._provider, GeminiProvider):
            resolved_model = self._test_worker._provider.cfg.model
            if resolved_model and self._gem_model.currentText().strip() != resolved_model:
                self._gem_model.setCurrentText(resolved_model)
        if ok:
            lbl.setStyleSheet("color: #16a34a; font-weight: 700;")
            lbl.setText(f"✓ {msg} ({latency_ms} ms)")
        else:
            lbl.setStyleSheet("color: #dc2626; font-weight: 600;")
            lbl.setText(f"✗ {msg}")

    def _on_save(self) -> None:
        raw_headers = self._cust_headers.toPlainText().strip() or "{}"
        try:
            parsed = json.loads(raw_headers)
            if not isinstance(parsed, dict):
                raise ValueError("Headers must be a JSON object.")
        except Exception as exc:
            QMessageBox.warning(self, "Invalid Headers", f"Headers must be valid JSON:\n{exc}")
            return

        self._config.active_provider = str(self._active_provider_combo.currentData() or "gemini")
        self._config.local = self._collect_local()
        self._config.gemini = self._collect_gemini()
        self._config.openai = self._collect_openai()
        self._config.custom = self._collect_custom()
        get_local_manager().unload()

        if not self._skip_device_scan:
            self._config.audio.speaker_device_name = str(self._spk_combo.currentData() or "")
            self._config.audio.mic_device_name = str(self._mic_combo.currentData() or "")
        self._config.audio.vad_threshold = round(self._vad_slider.value() / 1000.0, 3)
        self._config.audio.silence_ms = self._silence_spin.value()

        self._config.style.font_size = self._font_spin.value()
        self._config.style.opacity = round(self._opacity_slider.value() / 100.0, 2)
        self._config.style.show_original = self._show_orig_chk.isChecked()

        self.accept()

    def updated_config(self) -> AppConfig:
        return self._config

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._test_worker and self._test_worker.isRunning():
            self._test_worker.wait(1000)
        if self._models_worker and self._models_worker.isRunning():
            self._models_worker.wait(1000)
        super().closeEvent(event)
