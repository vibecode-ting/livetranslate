"""Core dataclasses for configuration, local models, audio devices, and captions."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class LocalModelConfig:
    """Configuration for offline Faster-Whisper + NLLB-200 (or hybrid) engine."""

    whisper_size: str = "small"  # "tiny" | "base" | "small" | "medium" | "large-v3-turbo" | "custom"
    custom_whisper_path: str = ""
    translation_backend: str = "nllb"  # "nllb" | "cloud_hybrid"
    hybrid_provider: str = "gemini"  # "gemini" | "openai" | "custom"
    custom_nllb_path: str = ""
    cpu_threads: int = 4
    beam_size: int = 2

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> LocalModelConfig:
        if not isinstance(data, dict):
            return cls()
        w_size = str(data.get("whisper_size", "small"))
        if w_size not in ("tiny", "base", "small", "medium", "large-v3-turbo", "custom"):
            w_size = "small"
        t_back = str(data.get("translation_backend", "nllb"))
        if t_back not in ("nllb", "cloud_hybrid"):
            t_back = "nllb"
        h_prov = str(data.get("hybrid_provider", "gemini"))
        if h_prov not in ("gemini", "openai", "custom"):
            h_prov = "gemini"
        return cls(
            whisper_size=w_size,
            custom_whisper_path=str(data.get("custom_whisper_path", "")),
            translation_backend=t_back,
            hybrid_provider=h_prov,
            custom_nllb_path=str(data.get("custom_nllb_path", "")),
            cpu_threads=max(1, min(16, int(data.get("cpu_threads", 4)))),
            beam_size=max(1, min(5, int(data.get("beam_size", 2)))),
        )


RETIRED_GEMINI_MODELS: set[str] = {
    "gemini-1.5-flash",
    "gemini-1.5-pro",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.5-pro",
}


@dataclass
class GeminiConfig:
    """Configuration for Google AI Studio Gemini API."""

    api_key: str = ""
    base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    model: str = "gemini-3.5-flash-lite"

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> GeminiConfig:
        if not isinstance(data, dict):
            return cls()
        raw_model = str(data.get("model", "gemini-3.5-flash-lite")).strip()
        if raw_model.startswith("models/"):
            raw_model = raw_model[len("models/") :]
        if not raw_model or raw_model.lower() in RETIRED_GEMINI_MODELS:
            raw_model = "gemini-3.5-flash-lite"
        return cls(
            api_key=str(data.get("api_key", "")),
            base_url=str(
                data.get(
                    "base_url",
                    "https://generativelanguage.googleapis.com/v1beta",
                )
            ),
            model=raw_model,
        )


@dataclass
class OpenAIConfig:
    """Configuration for OpenAI audio transcription and translation APIs."""

    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"
    stt_model: str = "gpt-4o-mini-transcribe"
    translate_model: str = "gpt-4o-mini"

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> OpenAIConfig:
        if not isinstance(data, dict):
            return cls()
        return cls(
            api_key=str(data.get("api_key", "")),
            base_url=str(data.get("base_url", "https://api.openai.com/v1")),
            stt_model=str(data.get("stt_model", "gpt-4o-mini-transcribe")),
            translate_model=str(data.get("translate_model", "gpt-4o-mini")),
        )


@dataclass
class CustomConfig:
    """Configuration for custom OpenAI-compatible or Gemini-compatible endpoints."""

    mode: str = "openai_split"  # "openai_split" | "openai_audio_chat" | "gemini_compat"
    stt_base_url: str = ""
    stt_api_key: str = ""
    stt_model: str = "whisper-large-v3-turbo"
    use_same_endpoint: bool = True
    chat_base_url: str = ""
    chat_api_key: str = ""
    chat_model: str = ""
    extra_headers_json: str = "{}"

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> CustomConfig:
        if not isinstance(data, dict):
            return cls()
        mode = str(data.get("mode", "openai_split"))
        if mode not in ("openai_split", "openai_audio_chat", "gemini_compat"):
            mode = "openai_split"
        return cls(
            mode=mode,
            stt_base_url=str(data.get("stt_base_url", "")),
            stt_api_key=str(data.get("stt_api_key", "")),
            stt_model=str(data.get("stt_model", "whisper-large-v3-turbo")),
            use_same_endpoint=bool(data.get("use_same_endpoint", True)),
            chat_base_url=str(data.get("chat_base_url", "")),
            chat_api_key=str(data.get("chat_api_key", "")),
            chat_model=str(data.get("chat_model", "")),
            extra_headers_json=str(data.get("extra_headers_json", "{}")),
        )


@dataclass
class AudioConfig:
    """Audio capture and voice activity detection (VAD) parameters."""

    capture_speaker: bool = True
    speaker_device_name: str = ""
    capture_mic: bool = True
    mic_device_name: str = ""
    vad_threshold: float = 0.015
    silence_ms: int = 750
    min_speech_ms: int = 350
    max_chunk_ms: int = 7500

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> AudioConfig:
        if not isinstance(data, dict):
            return cls()
        return cls(
            capture_speaker=bool(data.get("capture_speaker", True)),
            speaker_device_name=str(data.get("speaker_device_name", "")),
            capture_mic=bool(data.get("capture_mic", True)),
            mic_device_name=str(data.get("mic_device_name", "")),
            vad_threshold=float(data.get("vad_threshold", 0.015)),
            silence_ms=int(data.get("silence_ms", 750)),
            min_speech_ms=int(data.get("min_speech_ms", 350)),
            max_chunk_ms=int(data.get("max_chunk_ms", 7500)),
        )


@dataclass
class CaptionStyleConfig:
    """Presentation and window state for main and floating caption windows."""

    floating_enabled: bool = True
    always_on_top: bool = True
    opacity: float = 0.92
    font_size: int = 22
    show_original: bool = True
    show_source_badge: bool = True
    floating_geometry: list[int] | None = None
    main_geometry: list[int] | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> CaptionStyleConfig:
        if not isinstance(data, dict):
            return cls()

        def _parse_geom(val: Any) -> list[int] | None:
            if isinstance(val, list) and len(val) == 4:
                try:
                    return [int(x) for x in val]
                except (TypeError, ValueError):
                    return None
            return None

        return cls(
            floating_enabled=bool(data.get("floating_enabled", True)),
            always_on_top=bool(data.get("always_on_top", True)),
            opacity=min(1.0, max(0.35, float(data.get("opacity", 0.92)))),
            font_size=min(40, max(14, int(data.get("font_size", 22)))),
            show_original=bool(data.get("show_original", True)),
            show_source_badge=bool(data.get("show_source_badge", True)),
            floating_geometry=_parse_geom(data.get("floating_geometry")),
            main_geometry=_parse_geom(data.get("main_geometry")),
        )


@dataclass
class AppConfig:
    """Top-level persistent application configuration."""

    ui_language: str = "en"  # "en" | "my" | "zh_cn" | "zh_tw"
    translation_mode: str = "two_way"  # "two_way" | "multi"
    lang_a: str = "မြန်မာ (Burmese)"
    lang_b: str = "简体中文"
    focus_pair_languages: bool = True
    active_provider: str = "gemini"  # "local" | "gemini" | "openai" | "custom"
    target_languages: list[str] = field(default_factory=lambda: ["မြန်မာ (Burmese)", "简体中文"])
    hint_languages: list[str] = field(default_factory=list)
    vocabulary: list[str] = field(default_factory=list)
    send_context: bool = True
    local: LocalModelConfig = field(default_factory=LocalModelConfig)
    gemini: GeminiConfig = field(default_factory=GeminiConfig)
    openai: OpenAIConfig = field(default_factory=OpenAIConfig)
    custom: CustomConfig = field(default_factory=CustomConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    style: CaptionStyleConfig = field(default_factory=CaptionStyleConfig)

    def effective_target_languages(self) -> list[str]:
        if self.translation_mode == "two_way":
            pair = [x.strip() for x in (self.lang_a, self.lang_b) if x.strip()]
            return list(dict.fromkeys(pair)) or ["English"]
        return list(self.target_languages) or ["English"]

    def effective_hint_languages(self) -> list[str]:
        if self.translation_mode == "two_way":
            pair = [x.strip() for x in (self.lang_a, self.lang_b) if x.strip()]
            return list(dict.fromkeys(pair))
        return list(self.hint_languages)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> AppConfig:
        if not isinstance(data, dict):
            return cls()

        ui_lang = str(data.get("ui_language", "en"))
        if ui_lang not in ("en", "my", "zh_cn", "zh_tw"):
            ui_lang = "en"

        t_mode = str(data.get("translation_mode", "two_way"))
        if t_mode not in ("two_way", "multi"):
            t_mode = "two_way"

        active_provider = str(data.get("active_provider", "gemini"))
        if active_provider not in ("local", "gemini", "openai", "custom"):
            active_provider = "gemini"

        raw_targets = data.get("target_languages", ["မြန်မာ (Burmese)", "简体中文"])
        targets = (
            [str(x).strip() for x in raw_targets if str(x).strip()]
            if isinstance(raw_targets, list)
            else ["မြန်မာ (Burmese)", "简体中文"]
        )
        if not targets:
            targets = ["English"]

        raw_hints = data.get("hint_languages", [])
        hints = (
            [str(x).strip() for x in raw_hints if str(x).strip()]
            if isinstance(raw_hints, list)
            else []
        )

        raw_vocab = data.get("vocabulary", [])
        vocab = (
            [str(x).strip() for x in raw_vocab if str(x).strip()]
            if isinstance(raw_vocab, list)
            else []
        )

        return cls(
            ui_language=ui_lang,
            translation_mode=t_mode,
            lang_a=str(data.get("lang_a", "မြန်မာ (Burmese)")),
            lang_b=str(data.get("lang_b", "简体中文")),
            focus_pair_languages=bool(data.get("focus_pair_languages", True)),
            active_provider=active_provider,
            target_languages=targets,
            hint_languages=hints,
            vocabulary=vocab,
            send_context=bool(data.get("send_context", True)),
            local=LocalModelConfig.from_dict(data.get("local")),
            gemini=GeminiConfig.from_dict(data.get("gemini")),
            openai=OpenAIConfig.from_dict(data.get("openai")),
            custom=CustomConfig.from_dict(data.get("custom")),
            audio=AudioConfig.from_dict(data.get("audio")),
            style=CaptionStyleConfig.from_dict(data.get("style")),
        )


@dataclass
class AudioDeviceInfo:
    """Describes an available Windows audio input or loopback output device."""

    index: int
    name: str
    is_loopback: bool
    sample_rate: int
    channels: int
    is_default: bool = False


@dataclass
class TranscriptionResult:
    """Structured result returned by a transcription + translation provider."""

    no_speech: bool
    detected_language_code: str
    detected_language_name: str
    original_text: str
    translations: dict[str, str]
    latency_ms: int


@dataclass
class CaptionEntry:
    """Single confirmed caption entry displayed in the UI and exported."""

    id: int
    timestamp_sec: float
    created_at: str
    source: str  # "speaker" | "mic"
    detected_language_code: str
    detected_language_name: str
    original_text: str
    translations: dict[str, str]
    latency_ms: int
    speaker_side: str = "other"  # "a" | "b" | "other"
