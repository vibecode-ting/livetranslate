"""Concurrent transcription & translation pipeline off the Qt UI thread."""

from __future__ import annotations

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import threading

from PyQt6.QtCore import QObject, pyqtSignal

from app.languages import resolve_conversation_side
from app.models import AppConfig, CaptionEntry
from app.providers import create_provider


class CaptionPipeline(QObject):
    """Submits segmented WAV utterances to the active provider concurrently."""

    caption_ready = pyqtSignal(object)
    skipped_segment = pyqtSignal(str, str)
    error_occurred = pyqtSignal(str)
    latency_updated = pyqtSignal(int)
    busy_changed = pyqtSignal(int)

    def __init__(self, config: AppConfig, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = threading.Lock()
        self._config = config
        self._session_gen = 1
        self._next_id = 1
        self._in_flight = 0
        self._recent_context: deque[str] = deque(maxlen=3)
        self._executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="CaptionAPI")

    def update_config(self, config: AppConfig) -> None:
        with self._lock:
            self._config = config

    def reset_session(self) -> None:
        with self._lock:
            self._session_gen += 1
            self._next_id = 1
            self._recent_context.clear()

    def submit_segment(
        self,
        source: str,
        wav_bytes: bytes,
        duration_sec: float,
        session_ts: float,
    ) -> None:
        with self._lock:
            gen = self._session_gen
            cfg = self._config
            context = list(self._recent_context) if cfg.send_context else []
            self._in_flight += 1
            in_flight = self._in_flight

        self.busy_changed.emit(in_flight)
        self._executor.submit(
            self._process_segment,
            gen,
            cfg,
            source,
            wav_bytes,
            duration_sec,
            session_ts,
            context,
        )

    def _process_segment(
        self,
        gen: int,
        cfg: AppConfig,
        source: str,
        wav_bytes: bytes,
        duration_sec: float,
        session_ts: float,
        context: list[str],
    ) -> None:
        try:
            provider = create_provider(cfg)
            two_way_pair = (
                (cfg.lang_a, cfg.lang_b) if cfg.translation_mode == "two_way" else None
            )
            result = provider.transcribe_and_translate(
                wav_bytes=wav_bytes,
                target_languages=cfg.effective_target_languages(),
                hint_languages=cfg.effective_hint_languages(),
                vocabulary=list(cfg.vocabulary),
                recent_context=context,
                duration_sec=duration_sec,
                two_way_pair=two_way_pair,
                focus_pair=cfg.focus_pair_languages,
            )

            with self._lock:
                if gen != self._session_gen:
                    return
                if result.no_speech or not result.original_text.strip():
                    stale_skip = True
                else:
                    stale_skip = False
                    entry_id = self._next_id
                    self._next_id += 1
                    self._recent_context.append(result.original_text.strip())

            self.latency_updated.emit(result.latency_ms)

            if stale_skip:
                self.skipped_segment.emit(source, "No speech detected")
                return

            speaker_side = (
                resolve_conversation_side(
                    result.detected_language_code,
                    result.detected_language_name,
                    two_way_pair[0],
                    two_way_pair[1],
                    result.original_text,
                )
                if two_way_pair
                else "other"
            )

            entry = CaptionEntry(
                id=entry_id,
                timestamp_sec=session_ts,
                created_at=datetime.now().strftime("%H:%M:%S"),
                source=source,
                detected_language_code=result.detected_language_code,
                detected_language_name=result.detected_language_name,
                original_text=result.original_text,
                translations=result.translations,
                latency_ms=result.latency_ms,
                speaker_side=speaker_side,
            )
            self.caption_ready.emit(entry)
        except Exception as exc:
            with self._lock:
                if gen != self._session_gen:
                    return
            self.error_occurred.emit(str(exc))
        finally:
            with self._lock:
                self._in_flight = max(0, self._in_flight - 1)
                remaining = self._in_flight
            self.busy_changed.emit(remaining)

    def shutdown(self) -> None:
        self.reset_session()
        self._executor.shutdown(wait=False, cancel_futures=True)
