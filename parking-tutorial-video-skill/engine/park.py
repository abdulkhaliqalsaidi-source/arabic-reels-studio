"""Top-down parking world: car sprites, scenes and a path planner (pure Pillow + math).

World = the 1080x1920 frame. Angles in degrees, 0 = facing right (east), 90 = facing down (south).
The car follows a simple bicycle model around its REAR AXLE, like a real car:
    heading += distance / WHEELBASE * tan(steer)
so every path the planner makes is one a real car can drive.
"""
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1920
CAR_L, CAR_W = 236, 108          # car length / width (px)
WHEELBASE = 150
REAR_TO_AXLE = 52                # rear bumper -> rear axle
AXLE_TO_CENTER = CAR_L / 2 - REAR_TO_AXLE
MAX_STEER = 35.0
R_MIN = WHEELBASE / math.tan(math.radians(MAX_STEER))   # tightest turn radius of the rear axle

PALETTE = {
    'grass': '#536b24', 'grass2': '#4a6020', 'asphalt': '#2f3239', 'asphalt2': '#282b31',
    'line': '#eff2f5', 'curb': '#c5c9d2', 'walk': '#9fa4ae', 'yellow': '#f4c430',
}


def rgb(c):
    c = c.lstrip('#')
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def shade(c, k):
    r, g, b = rgb(c) if isinstance(c, str) else c
    return tuple(max(0, min(255, int(v * k))) for v in (r, g, b))


# ------------------------------------------------------------------ car sprite

_sprites = {}


def _textured_rect(base_rgb, w, h, sigma=7.0, seed=7, stripes=0, stripe_delta=0):
    rng = np.random.default_rng(seed)
    arr = np.empty((h, w, 3), dtype=np.float32)
    arr[:, :, 0] = base_rgb[0]
    arr[:, :, 1] = base_rgb[1]
    arr[:, :, 2] = base_rgb[2]
    if stripes > 0 and stripe_delta != 0:
        yy = np.arange(h)[:, None]
        mask = ((yy // stripes) % 2 == 0).astype(np.float32)
        arr += mask[:, :, None] * stripe_delta
    grain = rng.normal(0.0, sigma, (h, w, 1)).astype(np.float32)
    # Coarser subtle blotches so asphalt/grass look organic, not digital static
    coarse_h, coarse_w = max(2, h // 12), max(2, w // 12)
    blotch = Image.fromarray(
        np.clip(128.0 + rng.normal(0.0, 22.0, (coarse_h, coarse_w)), 0, 255).astype(np.uint8),
        mode='L',
    ).resize((w, h), Image.BILINEAR)
    b_arr = (np.asarray(blotch, dtype=np.float32) - 128.0)[:, :, None] * 0.28
    arr = np.clip(arr + grain + b_arr, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode='RGB').convert('RGBA')


def _draw_tree(canvas, cx, cy, r=58, seed=1):
    rng = np.random.default_rng(seed)
    pad = int(r * 1.9)
    size = pad * 2
    layer = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    sh = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.ellipse([pad - r + 14, pad - r + 18, pad + r + 16, pad + r + 20], fill=(0, 0, 0, 105))
    layer.alpha_composite(sh.filter(ImageFilter.GaussianBlur(12)))
    d = ImageDraw.Draw(layer)
    # Outer dark foliage cluster
    greens = [(36, 72, 30), (48, 92, 36), (62, 114, 44), (84, 138, 56)]
    for k in range(11):
        ang = k * (2 * math.pi / 11) + float(rng.uniform(-0.2, 0.2))
        dist = r * float(rng.uniform(0.28, 0.56))
        lr = r * float(rng.uniform(0.36, 0.52))
        lx, ly = pad + math.cos(ang) * dist, pad + math.sin(ang) * dist
        col = greens[min(2, int(rng.integers(0, 3)))]
        d.ellipse([lx - lr, ly - lr, lx + lr, ly + lr], fill=col + (255,))
    # Sunlit top-left highlights
    for k in range(6):
        ang = float(rng.uniform(math.pi * 0.85, math.pi * 1.7))
        dist = r * float(rng.uniform(0.12, 0.42))
        lr = r * float(rng.uniform(0.22, 0.36))
        lx, ly = pad + math.cos(ang) * dist, pad + math.sin(ang) * dist
        d.ellipse([lx - lr, ly - lr, lx + lr, ly + lr], fill=(96, 152, 62, 235))
    # Tiny warm sunlit crown speck
    d.ellipse([pad - r * 0.38, pad - r * 0.36, pad - r * 0.08, pad - r * 0.06], fill=(134, 184, 82, 190))
    canvas.alpha_composite(layer, (int(cx - pad), int(cy - pad)))


def _apply_ambient_vignette(im, strength=0.32):
    arr = np.asarray(im.convert('RGB'), dtype=np.float32)
    h, w, _ = arr.shape
    yy = np.linspace(-1.0, 1.0, h)[:, None]
    xx = np.linspace(-1.0, 1.0, w)[None, :]
    r2 = xx * xx * 0.9 + yy * yy * 0.65
    vig = np.clip(1.0 - strength * np.maximum(0.0, r2 - 0.35), 0.58, 1.0)[:, :, None]
    # Subtle warm top-left sunlight lift
    sun = np.clip(1.0 - np.hypot(xx + 0.55, yy + 0.65) * 0.72, 0.0, 1.0)[:, :, None] * 14.0
    out = np.clip(arr * vig + sun, 0, 255).astype(np.uint8)
    return Image.fromarray(out, mode='RGB').convert('RGBA')


def car_sprite(color, steer=0.0, lights=None, ss=3):
    """Sculpted top-down car pointing UP, drawn at ss x then shrunk. lights: None | 'reverse' | 'brake' | 'turn_left' | 'turn_right'."""
    key = (color, round(steer / 5) * 5, lights)
    if key in _sprites:
        return _sprites[key]
    pad = 44
    w, h = (CAR_W + pad * 2) * ss, (CAR_L + pad * 2) * ss
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = ss
    x0, y0, x1, y1 = pad * s, pad * s, (pad + CAR_W) * s, (pad + CAR_L) * s
    cx = (x0 + x1) / 2
    # Directional soft sun shadow (bottom-right offset) + tighter contact shadow
    sh = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle([x0 + 8 * s, y0 + 13 * s, x1 + 10 * s, y1 + 15 * s], 32 * s, fill=(0, 0, 0, 105))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(11 * s)))
    sh2 = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(sh2).rounded_rectangle([x0 + 2 * s, y0 + 4 * s, x1 + 3 * s, y1 + 6 * s], 30 * s, fill=(0, 0, 0, 130))
    im.alpha_composite(sh2.filter(ImageFilter.GaussianBlur(4 * s)))

    # Headlight beam glow onto asphalt ahead (soft warm cones)
    if lights in ('reverse', 'brake') or True:
        beam = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(beam)
        for side in (-1, 1):
            hx = cx + side * (CAR_W / 2 - 22) * s
            bd.polygon([(hx - 10 * s, y0 + 4 * s), (hx + 10 * s, y0 + 4 * s),
                        (hx + 24 * s, y0 - 38 * s), (hx - 24 * s, y0 - 38 * s)],
                       fill=(255, 244, 200, 42))
        im.alpha_composite(beam.filter(ImageFilter.GaussianBlur(6 * s)))

    # Wheels (front turn with steering)
    ww, wl = 17 * s, 42 * s
    fy, ry = y0 + 52 * s, y1 - REAR_TO_AXLE * s

    def wheel(cx_, cy_, ang):
        wim = Image.new('RGBA', (int(ww * 3), int(wl * 1.6)), (0, 0, 0, 0))
        wd = ImageDraw.Draw(wim)
        wd.rounded_rectangle([ww, wl * 0.3, ww * 2, wl * 1.3], 5 * s, fill=(18, 19, 23, 255))
        wd.line([(ww + 4 * s, wl * 0.55), (ww * 2 - 4 * s, wl * 0.55)], fill=(45, 48, 56, 255), width=max(1, s))
        wd.line([(ww + 4 * s, wl * 1.05), (ww * 2 - 4 * s, wl * 1.05)], fill=(45, 48, 56, 255), width=max(1, s))
        wim = wim.rotate(-ang, resample=Image.BICUBIC, expand=True)
        im.alpha_composite(wim, (int(cx_ - wim.width / 2), int(cy_ - wim.height / 2)))

    for side in (-1, 1):
        wheel(cx + side * (CAR_W / 2 - 3) * s, fy, steer)
        wheel(cx + side * (CAR_W / 2 - 3) * s, ry, 0)

    # Sculpted metallic body with subtle left-to-right cylindrical gradient
    col = rgb(color)
    body_mask = Image.new('L', (w, h), 0)
    ImageDraw.Draw(body_mask).rounded_rectangle([x0, y0, x1, y1], 34 * s, fill=255)
    body_grad = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    bgd = ImageDraw.Draw(body_grad)
    bw_px = max(1, int(x1 - x0))
    for i in range(0, bw_px, max(1, s)):
        u = i / bw_px
        # Bright metallic sheen slightly off-center (top-left sunlight)
        lit = 0.80 + 0.30 * math.sin(max(0.0, min(1.0, (u + 0.08))) * math.pi)
        c_step = shade(col, lit) + (255,)
        bgd.rectangle([x0 + i, y0, x0 + i + s + 1, y1], fill=c_step)
    im.paste(body_grad, (0, 0), body_mask)
    d = ImageDraw.Draw(im)
    # Dark outer bumper rim + crisp inner bevel highlight
    d.rounded_rectangle([x0, y0, x1, y1], 34 * s, outline=shade(col, 0.56) + (255,), width=max(2, 2 * s))
    d.rounded_rectangle([x0 + 4 * s, y0 + 3 * s, x1 - 4 * s, y1 - 3 * s], 31 * s,
                        outline=shade(col, 1.18) + (115,), width=max(1, int(1.5 * s)))
    # Front bumper grille seam & rear trunk seam
    d.line([(x0 + 22 * s, y0 + 8 * s), (x1 - 22 * s, y0 + 8 * s)], fill=shade(col, 0.45) + (170,), width=max(1, int(2 * s)))
    d.line([(x0 + 20 * s, y1 - 26 * s), (x1 - 20 * s, y1 - 26 * s)], fill=shade(col, 0.62) + (150,), width=max(1, int(1.5 * s)))
    # Hood power creases + subtle highlight ridge
    d.polygon([(cx - 34 * s, y0 + 18 * s), (cx + 34 * s, y0 + 18 * s),
               (cx + 28 * s, y0 + 74 * s), (cx - 28 * s, y0 + 74 * s)], fill=shade(col, 1.07) + (180,))
    d.line([(cx - 28 * s, y0 + 20 * s), (cx - 24 * s, y0 + 76 * s)], fill=shade(col, 1.24) + (140,), width=max(1, int(2 * s)))
    d.line([(cx + 28 * s, y0 + 20 * s), (cx + 24 * s, y0 + 76 * s)], fill=shade(col, 0.72) + (120,), width=max(1, int(2 * s)))

    # Windshield, roof, sunroof, rear window, and side glass with sky reflection glint
    glass_dark = (22, 28, 38, 255)
    glass_glint = (118, 152, 186, 130)
    ws = [(x0 + 13 * s, y0 + 82 * s), (x1 - 13 * s, y0 + 82 * s), (x1 - 22 * s, y0 + 120 * s), (x0 + 22 * s, y0 + 120 * s)]
    d.polygon(ws, fill=glass_dark)
    d.polygon([(x0 + 24 * s, y0 + 86 * s), (x0 + 48 * s, y0 + 86 * s),
               (x0 + 36 * s, y0 + 116 * s), (x0 + 24 * s, y0 + 116 * s)], fill=glass_glint)
    d.line([ws[0], ws[1]], fill=(90, 110, 130, 160), width=max(1, s))
    # Sculpted roof + sleek subtle dark glass sunroof
    d.rounded_rectangle([x0 + 19 * s, y0 + 118 * s, x1 - 19 * s, y1 - 60 * s], 11 * s,
                        fill=shade(col, 0.96) + (255,), outline=shade(col, 0.72) + (180,), width=max(1, s))
    d.rounded_rectangle([x0 + 27 * s, y0 + 128 * s, x1 - 27 * s, y0 + 154 * s], 5 * s,
                        fill=(26, 32, 42, 225), outline=(90, 108, 128, 120), width=max(1, s))
    d.line([(x0 + 31 * s, y0 + 134 * s), (x0 + 52 * s, y0 + 134 * s)], fill=(150, 180, 210, 95), width=max(1, 2 * s))
    # Rear glass
    rw = [(x0 + 22 * s, y1 - 60 * s), (x1 - 22 * s, y1 - 60 * s), (x1 - 15 * s, y1 - 36 * s), (x0 + 15 * s, y1 - 36 * s)]
    d.polygon(rw, fill=glass_dark)
    d.polygon([(x0 + 26 * s, y1 - 56 * s), (x0 + 44 * s, y1 - 56 * s),
               (x0 + 36 * s, y1 - 40 * s), (x0 + 22 * s, y1 - 40 * s)], fill=(104, 132, 160, 105))
    # Side windows, door handles & sculpted side mirrors
    for side in (-1, 1):
        xa = cx + side * (CAR_W / 2 - 7) * s
        xb = cx + side * (CAR_W / 2 - 17) * s
        d.polygon([(xa, y0 + 96 * s), (xb, y0 + 122 * s), (xb, y1 - 64 * s), (xa, y1 - 46 * s)], fill=glass_dark)
        # B-pillar divider
        my = y0 + 146 * s
        d.line([(xa, my), (xb, my)], fill=shade(col, 0.72) + (255,), width=max(1, 3 * s))
        # Door handle specks
        hx_d = cx + side * (CAR_W / 2 - 6) * s
        d.rounded_rectangle([hx_d - 2 * s, y0 + 136 * s, hx_d + 2 * s, y0 + 146 * s], 2 * s, fill=shade(col, 0.55) + (220,))
        d.rounded_rectangle([hx_d - 2 * s, y1 - 80 * s, hx_d + 2 * s, y1 - 70 * s], 2 * s, fill=shade(col, 0.55) + (220,))
        # Aerodynamic side mirrors with cap highlight
        mx = cx + side * (CAR_W / 2 + 6) * s
        d.rounded_rectangle([mx - 9 * s, y0 + 82 * s, mx + 9 * s, y0 + 96 * s], 5 * s,
                            fill=shade(col, 0.78) + (255,), outline=shade(col, 0.45) + (220,), width=max(1, s))

    # Crisp headlights, taillights, reverse & optional turn signals
    for side in (-1, 1):
        hx = cx + side * (CAR_W / 2 - 22) * s
        d.rounded_rectangle([hx - 15 * s, y0 + 2 * s, hx + 15 * s, y0 + 11 * s], 4 * s, fill=(255, 250, 224, 255))
        tail = (255, 48, 52, 255) if lights == 'brake' else (182, 26, 36, 255)
        d.rounded_rectangle([hx - 16 * s, y1 - 11 * s, hx + 16 * s, y1 - 3 * s], 4 * s, fill=tail)
        if lights == 'reverse':
            d.rounded_rectangle([hx - 6 * s, y1 - 11 * s, hx + 6 * s, y1 - 3 * s], 3 * s, fill=(255, 255, 255, 255))
        if (lights == 'turn_left' and side == -1) or (lights == 'turn_right' and side == 1):
            d.rounded_rectangle([hx - 16 * s, y0 + 3 * s, hx - 4 * s if side == -1 else hx + 16 * s, y0 + 11 * s],
                                3 * s, fill=(255, 180, 20, 255))
            d.rounded_rectangle([hx - 16 * s, y1 - 11 * s, hx - 4 * s if side == -1 else hx + 16 * s, y1 - 3 * s],
                                3 * s, fill=(255, 180, 20, 255))
    if lights in ('reverse', 'brake'):
        glow = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        gc = (255, 255, 255, 115) if lights == 'reverse' else (255, 40, 44, 135)
        ImageDraw.Draw(glow).ellipse([x0 - 8 * s, y1 - 12 * s, x1 + 8 * s, y1 + 32 * s], fill=gc)
        glow = glow.filter(ImageFilter.GaussianBlur(11 * s))
        glow.alpha_composite(im)
        im = glow
    out = im.resize((w // s, h // s), Image.LANCZOS)
    _sprites[key] = out
    return out


def paste_car(canvas, color, center, heading, steer=0.0, lights=None, scale=1.0):
    spr = car_sprite(color, steer, lights)
    if scale != 1.0:
        spr = spr.resize((int(spr.width * scale), int(spr.height * scale)), Image.LANCZOS)
    rot = spr.rotate(-(heading + 90), resample=Image.BICUBIC, expand=True)
    canvas.alpha_composite(rot, (int(round(center[0] - rot.width / 2)), int(round(center[1] - rot.height / 2))))


# ------------------------------------------------------------------ kinematics

def car_center(axle, heading):
    a = math.radians(heading)
    return axle[0] + math.cos(a) * AXLE_TO_CENTER, axle[1] + math.sin(a) * AXLE_TO_CENTER


def body_point(axle, heading, fwd, side):
    """A point on the car: fwd px ahead of the rear axle, side px to the right."""
    a = math.radians(heading)
    return (axle[0] + math.cos(a) * fwd - math.sin(a) * side, axle[1] + math.sin(a) * fwd + math.cos(a) * side)


def mirror_point(axle, heading, side):
    return body_point(axle, heading, CAR_L - REAR_TO_AXLE - 90, side * (CAR_W / 2 + 6))


def advance(axle, heading, ds, steer):
    """Move the rear axle ds px (negative = reverse) with a fixed steering angle (exact arc)."""
    k = math.tan(math.radians(steer)) / WHEELBASE
    a = math.radians(heading)
    if abs(k) < 1e-9:
        return (axle[0] + math.cos(a) * ds, axle[1] + math.sin(a) * ds), heading
    a2 = a + k * ds
    x = axle[0] + (math.sin(a2) - math.sin(a)) / k
    y = axle[1] - (math.cos(a2) - math.cos(a)) / k
    return (x, y), math.degrees(a2)


# ------------------------------------------------------------------ scenes + plans

def lot_layout(bay_w=158, n=7):
    top0, open_y = 430, 760           # top row bays: y 430..760, open to the aisle below
    aisle1 = 1330                     # bottom row starts here
    off = (W - bay_w * n) / 2
    bays = [off + bay_w * (i + 0.5) for i in range(n)]
    return {'bay_w': bay_w, 'top0': top0, 'open': open_y, 'aisle1': aisle1, 'bot1': aisle1 + 330,
            'bays': bays, 'off': off, 'n': n}


def plan_bay(method, slot, error=0.0):
    """Path into top-row bay `slot` (0 = left). method: forward_bay | reverse_bay.
    error > 0 turns that many px too early (used for the 'wrong way' demo)."""
    L = lot_layout()
    sx = L['bays'][slot]
    bay_cy = (L['top0'] + L['open']) / 2
    R = R_MIN
    ya = L['open'] + 40 + R
    start = (-CAR_L, ya)
    segs = []
    if method == 'forward_bay':
        stop_x = sx - R - error
        segs.append(dict(kind='approach', ds=stop_x - start[0], steer=0, gear='D'))
        segs.append(dict(kind='turn', ds=R * math.pi / 2, steer=-MAX_STEER, gear='D', side=-1))
        final_axle_y = bay_cy + AXLE_TO_CENTER
        segs.append(dict(kind='straighten', ds=(L['open'] + 40) - final_axle_y, steer=0, gear='D'))
        end_heading = -90
    else:
        stop_x = sx + R + error
        segs.append(dict(kind='approach', ds=stop_x - start[0], steer=0, gear='D'))
        segs.append(dict(kind='turn', ds=-R * math.pi / 2, steer=-MAX_STEER, gear='R', side=-1))
        final_axle_y = bay_cy - AXLE_TO_CENTER
        segs.append(dict(kind='straighten', ds=-((L['open'] + 40) - final_axle_y), steer=0, gear='R'))
        end_heading = 90
    return dict(scene='lot', layout=L, start=start, heading=0, segs=segs, slot=slot, end_heading=end_heading,
                target=(sx, bay_cy))


def street_layout():
    return {'walk0': 470, 'curb': 640, 'lane_mid': 730, 'travel_mid': 940, 'center': 1075, 'opp_mid': 1200,
            'opp_park': 1400, 'road1': 1490, 'walk1': 1660}


def plan_parallel(error=0.0, target_x=600):
    """Reverse parallel parking into the gap at the curb (on the driver's left when heading east)."""
    S = street_layout()
    R = R_MIN
    yt = S['travel_mid']
    yp = S['lane_mid']
    d = yt - yp                                   # sideways shift needed
    alpha = math.acos(1 - d / (2 * R))            # how far to turn each way
    back = 2 * R * math.sin(alpha)
    final_axle_x = target_x - AXLE_TO_CENTER
    stop_x = final_axle_x + back + error
    start = (-CAR_L, yt)
    segs = [
        dict(kind='approach', ds=stop_x - start[0], steer=0, gear='D'),
        dict(kind='turn', ds=-R * alpha, steer=-MAX_STEER, gear='R', side=-1),
        dict(kind='counter', ds=-R * alpha, steer=MAX_STEER, gear='R', side=1),
    ]
    # parked cars: front car's rear bumper lines up with ours at the stop point (the reference people use)
    our_rear_at_stop = stop_x - error - REAR_TO_AXLE
    front_center_x = our_rear_at_stop + CAR_L / 2
    back_center_x = target_x - CAR_L - 70
    return dict(scene='street', layout=S, start=start, heading=0, segs=segs, end_heading=0,
                target=(target_x, yp), front_car=front_center_x, back_car=back_center_x, alpha=math.degrees(alpha))


def sample_path(plan, step=4.0):
    """Expand a plan into poses: list of (seg_index, axle, heading, steer, gear) every `step` px."""
    axle, hd = plan['start'], plan['heading']
    poses = []
    for i, sg in enumerate(plan['segs']):
        n = max(1, int(abs(sg['ds']) / step))
        for k in range(n + 1):
            a, h = advance(axle, hd, sg['ds'] * k / n, sg['steer'])
            poses.append((i, a, h))
        axle, hd = advance(axle, hd, sg['ds'], sg['steer'])
    return poses


# ------------------------------------------------------------------ backgrounds

def dashed(d, p0, p1, color, width, dash=26, gap=20):
    x0, y0 = p0
    x1, y1 = p1
    L = math.hypot(x1 - x0, y1 - y0)
    if not L:
        return
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    t = 0
    while t < L:
        t2 = min(L, t + dash)
        d.line([(x0 + ux * t, y0 + uy * t), (x0 + ux * t2, y0 + uy * t2)], fill=color, width=width)
        t += dash + gap


def draw_lot(plan, parked_colors, empty_extra=()):
    L = plan['layout']
    im = _textured_rect(rgb(PALETTE['grass']), W, H, sigma=6.5, seed=11, stripes=48, stripe_delta=-8)
    asph_y0, asph_y1 = int(L['top0'] - 24), int(L['bot1'] + 24)
    asph = _textured_rect(rgb(PALETTE['asphalt']), W, asph_y1 - asph_y0, sigma=8.5, seed=23)
    # Subtle lane tire wear marks along the aisle
    ad = ImageDraw.Draw(asph, 'RGBA')
    mid_y = int((L['open'] + L['aisle1']) / 2) - asph_y0
    for dy in (-95, -42, 42, 95):
        ad.rectangle([0, mid_y + dy - 12, W, mid_y + dy + 12], fill=(20, 22, 26, 38))
    im.paste(asph, (0, asph_y0))

    ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    # Concrete curbs + cast shadow around lot edges
    for cy in (asph_y0 - 16, asph_y1):
        od.rectangle([0, cy + 4, W, cy + 20], fill=(0, 0, 0, 75))
        od.rectangle([0, cy, W, cy + 16], fill=rgb(PALETTE['curb']) + (255,))
        od.line([(0, cy + 2), (W, cy + 2)], fill=(235, 238, 244, 180), width=2)
    # Crisp painted parking bay lines + directional arrows
    for (y0, y1) in ((L['top0'], L['open']), (L['aisle1'], L['bot1'])):
        for i in range(L['n'] + 1):
            x = int(L['off'] + L['bay_w'] * i)
            od.line([(x, y0), (x, y1)], fill=rgb(PALETTE['line']) + (232,), width=5)
        yb = y0 if y0 == L['top0'] else y1
        od.line([(L['off'], yb), (W - L['off'], yb)], fill=rgb(PALETTE['line']) + (238,), width=6)
        # Concrete wheel stop blocks inside every bay + crisp stenciled bay numbers
        try:
            from allskill_core.fonts import default_latin_font_path, load_truetype_font
            bay_font = load_truetype_font(default_latin_font_path(bold_only=True), 22)
        except Exception:
            bay_font = None
        stop_y = (y0 + 30) if y0 == L['top0'] else (y1 - 30)
        for bi, bx in enumerate(L['bays']):
            od.rounded_rectangle([bx - 42, stop_y - 7, bx + 42, stop_y + 7], 4, fill=(198, 200, 192, 220))
            lbl_y = (y1 - 26) if y0 == L['top0'] else (y0 + 26)
            num_txt = f"P{bi + 1}" if y0 == L['top0'] else f"B{bi + 1}"
            od.text((bx, lbl_y), num_txt, font=bay_font, fill=(235, 240, 246, 145), anchor='mm')
    mid_aisle = (L['open'] + L['aisle1']) / 2
    dashed(od, (40, mid_aisle), (W - 40, mid_aisle), rgb(PALETTE['yellow']) + (235,), 5, 44, 34)
    # Painted lane guide arrows
    for ax in (210, 860):
        ay = mid_aisle + 105
        od.polygon([(ax + 34, ay), (ax + 4, ay - 20), (ax + 4, ay - 8),
                    (ax - 34, ay - 8), (ax - 34, ay + 8), (ax + 4, ay + 8), (ax + 4, ay + 20)],
                   fill=(235, 238, 242, 85))
    im.alpha_composite(ov)

    # Lush trees framing top/bottom grass verges
    for i, tx in enumerate((110, 320, 760, 975)):
        _draw_tree(im, tx, 1795 if i % 2 == 0 else 1815, r=56 + (i % 2) * 10, seed=40 + i)
    k = 0
    for row, (y0, y1) in (('top', (L['top0'], L['open'])), ('bot', (L['aisle1'], L['bot1']))):
        for i, bx in enumerate(L['bays']):
            if row == 'top' and (i == plan.get('slot') or i in empty_extra):
                continue
            col = parked_colors[k % len(parked_colors)]
            k += 1
            heading = 90 if (i + (row == 'bot')) % 2 else -90
            paste_car(im, col, (bx, (y0 + y1) / 2), heading)
    return _apply_ambient_vignette(im, strength=0.28)


def draw_street(plan, parked_colors):
    S = plan['layout']
    im = _textured_rect(rgb(PALETTE['grass']), W, H, sigma=6.5, seed=13, stripes=48, stripe_delta=-8)
    # Textured concrete sidewalks with paving slab seams
    for (a, b) in ((S['walk0'], S['curb']), (S['road1'], S['walk1'])):
        walk = _textured_rect(rgb(PALETTE['walk']), W, b - a, sigma=5.5, seed=31 + a)
        wd = ImageDraw.Draw(walk, 'RGBA')
        for x in range(0, W, 90):
            wd.line([(x, 0), (x, b - a)], fill=shade(PALETTE['walk'], 0.78) + (165,), width=2)
        im.paste(walk, (0, a))
    # Textured asphalt roadway + subtle wheel tracks
    road = _textured_rect(rgb(PALETTE['asphalt']), W, S['road1'] - S['curb'], sigma=8.5, seed=29)
    rd = ImageDraw.Draw(road, 'RGBA')
    for wy in (S['travel_mid'] - 32, S['travel_mid'] + 32, S['opp_mid'] - 32, S['opp_mid'] + 32):
        ry = int(wy - S['curb'])
        rd.rectangle([0, ry - 10, W, ry + 10], fill=(18, 20, 24, 38))
    im.paste(road, (0, S['curb']))

    ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    # Beveled curbs + shadow onto asphalt
    od.rectangle([0, S['curb'] - 10, W, S['curb']], fill=rgb(PALETTE['curb']) + (255,))
    od.rectangle([0, S['curb'], W, S['curb'] + 10], fill=(0, 0, 0, 82))
    od.rectangle([0, S['road1'], W, S['road1'] + 10], fill=rgb(PALETTE['curb']) + (255,))
    od.rectangle([0, S['road1'] - 6, W, S['road1']], fill=(0, 0, 0, 55))
    for y in (S['lane_mid'] + 90, S['opp_park'] - 90):
        od.line([(0, y), (W, y)], fill=rgb(PALETTE['line']) + (228,), width=4)
    dashed(od, (0, S['center']), (W, S['center']), rgb(PALETTE['yellow']) + (238,), 5, 50, 36)
    im.alpha_composite(ov)

    for i, tx in enumerate((95, 360, 720, 990)):
        _draw_tree(im, tx, 1785 + (i % 2) * 18, r=54 + (i % 2) * 9, seed=70 + i)
    for i, (x, y, h) in enumerate(street_parked(plan)):
        paste_car(im, parked_colors[i % len(parked_colors)], (x, y), h)
    paste_car(im, parked_colors[-1], (W - 90, S['opp_mid']), 180)
    return _apply_ambient_vignette(im, strength=0.28)


def street_parked(plan):
    S = plan['layout']
    cars = [(plan['front_car'], S['lane_mid'], 0), (plan['back_car'], S['lane_mid'], 0),
            (plan['back_car'] - CAR_L - 80, S['lane_mid'], 0), (plan['front_car'] + CAR_L + 70, S['lane_mid'], 0)]
    for k, x in enumerate((140, 420, 740, 1010)):
        cars.append((x, S['opp_park'], 180))
    return cars


def obstacles(plan):
    """Axis-aligned boxes the moving car must not touch (parked cars, curb)."""
    boxes = []
    if plan['scene'] == 'lot':
        L = plan['layout']
        for row, (y0, y1) in (('top', (L['top0'], L['open'])), ('bot', (L['aisle1'], L['bot1']))):
            cy = (y0 + y1) / 2
            for i, bx in enumerate(L['bays']):
                if row == 'top' and i == plan.get('slot'):
                    continue
                boxes.append((bx - CAR_W / 2, cy - CAR_L / 2, bx + CAR_W / 2, cy + CAR_L / 2))
    else:
        for (x, y, h) in street_parked(plan):
            boxes.append((x - CAR_L / 2, y - CAR_W / 2, x + CAR_L / 2, y + CAR_W / 2))
        boxes.append((-2000, -2000, 4000, plan['layout']['curb']))
    return boxes


def hits(axle, heading, boxes):
    """True if the car body at this pose overlaps any box (outline sampled every ~20 px)."""
    pts = []
    for fx in (-REAR_TO_AXLE, CAR_L - REAR_TO_AXLE):
        for k in range(7):
            pts.append(body_point(axle, heading, fx, -CAR_W / 2 + CAR_W * k / 6))
    for k in range(1, 12):
        fwd = -REAR_TO_AXLE + CAR_L * k / 12
        pts += [body_point(axle, heading, fwd, -CAR_W / 2), body_point(axle, heading, fwd, CAR_W / 2)]
    for (x0, y0, x1, y1) in boxes:
        for (x, y) in pts:
            if x0 + 4 < x < x1 - 4 and y0 + 4 < y < y1 - 4:
                return True
    return False


# ------------------------------------------------------------------ HUD pieces

def steering_wheel(size=190, ss=3):
    s = size * ss
    im = Image.new('RGBA', (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c, r = s / 2, s / 2 - 6 * ss
    d.ellipse([c - r, c - r, c + r, c + r], outline=(25, 26, 30), width=int(22 * ss))
    d.ellipse([c - r + 4 * ss, c - r + 4 * ss, c + r - 4 * ss, c + r - 4 * ss], outline=(70, 72, 80), width=int(6 * ss))
    hub = 34 * ss
    d.ellipse([c - hub, c - hub * 0.8, c + hub, c + hub * 0.9], fill=(30, 31, 36))
    for ang in (180, 0, 90):
        a = math.radians(ang)
        d.line([(c, c), (c + math.cos(a) * (r - 8 * ss), c + math.sin(a) * (r - 8 * ss))], fill=(30, 31, 36), width=int(20 * ss))
    d.rounded_rectangle([c - 9 * ss, c - r - 2 * ss, c + 9 * ss, c - r + 22 * ss], 4 * ss, fill=(244, 196, 48))   # top mark
    d.ellipse([c - 12 * ss, c - 10 * ss, c + 12 * ss, c + 10 * ss], fill=(244, 196, 48))
    return im.resize((size, size), Image.LANCZOS)
