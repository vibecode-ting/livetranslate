"""Minimal UI localization strings for English, Burmese (မြန်မာ), Simplified & Traditional Chinese."""

from __future__ import annotations

UI_LANGUAGES: list[tuple[str, str]] = [
    ("en", "English"),
    ("my", "မြန်မာ"),
    ("zh_cn", "简体中文"),
    ("zh_tw", "繁體中文"),
]

TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        "app_title": "LiveTranslate",
        "btn_settings": "⚙ Settings",
        "ui_lang_label": "UI:",
        "mode_two_way": "⇄ 2-Way",
        "mode_multi": "Multi",
        "swap_tooltip": "Swap Language A and B",
        "translate_into": "Translate into:",
        "add_btn": "+ Add",
        "speaker_toggle": "🔊 Speaker",
        "mic_toggle": "🎤 Mic",
        "btn_start": "▶ Start",
        "btn_stop": "⏹ Stop",
        "floating_captions": "Captions",
        "always_on_top": "Pin Top",
        "btn_export": "Export ▾",
        "btn_clear": "Clear",
        "act_copy_text": "Copy Text",
        "act_save_txt": "Save .txt",
        "act_save_srt": "Save .srt",
        "act_save_md": "Save .md",
        "act_save_json": "Save .json",
        "status_ready": "Ready",
        "status_listening": "Listening {elapsed}",
        "status_translating": "Translating…",
        "empty_title": "Two-Way Live Voice Translator",
        "empty_body": (
            "Speak in either language — both the spoken words and translation appear together.\n"
            "Works offline with Local AI or online with Gemini / OpenAI / Custom API."
        ),
        "btn_setup_ai": "⚙ Setup AI / Offline Models",
        "floating_title": "LiveTranslate — Captions",
        "floating_pin": "📌 Pin",
        "floating_orig": "Orig",
        "floating_empty": "Captions will appear here when someone speaks…",
        "jump_latest": "↓ Latest",
    },
    "my": {
        "app_title": "တိုက်ရိုက်ဘာသာပြန်",
        "btn_settings": "⚙ ဆက်တင်",
        "ui_lang_label": "ဘာသာ:",
        "mode_two_way": "⇄ နှစ်ဦးစကားပြော",
        "mode_multi": "ဘာသာစုံ",
        "swap_tooltip": "ဘာသာစကား A နှင့် B လဲလှယ်ရန်",
        "translate_into": "ဘာသာပြန်ရန်:",
        "add_btn": "+ ထည့်",
        "speaker_toggle": "🔊 စပီကာ",
        "mic_toggle": "🎤 မိုက်",
        "btn_start": "▶ စတင်မည်",
        "btn_stop": "⏹ ရပ်မည်",
        "floating_captions": "စာတန်း",
        "always_on_top": "အပေါ်ဆုံး",
        "btn_export": "သိမ်း ▾",
        "btn_clear": "ရှင်း",
        "act_copy_text": "စာသားကူးယူ",
        "act_save_txt": ".txt သိမ်းမည်",
        "act_save_srt": ".srt သိမ်းမည်",
        "act_save_md": ".md သိမ်းမည်",
        "act_save_json": ".json သိမ်းမည်",
        "status_ready": "အဆင်သင့်",
        "status_listening": "နားထောင်နေသည် {elapsed}",
        "status_translating": "ဘာသာပြန်နေသည်…",
        "empty_title": "နှစ်ဦးနှစ်ဖက် တိုက်ရိုက် အသံဘာသာပြန်",
        "empty_body": (
            "မည်သူစကားပြောပြော မူရင်းစာသားနှင့် ဘာသာပြန် နှစ်မျိုးလုံး အလိုအလျောက် ပေါ်လာပါမည်။\n"
            "အော့ဖ်လိုင်း Local AI သို့မဟုတ် Gemini / OpenAI / Custom API ဖြင့် သုံးနိုင်ပါသည်။"
        ),
        "btn_setup_ai": "⚙ AI / အော့ဖ်လိုင်း မော်ဒယ် ချိန်ညှိမည်",
        "floating_title": "တိုက်ရိုက် စာတန်းများ",
        "floating_pin": "📌 အပေါ်ဆုံး",
        "floating_orig": "မူရင်း",
        "floating_empty": "စကားပြောသံကြားသည်နှင့် စာတန်းများ ဤနေရာတွင် ပေါ်လာပါမည်…",
        "jump_latest": "↓ နောက်ဆုံး",
    },
    "zh_cn": {
        "app_title": "实时双向翻译",
        "btn_settings": "⚙ 设置",
        "ui_lang_label": "界面:",
        "mode_two_way": "⇄ 双向互译",
        "mode_multi": "多语言",
        "swap_tooltip": "互换语言 A 和语言 B",
        "translate_into": "翻译为:",
        "add_btn": "+ 添加",
        "speaker_toggle": "🔊 扬声器",
        "mic_toggle": "🎤 麦克风",
        "btn_start": "▶ 开始",
        "btn_stop": "⏹ 停止",
        "floating_captions": "悬浮字幕",
        "always_on_top": "置顶",
        "btn_export": "导出 ▾",
        "btn_clear": "清空",
        "act_copy_text": "复制文本",
        "act_save_txt": "保存 .txt",
        "act_save_srt": "保存 .srt",
        "act_save_md": "保存 .md",
        "act_save_json": "保存 .json",
        "status_ready": "就绪",
        "status_listening": "聆听中 {elapsed}",
        "status_translating": "翻译中…",
        "empty_title": "双向实时语音翻译",
        "empty_body": (
            "无论哪一方说话，都会自动同时显示原文与译文。\n"
            "支持离线本地 AI 模型，或 Gemini / OpenAI / 自定义 API。"
        ),
        "btn_setup_ai": "⚙ 配置 AI / 离线模型",
        "floating_title": "实时翻译 — 悬浮字幕",
        "floating_pin": "📌 置顶",
        "floating_orig": "原文",
        "floating_empty": "检测到语音后，字幕将显示在这里…",
        "jump_latest": "↓ 最新",
    },
    "zh_tw": {
        "app_title": "即時雙向翻譯",
        "btn_settings": "⚙ 設定",
        "ui_lang_label": "介面:",
        "mode_two_way": "⇄ 雙向互譯",
        "mode_multi": "多語言",
        "swap_tooltip": "互換語言 A 與語言 B",
        "translate_into": "翻譯為:",
        "add_btn": "+ 新增",
        "speaker_toggle": "🔊 喇叭",
        "mic_toggle": "🎤 麥克風",
        "btn_start": "▶ 開始",
        "btn_stop": "⏹ 停止",
        "floating_captions": "懸浮字幕",
        "always_on_top": "置頂",
        "btn_export": "匯出 ▾",
        "btn_clear": "清除",
        "act_copy_text": "複製文字",
        "act_save_txt": "儲存 .txt",
        "act_save_srt": "儲存 .srt",
        "act_save_md": "儲存 .md",
        "act_save_json": "儲存 .json",
        "status_ready": "就緒",
        "status_listening": "聆聽中 {elapsed}",
        "status_translating": "翻譯中…",
        "empty_title": "雙向即時語音翻譯",
        "empty_body": (
            "無論哪一方說話，都會自動同時顯示原文與譯文。\n"
            "支援離線本地 AI 模型，或 Gemini / OpenAI / 自訂 API。"
        ),
        "btn_setup_ai": "⚙ 設定 AI / 離線模型",
        "floating_title": "即時翻譯 — 懸浮字幕",
        "floating_pin": "📌 置頂",
        "floating_orig": "原文",
        "floating_empty": "偵測到語音後，字幕將顯示於此…",
        "jump_latest": "↓ 最新",
    },
}


def tr(ui_lang: str, key: str, **kwargs: object) -> str:
    """Return localized UI string with English fallback."""
    lang_map = TRANSLATIONS.get(ui_lang, TRANSLATIONS["en"])
    text = lang_map.get(key) or TRANSLATIONS["en"].get(key, key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text
