"""Simple large-font dialog for downloading offline Whisper & NLLB-200 models."""

from __future__ import annotations

from pathlib import Path
import threading

from PyQt6.QtCore import QThread, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.local_engine import (
    NLLB_MODEL,
    WHISPER_MODELS,
    download_hf_repo,
    get_local_manager,
    is_nllb_ready,
    is_whisper_ready,
)
from app.models import LocalModelConfig
from app.paths import get_models_dir
from app.ui.styles import DIALOG_STYLESHEET


class ModelDownloadWorker(QThread):
    """Downloads a Hugging Face CTranslate2 model repository in the background."""

    progress = pyqtSignal(int, int, str)
    finished_ok = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, repo_id: str, dest_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._repo_id = repo_id
        self._dest_dir = dest_dir
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        try:
            out = download_hf_repo(
                self._repo_id,
                self._dest_dir,
                progress_cb=lambda d, t, fn: self.progress.emit(d, t, fn),
                cancel_event=self._cancel_event,
            )
            self.finished_ok.emit(str(out))
        except Exception as exc:
            self.failed.emit(str(exc))


class LocalModelsDialog(QDialog):
    """Downloads and verifies offline Whisper STT and NLLB-200 translator models."""

    def __init__(self, local_cfg: LocalModelConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Offline Models")
        self.resize(620, 440)
        self.setStyleSheet(DIALOG_STYLESHEET)

        self._local_cfg = LocalModelConfig.from_dict(local_cfg.__dict__)
        if self._local_cfg.whisper_size == "custom":
            self._local_cfg.whisper_size = "small"
        self._worker: ModelDownloadWorker | None = None

        self._build_ui()
        self._refresh_statuses()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        top = QHBoxLayout()
        dir_lbl = QLabel(f"Folder: {get_models_dir()}")
        dir_lbl.setWordWrap(True)
        dir_lbl.setStyleSheet("color: #475569; font-size: 13px;")
        open_btn = QPushButton("Open Folder")
        open_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(get_models_dir())))
        )
        top.addWidget(dir_lbl, 1)
        top.addWidget(open_btn)
        root.addLayout(top)

        w_grp = QGroupBox("1. Speech Recognition (Whisper)")
        wl = QVBoxLayout(w_grp)
        wl.setSpacing(8)
        w_row = QHBoxLayout()
        self._w_combo = QComboBox()
        for key, meta in WHISPER_MODELS.items():
            self._w_combo.addItem(meta["label"], key)
        idx = self._w_combo.findData(self._local_cfg.whisper_size)
        self._w_combo.setCurrentIndex(max(0, idx))
        self._w_combo.currentIndexChanged.connect(self._on_whisper_changed)

        self._w_dl_btn = QPushButton("Download")
        self._w_dl_btn.setObjectName("SavePrimaryBtn")
        self._w_dl_btn.clicked.connect(self._download_whisper)
        w_row.addWidget(self._w_combo, 1)
        w_row.addWidget(self._w_dl_btn)
        wl.addLayout(w_row)

        self._w_status_lbl = QLabel("")
        wl.addWidget(self._w_status_lbl)
        root.addWidget(w_grp)

        n_grp = QGroupBox("2. Offline Translator (NLLB-200)")
        nl = QVBoxLayout(n_grp)
        nl.setSpacing(8)
        n_row = QHBoxLayout()
        n_desc = QLabel(NLLB_MODEL["label"])
        n_desc.setWordWrap(True)
        self._n_dl_btn = QPushButton("Download")
        self._n_dl_btn.setObjectName("SavePrimaryBtn")
        self._n_dl_btn.clicked.connect(self._download_nllb)
        n_row.addWidget(n_desc, 1)
        n_row.addWidget(self._n_dl_btn)
        nl.addLayout(n_row)

        self._n_status_lbl = QLabel("")
        nl.addWidget(self._n_status_lbl)
        root.addWidget(n_grp)

        prog_row = QHBoxLayout()
        self._prog_bar = QProgressBar()
        self._prog_bar.setRange(0, 100)
        self._prog_bar.setValue(0)
        self._cancel_btn = QPushButton("Cancel")
        self._cancel_btn.setEnabled(False)
        self._cancel_btn.clicked.connect(self._cancel_download)
        prog_row.addWidget(self._prog_bar, 1)
        prog_row.addWidget(self._cancel_btn)
        root.addLayout(prog_row)

        self._prog_lbl = QLabel("Ready")
        self._prog_lbl.setStyleSheet("color: #475569; font-size: 13px;")
        root.addWidget(self._prog_lbl)

        root.addStretch(1)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        done_btn = QPushButton("Done")
        done_btn.setObjectName("SavePrimaryBtn")
        done_btn.clicked.connect(self.accept)
        bottom.addWidget(done_btn)
        root.addLayout(bottom)

    def _on_whisper_changed(self) -> None:
        self._local_cfg.whisper_size = str(self._w_combo.currentData() or "small")
        self._refresh_statuses()

    def _refresh_statuses(self) -> None:
        w_ok, _, w_msg = is_whisper_ready(self._local_cfg)
        self._w_status_lbl.setStyleSheet(
            f"color: {'#16a34a' if w_ok else '#b45309'}; font-weight: 700; font-size: 14px;"
        )
        self._w_status_lbl.setText(f"{'✓' if w_ok else '•'} {w_msg}")

        n_ok, _, n_msg = is_nllb_ready(self._local_cfg)
        self._n_status_lbl.setStyleSheet(
            f"color: {'#16a34a' if n_ok else '#b45309'}; font-weight: 700; font-size: 14px;"
        )
        self._n_status_lbl.setText(f"{'✓' if n_ok else '•'} {n_msg}")

    def _set_busy(self, busy: bool) -> None:
        self._w_dl_btn.setEnabled(not busy)
        self._n_dl_btn.setEnabled(not busy)
        self._w_combo.setEnabled(not busy)
        self._cancel_btn.setEnabled(busy)

    def _download_whisper(self) -> None:
        size_key = str(self._w_combo.currentData() or "small")
        meta = WHISPER_MODELS[size_key]
        self._start_worker(meta["repo"], get_models_dir() / meta["folder"])

    def _download_nllb(self) -> None:
        self._start_worker(NLLB_MODEL["repo"], get_models_dir() / NLLB_MODEL["folder"])

    def _start_worker(self, repo_id: str, dest: Path) -> None:
        if self._worker and self._worker.isRunning():
            return
        self._set_busy(True)
        self._prog_bar.setValue(0)
        self._prog_lbl.setText(f"Connecting to {repo_id}...")

        self._worker = ModelDownloadWorker(repo_id, dest, self)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _cancel_download(self) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._prog_lbl.setText("Cancelling...")

    def _on_progress(self, downloaded: int, total: int, filename: str) -> None:
        dl_mb = downloaded / (1024 * 1024)
        tot_mb = max(dl_mb, total / (1024 * 1024)) if total > 0 else 0.0
        pct = int(min(100, (downloaded * 100) / total)) if total > 0 else 0
        self._prog_bar.setValue(pct)
        self._prog_lbl.setText(
            f"{dl_mb:.1f} / {tot_mb:.1f} MB · {filename}" if tot_mb > 0 else f"{dl_mb:.1f} MB · {filename}"
        )

    def _on_finished(self, out_dir: str) -> None:
        self._set_busy(False)
        self._prog_bar.setValue(100)
        self._prog_lbl.setText(f"✓ Ready: {out_dir}")
        get_local_manager().unload()
        self._refresh_statuses()

    def _on_failed(self, err: str) -> None:
        self._set_busy(False)
        self._prog_lbl.setText(f"✗ {err}")
        self._refresh_statuses()
        if "cancelled" not in err.lower():
            QMessageBox.warning(self, "Download Failed", err)

    def selected_whisper_size(self) -> str:
        return str(self._w_combo.currentData() or "small")

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(1500)
        super().closeEvent(event)
