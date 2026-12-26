"""Shared Arabic text detection and shaping."""

import re
from functools import lru_cache
from typing import Optional

ARABIC_RE = re.compile(r"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff]")


def has_arabic(text: Optional[str]) -> bool:
    return bool(ARABIC_RE.search(text or ""))


@lru_cache(maxsize=1)
def _arabic_reshaper():
    try:
        import arabic_reshaper
    except ImportError as exc:
        raise RuntimeError("Arabic shaping requires arabic-reshaper") from exc
    return arabic_reshaper.ArabicReshaper({"use_unshaped_instead_of_isolated": True})


def shape_text(text: str, rtl: Optional[bool] = None) -> str:
    if not text:
        return text
    is_arabic = has_arabic(text)
    if not is_arabic and not rtl:
        return text
    try:
        from bidi.algorithm import get_display
    except ImportError as exc:
        raise RuntimeError("Bidirectional text layout requires python-bidi") from exc
    shaped = _arabic_reshaper().reshape(text) if is_arabic else text
    return get_display(shaped, base_dir="R" if (rtl or is_arabic) else None)
