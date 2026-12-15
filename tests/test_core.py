"""Automated unit and headless PyQt6 smoke tests for LiveTranslate."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock
import wave

import httpx
import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QApplication

from app.audio_capture import VADSegmenter, float32_to_wav_bytes, resample_to_16k_mono
from app.config_store import ConfigStore, export_json, export_md, export_srt, export_txt
from app.i18n import tr
from app.icon_gen import save_ico
from app.languages import (
    contains_myanmar,
    get_language_badge,
    get_nllb_code,
    get_whisper_code,
    is_same_language,
    resolve_conversation_side,
)
from app.models import (
    AppConfig,
    CaptionEntry,
    CustomConfig,
    GeminiConfig,
    LocalModelConfig,
    OpenAIConfig,
)
from app.providers import (
    CustomProvider,
    GeminiProvider,
    LocalProvider,
    OpenAIProvider,
    build_multimodal_prompt,
)
from app.ui.floating_window import FloatingCaptionsWindow
from app.ui.local_models_dialog import LocalModelsDialog
from app.ui.main_window import MainWindow
from app.ui.settings_dialog import SettingsDialog
from app.ui.styles import apply_light_palette


def _make_tone(freq_hz: float, duration_sec: float, rate: int = 16000, amp: float = 0.25) -> np.ndarray:
    t = np.arange(int(rate * duration_sec), dtype=np.float32) / rate
    return (amp * np.sin(2.0 * np.pi * freq_hz * t)).astype(np.float32)


class AudioAndVADTests(unittest.TestCase):
    def test_resample_48k_stereo_and_wav_encoding(self) -> None:
        rate = 48000
        dur = 0.5
        t = np.arange(int(rate * dur), dtype=np.float32) / rate
        left = 0.2 * np.sin(2.0 * np.pi * 440.0 * t)
        right = 0.2 * np.sin(2.0 * np.pi * 440.0 * t)
        stereo = np.stack([left, right], axis=1).reshape(-1)
        pcm16 = (stereo * 32767.0).astype(np.int16).tobytes()

        mono_16k = resample_to_16k_mono(pcm16, channels=2, sample_rate=48000, is_float32=False)
        self.assertEqual(mono_16k.dtype, np.float32)
        self.assertAlmostEqual(mono_16k.size / 16000.0, dur, places=2)

        wav_bytes = float32_to_wav_bytes(mono_16k, sample_rate=16000)
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            self.assertEqual(wf.getnchannels(), 1)
            self.assertEqual(wf.getsampwidth(), 2)
            self.assertEqual(wf.getframerate(), 16000)
            self.assertAlmostEqual(wf.getnframes() / 16000.0, dur, places=2)

    def test_vad_silence_speech_and_tail_flush(self) -> None:
        vad = VADSegmenter(
            vad_threshold=0.015,
            silence_ms=300,
            min_speech_ms=250,
            max_chunk_ms=2000,
            pre_roll_ms=200,
        )
        chunk_samples = 480
        silent = np.zeros(chunk_samples, dtype=np.float32)
        tone = _make_tone(600.0, 0.03, amp=0.25)

        t = 0.0
        for _ in range(15):
            outs, _ = vad.process(silent, now=t)
            self.assertEqual(outs, [])
            t += 0.03

        for _ in range(15):
            outs, _ = vad.process(tone, now=t)
            self.assertEqual(outs, [])
            t += 0.03
        self.assertTrue(vad.is_speaking)

        collected = []
        for _ in range(12):
            outs, _ = vad.process(silent, now=t)
            collected.extend(outs)
            t += 0.03
        self.assertEqual(len(collected), 1)
        self.assertIsNotNone(collected[0].samples)
        self.assertGreater(collected[0].duration_sec, 0.45)

    def test_vad_wall_clock_idle_watchdog_flushes_loopback_pause(self) -> None:
        vad = VADSegmenter(vad_threshold=0.015, silence_ms=400, min_speech_ms=200)
        tone = _make_tone(500.0, 0.05, amp=0.25)
        t = 10.0
        for _ in range(8):
            vad.process(tone, now=t)
            t += 0.05
        self.assertTrue(vad.is_speaking)
        self.assertIsNone(vad.flush_if_idle(now=t + 0.15))
        flushed = vad.flush_if_idle(now=t + 0.5)
        self.assertIsNotNone(flushed)
        self.assertIsNotNone(flushed.samples)

    def test_vad_max_chunk_split(self) -> None:
        vad = VADSegmenter(
            vad_threshold=0.015,
            silence_ms=600,
            min_speech_ms=250,
            max_chunk_ms=1000,
            pre_roll_ms=100,
        )
        tone = _make_tone(550.0, 0.05, amp=0.25)
        dip = _make_tone(550.0, 0.05, amp=0.02)
        t = 0.0
        emitted = []
        for i in range(25):
            chunk = dip if i == 15 else tone
            outs, _ = vad.process(chunk, now=t)
            emitted.extend(outs)
            t += 0.05
        self.assertGreaterEqual(len(emitted), 1)
        self.assertIsNotNone(emitted[0].samples)


class LanguagesAndI18nTests(unittest.TestCase):
    def test_i18n_translations(self) -> None:
        for code in ("en", "my", "zh_cn", "zh_tw"):
            self.assertTrue(tr(code, "btn_start"))
            self.assertTrue(tr(code, "mode_two_way"))
            self.assertTrue(tr(code, "status_listening", elapsed="00:12"))

    def test_language_codes_script_and_side_resolution(self) -> None:
        self.assertEqual(get_language_badge("zh", "Traditional Chinese"), "中")
        self.assertEqual(get_language_badge("ja", "Japanese"), "日")
        self.assertEqual(get_language_badge("ko", "Korean"), "한")
        self.assertEqual(get_language_badge("en", "English"), "EN")
        self.assertEqual(get_language_badge("my", "Burmese"), "MY")

        self.assertTrue(contains_myanmar("မင်္ဂလာပါ"))
        self.assertFalse(contains_myanmar("你好世界"))

        self.assertEqual(get_whisper_code("မြန်မာ (Burmese)"), "my")
        self.assertEqual(get_whisper_code("简体中文"), "zh")
        self.assertEqual(get_whisper_code("繁體中文"), "zh")
        self.assertEqual(get_nllb_code("မြန်မာ (Burmese)"), "mya_Mymr")
        self.assertEqual(get_nllb_code("简体中文"), "zho_Hans")
        self.assertEqual(get_nllb_code("繁體中文"), "zho_Hant")
        self.assertEqual(get_nllb_code("English"), "eng_Latn")

        self.assertTrue(is_same_language("en", "English", "English"))
        self.assertFalse(is_same_language("zh", "Chinese", "繁體中文"))
        self.assertFalse(is_same_language("zh-CN", "Simplified Chinese", "繁體中文"))
        self.assertTrue(is_same_language("zh-TW", "Traditional Chinese", "繁體中文"))

        self.assertEqual(
            resolve_conversation_side("", "", "မြန်မာ (Burmese)", "简体中文", "မင်္ဂလာပါ"),
            "a",
        )
        self.assertEqual(
            resolve_conversation_side("zh", "Chinese", "မြန်မာ (Burmese)", "简体中文", "你好"),
            "b",
        )
        self.assertEqual(
            resolve_conversation_side("zh", "Chinese", "မြန်မာ (Burmese)", "繁體中文", "你好嗎"),
            "b",
        )
        self.assertEqual(
            resolve_conversation_side("ja", "Japanese", "မြန်မာ (Burmese)", "简体中文", "こんにちは"),
            "other",
        )

    def test_config_roundtrip_and_exporters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            store = ConfigStore(path)
            cfg = AppConfig(
                ui_language="my",
                translation_mode="two_way",
                lang_a="မြန်မာ (Burmese)",
                lang_b="简体中文",
                active_provider="local",
                local=LocalModelConfig(whisper_size="small", translation_backend="nllb", cpu_threads=6),
                gemini=GeminiConfig(api_key="gem-key", model="gemini-2.5-flash"),
                openai=OpenAIConfig(api_key="oai-key"),
                custom=CustomConfig(mode="openai_audio_chat", stt_base_url="http://localhost:8000/v1"),
            )
            store.save(cfg)
            loaded = store.load()
            self.assertEqual(loaded.ui_language, "my")
            self.assertEqual(loaded.translation_mode, "two_way")
            self.assertEqual(loaded.lang_a, "မြန်မာ (Burmese)")
            self.assertEqual(loaded.lang_b, "简体中文")
            self.assertEqual(loaded.active_provider, "local")
            self.assertEqual(loaded.local.cpu_threads, 6)
            self.assertEqual(loaded.style.font_size, 22)
            # Retired gemini-2.5-flash automatically migrates to gemini-3.5-flash-lite
            self.assertEqual(loaded.gemini.model, "gemini-3.5-flash-lite")
            self.assertEqual(GeminiConfig().model, "gemini-3.5-flash-lite")
            self.assertEqual(loaded.effective_target_languages(), ["မြန်မာ (Burmese)", "简体中文"])

        entries = [
            CaptionEntry(
                id=1,
                timestamp_sec=90.0,
                created_at="10:01:30",
                source="speaker",
                detected_language_code="my",
                detected_language_name="Burmese",
                original_text="မင်္ဂလာပါ",
                translations={"မြန်မာ (Burmese)": "မင်္ဂလာပါ", "简体中文": "你好"},
                latency_ms=180,
                speaker_side="a",
            )
        ]
        txt_out = export_txt(entries)
        self.assertIn("[00:01:30]", txt_out)
        self.assertIn("မင်္ဂလာပါ", txt_out)
        self.assertIn("你好", txt_out)
        self.assertIn("你好", export_md(entries))
        self.assertIn("00:01:30,000 --> 00:01:34,000", export_srt(entries))
        parsed_json = json.loads(export_json(entries))
        self.assertEqual(parsed_json[0]["speaker_side"], "a")


class ProvidersMockTests(unittest.TestCase):
    def setUp(self) -> None:
        self.wav = float32_to_wav_bytes(_make_tone(440.0, 0.3, amp=0.2))

    def test_two_way_prompt_and_gemini_reciprocal_burmese_chinese(self) -> None:
        prompt = build_multimodal_prompt(
            ["မြန်မာ (Burmese)", "简体中文"],
            ["မြန်မာ (Burmese)", "简体中文"],
            [],
            [],
            two_way_pair=("မြန်မာ (Burmese)", "简体中文"),
            focus_pair=True,
        )
        self.assertIn("TWO-WAY CONVERSATION MODE", prompt)

        calls: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            calls.append(body)
            gen_cfg = body.get("generationConfig", {})
            if "thinkingConfig" in gen_cfg:
                return httpx.Response(400, json={"error": {"message": "thinkingConfig not supported"}})
            inner = {
                "no_speech": False,
                "detected_language_code": "my",
                "detected_language_name": "Burmese",
                "original_text": "မင်္ဂလာပါ၊ နေကောင်းလား။",
                "translations": {"简体中文": "你好，你最近怎么样？"},
            }
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": f"```json\n{json.dumps(inner)}\n```"}]}}]},
            )

        provider = GeminiProvider(
            GeminiConfig(api_key="test-key", model="gemini-2.5-flash"),
            transport=httpx.MockTransport(handler),
        )
        res = provider.transcribe_and_translate(
            wav_bytes=self.wav,
            target_languages=["မြန်မာ (Burmese)", "简体中文"],
            hint_languages=["မြန်မာ (Burmese)", "简体中文"],
            vocabulary=[],
            recent_context=[],
            duration_sec=0.3,
            two_way_pair=("မြန်မာ (Burmese)", "简体中文"),
            focus_pair=True,
        )
        self.assertEqual(len(calls), 2)
        self.assertEqual(res.translations["မြန်မာ (Burmese)"], "မင်္ဂလာပါ၊ နေကောင်းလား။")
        self.assertEqual(res.translations["简体中文"], "你好，你最近怎么样？")

    def test_gemini_404_auto_fallback_thought_filter_and_list_models(self) -> None:
        seen_urls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen_urls.append(str(request.url))
            if request.method == "GET" and "/models" in request.url.path:
                return httpx.Response(
                    200,
                    json={
                        "models": [
                            {
                                "name": "models/gemini-2.5-flash",
                                "supportedGenerationMethods": ["generateContent"],
                            },
                            {
                                "name": "models/gemini-4-hydrogen",
                                "supportedGenerationMethods": ["generateContent"],
                            },
                            {
                                "name": "models/gemini-3.5-flash-lite",
                                "supportedGenerationMethods": ["generateContent"],
                            },
                            {
                                "name": "models/text-embedding-004",
                                "supportedGenerationMethods": ["embedContent"],
                            },
                        ]
                    },
                )
            if "gemini-2.5-flash" in request.url.path:
                return httpx.Response(
                    404,
                    json={
                        "error": {
                            "message": "This model models/gemini-2.5-flash is no longer available. Please update your code to use models/gemini-3.5-flash-lite."
                        }
                    },
                )
            inner = {
                "no_speech": False,
                "detected_language_code": "zh",
                "detected_language_name": "Simplified Chinese",
                "original_text": "你好",
                "translations": {"မြန်မာ (Burmese)": "မင်္ဂလာပါ", "简体中文": "你好"},
            }
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"thought": True, "text": '{"ignore": true}'},
                                    {"text": json.dumps(inner)},
                                ]
                            }
                        }
                    ]
                },
            )

        provider = GeminiProvider(
            GeminiConfig(api_key="test-key", model="gemini-2.5-flash"),
            transport=httpx.MockTransport(handler),
        )
        models = provider.list_models()
        self.assertEqual(models, ["gemini-3.5-flash-lite", "gemini-4-hydrogen"])

        ok, msg, _ = provider.test_connection()
        self.assertTrue(ok)
        self.assertIn("gemini-3.5-flash-lite", msg)
        self.assertEqual(provider.cfg.model, "gemini-3.5-flash-lite")

        # Subsequent call with thought part filters out thought JSON
        res = provider.transcribe_and_translate(
            wav_bytes=self.wav,
            target_languages=["မြန်မာ (Burmese)", "简体中文"],
            hint_languages=[],
            vocabulary=[],
            recent_context=[],
            duration_sec=0.3,
            two_way_pair=("မြန်မာ (Burmese)", "简体中文"),
        )
        self.assertEqual(res.translations["မြန်မာ (Burmese)"], "မင်္ဂလာပါ")
        self.assertEqual(res.translations["简体中文"], "你好")

    def test_openai_provider_two_way_chinese_to_burmese(self) -> None:
        seen_paths: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen_paths.append(request.url.path)
            if request.url.path.endswith("/audio/transcriptions"):
                raw = request.content.decode("utf-8", errors="ignore")
                self.assertNotIn("verbose_json", raw)
                return httpx.Response(200, json={"text": "明天见"})
            if request.url.path.endswith("/chat/completions"):
                payload = {
                    "no_speech": False,
                    "detected_language_code": "zh",
                    "detected_language_name": "Simplified Chinese",
                    "original_text": "明天见",
                    "translations": {
                        "မြန်မာ (Burmese)": "မနက်ဖြန် တွေ့မယ်",
                        "简体中文": "明天见",
                    },
                }
                return httpx.Response(
                    200,
                    json={"choices": [{"message": {"content": json.dumps(payload)}}]},
                )
            return httpx.Response(404)

        provider = OpenAIProvider(
            OpenAIConfig(api_key="sk-test", stt_model="gpt-4o-mini-transcribe"),
            transport=httpx.MockTransport(handler),
        )
        res = provider.transcribe_and_translate(
            wav_bytes=self.wav,
            target_languages=["မြန်မာ (Burmese)", "简体中文"],
            hint_languages=["မြန်မာ (Burmese)", "简体中文"],
            vocabulary=[],
            recent_context=[],
            duration_sec=0.3,
            two_way_pair=("မြန်မာ (Burmese)", "简体中文"),
            focus_pair=True,
        )
        self.assertEqual(len(seen_paths), 2)
        self.assertEqual(res.translations["မြန်မာ (Burmese)"], "မနက်ဖြန် တွေ့မယ်")
        self.assertEqual(res.translations["简体中文"], "明天见")

    def test_custom_provider_modes_and_no_speech(self) -> None:
        def split_handler(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/audio/transcriptions"):
                raw = request.content.decode("utf-8", errors="ignore")
                self.assertIn("verbose_json", raw)
                return httpx.Response(200, json={"text": "Hello world", "language": "english"})
            return httpx.Response(404)

        p_split = CustomProvider(
            CustomConfig(
                mode="openai_split",
                stt_base_url="https://api.groq.com/openai/v1",
                stt_api_key="gsk-test",
                stt_model="whisper-large-v3-turbo",
                use_same_endpoint=True,
                chat_model="llama-3.3-70b-versatile",
            ),
            transport=httpx.MockTransport(split_handler),
        )
        res_same = p_split.transcribe_and_translate(self.wav, ["English"], [], [], [], 0.3)
        self.assertEqual(res_same.translations["English"], "Hello world")

        def audio_chat_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"no_speech": true}'}}]},
            )

        p_ac = CustomProvider(
            CustomConfig(
                mode="openai_audio_chat",
                stt_base_url="https://example.local/v1",
                stt_model="gpt-4o-audio-preview",
            ),
            transport=httpx.MockTransport(audio_chat_handler),
        )
        res_ns = p_ac.transcribe_and_translate(self.wav, ["English"], [], [], [], 0.3)
        self.assertTrue(res_ns.no_speech)

    def test_local_provider_offline_nllb_and_cloud_hybrid(self) -> None:
        mock_mgr = MagicMock()
        mock_mgr.transcribe.return_value = ("မင်္ဂလာပါ", "my")
        mock_mgr.translate_nllb.return_value = "你好"

        cfg = AppConfig(
            active_provider="local",
            translation_mode="two_way",
            lang_a="မြန်မာ (Burmese)",
            lang_b="简体中文",
            local=LocalModelConfig(whisper_size="small", translation_backend="nllb"),
        )
        lp = LocalProvider(cfg, manager=mock_mgr)
        res = lp.transcribe_and_translate(
            wav_bytes=self.wav,
            target_languages=["မြန်မာ (Burmese)", "简体中文"],
            hint_languages=["မြန်မာ (Burmese)", "简体中文"],
            vocabulary=["LiveTranslate"],
            recent_context=[],
            duration_sec=0.5,
            two_way_pair=("မြန်မာ (Burmese)", "简体中文"),
            focus_pair=True,
        )
        mock_mgr.transcribe.assert_called_once()
        mock_mgr.translate_nllb.assert_called_once_with(
            "မင်္ဂလာပါ", cfg.local, "mya_Mymr", "zho_Hans"
        )
        self.assertEqual(res.translations["မြန်မာ (Burmese)"], "မင်္ဂလာပါ")
        self.assertEqual(res.translations["简体中文"], "你好")

        mock_mgr2 = MagicMock()
        mock_mgr2.transcribe.return_value = ("明天去开会", "zh")

        def gem_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "no_speech": False,
                                                "detected_language_code": "zh",
                                                "detected_language_name": "Simplified Chinese",
                                                "original_text": "明天去开会",
                                                "translations": {
                                                    "မြန်မာ (Burmese)": "မနက်ဖြန် အစည်းအဝေး သွားမယ်",
                                                    "简体中文": "明天去开会",
                                                },
                                            }
                                        )
                                    }
                                ]
                            }
                        }
                    ]
                },
            )

        cfg_hyb = AppConfig(
            active_provider="local",
            translation_mode="two_way",
            lang_a="မြန်မာ (Burmese)",
            lang_b="简体中文",
            local=LocalModelConfig(
                whisper_size="small",
                translation_backend="cloud_hybrid",
                hybrid_provider="gemini",
            ),
            gemini=GeminiConfig(api_key="gem-key", model="gemini-2.5-flash"),
        )
        lp_hyb = LocalProvider(
            cfg_hyb, manager=mock_mgr2, transport=httpx.MockTransport(gem_handler)
        )
        res_hyb = lp_hyb.transcribe_and_translate(
            wav_bytes=self.wav,
            target_languages=["မြန်မာ (Burmese)", "简体中文"],
            hint_languages=[],
            vocabulary=[],
            recent_context=[],
            duration_sec=0.5,
            two_way_pair=("မြန်မာ (Burmese)", "简体中文"),
            focus_pair=True,
        )
        self.assertEqual(res_hyb.translations["မြန်မာ (Burmese)"], "မနက်ဖြန် အစည်းအဝေး သွားမယ်")
        self.assertEqual(res_hyb.translations["简体中文"], "明天去开会")


class HeadlessUISmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])
        cls._app.setStyle("Fusion")
        apply_light_palette(cls._app)

    def test_fusion_palette_contrast_and_ui_flow(self) -> None:
        pal = self._app.palette()
        text_col = pal.color(QPalette.ColorRole.WindowText)
        base_col = pal.color(QPalette.ColorRole.Base)
        # Ensure dark text on light base (high luminance contrast)
        self.assertLess(text_col.lightness(), 60)
        self.assertGreater(base_col.lightness(), 230)

        with tempfile.TemporaryDirectory() as tmp:
            ico_path = save_ico(Path(tmp) / "app.ico")
            self.assertTrue(ico_path.is_file())
            self.assertGreater(ico_path.stat().st_size, 100)

            store = ConfigStore(Path(tmp) / "config.json")
            win = MainWindow(config_store=store, skip_device_scan=True)

            # Switch UI languages dynamically
            for lang_code in ("my", "zh_cn", "zh_tw", "en"):
                idx = win._ui_lang_combo.findData(lang_code)
                self.assertGreaterEqual(idx, 0)
                win._ui_lang_combo.setCurrentIndex(idx)
                self.assertEqual(win._config.ui_language, lang_code)

            # Switch between 2-way and Multi mode
            win._set_translation_mode("multi")
            self.assertEqual(win._lang_stack.currentIndex(), 1)
            win._set_translation_mode("two_way")
            self.assertEqual(win._lang_stack.currentIndex(), 0)

            # Swap Language A <-> Language B
            orig_a, orig_b = win._config.lang_a, win._config.lang_b
            win._on_swap_pair()
            self.assertEqual(win._config.lang_a, orig_b)
            self.assertEqual(win._config.lang_b, orig_a)
            win._on_swap_pair()

            entry_my = CaptionEntry(
                id=1,
                timestamp_sec=12.0,
                created_at="10:00:12",
                source="speaker",
                detected_language_code="my",
                detected_language_name="Burmese",
                original_text="မင်္ဂလာပါ",
                translations={"မြန်မာ (Burmese)": "မင်္ဂလာပါ", "简体中文": "你好"},
                latency_ms=140,
                speaker_side="a",
            )
            entry_zh = CaptionEntry(
                id=2,
                timestamp_sec=18.0,
                created_at="10:00:18",
                source="mic",
                detected_language_code="zh",
                detected_language_name="Simplified Chinese",
                original_text="很高兴认识你",
                translations={"မြန်မာ (Burmese)": "တွေ့ရတာ ဝမ်းသာပါတယ်", "简体中文": "很高兴认识你"},
                latency_ms=155,
                speaker_side="b",
            )
            win.add_caption_entry(entry_my)
            win.add_caption_entry(entry_zh)
            self.assertEqual(len(win._entries), 2)

            win._topmost_switch.setChecked(False)
            self.assertFalse(win._config.style.always_on_top)
            win._floating_switch.setChecked(False)
            self.assertFalse(win._config.style.floating_enabled)
            win._floating_switch.setChecked(True)
            self.assertTrue(win._config.style.floating_enabled)

            dlg = SettingsDialog(win._config, skip_device_scan=True)
            for idx, engine_code in enumerate(("local", "gemini", "openai", "custom")):
                dlg._active_provider_combo.setCurrentIndex(idx)
                self.assertEqual(dlg._active_provider_combo.currentData(), engine_code)
                self.assertEqual(dlg._engine_stack.currentIndex(), idx)
            dlg.close()

            ldlg = LocalModelsDialog(win._config.local)
            ldlg.close()

            fw = FloatingCaptionsWindow(win._config.style, ui_language="my", pair_label="မြန်မာ ⇄ 简中")
            fw.add_caption(entry_my)
            fw.add_caption(entry_zh)
            fw.set_always_on_top(False)
            fw.close()

            win.close()


if __name__ == "__main__":
    unittest.main()
