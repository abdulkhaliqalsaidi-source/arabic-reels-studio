"""Render a native text timeline layer as a transparent, shaped PNG.

Supports classic rectangular backgrounds (default, fully backward compatible) and
opt-in broadcast styles: glass_card, pill, and lower_third with 2x supersampled
rounded cards, Gaussian drop shadows, specular borders, accent bars, and
inline *keyword* color highlighting preserving RTL Arabic shaping.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Tuple

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont

from .arabic import has_arabic, shape_text
from .errors import ValidationError


_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_ARABIC_FONT = _REPOSITORY_ROOT / "ad-studio" / "fonts" / "Cairo-Black.ttf"
_DEFAULT_LATIN_FONT = _REPOSITORY_ROOT / "ad-studio" / "fonts" / "Inter-Black.otf"
_SUPPORTED_STYLES = {"classic", "glass_card", "pill", "lower_third"}
_SUPPORTED_ACCENT_BARS = {"none", "left", "right", "top", "bottom"}


def _load_font(font_path: Path, font_size: int) -> ImageFont.FreeTypeFont:
    try:
        layout_engine = ImageFont.Layout.BASIC if hasattr(ImageFont, "Layout") else None
        if layout_engine is not None:
            return ImageFont.truetype(str(font_path), font_size, layout_engine=layout_engine)
        return ImageFont.truetype(str(font_path), font_size)
    except OSError as exc:
        raise ValidationError("Could not load native text font %s: %s" % (font_path, exc)) from exc


def _draw_styled_card(
    width: int,
    height: int,
    style: str,
    background_color: Tuple[int, int, int, int],
    options: Dict[str, Any],
    rtl: bool,
) -> Tuple[Image.Image, int]:
    """Draw a 2x supersampled rounded card with optional shadow, border, and accent bar.

    Returns (canvas_rgba, shadow_inset_px).
    """
    ss = 2
    cw, ch = width * ss, height * ss
    shadow_blur = _integer_option(options, "shadow_blur", 12 if style != "classic" else 0, 0, 64)
    inset = min(min(width, height) // 8, max(0, int(shadow_blur * 1.1))) if shadow_blur > 0 else 0
    si = inset * ss
    box = [si, si, cw - si - 1, ch - si - 1]
    if style == "pill":
        radius = (box[3] - box[1]) // 2
    else:
        default_r = 24 if style == "glass_card" else 16
        radius = _integer_option(options, "corner_radius", default_r, 0, 256) * ss
        radius = min(radius, max(0, (box[3] - box[1]) // 2))

    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    if shadow_blur > 0:
        shadow_color = _color_option(options, "shadow_color", "#00000090")
        sh_off = options.get("shadow_offset", [0, 4])
        dx = int(sh_off[0]) * ss if isinstance(sh_off, (list, tuple)) and len(sh_off) == 2 else 0
        dy = int(sh_off[1]) * ss if isinstance(sh_off, (list, tuple)) and len(sh_off) == 2 else 4 * ss
        sh_layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh_layer)
        sd.rounded_rectangle([box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy],
                             radius=radius, fill=shadow_color)
        sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(radius=max(1, shadow_blur * ss // 2)))
        canvas = Image.alpha_composite(canvas, sh_layer)

    card = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle(box, radius=radius, fill=background_color)

    # Subtle top specular sheen on glass_card for studio polish.
    if style == "glass_card" and background_color[3] > 0:
        sheen_h = max(ss * 2, (box[3] - box[1]) // 3)
        sheen_mask = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(sheen_mask).rounded_rectangle(box, radius=radius, fill=255)
        sheen = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        shd = ImageDraw.Draw(sheen)
        for y in range(box[1], min(box[3], box[1] + sheen_h)):
            frac = 1.0 - (y - box[1]) / max(1.0, sheen_h)
            alpha = int(24 * (frac ** 1.6))
            shd.line([(box[0], y), (box[2], y)], fill=(255, 255, 255, alpha))
        sheen.putalpha(Image.composite(sheen.getchannel("A"), Image.new("L", (cw, ch), 0), sheen_mask))
        card = Image.alpha_composite(card, sheen)

    # Optional accent edge bar.
    default_bar = ("right" if rtl else "left") if style == "lower_third" else "none"
    accent_bar = str(options.get("accent_bar", default_bar)).lower()
    if accent_bar not in _SUPPORTED_ACCENT_BARS:
        raise ValidationError("Native text accent_bar must be one of: %s" % ", ".join(sorted(_SUPPORTED_ACCENT_BARS)))
    if accent_bar != "none":
        bar_color = _color_option(options, "accent_color", "#F4C430")
        bar_w = _integer_option(options, "accent_bar_width", 8, 2, 48) * ss
        bar_mask = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(bar_mask).rounded_rectangle(box, radius=radius, fill=255)
        bar_layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bar_layer)
        if accent_bar == "right":
            bd.rectangle([box[2] - bar_w, box[1], box[2], box[3]], fill=bar_color)
        elif accent_bar == "left":
            bd.rectangle([box[0], box[1], box[0] + bar_w, box[3]], fill=bar_color)
        elif accent_bar == "top":
            bd.rectangle([box[0], box[1], box[2], box[1] + bar_w], fill=bar_color)
        elif accent_bar == "bottom":
            bd.rectangle([box[0], box[3] - bar_w, box[2], box[3]], fill=bar_color)
        bar_layer.putalpha(Image.composite(bar_layer.getchannel("A"), Image.new("L", (cw, ch), 0), bar_mask))
        card = Image.alpha_composite(card, bar_layer)

    border_width = _integer_option(options, "border_width", 2 if style in ("glass_card", "pill") else 0, 0, 24) * ss
    if border_width > 0:
        border_color = _color_option(options, "border_color", "#FFFFFF30")
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle(box, radius=radius, outline=border_color, width=border_width)

    canvas = Image.alpha_composite(canvas, card)
    return canvas.resize((width, height), resample=Image.LANCZOS), inset


def _parse_marked_word(raw_word: str) -> Tuple[str, bool]:
    """Parse *word* inline emphasis marker without breaking punctuation."""
    if len(raw_word) >= 3 and raw_word.startswith("*") and raw_word.endswith("*"):
        return raw_word[1:-1], True
    if raw_word.startswith("*") and raw_word.rstrip(".,،؛:!؟…\"'").endswith("*"):
        stripped = raw_word.rstrip(".,،؛:!؟…\"'")
        tail = raw_word[len(stripped):]
        if len(stripped) >= 3:
            return stripped[1:-1] + tail, True
    return raw_word, False


def render_text_layer(text: str, width: int, height: int, options: Dict[str, Any]) -> Image.Image:
    """Return an RGBA canvas with wrapped, shaped text and optional styling.

    Supported classic options: font_path, font_size, color, align, valign, padding,
    line_spacing, background, stroke_color, and stroke_width.
    Broadcast opt-in options: style (classic|glass_card|pill|lower_third),
    corner_radius, border_color, border_width, shadow_blur, shadow_color,
    shadow_offset, accent_bar, accent_bar_width, accent_color, highlight_color.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValidationError("Native text clips require non-empty metadata.text")
    if width <= 0 or height <= 0:
        raise ValidationError("Native text layer dimensions must be positive")

    options = options or {}
    is_arabic = has_arabic(text)
    style = str(options.get("style", "classic")).lower()
    if style not in _SUPPORTED_STYLES:
        raise ValidationError("Native text style must be one of: %s" % ", ".join(sorted(_SUPPORTED_STYLES)))

    font_size = _integer_option(options, "font_size", 64, 8, 512)
    padding = _integer_option(options, "padding", max(8, font_size // 3), 0, min(width, height))
    stroke_width = _integer_option(options, "stroke_width", 0, 0, 64)
    line_spacing = _integer_option(options, "line_spacing", max(0, font_size // 5), 0, 2048)

    font_value = options.get("font_path")
    if font_value:
        font_path = Path(str(font_value)).expanduser()
        if not font_path.is_absolute():
            font_path = _REPOSITORY_ROOT / font_path
    else:
        font_path = _DEFAULT_ARABIC_FONT if is_arabic else _DEFAULT_LATIN_FONT
    if not font_path.is_file():
        raise ValidationError("Native text font does not exist: %s" % font_path)
    font = _load_font(font_path, font_size)

    color = _color_option(options, "color", "#FFFFFF")
    highlight_color = _color_option(options, "highlight_color", options.get("accent_color", "#FFD43B"))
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

    shadow_inset = 0
    if style != "classic" and background_color is not None:
        image, shadow_inset = _draw_styled_card(width, height, style, background_color, options, rtl)
    else:
        image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        if background_color is not None:
            ImageDraw.Draw(image).rectangle((0, 0, width - 1, height - 1), fill=background_color)

    eff_pad = padding + shadow_inset
    if width - eff_pad * 2 <= 0 or height - eff_pad * 2 <= 0:
        eff_pad = padding
    if width - eff_pad * 2 <= 0 or height - eff_pad * 2 <= 0:
        raise ValidationError("Native text padding leaves no drawable area")

    draw = ImageDraw.Draw(image)
    max_width = width - eff_pad * 2
    has_markup = "*" in text
    lines = _wrap_lines(text, draw, font, max_width, rtl, strip_markup=has_markup)
    if len(lines) > 100:
        raise ValidationError("Native text produces more than 100 lines")

    measured: List[Tuple[str, List[Tuple[str, bool]], tuple[int, int, int, int]]] = []
    for logical_line in lines:
        tokens = [_parse_marked_word(w) for w in logical_line.split()] if has_markup else []
        plain = " ".join(w for w, _ in tokens) if has_markup else logical_line
        shaped = shape_text(plain, rtl=rtl)
        bounds = draw.textbbox((0, 0), shaped or " ", font=font, stroke_width=stroke_width)
        measured.append((shaped, tokens, bounds))

    heights = [bounds[3] - bounds[1] for _, _, bounds in measured]
    total_height = sum(heights) + line_spacing * max(0, len(measured) - 1)
    if total_height > height - eff_pad * 2:
        raise ValidationError("Native text does not fit the requested layer height")
    if valign == "top":
        cursor_y = eff_pad
    elif valign == "bottom":
        cursor_y = height - eff_pad - total_height
    else:
        cursor_y = (height - total_height) / 2

    space_w = draw.textlength(" ", font=font)
    for (shaped, tokens, bounds), line_height in zip(measured, heights):
        if has_markup and tokens and any(flag for _, flag in tokens):
            # Token-level colored rendering respecting RTL visual order.
            shaped_tokens = [(shape_text(word, rtl=rtl), flag) for word, flag in tokens]
            tok_widths = [draw.textlength(st, font=font) for st, _ in shaped_tokens]
            line_width = sum(tok_widths) + space_w * max(0, len(shaped_tokens) - 1)
            if align == "left":
                x_left = eff_pad
            elif align == "right":
                x_left = width - eff_pad - line_width
            else:
                x_left = (width - line_width) / 2
            if rtl:
                cursor_x = x_left + line_width
                for (st, is_hi), tw in zip(shaped_tokens, tok_widths):
                    cursor_x -= tw
                    draw.text(
                        (cursor_x, cursor_y - bounds[1]), st, font=font,
                        fill=highlight_color if is_hi else color,
                        stroke_width=stroke_width, stroke_fill=stroke_color,
                    )
                    cursor_x -= space_w
            else:
                cursor_x = x_left
                for (st, is_hi), tw in zip(shaped_tokens, tok_widths):
                    draw.text(
                        (cursor_x, cursor_y - bounds[1]), st, font=font,
                        fill=highlight_color if is_hi else color,
                        stroke_width=stroke_width, stroke_fill=stroke_color,
                    )
                    cursor_x += tw + space_w
        else:
            line_width = draw.textlength(shaped, font=font)
            if align == "left":
                x = eff_pad
            elif align == "right":
                x = width - eff_pad - line_width
            else:
                x = (width - line_width) / 2
            draw.text(
                (x, cursor_y - bounds[1]), shaped, font=font, fill=color,
                stroke_width=stroke_width, stroke_fill=stroke_color,
            )
        cursor_y += line_height + line_spacing
    return image


def _wrap_lines(text: str, draw: ImageDraw.ImageDraw, font: ImageFont.FreeTypeFont,
                max_width: int, rtl: bool, strip_markup: bool = False) -> List[str]:
    lines: List[str] = []
    for paragraph in text.splitlines() or [text]:
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = ""
        for word in words:
            candidate = (current + " " + word).strip()
            plain_cand = (
                " ".join(_parse_marked_word(w)[0] for w in candidate.split())
                if strip_markup else candidate
            )
            shaped = shape_text(plain_cand, rtl=rtl)
            if draw.textlength(shaped, font=font) <= max_width:
                current = candidate
                continue
            if current:
                lines.append(current)
                current = word
            else:
                raise ValidationError("A word is wider than the native text layer")
            plain_cur = _parse_marked_word(current)[0] if strip_markup else current
            if draw.textlength(shape_text(plain_cur, rtl=rtl), font=font) > max_width:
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
