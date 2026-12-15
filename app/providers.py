"""AI transcription & translation providers (Local Offline, Gemini, OpenAI, Custom)."""

from __future__ import annotations

from abc import ABC, abstractmethod
import base64
import json
import re
import time
from typing import Any

import httpx

from app.languages import (
    contains_myanmar,
    get_nllb_code,
    get_whisper_code,
    is_same_language,
    matches_conversation_language,
    resolve_conversation_side,
)
from app.local_engine import (
    LocalInferenceManager,
    get_local_manager,
    is_nllb_ready,
    is_whisper_ready,
)
from app.models import (
    RETIRED_GEMINI_MODELS,
    AppConfig,
    CustomConfig,
    GeminiConfig,
    OpenAIConfig,
    TranscriptionResult,
)

_HALLUCINATION_PHRASES = {
    "thank you.",
    "thank you",
    "thanks for watching.",
    "thanks for watching!",
    "thank you for watching.",
    "thank you for watching!",
    "bye.",
    "bye",
    "you",
    "...",
    ".",
    "subtitles by the amara.org community",
    "amara.org",
    "mbc 뉴스 이덕영입니다",
    "ご視聴ありがとうございました",
    "字幕由amara.org社区提供",
    "謝謝觀看",
    "谢谢观看",
}


def extract_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object from model text, stripping markdown code fences if present."""
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        cleaned = cleaned.strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

    return {}


def is_likely_hallucination(text: str, duration_sec: float = 0.0) -> bool:
    """Filter empty/punctuation-only text and known short-clip STT hallucinations."""
    stripped = (text or "").strip()
    if not stripped:
        return True
    if not re.search(
        r"[\w\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af\u1000-\u109f\u0e00-\u0e7f\u0600-\u06ff]",
        stripped,
    ):
        return True

    norm = re.sub(r"\s+", " ", stripped.lower()).strip()
    if norm in _HALLUCINATION_PHRASES and duration_sec <= 2.2:
        return True
    return False


def _two_way_instructions(two_way_pair: tuple[str, str] | None, focus_pair: bool) -> list[str]:
    if not two_way_pair:
        return []
    lang_a, lang_b = two_way_pair
    lines = [
        f"TWO-WAY CONVERSATION MODE between '{lang_a}' and '{lang_b}':",
        f"- Whoever speaks, detect which language was spoken, transcribe accurately as original_text, AND always fill BOTH keys '{lang_a}' and '{lang_b}' in translations.",
        "- For the side matching the spoken language, place clean natural text in that language; for the opposite side, provide a natural, conversational translation (respecting natural Burmese မြန်မာ and Chinese phrasing).",
    ]
    if focus_pair:
        lines.append(
            f"- Strongly prioritize '{lang_a}' and '{lang_b}' when identifying the spoken language unless clearly another language."
        )
    return lines


def build_multimodal_prompt(
    target_languages: list[str],
    hint_languages: list[str],
    vocabulary: list[str],
    recent_context: list[str],
    two_way_pair: tuple[str, str] | None = None,
    focus_pair: bool = False,
) -> str:
    """Build instruction prompt for single-step audio transcription + translation."""
    targets = target_languages or ["English"]
    target_list = ", ".join(targets)
    parts = [
        "Listen carefully to the audio clip.",
        "1) Detect the spoken language(s) automatically (preserve natural code-switching in the original transcript).",
        "2) If there is NO intelligible human speech (only silence, music, clicks, or background noise), return exactly {\"no_speech\": true}.",
        f"3) Otherwise transcribe verbatim as original_text, and translate accurately and naturally into each target language: [{target_list}].",
        "   For each target language, if the spoken audio is already in that exact language/script variant, keep a clean natural text for it.",
    ]
    parts.extend(_two_way_instructions(two_way_pair, focus_pair))
    if hint_languages and not two_way_pair:
        parts.append(f"Likely spoken languages (hint only, do not force): {', '.join(hint_languages)}.")
    if vocabulary:
        parts.append(f"Preferred terms/names/glossary: {', '.join(vocabulary[:50])}.")
    if recent_context:
        ctx = " | ".join(recent_context[-3:])
        parts.append(f"Recent context for continuity only (do not repeat): {ctx}")

    parts.append(
        "Return ONLY valid JSON with keys: "
        '{"no_speech": false, "detected_language_code": "en", '
        '"detected_language_name": "English", "original_text": "...", '
        '"translations": {"<TargetLanguage>": "..."}}'
    )
    return "\n".join(parts)


def build_translation_prompt(
    original_text: str,
    target_languages: list[str],
    hint_languages: list[str],
    vocabulary: list[str],
    recent_context: list[str],
    detected_language_hint: str = "",
    two_way_pair: tuple[str, str] | None = None,
    focus_pair: bool = False,
) -> str:
    """Build instruction prompt for 2-step text translation from an STT transcript."""
    targets = target_languages or ["English"]
    target_list = ", ".join(targets)
    parts = [
        "Detect the language of the transcript below and translate it accurately and naturally into each target language.",
        f"Target languages: [{target_list}].",
        "Preserve natural meaning, tone, and code-switched proper nouns.",
    ]
    parts.extend(_two_way_instructions(two_way_pair, focus_pair))
    if detected_language_hint:
        parts.append(f"STT language hint: {detected_language_hint}.")
    if hint_languages and not two_way_pair:
        parts.append(f"Likely spoken languages: {', '.join(hint_languages)}.")
    if vocabulary:
        parts.append(f"Glossary terms: {', '.join(vocabulary[:50])}.")
    if recent_context:
        parts.append(f"Recent context (do not translate or repeat): {' | '.join(recent_context[-3:])}")

    parts.append(f"Transcript:\n{original_text}")
    parts.append(
        "Return ONLY valid JSON with keys: "
        '{"no_speech": false, "detected_language_code": "...", '
        '"detected_language_name": "...", "original_text": "...", '
        '"translations": {"<TargetLanguage>": "..."}}'
    )
    return "\n".join(parts)


def ensure_bilingual_translations(
    result: TranscriptionResult,
    two_way_pair: tuple[str, str] | None,
) -> TranscriptionResult:
    """Guarantee both sides of a 2-way pair are populated when speech is detected."""
    if result.no_speech or not result.original_text.strip():
        return result

    if contains_myanmar(result.original_text) and not result.detected_language_code:
        result.detected_language_code = "my"
        result.detected_language_name = result.detected_language_name or "Burmese"

    if not two_way_pair:
        return result

    lang_a, lang_b = two_way_pair
    side = resolve_conversation_side(
        result.detected_language_code,
        result.detected_language_name,
        lang_a,
        lang_b,
        result.original_text,
    )
    if side == "a" and not result.translations.get(lang_a, "").strip():
        result.translations[lang_a] = result.original_text.strip()
    elif side == "b" and not result.translations.get(lang_b, "").strip():
        result.translations[lang_b] = result.original_text.strip()
    return result


def _format_http_error(resp: httpx.Response) -> str:
    msg = ""
    try:
        payload = resp.json()
        if isinstance(payload, dict):
            err = payload.get("error")
            if isinstance(err, dict):
                msg = str(err.get("message") or err.get("status") or "")
            elif isinstance(err, str):
                msg = err
            elif "message" in payload:
                msg = str(payload["message"])
    except Exception:
        pass
    if not msg:
        msg = resp.text.strip()[:280]
    return f"HTTP {resp.status_code}: {msg or resp.reason_phrase}"


def _parse_extra_headers(raw_json: str) -> dict[str, str]:
    if not raw_json or not raw_json.strip():
        return {}
    try:
        obj = json.loads(raw_json)
        if isinstance(obj, dict):
            return {str(k): str(v) for k, v in obj.items() if str(k).strip()}
    except Exception:
        pass
    return {}


def _build_result_from_payload(
    data: dict[str, Any],
    target_languages: list[str],
    latency_ms: int,
    fallback_original: str = "",
    fallback_lang_name: str = "",
    duration_sec: float = 0.0,
    two_way_pair: tuple[str, str] | None = None,
) -> TranscriptionResult:
    if data.get("no_speech") is True:
        return TranscriptionResult(
            no_speech=True,
            detected_language_code="",
            detected_language_name="",
            original_text="",
            translations={},
            latency_ms=latency_ms,
        )

    original = str(data.get("original_text") or fallback_original or "").strip()
    if is_likely_hallucination(original, duration_sec=duration_sec):
        return TranscriptionResult(
            no_speech=True,
            detected_language_code="",
            detected_language_name="",
            original_text="",
            translations={},
            latency_ms=latency_ms,
        )

    lang_code = str(data.get("detected_language_code") or "").strip()
    lang_name = str(data.get("detected_language_name") or fallback_lang_name or "").strip()
    if contains_myanmar(original) and not lang_code:
        lang_code = "my"
        lang_name = lang_name or "Burmese"

    raw_trans = data.get("translations")
    translations: dict[str, str] = {}
    if isinstance(raw_trans, dict):
        lower_map = {str(k).strip().lower(): str(v).strip() for k, v in raw_trans.items() if v is not None}
        for target in target_languages:
            val = raw_trans.get(target)
            if val is None:
                val = lower_map.get(target.strip().lower(), "")
            translations[target] = str(val).strip()
    else:
        for target in target_languages:
            translations[target] = original if is_same_language(lang_code, lang_name, target) else ""

    res = TranscriptionResult(
        no_speech=False,
        detected_language_code=lang_code,
        detected_language_name=lang_name,
        original_text=original,
        translations=translations,
        latency_ms=latency_ms,
    )
    return ensure_bilingual_translations(res, two_way_pair)


class BaseProvider(ABC):
    """Abstract transcription & translation provider."""

    @abstractmethod
    def transcribe_and_translate(
        self,
        wav_bytes: bytes,
        target_languages: list[str],
        hint_languages: list[str],
        vocabulary: list[str],
        recent_context: list[str],
        duration_sec: float = 0.0,
        two_way_pair: tuple[str, str] | None = None,
        focus_pair: bool = False,
    ) -> TranscriptionResult:
        """Transcribe WAV audio and translate into all target_languages."""

    @abstractmethod
    def test_connection(self) -> tuple[bool, str, int]:
        """Verify credentials and endpoint reachability. Returns (ok, message, latency_ms)."""


class GeminiProvider(BaseProvider):
    """Google AI Studio Gemini multimodal audio transcription + translation provider."""

    def __init__(
        self,
        cfg: GeminiConfig,
        extra_headers: dict[str, str] | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.cfg = cfg
        self.extra_headers = extra_headers or {}
        self._transport = transport

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=30.0, transport=self._transport)

    def _endpoint(self, model_override: str | None = None) -> str:
        base = (self.cfg.base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        model = (model_override or self.cfg.model or "gemini-3.5-flash-lite").strip()
        if model.startswith("models/"):
            model = model[len("models/") :]
        return f"{base}/models/{model}:generateContent"

    def _headers(self) -> dict[str, str]:
        headers = {
            "x-goog-api-key": self.cfg.api_key.strip(),
            "Content-Type": "application/json",
        }
        headers.update(self.extra_headers)
        return headers

    @staticmethod
    def _extract_gemini_text(payload: dict[str, Any]) -> str:
        candidates = payload.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            return ""
        content = candidates[0].get("content") or {}
        parts = content.get("parts") or []
        texts = [
            str(p.get("text", ""))
            for p in parts
            if isinstance(p, dict) and p.get("text") and not p.get("thought")
        ]
        return "\n".join(texts).strip()

    @staticmethod
    def _extract_suggested_model(error_text: str, current_model: str) -> str:
        cur = (current_model or "").strip().lower()
        if cur.startswith("models/"):
            cur = cur[len("models/") :]
        for match in re.finditer(r"models/([A-Za-z0-9._-]+)", error_text or ""):
            cand = match.group(1).strip().rstrip(".,;:!?")
            if cand and cand.lower() != cur:
                return cand
        return ""

    def list_models(self) -> list[str]:
        """Query Gemini /models endpoint and return usable generateContent model IDs."""
        if not self.cfg.api_key.strip():
            raise RuntimeError("Gemini API key is not configured.")
        base = (self.cfg.base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        url = f"{base}/models?pageSize=100"
        with self._client() as client:
            resp = client.get(url, headers=self._headers())
            if resp.status_code >= 400:
                raise RuntimeError(_format_http_error(resp))
            payload = resp.json()

        raw_models = payload.get("models") or []
        skip_substrings = ("embedding", "imagen", "veo", "aqa", "tts")
        usable: list[str] = []
        for item in raw_models:
            if not isinstance(item, dict):
                continue
            methods = item.get("supportedGenerationMethods")
            if isinstance(methods, list) and "generateContent" not in methods:
                continue
            name = str(item.get("name") or "").strip()
            if name.startswith("models/"):
                name = name[len("models/") :]
            if not name:
                continue
            low = name.lower()
            if low in RETIRED_GEMINI_MODELS or any(s in low for s in skip_substrings):
                continue
            usable.append(name)

        def _sort_key(m: str) -> tuple[int, str]:
            low = m.lower()
            if low == "gemini-3.5-flash-lite":
                return (0, low)
            if low == "gemini-3.5-flash":
                return (1, low)
            if "flash" in low:
                return (2, low)
            return (3, low)

        return sorted(dict.fromkeys(usable), key=_sort_key)

    def _post_with_404_fallback(self, client: httpx.Client, body: dict[str, Any]) -> httpx.Response:
        active_model = (self.cfg.model or "gemini-3.5-flash-lite").strip()
        if active_model.startswith("models/"):
            active_model = active_model[len("models/") :]
        headers = self._headers()
        resp = client.post(self._endpoint(active_model), headers=headers, json=body)

        if resp.status_code == 400 and "thinking" in resp.text.lower():
            gen_cfg = body.get("generationConfig")
            if isinstance(gen_cfg, dict) and "thinkingConfig" in gen_cfg:
                gen_cfg.pop("thinkingConfig", None)
                resp = client.post(self._endpoint(active_model), headers=headers, json=body)

        if resp.status_code == 404:
            suggested = self._extract_suggested_model(resp.text, active_model)
            if not suggested:
                try:
                    available = self.list_models()
                    if available:
                        suggested = available[0]
                except Exception:
                    suggested = ""
            if suggested and suggested.lower() != active_model.lower():
                self.cfg.model = suggested
                gen_cfg = body.get("generationConfig")
                if isinstance(gen_cfg, dict) and "2.5-flash" not in suggested.lower():
                    gen_cfg.pop("thinkingConfig", None)
                resp = client.post(self._endpoint(suggested), headers=headers, json=body)

        return resp

    def _call_generate(self, parts: list[dict[str, Any]]) -> tuple[dict[str, Any], int]:
        if not self.cfg.api_key.strip():
            raise RuntimeError("Gemini API key is not configured.")

        t0 = time.perf_counter()
        gen_cfg: dict[str, Any] = {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        }
        if "2.5-flash" in self.cfg.model.lower():
            gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}

        body: dict[str, Any] = {
            "contents": [{"parts": parts}],
            "generationConfig": gen_cfg,
        }
        with self._client() as client:
            resp = self._post_with_404_fallback(client, body)
            if resp.status_code >= 400:
                raise RuntimeError(_format_http_error(resp))
            raw_json = resp.json()

        latency_ms = int((time.perf_counter() - t0) * 1000)
        return raw_json, latency_ms

    def transcribe_and_translate(
        self,
        wav_bytes: bytes,
        target_languages: list[str],
        hint_languages: list[str],
        vocabulary: list[str],
        recent_context: list[str],
        duration_sec: float = 0.0,
        two_way_pair: tuple[str, str] | None = None,
        focus_pair: bool = False,
    ) -> TranscriptionResult:
        prompt = build_multimodal_prompt(
            target_languages,
            hint_languages,
            vocabulary,
            recent_context,
            two_way_pair=two_way_pair,
            focus_pair=focus_pair,
        )
        audio_b64 = base64.b64encode(wav_bytes).decode("ascii")
        raw_json, latency_ms = self._call_generate(
            [
                {"text": prompt},
                {"inlineData": {"mimeType": "audio/wav", "data": audio_b64}},
            ]
        )
        text = self._extract_gemini_text(raw_json)
        data = extract_json_object(text)
        if not data:
            return TranscriptionResult(
                no_speech=True,
                detected_language_code="",
                detected_language_name="",
                original_text="",
                translations={},
                latency_ms=latency_ms,
            )

        return _build_result_from_payload(
            data=data,
            target_languages=target_languages,
            latency_ms=latency_ms,
            duration_sec=duration_sec,
            two_way_pair=two_way_pair,
        )

    def translate_text(
        self,
        original_text: str,
        detected_language_hint: str,
        target_languages: list[str],
        hint_languages: list[str],
        vocabulary: list[str],
        recent_context: list[str],
        duration_sec: float = 0.0,
        two_way_pair: tuple[str, str] | None = None,
        focus_pair: bool = False,
    ) -> TranscriptionResult:
        prompt = build_translation_prompt(
            original_text=original_text,
            target_languages=target_languages,
            hint_languages=hint_languages,
            vocabulary=vocabulary,
            recent_context=recent_context,
            detected_language_hint=detected_language_hint,
            two_way_pair=two_way_pair,
            focus_pair=focus_pair,
        )
        raw_json, latency_ms = self._call_generate([{"text": prompt}])
        data = extract_json_object(self._extract_gemini_text(raw_json))
        return _build_result_from_payload(
            data=data,
            target_languages=target_languages,
            latency_ms=latency_ms,
            fallback_original=original_text,
            fallback_lang_name=detected_language_hint,
            duration_sec=duration_sec,
            two_way_pair=two_way_pair,
        )

    def test_connection(self) -> tuple[bool, str, int]:
        if not self.cfg.api_key.strip():
            return False, "Missing Gemini API key.", 0
        t0 = time.perf_counter()
        body = {
            "contents": [{"parts": [{"text": "Reply OK"}]}],
            "generationConfig": {"temperature": 0.0, "maxOutputTokens": 8},
        }
        try:
            with self._client() as client:
                resp = self._post_with_404_fallback(client, body)
            latency_ms = int((time.perf_counter() - t0) * 1000)
            if resp.status_code >= 400:
                return False, _format_http_error(resp), latency_ms
            return True, f"Connected ({self.cfg.model})", latency_ms
        except Exception as exc:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return False, str(exc), latency_ms


def _run_openai_chat_translate(
    client: httpx.Client,
    chat_base_url: str,
    chat_api_key: str,
    chat_model: str,
    original_text: str,
    stt_lang: str,
    target_languages: list[str],
    hint_languages: list[str],
    vocabulary: list[str],
    recent_context: list[str],
    duration_sec: float = 0.0,
    two_way_pair: tuple[str, str] | None = None,
    focus_pair: bool = False,
    extra_headers: dict[str, str] | None = None,
    t0: float | None = None,
) -> TranscriptionResult:
    """Shared OpenAI-compatible chat translation step."""
    start_t = t0 if t0 is not None else time.perf_counter()
    chat_url = f"{chat_base_url.rstrip('/')}/chat/completions"
    chat_headers: dict[str, str] = {"Content-Type": "application/json"}
    if chat_api_key.strip():
        chat_headers["Authorization"] = f"Bearer {chat_api_key.strip()}"
    if extra_headers:
        chat_headers.update(extra_headers)

    trans_prompt = build_translation_prompt(
        original_text=original_text,
        target_languages=target_languages,
        hint_languages=hint_languages,
        vocabulary=vocabulary,
        recent_context=recent_context,
        detected_language_hint=stt_lang,
        two_way_pair=two_way_pair,
        focus_pair=focus_pair,
    )

    chat_body: dict[str, Any] = {
        "model": chat_model.strip(),
        "temperature": 0.1,
        "messages": [
            {
                "role": "system",
                "content": "You are a precise speech translator. Reply only with valid JSON.",
            },
            {"role": "user", "content": trans_prompt},
        ],
        "response_format": {"type": "json_object"},
    }

    c_resp = client.post(chat_url, headers=chat_headers, json=chat_body)
    if c_resp.status_code == 400 and "response_format" in c_resp.text.lower():
        chat_body.pop("response_format", None)
        c_resp = client.post(chat_url, headers=chat_headers, json=chat_body)

    if c_resp.status_code >= 400:
        raise RuntimeError(f"Translation {_format_http_error(c_resp)}")

    c_json = c_resp.json()
    choices = c_json.get("choices") or []
    content = ""
    if choices and isinstance(choices[0], dict):
        msg = choices[0].get("message") or {}
        content = str(msg.get("content") or "").strip()

    parsed = extract_json_object(content)
    latency_ms = int((time.perf_counter() - start_t) * 1000)

    if not parsed:
        fallback_trans = (
            {target_languages[0]: content}
            if len(target_languages) == 1 and content
            else {t: content for t in target_languages}
        )
        res = TranscriptionResult(
            no_speech=False,
            detected_language_code=stt_lang,
            detected_language_name=stt_lang,
            original_text=original_text,
            translations=fallback_trans,
            latency_ms=latency_ms,
        )
        return ensure_bilingual_translations(res, two_way_pair)

    return _build_result_from_payload(
        data=parsed,
        target_languages=target_languages,
        latency_ms=latency_ms,
        fallback_original=original_text,
        fallback_lang_name=stt_lang,
        duration_sec=duration_sec,
        two_way_pair=two_way_pair,
    )


def _run_openai_split(
    client: httpx.Client,
    stt_base_url: str,
    stt_api_key: str,
    stt_model: str,
    chat_base_url: str,
    chat_api_key: str,
    chat_model: str,
    wav_bytes: bytes,
    target_languages: list[str],
    hint_languages: list[str],
    vocabulary: list[str],
    recent_context: list[str],
    duration_sec: float = 0.0,
    two_way_pair: tuple[str, str] | None = None,
    focus_pair: bool = False,
    extra_headers: dict[str, str] | None = None,
) -> TranscriptionResult:
    """Shared 2-step OpenAI-compatible STT + Chat translation workflow."""
    t0 = time.perf_counter()
    headers_extra = extra_headers or {}

    stt_url = f"{stt_base_url.rstrip('/')}/audio/transcriptions"
    stt_headers: dict[str, str] = {}
    if stt_api_key.strip():
        stt_headers["Authorization"] = f"Bearer {stt_api_key.strip()}"
    stt_headers.update(headers_extra)

    prompt_hints: list[str] = []
    if vocabulary:
        prompt_hints.append(", ".join(vocabulary[:40]))
    if recent_context:
        prompt_hints.append(" ".join(recent_context[-2:]))
    stt_prompt = " ".join(prompt_hints).strip()

    use_verbose = "whisper" in stt_model.lower()
    form_data: dict[str, str] = {
        "model": stt_model.strip(),
        "response_format": "verbose_json" if use_verbose else "json",
    }
    if stt_prompt:
        form_data["prompt"] = stt_prompt

    resp = client.post(
        stt_url,
        headers=stt_headers,
        data=form_data,
        files={"file": ("audio.wav", wav_bytes, "audio/wav")},
    )
    if resp.status_code == 400 and form_data["response_format"] == "verbose_json":
        form_data["response_format"] = "json"
        resp = client.post(
            stt_url,
            headers=stt_headers,
            data=form_data,
            files={"file": ("audio.wav", wav_bytes, "audio/wav")},
        )
    if resp.status_code >= 400:
        raise RuntimeError(f"STT {_format_http_error(resp)}")

    stt_json = resp.json()
    original_text = str(stt_json.get("text") or "").strip()
    stt_lang = str(stt_json.get("language") or "").strip()
    if contains_myanmar(original_text) and not stt_lang:
        stt_lang = "my"

    if is_likely_hallucination(original_text, duration_sec=duration_sec):
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return TranscriptionResult(
            no_speech=True,
            detected_language_code="",
            detected_language_name="",
            original_text="",
            translations={},
            latency_ms=latency_ms,
        )

    # Only skip Step 2 when there is a single target language matching STT output
    if (
        not two_way_pair
        and stt_lang
        and len(target_languages) == 1
        and is_same_language(stt_lang, stt_lang, target_languages[0])
    ):
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return TranscriptionResult(
            no_speech=False,
            detected_language_code=stt_lang,
            detected_language_name=stt_lang,
            original_text=original_text,
            translations={target_languages[0]: original_text},
            latency_ms=latency_ms,
        )

    return _run_openai_chat_translate(
        client=client,
        chat_base_url=chat_base_url,
        chat_api_key=chat_api_key,
        chat_model=chat_model,
        original_text=original_text,
        stt_lang=stt_lang,
        target_languages=target_languages,
        hint_languages=hint_languages,
        vocabulary=vocabulary,
        recent_context=recent_context,
        duration_sec=duration_sec,
        two_way_pair=two_way_pair,
        focus_pair=focus_pair,
        extra_headers=headers_extra,
        t0=t0,
    )


def _test_openai_endpoint(
    client: httpx.Client,
    base_url: str,
    api_key: str,
    model: str = "",
    extra_headers: dict[str, str] | None = None,
) -> tuple[bool, str, int]:
    t0 = time.perf_counter()
    headers: dict[str, str] = {}
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    if extra_headers:
        headers.update(extra_headers)
    url = f"{base_url.rstrip('/')}/models"
    try:
        resp = client.get(url, headers=headers)
        latency_ms = int((time.perf_counter() - t0) * 1000)
        if resp.status_code < 400:
            return True, f"Connected ({model or 'OpenAI-compatible'})", latency_ms
        if resp.status_code in (404, 405) and model.strip():
            c_headers = dict(headers)
            c_headers["Content-Type"] = "application/json"
            c_resp = client.post(
                f"{base_url.rstrip('/')}/chat/completions",
                headers=c_headers,
                json={
                    "model": model.strip(),
                    "messages": [{"role": "user", "content": "OK"}],
                    "max_tokens": 4,
                },
            )
            latency_ms = int((time.perf_counter() - t0) * 1000)
            if c_resp.status_code < 400:
                return True, f"Connected ({model})", latency_ms
            return False, _format_http_error(c_resp), latency_ms
        return False, _format_http_error(resp), latency_ms
    except Exception as exc:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return False, str(exc), latency_ms


class OpenAIProvider(BaseProvider):
    """Official OpenAI STT (/audio/transcriptions) + Chat Translation provider."""

    def __init__(
        self,
        cfg: OpenAIConfig,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.cfg = cfg
        self._transport = transport

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=30.0, transport=self._transport)

    def transcribe_and_translate(
        self,
        wav_bytes: bytes,
        target_languages: list[str],
        hint_languages: list[str],
        vocabulary: list[str],
        recent_context: list[str],
        duration_sec: float = 0.0,
        two_way_pair: tuple[str, str] | None = None,
        focus_pair: bool = False,
    ) -> TranscriptionResult:
        if not self.cfg.api_key.strip():
            raise RuntimeError("OpenAI API key is not configured.")
        base = self.cfg.base_url or "https://api.openai.com/v1"
        with self._client() as client:
            return _run_openai_split(
                client=client,
                stt_base_url=base,
                stt_api_key=self.cfg.api_key,
                stt_model=self.cfg.stt_model or "gpt-4o-mini-transcribe",
                chat_base_url=base,
                chat_api_key=self.cfg.api_key,
                chat_model=self.cfg.translate_model or "gpt-4o-mini",
                wav_bytes=wav_bytes,
                target_languages=target_languages,
                hint_languages=hint_languages,
                vocabulary=vocabulary,
                recent_context=recent_context,
                duration_sec=duration_sec,
                two_way_pair=two_way_pair,
                focus_pair=focus_pair,
            )

    def test_connection(self) -> tuple[bool, str, int]:
        if not self.cfg.api_key.strip():
            return False, "Missing OpenAI API key.", 0
        base = self.cfg.base_url or "https://api.openai.com/v1"
        with self._client() as client:
            return _test_openai_endpoint(
                client=client,
                base_url=base,
                api_key=self.cfg.api_key,
                model=self.cfg.translate_model or self.cfg.stt_model,
            )


class CustomProvider(BaseProvider):
    """Flexible Custom API provider supporting OpenAI-split, Audio Chat, and Gemini-compatible."""

    def __init__(
        self,
        cfg: CustomConfig,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.cfg = cfg
        self._transport = transport
        self._extra_headers = _parse_extra_headers(cfg.extra_headers_json)

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=30.0, transport=self._transport)

    def _resolved_chat(self) -> tuple[str, str, str]:
        if self.cfg.use_same_endpoint:
            chat_base = self.cfg.chat_base_url.strip() or self.cfg.stt_base_url.strip()
            chat_key = self.cfg.chat_api_key.strip() or self.cfg.stt_api_key.strip()
        else:
            chat_base = self.cfg.chat_base_url.strip()
            chat_key = self.cfg.chat_api_key.strip()
        chat_model = self.cfg.chat_model.strip() or self.cfg.stt_model.strip()
        return chat_base, chat_key, chat_model

    def transcribe_and_translate(
        self,
        wav_bytes: bytes,
        target_languages: list[str],
        hint_languages: list[str],
        vocabulary: list[str],
        recent_context: list[str],
        duration_sec: float = 0.0,
        two_way_pair: tuple[str, str] | None = None,
        focus_pair: bool = False,
    ) -> TranscriptionResult:
        if not self.cfg.stt_base_url.strip():
            raise RuntimeError("Custom API Base URL is not configured.")

        if self.cfg.mode == "gemini_compat":
            gem = GeminiProvider(
                GeminiConfig(
                    api_key=self.cfg.stt_api_key,
                    base_url=self.cfg.stt_base_url,
                    model=self.cfg.stt_model,
                ),
                extra_headers=self._extra_headers,
                transport=self._transport,
            )
            return gem.transcribe_and_translate(
                wav_bytes=wav_bytes,
                target_languages=target_languages,
                hint_languages=hint_languages,
                vocabulary=vocabulary,
                recent_context=recent_context,
                duration_sec=duration_sec,
                two_way_pair=two_way_pair,
                focus_pair=focus_pair,
            )

        if self.cfg.mode == "openai_audio_chat":
            return self._run_openai_audio_chat(
                wav_bytes=wav_bytes,
                target_languages=target_languages,
                hint_languages=hint_languages,
                vocabulary=vocabulary,
                recent_context=recent_context,
                duration_sec=duration_sec,
                two_way_pair=two_way_pair,
                focus_pair=focus_pair,
            )

        chat_base, chat_key, chat_model = self._resolved_chat()
        if not chat_base:
            raise RuntimeError("Custom Translation Base URL is not configured.")
        with self._client() as client:
            return _run_openai_split(
                client=client,
                stt_base_url=self.cfg.stt_base_url,
                stt_api_key=self.cfg.stt_api_key,
                stt_model=self.cfg.stt_model,
                chat_base_url=chat_base,
                chat_api_key=chat_key,
                chat_model=chat_model,
                wav_bytes=wav_bytes,
                target_languages=target_languages,
                hint_languages=hint_languages,
                vocabulary=vocabulary,
                recent_context=recent_context,
                duration_sec=duration_sec,
                two_way_pair=two_way_pair,
                focus_pair=focus_pair,
                extra_headers=self._extra_headers,
            )

    def _run_openai_audio_chat(
        self,
        wav_bytes: bytes,
        target_languages: list[str],
        hint_languages: list[str],
        vocabulary: list[str],
        recent_context: list[str],
        duration_sec: float = 0.0,
        two_way_pair: tuple[str, str] | None = None,
        focus_pair: bool = False,
    ) -> TranscriptionResult:
        t0 = time.perf_counter()
        url = f"{self.cfg.stt_base_url.rstrip('/')}/chat/completions"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.cfg.stt_api_key.strip():
            headers["Authorization"] = f"Bearer {self.cfg.stt_api_key.strip()}"
        headers.update(self._extra_headers)

        prompt = build_multimodal_prompt(
            target_languages,
            hint_languages,
            vocabulary,
            recent_context,
            two_way_pair=two_way_pair,
            focus_pair=focus_pair,
        )
        audio_b64 = base64.b64encode(wav_bytes).decode("ascii")
        body: dict[str, Any] = {
            "model": self.cfg.stt_model.strip(),
            "temperature": 0.1,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "input_audio",
                            "input_audio": {"data": audio_b64, "format": "wav"},
                        },
                    ],
                }
            ],
            "response_format": {"type": "json_object"},
        }

        with self._client() as client:
            resp = client.post(url, headers=headers, json=body)
            if resp.status_code == 400 and "response_format" in resp.text.lower():
                body.pop("response_format", None)
                resp = client.post(url, headers=headers, json=body)
            if resp.status_code >= 400:
                raise RuntimeError(_format_http_error(resp))
            raw = resp.json()

        latency_ms = int((time.perf_counter() - t0) * 1000)
        choices = raw.get("choices") or []
        content = ""
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            content = str(msg.get("content") or "").strip()
        data = extract_json_object(content)
        if not data:
            return TranscriptionResult(
                no_speech=True,
                detected_language_code="",
                detected_language_name="",
                original_text="",
                translations={},
                latency_ms=latency_ms,
            )
        return _build_result_from_payload(
            data=data,
            target_languages=target_languages,
            latency_ms=latency_ms,
            duration_sec=duration_sec,
            two_way_pair=two_way_pair,
        )

    def test_connection(self) -> tuple[bool, str, int]:
        if not self.cfg.stt_base_url.strip():
            return False, "Missing Custom API Base URL.", 0

        if self.cfg.mode == "gemini_compat":
            gem = GeminiProvider(
                GeminiConfig(
                    api_key=self.cfg.stt_api_key,
                    base_url=self.cfg.stt_base_url,
                    model=self.cfg.stt_model,
                ),
                extra_headers=self._extra_headers,
                transport=self._transport,
            )
            return gem.test_connection()

        with self._client() as client:
            ok1, msg1, lat1 = _test_openai_endpoint(
                client=client,
                base_url=self.cfg.stt_base_url,
                api_key=self.cfg.stt_api_key,
                model=self.cfg.stt_model,
                extra_headers=self._extra_headers,
            )
            if not ok1:
                return False, f"Primary endpoint failed: {msg1}", lat1

            if self.cfg.mode == "openai_split" and not self.cfg.use_same_endpoint:
                chat_base, chat_key, chat_model = self._resolved_chat()
                if not chat_base:
                    return False, "Missing Translation Base URL.", lat1
                ok2, msg2, lat2 = _test_openai_endpoint(
                    client=client,
                    base_url=chat_base,
                    api_key=chat_key,
                    model=chat_model,
                    extra_headers=self._extra_headers,
                )
                total_lat = lat1 + lat2
                if not ok2:
                    return False, f"Translation endpoint failed: {msg2}", total_lat
                return True, "Both endpoints connected", total_lat

            return True, msg1, lat1


class LocalProvider(BaseProvider):
    """Offline Faster-Whisper STT + NLLB-200 (or Cloud Hybrid) translation provider."""

    def __init__(
        self,
        cfg: AppConfig,
        manager: LocalInferenceManager | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.cfg = cfg
        self._manager = manager or get_local_manager()
        self._transport = transport

    def transcribe_and_translate(
        self,
        wav_bytes: bytes,
        target_languages: list[str],
        hint_languages: list[str],
        vocabulary: list[str],
        recent_context: list[str],
        duration_sec: float = 0.0,
        two_way_pair: tuple[str, str] | None = None,
        focus_pair: bool = False,
    ) -> TranscriptionResult:
        t0 = time.perf_counter()

        focus_codes: list[str] = []
        if two_way_pair and focus_pair:
            focus_codes = [get_whisper_code(two_way_pair[0]), get_whisper_code(two_way_pair[1])]
        elif hint_languages:
            focus_codes = [get_whisper_code(h) for h in hint_languages]

        original_text, det_code = self._manager.transcribe(
            wav_bytes=wav_bytes,
            cfg=self.cfg.local,
            focus_codes=focus_codes or None,
            vocabulary=vocabulary,
        )

        if is_likely_hallucination(original_text, duration_sec=duration_sec):
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return TranscriptionResult(
                no_speech=True,
                detected_language_code="",
                detected_language_name="",
                original_text="",
                translations={},
                latency_ms=latency_ms,
            )

        if self.cfg.local.translation_backend == "cloud_hybrid":
            res = self._translate_cloud_hybrid(
                original_text=original_text,
                det_code=det_code,
                target_languages=target_languages,
                hint_languages=hint_languages,
                vocabulary=vocabulary,
                recent_context=recent_context,
                duration_sec=duration_sec,
                two_way_pair=two_way_pair,
                focus_pair=focus_pair,
            )
            res.latency_ms = int((time.perf_counter() - t0) * 1000)
            return ensure_bilingual_translations(res, two_way_pair)

        # Offline NLLB-200 translation
        src_nllb = get_nllb_code(det_code, fallback_text=original_text)
        translations: dict[str, str] = {}
        for idx, target in enumerate(target_languages):
            other = ""
            if two_way_pair and len(two_way_pair) == 2:
                other = two_way_pair[1] if target == two_way_pair[0] else two_way_pair[0]
                is_spoken_target = matches_conversation_language(
                    det_code, det_code, target, other_lang=other, text=original_text
                )
            else:
                is_spoken_target = is_same_language(det_code, det_code, target)

            if is_spoken_target:
                translations[target] = original_text
            else:
                tgt_nllb = get_nllb_code(target)
                translations[target] = self._manager.translate_nllb(
                    original_text, self.cfg.local, src_nllb, tgt_nllb
                )

        latency_ms = int((time.perf_counter() - t0) * 1000)
        res = TranscriptionResult(
            no_speech=False,
            detected_language_code=det_code,
            detected_language_name=det_code,
            original_text=original_text,
            translations=translations,
            latency_ms=latency_ms,
        )
        return ensure_bilingual_translations(res, two_way_pair)

    def _translate_cloud_hybrid(
        self,
        original_text: str,
        det_code: str,
        target_languages: list[str],
        hint_languages: list[str],
        vocabulary: list[str],
        recent_context: list[str],
        duration_sec: float,
        two_way_pair: tuple[str, str] | None,
        focus_pair: bool,
    ) -> TranscriptionResult:
        hybrid = self.cfg.local.hybrid_provider
        if hybrid == "gemini":
            gem = GeminiProvider(self.cfg.gemini, transport=self._transport)
            return gem.translate_text(
                original_text=original_text,
                detected_language_hint=det_code,
                target_languages=target_languages,
                hint_languages=hint_languages,
                vocabulary=vocabulary,
                recent_context=recent_context,
                duration_sec=duration_sec,
                two_way_pair=two_way_pair,
                focus_pair=focus_pair,
            )
        if hybrid == "openai":
            if not self.cfg.openai.api_key.strip():
                raise RuntimeError("OpenAI API key is not configured for hybrid translation.")
            base = self.cfg.openai.base_url or "https://api.openai.com/v1"
            with httpx.Client(timeout=30.0, transport=self._transport) as client:
                return _run_openai_chat_translate(
                    client=client,
                    chat_base_url=base,
                    chat_api_key=self.cfg.openai.api_key,
                    chat_model=self.cfg.openai.translate_model or "gpt-4o-mini",
                    original_text=original_text,
                    stt_lang=det_code,
                    target_languages=target_languages,
                    hint_languages=hint_languages,
                    vocabulary=vocabulary,
                    recent_context=recent_context,
                    duration_sec=duration_sec,
                    two_way_pair=two_way_pair,
                    focus_pair=focus_pair,
                )

        # Custom hybrid
        cust = CustomProvider(self.cfg.custom, transport=self._transport)
        if cust.cfg.mode == "gemini_compat":
            gem = GeminiProvider(
                GeminiConfig(
                    api_key=cust.cfg.stt_api_key,
                    base_url=cust.cfg.stt_base_url,
                    model=cust.cfg.stt_model,
                ),
                extra_headers=cust._extra_headers,
                transport=self._transport,
            )
            return gem.translate_text(
                original_text=original_text,
                detected_language_hint=det_code,
                target_languages=target_languages,
                hint_languages=hint_languages,
                vocabulary=vocabulary,
                recent_context=recent_context,
                duration_sec=duration_sec,
                two_way_pair=two_way_pair,
                focus_pair=focus_pair,
            )

        chat_base, chat_key, chat_model = cust._resolved_chat()
        if not chat_base:
            raise RuntimeError("Custom Translation Base URL is not configured for hybrid mode.")
        with httpx.Client(timeout=30.0, transport=self._transport) as client:
            return _run_openai_chat_translate(
                client=client,
                chat_base_url=chat_base,
                chat_api_key=chat_key,
                chat_model=chat_model,
                original_text=original_text,
                stt_lang=det_code,
                target_languages=target_languages,
                hint_languages=hint_languages,
                vocabulary=vocabulary,
                recent_context=recent_context,
                duration_sec=duration_sec,
                two_way_pair=two_way_pair,
                focus_pair=focus_pair,
                extra_headers=cust._extra_headers,
            )

    def test_connection(self) -> tuple[bool, str, int]:
        t0 = time.perf_counter()
        w_ok, w_dir, w_msg = is_whisper_ready(self.cfg.local)
        if not w_ok:
            return False, f"Whisper ({self.cfg.local.whisper_size}): {w_msg} at {w_dir}", 0

        if self.cfg.local.translation_backend == "nllb":
            n_ok, n_dir, n_msg = is_nllb_ready(self.cfg.local)
            if not n_ok:
                return False, f"NLLB-200 translator: {n_msg} at {n_dir}", 0
            lat = int((time.perf_counter() - t0) * 1000)
            return True, f"Offline Ready (Whisper {self.cfg.local.whisper_size} + NLLB-200)", lat

        # Hybrid cloud check
        sub_cfg = AppConfig(
            active_provider=self.cfg.local.hybrid_provider,
            gemini=self.cfg.gemini,
            openai=self.cfg.openai,
            custom=self.cfg.custom,
        )
        ok, msg, lat = create_provider(sub_cfg).test_connection()
        if not ok:
            return False, f"Whisper ready, but cloud translator failed: {msg}", lat
        return True, f"Hybrid Ready (Whisper {self.cfg.local.whisper_size} + {msg})", lat


def create_provider(config: AppConfig) -> BaseProvider:
    """Instantiate the active provider from AppConfig."""
    if config.active_provider == "local":
        return LocalProvider(config)
    if config.active_provider == "openai":
        return OpenAIProvider(config.openai)
    if config.active_provider == "custom":
        return CustomProvider(config.custom)
    return GeminiProvider(config.gemini)


def is_provider_configured(config: AppConfig) -> tuple[bool, str]:
    """Return (configured, concise_status_or_reason) for UI badges and start checks."""
    p = config.active_provider
    if p == "local":
        w_ok, _, _ = is_whisper_ready(config.local)
        if not w_ok:
            return False, f"Download Local Whisper ({config.local.whisper_size})"
        if config.local.translation_backend == "nllb":
            n_ok, _, _ = is_nllb_ready(config.local)
            if not n_ok:
                return False, "Download NLLB-200 Offline Translator"
            return True, f"Offline · Whisper {config.local.whisper_size} + NLLB"
        hybrid_cfg = AppConfig(
            active_provider=config.local.hybrid_provider,
            gemini=config.gemini,
            openai=config.openai,
            custom=config.custom,
        )
        h_ok, h_msg = is_provider_configured(hybrid_cfg)
        if not h_ok:
            return False, h_msg
        return True, f"Hybrid · Whisper {config.local.whisper_size}"
    if p == "gemini":
        if not config.gemini.api_key.strip():
            return False, "Set Gemini API key"
        return True, f"Gemini · {config.gemini.model}"
    if p == "openai":
        if not config.openai.api_key.strip():
            return False, "Set OpenAI API key"
        return True, f"OpenAI · {config.openai.stt_model}"
    if not config.custom.stt_base_url.strip():
        return False, "Set Custom Base URL"
    model = config.custom.chat_model or config.custom.stt_model or "Custom"
    return True, f"Custom · {model}"
