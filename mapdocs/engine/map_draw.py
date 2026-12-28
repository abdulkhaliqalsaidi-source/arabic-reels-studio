"""Interactive Mercator World Map & Documentary Overlay Renderer (Pillow only)."""
import json
import math
import os
import re
import sys
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
K = 2  # supersampling for crisp overlays, routes, pins, and text
HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, '..', 'fonts')
DATA = os.path.join(HERE, '..', 'data', 'world.geojson')
SAT_DATA = os.path.join(HERE, '..', 'data', 'world_satellite.jpg')
REPO_ROOT = os.path.dirname(os.path.dirname(HERE))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
from allskill_core.arabic import has_arabic, shape_text  # noqa: E402

COL = {
    'white': (242, 244, 248), 'ink': (24, 26, 34), 'gray': (130, 140, 156),
    'gold': (236, 186, 56), 'amber': (194, 124, 18), 'red': (224, 66, 66),
    'green': (58, 174, 110), 'cyan': (54, 214, 212), 'blue': (76, 152, 238),
    'yellow': (248, 214, 86), 'orange': (238, 134, 52),
}
TOK = {'*': 'red', '^': 'gold', '_': 'green', '~': 'cyan'}

THEMES = {
    'dark_geo': {
        'ocean': (8, 19, 34), 'ocean2': (12, 27, 48), 'grid': (18, 38, 64),
        'land': (24, 38, 58), 'border': (48, 72, 102), 'text': (242, 245, 250),
        'muted': (158, 178, 206), 'handle': (112, 132, 160), 'scrim': (6, 12, 22),
        'pill_bg': (11, 18, 30), 'pill_ol': (58, 86, 122), 'card_bg': (9, 16, 28),
        'accent': 'gold', 'light': False,
    },
    'vox': {
        'ocean': (198, 222, 236), 'ocean2': (184, 212, 228), 'grid': (172, 200, 218),
        'land': (242, 235, 222), 'border': (134, 126, 114), 'text': (24, 26, 34),
        'muted': (86, 82, 76), 'handle': (110, 104, 96), 'scrim': (242, 236, 226),
        'pill_bg': (252, 249, 243), 'pill_ol': (176, 168, 154), 'card_bg': (244, 239, 228),
        'accent': 'red', 'light': True,
    },
    'vintage': {
        'ocean': (210, 198, 174), 'ocean2': (198, 184, 158), 'grid': (184, 170, 146),
        'land': (236, 226, 204), 'border': (122, 104, 80), 'text': (42, 32, 22),
        'muted': (102, 84, 64), 'handle': (118, 98, 76), 'scrim': (230, 218, 196),
        'pill_bg': (244, 236, 220), 'pill_ol': (154, 132, 104), 'card_bg': (232, 220, 196),
        'accent': 'amber', 'light': True,
    },
    'satellite': {
        'ocean': (6, 22, 42), 'ocean2': (10, 32, 58), 'grid': (190, 218, 245),
        'land': (34, 52, 44), 'border': (225, 235, 245), 'text': (248, 250, 252),
        'muted': (196, 212, 230), 'handle': (168, 186, 208), 'scrim': (5, 10, 18),
        'pill_bg': (8, 15, 26), 'pill_ol': (92, 132, 174), 'card_bg': (7, 14, 24),
        'accent': 'gold', 'light': False, 'satellite': True,
    },
}

AR_FONT_MAP = {
    'cairo': os.path.join(FONTS, 'Cairo-Black.ttf'),
    'tajawal': os.path.join(FONTS, 'Tajawal-Black.ttf'),
}
AR_FALLBACKS = [
    AR_FONT_MAP['cairo'],
    AR_FONT_MAP['tajawal'],
    r'C:\Windows\Fonts\arialbd.ttf',
    r'C:\Windows\Fonts\tahomabd.ttf',
]
_FC = {}
_SAT_CACHE = {}


def _load_satellite_raster(sat_path=SAT_DATA):
    """Cache-load NASA Blue Marble Equirectangular RGB raster once as uint8 numpy array."""
    if sat_path in _SAT_CACHE:
        return _SAT_CACHE[sat_path]
    if sat_path and os.path.exists(sat_path):
        with Image.open(sat_path) as sim:
            arr = np.asarray(sim.convert('RGB'), dtype=np.uint8)
        _SAT_CACHE[sat_path] = arr
    else:
        _SAT_CACHE[sat_path] = None
    return _SAT_CACHE[sat_path]


def font(name, size, arabic=False, family=None):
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


def mix(a, b, t):
    a, b = rgb(a), rgb(b)
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ------------------------------------------------------------------ Mercator
def lonlat_to_merc(lon, lat):
    lat = max(-82.0, min(82.0, float(lat)))
    mx = (float(lon) + 180.0) / 360.0
    rad = math.radians(lat)
    my = 0.5 - math.log(math.tan(math.pi / 4.0 + rad / 2.0)) / (2.0 * math.pi)
    return mx, my


class WorldMap:
    """Loads Natural Earth GeoJSON once and projects polygons with fast viewport culling."""

    def __init__(self, path=DATA):
        with open(path, encoding='utf8') as fh:
            gj = json.load(fh)
        self.countries = []
        for feat in gj['features']:
            props = feat.get('properties') or {}
            code = (props.get('ADM0_A3') or props.get('ISO_A3') or '').upper()
            name = props.get('NAME') or props.get('ADMIN') or ''
            geom = feat.get('geometry') or {}
            gtype = geom.get('type')
            polys = []
            raw_polys = [geom['coordinates']] if gtype == 'Polygon' else (geom['coordinates'] if gtype == 'MultiPolygon' else [])
            for poly in raw_polys:
                if not poly or not poly[0]:
                    continue
                ring = [lonlat_to_merc(pt[0], pt[1]) for pt in poly[0]]
                if len(ring) < 3:
                    continue
                xs = [p[0] for p in ring]
                ys = [p[1] for p in ring]
                polys.append((ring, (min(xs), min(ys), max(xs), max(ys))))
            if polys:
                self.countries.append({'code': code, 'name': name, 'polys': polys})

    def project(self, mx, my, cx, cy, scale):
        return (W / 2.0 + (mx - cx) * scale, H / 2.0 + (my - cy) * scale)

    def _render_satellite_backdrop(self, cx, cy, scale, sat_arr):
        """Separably warp equirectangular satellite raster into the current Web Mercator viewport."""
        sh, sw, _ = sat_arr.shape
        sx = np.arange(W, dtype=np.float64) + 0.5
        sy = np.arange(H, dtype=np.float64) + 0.5
        mx = cx + (sx - W / 2.0) / scale
        my = np.clip(cy + (sy - H / 2.0) / scale, 1e-6, 1.0 - 1e-6)

        lon_deg = (np.mod(mx, 1.0) * 360.0) - 180.0
        lat_deg = np.degrees(np.arctan(np.sinh(np.pi * (1.0 - 2.0 * my))))

        u_f = ((lon_deg + 180.0) / 360.0) * sw - 0.5
        v_f = np.clip(((90.0 - lat_deg) / 180.0) * sh - 0.5, 0.0, sh - 1.0001)

        ix0 = np.floor(u_f).astype(np.int32) % sw
        ix1 = (ix0 + 1) % sw
        wx = (u_f - np.floor(u_f)).astype(np.float32)[None, :, None]

        iy0 = np.floor(v_f).astype(np.int32)
        iy1 = np.minimum(iy0 + 1, sh - 1)
        wy = (v_f - iy0).astype(np.float32)[:, None, None]

        top = (
            sat_arr[iy0[:, None], ix0[None, :]].astype(np.float32) * (1.0 - wx)
            + sat_arr[iy0[:, None], ix1[None, :]].astype(np.float32) * wx
        )
        bot = (
            sat_arr[iy1[:, None], ix0[None, :]].astype(np.float32) * (1.0 - wx)
            + sat_arr[iy1[:, None], ix1[None, :]].astype(np.float32) * wx
        )
        out = top * (1.0 - wy) + bot * wy

        # Cinematic color grade: gentle contrast + cool shadow depth + rich Earth tone
        out = (out - 118.0) * 1.12 + 118.0
        luma = (0.299 * out[:, :, 0] + 0.587 * out[:, :, 1] + 0.114 * out[:, :, 2])[:, :, None]
        out = luma + (out - luma) * 1.14
        out = np.clip(out * 0.90, 0, 255)
        return Image.fromarray(out.astype(np.uint8), mode='RGB')

    def render_base(self, lon, lat, zoom, theme='dark_geo', highlights=None):
        """Render the Mercator map base + graticule + highlighted countries at 1080x1920."""
        th = THEMES.get(theme, THEMES['dark_geo'])
        highlights = highlights or {}
        cx, cy = lonlat_to_merc(lon, lat)
        scale = W * float(zoom)
        half_mx = (W / 2.0) / scale + 0.01
        half_my = (H / 2.0) / scale + 0.01
        vx0, vx1 = cx - half_mx, cx + half_mx
        vy0, vy1 = cy - half_my, cy + half_my

        yy = np.linspace(-1.0, 1.0, H)[:, None]
        xx = np.linspace(-1.0, 1.0, W)[None, :]
        sat_arr = _load_satellite_raster() if th.get('satellite') else None
        use_sat = sat_arr is not None

        if use_sat:
            img = self._render_satellite_backdrop(cx, cy, scale, sat_arr)
            # Subtle translucent lat/lon graticule grid over satellite imagery
            grid_ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
            gd_lat = ImageDraw.Draw(grid_ov)
            step_deg = 2 if zoom >= 20 else (5 if zoom >= 8 else (10 if zoom >= 3.5 else 20))
            lon_start = int(math.floor((lon - 180.0 / zoom) / step_deg)) * step_deg
            lon_end = int(math.ceil((lon + 180.0 / zoom) / step_deg)) * step_deg
            for lg in range(max(-180, lon_start), min(181, lon_end + 1), step_deg):
                mx, _ = lonlat_to_merc(lg, 0)
                sx = W / 2.0 + (mx - cx) * scale
                if 0 <= sx <= W:
                    gd_lat.line([(sx, 0), (sx, H)], fill=th['grid'] + (34,), width=1)
            for lt in range(-80, 81, step_deg):
                _, my = lonlat_to_merc(0, lt)
                sy = H / 2.0 + (my - cy) * scale
                if 0 <= sy <= H:
                    gd_lat.line([(0, sy), (W, sy)], fill=th['grid'] + (34,), width=1)
            img = Image.alpha_composite(img.convert('RGBA'), grid_ov).convert('RGB')
            d = ImageDraw.Draw(img)
        else:
            # Subtle ocean bathymetry radial gradient so seas feel dimensional
            rad = np.clip(1.0 - (xx * xx * 0.72 + yy * yy * 0.58), 0.0, 1.0)[:, :, None]
            oc1 = np.array(th['ocean'], dtype=np.float32)
            oc2 = np.array(th['ocean2'], dtype=np.float32)
            ocean_arr = oc1 + (oc2 - oc1) * (1.0 - rad)
            if not th['light']:
                ocean_arr += rad * np.array([10.0, 16.0, 26.0], dtype=np.float32)
            img = Image.fromarray(np.clip(ocean_arr, 0, 255).astype(np.uint8), mode='RGB')
            d = ImageDraw.Draw(img)

            # Subtle lat/lon graticule grid
            step_deg = 2 if zoom >= 20 else (5 if zoom >= 8 else (10 if zoom >= 3.5 else 20))
            lon_start = int(math.floor((lon - 180.0 / zoom) / step_deg)) * step_deg
            lon_end = int(math.ceil((lon + 180.0 / zoom) / step_deg)) * step_deg
            for lg in range(max(-180, lon_start), min(181, lon_end + 1), step_deg):
                mx, _ = lonlat_to_merc(lg, 0)
                sx = W / 2.0 + (mx - cx) * scale
                if 0 <= sx <= W:
                    d.line([(sx, 0), (sx, H)], fill=th['grid'], width=1)
            for lt in range(-80, 81, step_deg):
                _, my = lonlat_to_merc(0, lt)
                sy = H / 2.0 + (my - cy) * scale
                if 0 <= sy <= H:
                    d.line([(0, sy), (W, sy)], fill=th['grid'], width=1)

        # Collect visible polygons once for coastal shelf halo + crisp land shading
        base_polys = []
        hl_draw = []
        for c in self.countries:
            hcol = highlights.get(c['code']) or highlights.get(c['name'])
            for ring, (x0, y0, x1, y1) in c['polys']:
                if x1 < vx0 or x0 > vx1 or y1 < vy0 or y0 > vy1:
                    continue
                pts = [(W / 2.0 + (px - cx) * scale, H / 2.0 + (py - cy) * scale) for px, py in ring]
                if hcol:
                    hl_draw.append((pts, hcol))
                else:
                    base_polys.append(pts)

        rng = np.random.default_rng(19 if theme == 'dark_geo' else (29 if theme == 'vox' else (43 if theme == 'vintage' else 59)))

        if use_sat:
            # Crisp semi-transparent vector borders over real satellite imagery (keep terrain intact)
            if base_polys:
                border_ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
                bd = ImageDraw.Draw(border_ov)
                for pts in base_polys:
                    bd.line(pts + [pts[0]], fill=th['border'] + (108,), width=2)
                img = Image.alpha_composite(img.convert('RGBA'), border_ov).convert('RGB')
        else:
            # Coastal bathymetry shadow / elevation halo so continents pop off the water
            if base_polys or hl_draw:
                coast_mask = Image.new('L', (W // 2, H // 2), 0)
                cmd = ImageDraw.Draw(coast_mask)
                for pts in base_polys:
                    cmd.polygon([(px / 2.0, py / 2.0) for px, py in pts], fill=255)
                for pts, _ in hl_draw:
                    cmd.polygon([(px / 2.0, py / 2.0) for px, py in pts], fill=255)
                halo = coast_mask.filter(ImageFilter.GaussianBlur(7 if th['light'] else 9)).resize((W, H), Image.BILINEAR)
                if th['light']:
                    shelf_col = mix(th['ocean'], th['border'], 0.24)
                    shelf = Image.new('RGBA', (W, H), shelf_col + (0,))
                    shelf.putalpha(halo.point(lambda v: int(v * 0.42)))
                    img = Image.alpha_composite(img.convert('RGBA'), shelf).convert('RGB')
                else:
                    # Subtle luminous shoreline rim on dark geopolitical maps
                    glow_col = (44, 96, 148)
                    rim = Image.new('RGB', (W, H), glow_col)
                    rim_mask = halo.point(lambda v: int(v * 0.45))
                    img = Image.composite(ImageChops.add(img, rim), img, rim_mask)
                d = ImageDraw.Draw(img)

            for pts in base_polys:
                d.polygon(pts, fill=th['land'], outline=th['border'])

            # Tactile subtle relief shading texture on landmasses (non-flat editorial paper/geo feel)
            if base_polys:
                land_mask = Image.new('L', (W, H), 0)
                lmd = ImageDraw.Draw(land_mask)
                for pts in base_polys:
                    lmd.polygon(pts, fill=255)
                # Subtle paper/terrain micro-noise inside land only
                noise = rng.normal(0.0, 3.8 if th['light'] else 2.8, (H, W, 1)).astype(np.float32)
                # Broad relief tone variation
                coarse = Image.fromarray(
                    np.clip(128.0 + rng.normal(0.0, 28.0, (H // 24, W // 24)), 0, 255).astype(np.uint8),
                    mode='L',
                ).resize((W, H), Image.BILINEAR)
                relief = ((np.asarray(coarse, dtype=np.float32) - 128.0) * 0.22)[:, :, None]
                arr = np.asarray(img, dtype=np.float32)
                lm = (np.asarray(land_mask, dtype=np.float32) / 255.0)[:, :, None]
                img = Image.fromarray(np.clip(arr + (noise + relief) * lm, 0, 255).astype(np.uint8), mode='RGB')

        if hl_draw:
            if not th['light']:
                glow = Image.new('RGB', (W // 2, H // 2), (0, 0, 0))
                gd = ImageDraw.Draw(glow)
                for pts, hcol in hl_draw:
                    col = rgb(hcol)
                    gpts = [(px / 2.0, py / 2.0) for px, py in pts]
                    gd.polygon(gpts, fill=tuple(int(v * (0.42 if use_sat else 0.50)) for v in col))
                glow = glow.filter(ImageFilter.GaussianBlur(16)).resize((W, H), Image.BILINEAR)
                img = ImageChops.add(img, glow)
            if use_sat:
                # Translucent highlight wash preserves mountains, deserts, and rivers underneath
                hl_ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
                hld = ImageDraw.Draw(hl_ov)
                for pts, hcol in hl_draw:
                    col = rgb(hcol)
                    hld.polygon(pts, fill=col + (84,))
                    hld.line(pts + [pts[0]], fill=mix(col, (255, 255, 255), 0.28) + (240,), width=3)
                img = Image.alpha_composite(img.convert('RGBA'), hl_ov).convert('RGB')
            else:
                d = ImageDraw.Draw(img)
                for pts, hcol in hl_draw:
                    col = rgb(hcol)
                    fill_c = mix(th['land'], col, 0.62 if not th['light'] else 0.48)
                    d.polygon(pts, fill=fill_c)
                    d.line(pts + [pts[0]], fill=mix(col, (255, 255, 255), 0.22), width=3)

        # Subtle vintage / editorial grain + soft vignette across final map plate
        arr = np.asarray(img, dtype=np.float32)
        vig = np.clip(1.0 - (0.20 if th['light'] else (0.34 if use_sat else 0.30)) * np.maximum(0.0, (xx * xx * 0.9 + yy * yy * 0.62) - 0.32), 0.62, 1.0)[:, :, None]
        p_noise = rng.normal(0.0, 2.2 if th['light'] else (1.7 if use_sat else 1.5), (H, W, 1)).astype(np.float32)
        img = Image.fromarray(np.clip(arr * vig + p_noise, 0, 255).astype(np.uint8), mode='RGB')

        # Soft top & bottom gradient scrims for guaranteed title & caption contrast
        sc = th['scrim']
        scrim = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scrim)
        for y in range(0, 440, 4):
            a = int((220 if use_sat else 214) * ((1.0 - y / 440.0) ** 1.45))
            sd.rectangle([0, y, W, y + 4], fill=sc + (a,))
        for y in range(H - 540, H, 4):
            u = (y - (H - 540)) / 540.0
            a = int((232 if use_sat else 228) * (u ** 1.38))
            sd.rectangle([0, y, W, y + 4], fill=sc + (a,))
        img = Image.alpha_composite(img.convert('RGBA'), scrim).convert('RGB')
        return img, cx, cy, scale


# ------------------------------------------------------------------ 2x overlay Pen
class Pen:
    def __init__(self):
        self.img = Image.new('RGBA', (W * K, H * K), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def line(self, pts, col, w, alpha=255):
        if len(pts) < 2:
            return
        c = rgb(col) + (alpha,)
        p = [(x * K, y * K) for x, y in pts]
        self.d.line(p, fill=c, width=max(1, int(w * K)), joint='curve')
        r = w * K / 2.0
        for x, y in (p[0], p[-1]):
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=c)

    def circle(self, x, y, r, fill=None, outline=None, w=0, alpha=255):
        f = rgb(fill) + (alpha,) if fill else None
        o = rgb(outline) + (alpha,) if outline else None
        self.d.ellipse([(x - r) * K, (y - r) * K, (x + r) * K, (y + r) * K],
                       fill=f, outline=o, width=int(w * K))

    def rect(self, box, fill=None, outline=None, w=0, r=0, alpha=255):
        f = rgb(fill) + (alpha,) if fill else None
        o = rgb(outline) + (alpha,) if outline else None
        self.d.rounded_rectangle([v * K for v in box], int(r * K), fill=f, outline=o, width=int(w * K))

    def poly(self, pts, fill=None, outline=None, w=0, alpha=255):
        f = rgb(fill) + (alpha,) if fill else None
        o = rgb(outline) + (alpha,) if outline else None
        self.d.polygon([(x * K, y * K) for x, y in pts], fill=f, outline=o, width=int(w * K))

    def text(self, xy, s, f, col, anchor='mm', alpha=255, shaped=False, stroke_w=0, stroke_fill=None):
        x, y = xy
        if has_arabic(s) and not shaped:
            s = shape_text(s, rtl=True)
        sw = int(stroke_w * K) if stroke_w else 0
        sf = (rgb(stroke_fill) + (alpha,)) if (sw and stroke_fill is not None) else None
        self.d.text((x * K, y * K), s, font=f, fill=rgb(col) + (alpha,), anchor=anchor,
                    stroke_width=sw, stroke_fill=sf)

    def done(self):
        return self.img.reduce(K)


# ------------------------------------------------------------------ map overlays
def draw_route(pen, pts_screen, color, progress=1.0, dashed=False, width=6, t=0.0):
    """Draw an animated glowing route polyline with moving head marker & arrow."""
    if len(pts_screen) < 2 or progress <= 0.01:
        return
    # Compute cumulative pixel distances
    dists = [0.0]
    for a, b in zip(pts_screen, pts_screen[1:]):
        dists.append(dists[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    total = dists[-1]
    if total < 2.0:
        return
    target = total * min(1.0, progress)
    vis = [pts_screen[0]]
    for i in range(1, len(pts_screen)):
        if dists[i] <= target:
            vis.append(pts_screen[i])
        else:
            seg = dists[i] - dists[i - 1]
            u = (target - dists[i - 1]) / max(1e-6, seg)
            a, b = pts_screen[i - 1], pts_screen[i]
            vis.append((a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u))
            break
    if len(vis) < 2:
        return
    # Soft halo under route
    pen.line(vis, color, width + 8, alpha=65)
    if dashed:
        # Sample along vis every 22px for clean dashes
        acc = 0.0
        on = True
        for a, b in zip(vis, vis[1:]):
            seg = math.hypot(b[0] - a[0], b[1] - a[1])
            pos = 0.0
            while pos < seg:
                step = min(seg - pos, 18.0 if on else 14.0)
                u0, u1 = pos / max(1e-6, seg), (pos + step) / max(1e-6, seg)
                if on:
                    pen.line([(a[0] + (b[0] - a[0]) * u0, a[1] + (b[1] - a[1]) * u0),
                              (a[0] + (b[0] - a[0]) * u1, a[1] + (b[1] - a[1]) * u1)], color, width, alpha=245)
                pos += step
                on = not on
    else:
        pen.line(vis, color, width, alpha=245)

    # Moving glowing beacon + arrowhead at current tip
    hx, hy = vis[-1]
    px, py = vis[-2]
    ang = math.atan2(hy - py, hx - px)
    pulse_r = 14 + 5 * math.sin(t * 7.0)
    pen.circle(hx, hy, pulse_r, fill=color, alpha=95)
    tip = (hx + math.cos(ang) * 14, hy + math.sin(ang) * 14)
    left = (hx + math.cos(ang + 2.5) * 14, hy + math.sin(ang + 2.5) * 14)
    right = (hx + math.cos(ang - 2.5) * 14, hy + math.sin(ang - 2.5) * 14)
    pen.poly([tip, left, right], fill='white', outline=color, w=2, alpha=255)


def draw_pin(pen, sx, sy, label, color, t, th, fam=None, offset=(0, -56), pulse=True, alpha=255):
    if not (-80 <= sx <= W + 80 and -80 <= sy <= H + 80):
        return
    if pulse:
        for k in range(2):
            u = (t * 0.85 + k * 0.5) % 1.0
            r = 10 + 42 * u
            pa = int(alpha * (1.0 - u) * 0.85)
            pen.circle(sx, sy, r, outline=color, w=3, alpha=pa)
    pen.circle(sx, sy, 10, fill=color, outline='white', w=3, alpha=alpha)
    if label:
        is_ar = has_arabic(label)
        f = font('bold', (26 if is_ar else 24) * K, arabic=is_ar, family=fam)
        disp = shape_text(label, rtl=True) if is_ar else label
        tw = f.getlength(disp) / K
        lx, ly = sx + offset[0], sy + offset[1]
        pw = tw + 36
        lx = max(pw / 2 + 24, min(W - pw / 2 - 24, lx))
        pen.line([(sx, sy - 10), (lx, ly + 22)], color, 2.5, alpha=int(alpha * 0.85))
        pen.rect([lx - pw / 2, ly - 24, lx + pw / 2, ly + 24],
                 fill=th['pill_bg'], outline=color, w=2.5, r=14, alpha=int(alpha * 0.92))
        pen.text((lx, ly), disp, f, th['text'], alpha=alpha, shaped=is_ar)


def draw_measure(pen, p0, p1, label, color, th, fam=None, alpha=255):
    pen.line([p0, p1], color, 4, alpha=alpha)
    for px, py in (p0, p1):
        pen.circle(px, py, 7, fill='white', outline=color, w=3, alpha=alpha)
    mx, my = (p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0 - 44
    is_ar = has_arabic(label)
    f = font('black', (28 if is_ar else 26) * K, arabic=is_ar, family=fam)
    disp = shape_text(label, rtl=True) if is_ar else label
    pw = f.getlength(disp) / K + 42
    pen.rect([mx - pw / 2, my - 26, mx + pw / 2, my + 26], fill=color, r=16, alpha=alpha)
    fg = (255, 255, 255) if color in ('red', 'blue', 'green') else (14, 16, 22)
    pen.text((mx, my), disp, f, fg, alpha=alpha, shaped=is_ar)


def draw_stat_card(pen, stat, u, th, fam=None, alpha=255):
    """Floating documentary stat card with animated number count-up."""
    if not stat:
        return
    val = float(stat.get('value', 0))
    prefix = stat.get('prefix', '')
    suffix = stat.get('suffix', '')
    decimals = int(stat.get('decimals', 0))
    cur_v = val * u
    if stat.get('no_comma'):
        num_s = f'{cur_v:.{decimals}f}' if decimals else f'{int(round(cur_v))}'
    else:
        num_s = f'{cur_v:,.{decimals}f}' if decimals else f'{int(round(cur_v)):,}'
    big_txt = f'{prefix}{num_s}{suffix}'
    label = stat.get('label', '')
    sub = stat.get('sub', '')
    accent = stat.get('color') or th['accent']

    cy = float(stat.get('y', 1170))
    cw = 520
    ch = 190 if sub else 155
    x0, y0, x1, y1 = W / 2 - cw / 2, cy - ch / 2, W / 2 + cw / 2, cy + ch / 2
    pen.rect([x0, y0, x1, y1], fill=th['pill_bg'], outline=accent, w=3, r=28, alpha=int(alpha * 0.92))
    pen.line([(x0 + 48, y0 + 4), (x1 - 48, y0 + 4)], accent, 4, alpha=alpha)

    f_big = font('black', 62 * K, arabic=has_arabic(big_txt), family=fam)
    pen.text((W / 2, y0 + 56), big_txt, f_big, accent if not th['light'] else rgb(accent), alpha=alpha)
    if label:
        l_ar = has_arabic(label)
        f_l = font('bold', (30 if l_ar else 28) * K, arabic=l_ar, family=fam)
        pen.text((W / 2, y0 + 118), label, f_l, th['text'], alpha=alpha)
    if sub:
        s_ar = has_arabic(sub)
        f_s = font('mono', (22 if s_ar else 20) * K, arabic=s_ar, family=fam)
        pen.text((W / 2, y0 + 158), sub, f_s, th['muted'], alpha=alpha)


def draw_zone(pen, to_scr, zone, progress=1.0, t=0.0, th=None, fam=None):
    """Draw an animated historical expansion zone (radius_km circle OR custom lon/lat polygon)."""
    if not zone or progress <= 0.01:
        return
    col = zone.get('color', 'red')
    fill_a = int(zone.get('fill_alpha', 68) * min(1.0, progress))
    line_a = int(zone.get('line_alpha', 225) * min(1.0, progress))
    pts = zone.get('points')
    if pts and len(pts) >= 3:
        scr = [to_scr(p[0], p[1]) for p in pts]
        cx = sum(p[0] for p in scr) / len(scr)
        cy = sum(p[1] for p in scr) / len(scr)
        s = 0.35 + 0.65 * min(1.0, progress)
        scr = [(cx + (x - cx) * s, cy + (y - cy) * s) for x, y in scr]
    else:
        lon = float(zone.get('lon', 30.0))
        lat = float(zone.get('lat', 40.0))
        r_km = float(zone.get('radius_km', 120.0)) * (0.25 + 0.75 * min(1.0, progress))
        dlat = r_km / 111.0
        dlon = r_km / max(15.0, 111.0 * math.cos(math.radians(lat)))
        scr = []
        for k in range(48):
            ang = 2.0 * math.pi * k / 48.0
            scr.append(to_scr(lon + math.cos(ang) * dlon, lat + math.sin(ang) * dlat))
        cx, cy = to_scr(lon, lat)
    if len(scr) < 3:
        return
    pen.poly(scr, fill=col, alpha=fill_a)
    # Soft glow ring + crisp territorial border
    closed = scr + [scr[0]]
    pen.line(closed, col, 10, alpha=int(fill_a * 0.75))
    pen.line(closed, col, 3.5, alpha=line_a)
    lbl = zone.get('label')
    if lbl and progress > 0.35:
        la = int(255 * min(1.0, (progress - 0.35) / 0.4))
        is_ar = has_arabic(lbl)
        f = font('bold', (24 if is_ar else 22) * K, arabic=is_ar, family=fam)
        off = zone.get('label_offset', (0, 0))
        pen.text((cx + off[0], cy + off[1]), lbl, f, (th['text'] if th else 'white'), alpha=la)


def draw_timeline_year(pen, cur_year, prev_year, u, era='', span=None, th=None, fam=None, alpha=255):
    """Animated documentary historical timeline bar + counting year pill at top of frame."""
    if cur_year is None:
        return
    y0 = int(prev_year) if prev_year is not None else int(cur_year)
    y1 = int(cur_year)
    yr = int(round(y0 + (y1 - y0) * max(0.0, min(1.0, u))))
    suffix = ' م' if (era and has_arabic(era)) or True else ''
    yr_txt = f'{yr}{suffix}'
    accent = th['accent'] if th else 'gold'
    pill_bg = th['pill_bg'] if th else (12, 20, 34)
    txt_col = th['text'] if th else 'white'
    muted = th['muted'] if th else (160, 175, 195)
    is_light = th['light'] if th else False

    ty = 82
    w_box = 420 if era else 230
    h_box = 62
    x0, x1 = W / 2 - w_box / 2, W / 2 + w_box / 2
    pen.rect([x0, ty - h_box / 2, x1, ty + h_box / 2],
             fill=pill_bg, outline=accent, w=2.5, r=31, alpha=int(alpha * 0.93))

    f_yr = font('black', 32 * K, arabic=has_arabic(yr_txt), family=fam)
    if era:
        f_era = font('bold', 22 * K, arabic=has_arabic(era), family=fam)
        pen.text((x0 + 96, ty - 2), yr_txt, f_yr, accent if not is_light else (164, 58, 32), alpha=alpha)
        pen.line([(x0 + 184, ty - 16), (x0 + 184, ty + 16)], muted, 2, alpha=int(alpha * 0.55))
        pen.text((x0 + 298, ty - 2), era, f_era, txt_col, alpha=alpha)
    else:
        pen.text((W / 2, ty - 2), yr_txt, f_yr, accent if not is_light else (164, 58, 32), alpha=alpha)

    # Slim historical progress track along bottom of pill when timeline_range=[start, end] is provided
    if span and len(span) == 2 and span[1] > span[0]:
        prog = max(0.02, min(1.0, (yr - span[0]) / float(span[1] - span[0])))
        tx0, tx1 = x0 + 36, x1 - 36
        bar_y = ty + h_box / 2 - 4
        pen.line([(tx0, bar_y), (tx1, bar_y)], th['grid'] if th else (60, 70, 90), 4, alpha=int(alpha * 0.5))
        pen.line([(tx0, bar_y), (tx0 + (tx1 - tx0) * prog, bar_y)], accent, 4, alpha=alpha)


def sparkle(pen, x, y, u):
    a = int(255 * (1 - u))
    for k in range(6):
        ang = k * math.pi / 3
        r0, r1 = 8 + 26 * u, 15 + 42 * u
        pen.line([(x + math.cos(ang) * r0, y + math.sin(ang) * r0),
                  (x + math.cos(ang) * r1, y + math.sin(ang) * r1)], 'yellow', 4, a)
