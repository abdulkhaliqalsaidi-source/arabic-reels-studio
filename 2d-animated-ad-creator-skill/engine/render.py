#!/usr/bin/env python3
"""Arabic-first 2D Animated Ad Creator engine (10-part pack + storyboard/animatic MP4).

  python engine/render.py examples/yemeni-coffee-2d-ar.json --plan-only --pack
  python engine/render.py examples/yemeni-coffee-2d-ar.json --voice none --scene-timeline --pack
  python engine/render.py examples/study-app-2d-ar.json --still 1.5 --out check.png
  python engine/render.py examples/yemeni-coffee-2d-ar.json --size 16:9 --fast --pack

Generates the 10-part Arabic production pack + Visual Bible + SRT/VTT subtitles +
local storyboard/animatic MP4 drawn with Pillow and composed via allskill_core.
Never calls paid image/video APIs by itself.
"""
import argparse
import functools
import json
import math
import os
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
REPO_ROOT = os.path.dirname(SKILL_ROOT)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
sys.path.insert(0, HERE)

from allskill_core.arabic import has_arabic, shape_text  # noqa: E402
from allskill_core.audio_engine import (  # noqa: E402
    BUILTIN_VOICE_PROFILES,
    EdgeTTSProvider,
    LocalFileTTSProvider,
    VoiceProfile,
    clean_arabic_tts,
    decode_audio_pcm,
    synthesize_procedural_music_stereo,
    write_wav_auto,
)
from allskill_core.color_grading import COLOR_LOOKS, ENCODING_PRESETS  # noqa: E402
from allskill_core.export_profiles import get_export_profile  # noqa: E402
from allskill_core.io import load_json, write_json_atomic  # noqa: E402
from allskill_core.motion_gfx import build_cut_sfx_track, build_kinetic_caption_clips  # noqa: E402
from allskill_core.quality import ffmpeg_path  # noqa: E402
from allskill_core.rendering import TimelineRenderer  # noqa: E402
from allskill_core.scene_adapters import animated_ad_2d_to_scene_project  # noqa: E402
from allskill_core.skill_adapter import export_rendered_skill  # noqa: E402
from allskill_core.subtitles import SubtitleCue, write_subtitles  # noqa: E402
import planner  # noqa: E402

RATE = 44100
FONTS_DIR = os.path.join(SKILL_ROOT, 'fonts')
FONT_MAP = {
    'cairo': os.path.join(FONTS_DIR, 'Cairo-Black.ttf'),
    'tajawal': os.path.join(FONTS_DIR, 'Tajawal-Black.ttf'),
    'inter': os.path.join(FONTS_DIR, 'Inter-Black.otf'),
    'mono': os.path.join(FONTS_DIR, 'DejaVuSansMono-Bold.ttf'),
}


@functools.lru_cache(maxsize=128)
def load_font(size, arabic=True, family='cairo'):
    cands = [FONT_MAP.get(str(family or 'cairo').lower(), family),
             FONT_MAP['cairo'], FONT_MAP['tajawal'], FONT_MAP['inter']]
    layout_engine = ImageFont.Layout.BASIC if hasattr(ImageFont, 'Layout') else None
    for p in cands:
        if p and os.path.exists(p):
            try:
                if layout_engine is not None:
                    return ImageFont.truetype(p, max(12, int(round(size))), layout_engine=layout_engine)
                return ImageFont.truetype(p, max(12, int(round(size))))
            except OSError:
                continue
    return ImageFont.load_default(max(12, int(round(size))))


def hex_rgb(c, fallback=(20, 28, 44)):
    s = str(c or '').strip().lstrip('#')
    if len(s) == 3:
        s = ''.join(ch * 2 for ch in s)
    if len(s) >= 6:
        try:
            return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            pass
    return fallback


def load_brand(spec_dir, brand_path=None):
    cands = [brand_path] if brand_path else [
        os.path.join(spec_dir, 'brand.json'),
        os.path.join(SKILL_ROOT, 'brand.json'),
    ]
    for p in cands:
        if p and os.path.exists(p):
            return load_json(p)
    return {}


def load_spec(path, brand_path=None, style_override=None, voice_override=None, aspect_override=None):
    spec = load_json(path)
    spec['_path'] = os.path.abspath(path)
    spec['_dir'] = os.path.dirname(spec['_path'])
    if spec.get('use_brand', True) and brand_path != 'none':
        br = load_brand(spec['_dir'], None if brand_path in (None, 'auto') else brand_path)
        for k in ('lang', 'font', 'handle', 'endcard', 'end_tag', 'end_text', 'contact', 'style'):
            if k not in spec and k in br:
                spec[k] = br[k]
        if 'narrator' in br:
            merged = dict(br['narrator'])
            merged.update(spec.get('narrator') or {})
            spec['narrator'] = merged
    if style_override:
        spec['style'] = style_override
    if aspect_override:
        spec['aspect'] = aspect_override
    spec['voice'] = voice_override or spec.get('voice', 'none')
    return spec


def _resolve_asset(path_val, spec_dir):
    if not path_val:
        return None
    for cand in (path_val, os.path.join(spec_dir, path_val), os.path.join(SKILL_ROOT, path_val)):
        if os.path.isfile(cand):
            return os.path.abspath(cand)
    return None


def _draw_arabic(draw, xy, text, f, fill, anchor='mm', stroke_width=0, stroke_fill=(0, 0, 0)):
    if not text:
        return
    disp = shape_text(text, rtl=True) if has_arabic(text) else text
    draw.text(xy, disp, font=f, fill=fill, anchor=anchor, stroke_width=stroke_width, stroke_fill=stroke_fill)


def _wrap_text(draw, text, f, max_w):
    words = text.split()
    lines, cur = [], ''
    for w in words:
        cand = (cur + ' ' + w).strip()
        disp = shape_text(cand, rtl=True) if has_arabic(cand) else cand
        if cur and draw.textlength(disp, font=f) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def _make_gradient_bg(width, height, top_rgb, bottom_rgb, glow_rgb=None, glow_center=(0.5, 0.44)):
    """Fast vectorized multi-stop vertical gradient with optional radial studio key light."""
    yy = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None, None]
    top = np.array(top_rgb, dtype=np.float32)[None, None, :]
    bot = np.array(bottom_rgb, dtype=np.float32)[None, None, :]
    arr = top * (1.0 - yy) + bot * yy
    if glow_rgb is not None:
        gy = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
        gx = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
        dist2 = ((gx - glow_center[0]) * (width / float(max(1, height)))) ** 2 + (gy - glow_center[1]) ** 2
        glow = np.exp(-dist2 * 6.5)[:, :, None]
        gcol = np.array(glow_rgb, dtype=np.float32)[None, None, :]
        arr = arr + (gcol - arr) * (glow * 0.48)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode='RGB')


def _mix_rgb(a, b, t):
    return tuple(int(round(a[i] * (1.0 - t) + b[i] * t)) for i in range(3))


def render_storyboard_plate(spec, pack, sc, width, height, include_text=True):
    """Draw a layered, studio-lit illustrated storyboard/animatic plate."""
    palette = (pack.get('visual_bible') or {}).get('palette') or {}
    bg = hex_rgb(palette.get('bg'), (16, 24, 40))
    surface = hex_rgb(palette.get('surface'), (28, 38, 60))
    accent = hex_rgb(palette.get('accent'), (244, 196, 48))
    accent2 = hex_rgb(palette.get('accent2'), (39, 224, 196))
    text_col = hex_rgb(palette.get('text'), (248, 250, 252))
    muted = hex_rgb(palette.get('muted'), (168, 184, 208))
    is_storybook = pack.get('style') == 'painted_storybook'
    role = str(sc.get('role') or 'scene').lower()
    scale = min(width, height) / 1080.0

    # Mood-shifted studio backdrop per story beat.
    mood_map = {
        'hook': (_mix_rgb(bg, accent, 0.14), _mix_rgb(bg, (8, 10, 18), 0.45), _mix_rgb(accent, (255, 236, 190), 0.25)),
        'problem': (_mix_rgb(bg, (48, 72, 104), 0.26), _mix_rgb(bg, (10, 14, 24), 0.55), _mix_rgb((110, 145, 190), bg, 0.25)),
        'product': (_mix_rgb(bg, accent, 0.22), _mix_rgb(bg, (14, 12, 18), 0.45), _mix_rgb(accent, (255, 245, 210), 0.35)),
        'transformation': (_mix_rgb(bg, accent2, 0.22), _mix_rgb(bg, accent, 0.12), _mix_rgb(accent2, (255, 250, 225), 0.35)),
        'cta': (_mix_rgb(bg, (10, 12, 20), 0.35), _mix_rgb(bg, (6, 8, 14), 0.65), _mix_rgb(accent, (255, 240, 180), 0.3)),
    }
    top_c, bot_c, glow_c = mood_map.get(role, (_mix_rgb(bg, surface, 0.3), bg, accent))

    scene_img_path = _resolve_asset(sc.get('image'), spec['_dir']) or _resolve_asset(
        (spec.get('product') or {}).get('image'), spec['_dir']
    )
    if scene_img_path:
        with Image.open(scene_img_path) as src:
            img = ImageOps.fit(src.convert('RGB'), (width, height), method=Image.LANCZOS)
        # Preserve vivid painted artwork in the middle; apply gentle top/bottom scrims only for crisp Arabic text.
        scrim = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scrim)
        top_h = int(height * 0.28)
        bot_h = int(height * 0.30)
        for y in range(0, top_h, 4):
            a = int(172 * ((1.0 - y / max(1, top_h)) ** 1.45))
            sd.rectangle([0, y, width, y + 4], fill=(bg[0], bg[1], bg[2], a))
        for y in range(height - bot_h, height, 4):
            u = (y - (height - bot_h)) / max(1, bot_h)
            a = int(205 * (u ** 1.32))
            sd.rectangle([0, y, width, y + 4], fill=(bg[0], bg[1], bg[2], a))
        img = Image.alpha_composite(img.convert('RGBA'), scrim).convert('RGB')
        # Subtle warm sunlit dust motes / bokeh shimmer over painted or vector art plates
        mote_layer = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        md = ImageDraw.Draw(mote_layer)
        m_rng = np.random.default_rng(303 + int(sc.get('index', 0)) * 17)
        for _ in range(18):
            mx = int(m_rng.uniform(0.06, 0.94) * width)
            my = int(m_rng.uniform(0.18, 0.80) * height)
            mr = int(m_rng.uniform(2, 7) * scale)
            md.ellipse([mx - mr, my - mr, mx + mr, my + mr],
                       fill=(255, 240, 195, int(m_rng.uniform(34, 88))))
        mote_layer = mote_layer.filter(ImageFilter.GaussianBlur(radius=max(1, int(2 * scale))))
        img = Image.alpha_composite(img.convert('RGBA'), mote_layer).convert('RGB')
    else:
        img = _make_gradient_bg(width, height, top_c, bot_c, glow_c, (0.5, 0.45))

    d = ImageDraw.Draw(img, 'RGBA')
    if not scene_img_path:
        cx, cy = width // 2, int(height * 0.47)
        min_dim = min(width, height)

        # Ambient bokeh circles / subtle studio light beams.
        rng = np.random.default_rng(100 + int(sc.get('index', 0)) * 31)
        bokeh = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bokeh)
        for bi in range(10):
            bx = int(rng.uniform(0.08, 0.92) * width)
            by = int(rng.uniform(0.18, 0.78) * height)
            br = int(rng.uniform(0.025, 0.095) * min_dim)
            bc = accent if bi % 2 == 0 else accent2
            bd.ellipse([bx - br, by - br, bx + br, by + br], fill=bc + (int(rng.uniform(16, 40)),))
        bokeh = bokeh.filter(ImageFilter.GaussianBlur(radius=max(3, int(14 * scale))))
        img = Image.alpha_composite(img.convert('RGBA'), bokeh).convert('RGB')

        # Subtle perspective grid/floor horizon for spatial depth.
        d = ImageDraw.Draw(img, 'RGBA')
        horizon_y = int(height * 0.61)
        d.rectangle([0, horizon_y, width, height], fill=_mix_rgb(bg, (6, 8, 14), 0.35) + (115,))
        d.line([(0, horizon_y), (width, horizon_y)], fill=accent + (55,), width=max(1, int(2 * scale)))
        if not is_storybook:
            step = max(36, int(86 * scale))
            for gx in range(-width, width * 2, step):
                d.line([(cx + (gx - cx) * 0.25, horizon_y), (gx, height)], fill=muted + (26,), width=1)
        # Soft directional studio pedestal shadow under hero centerpiece.
        card_r = int(min_dim * 0.26)
        sh = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        sw, shh = int(card_r * 1.12), int(card_r * 0.20)
        sd.ellipse([cx - sw, cy + card_r - shh // 2, cx + sw, cy + card_r + shh + int(18 * scale)],
                   fill=(0, 0, 0, 145))
        sh = sh.filter(ImageFilter.GaussianBlur(radius=max(4, int(22 * scale))))
        img = Image.alpha_composite(img.convert('RGBA'), sh).convert('RGB')

        # Supersampled hero glass showcase card with beat-specific vector artwork.
        ss = 2
        card_w = int(card_r * 2.08)
        card_h = int(card_r * 2.02)
        cw2, ch2 = card_w * ss, card_h * ss
        card = Image.new('RGBA', (cw2, ch2), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        rad = int(card_r * (0.28 if is_storybook else 0.20) * ss)
        cd.rounded_rectangle([8, 8, cw2 - 9, ch2 - 9], radius=rad,
                             fill=_mix_rgb(surface, bg, 0.28) + (235,),
                             outline=accent + (210,), width=max(2, int(4 * scale * ss)))
        # Inner subtle rim light.
        cd.rounded_rectangle([20, 20, cw2 - 21, ch2 - 21], radius=max(8, rad - 10),
                             outline=(255, 255, 255, 42), width=max(1, int(2 * scale * ss)))

        midx, midy = cw2 // 2, int(ch2 * 0.44)
        s = ss * scale
        if role == 'problem':
            # Layered cluttered stack bars representing stress / overload.
            for ti, (ang_y, bw, col) in enumerate(((-88, 210, muted), (-22, 238, accent2), (46, 200, accent))):
                y0 = int(midy + ang_y * s)
                hw = int(bw * 0.5 * s)
                cd.rounded_rectangle([midx - hw, y0 - int(22 * s), midx + hw, y0 + int(22 * s)],
                                     radius=int(14 * s), fill=col + (215 if ti == 2 else 160,))
                cd.line([(midx - hw + int(24 * s), y0), (midx + hw - int(24 * s), y0)],
                        fill=(14, 18, 28, 175), width=max(2, int(7 * s)))
        elif role == 'product':
            # Sleek glowing hero smartphone/package silhouette with 3 crisp checklist bars.
            pw, ph = int(162 * s), int(260 * s)
            halo_r = int(172 * s)
            cd.ellipse([midx - halo_r, midy - halo_r, midx + halo_r, midy + halo_r], fill=accent + (40,))
            cd.rounded_rectangle([midx - pw // 2, midy - ph // 2, midx + pw // 2, midy + ph // 2],
                                 radius=int(30 * s), fill=(18, 24, 38, 255), outline=accent + (245,), width=max(2, int(5 * s)))
            for bi in range(3):
                by0 = midy - int(74 * s) + bi * int(62 * s)
                cd.rounded_rectangle([midx - int(58 * s), by0, midx + int(58 * s), by0 + int(36 * s)],
                                     radius=int(10 * s), fill=(accent2 if bi < 2 else accent) + (235,))
        elif role == 'transformation':
            # Ascending horizon rings & crisp golden check mark symbolizing calm success.
            for ri in (152, 112, 76):
                rr = int(ri * s)
                cd.ellipse([midx - rr, midy - rr, midx + rr, midy + rr],
                           fill=accent2 + (28 + (160 - ri) // 2,), outline=accent + (110,), width=max(1, int(2 * s)))
            pts = [
                (midx - int(44 * s), midy + int(4 * s)),
                (midx - int(10 * s), midy + int(38 * s)),
                (midx + int(52 * s), midy - int(32 * s)),
            ]
            cd.line(pts, fill=accent, width=max(4, int(14 * s)), joint='curve')
        elif role == 'cta':
            # Spotlight halo pedestal + clean arrow spark badge.
            rr = int(118 * s)
            cd.ellipse([midx - rr, midy - rr, midx + rr, midy + rr],
                       fill=accent + (48,), outline=accent + (235,), width=max(2, int(5 * s)))
            cd.polygon([
                (midx, midy - int(56 * s)),
                (midx + int(44 * s), midy + int(18 * s)),
                (midx + int(16 * s), midy + int(18 * s)),
                (midx + int(16 * s), midy + int(52 * s)),
                (midx - int(16 * s), midy + int(52 * s)),
                (midx - int(16 * s), midy + int(18 * s)),
                (midx - int(44 * s), midy + int(18 * s)),
            ], fill=accent)
        else:
            # Hook: expressive stylized character silhouette + dynamic attention rays.
            hr = int(58 * s)
            cd.ellipse([midx - hr, midy - hr - int(22 * s), midx + hr, midy + hr - int(22 * s)], fill=accent2 + (240,))
            bw = int(96 * s)
            cd.rounded_rectangle([midx - bw, midy + hr - int(10 * s), midx + bw, midy + int(130 * s)],
                                 radius=int(62 * s), fill=accent + (230,))
            for deg in (-38, 0, 38):
                rad_a = math.radians(deg - 90)
                x1, y1 = midx + math.cos(rad_a) * 96 * s, midy - 22 * s + math.sin(rad_a) * 96 * s
                x2, y2 = midx + math.cos(rad_a) * 130 * s, midy - 22 * s + math.sin(rad_a) * 130 * s
                cd.line([(x1, y1), (x2, y2)], fill=accent, width=max(2, int(7 * s)))

        card_sm = card.resize((card_w, card_h), resample=Image.LANCZOS)
        rgba_img = img.convert('RGBA')
        rgba_img.alpha_composite(card_sm, (cx - card_w // 2, cy - card_h // 2))
        img = rgba_img.convert('RGB')
        d = ImageDraw.Draw(img, 'RGBA')

        # Crisp beat-role pill centered near the bottom edge of the hero card.
        f_role = load_font(30 * scale, arabic=True, family=spec.get('font', 'cairo'))
        role_txt = str(sc['label_ar'])
        rw = d.textlength(shape_text(role_txt, rtl=True), font=f_role) + 52 * scale
        rh = 58 * scale
        ry = cy + int(card_h * 0.34)
        d.rounded_rectangle([cx - rw / 2, ry - rh / 2, cx + rw / 2, ry + rh / 2],
                            radius=int(rh / 2), fill=accent, outline=(255, 255, 255, 90), width=max(1, int(2 * scale)))
        _draw_arabic(d, (cx, ry), role_txt, f_role, (14, 18, 28))

        # Subtle organic paper texture for Painted Storybook style.
        if is_storybook:
            grain_rng = np.random.default_rng(77 + int(sc.get('index', 0)))
            g_arr = grain_rng.normal(0.0, 4.2, (height, width, 1)).astype(np.float32)
            base_arr = np.asarray(img, dtype=np.float32) + g_arr
            img = Image.fromarray(np.clip(base_arr, 0, 255).astype(np.uint8), mode='RGB')
            d = ImageDraw.Draw(img, 'RGBA')

    # Delicate corner framing ticks.
    m = int(42 * scale)
    bl = int(38 * scale)
    for px, py, sx, sy in ((m, m, 1, 1), (width - m, m, -1, 1), (m, height - m, 1, -1), (width - m, height - m, -1, -1)):
        d.line([(px, py + sy * bl), (px, py), (px + sx * bl, py)], fill=accent + (145,), width=max(2, int(3 * scale)))

    if not include_text:
        return img

    # Beat badge at top.
    badge_txt = f"مشهد {sc['index'] + 1} · {sc['label_ar']}"
    f_b = load_font(26 * scale, arabic=True, family=spec.get('font', 'cairo'))
    bw = d.textlength(shape_text(badge_txt, rtl=True), font=f_b) + 46 * scale
    by = int(height * 0.08)
    d.rounded_rectangle([width / 2 - bw / 2, by - 24 * scale, width / 2 + bw / 2, by + 24 * scale],
                        radius=int(24 * scale), fill=surface + (240,), outline=accent + (220,), width=max(1, int(2 * scale)))
    _draw_arabic(d, (width / 2, by), badge_txt, f_b, accent)

    # Primary on-screen headline.
    hl_txt = sc.get('on_screen_text') or sc['label_ar']
    f_hl = load_font(48 * scale, arabic=True, family=spec.get('font', 'cairo'))
    hl_lines = _wrap_text(d, hl_txt, f_hl, width - int(140 * scale))[:2]
    hy = int(height * 0.16)
    for ln in hl_lines:
        _draw_arabic(d, (width / 2, hy), ln, f_hl, text_col, stroke_width=max(2, int(3 * scale)), stroke_fill=(8, 12, 20))
        hy += int(66 * scale)

    # Bottom caption text (transparent, crisp dark outline so artwork stays fully visible).
    vo_txt = sc.get('voiceover') or ''
    if vo_txt:
        f_vo = load_font(34 * scale, arabic=True, family=spec.get('font', 'cairo'))
        vo_lines = _wrap_text(d, vo_txt, f_vo, width - int(140 * scale))[:3]
        lh = int(52 * scale)
        by0 = int(height * 0.74)
        for li, ln in enumerate(vo_lines):
            _draw_arabic(d, (width / 2, by0 + li * lh + lh // 2), ln, f_vo, text_col,
                         stroke_width=max(2, int(4 * scale)), stroke_fill=(8, 12, 20))

    f_ft = load_font(20 * scale, arabic=True, family=spec.get('font', 'cairo'))
    footer = spec.get('handle') or pack['style_name_ar']
    _draw_arabic(d, (width / 2, height - int(54 * scale)), str(footer), f_ft, muted)
    return img


def render_endcard(spec, pack, width, height):
    palette = (pack.get('visual_bible') or {}).get('palette') or {}
    bg = hex_rgb(palette.get('bg'), (12, 16, 26))
    accent = hex_rgb(palette.get('accent'), (244, 196, 48))
    scale = min(width, height) / 1080.0
    # Use soft blurred backdrop from final scene artwork (or product image) when available.
    bg_art = None
    scenes = pack.get('scenes') or []
    for cand_sc in reversed(scenes):
        rp = _resolve_asset(cand_sc.get('image'), spec.get('_dir', ''))
        if rp:
            bg_art = rp
            break
    if not bg_art:
        bg_art = _resolve_asset((spec.get('product') or {}).get('image'), spec.get('_dir', ''))
    if bg_art:
        with Image.open(bg_art) as src:
            img = ImageOps.fit(src.convert('RGB'), (width, height), method=Image.LANCZOS)
        img = img.filter(ImageFilter.GaussianBlur(radius=max(6, int(18 * scale))))
        veil = Image.new('RGBA', (width, height), (bg[0], bg[1], bg[2], 148))
        img = Image.alpha_composite(img.convert('RGBA'), veil).convert('RGB')
    else:
        img = _make_gradient_bg(width, height, _mix_rgb(bg, accent, 0.16), _mix_rgb(bg, (4, 6, 12), 0.72), accent, (0.5, 0.5))

    ss = 2
    cw, ch = int(width * 0.82), int(height * 0.42)
    layer = Image.new('RGBA', (width * ss, height * ss), (0, 0, 0, 0))
    cx2, cy2 = (width * ss) // 2, (height * ss) // 2
    cw2, ch2 = cw * ss, ch * ss
    box = [cx2 - cw2 // 2, cy2 - ch2 // 2, cx2 + cw2 // 2, cy2 + ch2 // 2]
    rad = int(40 * scale * ss)
    # Soft studio drop shadow.
    sh = Image.new('RGBA', (width * ss, height * ss), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([box[0], box[1] + 18, box[2], box[3] + 18], radius=rad, fill=(0, 0, 0, 155))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=max(6, int(26 * scale * ss))))
    layer = Image.alpha_composite(layer, sh)
    cd = ImageDraw.Draw(layer)
    cd.rounded_rectangle(box, radius=rad, fill=(14, 20, 34, 238), outline=accent + (235,), width=max(2, int(4 * scale * ss)))
    cd.rounded_rectangle([box[0] + 16, box[1] + 16, box[2] - 16, box[3] - 16], radius=max(10, rad - 12),
                         outline=(255, 255, 255, 42), width=max(1, int(2 * scale * ss)))
    rgba = Image.alpha_composite(img.convert('RGBA'), layer.resize((width, height), resample=Image.LANCZOS))
    d = ImageDraw.Draw(rgba, 'RGBA')
    cx, cy = width // 2, height // 2
    tag = spec.get('end_tag') or pack['style_name_ar']
    _draw_arabic(d, (cx, cy - int(ch * 0.25)), str(tag), load_font(26 * scale, True, spec.get('font', 'cairo')), accent)
    cta = (spec.get('product') or {}).get('name') or spec.get('title') or pack['title']
    _draw_arabic(d, (cx, cy - int(ch * 0.02)), str(cta), load_font(50 * scale, True, spec.get('font', 'cairo')), (250, 250, 252))
    contact = spec.get('contact') or ''
    if contact:
        _draw_arabic(d, (cx, cy + int(ch * 0.34)), str(contact), load_font(24 * scale, True, spec.get('font', 'cairo')), (190, 204, 224))
    btn_txt = (spec.get('cta') or spec.get('end_text') or 'اطلب الآن')
    f_btn = load_font(32 * scale, True, spec.get('font', 'cairo'))
    bw = max(320 * scale, d.textlength(shape_text(str(btn_txt), rtl=True), font=f_btn) + 88 * scale)
    bh = 78 * scale
    d.rounded_rectangle([cx - bw / 2, cy + int(ch * 0.16) - bh / 2, cx + bw / 2, cy + int(ch * 0.16) + bh / 2],
                        radius=int(bh / 2), fill=accent, outline=(255, 255, 255, 110), width=max(1, int(2 * scale)))
    _draw_arabic(d, (cx, cy + int(ch * 0.16)), str(btn_txt), f_btn, (14, 16, 24))
    return rgba.convert('RGB')


def build_voice_assets(spec, pack, cache_dir, voice_preset=None, auto_diacritize=False, tts_workers=4):
    prov = spec.get('voice', 'none')
    if prov == 'none':
        return {}
    from allskill_core.voice_compat import synthesize_lines_parallel
    narr = dict(spec.get('narrator') or {})
    preset = voice_preset or narr.get(prov) or 'ar_sa_hamed'
    tasks = []
    for idx, sc in enumerate(pack['scenes']):
        raw_txt = sc.get('voiceover') or sc.get('on_screen_text') or ''
        if raw_txt.strip():
            tasks.append((idx, sc, raw_txt))

    def _synth_scene(item):
        idx, sc, raw_txt = item
        if auto_diacritize and raw_txt:
            from allskill_core.arabic_tts import pre_diacritize_with_openrouter
            raw_txt = pre_diacritize_with_openrouter(raw_txt)
        txt = clean_arabic_tts(raw_txt)
        if not txt:
            return idx, None, None
        if prov == 'files':
            src = os.path.join(spec['_dir'], 'voices', f'line{idx + 1:02d}.mp3')
            if os.path.isfile(src):
                res = LocalFileTTSProvider().synthesize(
                    txt, BUILTIN_VOICE_PROFILES['ar_sa_hamed'], cache_dir, source_file=src
                )
                return idx, res.audio_path, res.duration_seconds
            return idx, None, None
        elif prov == 'free':
            prof = BUILTIN_VOICE_PROFILES.get(preset) or VoiceProfile(
                id='custom-edge', provider='edge-tts', voice_id=str(preset),
                rate=narr.get('rate'), pitch=narr.get('pitch'), license='edge-tts-unverified', commercial_allowed=False,
            )
            res = EdgeTTSProvider().synthesize(txt, prof, cache_dir)
            return idx, res.audio_path, res.duration_seconds
        else:
            raise SystemExit(f"Use allskill_core.audio_engine directly for paid provider '{prov}' with credentials configured.")

    voice_assets = {}
    for idx, apath, dur in synthesize_lines_parallel(tasks, _synth_scene, max_workers=tts_workers):
        if apath:
            voice_assets[idx] = apath
            pack['scenes'][idx]['voice_dur'] = dur
    return voice_assets


def write_pack_files(out_dir, pack):
    os.makedirs(out_dir, exist_ok=True)
    write_json_atomic(os.path.join(out_dir, 'production-pack.json'), pack)
    with open(os.path.join(out_dir, 'production-pack.md'), 'w', encoding='utf-8') as fh:
        fh.write(planner.format_production_pack_md(pack))
    write_json_atomic(os.path.join(out_dir, 'visual-bible.json'), pack['visual_bible'])
    cues = [
        SubtitleCue(index=c['index'], start=c['start'], end=c['end'], text=c['text'])
        for c in pack.get('subtitles') or []
    ]
    if cues:
        write_subtitles(cues, os.path.join(out_dir, 'subtitles.srt'), fmt='srt')
        write_subtitles(cues, os.path.join(out_dir, 'subtitles.vtt'), fmt='vtt')


def _write_wav(path, samples):
    write_wav_auto(path, samples, sample_rate=RATE)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('spec')
    ap.add_argument('--plan-only', action='store_true', help='write the 10-part Arabic production pack without rendering MP4')
    ap.add_argument('--size', choices=['9:16', '16:9', '1:1', '4:5', 'story', 'banner', 'square', 'portrait'])
    ap.add_argument('--style', choices=['flat_vector', 'painted_storybook'])
    ap.add_argument('--voice', choices=['none', 'free', 'elevenlabs', 'openrouter', 'files'])
    ap.add_argument('--voice-preset', help='voice profile id or edge-tts voice id')
    ap.add_argument('--music', help='built-in mood (calm|upbeat|documentary|tense|none) or local audio file')
    ap.add_argument('--brand', help='path to brand.json, or "none"')
    ap.add_argument('--fast', action='store_true', help='half-resolution 15fps preview')
    ap.add_argument('--still', type=float, help='save one storyboard PNG frame at this second')
    ap.add_argument('--audio-only', action='store_true', help='export preview WAV audio only')
    ap.add_argument('--pack', action='store_true', help='save pack + outputs under out/<name>/')
    ap.add_argument('--out')
    ap.add_argument('--shared-timeline', action='store_true', help='finalize rendered MP4 through shared timeline')
    ap.add_argument('--scene-timeline', action='store_true', help='compose scene-level editable timeline directly via allskill_core')
    ap.add_argument('--export-project', help='write editable schema-v1 project JSON')
    ap.add_argument('--preset', choices=tuple(ENCODING_PRESETS), default=None, help='broadcast encoding preset (draft|social_hq|broadcast|master_prores)')
    ap.add_argument('--look', choices=tuple(COLOR_LOOKS), default=None, help='built-in cinema color grade look')
    ap.add_argument('--lut', help='optional path to a custom .cube 3D LUT file')
    ap.add_argument('--loudness-target', type=float, default=None, help='EBU R128 loudness target in LUFS (e.g. -14)')
    ap.add_argument('--hwaccel', action='store_true', help='auto-probe GPU H.264 encoder (nvenc/qsv/amf) with libx264 fallback')
    ap.add_argument('--pro-style', action='store_true', help='enable 2x supersampled glass cards, accent bars, and spring pops')
    ap.add_argument('--kinetic-captions', action='store_true', help='replace static captions with word-by-word animated highlights')
    ap.add_argument('--progress-bar', action='store_true', help='add smooth animated bottom progress bar')
    ap.add_argument('--auto-sfx', action='store_true', help='synthesize and sync transition SFX on scene cuts')
    ap.add_argument('--engine', choices=['pillow', 'motion'], default='pillow',
                    help='visual renderer: pillow (allskill_core default) or motion (Revideo MIT Canvas2D)')
    ap.add_argument('--auto-diacritize', action='store_true',
                    help='opt-in contextual Arabic diacritization via OpenRouter (requires OPENROUTER_API_KEY)')
    ap.add_argument('--broadcast-audio', action='store_true',
                    help='apply two-pass EBU R128 (-14 LUFS) broadcast loudness mastering')
    ap.add_argument('--publish-pack', action='store_true',
                    help='also export thumbnail.png, subtitles.ass, subtitles.srt, and post.txt next to the MP4')
    ap.add_argument('--tts-workers', type=int, default=4, help='concurrent TTS synthesis threads (default: 4)')
    a = ap.parse_args()

    spec = load_spec(a.spec, a.brand, a.style, a.voice, a.size)
    pack = planner.build_production_pack(spec)
    profile = get_export_profile(a.size or pack['aspect'])
    W, H = (profile.width // 2, profile.height // 2) if a.fast else (profile.width, profile.height)
    fps = 15 if a.fast else 30
    base = os.path.splitext(os.path.basename(a.spec))[0]
    pack_dir = os.path.join('out', base) if a.pack else os.path.dirname(os.path.abspath(a.out or a.spec))
    pack['endcard_duration'] = 1.6 if spec.get('endcard', True) else 0.0

    if a.plan_only:
        write_pack_files(pack_dir, pack)
        print(f'production pack -> {pack_dir} ({len(pack["scenes"])} scenes, {pack["duration_seconds"]}s)')
        return

    cache_dir = os.path.join(spec['_dir'], '.voice-cache')
    voice_assets = build_voice_assets(spec, pack, cache_dir, a.voice_preset, auto_diacritize=bool(a.auto_diacritize), tts_workers=max(1, int(a.tts_workers)))

    if a.still is not None:
        t = max(0.0, a.still)
        chosen = pack['scenes'][-1]
        for sc in pack['scenes']:
            if sc['start'] <= t <= sc['end']:
                chosen = sc
                break
        out = a.out or os.path.join(pack_dir, f'{base}-{t:.1f}s.png')
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        render_storyboard_plate(spec, pack, chosen, W, H, include_text=True).save(out)
        print('Saved', out)
        return

    total_dur = float(pack['duration_seconds']) + float(pack['endcard_duration'])
    music_src = a.music if a.music is not None else spec.get('music', 'calm')

    built_in_moods = ('calm', 'upbeat', 'documentary', 'tense', 'cinematic', 'commercial', 'luxury')
    if a.audio_only:
        out_wav = a.out or os.path.join(pack_dir, 'preview-audio.wav')
        os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
        n = int(round(total_dur * RATE))
        mix = np.zeros((n, 2), dtype=np.float32)
        if isinstance(music_src, str) and music_src.lower() in built_in_moods:
            bed = synthesize_procedural_music_stereo(total_dur, mood=music_src.lower(), sample_rate=RATE)[:n]
            mix[:len(bed)] += bed * 0.55
        for idx, vp in voice_assets.items():
            pcm = decode_audio_pcm(vp, RATE)
            i0 = int(round(pack['scenes'][idx]['start'] * RATE))
            seg = pcm[:max(0, n - i0)]
            mix[i0:i0 + len(seg), 0] += seg
            mix[i0:i0 + len(seg), 1] += seg
        _write_wav(out_wav, mix)
        print(f'audio -> {out_wav} ({total_dur:.1f}s)')
        return

    out = a.out or (os.path.join(pack_dir, 'video.mp4') if a.pack else os.path.join('out', base + '.mp4'))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    if a.pack:
        write_pack_files(pack_dir, pack)

    if a.engine == 'motion':
        import subprocess
        import shutil
        import imageio_ffmpeg
        _ff = shutil.which('ffmpeg') or imageio_ffmpeg.get_ffmpeg_exe()
        motion_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'motion-engine')
        render_script = os.path.join(motion_dir, 'render.mjs')
        if not os.path.isfile(render_script) or not os.path.isdir(os.path.join(motion_dir, 'node_modules')):
            raise SystemExit('Revideo motion engine is not installed. Run: cd motion-engine && npm install')
        n_aud = int(round(total_dur * RATE))
        mix = np.zeros((n_aud, 2), dtype=np.float32)
        if isinstance(music_src, str) and music_src.lower() in built_in_moods:
            bed = synthesize_procedural_music_stereo(total_dur, mood=music_src.lower(), sample_rate=RATE)[:n_aud]
            mix[:len(bed)] += bed * 0.55
        for idx, vp in voice_assets.items():
            pcm = decode_audio_pcm(vp, RATE)
            i0 = int(round(pack['scenes'][idx]['start'] * RATE))
            seg = pcm[:max(0, n_aud - i0)]
            mix[i0:i0 + len(seg), 0] += seg
            mix[i0:i0 + len(seg), 1] += seg
        wav_tmp = out + '.wav'
        _write_wav(wav_tmp, mix)
        if a.broadcast_audio:
            from allskill_core.publish_pack import master_wav_broadcast
            master_wav_broadcast(wav_tmp, target_lufs=float(a.loudness_target or -14.0))
        pal = (pack.get('visual_bible') or {}).get('palette') or {}
        scenes_payload = []
        for idx, sc in enumerate(pack['scenes']):
            img_p = _resolve_asset(sc.get('image'), spec.get('_dir', ''))
            scenes_payload.append({
                'index': idx,
                'label_ar': sc.get('label_ar'),
                'role': sc.get('role'),
                'start': float(sc['start']),
                'end': float(sc['end']),
                'headline': sc.get('headline') or sc.get('title') or (spec.get('title') if idx == 0 else ''),
                'on_screen_text': sc.get('on_screen_text') or '',
                'voiceover': sc.get('voiceover') or '',
                'image_path': img_p or '',
            })
        spec_payload = {
            'title': spec.get('title') or pack['title'],
            'product_name': (spec.get('product') or {}).get('name') or spec.get('title'),
            'cta': spec.get('cta') or spec.get('end_text') or 'اطلب الآن',
            'contact': spec.get('contact') or '',
            'handle': spec.get('handle') or '',
            'font': spec.get('font', 'cairo'),
            'accent': pal.get('accent') or '#F4C430',
            'bg': pal.get('bg') or '#101828',
            'end_tag': spec.get('end_tag') or pack.get('style_name_ar'),
            'duration_seconds': float(pack['duration_seconds']),
            'endcard_duration': float(pack['endcard_duration']),
            'scenes': scenes_payload,
        }
        spec_tmp = out + '.motion.json'
        vid_tmp = out + '.silent.mp4'
        with open(spec_tmp, 'w', encoding='utf-8') as fh:
            json.dump(spec_payload, fh, ensure_ascii=False, indent=2)
        try:
            subprocess.run(
                [
                    'node', render_script,
                    '--skill', 'ad2d',
                    '--spec', spec_tmp,
                    '--out', os.path.abspath(vid_tmp),
                    '--width', str(W),
                    '--height', str(H),
                    '--fps', str(fps),
                ],
                check=True,
                cwd=motion_dir,
            )
            subprocess.run(
                [
                    _ff, '-y', '-v', 'error',
                    '-i', vid_tmp, '-i', wav_tmp,
                    '-map', '0:v:0', '-map', '1:a:0',
                    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k',
                    '-shortest', '-movflags', '+faststart', out,
                ],
                check=True,
            )
        finally:
            for tmp_p in (spec_tmp, vid_tmp, wav_tmp):
                if os.path.exists(tmp_p):
                    os.remove(tmp_p)
        print(f'2d ad motion ({profile.name} {W}x{H}) -> {out}')
        if a.publish_pack:
            from allskill_core.publish_pack import export_publish_pack
            segs = [{'t0': sc['start'], 't1': sc['end'], 'text': sc.get('on_screen_text') or sc.get('voiceover') or ''} for sc in pack['scenes']]
            export_publish_pack(out, title=str(spec.get('title') or pack['title']), segments=segs, handle=spec.get('handle'), total_duration=total_dur)
        return

    asset_dir = os.path.splitext(os.path.abspath(out))[0] + '-scene-assets'
    os.makedirs(asset_dir, exist_ok=True)
    scene_assets = {}
    for idx, sc in enumerate(pack['scenes']):
        p_img = os.path.join(asset_dir, f'scene-{idx:02d}.png')
        render_storyboard_plate(spec, pack, sc, W, H, include_text=False).save(p_img)
        scene_assets[idx] = p_img
    endcard_path = None
    if pack['endcard_duration'] > 0:
        endcard_path = os.path.join(asset_dir, 'endcard.png')
        render_endcard(spec, pack, W, H).save(endcard_path)
    music_path = None
    if isinstance(music_src, str) and music_src.lower() in built_in_moods:
        music_path = os.path.join(asset_dir, 'music.wav')
        _write_wav(music_path, synthesize_procedural_music_stereo(total_dur, mood=music_src.lower(), sample_rate=RATE))
    elif isinstance(music_src, str) and os.path.isfile(music_src):
        music_path = os.path.abspath(music_src)

    logo_path = _resolve_asset(spec.get('logo'), spec['_dir'])
    project, assets = animated_ad_2d_to_scene_project(
        pack, scene_assets, voice_assets=voice_assets or None,
        logo_path=logo_path, music_path=music_path, endcard_asset=endcard_path,
        profile_name=profile.name, width=W, height=H, fps=fps,
        pro_style=bool(a.pro_style),
    )
    if a.kinetic_captions:
        cues = [
            SubtitleCue(index=c['index'], start=c['start'], end=c['end'], text=c['text'])
            for c in (pack.get('subtitles') or [])
        ]
        accent_hex = str((pack.get('visual_bible') or {}).get('palette', {}).get('accent') or '#F4C430')
        project.tracks = [tr for tr in project.tracks if tr.id != 'ad2d-captions-track']
        project.tracks.append(build_kinetic_caption_clips(cues, W, H, accent_color=accent_hex))
    if a.auto_sfx:
        sfx_track, sfx_assets = build_cut_sfx_track(project, asset_dir, sample_rate=RATE, stereo=True)
        if sfx_track:
            project.tracks.append(sfx_track)
            assets.update(sfx_assets)
    progress_cfg = None
    if a.progress_bar:
        accent_hex = str((pack.get('visual_bible') or {}).get('palette', {}).get('accent') or '#F4C430')
        progress_cfg = {'enabled': True, 'color': accent_hex, 'position': 'bottom'}

    proj_path = a.export_project or os.path.join(asset_dir, 'project.json')
    write_json_atomic(proj_path, project.to_dict())
    result = TimelineRenderer().render(
        project, assets, out,
        preset=a.preset,
        color_look=a.look,
        lut_path=a.lut,
        loudness_target_lufs=a.loudness_target,
        hwaccel=bool(a.hwaccel),
        progress_bar=progress_cfg,
        voice_polish=bool(voice_assets),
        cache_dir=os.path.join(asset_dir, '.text-cache'),
    )
    print(f'2d ad ({profile.name} {W}x{H}) -> {result.path} [{result.quality.status}] | project: {proj_path}')
    if a.publish_pack:
        from allskill_core.publish_pack import export_publish_pack
        segs = [{'t0': sc['start'], 't1': sc['end'], 'text': sc.get('on_screen_text') or sc.get('voiceover') or ''} for sc in pack['scenes']]
        export_publish_pack(result.path, title=str(spec.get('title') or pack['title']), segments=segs, handle=spec.get('handle'), total_duration=total_dur)


if __name__ == '__main__':
    main()
