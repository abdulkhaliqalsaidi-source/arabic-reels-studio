"""Broadcast-grade Arabic TTS pronunciation, verbalization, prosody, and auto-tashkeel engine.

Pure Python, 100% offline, zero required external dependencies.
Optional hooks:
  - Custom dictionary: `<repo>/pronunciation_ar.json`
  - Auto-diacritizer: `mishkal` (if installed, fills remaining unvocalized Arabic words)
  - Model override: env `ELEVENLABS_MODEL` (e.g. `eleven_v3`, `eleven_flash_v2_5`, `eleven_multilingual_v2`)
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
CUSTOM_DICT_PATH = REPO_ROOT / "pronunciation_ar.json"

_DIAC_RE = re.compile(r"[\u064B-\u0655\u0670]")
_AR_LETTER_RE = re.compile(r"[\u0621-\u064A]")
_TATWEEL_ZW_RE = re.compile(r"[\u0640\u200B-\u200F\uFEFF]")
_DECOR_RE = re.compile(r"[*^_~•✓✔✗✘★☆✨🔥🚀💡🎯►◄→←↑↓]+")
_AR_PAUSE_DIAC_RE = re.compile(r"[\u064B-\u0652\u0670]+(?=\s*[\.،؛؟!:,—\n]|$)")
_AR_INDIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

# Safe default ElevenLabs voice settings tuned for natural Arabic speech (no exaggerated style artifacts).
OPTIMAL_ARABIC_ELEVENLABS_SETTINGS: Dict[str, object] = {
    "stability": 0.48,
    "similarity_boost": 0.80,
    "style": 0.08,
    "use_speaker_boost": True,
}


def default_elevenlabs_model(fallback: str = "eleven_multilingual_v2") -> str:
    """Resolve ElevenLabs model id from env override (supports eleven_v3 / eleven_v4 / flash) or safe default."""
    env_model = (os.environ.get("ELEVENLABS_MODEL") or "").strip()
    return env_model or fallback


# ------------------------------------------------------------------ core loanword / acronym maps
# Kept strictly compatible with existing clean_arabic_tts unit tests.
CORE_LOANWORD_MAP: Tuple[Tuple[str, str], ...] = (
    (r"\bكاش\b|\bكَاشْ?\b", "نقداً"),
    (r"\bأونلاين\b|\bاونلاين\b", "عبر الإنترنت"),
    (r"\bفريلانس\b", "العمل الحر"),
    (r"\bبزنس\b", "مشروع تجاري"),
    (r"\bكريدت\b", "بطاقة ائتمان"),
    (r"%", " بالمئة"),
    (r"\.\.+", "،"),
)

# Extended tech/brand/acronym phonetic dictionary used by prepare_arabic_speech().
# Uses ASCII-aware boundaries so Arabic prefixes like `وAI` / `و4K` / `الواي فاي` match cleanly!
EXTENDED_PHONETIC_MAP: Tuple[Tuple[str, str], ...] = (
    (r"(?<![A-Za-z])Vue\.?js(?![A-Za-z])", "فْيُو جِي إِس"),
    (r"(?<![A-Za-z])Django(?![A-Za-z])", "دْجَانْجُو"),
    (r"(?<![A-Za-z])Python(?![A-Za-z])", "بَايْثُون"),
    (r"(?<![A-Za-z])Remotion(?![A-Za-z])", "رِيمُوشَن"),
    (r"(?<![A-Za-z])Revideo(?![A-Za-z])", "رِيفِيدْيُو"),
    (r"(?<![A-Za-z])ElevenLabs(?![A-Za-z])", "إِيلِيفِن لَابْز"),
    (r"(?<![A-Za-z])OpenRouter(?![A-Za-z])", "أُوبِن رَاوْتَر"),
    (r"(?<![A-Za-z])YouTube(?![A-Za-z])", "يُوتْيُوب"),
    (r"(?<![A-Za-z])TikTok(?![A-Za-z])", "تِيك تُوك"),
    (r"(?<![A-Za-z])Instagram(?![A-Za-z])", "إِنْسْتَغْرَام"),
    (r"(?<![A-Za-z])WhatsApp(?![A-Za-z])", "وَاتْسَاب"),
    (r"(?<![A-Za-z])Wi-?Fi(?![A-Za-z])", "وَايْ فَايْ"),
    (r"الواي\s*فاي", "الْوَايْ فَايْ"),
    (r"\bواي\s*فاي\b", "وَايْ فَايْ"),
    (r"(?<![A-Za-z])SaaS(?![A-Za-z])", "سَاس"),
    (r"(?<![A-Za-z])API(?![A-Za-z])", "إِيه بِي آي"),
    (r"(?<![A-Za-z])PDF(?![A-Za-z])", "بِي دِي إِف"),
    (r"(?<![A-Za-z])GPS(?![A-Za-z])", "جِي بِي إِس"),
    (r"(?<![A-Za-z])PiP(?![A-Za-z])", "بِي آي بِي"),
    (r"(?<![A-Za-z])VIP(?![A-Za-z])", "فِي آي بِي"),
    (r"(?<![A-Za-z])CEO(?![A-Za-z])", "سِي إِي أُو"),
    (r"(?<![A-Za-z])USB(?![A-Za-z])", "يُو إِس بِي"),
    (r"(?<![A-Za-z])URL(?![A-Za-z])", "يُو آر إِل"),
    (r"(?<![A-Za-z])AI(?![A-Za-z])", "الذَّكَاء الاِصْطِنَاعِي"),
    (r"(?<![A-Za-z0-9])4K(?![A-Za-z0-9])", "فُور كِي"),
    (r"(?<![A-Za-z0-9])2D(?![A-Za-z0-9])", "تُو دِي"),
    (r"(?<![A-Za-z0-9])3D(?![A-Za-z0-9])", "ثْرِي دِي"),
    (r"(?<![A-Za-z])FPS(?![A-Za-z])", "إِطَار فِي الثَّانِيَة"),
    (r"\bدركسون\b", "مِقْوَد"),
    (r"\bالدركسون\b", "الْمِقْوَد"),
    (r"\bدركسوناً\b", "مِقْوَداً"),
    (r"\bايميل\b|\bإيميل\b", "بَرِيد إِلِكْتْرُونِي"),
    (r"\bلايف\b", "بَثّ مُبَاشِر"),
    (r"\bبوست\b", "مَنْشُور"),
    (r"\bكومنت\b", "تَعْلِيق"),
    (r"\bشير\b", "مُشَارَكَة"),
    (r"\bأبليكيشن\b|\bابليكيشن\b", "تَطْبِيق"),
    (r"\bسيرفر\b", "خَادِم"),
    (r"\bبرومو\b", "إِعْلَان"),
    (r"\bديمو\b", "نُسْخَة تَجْرِيبِيَّة"),
    (r"\bكورس\b", "دَوْرَة تَدْرِيبِيَّة"),
    (r"\bأوفر\b|\bاوفر\b", "عَرْض"),
)

# High-frequency ambiguous words, particles & key domain proper nouns.
# Applied ONLY when a word contains zero existing diacritics.
AUTO_TASHKEEL_LEXICON: Dict[str, str] = {
    # Particles & function words
    "على": "عَلَى",
    "إلى": "إِلَى",
    "من": "مِنْ",
    "عن": "عَنْ",
    "لكن": "لَكِنْ",
    "ولكن": "وَلَكِنْ",
    "حتى": "حَتَّى",
    "فقط": "فَقَطْ",
    "جدا": "جِدّاً",
    "جداً": "جِدّاً",
    "أيضا": "أَيْضاً",
    "أيضاً": "أَيْضاً",
    "غدا": "غَداً",
    "غداً": "غَداً",
    "الآن": "الْآن",
    "عندما": "عِنْدَمَا",
    "بعض": "بَعْض",
    "كل": "كُلّ",
    "دون": "دُونَ",
    "بدون": "بِدُونِ",
    "عبر": "عَبْرَ",
    "خلال": "خِلَالَ",
    "حول": "حَوْلَ",
    "نحو": "نَحْوَ",
    "رغم": "رُغْمَ",
    "سوف": "سَوْفَ",
    "قد": "قَدْ",
    "بين": "بَيْنَ",
    "قبل": "قَبْلَ",
    "بعد": "بَعْدَ",
    "تحت": "تَحْتَ",
    "فوق": "فَوْقَ",
    "لماذا": "لِمَاذَا",
    "ماذا": "مَاذَا",
    "كيف": "كَيْفَ",
    "أكثر": "أَكْثَر",
    "أقل": "أَقَلّ",
    "الأول": "الْأَوَّل",
    "الأولى": "الْأُولَى",
    "الثاني": "الثَّانِي",
    "الثانية": "الثَّانِيَة",
    "الثالث": "الثَّالِث",
    "الثالثة": "الثَّالِثَة",
    # Finance / Money terms
    "صندوق": "صُنْدُوق",
    "الطوارئ": "الطَّوَارِئ",
    "فواتير": "فَوَاتِير",
    "الفواتير": "الْفَوَاتِير",
    "ديون": "دُيُون",
    "الديون": "الدُّيُون",
    "راتبك": "رَاتِبُك",
    "الراتب": "الرَّاتِب",
    "دخلك": "دَخْلُك",
    "الدخل": "الدَّخْل",
    "نمو": "نُمُوّ",
    "الادخار": "الِادِّخَار",
    "الإنفاق": "الْإِنْفَاق",
    "توفير": "تَوْفِير",
    "الاستثمار": "الِاسْتِثْمَار",
    "أساسياتك": "أَسَاسِيَّاتِك",
    "مصاريف": "مَصَارِيف",
    "الربح": "الرِّبْح",
    "خسارة": "خَسَارَة",
    # Geography & History proper nouns (frequently mispronounced without tashkeel)
    "اليمن": "الْيَمَن",
    "جيبوتي": "جِيبُوتِي",
    "هرمز": "هُرْمُز",
    "السويس": "السُّوَيْس",
    "المندب": "الْمَنْدَب",
    "مضيق": "مَضِيق",
    "قناة": "قَنَاة",
    "أرطغرل": "أَرْطُغْرُل",
    "سوغوت": "سُوغُوت",
    "بيزنطة": "بِيزَنْطَة",
    "السلاجقة": "السَّلَاجِقَة",
    "عثمان": "عُثْمَان",
    "إسطنبول": "إِسْطَنْبُول",
    "القسطنطينية": "الْقُسْطَنْطِينِيَّة",
    "الأناضول": "الْأَنَاضُول",
    "البوسفور": "الْبُوسْفُور",
    "الدردنيل": "الدَّرْدَنِيل",
    "صنعاء": "صَنْعَاء",
    "عدن": "عَدَن",
    "تعز": "تَعِزّ",
    "حضرموت": "حَضْرَمَوْت",
    "الرياض": "الرِّيَاض",
    "القاهرة": "الْقَاهِرَة",
    "عمان": "عُمَان",
    # Parking / driving / everyday terms
    "مقود": "مِقْوَد",
    "المقود": "الْمِقْوَد",
    "موقف": "مَوْقِف",
    "الموقف": "الْمَوْقِف",
    "المرآة": "الْمِرْآة",
    "الانعطاف": "الِانْعِطَاف",
    "للخلف": "لِلْخَلْف",
    "الركن": "الرَّكْن",
    "ركنة": "رَكْنَة",
    "الأمان": "الْأَمَان",
    "المعاناة": "الْمُعَانَاة",
    "العالم": "الْعَالَم",
    "تجارة": "تِجَارَة",
    "متوقف": "مُتَوَقِّف",
    "بهدوء": "بِهُدُوء",
}

# ------------------------------------------------------------------ Arabic number verbalizer
_ONES = ["", "وَاحِد", "اثْنَان", "ثَلَاثَة", "أَرْبَعَة", "خَمْسَة", "سِتَّة", "سَبْعَة", "ثَمَانِيَة", "تِسْعَة"]
_TEENS = [
    "عَشَرَة", "أَحَدَ عَشَر", "اثْنَا عَشَر", "ثَلَاثَةَ عَشَر", "أَرْبَعَةَ عَشَر",
    "خَمْسَةَ عَشَر", "سِتَّةَ عَشَر", "سَبْعَةَ عَشَر", "ثَمَانِيَةَ عَشَر", "تِسْعَةَ عَشَر",
]
_TENS = ["", "", "عِشْرُون", "ثَلَاثُون", "أَرْبَعُون", "خَمْسُون", "سِتُّون", "سَبْعُون", "ثَمَانُون", "تِسْعُون"]
_HUNDREDS = [
    "", "مِئَة", "مِئَتَان", "ثَلَاثُمِئَة", "أَرْبَعُمِئَة", "خَمْسُمِئَة",
    "سِتُّمِئَة", "سَبْعُمِئَة", "ثَمَانُمِئَة", "تِسْعُمِئَة",
]


def _int_under_1000(n: int) -> str:
    if n == 0:
        return ""
    parts: List[str] = []
    h = n // 100
    rem = n % 100
    if h:
        parts.append(_HUNDREDS[h])
    if rem:
        if rem < 10:
            parts.append(_ONES[rem])
        elif rem < 20:
            parts.append(_TEENS[rem - 10])
        else:
            o = rem % 10
            tn = rem // 10
            if o:
                parts.append(f"{_ONES[o]} وَ{_TENS[tn]}")
            else:
                parts.append(_TENS[tn])
    return " وَ".join(parts)


def int_to_arabic_words(n: int) -> str:
    """Convert non-negative integer (0..999,999,999) into natural vocalized Arabic words."""
    if n == 0:
        return "صِفْر"
    if n < 0:
        return f"سَالِب {int_to_arabic_words(-n)}"
    if n >= 1_000_000_000:
        return str(n)
    parts: List[str] = []
    millions = n // 1_000_000
    thousands = (n % 1_000_000) // 1000
    rest = n % 1000

    if millions:
        if millions == 1:
            parts.append("مِلْيُون")
        elif millions == 2:
            parts.append("مِلْيُونَان")
        elif 3 <= millions <= 10:
            parts.append(f"{_int_under_1000(millions)} مَلَايِين")
        else:
            parts.append(f"{_int_under_1000(millions)} مِلْيُوناً")

    if thousands:
        if thousands == 1:
            parts.append("أَلْف")
        elif thousands == 2:
            parts.append("أَلْفَان")
        elif 3 <= thousands <= 10:
            parts.append(f"{_int_under_1000(thousands)} آلَاف")
        else:
            parts.append(f"{_int_under_1000(thousands)} أَلْفاً")

    if rest:
        parts.append(_int_under_1000(rest))
    return " وَ".join(parts)


def verbalize_arabic_numbers(text: str) -> str:
    """Replace percentages, currencies, units, decimals, and standalone numbers with Arabic words."""
    if not text:
        return text
    out = text.translate(_AR_INDIC_DIGITS)
    # Remove thousands commas inside numbers like 1,500
    out = re.sub(r"(?<=\d),(?=\d{3}\b)", "", out)

    # Percentages: 12.5% or 12%
    def _pct(m: re.Match[str]) -> str:
        return f"{_num_str(m.group(1))} بِالْمِئَة"

    out = re.sub(r"(\d+(?:\.\d+)?)\s*%", _pct, out)

    # Hijri / Gregorian year suffixes (e.g. 1447هـ / 2026م)
    out = re.sub(
        r"(?<![A-Za-z0-9])(\d{3,4})\s*هـ?(?![\u0621-\u064A])",
        lambda m: f"{int_to_arabic_words(int(m.group(1)))} هِجْرِيَّة",
        out,
    )
    out = re.sub(
        r"(?<![A-Za-z0-9])(\d{3,4})\s*م(?![\u0621-\u064A])",
        lambda m: f"{int_to_arabic_words(int(m.group(1)))} مِيلَادِيَّة",
        out,
    )

    # Clock times (e.g. 10:30, 08:15, 09:00)
    def _clock(m: re.Match[str]) -> str:
        hh, mm = int(m.group(1)), int(m.group(2))
        if hh > 23 or mm > 59:
            return m.group(0)
        h_word = int_to_arabic_words(hh)
        if mm == 0:
            return f"السَّاعَة {h_word} تَمَاماً"
        if mm == 15:
            return f"{h_word} وَالرُّبْع"
        if mm == 30:
            return f"{h_word} وَالنِّصْف"
        return f"{h_word} وَ{int_to_arabic_words(mm)} دَقِيقَة"

    out = re.sub(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)", _clock, out)

    # Common Arabic & ISO currencies
    out = re.sub(r"\$\s*(\d+(?:\.\d+)?)", lambda m: f"{_num_str(m.group(1))} دُولَار", out)
    out = re.sub(r"(\d+(?:\.\d+)?)\s*\$", lambda m: f"{_num_str(m.group(1))} دُولَار", out)
    out = re.sub(r"€\s*(\d+(?:\.\d+)?)", lambda m: f"{_num_str(m.group(1))} يُورُو", out)
    out = re.sub(r"£\s*(\d+(?:\.\d+)?)", lambda m: f"{_num_str(m.group(1))} جُنَيْه إِسْتِرْلِينِي", out)
    currency_map = (
        (r"ر\.س\.?", "رِيَال سُعُودِي"),
        (r"ر\.ي\.?", "رِيَال يَمَنِي"),
        (r"د\.إ\.?", "دِرْهَم إِمَارَاتِي"),
        (r"ج\.م\.?", "جُنَيْه مِصْرِي"),
        (r"د\.ك\.?", "دِينَار كُوَيْتِي"),
        (r"ر\.ق\.?", "رِيَال قَطَرِي"),
        (r"ر\.ع\.?", "رِيَال عُمَانِي"),
        (r"د\.أ\.?", "دِينَار أُرْدُنِي"),
        (r"د\.ب\.?", "دِينَار بَحْرَيْنِي"),
        (r"SAR", "رِيَال سُعُودِي"),
        (r"YER", "رِيَال يَمَنِي"),
        (r"AED", "دِرْهَم إِمَارَاتِي"),
        (r"EGP", "جُنَيْه مِصْرِي"),
        (r"KWD", "دِينَار كُوَيْتِي"),
        (r"QAR", "رِيَال قَطَرِي"),
        (r"OMR", "رِيَال عُمَانِي"),
        (r"JOD", "دِينَار أُرْدُنِي"),
        (r"USD", "دُولَار أَمْرِيكِي"),
        (r"EUR", "يُورُو"),
    )
    for pat, spoken in currency_map:
        out = re.sub(
            rf"(\d+(?:\.\d+)?)\s*{pat}(?![A-Za-z])",
            lambda m, sp=spoken: f"{_num_str(m.group(1))} {sp}",
            out,
            flags=re.IGNORECASE,
        )

    # Common simple fractions & budget splits (50/30/20, 1/2, 1/4, 3/4, 1/3)
    out = re.sub(
        r"(?<!\d)(\d{1,3})/(\d{1,3})/(\d{1,3})(?!\d)",
        lambda m: (
            f"{int_to_arabic_words(int(m.group(1)))}، "
            f"{int_to_arabic_words(int(m.group(2)))}، "
            f"{int_to_arabic_words(int(m.group(3)))}"
        ),
        out,
    )
    frac_map = {"1/2": "نِصْف", "1/4": "رُبْع", "3/4": "ثَلَاثَة أَرْبَاع", "1/3": "ثُلُث", "2/3": "ثُلُثَان"}
    for frac, spoken in frac_map.items():
        out = re.sub(rf"(?<![\d/]){re.escape(frac)}(?![\d/])", spoken, out)

    # Common metric units right after numbers
    unit_map = {
        "كم": "كِيلُومِتْر",
        "كلم": "كِيلُومِتْر",
        "سم": "سَنْتِيمِتْر",
        "مم": "مِلِّيمِتْر",
        "كجم": "كِيلُوجِرَام",
        "كغ": "كِيلُوجِرَام",
    }
    for abbr, spoken in unit_map.items():
        out = re.sub(
            rf"(\d+(?:\.\d+)?)\s*{abbr}\b",
            lambda m, sp=spoken: f"{_num_str(m.group(1))} {sp}",
            out,
        )

    # Ranges like 5-10
    out = re.sub(
        r"\b(\d+)\s*[-–]\s*(\d+)\b",
        lambda m: f"مِنْ {int_to_arabic_words(int(m.group(1)))} إِلَى {int_to_arabic_words(int(m.group(2)))}",
        out,
    )

    # Decimals & integers (use numeric boundary so Arabic prefixes like `و12.5` work cleanly!)
    out = re.sub(r"(?<!\d)(\d+\.\d+)(?!\d)", lambda m: _num_str(m.group(1)), out)
    out = re.sub(r"(?<![A-Za-z0-9])(\d{1,9})(?![A-Za-z0-9])", lambda m: int_to_arabic_words(int(m.group(1))), out)
    return out


def _num_str(num: str) -> str:
    if "." in num:
        a, b = num.split(".", 1)
        if b == "5":
            return f"{int_to_arabic_words(int(a))} وَنِصْف"
        if b == "25":
            return f"{int_to_arabic_words(int(a))} وَرُبْع"
        if b == "75":
            return f"{int_to_arabic_words(int(a))} وَثَلَاثَة أَرْبَاع"
        # Preserve leading zeros in fractional part (e.g. 12.05 -> فَاصِلَة صِفْر خَمْسَة)
        if b.startswith("0") and len(b) > 1:
            zeros = " ".join("صِفْر" for _ in b[: len(b) - len(b.lstrip("0"))])
            tail = b.lstrip("0")
            tail_w = f" {int_to_arabic_words(int(tail))}" if tail else ""
            return f"{int_to_arabic_words(int(a))} فَاصِلَة {zeros}{tail_w}"
        return f"{int_to_arabic_words(int(a))} فَاصِلَة {int_to_arabic_words(int(b))}"
    return int_to_arabic_words(int(num))


# ------------------------------------------------------------------ custom dictionary & optional mishkal
def load_custom_pronunciation(path: Optional[Path] = None) -> Dict[str, str]:
    target = path or CUSTOM_DICT_PATH
    if not target.is_file():
        return {}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items() if k and v and not str(k).startswith("_")}
    except Exception:
        return {}
    return {}


_MISHKAL_VOCALIZER = None
_MISHKAL_TRIED = False


def _try_mishkal_vocalize(text: str) -> str:
    global _MISHKAL_VOCALIZER, _MISHKAL_TRIED
    if not _MISHKAL_TRIED:
        _MISHKAL_TRIED = True
        try:
            import mishkal.tashkeel  # type: ignore[import-not-found]
            _MISHKAL_VOCALIZER = mishkal.tashkeel.TashkeelClass()
        except Exception:
            _MISHKAL_VOCALIZER = None
    if _MISHKAL_VOCALIZER is None:
        return text
    try:
        return str(_MISHKAL_VOCALIZER.tashkeel(text)).strip()
    except Exception:
        return text


def apply_auto_tashkeel(text: str, custom_map: Optional[Dict[str, str]] = None, use_mishkal: bool = False) -> str:
    """Apply curated tashkeel ONLY to unvocalized Arabic words (never overwrites manual diacritics)."""
    if not text:
        return text
    lex = dict(AUTO_TASHKEEL_LEXICON)
    if custom_map:
        lex.update(custom_map)

    tokens = re.split(r"(\s+|[،؛؟!\.\:,—\(\)\"\'«»])", text)
    out: List[str] = []
    for tok in tokens:
        if not tok or not _AR_LETTER_RE.search(tok):
            out.append(tok)
            continue
        # Respect author's explicit internal tashkeel (ignore lone trailing tanween on everyday words like جداً/أيضاً!)
        if re.search(r"[\u064E-\u0652\u0670]", tok):
            out.append(tok)
            continue
        if tok in lex:
            out.append(lex[tok])
        elif tok.startswith("و") and tok[1:] in lex:
            out.append("وَ" + lex[tok[1:]])
        elif tok.startswith("ب") and tok[1:] in lex:
            out.append("بِ" + lex[tok[1:]])
        elif tok.startswith("ل") and tok[1:] in lex:
            out.append("لِ" + lex[tok[1:]])
        elif tok.startswith("ف") and tok[1:] in lex:
            out.append("فَ" + lex[tok[1:]])
        else:
            out.append(tok)
    joined = "".join(out)
    if use_mishkal:
        joined = _try_mishkal_vocalize(joined)
    return joined


def clean_arabic_tts(text: str, custom_map: Optional[Dict[str, str]] = None) -> str:
    """Backwards-compatible Arabic cleaner (loanwords, symbols, tatweel, pause waqf)."""
    if not text:
        return text
    out = _TATWEEL_ZW_RE.sub("", text)
    out = _DECOR_RE.sub("", out)
    for pat, rep in CORE_LOANWORD_MAP:
        out = re.sub(pat, rep, out)
    if custom_map:
        for word, replacement in custom_map.items():
            out = re.sub(r"\b%s\b" % re.escape(word), replacement, out)
    out = _AR_PAUSE_DIAC_RE.sub("", out)
    return re.sub(r"\s+", " ", out).strip()


def prepare_arabic_speech(
    text: str,
    custom_map: Optional[Dict[str, str]] = None,
    verbalize_numbers: bool = True,
    auto_tashkeel: bool = True,
    use_mishkal: bool = False,
) -> str:
    """Full broadcast Arabic TTS pre-processor invoked right before speech synthesis.

    Pipeline:
      1. Strip tatweel, zero-width chars, decorative emojis/markdown symbols.
      2. Load optional `<repo>/pronunciation_ar.json` + skill `custom_map`.
      3. Apply extended tech/brand/acronym phonetic Arabicization.
      4. Verbalize numbers, decimals, years, currencies, units, ranges into Arabic words.
      5. Apply curated auto-tashkeel ONLY to unvocalized words (preserves manual diacritics!).
      6. Normalize punctuation pauses (`؟!`, `...`) & strip trailing tanween/harakat before pauses (Waqf).
    """
    if not text:
        return text
    out = _TATWEEL_ZW_RE.sub("", text)
    out = _DECOR_RE.sub("", out)
    out = re.sub(r"؟!|!؟", "؟", out)
    out = re.sub(r"\.\.+", "، ", out)

    merged_custom = load_custom_pronunciation()
    if custom_map:
        merged_custom.update(custom_map)

    # Apply extended tech/brand/acronym phonetics first (protects `4K`, `2D`, `3D` before number verbalizer!)
    for pat, rep in EXTENDED_PHONETIC_MAP:
        out = re.sub(pat, rep, out, flags=re.IGNORECASE)
    # Verbalize percentages, currencies, units, decimals & integers BEFORE core `%` -> `بالمئة`!
    if verbalize_numbers:
        out = verbalize_arabic_numbers(out)
    for pat, rep in CORE_LOANWORD_MAP:
        out = re.sub(pat, rep, out)
    for word, replacement in merged_custom.items():
        out = re.sub(r"\b%s\b" % re.escape(word), replacement, out)

    if auto_tashkeel:
        out = apply_auto_tashkeel(out, use_mishkal=use_mishkal)

    # Arabic Waqf: strip trailing short vowels right before pauses so TTS stops naturally
    out = _AR_PAUSE_DIAC_RE.sub("", out)
    out = re.sub(r"\s*([،؛؟!:,])\s*", r"\1 ", out)
    return re.sub(r"\s+", " ", out).strip()


def pre_diacritize_with_openrouter(
    text: str,
    model: str = "google/gemini-2.0-flash-001",
    api_key: Optional[str] = None,
    timeout: int = 30,
    cache_dir: Optional[Path] = None,
) -> str:
    """Opt-in contextual Arabic diacritization via OpenRouter LLM (requires OPENROUTER_API_KEY).

    Includes SHA-256 disk caching (so re-renders never pay twice), markdown-fence stripping,
    and a word-count drift guard so hallucinated commentary never leaks into narration audio.
    """
    import hashlib
    import urllib.request

    key = api_key or os.environ.get("OPENROUTER_API_KEY")
    if not key or not text or not text.strip():
        return text

    cdir = Path(cache_dir) if cache_dir else (REPO_ROOT / ".text-cache" / "tashkeel")
    digest = hashlib.sha256(f"{model}|{text}".encode("utf-8")).hexdigest()[:24]
    cpath = cdir / f"{digest}.txt"
    if cpath.is_file():
        cached = cpath.read_text(encoding="utf-8").strip()
        if cached:
            return cached

    payload = {
        "model": model,
        "temperature": 0.1,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are an expert Arabic broadcast linguist. Add accurate contextual tashkeel (diacritics) "
                    "to the Arabic text for natural TTS pronunciation. Preserve words and punctuation verbatim; "
                    "return ONLY the diacritized Arabic text with no commentary."
                ),
            },
            {"role": "user", "content": text},
        ],
    }
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        out = str(data["choices"][0]["message"]["content"]).strip()
        # Strip accidental markdown code fences
        out = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", out).strip()
        if not out:
            return text
        # Safety guard: reject LLM output if word count drifts >15% from source
        src_words = max(1, len(text.split()))
        out_words = len(out.split())
        if abs(out_words - src_words) > max(2, int(src_words * 0.15)):
            return text
        try:
            cdir.mkdir(parents=True, exist_ok=True)
            cpath.write_text(out, encoding="utf-8")
        except OSError:
            pass
        return out
    except Exception:
        return text


def audit_arabic_tts_text(text: str) -> Dict[str, object]:
    """Audit Arabic narration script before spending TTS credits."""
    raw = text or ""
    letters = len(_AR_LETTER_RE.findall(raw))
    diacs = len(_DIAC_RE.findall(raw))
    ratio = (diacs / letters) if letters else 0.0
    digits = re.findall(r"\d+", raw.translate(_AR_INDIC_DIGITS))
    latin = re.findall(r"[A-Za-z]{2,}", raw)
    times = re.findall(r"(?<!\d)\d{1,2}:\d{2}(?!\d)", raw.translate(_AR_INDIC_DIGITS))
    has_tatweel = "\u0640" in raw
    clauses = [c.strip() for c in re.split(r"[،؛\.؟!]", raw) if c.strip()]
    long_clauses = [c for c in clauses if len(c.split()) > 16]
    warnings: List[str] = []
    if letters >= 15 and ratio < 0.12:
        warnings.append("نسبة التشكيل منخفضة — يُنصح باستخدام prepare_arabic_speech أو كتابة التشكيل الكامل في حقل tts.")
    if digits:
        warnings.append(f"أرقام غير منطوقة نصياً: {digits[:5]}")
    if times:
        warnings.append(f"أوقات بصيغة رقمية (ستُحوّل تلقائياً): {times[:4]}")
    if latin:
        warnings.append(f"كلمات لاتينية قد تضعف النطق: {latin[:5]}")
    if has_tatweel:
        warnings.append("يحتوي النص على كشيدة/تطويل (ـ) قد يشوّه النطق.")
    if long_clauses:
        warnings.append("توجد جمل طويلة (>16 كلمة) بدون فاصلة — أضف فواصل لتحسين التنفّس.")
    if raw.strip() and letters >= 12 and raw.strip()[-1] not in ".؟!،؛:":
        warnings.append("يُفضّل إنهاء الفقرة بعلامة وقف (. أو ؟ أو !) لضبط التوقّف الصوتي.")
    return {
        "arabic_letters": letters,
        "diacritics": diacs,
        "diacritization_ratio": round(ratio, 3),
        "raw_digits": digits,
        "time_tokens": times,
        "latin_tokens": latin,
        "has_tatweel": has_tatweel,
        "long_clauses": len(long_clauses),
        "warnings": warnings,
        "ready": len(warnings) == 0,
    }
