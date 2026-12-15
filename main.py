"""Application entry point for Live Translate (source and single-file Windows EXE)."""

from __future__ import annotations

import ctypes
import io
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile
import traceback


def _fix_noconsole_streams() -> None:
    """Prevent crashes when sys.stdout/stderr are None in PyInstaller windowed mode."""
    if sys.stdout is None:
        sys.stdout = io.StringIO()
    if sys.stderr is None:
        sys.stderr = io.StringIO()
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")


def _show_fatal_error(exc: BaseException) -> None:
    tb = traceback.format_exc()
    log_path_str = ""
    try:
        from app.paths import get_data_dir

        log_path = get_data_dir() / "crash.log"
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(f"\n--- Startup Error ---\n{tb}\n")
        log_path_str = str(log_path)
    except Exception:
        pass

    msg = f"Live Translate failed to start:\n\n{exc}"
    if log_path_str:
        msg += f"\n\nDetails saved to:\n{log_path_str}"
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.MessageBoxW(0, msg, "Live Translate Error", 0x10)
        except Exception:
            pass


def _configure_qt_app(app) -> None:
    from PyQt6.QtGui import QFont
    from app.icon_gen import build_app_icon
    from app.ui.styles import apply_light_palette

    app.setStyle("Fusion")
    apply_light_palette(app)
    app.setApplicationName("LiveTranslate")
    app.setOrganizationName("LiveTranslate")
    font = QFont()
    font.setFamilies(
        [
            "Pyidaungsu",
            "Myanmar Text",
            "Microsoft YaHei UI",
            "Microsoft JhengHei UI",
            "Segoe UI",
        ]
    )
    font.setPointSize(11)
    app.setFont(font)
    app.setWindowIcon(build_app_icon())


def _run_self_test() -> int:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"

    # Verify all frozen runtime dependencies import cleanly
    import PyQt6  # noqa: F401
    import ctranslate2  # noqa: F401
    import faster_whisper  # noqa: F401
    from faster_whisper import WhisperModel  # noqa: F401
    import httpx  # noqa: F401
    import numpy  # noqa: F401
    import pyaudiowpatch  # noqa: F401
    import sentencepiece  # noqa: F401

    from app.paths import get_app_dir

    if getattr(sys, "frozen", False):
        assert get_app_dir() == Path(sys.executable).resolve().parent
        assert get_app_dir() != Path(getattr(sys, "_MEIPASS", ""))

    from PyQt6.QtWidgets import QApplication
    from app.config_store import ConfigStore
    from app.models import CaptionEntry
    from app.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    _configure_qt_app(app)

    with tempfile.TemporaryDirectory() as tmp:
        store = ConfigStore(Path(tmp) / "config.json")
        win = MainWindow(config_store=store, skip_device_scan=False)
        win.add_caption_entry(
            CaptionEntry(
                id=1,
                timestamp_sec=5.0,
                created_at="10:00:05",
                source="speaker",
                detected_language_code="my",
                detected_language_name="Burmese",
                original_text="မင်္ဂလာပါ",
                translations={"မြန်မာ (Burmese)": "မင်္ဂလာပါ", "简体中文": "你好"},
                latency_ms=100,
                speaker_side="a",
            )
        )
        win.close()

    return 0


def main() -> int:
    _fix_noconsole_streams()

    if "--self-test" in sys.argv:
        return _run_self_test()

    try:
        from PyQt6.QtWidgets import QApplication
        from app.ui.main_window import MainWindow

        app = QApplication(sys.argv)
        _configure_qt_app(app)

        win = MainWindow()
        win.show()
        return app.exec()
    except Exception as exc:
        _show_fatal_error(exc)
        return 1


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
