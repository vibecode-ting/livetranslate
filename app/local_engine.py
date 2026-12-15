"""Offline Faster-Whisper + CTranslate2 NLLB-200 model management and inference."""

from __future__ import annotations

import io
import os
from pathlib import Path
import re
import threading
from typing import Any, Callable
import wave

import httpx
import numpy as np

from app.audio_capture import resample_to_16k_mono
from app.languages import contains_myanmar
from app.models import LocalModelConfig
from app.paths import get_models_dir

WHISPER_MODELS: dict[str, dict[str, str]] = {
    "tiny": {
        "repo": "Systran/faster-whisper-tiny",
        "folder": "whisper-tiny",
        "approx": "75 MB",
        "label": "Tiny (~75 MB · Fastest)",
    },
    "base": {
        "repo": "Systran/faster-whisper-base",
        "folder": "whisper-base",
        "approx": "145 MB",
        "label": "Base (~145 MB · Fast)",
    },
    "small": {
        "repo": "Systran/faster-whisper-small",
        "folder": "whisper-small",
        "approx": "465 MB",
        "label": "Small (~465 MB · Recommended for Burmese & Chinese)",
    },
    "medium": {
        "repo": "Systran/faster-whisper-medium",
        "folder": "whisper-medium",
        "approx": "1.5 GB",
        "label": "Medium (~1.5 GB · High Accuracy)",
    },
    "large-v3-turbo": {
        "repo": "deepdml/faster-whisper-large-v3-turbo-ct2",
        "folder": "whisper-large-v3-turbo",
        "approx": "810 MB",
        "label": "Large-v3-Turbo (~810 MB · Best Quality)",
    },
}

NLLB_MODEL: dict[str, str] = {
    "repo": "JustFrederik/nllb-200-distilled-600M-ct2-int8",
    "folder": "nllb-200-distilled-600M-int8",
    "approx": "620 MB",
    "label": "NLLB-200 600M INT8 (~620 MB · Offline 200-Language Translator)",
}

_FLORES_TAG_RE = re.compile(r"^[a-z]{3}_[A-Z][a-z]{3}$")


def resolve_whisper_dir(cfg: LocalModelConfig) -> Path:
    """Resolve the local directory for the selected Faster-Whisper model."""
    if cfg.whisper_size == "custom" and cfg.custom_whisper_path.strip():
        return Path(cfg.custom_whisper_path.strip())
    info = WHISPER_MODELS.get(cfg.whisper_size, WHISPER_MODELS["small"])
    return get_models_dir() / info["folder"]


def resolve_nllb_dir(cfg: LocalModelConfig) -> Path:
    """Resolve the local directory for the NLLB-200 CTranslate2 model."""
    if cfg.custom_nllb_path.strip():
        return Path(cfg.custom_nllb_path.strip())
    return get_models_dir() / NLLB_MODEL["folder"]


def is_whisper_ready(cfg: LocalModelConfig) -> tuple[bool, Path, str]:
    """Check whether required Faster-Whisper files exist locally."""
    d = resolve_whisper_dir(cfg)
    if not d.exists():
        return False, d, "Not downloaded"
    missing = [f for f in ("model.bin", "config.json") if not (d / f).is_file()]
    if missing:
        return False, d, f"Incomplete (missing {', '.join(missing)})"
    return True, d, "Ready"


def is_nllb_ready(cfg: LocalModelConfig) -> tuple[bool, Path, str]:
    """Check whether required NLLB-200 CTranslate2 + SentencePiece files exist locally."""
    d = resolve_nllb_dir(cfg)
    if not d.exists():
        return False, d, "Not downloaded"
    required = ("model.bin", "sentencepiece.bpe.model", "shared_vocabulary.txt")
    missing = [f for f in required if not (d / f).is_file()]
    if missing:
        return False, d, f"Incomplete (missing {', '.join(missing)})"
    return True, d, "Ready"


def download_hf_repo(
    repo_id: str,
    dest_dir: Path,
    progress_cb: Callable[[int, int, str], None] | None = None,
    cancel_event: threading.Event | None = None,
    transport: httpx.BaseTransport | None = None,
) -> Path:
    """Download a Hugging Face model repo directly via httpx without symlinks or tqdm."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    api_url = f"https://huggingface.co/api/models/{repo_id}"

    with httpx.Client(
        timeout=httpx.Timeout(60.0, connect=20.0),
        follow_redirects=True,
        transport=transport,
    ) as client:
        resp = client.get(api_url)
        resp.raise_for_status()
        meta = resp.json()
        siblings = meta.get("siblings") or []

        files: list[tuple[str, int]] = []
        for item in siblings:
            if not isinstance(item, dict):
                continue
            rname = str(item.get("rfilename") or "").strip()
            if not rname:
                continue
            if rname in (".gitattributes", "README.md") or rname.startswith("."):
                continue
            size_hint = int(item.get("size") or 0)
            if size_hint <= 0:
                try:
                    head_r = client.head(f"https://huggingface.co/{repo_id}/resolve/main/{rname}")
                    if head_r.status_code < 400:
                        size_hint = int(head_r.headers.get("content-length") or 0)
                except Exception:
                    size_hint = 0
            files.append((rname, size_hint))

        if not files:
            raise RuntimeError(f"No downloadable model files found in {repo_id}")

        total_bytes = sum(sz for _, sz in files)
        downloaded_bytes = 0

        for rname, expected_size in files:
            if cancel_event and cancel_event.is_set():
                raise RuntimeError("Download cancelled.")

            target_file = dest_dir / rname
            target_file.parent.mkdir(parents=True, exist_ok=True)

            if target_file.is_file():
                existing_sz = target_file.stat().st_size
                if existing_sz > 0 and (expected_size <= 0 or existing_sz >= expected_size):
                    downloaded_bytes += existing_sz
                    if progress_cb:
                        progress_cb(downloaded_bytes, max(total_bytes, downloaded_bytes), rname)
                    continue

            part_file = target_file.with_name(target_file.name + ".part")
            url = f"https://huggingface.co/{repo_id}/resolve/main/{rname}"
            try:
                with client.stream("GET", url) as stream_resp:
                    stream_resp.raise_for_status()
                    if expected_size <= 0:
                        hdr_len = int(stream_resp.headers.get("content-length") or 0)
                        if hdr_len > 0:
                            total_bytes += hdr_len
                    with open(part_file, "wb") as out_f:
                        for chunk in stream_resp.iter_bytes(chunk_size=131072):
                            if cancel_event and cancel_event.is_set():
                                raise RuntimeError("Download cancelled.")
                            if chunk:
                                out_f.write(chunk)
                                downloaded_bytes += len(chunk)
                                if progress_cb:
                                    progress_cb(
                                        downloaded_bytes,
                                        max(total_bytes, downloaded_bytes),
                                        rname,
                                    )
                os.replace(part_file, target_file)
            except Exception:
                part_file.unlink(missing_ok=True)
                raise

    return dest_dir


def wav_bytes_to_float32_16k(wav_bytes: bytes) -> np.ndarray:
    """Decode WAV bytes directly into a 16 kHz mono float32 array without FFmpeg."""
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())

    if not raw:
        return np.zeros(0, dtype=np.float32)

    if sampwidth == 2:
        return resample_to_16k_mono(raw, channels=channels, sample_rate=sample_rate, is_float32=False)
    if sampwidth == 4:
        arr = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
        return resample_to_16k_mono(
            arr.tobytes(),
            channels=channels,
            sample_rate=sample_rate,
            is_float32=True,
        )
    if sampwidth == 1:
        arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        return resample_to_16k_mono(
            arr.tobytes(),
            channels=channels,
            sample_rate=sample_rate,
            is_float32=True,
        )
    raise ValueError(f"Unsupported WAV sample width: {sampwidth}")


class LocalInferenceManager:
    """Thread-safe lazy loader and inference runner for Whisper + NLLB-200."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._whisper_key: tuple[str, int] | None = None
        self._whisper_model: Any = None
        self._nllb_key: tuple[str, int] | None = None
        self._nllb_translator: Any = None
        self._nllb_sp: Any = None

    def unload(self) -> None:
        with self._lock:
            self._whisper_key = None
            self._whisper_model = None
            self._nllb_key = None
            self._nllb_translator = None
            self._nllb_sp = None

    def _get_whisper(self, cfg: LocalModelConfig) -> Any:
        ready, model_dir, reason = is_whisper_ready(cfg)
        if not ready:
            raise RuntimeError(
                f"Local Whisper model is not ready ({reason}) at {model_dir}. "
                "Open 'Local Models' to download it."
            )
        threads = max(1, int(cfg.cpu_threads))
        key = (str(model_dir), threads)
        if self._whisper_model is not None and self._whisper_key == key:
            return self._whisper_model

        from faster_whisper import WhisperModel

        model = WhisperModel(
            str(model_dir),
            device="cpu",
            compute_type="int8",
            cpu_threads=threads,
            local_files_only=True,
        )
        self._whisper_model = model
        self._whisper_key = key
        return model

    def _get_nllb(self, cfg: LocalModelConfig) -> tuple[Any, Any]:
        ready, model_dir, reason = is_nllb_ready(cfg)
        if not ready:
            raise RuntimeError(
                f"Local NLLB-200 translator is not ready ({reason}) at {model_dir}. "
                "Open 'Local Models' to download it."
            )
        threads = max(1, int(cfg.cpu_threads))
        key = (str(model_dir), threads)
        if (
            self._nllb_translator is not None
            and self._nllb_sp is not None
            and self._nllb_key == key
        ):
            return self._nllb_translator, self._nllb_sp

        import ctranslate2
        import sentencepiece as spm

        translator = ctranslate2.Translator(
            str(model_dir),
            device="cpu",
            compute_type="int8",
            intra_threads=threads,
        )
        sp = spm.SentencePieceProcessor()
        sp.load(str(model_dir / "sentencepiece.bpe.model"))

        self._nllb_translator = translator
        self._nllb_sp = sp
        self._nllb_key = key
        return translator, sp

    def transcribe(
        self,
        wav_bytes: bytes,
        cfg: LocalModelConfig,
        focus_codes: list[str] | None = None,
        vocabulary: list[str] | None = None,
    ) -> tuple[str, str]:
        """Transcribe WAV bytes locally and return (original_text, detected_lang_code)."""
        audio = wav_bytes_to_float32_16k(wav_bytes)
        if audio.size == 0:
            return "", ""

        initial_prompt = ", ".join((vocabulary or [])[:40]).strip() or None
        dedup_codes = list(dict.fromkeys([c for c in (focus_codes or []) if c]))
        beam = max(1, int(cfg.beam_size))

        with self._lock:
            model = self._get_whisper(cfg)

            forced_lang = dedup_codes[0] if len(dedup_codes) == 1 else None
            segments, info = model.transcribe(
                audio,
                beam_size=beam,
                language=forced_lang,
                vad_filter=False,
                condition_on_previous_text=False,
                initial_prompt=initial_prompt,
            )
            seg_list = list(segments)
            det_lang = str(getattr(info, "language", "") or forced_lang or "").strip().lower()

            # Pair Rescue for low-resource languages (e.g. Burmese vs Thai/Lao/English)
            if len(dedup_codes) >= 2 and det_lang not in dedup_codes:
                raw_probs = getattr(info, "all_language_probs", None) or []
                probs = dict(raw_probs) if raw_probs else {}
                best_code = max(dedup_codes, key=lambda c: float(probs.get(c, 0.0)))
                if float(probs.get(best_code, 0.0)) >= 0.015:
                    segments2, _ = model.transcribe(
                        audio,
                        beam_size=beam,
                        language=best_code,
                        vad_filter=False,
                        condition_on_previous_text=False,
                        initial_prompt=initial_prompt,
                    )
                    seg2_list = list(segments2)
                    text2 = " ".join(s.text.strip() for s in seg2_list if s.text).strip()
                    if text2:
                        seg_list = seg2_list
                        det_lang = best_code

        text = " ".join(s.text.strip() for s in seg_list if getattr(s, "text", "")).strip()
        if contains_myanmar(text):
            det_lang = "my"
        return text, det_lang

    def translate_nllb(
        self,
        text: str,
        cfg: LocalModelConfig,
        src_nllb: str,
        tgt_nllb: str,
    ) -> str:
        """Translate text offline using CTranslate2 NLLB-200 INT8."""
        cleaned = (text or "").strip()
        if not cleaned or src_nllb == tgt_nllb:
            return cleaned

        beam = max(1, int(cfg.beam_size))
        with self._lock:
            translator, sp = self._get_nllb(cfg)
            pieces = sp.encode_as_pieces(cleaned)
            source_tokens = [src_nllb] + pieces + ["</s>"]
            results = translator.translate_batch(
                [source_tokens],
                target_prefix=[[tgt_nllb]],
                beam_size=beam,
                max_decoding_length=256,
            )

        if not results or not results[0].hypotheses:
            return ""

        hyp = results[0].hypotheses[0]
        skip = {"<s>", "</s>", "<pad>", "<unk>", src_nllb, tgt_nllb}
        out_tokens = [
            tok for tok in hyp if tok not in skip and not _FLORES_TAG_RE.match(tok)
        ]
        return str(sp.decode_pieces(out_tokens)).strip()


_GLOBAL_MANAGER = LocalInferenceManager()


def get_local_manager() -> LocalInferenceManager:
    """Return the shared thread-safe LocalInferenceManager instance."""
    return _GLOBAL_MANAGER
