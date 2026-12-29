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

# Weight-aware font registry across the central SIL OFL library.
# Backwards compatible: default_arabic_font_path() still returns Cairo-Black.ttf.
FONT_WEIGHT_MAP: dict[tuple[str, str], str] = {
    ("cairo", "regular"): "Cairo-Variable.ttf",
    ("cairo", "medium"): "Cairo-Variable.ttf",
    ("cairo", "bold"): "Cairo-Variable.ttf",
    ("cairo", "black"): "Cairo-Black.ttf",
    ("tajawal", "regular"): "Tajawal-Regular.ttf",
    ("tajawal", "medium"): "Tajawal-Medium.ttf",
    ("tajawal", "bold"): "Tajawal-Bold.ttf",
    ("tajawal", "black"): "Tajawal-Black.ttf",
    ("inter", "regular"): "Inter-Bold.otf",
    ("inter", "medium"): "Inter-Bold.otf",
    ("inter", "bold"): "Inter-Bold.otf",
    ("inter", "black"): "Inter-Black.otf",
    ("mono", "bold"): "DejaVuSansMono-Bold.ttf",
}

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
    weight: Optional[str] = None,
) -> Path:
    """Resolve a font filename or family name (+ optional weight) from assets/fonts first."""
    target_name = filename
    if weight:
        key = (Path(filename).stem.split("-")[0].lower(), weight.strip().lower())
        target_name = FONT_WEIGHT_MAP.get(key, filename)
    elif filename.strip().lower() in ("cairo", "tajawal", "inter", "mono"):
        fam = filename.strip().lower()
        target_name = FONT_WEIGHT_MAP.get((fam, "black"), FONT_WEIGHT_MAP.get((fam, "bold"), filename))

    search_dirs: List[Path] = [CENTRAL_FONTS_DIR]
    if extra_dirs:
        search_dirs.extend(Path(d) for d in extra_dirs)
    search_dirs.extend(_FALLBACK_FONT_DIRS)

    for folder in search_dirs:
        candidate = folder / target_name
        if candidate.is_file():
            return candidate
    if target_name != filename:
        for folder in search_dirs:
            candidate = folder / filename
            if candidate.is_file():
                return candidate
    raise ValidationError("Font %r not found in central library or skill fallbacks" % filename)


def resolve_font_family(family: str = "cairo", weight: str = "black") -> Path:
    """Resolve a font family ('cairo', 'tajawal', 'inter', 'mono') at the requested weight."""
    fam = (family or "cairo").strip().lower()
    wt = (weight or "black").strip().lower()
    mapped = FONT_WEIGHT_MAP.get((fam, wt)) or FONT_WEIGHT_MAP.get((fam, "black")) or _DEFAULT_ARABIC_NAME
    return resolve_font_path(mapped)


def default_arabic_font_path(weight: str = "black", family: str = "cairo") -> Path:
    wt = (weight or "black").strip().lower()
    fam = (family or "cairo").strip().lower()
    if fam == "cairo" and wt == "black":
        return resolve_font_path(_DEFAULT_ARABIC_NAME)
    return resolve_font_family(fam, wt)


def default_latin_font_path(bold_only: bool = False, weight: Optional[str] = None) -> Path:
    if weight:
        return resolve_font_family("inter", weight)
    name = _DEFAULT_LABEL_LATIN_NAME if bold_only else _DEFAULT_LATIN_NAME
    return resolve_font_path(name)


def load_truetype_font(
    font_path: Path | str,
    font_size: int,
    weight: Optional[str] = None,
) -> ImageFont.FreeTypeFont:
    """Load a TrueType/OpenType font with Layout.BASIC so shaped Arabic is not double-reversed.

    Supports Pillow variable-font weight axis when Cairo-Variable.ttf is loaded with `weight`.
    """
    path = Path(font_path)
    size = max(1, int(font_size))
    try:
        layout_engine = ImageFont.Layout.BASIC if hasattr(ImageFont, "Layout") else None
        if layout_engine is not None:
            fnt = ImageFont.truetype(str(path), size, layout_engine=layout_engine)
        else:
            fnt = ImageFont.truetype(str(path), size)
        if weight and path.name.lower().endswith("-variable.ttf") and hasattr(fnt, "set_variation_by_axes"):
            axis_val = {"regular": 400, "medium": 500, "semibold": 600, "bold": 700, "extrabold": 800, "black": 900}.get(
                weight.strip().lower(), 700
            )
            try:
                fnt.set_variation_by_axes([axis_val])
            except (OSError, ValueError):
                pass
        return fnt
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
