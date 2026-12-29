#!/usr/bin/env python3
"""Arabic Ad Poster Studio Renderer (2x supersampled Pillow).

  python engine/render.py examples/yemeni-coffee-ad-ar.json --size square --pack
  python engine/render.py examples/yemeni-coffee-ad-ar.json --all-sizes --pack
"""
import argparse
import json
import math
import os
import re
import sys
import tempfile
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

K = 2  # 2x supersampling for crisp edges and typography
HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
REPO_ROOT = os.path.dirname(SKILL_ROOT)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
from allskill_core.arabic import has_arabic, shape_text  # noqa: E402
from allskill_core.broadcast_cli import add_broadcast_args, render_with_broadcast_args  # noqa: E402
from allskill_core.errors import ValidationError  # noqa: E402
from allskill_core.io import load_json  # noqa: E402
from allskill_core.rendering import TimelineRenderer  # noqa: E402
from allskill_core.scene_adapters import ad_studio_commercial_project  # noqa: E402
from allskill_core.timeline import CameraMove, Clip, Project, Track, TrackKind  # noqa: E402
FONTS = os.path.join(SKILL_ROOT, 'fonts')

SIZES = {
    'square': (1080, 1080),
    'portrait': (1080, 1350),
    'story': (1080, 1920),
    'banner': (1920, 1080),
}

COL = {
    'white': (246, 247, 250), 'ink': (20, 24, 34), 'muted': (176, 188, 208),
    'gold': (236, 186, 56), 'amber': (196, 126, 16), 'red': (224, 58, 68),
    'green': (56, 182, 114), 'cyan': (54, 214, 212), 'blue': (74, 148, 238),
}
TOK = {'*': 'red', '^': 'gold', '_': 'green', '~': 'cyan'}

THEMES = {
    'dark_gold': {
        'bg': (11, 16, 28), 'surface': (18, 26, 44), 'scrim': (8, 12, 22),
        'text': (246, 247, 250), 'muted': (168, 184, 208), 'accent': 'gold',
        'accent2': 'cyan', 'badge': 'red', 'grid': (28, 42, 68), 'light': False,
    },
    'emerald': {
        'bg': (8, 26, 20), 'surface': (14, 40, 31), 'scrim': (6, 20, 15),
        'text': (244, 248, 244), 'muted': (158, 192, 178), 'accent': 'gold',
        'accent2': 'green', 'badge': 'gold', 'grid': (22, 56, 44), 'light': False,
    },
    'crimson': {
        'bg': (22, 10, 16), 'surface': (36, 16, 24), 'scrim': (18, 8, 12),
        'text': (250, 246, 248), 'muted': (210, 176, 186), 'accent': 'red',
        'accent2': 'gold', 'badge': 'red', 'grid': (54, 24, 36), 'light': False,
    },
    'navy': {
        'bg': (10, 22, 46), 'surface': (16, 34, 68), 'scrim': (8, 18, 38),
        'text': (244, 248, 255), 'muted': (158, 188, 226), 'accent': 'cyan',
        'accent2': 'gold', 'badge': 'gold', 'grid': (26, 52, 96), 'light': False,
    },
    'paper': {
        'bg': (244, 239, 228), 'surface': (255, 253, 248), 'scrim': (244, 239, 228),
        'text': (20, 26, 38), 'muted': (92, 98, 110), 'accent': 'amber',
        'accent2': 'green', 'badge': 'red', 'grid': (224, 216, 202), 'light': True,
    },
    'medical_blue': {
        'bg': (232, 245, 253), 'surface': (248, 252, 255), 'scrim': (232, 245, 253),
        'text': (11, 44, 82), 'muted': (64, 96, 128), 'accent': (14, 114, 186),
        'accent2': (19, 148, 198), 'badge': (14, 114, 186), 'grid': (208, 230, 244), 'light': True,
    },
    'aulaqi_lab': {
        'bg': (234, 243, 252), 'surface': (255, 255, 255), 'scrim': (234, 243, 252),
        'text': (3, 21, 33), 'muted': (79, 100, 122), 'accent': (23, 79, 126),
        'accent2': (0, 146, 69), 'badge': (230, 32, 37), 'grid': (205, 222, 238), 'light': True,
    },
    'usth_hospital': {
        'bg': (236, 246, 252), 'surface': (255, 255, 255), 'scrim': (236, 246, 252),
        'text': (22, 42, 86), 'muted': (72, 96, 126), 'accent': (0, 90, 156),
        'accent2': (0, 166, 81), 'badge': (227, 6, 19), 'grid': (204, 226, 242), 'light': True,
    },
}

AR_FONT_MAP = {
    'cairo': os.path.join(FONTS, 'Cairo-Black.ttf'),
    'tajawal': os.path.join(FONTS, 'Tajawal-Black.ttf'),
}
AR_FALLBACKS = [AR_FONT_MAP['cairo'], AR_FONT_MAP['tajawal'], r'C:\Windows\Fonts\arialbd.ttf']
_FC = {}


def font(name, size, arabic=False, family=None):
    size = max(12, int(round(size)))
    key = (name, size, bool(arabic), family)
    if key not in _FC:
        layout_engine = ImageFont.Layout.BASIC if hasattr(ImageFont, 'Layout') else None
        if arabic or family:
            cands = []
            if family:
                cands.append(AR_FONT_MAP.get(family.lower(), family))
            if arabic:
                cands += AR_FALLBACKS
            for p in cands:
                if p and os.path.exists(p):
                    try:
                        if layout_engine is not None:
                            _FC[key] = ImageFont.truetype(p, size, layout_engine=layout_engine)
                        else:
                            _FC[key] = ImageFont.truetype(p, size)
                        return _FC[key]
                    except OSError:
                        continue
        files = {'black': 'Inter-Black.otf', 'bold': 'Inter-Bold.otf',
                 'italic': 'Inter-ExtraBoldItalic.otf', 'mono': 'DejaVuSansMono-Bold.ttf'}
        fpath = os.path.join(FONTS, files.get(name, 'Inter-Bold.otf'))
        if layout_engine is not None:
            _FC[key] = ImageFont.truetype(fpath, size, layout_engine=layout_engine)
        else:
            _FC[key] = ImageFont.truetype(fpath, size)
    return _FC[key]


def rgb(c):
    if isinstance(c, str):
        if c in COL:
            return COL[c]
        c = c.lstrip('#')
        if len(c) == 3:
            c = ''.join(ch * 2 for ch in c)
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(c)


def fit_cover(im, tw, th):
    sw, sh = im.size
    scale = max(tw / sw, th / sh)
    nw, nh = int(round(sw * scale)), int(round(sh * scale))
    im = im.resize((nw, nh), Image.LANCZOS)
    x0 = (nw - tw) // 2
    y0 = (nh - th) // 2
    return im.crop((x0, y0, x0 + tw, y0 + th))


def add_glow(img, cx, cy, radius, color, strength=0.28):
    W, H = img.size
    m = Image.new('L', (W // 2, H // 2), 0)
    ImageDraw.Draw(m).ellipse([cx / 2 - radius / 2, cy / 2 - radius / 2, cx / 2 + radius / 2, cy / 2 + radius / 2], fill=255)
    m = m.filter(ImageFilter.GaussianBlur(radius / 3)).resize((W, H), Image.BILINEAR)
    r, g, b = rgb(color)
    gl = Image.merge('RGB', [m.point(lambda v, c=c: int(v * c / 255 * strength)) for c in (r, g, b)])
    return ImageChops.add(img, gl)


def parse_tokens(line):
    out, buf, col = [], '', 'white'
    for ch in line:
        if ch in TOK:
            if buf:
                out.append((buf, col))
            buf = ''
            col = TOK[ch] if col == 'white' else 'white'
        else:
            buf += ch
    if buf:
        out.append((buf, col))
    return out


def fit_font(name, size, lines, maxw, arabic=False, family=None, min_size=22):
    sz = int(round(size))
    while sz > min_size:
        f = font(name, sz * K, arabic=arabic, family=family)
        widest = 0.0
        for ln in lines:
            plain = re.sub(r'[*^_~]', '', ln)
            if arabic or has_arabic(plain):
                plain = shape_text(plain, rtl=True)
            widest = max(widest, f.getlength(plain) / K)
        if widest <= maxw:
            return f, sz
        sz -= 2
    return font(name, min_size * K, arabic=arabic, family=family), min_size


class Pen:
    def __init__(self, W, H):
        self.W, self.H = W, H
        self.img = Image.new('RGBA', (W * K, H * K), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def line(self, pts, col, w, alpha=255):
        c = rgb(col) + (alpha,)
        self.d.line([(x * K, y * K) for x, y in pts], fill=c, width=max(1, int(w * K)))

    def circle(self, x, y, r, fill=None, outline=None, w=0, alpha=255):
        f = rgb(fill) + (alpha,) if fill else None
        o = rgb(outline) + (alpha,) if outline else None
        self.d.ellipse([(x - r) * K, (y - r) * K, (x + r) * K, (y + r) * K], fill=f, outline=o, width=int(w * K))

    def rect(self, box, fill=None, outline=None, w=0, r=0, alpha=255):
        f = rgb(fill) + (alpha,) if fill else None
        o = rgb(outline) + (alpha,) if outline else None
        self.d.rounded_rectangle([v * K for v in box], int(r * K), fill=f, outline=o, width=int(w * K))

    def text(self, xy, s, f, col, anchor='mm', alpha=255, shaped=False):
        x, y = xy
        if has_arabic(s) and not shaped:
            s = shape_text(s, rtl=True)
        self.d.text((x * K, y * K), s, font=f, fill=rgb(col) + (alpha,), anchor=anchor)

    def draw_colored_line(self, cx, y, line, f, default_col, light=False, align='center'):
        parts = parse_tokens(line)
        rtl = has_arabic(line)
        if rtl:
            parts = [(shape_text(s, rtl=True), c) for s, c in reversed(parts)]
        widths = [f.getlength(s) / K for s, _ in parts]
        tw = sum(widths)
        if align == 'right':
            x = cx - tw
        elif align == 'left':
            x = cx
        else:
            x = cx - tw / 2.0
        for (s, c), w in zip(parts, widths):
            if c == 'white':
                col = default_col
            elif light and c == 'gold':
                col = COL['amber']
            else:
                col = c
            self.text((x, y), s, f, col, anchor='lm', shaped=rtl)
            x += w
        return tw

    def done(self):
        return self.img.reduce(K)


# ------------------------------------------------------------------ load
def load_brand(spec_dir, brand_path=None):
    cands = [brand_path] if brand_path else [
        os.path.join(spec_dir, 'brand.json'),
        os.path.join(SKILL_ROOT, 'brand.json'),
    ]
    for p in cands:
        if p and os.path.exists(p):
            return load_json(p)
    return {}


def load_spec(path, brand_path=None, theme_override=None, layout_override=None):
    ad = load_json(path)
    ad['_dir'] = os.path.dirname(os.path.abspath(path))
    if ad.get('use_brand', True) and brand_path != 'none':
        br = load_brand(ad['_dir'], None if brand_path in (None, 'auto') else brand_path)
        for k in ('lang', 'font', 'brand_name', 'handle', 'contact'):
            if k not in ad and k in br:
                ad[k] = br[k]
    ad['theme'] = theme_override or ad.get('theme', 'dark_gold')
    ad['layout'] = layout_override or ad.get('layout', 'luxury_dark')
    return ad


def resolve_image(ad):
    img_p = ad.get('image')
    if not img_p:
        return None
    for cand in (img_p, os.path.join(ad['_dir'], img_p), os.path.join(SKILL_ROOT, img_p)):
        if os.path.exists(cand):
            return Image.open(cand).convert('RGB')
    raise SystemExit(f'Image not found: {img_p}')


# ------------------------------------------------------------------ rendering
def apply_scrims(img, th, mode='top_bottom'):
    W, H = img.size
    sc = th['scrim']
    ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    if mode == 'top_bottom':
        top_h = int(H * 0.44)
        bot_h = int(H * 0.40)
        for y in range(0, top_h, 4):
            a = int(232 * ((1.0 - y / top_h) ** 1.35))
            d.rectangle([0, y, W, y + 4], fill=sc + (a,))
        for y in range(H - bot_h, H, 4):
            u = (y - (H - bot_h)) / bot_h
            a = int(242 * (u ** 1.25))
            d.rectangle([0, y, W, y + 4], fill=sc + (a,))
    elif mode == 'right_rtl':
        x_cut = int(W * 0.36)
        for x in range(x_cut, W, 4):
            u = (x - x_cut) / max(1, W - x_cut)
            a = int(248 * min(1.0, u * 1.45))
            d.rectangle([x, 0, x + 4, H], fill=sc + (a,))
    elif mode == 'medical_soft':
        # Soft bright clinical fade on right side & bottom footer so left photo stays crystal clear
        x_cut = int(W * 0.44)
        for x in range(x_cut, W, 4):
            u = (x - x_cut) / max(1, W - x_cut)
            a = int(215 * (u ** 1.15))
            d.rectangle([x, 0, x + 4, H], fill=sc + (a,))
        bot_h = int(H * 0.16)
        for y in range(H - bot_h, H, 4):
            u = (y - (H - bot_h)) / bot_h
            a = int(235 * (u ** 1.1))
            d.rectangle([0, y, W, y + 4], fill=sc + (a,))
    return Image.alpha_composite(img.convert('RGBA'), ov).convert('RGB')


def draw_cta_and_price(pen, ad, th, cx, y_cta, scale, fam, is_ar, align='center'):
    accent = ad.get('accent') or th['accent']
    cta_txt = ad.get('cta')
    price = ad.get('price')
    old_price = ad.get('old_price')

    # Price row right above CTA if present
    if price:
        py = y_cta - int(78 * scale)
        f_p = font('black', int(46 * scale) * K, arabic=has_arabic(price), family=fam)
        disp_p = shape_text(price, rtl=True) if has_arabic(price) else price
        pw = f_p.getlength(disp_p) / K
        if old_price:
            f_old = font('bold', int(30 * scale) * K, arabic=has_arabic(old_price), family=fam)
            disp_o = shape_text(old_price, rtl=True) if has_arabic(old_price) else old_price
            ow = f_old.getlength(disp_o) / K
            gap = 28 * scale
            total_w = pw + gap + ow
            px = (cx - total_w / 2 + pw / 2) if align == 'center' else (cx - pw / 2)
            ox = (px + pw / 2 + gap + ow / 2) if align == 'center' else (px - pw / 2 - gap - ow / 2)
            pen.text((px, py), disp_p, f_p, accent, shaped=has_arabic(price))
            pen.text((ox, py + 4), disp_o, f_old, th['muted'], shaped=has_arabic(old_price))
            pen.line([(ox - ow / 2 - 6, py + 5), (ox + ow / 2 + 6, py + 5)], 'red', 3.5)
        else:
            px = cx if align == 'center' else (cx - pw / 2)
            pen.text((px, py), disp_p, f_p, accent, shaped=has_arabic(price))

    if cta_txt:
        f_cta = font('black', int(34 * scale) * K, arabic=is_ar, family=fam)
        disp_c = shape_text(cta_txt, rtl=True) if is_ar else cta_txt
        bw = max(290 * scale, f_cta.getlength(disp_c) / K + 96 * scale)
        bh = 76 * scale
        bx = cx if align == 'center' else (cx - bw / 2)
        btn_fg = (255, 255, 255) if accent in ('red', 'blue', 'green') else (16, 18, 26)
        pen.rect([bx - bw / 2, y_cta - bh / 2, bx + bw / 2, y_cta + bh / 2], fill=accent, r=bh / 2)
        pen.text((bx, y_cta), disp_c, f_cta, btn_fg, shaped=is_ar)


def render_poster(ad, size_name='square'):
    W, H = SIZES[size_name]
    th = THEMES.get(ad['theme'], THEMES['dark_gold'])
    layout = ad['layout']
    fam = ad.get('font', 'cairo')
    is_ar = ad.get('lang', 'ar') == 'ar' or any(has_arabic(x) for x in (ad.get('headline') or []))
    scale = min(W, H) / 1080.0
    is_wide = W > H
    accent = ad.get('accent') or th['accent']

    # If banner (1920x1080) and has an image, automatically use split_promo for optimal widescreen composition
    if is_wide and ad.get('image') and layout in ('luxury_dark', 'hero_product', 'flash_sale'):
        layout = 'split_promo'

    src_img = resolve_image(ad)
    if src_img is not None and layout != 'service_card':
        if layout == 'split_promo':
            base = Image.new('RGB', (W, H), th['bg'])
            pw = int(W * 0.54)
            prod = fit_cover(src_img, pw, H)
            base.paste(prod, (0, 0))
            base = apply_scrims(base, th, mode='right_rtl')
        elif layout == 'split_scene':
            base = fit_cover(src_img, W, H)
        elif layout == 'medical_clean':
            base = fit_cover(src_img, W, H)
            base = apply_scrims(base, th, mode='medical_soft')
        else:
            base = fit_cover(src_img, W, H)
            base = apply_scrims(base, th, mode='top_bottom')
    else:
        base = Image.new('RGB', (W, H), th['bg'])
        if not th['light']:
            base = add_glow(base, W * 0.5, H * 0.28, min(W, H) * 0.68, accent, 0.30)
            base = add_glow(base, W * 0.18, H * 0.78, min(W, H) * 0.48, th['accent2'], 0.18)
            base = add_glow(base, W * 0.84, H * 0.66, min(W, H) * 0.42, accent, 0.14)
        # Subtle editorial surface grain so solid dark/light ad templates feel tactile
        try:
            import numpy as _np
            _rng = _np.random.default_rng(7)
            _arr = _np.asarray(base, dtype=_np.float32) + _rng.normal(0.0, 2.2 if th['light'] else 2.8, (H, W, 1)).astype(_np.float32)
            base = Image.fromarray(_np.clip(_arr, 0, 255).astype(_np.uint8), mode='RGB')
        except Exception:
            pass

    pen = Pen(W, H)

    # Subtle architectural grid for service_card & luxury_dark (when no photo)
    if layout == 'service_card' or src_img is None:
        step = int(68 * scale)
        for gx in range(0, W, step):
            pen.line([(gx, 0), (gx, H)], th['grid'], 1.1, alpha=110)
        for gy in range(0, H, step):
            pen.line([(0, gy), (W, gy)], th['grid'], 1.1, alpha=110)

    # Luxury corner framing brackets
    if layout in ('luxury_dark', 'service_card', 'flash_sale'):
        m = int(42 * scale)
        bl = int(48 * scale)
        bc = th['badge'] if layout == 'flash_sale' else accent
        for cx, cy, sx, sy in ((m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)):
            pen.line([(cx, cy + sy * bl), (cx, cy), (cx + sx * bl, cy)], bc, 4, alpha=185)

    # ------------------------------------------------------------ SPLIT SCENE (Full-Bleed Visual + Top-Left Brand + Lower-Center Hero)
    if layout == 'split_scene':
        # Thin top brand identity bar
        bar_h = int(9 * scale)
        pen.rect([0, 0, int(W * 0.56), bar_h], fill=accent, r=0)
        pen.rect([int(W * 0.56), 0, int(W * 0.72), bar_h], fill=(0, 174, 239), r=0)
        pen.rect([int(W * 0.72), 0, int(W * 0.86), bar_h], fill=th['accent2'], r=0)
        pen.rect([int(W * 0.86), 0, W, bar_h], fill=th['badge'], r=0)

        # Top-left Hospital Emblem + Bilingual Title (centered stacked lockup like reference)
        cx_l = int(185 * scale)
        top_y = int(38 * scale)
        logo_p = ad.get('logo')
        emblem_bottom = top_y + int(86 * scale)
        if logo_p:
            if not os.path.isabs(logo_p):
                for base_d in (ad['_dir'], SKILL_ROOT, os.getcwd()):
                    cand = os.path.join(base_d, logo_p)
                    if os.path.exists(cand):
                        logo_p = cand
                        break
            if os.path.exists(logo_p):
                limg = Image.open(logo_p).convert('RGBA')
                limg.thumbnail((int(108 * scale), int(108 * scale)), Image.LANCZOS)
                base.paste(limg, (int(cx_l - limg.width / 2), top_y), limg)
                emblem_bottom = top_y + limg.height + int(10 * scale)
        b_ar = ad.get('brand_name') or ''
        b_en = ad.get('brand_en') or ''
        if b_ar:
            f_ba, _ = fit_font('black', 22 * scale, [b_ar], int(340 * scale), arabic=True, family=fam, min_size=15)
            pen.text((cx_l, emblem_bottom + int(12 * scale)), b_ar, f_ba, accent)
            emblem_bottom += int(32 * scale)
        if b_en:
            f_be = font('bold', int(13.5 * scale) * K, arabic=False)
            pen.text((cx_l, emblem_bottom + int(8 * scale)), b_en, f_be, th['text'])

        # Lower-center Hero Headline & Subheadline (sits cleanly under the stretcher)
        cy_hl = int(H * 0.755)
        hl = ad.get('headline') or []
        if hl:
            f_hl, hsz = fit_font('black', 64 * scale, hl, int(W * 0.56), arabic=is_ar, family=fam, min_size=36)
            for idx, ln in enumerate(hl):
                pen.draw_colored_line(W / 2, cy_hl, ln, f_hl, accent if idx == 0 else th['text'], light=True)
                cy_hl += int(hsz * 1.30)
        if ad.get('subheadline'):
            f_sub, _ = fit_font('bold', 30 * scale, [ad['subheadline']], int(W * 0.56), arabic=is_ar, family=fam, min_size=20)
            pen.draw_colored_line(W / 2, cy_hl + int(6 * scale), ad['subheadline'], f_sub, th['text'], light=True)

        # Bottom Hospital Contact Row (Hotline bottom-left, Website bottom-right)
        has_des = bool(ad.get('designer'))
        fy = H - int((82 if has_des else 56) * scale)
        phone = ad.get('phone') or ''
        website = ad.get('website') or ''
        if phone:
            f_plbl = font('bold', int(15 * scale) * K, arabic=True, family=fam)
            f_pval = font('black', int(32 * scale) * K, arabic=False)
            pen.text((int(42 * scale), fy - int(22 * scale)), 'الطوارئ والسنترال', f_plbl, th['muted'], anchor='lm')
            pen.text((int(42 * scale), fy + int(10 * scale)), phone, f_pval, accent, anchor='lm')
        if website:
            f_wlbl = font('bold', int(15 * scale) * K, arabic=True, family=fam)
            f_wval = font('bold', int(21 * scale) * K, arabic=False)
            if ad.get('location'):
                pen.text((W - int(42 * scale), fy - int(22 * scale)), ad['location'], f_wlbl, th['muted'], anchor='rm')
            pen.text((W - int(42 * scale), fy + int(10 * scale)), website, f_wval, accent, anchor='rm')

    # ------------------------------------------------------------ MEDICAL CLEAN (Clinical RTL Reference Layout)
    elif layout == 'medical_clean':
        # Subtle top brand identity bar (Primary Blue | Crimson Red | Medical Green when badge != accent)
        bar_h = int(10 * scale)
        if th['badge'] != accent and th['accent2'] != accent:
            pen.rect([0, 0, int(W * 0.62), bar_h], fill=accent, r=0)
            pen.rect([int(W * 0.62), 0, int(W * 0.81), bar_h], fill=th['badge'], r=0)
            pen.rect([int(W * 0.81), 0, W, bar_h], fill=th['accent2'], r=0)
        else:
            pen.rect([0, 0, W, bar_h], fill=accent, r=0)

        # Top-left Brand Header (official wide PNG lockup OR circular emblem + Arabic & English name)
        lx, ly = int(66 * scale), int(86 * scale)
        r_logo = int(35 * scale)
        cx_l, cy_l = lx + r_logo, ly
        logo_p = ad.get('logo')
        logo_used = False
        wide_logo = False
        if logo_p:
            if not os.path.isabs(logo_p):
                for base_d in (ad['_dir'], SKILL_ROOT, os.getcwd()):
                    cand = os.path.join(base_d, logo_p)
                    if os.path.exists(cand):
                        logo_p = cand
                        break
            if os.path.exists(logo_p):
                limg = Image.open(logo_p).convert('RGBA')
                if limg.width > limg.height * 2.0:
                    target_w = int(430 * scale)
                    target_h = int(round(target_w * limg.height / limg.width))
                    limg = limg.resize((target_w, target_h), Image.LANCZOS)
                    limg = limg.filter(ImageFilter.UnsharpMask(radius=1.0, percent=85, threshold=2))
                    base.paste(limg, (int(56 * scale), int(48 * scale)), limg)
                    wide_logo = True
                else:
                    limg.thumbnail((int(r_logo * 2.2), int(r_logo * 2.2)), Image.LANCZOS)
                    base.paste(limg, (int(cx_l - limg.width / 2), int(cy_l - limg.height / 2)), limg)
                logo_used = True
        if not logo_used:
            pen.circle(cx_l, cy_l, r_logo + int(3 * scale), outline=th['text'], w=2.5, alpha=210)
            pen.circle(cx_l, cy_l, r_logo - int(2 * scale), fill=accent)
            pen.rect([cx_l - 5.5 * scale, cy_l - 17 * scale, cx_l + 5.5 * scale, cy_l + 17 * scale], fill='white', r=3 * scale)
            pen.rect([cx_l - 17 * scale, cy_l - 5.5 * scale, cx_l + 17 * scale, cy_l + 5.5 * scale], fill='white', r=3 * scale)
        if not wide_logo:
            tx_l = lx + r_logo * 2 + int(20 * scale)
            b_ar = ad.get('brand_name') or ''
            b_en = ad.get('brand_en') or ''
            if b_ar:
                f_ba = font('black', int(28 * scale) * K, arabic=has_arabic(b_ar), family=fam)
                pen.text((tx_l, ly - int(15 * scale)), b_ar, f_ba, th['text'], anchor='lm')
            if b_en:
                f_be = font('bold', int(18 * scale) * K, arabic=False)
                pen.text((tx_l, ly + int(24 * scale)), b_en, f_be, accent, anchor='lm')

        # Right-side Editorial RTL Block (Optional Brand Slogan Pill + Headline + Accent Divider + 4 Bullets)
        rx = W - int(66 * scale)
        maxw = int(W * 0.50)
        y = int(H * 0.215) if ad.get('slogan') else int(H * 0.255)
        if ad.get('slogan'):
            sl = ad['slogan']
            f_sl = font('black', int(25 * scale) * K, arabic=has_arabic(sl), family=fam)
            plain_sl = re.sub(r'[*^_~]', '', sl)
            sw = f_sl.getlength(shape_text(plain_sl, rtl=True)) / K + int(44 * scale)
            pen.rect([rx - sw, y - int(24 * scale), rx, y + int(24 * scale)],
                     fill=th['surface'], outline=th['grid'], w=2.2, r=24 * scale, alpha=240)
            pen.draw_colored_line(rx - int(22 * scale), y, sl, f_sl, accent, light=th['light'], align='right')
            y += int(78 * scale)
        hl = ad.get('headline') or []
        if hl:
            f_hl, hsz = fit_font('black', 60 * scale, hl, maxw, arabic=is_ar, family=fam, min_size=34)
            for idx, ln in enumerate(hl):
                pen.draw_colored_line(rx, y, ln, f_hl, accent if idx == 0 else th['text'], light=th['light'], align='right')
                y += int(hsz * 1.36)
            # Crisp brand accent underline right under headline
            y += int(6 * scale)
            pen.rect([rx - int(115 * scale), y - int(3 * scale), rx, y + int(3 * scale)], fill=th['badge'], r=3 * scale)
            pen.rect([rx - int(195 * scale), y - int(3 * scale), rx - int(125 * scale), y + int(3 * scale)], fill=th['accent2'], r=3 * scale)
            y += int(38 * scale)
        bullet_col = th['accent2'] if th['accent2'] != accent else accent
        for feat in (ad.get('features') or [])[:4]:
            f_ft, _ = fit_font('bold', 24 * scale, [feat], maxw - int(34 * scale), arabic=is_ar, family=fam, min_size=17)
            pen.circle(rx - 8 * scale, y, 6 * scale, fill=bullet_col)
            pen.draw_colored_line(rx - 26 * scale, y, feat, f_ft, th['text'], light=th['light'], align='right')
            y += int(48 * scale)

        # Clean bottom contact footer (phone left with symmetric margin, website/email right)
        fy = H - int((96 if ad.get('designer') else 72) * scale)
        pen.line([(int(64 * scale), fy - int(46 * scale)), (W - int(64 * scale), fy - int(46 * scale))], th['grid'], 2)
        phone = ad.get('phone') or ''
        website = ad.get('website') or ''
        if phone:
            f_lbl = font('bold', int(17 * scale) * K, arabic=True, family=fam)
            f_val = font('bold', int(22 * scale) * K, arabic=False)
            pw = f_val.getlength(phone) / K
            px_icon = max(int(340 * scale), int(68 * scale + pw + 34 * scale))
            pen.circle(px_icon, fy, int(22 * scale), outline=accent, w=2.5)
            # Minimalist vector phone handset inside circle
            r_h = int(9 * scale)
            pen.line([
                (px_icon - r_h, fy - int(6 * scale)),
                (px_icon - int(5 * scale), fy + int(3 * scale)),
                (px_icon + int(3 * scale), fy + int(8 * scale)),
                (px_icon + r_h, fy + int(5 * scale)),
            ], bullet_col, 3.8)
            pen.circle(px_icon - r_h + int(2 * scale), fy - int(6 * scale), int(3.2 * scale), fill=bullet_col)
            pen.circle(px_icon + r_h - int(1 * scale), fy + int(5 * scale), int(3.2 * scale), fill=bullet_col)
            pen.text((px_icon - int(34 * scale), fy - int(14 * scale)), 'اتصل بنا الآن', f_lbl, th['muted'], anchor='rm')
            pen.text((px_icon - int(34 * scale), fy + int(15 * scale)), phone, f_val, th['text'], anchor='rm')
        if website:
            wx_icon = W - int(86 * scale)
            r_g = int(22 * scale)
            pen.circle(wx_icon, fy, r_g, outline=accent, w=2.5)
            # Clean globe icon (equator + vertical meridian ellipse)
            pen.line([(wx_icon - int(18 * scale), fy), (wx_icon + int(18 * scale), fy)], bullet_col, 2.0)
            pen.line([(wx_icon, fy - int(18 * scale)), (wx_icon, fy + int(18 * scale))], bullet_col, 2.0)
            pen.d.ellipse([
                (wx_icon - int(9 * scale)) * K, (fy - int(18 * scale)) * K,
                (wx_icon + int(9 * scale)) * K, (fy + int(18 * scale)) * K
            ], outline=rgb(bullet_col) + (255,), width=int(2.0 * K))
            f_lbl = font('bold', int(17 * scale) * K, arabic=True, family=fam)
            f_val = font('bold', int(22 * scale) * K, arabic=False)
            pen.text((wx_icon - int(34 * scale), fy - int(14 * scale)), 'للاستفسارات والنتائج', f_lbl, th['muted'], anchor='rm')
            pen.text((wx_icon - int(34 * scale), fy + int(15 * scale)), website, f_val, th['text'], anchor='rm')

    # ------------------------------------------------------------ SPLIT PROMO (RTL)
    elif layout == 'split_promo':
        rx = W - int(76 * scale)
        maxw = int(W * 0.47)
        y = int(H * 0.14)
        if ad.get('eyebrow'):
            eb = ad['eyebrow']
            f_eb = font('mono', int(22 * scale) * K, arabic=has_arabic(eb), family=fam)
            disp = shape_text(eb, rtl=True) if has_arabic(eb) else eb
            ew = f_eb.getlength(disp) / K + 40 * scale
            pen.rect([rx - ew, y - 22 * scale, rx, y + 22 * scale], fill=th['surface'], outline=accent, w=2.5, r=22 * scale, alpha=235)
            pen.text((rx - ew / 2, y), disp, f_eb, accent if not th['light'] else th['text'], shaped=has_arabic(eb))
            y += int(76 * scale)
        hl = ad.get('headline') or []
        if hl:
            f_hl, hsz = fit_font('black', 62 * scale, hl, maxw, arabic=is_ar, family=fam, min_size=34)
            for ln in hl:
                pen.draw_colored_line(rx, y, ln, f_hl, th['text'], light=th['light'], align='right')
                y += int(hsz * 1.42)
            y += int(12 * scale)
        if ad.get('subheadline'):
            f_sub, _ = fit_font('bold', 28 * scale, [ad['subheadline']], maxw, arabic=is_ar, family=fam, min_size=20)
            pen.draw_colored_line(rx, y, ad['subheadline'], f_sub, th['muted'], light=th['light'], align='right')
            y += int(64 * scale)
        # Features list
        for feat in (ad.get('features') or [])[:3]:
            f_ft, _ = fit_font('bold', 25 * scale, [feat], maxw - 40, arabic=is_ar, family=fam, min_size=18)
            pen.circle(rx - 12 * scale, y, 8 * scale, fill=accent)
            pen.draw_colored_line(rx - 32 * scale, y, feat, f_ft, th['text'], light=th['light'], align='right')
            y += int(52 * scale)
        if ad.get('badge'):
            bx, by = int(W * 0.14), int(H * 0.16)
            btxt = ad['badge']
            f_b = font('black', int(32 * scale) * K, arabic=has_arabic(btxt), family=fam)
            disp_b = shape_text(btxt, rtl=True) if has_arabic(btxt) else btxt
            bw = max(165 * scale, f_b.getlength(disp_b) / K + 54 * scale)
            pen.rect([bx - bw / 2, by - 36 * scale, bx + bw / 2, by + 36 * scale], fill=th['badge'], r=36 * scale)
            pen.text((bx, by), disp_b, f_b, (255, 255, 255), shaped=has_arabic(btxt))
        draw_cta_and_price(pen, ad, th, rx, H - int(150 * scale), scale, fam, is_ar, align='right')
        if ad.get('brand_name'):
            f_br = font('mono', int(22 * scale) * K, arabic=has_arabic(ad['brand_name']), family=fam)
            pen.text((rx, H - int(58 * scale)), ad['brand_name'], f_br, th['muted'], anchor='rm')

    # ------------------------------------------------------------ SERVICE CARD
    elif layout == 'service_card':
        y = int(H * 0.10)
        if ad.get('eyebrow'):
            eb = ad['eyebrow']
            f_eb = font('mono', int(24 * scale) * K, arabic=has_arabic(eb), family=fam)
            disp = shape_text(eb, rtl=True) if has_arabic(eb) else eb
            ew = f_eb.getlength(disp) / K + 52 * scale
            pen.rect([W / 2 - ew / 2, y - 24 * scale, W / 2 + ew / 2, y + 24 * scale],
                     fill=th['surface'], outline=accent, w=2.5, r=24 * scale, alpha=235)
            pen.text((W / 2, y), disp, f_eb, accent if not th['light'] else th['text'], shaped=has_arabic(eb))
            y += int(84 * scale)
        hl = ad.get('headline') or []
        if hl:
            f_hl, hsz = fit_font('black', 68 * scale, hl, W - int(150 * scale), arabic=is_ar, family=fam, min_size=36)
            for ln in hl:
                pen.draw_colored_line(W / 2, y, ln, f_hl, th['text'], light=th['light'])
                y += int(hsz * 1.42)
            y += int(14 * scale)
        if ad.get('subheadline'):
            f_sub, _ = fit_font('bold', 30 * scale, [ad['subheadline']], W - int(180 * scale), arabic=is_ar, family=fam, min_size=20)
            pen.draw_colored_line(W / 2, y, ad['subheadline'], f_sub, th['muted'], light=th['light'])
            y += int(66 * scale)
        # 3 Elevated Feature Cards
        feats = (ad.get('features') or [])[:3]
        if feats:
            cw = min(W - int(160 * scale), int(860 * scale))
            ch = int(96 * scale)
            gap = int(24 * scale)
            for idx, feat in enumerate(feats):
                cy = y + idx * (ch + gap) + ch / 2
                col = (accent, th['accent2'], 'green')[idx % 3]
                # Soft drop shadow + glassmorphic layered card + specular top rim
                pen.rect([W / 2 - cw / 2 + 4 * scale, cy - ch / 2 + 8 * scale,
                          W / 2 + cw / 2 + 4 * scale, cy + ch / 2 + 8 * scale],
                         fill=(0, 0, 0), r=24 * scale, alpha=85)
                pen.rect([W / 2 - cw / 2, cy - ch / 2, W / 2 + cw / 2, cy + ch / 2],
                         fill=th['surface'], outline=col, w=2.5, r=24 * scale, alpha=238)
                pen.line([(W / 2 - cw / 2 + 30 * scale, cy - ch / 2 + 2 * scale),
                          (W / 2 + cw / 2 - 30 * scale, cy - ch / 2 + 2 * scale)],
                         (255, 255, 255), 2, alpha=70)
                dot_x = (W / 2 + cw / 2 - 48 * scale) if is_ar else (W / 2 - cw / 2 + 48 * scale)
                pen.circle(dot_x, cy, 22 * scale, fill=col, alpha=48)
                pen.circle(dot_x, cy, 12 * scale, fill=col)
                f_ft, _ = fit_font('bold', 29 * scale, [feat], cw - int(130 * scale), arabic=is_ar, family=fam, min_size=19)
                tx = (dot_x - 36 * scale) if is_ar else (dot_x + 36 * scale)
                pen.draw_colored_line(tx, cy, feat, f_ft, th['text'], light=th['light'], align='right' if is_ar else 'left')
        draw_cta_and_price(pen, ad, th, W / 2, H - int(175 * scale), scale, fam, is_ar)
        footer = ' • '.join(x for x in (ad.get('brand_name'), ad.get('contact')) if x)
        if footer:
            f_ft, _ = fit_font('mono', 22 * scale, [footer], W - 120, arabic=has_arabic(footer), family=fam, min_size=16)
            pen.text((W / 2, H - int(68 * scale)), footer, f_ft, th['muted'])

    # ------------------------------------------------------------ LUXURY DARK / HERO PRODUCT / FLASH SALE
    else:
        y = int(H * 0.095)
        if ad.get('eyebrow'):
            eb = ad['eyebrow']
            f_eb = font('mono', int(23 * scale) * K, arabic=has_arabic(eb), family=fam)
            disp = shape_text(eb, rtl=True) if has_arabic(eb) else eb
            ew = f_eb.getlength(disp) / K + 48 * scale
            pen.rect([W / 2 - ew / 2, y - 23 * scale, W / 2 + ew / 2, y + 23 * scale],
                     fill=th['surface'], outline=accent, w=2.5, r=23 * scale, alpha=225)
            pen.text((W / 2, y), disp, f_eb, accent if not th['light'] else th['text'], shaped=has_arabic(eb))
            y += int(76 * scale)
        hl = ad.get('headline') or []
        if hl:
            f_hl, hsz = fit_font('black', (70 if layout == 'flash_sale' else 66) * scale, hl,
                                 W - int(140 * scale), arabic=is_ar, family=fam, min_size=36)
            for ln in hl:
                pen.draw_colored_line(W / 2, y, ln, f_hl, th['text'], light=th['light'])
                y += int(hsz * 1.40)
            y += int(10 * scale)
        if ad.get('subheadline'):
            f_sub, _ = fit_font('bold', 28 * scale, [ad['subheadline']], W - int(180 * scale), arabic=is_ar, family=fam, min_size=19)
            pen.draw_colored_line(W / 2, y, ad['subheadline'], f_sub, th['muted'], light=th['light'])

        # Floating Offer Badge (top-left on RTL so it never collides with centered headline)
        if ad.get('badge'):
            btxt = ad['badge']
            f_b = font('black', int((32 if layout == 'flash_sale' else 28) * scale) * K, arabic=has_arabic(btxt), family=fam)
            disp_b = shape_text(btxt, rtl=True) if has_arabic(btxt) else btxt
            br = max(68 * scale, f_b.getlength(disp_b) / K / 2 + 26 * scale)
            bx = int(W - 135 * scale) if layout == 'flash_sale' else int(145 * scale)
            by = int(H * 0.36) if H >= 1350 else int(H * 0.37)
            bcol = th['badge']
            pen.circle(bx, by, br + 6, outline=accent, w=3, alpha=200)
            pen.circle(bx, by, br, fill=bcol, alpha=245)
            pen.text((bx, by), disp_b, f_b, (255, 255, 255) if bcol == 'red' else (16, 18, 26), shaped=has_arabic(btxt))

        # Bottom features strip (on tall portrait/story formats)
        feats = (ad.get('features') or [])[:3]
        if feats and H >= 1300:
            fy = H - int(320 * scale)
            f_chip = font('bold', int(21 * scale) * K, arabic=is_ar, family=fam)
            chip_gap = 18 * scale
            chips_info = [(shape_text(ft, rtl=True) if is_ar else ft) for ft in feats]
            cws = [f_chip.getlength(c) / K + 36 * scale for c in chips_info]
            if sum(cws) + chip_gap * (len(cws) - 1) <= W - 100:
                x = W / 2 - (sum(cws) + chip_gap * (len(cws) - 1)) / 2
                for disp_c, cw in zip(chips_info, cws):
                    pen.rect([x, fy - 24 * scale, x + cw, fy + 24 * scale],
                             fill=th['surface'], outline=accent, w=2, r=24 * scale, alpha=220)
                    pen.text((x + cw / 2, fy), disp_c, f_chip, th['text'], shaped=is_ar)
                    x += cw + chip_gap

        draw_cta_and_price(pen, ad, th, W / 2, H - int(155 * scale), scale, fam, is_ar)
        footer = ' • '.join(x for x in (ad.get('brand_name'), ad.get('contact')) if x)
        if footer:
            f_ft, _ = fit_font('mono', 21 * scale, [footer], W - 120, arabic=has_arabic(footer), family=fam, min_size=15)
            pen.text((W / 2, H - int(64 * scale)), footer, f_ft, th['muted'])

    # Optional sleek designer signature bar at the very bottom edge (works across all layouts)
    if ad.get('designer'):
        dtxt = ad['designer']
        bh = int(38 * scale)
        pen.rect([0, H - bh, W, H], fill=th['text'] if th['light'] else th['surface'], r=0, alpha=232)
        f_des = font('bold', int(17 * scale) * K, arabic=has_arabic(dtxt), family=fam)
        pen.text((W / 2, H - bh / 2), dtxt, f_des, (245, 248, 252))

    ov = pen.done()
    base.paste(ov, (0, 0), ov)
    return base


def render_video_ad(ad, size_name='story', duration=8.0, output_path=None,
                    motion=CameraMove.PUSH_IN, music_path=None, voice_path=None,
                    broadcast_args=None):
    """Export the existing poster design as a locally rendered motion-ad MP4.

    This preserves the poster's original art direction and uses the shared timeline
    renderer for camera motion and optional local audio. It is not AI video generation.
    """
    if size_name not in SIZES:
        raise ValidationError('Unknown ad video size: %s' % size_name)
    if not isinstance(duration, (int, float)) or isinstance(duration, bool) or \
            not math.isfinite(duration) or duration <= 0:
        raise ValidationError('Ad video duration must be a finite number greater than zero')
    try:
        motion = motion if isinstance(motion, CameraMove) else CameraMove(motion)
    except (TypeError, ValueError) as exc:
        raise ValidationError('Unsupported ad video motion: %s' % motion) from exc

    width, height = SIZES[size_name]
    name = ad.get('name', 'ad')
    safe_name = re.sub(r'[^\w.-]+', '_', str(name)).strip('._') or 'ad'
    if not output_path:
        output_path = os.path.join(ad.get('_dir', os.getcwd()), '%s-%s-video.mp4' % (safe_name, size_name))

    with tempfile.TemporaryDirectory(prefix='allskill-ad-video-') as temporary:
        poster_path = os.path.join(temporary, 'poster.png')
        render_poster(ad, size_name).save(poster_path)
        tracks = [Track(TrackKind.IMAGE, 'Ad design', [Clip(
            'ad-poster', 0, float(duration), camera_move=motion,
        )], id='ad-design-track')]
        asset_paths = {'ad-poster': poster_path}
        for asset_id, track_kind, track_name, path in (
            ('ad-voice', TrackKind.VOICE, 'Voice', voice_path),
            ('ad-music', TrackKind.MUSIC, 'Music', music_path),
        ):
            if path:
                absolute_path = os.path.abspath(os.fspath(path))
                if not os.path.isfile(absolute_path):
                    raise ValidationError('Ad video audio asset does not exist: %s' % absolute_path)
                tracks.append(Track(track_kind, track_name, [Clip(asset_id, 0, float(duration))],
                                    id='ad-%s-track' % asset_id))
                asset_paths[asset_id] = absolute_path
        project = Project('Ad video: %s' % name, width, height, 30, tracks,
                          metadata={'skill': 'ad-studio', 'render_mode': 'motion-poster'})
        if broadcast_args is not None:
            return render_with_broadcast_args(
                project, asset_paths, output_path, broadcast_args,
                accent_color=str(ad.get('accent') or '#F4C430'),
            )
        return TimelineRenderer().render(project, asset_paths, output_path)


def render_commercial_ad(ad, size_name='story', scene_duration=2.4, output_path=None,
                         music_path=None, voice_path=None, export_project_path=None,
                         broadcast_args=None):
    """Render a 7-scene commercial (hook/product/details/benefits/offer/cta/brand_end).

    Uses native Arabic/Latin text layers, exact prices/badges/CTA, and logo layers
    inside the shared allskill_core multi-track timeline.
    """
    profile_map = {'story': '9:16', 'banner': '16:9', 'square': '1:1', 'portrait': '4:5'}
    profile_name = profile_map.get(size_name, size_name)
    name = ad.get('name', 'ad')
    safe_name = re.sub(r'[^\w.-]+', '_', str(name)).strip('._') or 'ad'
    if not output_path:
        output_path = os.path.join(ad.get('_dir', os.getcwd()), '%s-%s-commercial.mp4' % (safe_name, size_name))
    with tempfile.TemporaryDirectory(prefix='allskill-ad-comm-') as temporary:
        bg_path = None
        if not ad.get('image'):
            # Generate a clean text-free branded backdrop matching the ad theme.
            th = THEMES.get(ad.get('theme', 'dark_gold'), THEMES['dark_gold'])
            W, H = SIZES.get(size_name, (1080, 1920))
            backdrop = Image.new('RGB', (W, H), th['bg'])
            if not th['light']:
                backdrop = add_glow(backdrop, W * 0.5, H * 0.38, min(W, H) * 0.65, ad.get('accent') or th['accent'], 0.28)
            bg_path = os.path.join(temporary, 'backdrop.png')
            backdrop.save(bg_path)
        project, assets = ad_studio_commercial_project(
            ad, profile_name=profile_name, background_image=bg_path,
            voice_path=voice_path, music_path=music_path, scene_duration=scene_duration,
        )
        if export_project_path:
            os.makedirs(os.path.dirname(os.path.abspath(export_project_path)), exist_ok=True)
            with open(export_project_path, 'w', encoding='utf-8') as fh:
                json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
        if broadcast_args is not None:
            return render_with_broadcast_args(
                project, assets, output_path, broadcast_args,
                accent_color=str(ad.get('accent') or '#F4C430'),
            )
        return TimelineRenderer().render(project, assets, output_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('spec')
    ap.add_argument('--size', choices=list(SIZES), default='square')
    ap.add_argument('--all-sizes', action='store_true', help='export all 4 social sizes at once')
    ap.add_argument('--out')
    ap.add_argument('--pack', action='store_true', help='save inside out/<name>/')
    ap.add_argument('--theme', choices=list(THEMES))
    ap.add_argument('--layout', choices=['luxury_dark', 'hero_product', 'flash_sale', 'split_promo', 'service_card', 'medical_clean', 'split_scene'])
    ap.add_argument('--brand')
    ap.add_argument('--video', action='store_true', help='export a motion-poster MP4 through allskill_core')
    ap.add_argument('--commercial', action='store_true', help='export a 7-scene editable commercial MP4 through allskill_core')
    ap.add_argument('--engine', choices=['pillow', 'motion'], default='pillow',
                    help='visual renderer for --video/--commercial: pillow (allskill_core default) or motion (Revideo MIT Canvas2D)')
    ap.add_argument('--scene-duration', type=float, default=2.4, help='default duration per commercial scene in seconds')
    ap.add_argument('--export-project', help='write editable schema-v1 project JSON alongside --commercial')
    ap.add_argument('--duration', type=float, default=8.0, help='motion-poster duration in seconds')
    ap.add_argument('--motion', choices=[move.value for move in CameraMove], default=CameraMove.PUSH_IN.value)
    ap.add_argument('--music', help='optional local music or ambience file')
    ap.add_argument('--voice', help='optional local narration file')
    add_broadcast_args(ap)
    a = ap.parse_args()

    ad = load_spec(a.spec, a.brand, a.theme, a.layout)
    name = os.path.splitext(os.path.basename(a.spec))[0]
    targets = list(SIZES) if a.all_sizes else [a.size]
    if (a.video or a.commercial) and a.out and a.all_sizes:
        ap.error('--out can be used with --video/--commercial only when exporting one size')
    for sz in targets:
        if (a.video or a.commercial) and a.engine == 'motion':
            import subprocess
            import shutil
            import imageio_ffmpeg
            from allskill_core.audio_engine import (
                AudioMixClip,
                AudioMixer,
                decode_audio_pcm,
                synthesize_procedural_music_stereo,
                write_wav_auto,
            )
            import numpy as np
            _ff = shutil.which('ffmpeg') or imageio_ffmpeg.get_ffmpeg_exe()
            repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            motion_dir = os.path.join(repo_root, 'motion-engine')
            render_script = os.path.join(motion_dir, 'render.mjs')
            if not os.path.isfile(render_script) or not os.path.isdir(os.path.join(motion_dir, 'node_modules')):
                raise SystemExit('Revideo motion engine is not installed. Run: cd motion-engine && npm install')
            out_p = a.out or (os.path.join('out', name, f'{sz}-motion.mp4') if a.pack else os.path.join(ad['_dir'], f'{name}-{sz}-motion.mp4'))
            os.makedirs(os.path.dirname(os.path.abspath(out_p)), exist_ok=True)
            W_s, H_s = SIZES[sz]
            th = THEMES.get(ad.get('theme', 'dark_gold'), THEMES['dark_gold'])
            dur_s = float(a.duration if a.video else max(5.0, a.scene_duration * 2.5))
            spec_payload = {
                'name': name,
                'lang': 'ar' if ad.get('_ar') or any(has_arabic(ln) for ln in (ad.get('headline') or [])) else 'en',
                'font': ad.get('font', 'cairo'),
                'layout': ad.get('layout', 'service_card'),
                'theme': ad.get('theme', 'dark_gold'),
                'eyebrow': ad.get('eyebrow'),
                'headline': ad.get('headline') or [],
                'subheadline': ad.get('subheadline'),
                'features': ad.get('features') or [],
                'badge': ad.get('badge'),
                'price': ad.get('price'),
                'old_price': ad.get('old_price'),
                'cta': ad.get('cta'),
                'brand_name': ad.get('brand_name'),
                'contact': ad.get('contact'),
                'designer': ad.get('designer'),
                'accent': '#%02x%02x%02x' % rgb(ad.get('accent') or th['accent']),
                'accent2': '#%02x%02x%02x' % rgb(th['accent2']),
                'bg': '#%02x%02x%02x' % rgb(th['bg']),
                'bg2': '#%02x%02x%02x' % rgb(th.get('surface', th['bg'])),
                'text': '#%02x%02x%02x' % rgb(th['text']),
                'muted': '#%02x%02x%02x' % rgb(th['muted']),
                'light': bool(th['light']),
                'duration': dur_s,
                'image_path': ad.get('image') if ad.get('image') and os.path.isfile(ad['image']) else '',
            }
            spec_tmp = out_p + '.motion.json'
            vid_tmp = out_p + '.silent.mp4'
            wav_tmp = out_p + '.wav'
            with open(spec_tmp, 'w', encoding='utf-8') as fh:
                json.dump(spec_payload, fh, ensure_ascii=False, indent=2)
            # Honor user-supplied --voice / --music with automatic ducking, else upbeat stereo bed
            if a.voice and os.path.isfile(a.voice):
                clips = [AudioMixClip('ad-voice', 'voice', 0.15, decode_audio_pcm(a.voice, 44100))]
                if a.music and os.path.isfile(a.music):
                    m_pcm = decode_audio_pcm(a.music, 44100)
                else:
                    m_pcm = synthesize_procedural_music_stereo(dur_s + 0.3, mood='upbeat', sample_rate=44100).mean(axis=1)
                clips.append(AudioMixClip('ad-music', 'music', 0.0, m_pcm, gain_db=-4.0, duck_under_voice=True))
                mixed, _ = AudioMixer(sample_rate=44100, duck_db=-11.0).mix(clips, dur_s + 0.3)
                write_wav_auto(wav_tmp, np.stack([mixed, mixed], axis=1), sample_rate=44100)
            elif a.music and os.path.isfile(a.music):
                m_pcm = decode_audio_pcm(a.music, 44100)
                target_n = int(round((dur_s + 0.3) * 44100))
                if len(m_pcm) < target_n and len(m_pcm) > 0:
                    reps = (target_n + len(m_pcm) - 1) // len(m_pcm)
                    m_pcm = np.tile(m_pcm, reps)[:target_n]
                else:
                    m_pcm = m_pcm[:target_n]
                write_wav_auto(wav_tmp, np.stack([m_pcm, m_pcm], axis=1), sample_rate=44100)
            else:
                bed = synthesize_procedural_music_stereo(dur_s + 0.3, mood='upbeat', sample_rate=44100)
                write_wav_auto(wav_tmp, bed, sample_rate=44100)
            try:
                subprocess.run(
                    [
                        'node', render_script,
                        '--skill', 'ad_studio',
                        '--spec', spec_tmp,
                        '--out', os.path.abspath(vid_tmp),
                        '--width', str(W_s),
                        '--height', str(H_s),
                        '--fps', '30',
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
                        '-shortest', '-movflags', '+faststart', out_p,
                    ],
                    check=True,
                )
            finally:
                for tmp_p in (spec_tmp, vid_tmp, wav_tmp):
                    if os.path.exists(tmp_p):
                        os.remove(tmp_p)
            print(f'ad motion ({sz} {W_s}x{H_s}, {dur_s}s) -> {out_p}')
            continue
        if a.commercial:
            if a.out:
                out_p = a.out
            elif a.pack:
                out_p = os.path.join('out', name, '%s-commercial.mp4' % sz)
            else:
                out_p = os.path.join(ad['_dir'], '%s-%s-commercial.mp4' % (name, sz))
            result = render_commercial_ad(
                ad, sz, a.scene_duration, out_p, a.music, a.voice, a.export_project, broadcast_args=a
            )
            print('commercial ad (%s %sx%s) -> %s [%s]' %
                  (sz, SIZES[sz][0], SIZES[sz][1], result.path, result.quality.status))
            continue
        if a.video:
            if a.out:
                out_p = a.out
            elif a.pack:
                out_p = os.path.join('out', name, '%s-video.mp4' % sz)
            else:
                out_p = os.path.join(ad['_dir'], '%s-%s-video.mp4' % (name, sz))
            result = render_video_ad(ad, sz, a.duration, out_p, a.motion, a.music, a.voice, broadcast_args=a)
            print('motion ad (%s %sx%s, %ss, %s) -> %s [%s]' %
                  (sz, SIZES[sz][0], SIZES[sz][1], a.duration, a.motion, result.path, result.quality.status))
            continue
        img = render_poster(ad, sz)
        if a.out and not a.all_sizes:
            out_p = a.out
        elif a.pack:
            out_p = os.path.join('out', name, f'{sz}.png')
        else:
            out_p = os.path.join(ad['_dir'], f'{name}-{sz}.png')
        os.makedirs(os.path.dirname(os.path.abspath(out_p)), exist_ok=True)
        img.save(out_p, quality=95)
        print(f'ad ({sz} {img.size[0]}x{img.size[1]}) -> {out_p}')


if __name__ == '__main__':
    main()
