"""Render a native text timeline layer as a transparent, shaped PNG."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from PIL import Image, ImageColor, ImageDraw, ImageFont

from .arabic import has_arabic, shape_text
from .errors import ValidationError


_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_ARABIC_FONT = _REPOSITORY_ROOT / "ad-studio" / "fonts" / "Cairo-Black.ttf"
_DEFAULT_LATIN_FONT = _REPOSITORY_ROOT / "ad-studio" / "fonts" / "Inter-Black.otf"


def render_text_layer(text: str, width: int, height: int, options: Dict[str, Any]) -> Image.Image:
    """Return an RGBA canvas with wrapped, shaped text and optional styling.

    Supported options: font_path, font_size, color, align, valign, padding,
    line_spacing, background, stroke_color, and stroke_width.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValidationError("Native text clips require non-empty metadata.text")
    if width <= 0 or height <= 0:
        raise ValidationError("Native text layer dimensions must be positive")

    options = options or {}
    is_arabic = has_arabic(text)
    font_size = _integer_option(options, "font_size", 64, 8, 512)
    padding = _integer_option(options, "padding", max(8, font_size // 3), 0, min(width, height))
    stroke_width = _integer_option(options, "stroke_width", 0, 0, 64)
    line_spacing = _integer_option(options, "line_spacing", max(0, font_size // 5), 0, 2048)
    if width - padding * 2 <= 0 or height - padding * 2 <= 0:
        raise ValidationError("Native text padding leaves no drawable area")

    font_value = options.get("font_path")
    if font_value:
        font_path = Path(str(font_value)).expanduser()
        if not font_path.is_absolute():
            font_path = _REPOSITORY_ROOT / font_path
    else:
        font_path = _DEFAULT_ARABIC_FONT if is_arabic else _DEFAULT_LATIN_FONT
    if not font_path.is_file():
        raise ValidationError("Native text font does not exist: %s" % font_path)
    try:
        font = ImageFont.truetype(str(font_path), font_size)
    except OSError as exc:
        raise ValidationError("Could not load native text font %s: %s" % (font_path, exc)) from exc

    color = _color_option(options, "color", "#FFFFFF")
    stroke_color = _color_option(options, "stroke_color", "#000000")
    background = options.get("background")
    background_color = _parse_color(background, "background") if background is not None else None
    align = options.get("align", "right" if is_arabic else "left")
    valign = options.get("valign", "center")
    if align not in ("left", "center", "right"):
        raise ValidationError("Native text align must be left, center, or right")
    if valign not in ("top", "center", "bottom"):
        raise ValidationError("Native text valign must be top, center, or bottom")
    rtl = options.get("rtl", is_arabic)
    if not isinstance(rtl, bool):
        raise ValidationError("Native text rtl must be a boolean")

    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    if background_color is not None:
        draw.rectangle((0, 0, width - 1, height - 1), fill=background_color)

    max_width = width - padding * 2
    lines = _wrap_lines(text, draw, font, max_width, rtl)
    if len(lines) > 100:
        raise ValidationError("Native text produces more than 100 lines")
    measured: List[tuple[str, str, tuple[int, int, int, int]]] = []
    for logical_line in lines:
        shaped = shape_text(logical_line, rtl=rtl)
        bounds = draw.textbbox((0, 0), shaped or " ", font=font, stroke_width=stroke_width)
        measured.append((logical_line, shaped, bounds))

    heights = [bounds[3] - bounds[1] for _, _, bounds in measured]
    total_height = sum(heights) + line_spacing * max(0, len(measured) - 1)
    if total_height > height - padding * 2:
        raise ValidationError("Native text does not fit the requested layer height")
    if valign == "top":
        cursor_y = padding
    elif valign == "bottom":
        cursor_y = height - padding - total_height
    else:
        cursor_y = (height - total_height) / 2

    for (_, shaped, bounds), line_height in zip(measured, heights):
        line_width = draw.textlength(shaped, font=font)
        if align == "left":
            x = padding
        elif align == "right":
            x = width - padding - line_width
        else:
            x = (width - line_width) / 2
        draw.text(
            (x, cursor_y - bounds[1]), shaped, font=font, fill=color,
            stroke_width=stroke_width, stroke_fill=stroke_color,
        )
        cursor_y += line_height + line_spacing
    return image


def _wrap_lines(text: str, draw: ImageDraw.ImageDraw, font: ImageFont.FreeTypeFont,
                max_width: int, rtl: bool) -> List[str]:
    lines: List[str] = []
    for paragraph in text.splitlines() or [text]:
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = ""
        for word in words:
            candidate = (current + " " + word).strip()
            shaped = shape_text(candidate, rtl=rtl)
            if draw.textlength(shaped, font=font) <= max_width:
                current = candidate
                continue
            if current:
                lines.append(current)
                current = word
            else:
                raise ValidationError("A word is wider than the native text layer")
            if draw.textlength(shape_text(current, rtl=rtl), font=font) > max_width:
                raise ValidationError("A word is wider than the native text layer")
        lines.append(current)
    return lines


def _integer_option(options: Dict[str, Any], name: str, default: int, minimum: int, maximum: int) -> int:
    value = options.get(name, default)
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValidationError("Native text %s must be an integer between %d and %d" % (name, minimum, maximum))
    return value


def _color_option(options: Dict[str, Any], name: str, default: str):
    return _parse_color(options.get(name, default), name)


def _parse_color(value: Any, name: str):
    if not isinstance(value, str):
        raise ValidationError("Native text %s must be a color string" % name)
    try:
        return ImageColor.getcolor(value, "RGBA")
    except ValueError as exc:
        raise ValidationError("Native text %s is not a valid Pillow color: %s" % (name, value)) from exc
