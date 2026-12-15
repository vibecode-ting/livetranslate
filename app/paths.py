"""Portable application, bundle, data, and local model directory helpers."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile


def is_frozen() -> bool:
    """Return True when running from a PyInstaller-packaged executable."""
    return bool(getattr(sys, "frozen", False))


def get_app_dir() -> Path:
    """Return the directory containing the .exe (frozen) or project root (source)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_bundle_dir() -> Path:
    """Return PyInstaller's _MEIPASS bundle dir when frozen, else project root."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", get_app_dir())).resolve()
    return get_app_dir()


def _is_temp_dir(path: Path) -> bool:
    """Return True if path resides inside the OS temporary directory."""
    try:
        resolved = path.resolve()
        temp_root = Path(tempfile.gettempdir()).resolve()
        return resolved == temp_root or resolved.is_relative_to(temp_root)
    except Exception:
        return False


def _is_writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_test.tmp"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except Exception:
        return False


def get_data_dir() -> Path:
    """Return a writable data directory (portable ./data next to .exe, or %APPDATA%)."""
    app_dir = get_app_dir()
    if not _is_temp_dir(app_dir):
        portable = app_dir / "data"
        if _is_writable_dir(portable):
            return portable
    fallback = Path(os.environ.get("APPDATA", str(Path.home()))) / "LiveTranslate"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def get_models_dir() -> Path:
    """Return the local offline AI models directory."""
    app_dir = get_app_dir()
    bundled_models = app_dir / "data" / "models"
    if bundled_models.is_dir():
        if not is_frozen():
            return bundled_models
        try:
            if not bundled_models.resolve().is_relative_to(get_bundle_dir()):
                return bundled_models
        except Exception:
            pass

    models_dir = get_data_dir() / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    return models_dir
