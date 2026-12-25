"""Top-down parking world: car sprites, scenes and a path planner (pure Pillow + math).

World = the 1080x1920 frame. Angles in degrees, 0 = facing right (east), 90 = facing down (south).
The car follows a simple bicycle model around its REAR AXLE, like a real car:
    heading += distance / WHEELBASE * tan(steer)
so every path the planner makes is one a real car can drive.
"""
import math
from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1920
CAR_L, CAR_W = 236, 108          # car length / width (px)
WHEELBASE = 150
REAR_TO_AXLE = 52                # rear bumper -> rear axle
AXLE_TO_CENTER = CAR_L / 2 - REAR_TO_AXLE
MAX_STEER = 35.0
R_MIN = WHEELBASE / math.tan(math.radians(MAX_STEER))   # tightest turn radius of the rear axle

PALETTE = {
    'grass': '#6f7d1e', 'grass2': '#66731a', 'asphalt': '#3b3c41', 'asphalt2': '#36373c',
    'line': '#f2f2f2', 'curb': '#b9bcc4', 'walk': '#9a9ea8', 'yellow': '#f4c430',
}


def rgb(c):
    c = c.lstrip('#')
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def shade(c, k):
    r, g, b = rgb(c) if isinstance(c, str) else c
    return tuple(max(0, min(255, int(v * k))) for v in (r, g, b))


# ------------------------------------------------------------------ car sprite

_sprites = {}


def car_sprite(color, steer=0.0, lights=None, ss=3):
    """Car pointing UP, drawn at ss x then shrunk. lights: None | 'reverse' | 'brake'."""
    key = (color, round(steer / 5) * 5, lights)
    if key in _sprites:
        return _sprites[key]
    pad = 26
    w, h = (CAR_W + pad * 2) * ss, (CAR_L + pad * 2) * ss
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = ss
    x0, y0, x1, y1 = pad * s, pad * s, (pad + CAR_W) * s, (pad + CAR_L) * s
    cx = (x0 + x1) / 2
    # shadow
    sh = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 4 * s, y0 + 8 * s, x1 + 4 * s, y1 + 8 * s], 30 * s, fill=(0, 0, 0, 120))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8 * s)))
    # wheels (front ones turn with the steering)
    ww, wl = 16 * s, 40 * s
    fy, ry = y0 + 52 * s, y1 - REAR_TO_AXLE * s

    def wheel(cx_, cy_, ang):
        wim = Image.new('RGBA', (int(ww * 3), int(wl * 1.6)), (0, 0, 0, 0))
        ImageDraw.Draw(wim).rounded_rectangle([ww, wl * 0.3, ww * 2, wl * 1.3], 5 * s, fill=(20, 20, 22, 255))
        wim = wim.rotate(-ang, resample=Image.BICUBIC, expand=True)
        im.alpha_composite(wim, (int(cx_ - wim.width / 2), int(cy_ - wim.height / 2)))

    for side in (-1, 1):
        wheel(cx + side * (CAR_W / 2 - 3) * s, fy, steer)
        wheel(cx + side * (CAR_W / 2 - 3) * s, ry, 0)
    # body
    col = rgb(color)
    d.rounded_rectangle([x0, y0, x1, y1], 34 * s, fill=shade(col, 0.82))
    d.rounded_rectangle([x0 + 4 * s, y0 + 3 * s, x1 - 4 * s, y1 - 3 * s], 31 * s, fill=col)
    # hood crease + highlight
    d.rounded_rectangle([cx - 30 * s, y0 + 14 * s, cx + 30 * s, y0 + 58 * s], 16 * s, fill=shade(col, 1.08))
    # windshield, roof, rear window, side glass
    glass = (28, 32, 40)
    d.polygon([(x0 + 14 * s, y0 + 86 * s), (x1 - 14 * s, y0 + 86 * s), (x1 - 22 * s, y0 + 118 * s), (x0 + 22 * s, y0 + 118 * s)], fill=glass)
    d.rounded_rectangle([x0 + 20 * s, y0 + 118 * s, x1 - 20 * s, y1 - 62 * s], 10 * s, fill=shade(col, 0.93))
    d.polygon([(x0 + 22 * s, y1 - 62 * s), (x1 - 22 * s, y1 - 62 * s), (x1 - 16 * s, y1 - 40 * s), (x0 + 16 * s, y1 - 40 * s)], fill=glass)
    for side in (-1, 1):
        xa = cx + side * (CAR_W / 2 - 8) * s
        xb = cx + side * (CAR_W / 2 - 16) * s
        d.polygon([(xa, y0 + 98 * s), (xb, y0 + 122 * s), (xb, y1 - 66 * s), (xa, y1 - 48 * s)], fill=glass)
        # mirrors
        mx = cx + side * (CAR_W / 2 + 6) * s
        d.ellipse([mx - 9 * s, y0 + 84 * s, mx + 9 * s, y0 + 98 * s], fill=shade(col, 0.75))
    # lights
    for side in (-1, 1):
        hx = cx + side * (CAR_W / 2 - 22) * s
        d.rounded_rectangle([hx - 14 * s, y0 + 4 * s, hx + 14 * s, y0 + 12 * s], 4 * s, fill=(255, 246, 210))
        tail = (255, 60, 60) if lights == 'brake' else (190, 30, 40)
        d.rounded_rectangle([hx - 15 * s, y1 - 11 * s, hx + 15 * s, y1 - 4 * s], 4 * s, fill=tail)
        if lights == 'reverse':
            d.rounded_rectangle([hx - 5 * s, y1 - 11 * s, hx + 5 * s, y1 - 4 * s], 3 * s, fill=(255, 255, 255))
    if lights in ('reverse', 'brake'):     # soft glow behind the car
        glow = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        gc = (255, 255, 255, 90) if lights == 'reverse' else (255, 40, 40, 110)
        ImageDraw.Draw(glow).ellipse([x0, y1 - 8 * s, x1, y1 + 22 * s], fill=gc)
        glow = glow.filter(ImageFilter.GaussianBlur(9 * s))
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
    ss = 2
    im = Image.new('RGBA', (W * ss, H * ss), rgb(PALETTE['grass']) + (255,))
    d = ImageDraw.Draw(im)
    for i in range(0, H * ss, 90 * ss):                       # soft grass stripes
        d.rectangle([0, i, W * ss, i + 45 * ss], fill=rgb(PALETTE['grass2']) + (255,))
    d.rectangle([0, (L['top0'] - 20) * ss, W * ss, (L['bot1'] + 20) * ss], fill=rgb(PALETTE['asphalt']) + (255,))
    for (y0, y1) in ((L['top0'], L['open']), (L['aisle1'], L['bot1'])):
        for i in range(L['n'] + 1):
            x = (L['off'] + L['bay_w'] * i) * ss
            d.line([(x, y0 * ss), (x, y1 * ss)], fill=rgb(PALETTE['line']), width=5 * ss)
        yb = y0 if y0 == L['top0'] else y1
        d.line([(L['off'] * ss, yb * ss), ((W - L['off']) * ss, yb * ss)], fill=rgb(PALETTE['line']), width=5 * ss)
    dashed(d, (40 * ss, (L['open'] + L['aisle1']) / 2 * ss), ((W - 40) * ss, (L['open'] + L['aisle1']) / 2 * ss),
           rgb(PALETTE['yellow']), 4 * ss, 40 * ss, 34 * ss)
    im = im.resize((W, H), Image.LANCZOS)
    k = 0
    for row, (y0, y1) in (('top', (L['top0'], L['open'])), ('bot', (L['aisle1'], L['bot1']))):
        for i, bx in enumerate(L['bays']):
            if row == 'top' and (i == plan.get('slot') or i in empty_extra):
                continue
            col = parked_colors[k % len(parked_colors)]
            k += 1
            heading = 90 if (i + (row == 'bot')) % 2 else -90
            paste_car(im, col, (bx, (y0 + y1) / 2), heading)
    return im


def draw_street(plan, parked_colors):
    S = plan['layout']
    ss = 2
    im = Image.new('RGBA', (W * ss, H * ss), rgb(PALETTE['grass']) + (255,))
    d = ImageDraw.Draw(im)
    for i in range(0, H * ss, 90 * ss):
        d.rectangle([0, i, W * ss, i + 45 * ss], fill=rgb(PALETTE['grass2']) + (255,))
    for (a, b) in ((S['walk0'], S['curb']), (S['road1'], S['walk1'])):
        d.rectangle([0, a * ss, W * ss, b * ss], fill=rgb(PALETTE['walk']) + (255,))
        for x in range(0, W * ss, 90 * ss):
            d.line([(x, a * ss), (x, b * ss)], fill=shade(PALETTE['walk'], 0.88), width=2 * ss)
    d.rectangle([0, S['curb'] * ss, W * ss, S['road1'] * ss], fill=rgb(PALETTE['asphalt']) + (255,))
    d.rectangle([0, (S['curb'] - 8) * ss, W * ss, S['curb'] * ss], fill=rgb(PALETTE['curb']) + (255,))
    d.rectangle([0, S['road1'] * ss, W * ss, (S['road1'] + 8) * ss], fill=rgb(PALETTE['curb']) + (255,))
    for y in (S['lane_mid'] + 90, S['opp_park'] - 90):
        d.line([(0, y * ss), (W * ss, y * ss)], fill=rgb(PALETTE['line']), width=4 * ss)
    dashed(d, (0, S['center'] * ss), (W * ss, S['center'] * ss), rgb(PALETTE['yellow']), 5 * ss, 50 * ss, 36 * ss)
    im = im.resize((W, H), Image.LANCZOS)
    for i, (x, y, h) in enumerate(street_parked(plan)):
        paste_car(im, parked_colors[i % len(parked_colors)], (x, y), h)
    paste_car(im, parked_colors[-1], (W - 90, S['opp_mid']), 180)
    return im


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
