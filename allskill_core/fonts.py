"""Central font resolution and Pillow-13-safe TrueType font loading."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, List, Optional

from PIL import ImageFont

from .errors import ValidationError

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
CENTRAL_FONTS_DIR = _REPOSITORY_ROOT / "assets" / "fonts"

_DEFAULT_ARABIC_NAME = "Cairo-Black.ttf"
_DEFAULT_LATIN_NAME = "Inter-Black.otf"
_DEFAULT_LABEL_LATIN_NAME = "Inter-Bold.otf"

_FALLBACK_FONT_DIRS = (
    _REPOSITORY_ROOT / "ad-studio" / "fonts",
    _REPOSITORY_ROOT / "mapdocs" / "fonts",
    _REPOSITORY_ROOT / "mony" / "fonts",
    _REPOSITORY_ROOT / "stickman" / "fonts",
    _REPOSITORY_ROOT / "parking-tutorial-video-skill" / "fonts",
    _REPOSITORY_ROOT / "2d-animated-ad-creator-skill" / "fonts",
    _REPOSITORY_ROOT / "kids-stories" / "engine" / "remotion" / "public" / "fonts",
)


def resolve_font_path(
    filename: str,
    extra_dirs: Optional[Iterable[Path]] = None,
) -> Path:
    """Resolve a font filename from assets/fonts first, then known skill fallbacks."""
    search_dirs: List[Path] = [CENTRAL_FONTS_DIR]
    if extra_dirs:
        search_dirs.extend(Path(d) for d in extra_dirs)
    search_dirs.extend(_FALLBACK_FONT_DIRS)

    for folder in search_dirs:
        candidate = folder / filename
        if candidate.is_file():
            return candidate
    raise ValidationError("Font %r not found in central library or skill fallbacks" % filename)


def default_arabic_font_path() -> Path:
    return resolve_font_path(_DEFAULT_ARABIC_NAME)


def default_latin_font_path(bold_only: bool = False) -> Path:
    name = _DEFAULT_LABEL_LATIN_NAME if bold_only else _DEFAULT_LATIN_NAME
    return resolve_font_path(name)


def load_truetype_font(font_path: Path | str, font_size: int) -> ImageFont.FreeTypeFont:
    """Load a TrueType/OpenType font with Layout.BASIC so shaped Arabic is not double-reversed."""
    path = Path(font_path)
    size = max(1, int(font_size))
    try:
        layout_engine = ImageFont.Layout.BASIC if hasattr(ImageFont, "Layout") else None
        if layout_engine is not None:
            return ImageFont.truetype(str(path), size, layout_engine=layout_engine)
        return ImageFont.truetype(str(path), size)
    except OSError as exc:
        raise ValidationError("Could not load font %s: %s" % (path, exc)) from exc


def list_available_fonts() -> List[Path]:
    """Return sorted font files available in the central library."""
    if not CENTRAL_FONTS_DIR.is_dir():
        return []
    return sorted(
        p for p in CENTRAL_FONTS_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in (".ttf", ".otf")
    )
