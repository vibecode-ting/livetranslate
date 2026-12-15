"""Supported languages, script detection, Whisper/NLLB code mapping, and 2-way helpers."""

from __future__ import annotations

LANGUAGES: list[str] = [
    "မြန်မာ (Burmese)",
    "简体中文",
    "繁體中文",
    "English",
    "日本語",
    "한국어",
    "ไทย",
    "Tiếng Việt",
    "Bahasa Melayu",
    "Bahasa Indonesia",
    "Español",
    "Français",
    "Deutsch",
    "Italiano",
    "Português",
    "Русский",
    "العربية",
    "हिन्दी",
    "Tagalog",
    "Nederlands",
    "Polski",
    "Türkçe",
    "Українська",
    "Svenska",
    "Norsk",
    "Dansk",
    "Suomi",
    "Čeština",
    "Ελληνικά",
    "עברית",
    "فارسی",
    "বাংলা",
    "தமிழ்",
    "Kiswahili",
]

_CODE_BADGES: dict[str, str] = {
    "zh": "中",
    "zh-tw": "繁",
    "zh-hant": "繁",
    "zh-cn": "简",
    "zh-hans": "简",
    "ja": "日",
    "jp": "日",
    "ko": "한",
    "kr": "한",
    "en": "EN",
    "es": "ES",
    "fr": "FR",
    "de": "DE",
    "it": "IT",
    "pt": "PT",
    "ru": "RU",
    "ar": "AR",
    "hi": "HI",
    "th": "TH",
    "vi": "VI",
    "id": "ID",
    "ms": "MS",
    "my": "MY",
    "tl": "TL",
    "fil": "TL",
    "nl": "NL",
    "pl": "PL",
    "tr": "TR",
    "uk": "UK",
    "sv": "SV",
    "no": "NO",
    "da": "DA",
    "fi": "FI",
    "cs": "CS",
    "el": "EL",
    "he": "HE",
    "fa": "FA",
    "bn": "BN",
    "ta": "TA",
    "sw": "SW",
}

_NAME_TO_CANONICAL: dict[str, str] = {
    "english": "en",
    "chinese": "zh",
    "mandarin": "zh",
    "cantonese": "zh-yue",
    "traditional chinese": "zh-tw",
    "繁體中文": "zh-tw",
    "simplified chinese": "zh-cn",
    "简体中文": "zh-cn",
    "japanese": "ja",
    "日本語": "ja",
    "korean": "ko",
    "한국어": "ko",
    "spanish": "es",
    "español": "es",
    "french": "fr",
    "français": "fr",
    "german": "de",
    "deutsch": "de",
    "italian": "it",
    "italiano": "it",
    "portuguese": "pt",
    "português": "pt",
    "russian": "ru",
    "русский": "ru",
    "arabic": "ar",
    "العربية": "ar",
    "hindi": "hi",
    "हिन्दी": "hi",
    "thai": "th",
    "ไทย": "th",
    "vietnamese": "vi",
    "tiếng việt": "vi",
    "indonesian": "id",
    "bahasa indonesia": "id",
    "malay": "ms",
    "bahasa melayu": "ms",
    "burmese": "my",
    "myanmar": "my",
    "မြန်မာ (burmese)": "my",
    "မြန်မာ": "my",
    "tagalog": "tl",
    "filipino": "tl",
    "dutch": "nl",
    "nederlands": "nl",
    "polish": "pl",
    "polski": "pl",
    "turkish": "tr",
    "türkçe": "tr",
    "ukrainian": "uk",
    "українська": "uk",
    "swedish": "sv",
    "svenska": "sv",
    "norwegian": "no",
    "norsk": "no",
    "danish": "da",
    "dansk": "da",
    "finnish": "fi",
    "suomi": "fi",
    "czech": "cs",
    "čeština": "cs",
    "greek": "el",
    "ελληνικά": "el",
    "hebrew": "he",
    "עברית": "he",
    "persian": "fa",
    "farsi": "fa",
    "فارسی": "fa",
    "bengali": "bn",
    "বাংলা": "bn",
    "tamil": "ta",
    "தமிழ்": "ta",
    "swahili": "sw",
    "kiswahili": "sw",
}

_CANONICAL_TO_NLLB: dict[str, str] = {
    "my": "mya_Mymr",
    "zh-cn": "zho_Hans",
    "zh-hans": "zho_Hans",
    "zh": "zho_Hans",
    "zh-tw": "zho_Hant",
    "zh-hant": "zho_Hant",
    "zh-yue": "yue_Hant",
    "en": "eng_Latn",
    "ja": "jpn_Jpan",
    "ko": "kor_Hang",
    "th": "tha_Thai",
    "vi": "vie_Latn",
    "ms": "zsm_Latn",
    "id": "ind_Latn",
    "es": "spa_Latn",
    "fr": "fra_Latn",
    "de": "deu_Latn",
    "it": "ita_Latn",
    "pt": "por_Latn",
    "ru": "rus_Cyrl",
    "ar": "arb_Arab",
    "hi": "hin_Deva",
    "tl": "tgl_Latn",
    "nl": "nld_Latn",
    "pl": "pol_Latn",
    "tr": "tur_Latn",
    "uk": "ukr_Cyrl",
    "sv": "swe_Latn",
    "no": "nob_Latn",
    "da": "dan_Latn",
    "fi": "fin_Latn",
    "cs": "ces_Latn",
    "el": "ell_Grek",
    "he": "heb_Hebr",
    "fa": "pes_Arab",
    "bn": "ben_Beng",
    "ta": "tam_Taml",
    "sw": "swh_Latn",
}

_CANONICAL_TO_SHORT_LABEL: dict[str, str] = {
    "my": "မြန်မာ",
    "zh-cn": "简中",
    "zh-hans": "简中",
    "zh": "中文",
    "zh-tw": "繁中",
    "zh-hant": "繁中",
    "en": "EN",
    "ja": "日本語",
    "ko": "한국어",
    "th": "ไทย",
    "vi": "Tiếng Việt",
    "ms": "Melayu",
    "id": "Indo",
}


def contains_myanmar(text: str) -> bool:
    """Return True if text contains Myanmar Unicode characters (U+1000..U+109F)."""
    return any("\u1000" <= ch <= "\u109F" for ch in (text or ""))


def contains_cjk(text: str) -> bool:
    """Return True if text contains CJK Unified Ideographs (U+4E00..U+9FFF)."""
    return any("\u4E00" <= ch <= "\u9FFF" for ch in (text or ""))


def _normalize_code(code: str, name: str = "") -> str:
    raw_code = (code or "").strip().lower().replace("_", "-")
    raw_name = (name or "").strip().lower()

    if raw_code in _CODE_BADGES:
        return raw_code
    if raw_code in _NAME_TO_CANONICAL:
        return _NAME_TO_CANONICAL[raw_code]

    # Handle name hints for Traditional vs Simplified Chinese
    if raw_code in ("zh", "zho", "chi") or "chinese" in raw_name or "中文" in raw_name:
        if any(k in raw_name for k in ("traditional", "hant", "繁體", "繁体")):
            return "zh-tw"
        if any(k in raw_name for k in ("simplified", "hans", "简体", "簡體")):
            return "zh-cn"
        return "zh"

    if raw_name in _NAME_TO_CANONICAL:
        return _NAME_TO_CANONICAL[raw_name]

    for key, canonical in _NAME_TO_CANONICAL.items():
        if key in raw_name:
            return canonical

    if "-" in raw_code:
        base = raw_code.split("-", 1)[0]
        if base in _CODE_BADGES:
            return base
        return base[:2]

    return raw_code[:2] if raw_code else ""


def get_whisper_code(lang_or_code: str) -> str:
    """Map a display language name or ISO code to a 2-letter Whisper language code."""
    norm = _normalize_code(lang_or_code, lang_or_code)
    if norm.startswith("zh"):
        return "zh"
    if norm == "tl":
        return "tl"
    return norm or "en"


def get_nllb_code(lang_or_code: str, fallback_text: str = "") -> str:
    """Map a display language name or ISO code to a FLORES-200 NLLB language code."""
    raw = (lang_or_code or "").strip()
    if "_" in raw and len(raw) == 8:
        return raw
    norm = _normalize_code(raw, raw)
    if not norm and fallback_text:
        if contains_myanmar(fallback_text):
            return "mya_Mymr"
        if contains_cjk(fallback_text):
            return "zho_Hans"
    return _CANONICAL_TO_NLLB.get(norm, "eng_Latn")


def get_language_label(lang_name: str) -> str:
    """Return a compact, Windows-safe readable badge label (no flag emojis)."""
    norm = _normalize_code(lang_name, lang_name)
    if norm in _CANONICAL_TO_SHORT_LABEL:
        return _CANONICAL_TO_SHORT_LABEL[norm]
    if norm in _CODE_BADGES:
        return _CODE_BADGES[norm]
    return lang_name.strip()[:8] or "??"


def get_language_badge(code: str, name: str = "") -> str:
    """Return a short 1-2 character badge for UI display (e.g., '中', 'EN', 'MY')."""
    raw = (code or "").strip().lower().replace("_", "-")
    if raw in ("zh", "zho", "chi", "zh-tw", "zh-hant", "zh-cn", "zh-hans"):
        return "中"

    norm = _normalize_code(code, name)
    if norm in ("zh", "zh-tw", "zh-cn"):
        return "中"
    if norm in _CODE_BADGES:
        return _CODE_BADGES[norm]
    if norm:
        return norm[:2].upper()
    if name:
        return name.strip()[:2].upper()
    return "??"


def is_same_language(detected_code: str, detected_name: str, target_language: str) -> bool:
    """Return True only when detected speech genuinely matches target_language.

    Crucially, generic Chinese ('zh') is NOT treated as identical to both
    '繁體中文' and '简体中文', nor are Traditional and Simplified Chinese
    treated as identical to each other.
    """
    target_norm = _normalize_code(target_language, target_language)
    det_norm = _normalize_code(detected_code, detected_name)
    if not target_norm or not det_norm:
        return False

    if target_norm == det_norm:
        return True

    if target_norm in ("zh-tw", "zh-cn") and det_norm in ("zh", "zh-tw", "zh-cn"):
        return det_norm == target_norm

    return False


def matches_conversation_language(
    detected_code: str,
    detected_name: str,
    candidate_lang: str,
    other_lang: str = "",
    text: str = "",
) -> bool:
    """Match detected speech to candidate_lang in a 2-way conversation.

    Handles Myanmar script fallback and generic 'zh' when only one side is Chinese.
    """
    eff_code = detected_code
    eff_name = detected_name
    if text and contains_myanmar(text):
        eff_code = "my"
        eff_name = "Burmese"

    if is_same_language(eff_code, eff_name, candidate_lang):
        return True

    det_norm = _normalize_code(eff_code, eff_name)
    cand_norm = _normalize_code(candidate_lang, candidate_lang)
    other_norm = _normalize_code(other_lang, other_lang) if other_lang else ""

    if det_norm == "zh" or (not det_norm and text and contains_cjk(text)):
        if cand_norm.startswith("zh") and not other_norm.startswith("zh"):
            return True

    return False


def resolve_conversation_side(
    detected_code: str,
    detected_name: str,
    lang_a: str,
    lang_b: str,
    text: str = "",
) -> str:
    """Return 'a', 'b', or 'other' indicating which speaker side matched detected speech."""
    if matches_conversation_language(detected_code, detected_name, lang_a, lang_b, text):
        return "a"
    if matches_conversation_language(detected_code, detected_name, lang_b, lang_a, text):
        return "b"
    return "other"
