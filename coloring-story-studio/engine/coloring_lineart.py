"""Offline Parametric Children's Coloring Book Line-Art Engine.

Generates crisp, publication-clean, pure black-and-white coloring book illustrations
(pure #FFFFFF background, smooth uniform #000000 outlines, closed colorable shapes,
zero color/gray shading/gradients/heavy black fills, zero embedded text).

Renders:
  - Consistent characters directly from CharacterProfile locks (species, face shape,
    ears/hair, clothing, signature accessories, body proportions, action, emotion).
  - Character turnaround reference sheets.
  - 16 distinct scene environments across 8 distinct camera compositions.
  - Rich library of closed-contour storybook props.
  - Welcoming storybook cover hero illustrations.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw

from .models import AGE_GROUPS, CharacterProfile, ILLUSTRATION_STYLES, StoryboardScene


def _stroke_width(age_group: str, style: str, ss: int = 2) -> int:
    base = AGE_GROUPS.get(age_group, AGE_GROUPS["6-8"])["stroke_width_px"]
    mult = ILLUSTRATION_STYLES.get(style, ILLUSTRATION_STYLES["classic_coloring_book"])["stroke_multiplier"]
    return max(3, int(round(base * mult * ss)))


def _finalize_pure_bw(canvas: Image.Image, target_w: int, target_h: int) -> Image.Image:
    """Downsample 2x supersampled drawing into crisp pure #000000 on #FFFFFF line art."""
    resized = canvas.resize((target_w, target_h), Image.LANCZOS).convert("L")
    # Strict threshold keeps clean uniform black outlines with zero gray shading haze.
    bw = resized.point(lambda p: 0 if p < 192 else 255).convert("RGB")
    return bw


# ---------------------------------------------------------------------------
# Clean closed-contour prop & background primitives
# ---------------------------------------------------------------------------

def _draw_sun(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, lw: int, style: str):
    rays = 10 if style == "whimsical_fantasy" else 8
    for i in range(rays):
        ang = i * (2 * math.pi / rays)
        r1 = r * 1.24
        r2 = r * (1.72 if i % 2 == 0 else 1.48)
        draw.line((cx + r1 * math.cos(ang), cy + r1 * math.sin(ang), cx + r2 * math.cos(ang), cy + r2 * math.sin(ang)), fill=(0, 0, 0), width=lw)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    if style in ("kawaii_coloring", "cute_cartoon_line_art", "simple_preschool"):
        er = max(3, int(r * 0.09))
        draw.ellipse((cx - r * 0.28 - er, cy - r * 0.12 - er, cx - r * 0.28 + er, cy - r * 0.12 + er), fill=(0, 0, 0))
        draw.ellipse((cx + r * 0.28 - er, cy - r * 0.12 - er, cx + r * 0.28 + er, cy - r * 0.12 + er), fill=(0, 0, 0))
        draw.arc((cx - r * 0.26, cy + r * 0.02, cx + r * 0.26, cy + r * 0.36), 15, 165, fill=(0, 0, 0), width=max(2, lw - 1))


def _draw_moon(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, lw: int):
    # Clean crescent outline using polygon arc points so interior stays 100% white & closed.
    pts = []
    for i in range(24):
        ang = -math.pi * 0.72 + (math.pi * 1.44) * (i / 23.0)
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    for i in range(23, -1, -1):
        ang = -math.pi * 0.56 + (math.pi * 1.12) * (i / 23.0)
        pts.append((cx + r * 0.42 + r * 0.78 * math.cos(ang), cy + r * 0.78 * math.sin(ang)))
    draw.polygon(pts, fill=(255, 255, 255), outline=(0, 0, 0), width=lw)


def _draw_star(draw: ImageDraw.ImageDraw, cx: float, cy: float, r_out: float, lw: int):
    r_in = r_out * 0.45
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        r = r_out if i % 2 == 0 else r_in
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    draw.polygon(pts, fill=(255, 255, 255), outline=(0, 0, 0), width=lw)


def _draw_cloud(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, lw: int):
    puffs = [
        (cx - r * 0.90, cy + r * 0.14, r * 0.50),
        (cx - r * 0.32, cy - r * 0.24, r * 0.64),
        (cx + r * 0.36, cy - r * 0.16, r * 0.58),
        (cx + r * 0.88, cy + r * 0.14, r * 0.46),
    ]
    for x, y, rad in puffs:
        draw.ellipse((x - rad, y - rad, x + rad, y + rad), fill=(0, 0, 0))
    draw.rectangle((cx - r * 0.90, cy + r * 0.08, cx + r * 0.88, cy + r * 0.62), fill=(0, 0, 0))
    for x, y, rad in puffs:
        ir = max(2, rad - lw)
        draw.ellipse((x - ir, y - ir, x + ir, y + ir), fill=(255, 255, 255))
    draw.rectangle((cx - r * 0.90 + lw * 0.4, cy + r * 0.08, cx + r * 0.88 - lw * 0.4, cy + r * 0.62 - lw), fill=(255, 255, 255))


def _draw_tree(draw: ImageDraw.ImageDraw, cx: float, base_y: float, h: float, lw: int, detailed: bool = False):
    tw = h * 0.16
    trunk_h = h * 0.48
    # Trunk
    draw.polygon(
        [(cx - tw * 0.65, base_y), (cx - tw * 0.42, base_y - trunk_h), (cx + tw * 0.42, base_y - trunk_h), (cx + tw * 0.65, base_y)],
        fill=(255, 255, 255), outline=(0, 0, 0), width=lw,
    )
    # Scalloped leafy crown (clean outer contour)
    cy = base_y - trunk_h - h * 0.22
    r = h * 0.28
    puffs = [
        (cx - r * 0.82, cy + r * 0.24, r * 0.62),
        (cx + r * 0.82, cy + r * 0.24, r * 0.62),
        (cx - r * 0.44, cy - r * 0.42, r * 0.64),
        (cx + r * 0.44, cy - r * 0.42, r * 0.64),
        (cx, cy - r * 0.56, r * 0.68),
        (cx, cy + r * 0.06, r * 0.72),
    ]
    for x, y, rad in puffs:
        draw.ellipse((x - rad, y - rad, x + rad, y + rad), fill=(0, 0, 0))
    for x, y, rad in puffs:
        ir = max(2, rad - lw)
        draw.ellipse((x - ir, y - ir, x + ir, y + ir), fill=(255, 255, 255))
    if detailed:
        # Clean decorative apples/leaves inside crown
        for dx, dy in [(-r * 0.45, 0), (r * 0.45, -r * 0.12), (0, -r * 0.35)]:
            ar = r * 0.16
            draw.ellipse((cx + dx - ar, cy + dy - ar, cx + dx + ar, cy + dy + ar), fill=(255, 255, 255), outline=(0, 0, 0), width=max(3, lw - 2))


def _draw_flower(draw: ImageDraw.ImageDraw, cx: float, base_y: float, h: float, lw: int):
    cy = base_y - h * 0.68
    r = h * 0.24
    draw.line((cx, cy + r, cx, base_y), fill=(0, 0, 0), width=lw)
    draw.ellipse((cx, base_y - h * 0.36, cx + r * 1.15, base_y - h * 0.14), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    for i in range(6):
        ang = i * math.pi / 3
        px = cx + r * 0.85 * math.cos(ang)
        py = cy + r * 0.85 * math.sin(ang)
        pr = r * 0.52
        draw.ellipse((px - pr, py - pr, px + pr, py + pr), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    cr = r * 0.48
    draw.ellipse((cx - cr, cy - cr, cx + cr, cy + cr), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)


def _draw_butterfly(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, lw: int):
    draw.ellipse((cx - r * 1.15, cy - r * 0.78, cx - r * 0.08, cy + r * 0.14), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    draw.ellipse((cx + r * 0.08, cy - r * 0.78, cx + r * 1.15, cy + r * 0.14), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    draw.ellipse((cx - r * 0.82, cy + r * 0.02, cx - r * 0.08, cy + r * 0.75), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    draw.ellipse((cx + r * 0.08, cy + r * 0.02, cx + r * 0.82, cy + r * 0.75), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    draw.rounded_rectangle((cx - r * 0.14, cy - r * 0.50, cx + r * 0.14, cy + r * 0.62), radius=max(4, int(r * 0.14)), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    draw.line((cx - r * 0.05, cy - r * 0.50, cx - r * 0.34, cy - r * 0.90), fill=(0, 0, 0), width=max(2, lw - 1))
    draw.line((cx + r * 0.05, cy - r * 0.50, cx + r * 0.34, cy - r * 0.90), fill=(0, 0, 0), width=max(2, lw - 1))


def _draw_rainbow(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, lw: int):
    for band in range(4):
        rad = r - band * (r * 0.12)
        draw.arc((cx - rad, cy - rad, cx + rad, cy + rad), 180, 360, fill=(0, 0, 0), width=lw)


def _draw_house(draw: ImageDraw.ImageDraw, cx: float, base_y: float, w: float, lw: int):
    h = w * 0.78
    draw.rectangle((cx - w * 0.5, base_y - h, cx + w * 0.5, base_y), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    draw.rectangle((cx + w * 0.22, base_y - h * 1.48, cx + w * 0.38, base_y - h * 1.0), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    draw.polygon([(cx - w * 0.62, base_y - h), (cx, base_y - h * 1.56), (cx + w * 0.62, base_y - h)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    draw.rounded_rectangle((cx - w * 0.14, base_y - h * 0.54, cx + w * 0.14, base_y), radius=int(w * 0.08), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    for wx in (cx - w * 0.32, cx + w * 0.32):
        draw.rectangle((wx - w * 0.10, base_y - h * 0.72, wx + w * 0.10, base_y - h * 0.44), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.line((wx, base_y - h * 0.72, wx, base_y - h * 0.44), fill=(0, 0, 0), width=max(2, lw - 2))
        draw.line((wx - w * 0.10, base_y - h * 0.58, wx + w * 0.10, base_y - h * 0.58), fill=(0, 0, 0), width=max(2, lw - 2))


def _draw_castle(draw: ImageDraw.ImageDraw, cx: float, base_y: float, w: float, lw: int):
    h = w * 0.68
    # Side towers
    for side in (-1, 1):
        tx = cx + side * w * 0.42
        tw = w * 0.22
        th = h * 1.15
        draw.rectangle((tx - tw / 2, base_y - th, tx + tw / 2, base_y), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.polygon([(tx - tw * 0.65, base_y - th), (tx, base_y - th - h * 0.45), (tx + tw * 0.65, base_y - th)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    # Main keep
    draw.rectangle((cx - w * 0.32, base_y - h, cx + w * 0.32, base_y), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    # Center spire
    draw.rectangle((cx - w * 0.12, base_y - h * 1.38, cx + w * 0.12, base_y - h), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    draw.polygon([(cx - w * 0.17, base_y - h * 1.38), (cx, base_y - h * 1.85), (cx + w * 0.17, base_y - h * 1.38)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    # Arched gate
    draw.rounded_rectangle((cx - w * 0.13, base_y - h * 0.56, cx + w * 0.13, base_y), radius=int(w * 0.12), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)


def _draw_prop(draw: ImageDraw.ImageDraw, prop_name: str, cx: float, cy: float, r: float, lw: int):
    p = (prop_name or "").lower()
    if p in ("lantern",):
        draw.arc((cx - r * 0.35, cy - r * 1.10, cx + r * 0.35, cy - r * 0.50), 180, 360, fill=(0, 0, 0), width=lw)
        draw.polygon([(cx - r * 0.45, cy - r * 0.62), (cx + r * 0.45, cy - r * 0.62), (cx + r * 0.32, cy - r * 0.85), (cx - r * 0.32, cy - r * 0.85)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.rounded_rectangle((cx - r * 0.45, cy - r * 0.62, cx + r * 0.45, cy + r * 0.55), radius=int(r * 0.14), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.ellipse((cx - r * 0.16, cy - r * 0.20, cx + r * 0.16, cy + r * 0.24), fill=(255, 255, 255), outline=(0, 0, 0), width=max(3, lw - 2))
        draw.rectangle((cx - r * 0.52, cy + r * 0.55, cx + r * 0.52, cy + r * 0.72), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    elif p in ("treasure_chest", "gift_box"):
        draw.rounded_rectangle((cx - r * 0.85, cy - r * 0.30, cx + r * 0.85, cy + r * 0.65), radius=int(r * 0.12), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.rounded_rectangle((cx - r * 0.90, cy - r * 0.72, cx + r * 0.90, cy - r * 0.22), radius=int(r * 0.16), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.rectangle((cx - r * 0.16, cy - r * 0.34, cx + r * 0.16, cy + r * 0.12), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    elif p in ("book", "map_scroll"):
        draw.polygon([(cx - r * 0.9, cy - r * 0.45), (cx, cy - r * 0.30), (cx, cy + r * 0.55), (cx - r * 0.9, cy + r * 0.40)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.polygon([(cx + r * 0.9, cy - r * 0.45), (cx, cy - r * 0.30), (cx, cy + r * 0.55), (cx + r * 0.9, cy + r * 0.40)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        for dy in (-0.12, 0.12):
            draw.line((cx - r * 0.70, cy + r * dy, cx - r * 0.18, cy + r * (dy + 0.06)), fill=(0, 0, 0), width=max(2, lw - 2))
            draw.line((cx + r * 0.18, cy + r * (dy + 0.06), cx + r * 0.70, cy + r * dy), fill=(0, 0, 0), width=max(2, lw - 2))
    elif p in ("mushroom",):
        draw.rounded_rectangle((cx - r * 0.26, cy - r * 0.05, cx + r * 0.26, cy + r * 0.72), radius=int(r * 0.12), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.chord((cx - r * 0.85, cy - r * 0.75, cx + r * 0.85, cy + r * 0.55), 180, 360, fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        for dx, dy in [(-0.35, -0.30), (0.30, -0.34), (0.0, -0.50)]:
            sr = r * 0.14
            draw.ellipse((cx + r * dx - sr, cy + r * dy - sr, cx + r * dx + sr, cy + r * dy + sr), fill=(255, 255, 255), outline=(0, 0, 0), width=max(2, lw - 2))
    elif p in ("compass", "magnifying_glass"):
        draw.line((cx + r * 0.42, cy + r * 0.42, cx + r * 0.92, cy + r * 0.92), fill=(0, 0, 0), width=lw + 2)
        draw.ellipse((cx - r * 0.65, cy - r * 0.65, cx + r * 0.65, cy + r * 0.65), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.ellipse((cx - r * 0.45, cy - r * 0.45, cx + r * 0.45, cy + r * 0.45), fill=(255, 255, 255), outline=(0, 0, 0), width=max(2, lw - 2))
    elif p in ("telescope",):
        draw.line((cx, cy, cx - r * 0.55, cy + r * 0.95), fill=(0, 0, 0), width=lw)
        draw.line((cx, cy, cx + r * 0.55, cy + r * 0.95), fill=(0, 0, 0), width=lw)
        draw.polygon([(cx - r * 0.85, cy + r * 0.10), (cx + r * 0.78, cy - r * 0.52), (cx + r * 0.90, cy - r * 0.18), (cx - r * 0.72, cy + r * 0.34)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    elif p in ("basket", "watering_can"):
        draw.arc((cx - r * 0.62, cy - r * 0.95, cx + r * 0.62, cy + r * 0.25), 180, 360, fill=(0, 0, 0), width=lw)
        draw.polygon([(cx - r * 0.78, cy - r * 0.18), (cx + r * 0.78, cy - r * 0.18), (cx + r * 0.56, cy + r * 0.68), (cx - r * 0.56, cy + r * 0.68)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.line((cx - r * 0.68, cy + r * 0.22, cx + r * 0.68, cy + r * 0.22), fill=(0, 0, 0), width=max(2, lw - 2))
    elif p in ("carrot",):
        draw.polygon([(cx - r * 0.36, cy - r * 0.45), (cx + r * 0.36, cy - r * 0.45), (cx, cy + r * 0.82)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        for dx in (-0.25, 0.0, 0.25):
            draw.ellipse((cx + r * dx - r * 0.16, cy - r * 0.92, cx + r * dx + r * 0.16, cy - r * 0.42), fill=(255, 255, 255), outline=(0, 0, 0), width=max(2, lw - 2))
    elif p in ("kite",):
        draw.polygon([(cx, cy - r * 0.85), (cx + r * 0.62, cy), (cx, cy + r * 0.85), (cx - r * 0.62, cy)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.line((cx, cy - r * 0.85, cx, cy + r * 0.85), fill=(0, 0, 0), width=max(2, lw - 2))
        draw.line((cx - r * 0.62, cy, cx + r * 0.62, cy), fill=(0, 0, 0), width=max(2, lw - 2))
        draw.arc((cx - r * 0.25, cy + r * 0.75, cx + r * 0.75, cy + r * 1.65), 90, 250, fill=(0, 0, 0), width=max(2, lw - 1))
    elif p in ("boat",):
        draw.polygon([(cx - r * 1.0, cy + r * 0.15), (cx + r * 1.0, cy + r * 0.15), (cx + r * 0.68, cy + r * 0.68), (cx - r * 0.68, cy + r * 0.68)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.line((cx, cy + r * 0.15, cx, cy - r * 0.95), fill=(0, 0, 0), width=lw)
        draw.polygon([(cx, cy - r * 0.90), (cx + r * 0.78, cy - r * 0.02), (cx, cy - r * 0.02)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    elif p in ("crown",):
        draw.polygon(
            [(cx - r * 0.75, cy + r * 0.45), (cx - r * 0.75, cy - r * 0.45), (cx - r * 0.30, cy), (cx, cy - r * 0.65), (cx + r * 0.30, cy), (cx + r * 0.75, cy - r * 0.45), (cx + r * 0.75, cy + r * 0.45)],
            fill=(255, 255, 255), outline=(0, 0, 0), width=lw,
        )
    elif p in ("heart",):
        draw.ellipse((cx - r * 0.72, cy - r * 0.58, cx + r * 0.06, cy + r * 0.22), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.ellipse((cx - r * 0.06, cy - r * 0.58, cx + r * 0.72, cy + r * 0.22), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.polygon([(cx - r * 0.70, cy - r * 0.08), (cx + r * 0.70, cy - r * 0.08), (cx, cy + r * 0.80)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.ellipse((cx - r * 0.48, cy - r * 0.40, cx + r * 0.48, cy + r * 0.22), fill=(255, 255, 255))
    elif p in ("butterfly",):
        _draw_butterfly(draw, cx, cy, r * 0.9, lw)
    elif p in ("flower",):
        _draw_flower(draw, cx, cy + r * 0.75, r * 1.4, lw)
    elif p in ("star",):
        _draw_star(draw, cx, cy, r * 0.85, lw)
    else:
        _draw_star(draw, cx, cy, r * 0.72, lw)


# ---------------------------------------------------------------------------
# Parametric Consistent Character Renderer (driven strictly by CharacterProfile)
# ---------------------------------------------------------------------------

def draw_consistent_character(
    draw: ImageDraw.ImageDraw,
    char: CharacterProfile,
    cx: float,
    foot_y: float,
    height: float,
    lw: int,
    action: str = "standing",
    emotion: str = "happy",
    facing: int = 1,
    style: str = "classic_coloring_book",
) -> None:
    """Draw a pure B&W closed-contour character faithfully locking CharacterProfile traits."""
    props = char.body_proportions or {}
    scale = float(props.get("height_scale", 1.0))
    head_ratio = float(props.get("head_ratio", 0.40))
    if style == "kawaii_coloring":
        head_ratio = min(0.52, head_ratio + 0.06)

    H = height * max(0.75, min(1.25, scale))
    head_h = H * head_ratio
    head_rx = head_h * (0.56 if char.face_shape == "round" else 0.48)
    head_ry = head_h * 0.48
    torso_h = H * float(props.get("torso_ratio", 0.34))
    leg_h = max(H * 0.16, H - head_h - torso_h)

    head_cy = foot_y - leg_h - torso_h - head_ry * 0.86
    torso_top = head_cy + head_ry * 0.82
    torso_bot = torso_top + torso_h
    torso_rx = head_rx * (0.86 if char.species in ("bear", "owl", "turtle") else 0.68)

    species = (char.species or "child").lower()
    clothing_low = (char.clothing or "").lower()
    hair_low = (char.hair_or_fur or "").lower()
    acc_set = {a.lower() for a in (char.accessories or [])}

    # --- Optional tail / backpack behind torso ---
    if species == "fox":
        tx = cx - facing * torso_rx * 1.45
        ty = torso_bot - torso_h * 0.15
        draw.ellipse((tx - torso_rx * 0.95, ty - torso_h * 0.42, tx + torso_rx * 0.95, ty + torso_h * 0.34), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.arc((tx - torso_rx * 0.72, ty - torso_h * 0.28, tx + torso_rx * 0.12, ty + torso_h * 0.20), 110, 260, fill=(0, 0, 0), width=max(2, lw - 2))
    elif species == "cat":
        x_a = cx - facing * torso_rx * 2.1
        x_b = cx - facing * torso_rx * 0.3
        tx0, tx1 = (x_a, x_b) if x_a <= x_b else (x_b, x_a)
        start_ang, end_ang = (140, 340) if facing >= 0 else (200, 40)
        draw.arc((tx0, torso_top + torso_h * 0.1, tx1, torso_bot + leg_h * 0.3), start_ang, end_ang, fill=(0, 0, 0), width=lw + 3)
        draw.arc((tx0, torso_top + torso_h * 0.1, tx1, torso_bot + leg_h * 0.3), start_ang, end_ang, fill=(255, 255, 255), width=max(2, lw - 2))
    elif species == "rabbit":
        tr = torso_rx * 0.38
        tx = cx - facing * torso_rx * 0.95
        ty = torso_bot - torso_h * 0.14
        draw.ellipse((tx - tr, ty - tr, tx + tr, ty + tr), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    elif species == "turtle":
        # Geometric turtle shell behind torso
        sx0, sx1 = cx - torso_rx * 1.35, cx + torso_rx * 1.35
        sy0, sy1 = torso_top - torso_h * 0.08, torso_bot + torso_h * 0.12
        draw.ellipse((sx0, sy0, sx1, sy1), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        # Inner hexagonal shell motif
        hr = torso_rx * 0.58
        scy = (sy0 + sy1) / 2
        hex_pts = [(cx + hr * math.cos(i * math.pi / 3), scy + hr * 0.72 * math.sin(i * math.pi / 3)) for i in range(6)]
        draw.polygon(hex_pts, fill=(255, 255, 255), outline=(0, 0, 0), width=max(2, lw - 2))

    if "backpack" in acc_set or "explorer_satchel" in acc_set:
        bx = cx - facing * torso_rx * 1.12
        draw.rounded_rectangle(
            (bx - torso_rx * 0.42, torso_top + torso_h * 0.10, bx + torso_rx * 0.42, torso_bot - torso_h * 0.05),
            radius=int(torso_rx * 0.22), fill=(255, 255, 255), outline=(0, 0, 0), width=lw,
        )

    # --- Legs & shoes (pose-adapted) ---
    stride = torso_rx * (0.48 if action in ("walking", "running", "celebrating") else 0.34)
    leg_w = max(12, torso_rx * 0.34)
    lift_r = leg_h * 0.28 if action in ("walking", "celebrating", "discovering") else 0.0
    for side, lift in ((-1, 0.0), (1, lift_r)):
        lx = cx + side * stride
        draw.rounded_rectangle(
            (lx - leg_w / 2, torso_bot - torso_h * 0.10, lx + leg_w / 2, foot_y - leg_h * 0.16 - lift),
            radius=int(leg_w * 0.35), fill=(255, 255, 255), outline=(0, 0, 0), width=lw,
        )
        # Rounded storybook shoe/paw
        draw.ellipse(
            (lx - leg_w * 0.78, foot_y - leg_h * 0.34 - lift, lx + leg_w * 0.92, foot_y - lift),
            fill=(255, 255, 255), outline=(0, 0, 0), width=lw,
        )

    # --- Arms (pose-adapted) ---
    arm_w = max(11, torso_rx * 0.30)
    sh_y = torso_top + torso_h * 0.20
    arm_len = torso_h * 0.78
    if action in ("waving", "celebrating"):
        # Left arm resting/raised, right arm raised joyfully
        l_end = (cx - torso_rx * 1.48, sh_y - arm_len * (0.55 if action == "celebrating" else -0.35))
        r_end = (cx + torso_rx * 1.48, sh_y - arm_len * 0.62)
    elif action in ("pointing", "discovering"):
        l_end = (cx - torso_rx * 1.32, sh_y + arm_len * 0.48)
        r_end = (cx + torso_rx * 1.72, sh_y - arm_len * 0.08)
    elif action == "thinking":
        l_end = (cx - torso_rx * 1.30, sh_y + arm_len * 0.45)
        r_end = (cx + torso_rx * 0.65, head_cy + head_ry * 0.65)
    elif action == "hugging":
        l_end = (cx - torso_rx * 1.25, sh_y + arm_len * 0.10)
        r_end = (cx + torso_rx * 1.25, sh_y + arm_len * 0.10)
    else:
        l_end = (cx - torso_rx * 1.38, sh_y + arm_len * 0.45)
        r_end = (cx + torso_rx * 1.38, sh_y + arm_len * 0.45)

    for sx, (ex, ey) in ((cx - torso_rx * 0.82, l_end), (cx + torso_rx * 0.82, r_end)):
        draw.line((sx, sh_y, ex, ey), fill=(0, 0, 0), width=int(arm_w + lw * 1.6))
        draw.line((sx, sh_y, ex, ey), fill=(255, 255, 255), width=max(4, int(arm_w - lw * 0.4)))
        hr = arm_w * 0.62
        draw.ellipse((ex - hr, ey - hr, ex + hr, ey + hr), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)

    # --- Torso & Locked Clothing ---
    if "dress" in clothing_low or "pinafore" in clothing_low:
        draw.polygon(
            [
                (cx - torso_rx * 0.72, torso_top),
                (cx + torso_rx * 0.72, torso_top),
                (cx + torso_rx * 1.32, torso_bot + leg_h * 0.14),
                (cx - torso_rx * 1.32, torso_bot + leg_h * 0.14),
            ],
            fill=(255, 255, 255), outline=(0, 0, 0), width=lw,
        )
        # Signature emblem on dress front (star or cloud pocket)
        if "cloud" in clothing_low:
            _draw_cloud(draw, cx, torso_top + torso_h * 0.56, torso_rx * 0.36, max(2, lw - 2))
        else:
            _draw_star(draw, cx, torso_top + torso_h * 0.52, torso_rx * 0.34, max(2, lw - 2))
    else:
        draw.rounded_rectangle(
            (cx - torso_rx, torso_top, cx + torso_rx, torso_bot),
            radius=int(torso_rx * 0.42), fill=(255, 255, 255), outline=(0, 0, 0), width=lw,
        )
        if "overall" in clothing_low:
            # Signature overalls straps, buttons & chest pocket
            strap_w = torso_rx * 0.24
            for side in (-1, 1):
                sx = cx + side * torso_rx * 0.46
                draw.rectangle((sx - strap_w / 2, torso_top, sx + strap_w / 2, torso_top + torso_h * 0.42), fill=(255, 255, 255), outline=(0, 0, 0), width=max(2, lw - 2))
                br = torso_rx * 0.10
                draw.ellipse((sx - br, torso_top + torso_h * 0.36 - br, sx + br, torso_top + torso_h * 0.36 + br), fill=(255, 255, 255), outline=(0, 0, 0), width=max(2, lw - 2))
            draw.line((cx - torso_rx * 0.92, torso_top + torso_h * 0.42, cx + torso_rx * 0.92, torso_top + torso_h * 0.42), fill=(0, 0, 0), width=max(2, lw - 1))
            # Front pocket with optional carrot emblem
            draw.rounded_rectangle((cx - torso_rx * 0.38, torso_top + torso_h * 0.52, cx + torso_rx * 0.38, torso_bot - torso_h * 0.14), radius=int(torso_rx * 0.12), fill=(255, 255, 255), outline=(0, 0, 0), width=max(2, lw - 2))
            if "carrot" in clothing_low or "carrot_pocket_badge" in acc_set:
                _draw_prop(draw, "carrot", cx, torso_top + torso_h * 0.68, torso_rx * 0.22, max(2, lw - 3))
        elif "vest" in clothing_low:
            draw.line((cx, torso_top + torso_h * 0.12, cx, torso_bot), fill=(0, 0, 0), width=max(2, lw - 1))
            for side in (-1, 1):
                px = cx + side * torso_rx * 0.48
                draw.rectangle((px - torso_rx * 0.24, torso_top + torso_h * 0.52, px + torso_rx * 0.24, torso_bot - torso_h * 0.16), fill=(255, 255, 255), outline=(0, 0, 0), width=max(2, lw - 2))
        elif "tunic" in clothing_low or "belt" in clothing_low:
            draw.rectangle((cx - torso_rx, torso_top + torso_h * 0.56, cx + torso_rx, torso_top + torso_h * 0.72), fill=(255, 255, 255), outline=(0, 0, 0), width=max(2, lw - 1))
            draw.rectangle((cx - torso_rx * 0.18, torso_top + torso_h * 0.54, cx + torso_rx * 0.18, torso_top + torso_h * 0.74), fill=(255, 255, 255), outline=(0, 0, 0), width=max(2, lw - 1))
        elif species == "owl":
            # Scalloped owl chest feathers
            for row in range(2):
                fy = torso_top + torso_h * (0.38 + row * 0.24)
                for col in (-1, 0, 1):
                    fx = cx + col * torso_rx * 0.40
                    draw.arc((fx - torso_rx * 0.22, fy - torso_rx * 0.18, fx + torso_rx * 0.22, fy + torso_rx * 0.18), 0, 180, fill=(0, 0, 0), width=max(2, lw - 2))
        else:
            # Cozy sweater / star badge
            _draw_star(draw, cx, torso_top + torso_h * 0.48, torso_rx * 0.28, max(2, lw - 2))

    # Scarf or bell collar around neck
    if "scarf" in clothing_low or "striped_scarf" in acc_set:
        draw.rounded_rectangle((cx - torso_rx * 0.85, torso_top - torso_h * 0.12, cx + torso_rx * 0.85, torso_top + torso_h * 0.18), radius=int(torso_h * 0.10), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.rounded_rectangle((cx + torso_rx * 0.24, torso_top + torso_h * 0.10, cx + torso_rx * 0.62, torso_top + torso_h * 0.58), radius=int(torso_rx * 0.10), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    if "bell_collar" in acc_set or "collar" in clothing_low:
        draw.rounded_rectangle((cx - torso_rx * 0.72, torso_top - torso_h * 0.08, cx + torso_rx * 0.72, torso_top + torso_h * 0.10), radius=int(torso_h * 0.06), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        br = torso_rx * 0.20
        draw.ellipse((cx - br, torso_top + torso_h * 0.08, cx + br, torso_top + torso_h * 0.08 + br * 2), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)

    # --- Species Ears / Back Hair (behind head) ---
    if species == "rabbit":
        for side in (-1, 1):
            ex = cx + side * head_rx * 0.42
            draw.ellipse((ex - head_rx * 0.26, head_cy - head_ry * 2.15, ex + head_rx * 0.26, head_cy - head_ry * 0.52), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
            draw.ellipse((ex - head_rx * 0.13, head_cy - head_ry * 1.88, ex + head_rx * 0.13, head_cy - head_ry * 0.75), fill=(255, 255, 255), outline=(0, 0, 0), width=max(2, lw - 2))
    elif species in ("cat", "fox"):
        ear_h = head_ry * (1.25 if species == "fox" else 1.05)
        for side in (-1, 1):
            draw.polygon(
                [
                    (cx + side * head_rx * 0.84, head_cy - head_ry * 0.25),
                    (cx + side * head_rx * 0.62, head_cy - head_ry * 0.45 - ear_h),
                    (cx + side * head_rx * 0.16, head_cy - head_ry * 0.72),
                ],
                fill=(255, 255, 255), outline=(0, 0, 0), width=lw,
            )
    elif species == "bear":
        er = head_rx * 0.34
        for side in (-1, 1):
            ex, ey = cx + side * head_rx * 0.76, head_cy - head_ry * 0.76
            draw.ellipse((ex - er, ey - er, ex + er, ey + er), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
            draw.ellipse((ex - er * 0.55, ey - er * 0.55, ex + er * 0.55, ey + er * 0.55), fill=(255, 255, 255), outline=(0, 0, 0), width=max(2, lw - 2))
    elif species == "owl":
        for side in (-1, 1):
            draw.polygon(
                [
                    (cx + side * head_rx * 0.82, head_cy - head_ry * 0.48),
                    (cx + side * head_rx * 0.92, head_cy - head_ry * 1.18),
                    (cx + side * head_rx * 0.38, head_cy - head_ry * 0.86),
                ],
                fill=(255, 255, 255), outline=(0, 0, 0), width=lw,
            )
    elif species in ("girl", "boy", "child", "elder"):
        # Human ears + back hair silhouette
        er = head_rx * 0.18
        for side in (-1, 1):
            draw.ellipse((cx + side * head_rx - er, head_cy - er, cx + side * head_rx + er, head_cy + er), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        if "pigtail" in hair_low:
            pr = head_rx * 0.46
            for side in (-1, 1):
                px = cx + side * head_rx * 1.18
                py = head_cy - head_ry * 0.18
                draw.ellipse((px - pr, py - pr, px + pr, py + pr), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        elif "wavy" in hair_low or "long" in hair_low or species == "girl":
            draw.rounded_rectangle(
                (cx - head_rx * 1.24, head_cy - head_ry * 1.02, cx + head_rx * 1.24, head_cy + head_ry * 1.18),
                radius=int(head_rx * 0.65), fill=(255, 255, 255), outline=(0, 0, 0), width=lw,
            )

    # --- Head Contour ---
    draw.ellipse((cx - head_rx, head_cy - head_ry, cx + head_rx, head_cy + head_ry), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)

    # --- Front Hair / Fur Details ---
    if species in ("girl", "boy", "child", "elder"):
        if "curly" in hair_low:
            cr = head_rx * 0.34
            for dx in (-0.65, -0.22, 0.22, 0.65):
                draw.ellipse((cx + head_rx * dx - cr, head_cy - head_ry * 1.14 - cr * 0.35, cx + head_rx * dx + cr, head_cy - head_ry * 0.56 + cr * 0.35), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        else:
            draw.chord((cx - head_rx * 0.98, head_cy - head_ry * 1.04, cx + head_rx * 0.98, head_cy - head_ry * 0.10), 180, 360, fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    elif species == "cat":
        for dx in (-0.18, 0.0, 0.18):
            draw.line((cx + head_rx * dx, head_cy - head_ry * 0.86, cx + head_rx * dx, head_cy - head_ry * 0.54), fill=(0, 0, 0), width=max(2, lw - 2))
    elif species == "bear":
        draw.ellipse((cx - head_rx * 0.44, head_cy + head_ry * 0.02, cx + head_rx * 0.44, head_cy + head_ry * 0.66), fill=(255, 255, 255), outline=(0, 0, 0), width=max(2, lw - 1))

    # --- Expressive Eyes, Glasses & Mouth ---
    eye_dx = head_rx * 0.34
    eye_y = head_cy - head_ry * 0.06
    eye_r = head_rx * (0.14 if style in ("kawaii_coloring", "cute_cartoon_line_art") else 0.11)
    if emotion == "sleepy":
        for side in (-1, 1):
            ex = cx + side * eye_dx
            draw.arc((ex - eye_r * 1.4, eye_y - eye_r, ex + eye_r * 1.4, eye_y + eye_r), 0, 180, fill=(0, 0, 0), width=lw)
    else:
        for side in (-1, 1):
            ex = cx + side * eye_dx
            # Clean hollow-sparkle eye (not a heavy black blob!)
            draw.ellipse((ex - eye_r, eye_y - eye_r, ex + eye_r, eye_y + eye_r), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
            pr = max(3, eye_r * 0.44)
            draw.ellipse((ex - pr, eye_y - pr, ex + pr, eye_y + pr), fill=(0, 0, 0))
            hl = max(2, pr * 0.40)
            draw.ellipse((ex - pr * 0.35 - hl, eye_y - pr * 0.35 - hl, ex - pr * 0.35 + hl, eye_y - pr * 0.35 + hl), fill=(255, 255, 255))

    if "round_glasses" in acc_set or "glasses" in acc_set:
        gr = head_rx * 0.30
        for side in (-1, 1):
            ex = cx + side * eye_dx
            draw.ellipse((ex - gr, eye_y - gr, ex + gr, eye_y + gr), outline=(0, 0, 0), width=lw)
        draw.line((cx - eye_dx + gr, eye_y, cx + eye_dx - gr, eye_y), fill=(0, 0, 0), width=lw)

    # Nose / Beak / Whiskers
    if species == "owl":
        draw.polygon([(cx - head_rx * 0.14, head_cy + head_ry * 0.10), (cx + head_rx * 0.14, head_cy + head_ry * 0.10), (cx, head_cy + head_ry * 0.36)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    elif species in ("rabbit", "cat", "fox", "bear"):
        nr = head_rx * 0.11
        draw.ellipse((cx - nr, head_cy + head_ry * 0.10, cx + nr, head_cy + head_ry * 0.28), fill=(255, 255, 255), outline=(0, 0, 0), width=max(2, lw - 1))
        if species in ("rabbit", "cat", "fox"):
            for dy in (0.14, 0.28):
                draw.line((cx - head_rx * 1.05, head_cy + head_ry * dy, cx - head_rx * 0.56, head_cy + head_ry * (dy + 0.04)), fill=(0, 0, 0), width=max(2, lw - 2))
                draw.line((cx + head_rx * 0.56, head_cy + head_ry * (dy + 0.04), cx + head_rx * 1.05, head_cy + head_ry * dy), fill=(0, 0, 0), width=max(2, lw - 2))

    # Mouth by emotion
    my = head_cy + head_ry * 0.38
    mw = head_rx * 0.34
    if emotion == "surprised":
        draw.ellipse((cx - mw * 0.42, my - mw * 0.34, cx + mw * 0.42, my + mw * 0.42), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    elif emotion == "worried":
        draw.arc((cx - mw, my, cx + mw, my + head_ry * 0.34), 200, 340, fill=(0, 0, 0), width=lw)
    else:
        draw.arc((cx - mw, my - head_ry * 0.16, cx + mw, my + head_ry * 0.28), 15, 165, fill=(0, 0, 0), width=lw)

    # --- Head Accessories (ribbon bow, hat, crown, star clips) ---
    if "ribbon_bow" in acc_set or "bow" in hair_low:
        bx, by = cx - head_rx * 0.52, head_cy - head_ry * 0.94
        br = head_rx * 0.30
        draw.ellipse((bx - br * 1.4, by - br * 0.65, bx - br * 0.1, by + br * 0.65), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.ellipse((bx + br * 0.1, by - br * 0.65, bx + br * 1.4, by + br * 0.65), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.ellipse((bx - br * 0.34, by - br * 0.34, bx + br * 0.34, by + br * 0.34), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    if "explorer_hat" in acc_set or "hat" in acc_set:
        hy = head_cy - head_ry * 0.85
        draw.chord((cx - head_rx * 0.72, hy - head_ry * 0.68, cx + head_rx * 0.72, hy + head_ry * 0.36), 180, 360, fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.ellipse((cx - head_rx * 1.15, hy - head_ry * 0.16, cx + head_rx * 1.15, hy + head_ry * 0.20), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    if "crown" in acc_set:
        _draw_prop(draw, "crown", cx, head_cy - head_ry * 1.15, head_rx * 0.45, lw)
    if "star_clips" in acc_set:
        _draw_star(draw, cx - head_rx * 0.88, head_cy - head_ry * 0.54, head_rx * 0.20, max(2, lw - 2))
        _draw_star(draw, cx + head_rx * 0.88, head_cy - head_ry * 0.54, head_rx * 0.20, max(2, lw - 2))

    # Handheld accessory (lantern / magnifying glass)
    if "lantern" in acc_set and action != "sleeping":
        _draw_prop(draw, "lantern", r_end[0] + facing * arm_w * 0.6, r_end[1] + arm_w * 1.4, head_rx * 0.42, max(2, lw - 1))
    elif "magnifying_glass" in acc_set and action in ("discovering", "pointing", "standing"):
        _draw_prop(draw, "magnifying_glass", r_end[0] + facing * arm_w * 0.5, r_end[1] - arm_w * 0.4, head_rx * 0.38, max(2, lw - 1))


# ---------------------------------------------------------------------------
# Environment & Composition Renderer
# ---------------------------------------------------------------------------

def _draw_environment(
    draw: ImageDraw.ImageDraw,
    env: str,
    W: int,
    H: int,
    horizon_y: int,
    lw: int,
    age_group: str,
    style: str,
):
    detailed = age_group == "9-12" or style == "detailed_advanced"
    env_key = (env or "meadow").lower()

    # Sky elements (kept uncluttered for easy coloring)
    if env_key in ("space", "home_bedroom", "magical_castle") or style == "whimsical_fantasy":
        _draw_moon(draw, W * 0.16, H * 0.16, min(W, H) * 0.068, lw)
        for sx, sy, sr in [(0.34, 0.13, 0.028), (0.72, 0.14, 0.032), (0.86, 0.22, 0.024)]:
            _draw_star(draw, W * sx, H * sy, min(W, H) * sr, lw)
    else:
        _draw_sun(draw, W * 0.15, H * 0.16, min(W, H) * 0.058, lw, style)
        _draw_cloud(draw, W * 0.78, H * 0.16, min(W, H) * 0.075, lw)
        if age_group != "3-5":
            _draw_cloud(draw, W * 0.46, H * 0.13, min(W, H) * 0.052, lw)

    # Horizon & distinct backdrop per environment
    if env_key in ("forest", "meadow", "garden"):
        draw.arc((-W * 0.1, horizon_y - H * 0.12, W * 0.72, horizon_y + H * 0.45), 185, 345, fill=(0, 0, 0), width=lw)
        draw.arc((W * 0.30, horizon_y - H * 0.08, W * 1.12, horizon_y + H * 0.45), 190, 355, fill=(0, 0, 0), width=lw)
        _draw_tree(draw, W * 0.13, horizon_y + H * 0.05, H * 0.34, lw, detailed=detailed)
        _draw_tree(draw, W * 0.88, horizon_y + H * 0.04, H * 0.31, lw, detailed=detailed)
        if env_key == "garden":
            # Clean wooden garden picket fence along horizon
            fy = horizon_y - H * 0.04
            draw.line((W * 0.24, fy + H * 0.03, W * 0.76, fy + H * 0.03), fill=(0, 0, 0), width=lw)
            for px in range(int(W * 0.26), int(W * 0.76), int(W * 0.065)):
                draw.polygon([(px, fy + H * 0.09), (px, fy - H * 0.02), (px + W * 0.018, fy - H * 0.05), (px + W * 0.036, fy - H * 0.02), (px + W * 0.036, fy + H * 0.09)], fill=(255, 255, 255), outline=(0, 0, 0), width=max(3, lw - 2))
    elif env_key == "river_bridge":
        draw.line((0, horizon_y, W, horizon_y), fill=(0, 0, 0), width=lw)
        # Gentle winding river lines
        draw.arc((W * 0.18, horizon_y - H * 0.02, W * 0.82, H * 1.12), 180, 360, fill=(0, 0, 0), width=lw)
        # Storybook wooden arched bridge
        bx0, bx1 = W * 0.26, W * 0.74
        draw.arc((bx0, horizon_y - H * 0.16, bx1, horizon_y + H * 0.18), 190, 350, fill=(0, 0, 0), width=lw + 2)
        draw.arc((bx0, horizon_y - H * 0.08, bx1, horizon_y + H * 0.24), 190, 350, fill=(0, 0, 0), width=lw)
        _draw_tree(draw, W * 0.12, horizon_y + H * 0.04, H * 0.30, lw, detailed=detailed)
    elif env_key == "mountain":
        draw.polygon([(0, horizon_y + H * 0.04), (W * 0.26, horizon_y - H * 0.28), (W * 0.54, horizon_y + H * 0.04)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.polygon([(W * 0.44, horizon_y + H * 0.04), (W * 0.74, horizon_y - H * 0.34), (W, horizon_y + H * 0.04)], fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        # Snow-cap zigzags
        draw.line((W * 0.19, horizon_y - H * 0.19, W * 0.26, horizon_y - H * 0.15, W * 0.33, horizon_y - H * 0.19), fill=(0, 0, 0), width=max(3, lw - 1))
        draw.line((W * 0.66, horizon_y - H * 0.23, W * 0.74, horizon_y - H * 0.18, W * 0.82, horizon_y - H * 0.23), fill=(0, 0, 0), width=max(3, lw - 1))
    elif env_key == "magical_castle":
        draw.arc((-W * 0.1, horizon_y - H * 0.06, W * 1.1, horizon_y + H * 0.45), 185, 355, fill=(0, 0, 0), width=lw)
        _draw_castle(draw, W * 0.76, horizon_y + H * 0.02, W * 0.32, lw)
        _draw_rainbow(draw, W * 0.36, horizon_y + H * 0.04, W * 0.26, lw)
    elif env_key in ("village", "market"):
        draw.line((0, horizon_y + H * 0.03, W, horizon_y + H * 0.03), fill=(0, 0, 0), width=lw)
        _draw_house(draw, W * 0.18, horizon_y + H * 0.03, W * 0.22, lw)
        _draw_house(draw, W * 0.83, horizon_y + H * 0.03, W * 0.20, lw)
    elif env_key == "ancient_city":
        draw.line((0, horizon_y + H * 0.03, W, horizon_y + H * 0.03), fill=(0, 0, 0), width=lw)
        # Decorative heritage courtyard archways
        for ax in (W * 0.18, W * 0.82):
            draw.rounded_rectangle((ax - W * 0.11, horizon_y - H * 0.28, ax + W * 0.11, horizon_y + H * 0.03), radius=int(W * 0.09), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
            draw.rounded_rectangle((ax - W * 0.07, horizon_y - H * 0.20, ax + W * 0.07, horizon_y + H * 0.03), radius=int(W * 0.06), fill=(255, 255, 255), outline=(0, 0, 0), width=max(3, lw - 2))
        _draw_prop(draw, "lantern", W * 0.50, H * 0.20, min(W, H) * 0.055, lw)
    elif env_key in ("classroom", "library", "laboratory", "home_bedroom"):
        # Clean indoor room floor line & sunny window frame
        draw.line((0, horizon_y + H * 0.06, W, horizon_y + H * 0.06), fill=(0, 0, 0), width=lw)
        wx0, wy0, wx1, wy1 = W * 0.68, H * 0.12, W * 0.90, H * 0.42
        draw.rounded_rectangle((wx0, wy0, wx1, wy1), radius=24, fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.line(((wx0 + wx1) / 2, wy0, (wx0 + wx1) / 2, wy1), fill=(0, 0, 0), width=max(3, lw - 2))
        draw.line((wx0, (wy0 + wy1) / 2, wx1, (wy0 + wy1) / 2), fill=(0, 0, 0), width=max(3, lw - 2))
        # Bookshelf / study table outline on left
        draw.rounded_rectangle((W * 0.06, horizon_y - H * 0.22, W * 0.24, horizon_y + H * 0.06), radius=16, fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        for sy in (horizon_y - H * 0.12, horizon_y - H * 0.02):
            draw.line((W * 0.06, sy, W * 0.24, sy), fill=(0, 0, 0), width=max(3, lw - 2))
    elif env_key == "beach":
        draw.line((0, horizon_y - H * 0.04, W, horizon_y - H * 0.04), fill=(0, 0, 0), width=lw)
        for wx in range(int(W * 0.05), int(W * 0.95), int(W * 0.12)):
            draw.arc((wx, horizon_y - H * 0.01, wx + W * 0.12, horizon_y + H * 0.05), 0, 180, fill=(0, 0, 0), width=lw)
        _draw_prop(draw, "boat", W * 0.78, horizon_y - H * 0.08, min(W, H) * 0.085, lw)
    elif env_key == "space":
        # Planet with Saturn ring & smooth lunar horizon
        draw.arc((-W * 0.1, horizon_y - H * 0.04, W * 1.1, horizon_y + H * 0.48), 185, 355, fill=(0, 0, 0), width=lw)
        px, py, pr = W * 0.78, H * 0.22, min(W, H) * 0.07
        draw.ellipse((px - pr * 1.75, py - pr * 0.42, px + pr * 1.75, py + pr * 0.42), outline=(0, 0, 0), width=lw)
        draw.ellipse((px - pr, py - pr, px + pr, py + pr), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    else:
        draw.arc((-W * 0.1, horizon_y - H * 0.08, W * 1.1, horizon_y + H * 0.45), 185, 355, fill=(0, 0, 0), width=lw)


# ---------------------------------------------------------------------------
# Public Rendering Entry Points
# ---------------------------------------------------------------------------

def render_character_reference(
    char: CharacterProfile,
    output_path: str | Path,
    age_group: str = "6-8",
    style: str = "classic_coloring_book",
    width: int = 1200,
    height: int = 1200,
) -> Path:
    """Render a pure B&W character reference sheet (full-body pose + close-up portrait)."""
    ss = 2
    W, H = width * ss, height * ss
    canvas = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    lw = _stroke_width(age_group, style, ss=ss)

    # Clean two-panel layout (left: full body standing, right: welcoming close-up wave)
    pad = int(W * 0.04)
    draw.rounded_rectangle((pad, pad, W - pad, H - pad), radius=48, fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    # Full body view on left
    draw.line((W * 0.10, H * 0.84, W * 0.56, H * 0.84), fill=(0, 0, 0), width=max(3, lw - 2))
    draw_consistent_character(draw, char, W * 0.33, H * 0.84, H * 0.56, lw, action="standing", emotion="happy", facing=1, style=style)
    # Circular portrait bust frame on right
    px, py, pr = W * 0.74, H * 0.42, W * 0.18
    draw.ellipse((px - pr, py - pr, px + pr, py + pr), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    draw_consistent_character(draw, char, px, py + pr * 0.78, pr * 1.48, lw, action="waving", emotion="happy", facing=-1, style=style)
    # Re-stroke frame cleanly
    draw.ellipse((px - pr, py - pr, px + pr, py + pr), outline=(0, 0, 0), width=lw)
    # Signature accessory showcase badge below portrait
    if char.accessories:
        _draw_star(draw, W * 0.66, H * 0.74, W * 0.036, max(3, lw - 1))
        _draw_prop(draw, char.accessories[0], W * 0.78, H * 0.74, W * 0.055, max(3, lw - 1))

    final = _finalize_pure_bw(canvas, width, height)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    final.save(str(out), format="PNG", dpi=(300, 300))
    return out


def render_scene_illustration(
    scene: StoryboardScene,
    characters: Dict[str, CharacterProfile],
    output_path: str | Path,
    age_group: str = "6-8",
    width: int = 1600,
    height: int = 1200,
) -> Path:
    """Render a complete, composition-varied pure B&W coloring scene illustration."""
    ss = 2
    W, H = width * ss, height * ss
    canvas = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    lw = _stroke_width(age_group, scene.illustration_style, ss=ss)
    comp = scene.camera_composition or "wide_establishing"

    # Composition-driven horizon and character scale so pages look genuinely distinct!
    comp_params = {
        "wide_establishing": (0.64, 0.42, 0.86),
        "medium_two_shot": (0.60, 0.52, 0.89),
        "close_up_reaction": (0.54, 0.60, 0.94),
        "low_angle_hero": (0.72, 0.54, 0.91),
        "panoramic_journey": (0.62, 0.44, 0.86),
        "over_shoulder_discovery": (0.60, 0.48, 0.88),
        "centered_celebration": (0.66, 0.48, 0.88),
        "framing_archway": (0.63, 0.46, 0.87),
    }
    hor_frac, char_scale_frac, foot_frac = comp_params.get(comp, (0.64, 0.46, 0.88))
    horizon_y = int(H * hor_frac)

    # 1. Background environment
    _draw_environment(draw, scene.environment, W, H, horizon_y, lw, age_group, scene.illustration_style)

    # 2. Composition-specific storytelling visual structure
    if comp == "panoramic_journey":
        # Winding storybook path into the distance
        draw.line((W * 0.44, horizon_y, W * 0.30, H * 0.78, W * 0.22, H), fill=(0, 0, 0), width=lw)
        draw.line((W * 0.56, horizon_y, W * 0.70, H * 0.78, W * 0.78, H), fill=(0, 0, 0), width=lw)
    elif comp == "framing_archway":
        # Clean decorative storybook botanical arch framing left & right
        draw.arc((W * 0.04, H * 0.04, W * 0.96, H * 1.15), 192, 348, fill=(0, 0, 0), width=lw)
        _draw_flower(draw, W * 0.09, H * 0.90, H * 0.16, lw)
        _draw_flower(draw, W * 0.91, H * 0.90, H * 0.16, lw)
    elif comp == "centered_celebration":
        # Festive curved bunting banner across top
        draw.arc((W * 0.12, -H * 0.08, W * 0.88, H * 0.26), 15, 165, fill=(0, 0, 0), width=lw)
        for bx in (0.26, 0.38, 0.50, 0.62, 0.74):
            by = H * (0.14 + 0.04 * (1 - abs(bx - 0.5) * 4))
            draw.polygon([(W * (bx - 0.03), by), (W * (bx + 0.03), by), (W * bx, by + H * 0.08)], fill=(255, 255, 255), outline=(0, 0, 0), width=max(3, lw - 2))

    # 3. Important scene props placed cleanly in sky vs ground slots (never floating flowers!)
    sky_props = {"butterfly", "star", "kite", "bird", "heart", "crown"}
    sky_slots = [(0.30, 0.30), (0.70, 0.30), (0.50, 0.24)]
    ground_slots = [(0.84, 0.80), (0.16, 0.80), (0.74, 0.86), (0.26, 0.86)]
    skip_bg_props = {"sun", "moon", "cloud", "tree", "house", "archway", "bridge"}
    sky_i = 0
    ground_i = 0
    for prop in scene.important_objects:
        low_p = prop.lower()
        if low_p in skip_bg_props:
            continue
        if low_p == "rainbow":
            _draw_rainbow(draw, W * 0.50, horizon_y + H * 0.02, W * 0.32, lw)
            continue
        if low_p in sky_props:
            if sky_i >= len(sky_slots):
                continue
            px_f, py_f = sky_slots[sky_i]
            sky_i += 1
        else:
            if ground_i >= len(ground_slots):
                continue
            px_f, py_f = ground_slots[ground_i]
            ground_i += 1
        _draw_prop(draw, prop, W * px_f, H * py_f, min(W, H) * 0.062, lw)

    # 4. Characters placed according to StoryboardScene.character_positions
    pos_x_map = {
        "center_foreground": 0.50,
        "center_midground": 0.50,
        "left_foreground": 0.34,
        "left_midground": 0.35,
        "center_left_midground": 0.56,
        "right_midground": 0.65,
        "far_left_midground": 0.22,
    }
    appearing = [cid for cid in scene.characters_appearing if cid in characters]
    for idx, cid in enumerate(appearing):
        char = characters[cid]
        pos_key = scene.character_positions.get(cid, "center_midground")
        cx = W * pos_x_map.get(pos_key, 0.35 + idx * 0.30)
        foot_y = H * (foot_frac + (0.02 if "foreground" in pos_key else 0.0))
        facing = 1 if cx <= W * 0.5 else -1
        draw_consistent_character(
            draw,
            char,
            cx,
            foot_y,
            H * char_scale_frac,
            lw,
            action=scene.main_action,
            emotion=scene.emotion,
            facing=facing,
            style=scene.illustration_style,
        )

    # 5. Clean foreground ground flowers/tufts (keeps bottom visually grounded)
    if scene.environment not in ("space", "classroom", "library", "laboratory", "home_bedroom"):
        _draw_flower(draw, W * 0.11, H * 0.94, H * 0.13, lw)
        _draw_flower(draw, W * 0.89, H * 0.94, H * 0.13, lw)

    # Clean outer white breathing margin (never clips art)
    final = _finalize_pure_bw(canvas, width, height)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    final.save(str(out), format="PNG", dpi=(300, 300))
    return out


def render_cover_illustration(
    characters: Dict[str, CharacterProfile],
    environment: str,
    output_path: str | Path,
    age_group: str = "6-8",
    style: str = "classic_coloring_book",
    width: int = 1600,
    height: int = 1350,
) -> Path:
    """Render an inviting front-cover hero coloring illustration with consistent cast."""
    ss = 2
    W, H = width * ss, height * ss
    canvas = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    lw = _stroke_width(age_group, style, ss=ss)

    # Decorative storybook arch frame
    pad = int(W * 0.03)
    draw.rounded_rectangle((pad, pad, W - pad, H - pad), radius=64, fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
    horizon_y = int(H * 0.65)
    # Draw rainbow softly in the background BEFORE environment houses/trees & characters
    _draw_rainbow(draw, W * 0.50, horizon_y + H * 0.02, W * 0.34, lw)
    _draw_environment(draw, environment, W, H, horizon_y, lw, age_group, style)
    _draw_butterfly(draw, W * 0.24, H * 0.30, min(W, H) * 0.048, lw)
    _draw_butterfly(draw, W * 0.78, H * 0.30, min(W, H) * 0.045, lw)

    cast = list(characters.values())[:3]
    if len(cast) == 1:
        draw_consistent_character(draw, cast[0], W * 0.50, H * 0.89, H * 0.52, lw, action="waving", emotion="happy", facing=1, style=style)
    elif len(cast) == 2:
        draw_consistent_character(draw, cast[0], W * 0.36, H * 0.89, H * 0.49, lw, action="waving", emotion="happy", facing=1, style=style)
        draw_consistent_character(draw, cast[1], W * 0.64, H * 0.89, H * 0.47, lw, action="celebrating", emotion="happy", facing=-1, style=style)
    elif len(cast) >= 3:
        draw_consistent_character(draw, cast[1], W * 0.24, H * 0.87, H * 0.42, lw, action="waving", emotion="happy", facing=1, style=style)
        draw_consistent_character(draw, cast[0], W * 0.50, H * 0.90, H * 0.48, lw, action="celebrating", emotion="happy", facing=1, style=style)
        draw_consistent_character(draw, cast[2], W * 0.76, H * 0.87, H * 0.42, lw, action="waving", emotion="happy", facing=-1, style=style)

    _draw_flower(draw, W * 0.12, H * 0.93, H * 0.14, lw)
    _draw_flower(draw, W * 0.88, H * 0.93, H * 0.14, lw)

    final = _finalize_pure_bw(canvas, width, height)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    final.save(str(out), format="PNG", dpi=(300, 300))
    return out
