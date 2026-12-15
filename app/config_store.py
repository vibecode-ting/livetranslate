"""Atomic JSON config persistence and transcript export helpers."""

from __future__ import annotations

import json
import os
from pathlib import Path

from app.models import AppConfig, CaptionEntry
from app.paths import get_data_dir


class ConfigStore:
    """Loads and atomically saves AppConfig to a JSON file."""

    def __init__(self, path: str | Path | None = None) -> None:
        if path is None:
            path = get_data_dir() / "config.json"
        self.path = Path(path)

    def load(self) -> AppConfig:
        if not self.path.exists():
            return AppConfig()
        try:
            raw = self.path.read_text(encoding="utf-8")
            data = json.loads(raw)
            return AppConfig.from_dict(data)
        except Exception:
            return AppConfig()

    def save(self, config: AppConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_suffix(".json.tmp")
        payload = json.dumps(config.to_dict(), indent=2, ensure_ascii=False)
        tmp_path.write_text(payload, encoding="utf-8")
        os.replace(tmp_path, self.path)


def format_timestamp(seconds: float) -> str:
    """Format elapsed seconds as HH:MM:SS."""
    total = max(0, int(seconds))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}"


def _format_srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(total_ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def export_txt(entries: list[CaptionEntry]) -> str:
    """Export captions as human-readable plain text."""
    lines: list[str] = []
    for entry in entries:
        ts = format_timestamp(entry.timestamp_sec)
        src = "Speaker" if entry.source == "speaker" else "Mic"
        lang = entry.detected_language_name or entry.detected_language_code or "Unknown"
        lines.append(f"[{ts}] ({src} | {lang}) {entry.original_text}")
        for target_lang, text in entry.translations.items():
            if text:
                lines.append(f"  -> [{target_lang}] {text}")
        lines.append("")
    return "\n".join(lines).rstrip() + ("\n" if lines else "")


def export_md(entries: list[CaptionEntry]) -> str:
    """Export captions as Markdown."""
    lines: list[str] = ["# Live Transcript & Translations", ""]
    for entry in entries:
        ts = format_timestamp(entry.timestamp_sec)
        src = "Speaker" if entry.source == "speaker" else "Mic"
        lang = entry.detected_language_name or entry.detected_language_code or "Unknown"
        lines.append(f"### `{ts}` · {src} · {lang}")
        if entry.translations:
            for target_lang, text in entry.translations.items():
                if text:
                    lines.append(f"- **{target_lang}:** {text}")
        lines.append(f"- *Original:* {entry.original_text}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def export_srt(entries: list[CaptionEntry]) -> str:
    """Export captions as SubRip (.srt) subtitle cues."""
    blocks: list[str] = []
    for idx, entry in enumerate(entries, start=1):
        start_s = max(0.0, entry.timestamp_sec)
        if idx < len(entries):
            next_s = max(start_s + 0.5, entries[idx].timestamp_sec)
            end_s = min(start_s + 6.0, next_s)
        else:
            end_s = start_s + 4.0

        start_str = _format_srt_timestamp(start_s)
        end_str = _format_srt_timestamp(end_s)

        text_lines: list[str] = []
        if entry.translations:
            if len(entry.translations) == 1:
                only_val = next(iter(entry.translations.values()))
                if only_val:
                    text_lines.append(only_val)
            else:
                for lang, val in entry.translations.items():
                    if val:
                        text_lines.append(f"[{lang}] {val}")
        if entry.original_text and entry.original_text not in text_lines:
            text_lines.append(entry.original_text)

        blocks.append(f"{idx}\n{start_str} --> {end_str}\n" + "\n".join(text_lines))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def export_json(entries: list[CaptionEntry]) -> str:
    """Export captions as formatted JSON."""
    payload = [
        {
            "id": e.id,
            "timestamp_sec": round(e.timestamp_sec, 3),
            "timestamp": format_timestamp(e.timestamp_sec),
            "created_at": e.created_at,
            "source": e.source,
            "detected_language_code": e.detected_language_code,
            "detected_language_name": e.detected_language_name,
            "speaker_side": e.speaker_side,
            "original_text": e.original_text,
            "translations": e.translations,
            "latency_ms": e.latency_ms,
        }
        for e in entries
    ]
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
