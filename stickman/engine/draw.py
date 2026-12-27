"""Vector drawing for the stickman skit engine (Pillow only).

Everything is drawn in WORLD units on a 1080x1920 stage, through a camera
transform, onto a 2x canvas that is later shrunk (this gives smooth edges).
"""
import math
from PIL import Image, ImageDraw

W, H = 1080, 1920          # stage / output size
FLOOR = 1500               # feet line in world units
INK = (17, 17, 22)


def rgb(c):
    if isinstance(c, tuple):
        return c
    c = c.lstrip('#')
    if len(c) == 3:
        c = ''.join(ch * 2 for ch in c)
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    a, b = rgb(a), rgb(b)
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Pen:
    """Draws world shapes on a 2x screen canvas. cam = (cx, cy, zoom, ox, oy)."""

    def __init__(self, img, cam, ss=2):
        self.img, self.d = img, ImageDraw.Draw(img)
        self.cx, self.cy, self.z, self.ox, self.oy = cam
        self.ss = ss
        self.k = self.z * ss

    def p(self, x, y):
        return ((x - self.cx) * self.k + W * self.ss / 2 + self.ox * self.ss,
                (y - self.cy) * self.k + H * self.ss / 2 + self.oy * self.ss)

    def w(self, v):
        return max(1, int(round(v * self.k)))

    def poly(self, pts, fill, outline=INK, width=0):
        sp = [self.p(*q) for q in pts]
        self.d.polygon(sp, fill=rgb(fill) if fill else None)
        if width:
            self.line(pts + [pts[0]], width, outline)

    def rect(self, x0, y0, x1, y1, fill, outline=None, width=0):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], fill, outline or INK, width)

    def line(self, pts, width, color=INK, caps=True):
        sp = [self.p(*q) for q in pts]
        ww = self.w(width)
        self.d.line(sp, fill=rgb(color), width=ww, joint='curve')
        if caps:
            r = ww / 2
            for (x, y) in (sp[0], sp[-1]):
                self.d.ellipse([x - r, y - r, x + r, y + r], fill=rgb(color))

    def ell(self, x, y, rx, ry, fill, outline=INK, width=0):
        (a, b), (c, e) = self.p(x - rx, y - ry), self.p(x + rx, y + ry)
        ww = self.w(width) if width else 0
        self.d.ellipse([a, b, c, e], fill=rgb(fill) if fill else None,
                       outline=rgb(outline) if ww else None, width=ww)

    def arc(self, x, y, rx, ry, a0, a1, width, color=INK):
        (a, b), (c, e) = self.p(x - rx, y - ry), self.p(x + rx, y + ry)
        self.d.arc([a, b, c, e], a0, a1, fill=rgb(color), width=self.w(width))

    def text(self, x, y, s, font, fill, stroke=0, stroke_fill=INK):
        self.d.text(self.p(x, y), s, font=font, fill=rgb(fill), anchor='mm',
                    stroke_width=self.w(stroke) if stroke else 0, stroke_fill=rgb(stroke_fill))


def limb(pen, pts, color, width=30):
    """Outlined clothed limb: black outline, coloured fill."""
    pen.line(pts, width + 12, INK)
    pen.line(pts, width, color)


# ---------------------------------------------------------------- backgrounds

def bg_jail(pen, props):
    for i in range(10):
        pen.rect(-600, -400 + i * 170, W + 600, -230 + i * 170, mix('#d5dbe5', '#bcc4d2', i / 9))
    for row in range(0, 40):                         # brick lines
        y = 300 + row * 46
        if y > FLOOR - 260:
            break
        pen.line([(-600, y), (W + 600, y)], 2, '#b0b8c5', caps=False)
        off = 0 if row % 2 else 55
        for x in range(-600 + off, W + 600, 110):
            pen.line([(x, y), (x, y + 46)], 2, '#b0b8c5', caps=False)
    pen.rect(-600, -400, W + 600, 330, '#a3acb9')    # upper tier
    pen.rect(-600, 300, W + 600, 334, '#7d8797')
    for x in range(-600, W + 600, 70):
        pen.line([(x, 120), (x, 300)], 8, '#6e7788', caps=False)
    pen.line([(-600, 120), (W + 600, 120)], 12, '#6e7788', caps=False)
    for lx in (250, 830):                            # hanging lamps with warm glow halo
        pen.ell(lx, 540, 165, 115, '#e8e2c9')
        pen.line([(lx, 330), (lx, 420)], 5, '#444')
        pen.poly([(lx - 70, 470), (lx + 70, 470), (lx + 30, 420), (lx - 30, 420)], '#333845', INK, 4)
        pen.ell(lx, 478, 40, 12, '#fff0b2')
    pen.ell(230, FLOOR - 110, 200, 24, '#bfc5d0')    # bunk shadow
    pen.rect(40, 1000, 420, 1080, '#2b67c7', '#1c2433', 5)  # bunk
    pen.line([(46, 1006), (414, 1006)], 5, '#598fe6', caps=False)
    pen.rect(40, 1080, 420, 1100, '#5f6778')
    pen.rect(40, 1100, 60, FLOOR - 120, '#5f6778')
    pen.rect(400, 1100, 420, FLOOR - 120, '#5f6778')
    pen.rect(40, 1120, 420, 1200, '#2b67c7', '#1c2433', 5)
    pen.line([(46, 1126), (414, 1126)], 5, '#598fe6', caps=False)
    for x in range(640, 1040, 52):                    # cell bars right
        pen.line([(x + 5, 560), (x + 5, FLOOR - 250)], 14, '#a2aaba', caps=False)
        pen.line([(x, 560), (x, FLOOR - 250)], 14, '#6d7788', caps=False)
        pen.line([(x - 3, 560), (x - 3, FLOOR - 250)], 3, '#97a2b5', caps=False)
    pen.line([(620, 560), (1060, 560)], 18, '#5f687a', caps=False)
    pen.rect(820, 640, 930, 700, '#8fe0ff', '#3b4250', 5)  # window
    pen.rect(-600, FLOOR - 260, W + 600, FLOOR - 246, '#b6bcc8')
    for i in range(6):
        pen.rect(-600, FLOOR - 246 + i * 165, W + 600, FLOOR - 81 + i * 165, mix('#e1e4ec', '#c9cedb', i / 5))
    pen.line([(-600, FLOOR - 120), (W + 600, FLOOR - 120)], 10, '#f2c230', caps=False)
    for x in (180, 520, 880):
        pen.ell(x, FLOOR + 120, 120, 18, '#edf0f5')
    if 'hole' in props:
        hp = [(470, 1130), (520, 1060), (620, 1050), (680, 1100), (690, 1200), (620, 1235), (500, 1228)]
        pen.poly(hp, '#23242b', INK, 6)
        for (x, y) in ((480, 1265), (545, 1278), (650, 1272), (700, 1255)):
            pen.ell(x, y, 22, 12, '#8d94a0', '#393d47', 3)


def bg_office(pen, props):
    # Warm shaded wall gradient
    for i in range(10):
        pen.rect(-600, -400 + i * 170, W + 600, -230 + i * 170, mix('#f6ecda', '#e5d5bc', i / 9))
    pen.rect(-600, FLOOR - 330, W + 600, FLOOR - 250, '#d0b996')
    pen.line([(-600, FLOOR - 330), (W + 600, FLOOR - 330)], 5, '#b89f78', caps=False)
    pen.rect(-600, FLOOR - 254, W + 600, FLOOR - 242, '#8b6844')       # floor baseboard shadow
    # Window with sky gradient + clipped hillside foliage (never leaks outside frame!)
    for i in range(6):
        pen.rect(120, 420 + i * 80, 620, 500 + i * 80, mix('#7bc8ff', '#cfeeff', i / 5))
    pen.ell(250, 520, 66, 66, '#fff8d6')
    pen.ell(250, 520, 48, 48, '#fff2b0')
    pen.poly([(120, 900), (120, 770), (260, 742), (420, 795), (560, 735), (620, 760), (620, 900)], '#64bd6e')
    pen.poly([(240, 900), (350, 815), (490, 835), (620, 805), (620, 900)], '#48a458')
    pen.line([(370, 420), (370, 900)], 9, '#5c4b3a')
    pen.line([(120, 660), (620, 660)], 9, '#5c4b3a')
    pen.rect(120, 420, 620, 900, None, '#4a3b2c', 12)
    pen.rect(108, 896, 632, 918, '#d9c5a7', '#4a3b2c', 6)               # windowsill
    # Bookshelf with soft recessed depth & varied book spines
    pen.rect(726, 386, 1008, 1006, '#ccb798')                           # wall cast shadow
    pen.rect(720, 380, 1000, 1000, '#8d5d36', '#3a2a1d', 8)
    pen.rect(734, 394, 986, 986, '#6e4526')
    for i, y in enumerate((520, 680, 840)):
        pen.rect(724, y - 4, 996, y + 10, '#a36e42', '#3a2a1d', 4)
        for j in range(5):
            bx0 = 745 + j * 48
            by0 = y - 120 + (j % 2) * 16
            bc = ('#d44b4b', '#3b7dd8', '#e8a829', '#3f9d5a', '#8656cf')[(i + j) % 5]
            pen.rect(bx0, by0, bx0 + 36, y - 4, bc, '#2d221c', 3)
            pen.line([(bx0 + 7, by0 + 18), (bx0 + 29, by0 + 18)], 3, mix(bc, '#ffffff', 0.45), caps=False)
    # Wood floor planks with subtle depth gradient
    for i in range(6):
        pen.rect(-600, FLOOR - 250 + i * 165, W + 600, FLOOR - 85 + i * 165, mix('#aa7847', '#c49360', i / 5))
    for x in range(-600, W + 600, 160):
        pen.line([(x, FLOOR - 250), (x - 60, H + 800)], 3, '#94663a', caps=False)
    # Desk with top bevel & subtle drop shadow
    pen.ell(815, 1428, 225, 22, '#8b6036')
    pen.rect(560, 1170, 1060, 1230, '#6e4222', '#2f1f14', 6)
    pen.line([(566, 1176), (1054, 1176)], 5, '#9b653c', caps=False)
    pen.rect(590, 1230, 1030, 1420, '#85532c', '#2f1f14', 6)
    pen.rect(620, 1260, 995, 1345, '#7a4b27', '#4a2e1a', 3)             # drawer face
    pen.ell(808, 1302, 12, 6, '#d9b56b', '#4a2e1a', 2)
    # Modern slim monitor/laptop with soft screen sheen
    pen.rect(700, 1076, 864, 1170, '#232833', '#151821', 5)
    pen.rect(710, 1086, 854, 1158, '#3d506b')
    pen.poly([(712, 1088), (776, 1088), (722, 1156), (712, 1156)], '#6382ab')
    # Potted plant with floor shadow & layered leaves
    pen.ell(146, 1446, 78, 18, '#8a5f36')
    pen.poly([(90, 1330), (190, 1330), (170, 1442), (110, 1442)], '#c76842', '#3a2218', 5)
    pen.rect(82, 1320, 198, 1342, '#d97a54', '#3a2218', 4)
    for a, c in ((-58, '#378c4b'), (-22, '#43a35c'), (22, '#3b9651'), (58, '#53ba6c')):
        pen.ell(140 + a, 1248 - abs(a) * 0.4, 30, 68, c, '#204728', 4)


def bg_home(pen, props):
    for i in range(10):
        pen.rect(-600, -400 + i * 170, W + 600, -230 + i * 170, mix('#fbe6c7', '#e9caa0', i / 9))
    pen.rect(-600, FLOOR - 256, W + 600, FLOOR - 244, '#9b744c')
    pen.rect(150, 450, 520, 820, '#182348', '#423127', 10)
    pen.ell(420, 540, 62, 62, '#3a4978')
    pen.ell(420, 540, 42, 42, '#fff5cc')
    for sx, sy, sr in ((215, 520, 5), (290, 595, 4), (470, 650, 5), (235, 725, 4), (390, 740, 3)):
        pen.ell(sx, sy, sr, sr, '#fff9db')
    pen.line([(335, 450), (335, 820)], 8, '#423127')
    pen.rect(140, 816, 530, 836, '#caa77d', '#423127', 5)
    pen.rect(648, 488, 928, 708, '#cfa97a')
    pen.rect(640, 480, 920, 700, '#7cc2e8', '#4a3324', 8)
    pen.poly([(648, 692), (760, 560), (866, 692)], '#459e5f')
    pen.poly([(772, 692), (848, 598), (912, 692)], '#327c4a')
    for i in range(6):
        pen.rect(-600, FLOOR - 244 + i * 165, W + 600, FLOOR - 79 + i * 165, mix('#bc8d5e', '#d1a473', i / 5))
    for x in range(-600, W + 600, 160):
        pen.line([(x, FLOOR - 244), (x - 60, H + 800)], 3, '#a4784a', caps=False)
    pen.ell(342, 1368, 305, 24, '#8f653d')
    pen.rect(40, 1000, 640, 1106, '#2b4f9c', '#1c2333', 8)
    pen.rect(60, 1080, 620, 1300, '#3865c7', '#1c2333', 8)
    pen.line([(72, 1090), (608, 1090)], 6, '#5c88e0', caps=False)
    pen.rect(60, 1300, 100, 1362, '#5a3a1f', '#2e1d0f', 4)
    pen.rect(580, 1300, 620, 1362, '#5a3a1f', '#2e1d0f', 4)
    pen.ell(880, 960, 145, 135, '#f2d9aa')
    pen.line([(880, 1000), (880, 1300)], 8, '#3f2c1f')
    pen.poly([(820, 1000), (940, 1000), (910, 900), (850, 900)], '#ffd873', '#422e1f', 6)
    pen.ell(880, 1300, 60, 14, '#5a3a1f', '#2e1d0f', 4)


def bg_park(pen, props):
    for i in range(12):
        pen.rect(-600, -400 + i * 140, W + 600, -260 + i * 140, mix('#4cb0f5', '#d6f1ff', i / 11))
    pen.ell(830, 320, 110, 110, '#fff2c2')
    pen.ell(830, 320, 66, 66, '#ffe585')
    for (x, y, s) in ((200, 380, 1.0), (720, 240, 0.85), (500, 560, 0.9)):
        for dx, r in ((-50, 50), (0, 70), (55, 48)):
            pen.ell(x + dx * s, y, r * s, r * 0.78 * s, '#ffffff')
    pen.poly([(-600, FLOOR - 410), (140, FLOOR - 560), (560, FLOOR - 455), (960, FLOOR - 540), (W + 600, FLOOR - 410), (W + 600, FLOOR - 340), (-600, FLOOR - 340)], '#64b84d')
    for i in range(6):
        pen.rect(-600, FLOOR - 420 + i * 195, W + 600, FLOOR - 225 + i * 195, mix('#72c456', '#56a83c', i / 5))
    for x, tr, c1, c2 in ((60, 152, '#348c3e', '#4ab352'), (980, 168, '#2d7d37', '#42a64b')):
        pen.ell(x + 22, FLOOR - 300, 125, 24, '#478f33')
        pen.rect(x - 22, 890, x + 22, FLOOR - 300, '#734524', '#382010', 5)
        pen.ell(x, 835, tr, tr * 0.92, c1, '#204a22', 6)
        pen.ell(x - 32, 790, tr * 0.65, tr * 0.56, c2)
    pen.poly([(300, FLOOR - 420), (780, FLOOR - 420), (1300, H + 800), (-200, H + 800)], '#e8d4a2')
    pen.poly([(340, FLOOR - 420), (740, FLOOR - 420), (1200, H + 800), (-100, H + 800)], '#f0dfb4')
    pen.ell(812, 1268, 178, 18, '#66aa4c')
    pen.rect(640, 1090, 980, 1122, '#995f2b', '#38210f', 5)
    pen.rect(640, 1150, 980, 1182, '#995f2b', '#38210f', 5)
    pen.line([(670, 1180), (670, 1260)], 10, '#3a2c22')
    pen.line([(950, 1180), (950, 1260)], 10, '#3a2c22')


def bg_plain(pen, props):
    for i in range(16):
        pen.rect(-600, -400 + i * 190, W + 600, -210 + i * 190, mix('#ffdf9c', '#ff9bb4', i / 15))
    pen.ell(540, 760, 420, 420, '#ffecd1')
    for i in range(6):
        pen.rect(-600, FLOOR - 40 + i * 110, W + 600, FLOOR + 70 + i * 110, mix('#e8bf7b', '#c99c58', i / 5))


def bg_cafe(pen, props):
    for i in range(10):
        pen.rect(-600, -400 + i * 170, W + 600, -230 + i * 170, mix('#faf0e2', '#e8d4bc', i / 9))
    pen.rect(-600, FLOOR - 520, W + 600, FLOOR - 260, '#9c643e')
    pen.line([(-600, FLOOR - 520), (W + 600, FLOOR - 520)], 8, '#663c21', caps=False)
    for lx in (260, 820):
        pen.ell(lx, 560, 175, 130, '#f3dfc0')
        pen.line([(lx, -400), (lx, 410)], 5, '#3b2b22')
        pen.poly([(lx - 65, 470), (lx + 65, 470), (lx + 26, 410), (lx - 26, 410)], '#292320', INK, 5)
        pen.ell(lx, 476, 36, 12, '#ffe89c')
    pen.rect(148, 468, 568, 828, '#cfbc9f')
    pen.rect(140, 460, 560, 820, '#262930', '#4a3020', 8)
    for y in (530, 595, 660, 725):
        pen.line([(200, y), (460 if y != 725 else 380, y)], 8, '#e8e2d5')
    pen.rect(658, 528, 968, 798, '#cfbc9f')
    pen.rect(650, 520, 960, 790, '#d69362', '#4a3020', 7)
    pen.rect(690, 560, 920, 750, '#fff7ec', '#5e3c24', 4)
    pen.ell(805, 660, 52, 42, '#6b3e26', INK, 5)
    for i in range(6):
        pen.rect(-600, FLOOR - 260 + i * 165, W + 600, FLOOR - 95 + i * 165, mix('#be8f61', '#d4a678', i / 5))
    for x in range(-600, W + 600, 150):
        pen.line([(x, FLOOR - 260), (x - 50, H + 800)], 3, '#a87b50', caps=False)
    pen.ell(835, 1418, 240, 22, '#9a6e45')
    pen.rect(580, 1130, 1080, 1190, '#663c21', '#2f1c10', 6)
    pen.line([(586, 1136), (1074, 1136)], 5, '#965e39', caps=False)
    pen.rect(600, 1190, 1060, 1410, '#855230', '#2f1c10', 6)
    pen.rect(740, 1010, 920, 1130, '#cfd6df', '#323842', 6)
    pen.rect(770, 1045, 890, 1090, '#262a33', INK, 4)
    pen.ell(245, 1428, 130, 18, '#9a6e45')
    pen.rect(70, 1170, 420, 1215, '#734423', '#2f1c10', 6)
    pen.rect(225, 1215, 265, 1420, '#362e29', INK, 5)


def bg_school(pen, props):
    for i in range(10):
        pen.rect(-600, -400 + i * 170, W + 600, -230 + i * 170, mix('#eef6ec', '#d5e4d2', i / 9))
    pen.rect(-600, FLOOR - 340, W + 600, FLOOR - 250, '#bfd2ba')
    pen.rect(-600, FLOOR - 254, W + 600, FLOOR - 242, '#8b9d86')
    pen.rect(128, 438, 968, 938, '#b8ccb3')
    pen.rect(120, 430, 960, 930, '#205235', '#422c1a', 10)
    pen.rect(100, 930, 980, 965, '#8c5a32', '#3a2614', 6)
    pen.rect(760, 905, 860, 930, '#e2b76b', '#4a3518', 4)
    pen.rect(240, 916, 310, 930, '#ffffff', '#6d7870', 3)
    pen.line([(200, 560), (560, 560)], 7, '#dce8df')
    pen.line([(200, 640), (460, 640)], 7, '#dce8df')
    pen.ell(546, 296, 76, 76, '#c8d6c4')
    pen.ell(540, 290, 72, 72, '#ffffff', '#3d4540', 7)
    pen.line([(540, 290), (540, 245)], 7, INK)
    pen.line([(540, 290), (575, 295)], 6, '#d93a3a')
    for i in range(6):
        pen.rect(-600, FLOOR - 242 + i * 165, W + 600, FLOOR - 77 + i * 165, mix('#c6a77e', '#dabf98', i / 5))
    for x in range(-600, W + 600, 160):
        pen.line([(x, FLOOR - 242), (x - 40, H + 800)], 3, '#b5966d', caps=False)
    pen.ell(800, 1418, 210, 20, '#9e825a')
    pen.rect(580, 1180, 1020, 1225, '#9d6634', '#382412', 6)
    pen.rect(610, 1225, 990, 1410, '#b87f47', '#382412', 6)


def bg_clinic(pen, props):
    for i in range(10):
        pen.rect(-600, -400 + i * 170, W + 600, -230 + i * 170, mix('#f4fbfe', '#dceef7', i / 9))
    pen.rect(-600, FLOOR - 430, W + 600, FLOOR - 250, '#c8e3f0')
    pen.line([(-600, FLOOR - 430), (W + 600, FLOOR - 430)], 6, '#90c2da', caps=False)
    pen.rect(158, 438, 458, 828, '#bdd3df')
    pen.rect(150, 430, 450, 820, '#ffffff', '#516a7a', 7)
    for i, y in enumerate((500, 570, 635, 700, 755)):
        pen.line([(210 + i * 12, y), (390 - i * 12, y)], max(4, 11 - i * 2), '#2b303a')
    pen.ell(796, 566, 98, 98, '#bdd3df')
    pen.ell(790, 560, 95, 95, '#ffffff', '#516a7a', 7)
    pen.rect(768, 500, 812, 620, '#e03131')
    pen.rect(730, 538, 850, 582, '#e03131')
    for i in range(6):
        pen.rect(-600, FLOOR - 250 + i * 165, W + 600, FLOOR - 85 + i * 165, mix('#e4edf2', '#cedbe3', i / 5))
    for x in range(-600, W + 600, 160):
        pen.line([(x, FLOOR - 250), (x - 40, H + 800)], 3, '#c0d0da', caps=False)
    pen.ell(810, 1418, 250, 20, '#b3c3cd')
    pen.rect(560, 1140, 1060, 1210, '#58aedf', '#2b4759', 6)
    pen.line([(566, 1146), (1054, 1146)], 5, '#89cff5', caps=False)
    pen.rect(580, 1210, 610, 1410, '#8a96a3', '#36414c', 5)
    pen.rect(1010, 1210, 1040, 1410, '#8a96a3', '#36414c', 5)


def bg_restaurant(pen, props):
    for i in range(10):
        pen.rect(-600, -400 + i * 170, W + 600, -230 + i * 170, mix('#662331', '#421520', i / 9))
    pen.rect(-600, FLOOR - 460, W + 600, FLOOR - 250, '#38121a')
    pen.line([(-600, FLOOR - 460), (W + 600, FLOOR - 460)], 8, '#d9ab4c', caps=False)
    pen.rect(240, 410, 840, 860, '#131d38', '#261418', 9)
    pen.ell(700, 510, 62, 62, '#2d3b66')
    pen.ell(700, 510, 42, 42, '#fff2b2')
    for sx, sy in ((340, 520), (470, 480), (560, 610), (380, 680)):
        pen.ell(sx, sy, 6, 6, '#ffffff')
    pen.line([(540, 410), (540, 860)], 8, '#261418')
    for lx in (130, 950):
        pen.ell(lx, 520, 96, 110, '#78363a')
        pen.poly([(lx - 35, 560), (lx + 35, 560), (lx + 22, 480), (lx - 22, 480)], '#ffe29a', '#3b1f1c', 5)
        pen.rect(lx - 10, 560, lx + 10, 620, '#d4a64a', '#3b1f1c', 4)
    for i in range(6):
        pen.rect(-600, FLOOR - 250 + i * 165, W + 600, FLOOR - 85 + i * 165, mix('#6d4026', '#855133', i / 5))
    for x in range(-600, W + 600, 160):
        pen.line([(x, FLOOR - 250), (x - 50, H + 800)], 3, '#57311c', caps=False)
    pen.ell(540, 1396, 225, 22, '#4a2917')
    pen.rect(310, 1170, 770, 1230, '#fbf8f2', '#3a2218', 6)
    pen.poly([(310, 1230), (770, 1230), (745, 1390), (335, 1390)], '#ede7dc', '#3a2218', 6)
    pen.ell(540, 1088, 52, 52, '#7d4d42')
    pen.rect(528, 1105, 552, 1170, '#fff4d6', '#3a2218', 4)
    pen.ell(540, 1088, 12, 20, '#ffae2b', '#8c3d08', 3)


SCENES = {
    'jail': bg_jail,
    'office': bg_office,
    'home': bg_home,
    'park': bg_park,
    'plain': bg_plain,
    'cafe': bg_cafe,
    'school': bg_school,
    'clinic': bg_clinic,
    'restaurant': bg_restaurant,
}


def draw_sign(pen, text, font):
    pen.rect(300, 175, 780, 325, '#fff8e6', INK, 8)
    pen.text(540, 250, text, font, INK)


# ---------------------------------------------------------------- characters

OUTFITS = {
    'prisoner': {'shirt': '#ff8a1f', 'pants': '#ff8a1f'},
    'police': {'shirt': '#253a7a', 'pants': '#1d2c5c'},
    'suit': {'shirt': '#2b2d36', 'pants': '#22242c'},
    'casual': {'shirt': '#e8413c', 'pants': '#2f5fb3'},
    'doctor': {'shirt': '#f4f7fb', 'pants': '#3d8fd6'},
    'chef': {'shirt': '#ffffff', 'pants': '#33343d'},
}

# arm poses: (elbow, hand) offsets from the shoulder, for the FRONT arm and the BACK arm.
# x is multiplied by facing (+1 looks right, -1 looks left).
POSES = {
    'idle': (((22, 95), (30, 185)), ((-22, 95), (-30, 185))),
    'point': (((95, 15), (190, -5)), ((-22, 95), (-30, 185))),
    'shrug': (((80, 70), (120, -5)), ((-80, 70), (-120, -5))),
    'up': (((70, -60), (95, -175)), ((-70, -60), (-95, -175))),
    'hips': (((75, 70), (35, 170)), ((-75, 70), (-35, 170))),
    'facepalm': (((70, 10), (-5, -150)), ((-22, 95), (-30, 185))),
    'think': (((75, 60), (-18, -42)), ((-22, 95), (-30, 185))),
    'wave': (((70, -40), (120, -160)), ((-22, 95), (-30, 185))),
    # Backwards-compatible name used by older skit JSON files.
    'hands_up': (((70, -60), (95, -175)), ((-70, -60), (-95, -175))),
}

FACES = ('normal', 'happy', 'angry', 'shock', 'smug', 'sad', 'scared', 'think')


def _lerp_pose(p0, p1, t):
    t = max(0.0, min(1.0, t))
    e = t * t * (3 - 2 * t)
    return tuple(
        tuple((a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e) for a, b in zip(arm0, arm1))
        for arm0, arm1 in zip(p0, p1)
    )


def hand_prop(pen, kind, hx, hy, f, s):
    """Draw a handheld prop (phone, coffee, paper, mic) at the character's hand."""
    if kind == 'phone':
        pen.rect(hx - 18 * s, hy - 54 * s, hx + 22 * s, hy + 14 * s, '#222630', INK, 5 * s)
        pen.rect(hx - 12 * s, hy - 44 * s, hx + 16 * s, hy + 4 * s, '#8fd3ff')
    elif kind == 'coffee':
        pen.poly([(hx - 20 * s, hy - 48 * s), (hx + 20 * s, hy - 48 * s),
                  (hx + 14 * s, hy + 12 * s), (hx - 14 * s, hy + 12 * s)], '#ffffff', INK, 5 * s)
        pen.rect(hx - 18 * s, hy - 28 * s, hx + 18 * s, hy - 8 * s, '#c68b59', INK, 3 * s)
        pen.rect(hx - 24 * s, hy - 58 * s, hx + 24 * s, hy - 46 * s, '#3b2f2a', INK, 4 * s)
    elif kind == 'paper':
        pen.poly([(hx - 8 * s, hy - 56 * s), (hx + 44 * s, hy - 46 * s),
                  (hx + 34 * s, hy + 16 * s), (hx - 18 * s, hy + 6 * s)], '#ffffff', INK, 5 * s)
        for dy in (-36, -20, -4):
            pen.line([(hx - 2 * s, hy + dy * s), (hx + 30 * s, hy + (dy + 6) * s)], 4 * s, '#6d7582')
    elif kind == 'mic':
        pen.line([(hx, hy + 18 * s), (hx + f * 14 * s, hy - 42 * s)], 12 * s, '#22252e')
        pen.ell(hx + f * 18 * s, hy - 54 * s, 18 * s, 20 * s, '#9aa2b0', INK, 5 * s)


def stickman(pen, st):
    """st: dict x, y(feet), facing, outfit, head, shirt, pants, face, pose, pose_prev, pose_t,
    prop, talk(0..1), blink(bool), scale, look(-1..1 pupil x), t (seconds)."""
    s, f = st.get('scale', 1.0), st.get('facing', 1)
    x, y = st['x'], st['y']
    o = dict(OUTFITS.get(st.get('outfit', 'casual'), OUTFITS['casual']))
    if st.get('shirt'):
        o['shirt'] = st['shirt']
    if st.get('pants'):
        o['pants'] = st['pants']
    R = 92 * s
    hip, sho = y - 235 * s, y - 425 * s
    hy = y - 540 * s
    # Grounded contact shadow beneath feet (anchors character to the stage!)
    pen.ell(x + 8 * s, y - 2 * s, 94 * s, 20 * s, '#2b241d' if st.get('outfit') != 'prisoner' else '#3a3d46')
    # legs
    for side in (-1, 1):
        limb(pen, [(x + side * 22 * s, hip), (x + side * 40 * s, y - 25 * s)], o['pants'], 40 * s)
        pen.ell(x + side * 40 * s + f * 18 * s, y - 14 * s, 38 * s, 18 * s, INK)
    # back arm
    p_cur = POSES.get(st.get('pose', 'idle'), POSES['idle'])
    p_prev = POSES.get(st.get('pose_prev')) if st.get('pose_prev') else None
    pt = st.get('pose_t', 1.0)
    fa, ba = _lerp_pose(p_prev, p_cur, pt) if (p_prev is not None and pt < 1.0) else p_cur
    sl, sr = (x - f * 50 * s, sho + 18 * s), (x + f * 50 * s, sho + 18 * s)

    def arm(sh, el, hd, front):
        e = (sh[0] + f * el[0] * s, sh[1] + el[1] * s)
        h = (sh[0] + f * hd[0] * s, sh[1] + hd[1] * s)
        limb(pen, [sh, e], o['shirt'], 30 * s)
        # Seamless shoulder fill so sleeve meets torso cleanly without an inner joint ring
        pen.ell(sh[0], sh[1], 18 * s, 18 * s, o['shirt'])
        pen.line([e, h], 15 * s, INK)
        if front and st.get('prop'):
            hand_prop(pen, st['prop'], h[0], h[1], f, s)
        pen.ell(h[0], h[1], 21 * s, 21 * s, '#ffffff', INK, 6 * s)

    arm(sl, *ba, False)
    # torso with subtle cel-shaded side highlight
    pen.poly([(x - 62 * s, sho), (x + 62 * s, sho), (x + 56 * s, hip + 12 * s), (x - 56 * s, hip + 12 * s)],
             o['shirt'], INK, 7 * s)
    pen.poly([(x - 58 * s, sho + 5 * s), (x - 24 * s, sho + 5 * s),
              (x - 26 * s, hip + 6 * s), (x - 52 * s, hip + 6 * s)], mix(o['shirt'], '#ffffff', 0.16))
    oc = st.get('outfit', 'casual')
    if oc == 'prisoner':
        pen.line([(x - 22 * s, sho), (x, sho + 45 * s), (x + 22 * s, sho)], 6 * s)
        pen.line([(x, sho + 45 * s), (x, hip)], 4 * s)
        pen.rect(x + f * 18 * s, sho + 70 * s, x + f * 46 * s, sho + 92 * s, '#ffffff', INK, 3 * s)
    elif oc == 'police':
        pen.line([(x - 56 * s, hip - 4 * s), (x + 56 * s, hip - 4 * s)], 14 * s)
        pen.rect(x - 12 * s, hip - 12 * s, x + 12 * s, hip + 4 * s, '#d8b23a', INK, 3 * s)
        pen.ell(x + f * 32 * s, sho + 55 * s, 13 * s, 15 * s, '#f2c84b', INK, 3 * s)
        pen.line([(x, sho + 5 * s), (x, sho + 120 * s)], 9 * s)
    elif oc == 'suit':
        pen.poly([(x - 18 * s, sho), (x + 18 * s, sho), (x, sho + 110 * s)], '#ffffff')
        pen.poly([(x - 8 * s, sho + 10 * s), (x + 8 * s, sho + 10 * s), (x + 10 * s, sho + 95 * s), (x, sho + 110 * s),
                  (x - 10 * s, sho + 95 * s)], '#d93a3a', INK, 3 * s)
    elif oc == 'doctor':
        pen.line([(x, sho), (x, hip + 10 * s)], 4 * s)
        pen.ell(x + f * 30 * s, sho + 70 * s, 16 * s, 16 * s, '#cfd8e3', INK, 4 * s)
    # head
    talk = st.get('talk', 0.0)
    hb = math.sin(st.get('t', 0) * 13) * 5 * s * talk
    hx, hy = x, hy + hb
    pen.line([(x, sho - 6 * s), (x, hy + R * 0.8)], 15 * s)
    head = st.get('head', '#ffffff')
    pen.ell(hx, hy, R, R, head, INK, 8 * s)
    # Subtle soft cel-shading crescent on head bottom-right for 2D volume
    pen.arc(hx + 4 * s, hy + 4 * s, R * 0.84, R * 0.84, 15, 115, max(4, 10 * s), mix(head, '#c8ceda', 0.55))
    if oc == 'police':
        pen.poly([(hx - R * 0.88, hy - R * 0.62), (hx + R * 0.88, hy - R * 0.62), (hx + R * 1.12, hy - R * 1.3),
                  (hx - R * 1.12, hy - R * 1.3)], '#22336e', INK, 6 * s)
        pen.line([(hx - R * 0.9, hy - R * 0.66), (hx + R * 0.9, hy - R * 0.66)], 12 * s, '#111318')
        pen.ell(hx + f * R * 0.35, hy - R * 0.6, R * 0.72, R * 0.12, '#111318', INK, 4 * s)
        pen.ell(hx, hy - R * 0.96, R * 0.16, R * 0.19, '#f2c84b', INK, 3 * s)
    elif oc == 'chef':
        pen.rect(hx - R * 0.7, hy - R * 1.35, hx + R * 0.7, hy - R * 0.7, '#ffffff', INK, 6 * s)
        pen.ell(hx, hy - R * 1.4, R * 0.85, R * 0.45, '#ffffff', INK, 6 * s)
    face(pen, hx + f * R * 0.12, hy + R * 0.05, R, f, st)
    arm(sr, *fa, True)


def face(pen, cx, cy, R, f, st):
    fc, talk = st.get('face', 'normal'), st.get('talk', 0.0)
    head = st.get('head', '#ffffff')
    look = st.get('look', f) * 0.35
    big = 1.25 if fc in ('shock', 'scared') else 1.0
    erx, ery = R * 0.25 * big, R * 0.32 * big
    eyes = [(cx - R * 0.3, cy - R * 0.12), (cx + R * 0.3, cy - R * 0.12)]
    blink = st.get('blink', False)
    for i, (ex, ey) in enumerate(eyes):
        if fc == 'happy' or blink:
            pen.arc(ex, ey + ery * 0.2, erx, ery * 0.7, 200, 340, R * 0.07)
            continue
        pen.ell(ex, ey, erx, ery, '#ffffff', INK, R * 0.065)
        pr = R * (0.07 if fc in ('shock', 'scared') else 0.11)
        pen.ell(ex + look * erx, ey + ery * 0.15, pr, pr * 1.15, INK)
        pen.ell(ex + look * erx - pr * 0.35, ey + ery * 0.15 - pr * 0.4, pr * 0.3, pr * 0.3, '#ffffff')
        if fc == 'smug':                                  # heavy lids
            pen.poly([(ex - erx - 4, ey - ery - 6), (ex + erx + 4, ey - ery - 6), (ex + erx + 4, ey - ery * 0.05),
                      (ex - erx - 4, ey + ery * 0.05)], head)
            pen.line([(ex - erx, ey + ery * 0.05), (ex + erx, ey - ery * 0.05)], R * 0.06)
        if fc == 'angry':
            side = -1 if i == 0 else 1
            pen.poly([(ex - erx - 6, ey - ery - 8), (ex + erx + 6, ey - ery - 8),
                      (ex + side * erx, ey - ery * 0.1), (ex - side * erx, ey - ery * 0.75)], head)
    # brows
    for i, (ex, ey) in enumerate(eyes):
        side = -1 if i == 0 else 1
        by = ey - ery - R * 0.12
        if fc == 'angry':
            pen.line([(ex - side * erx * 1.1, by - R * 0.08), (ex + side * erx * 0.2, by + R * 0.12)], R * 0.11)
        elif fc in ('sad', 'scared'):
            pen.line([(ex + side * erx, by + R * 0.06), (ex - side * erx * 0.3, by - R * 0.12)], R * 0.08)
        elif fc == 'shock':
            pen.arc(ex, by - R * 0.12, erx, R * 0.12, 200, 340, R * 0.07)
        elif fc == 'smug' and i == 1:
            pen.arc(ex, by - R * 0.08, erx, R * 0.12, 200, 340, R * 0.08)
        elif fc == 'think':
            pen.line([(ex - erx, by - (R * 0.1 if i else 0)), (ex + erx, by - (R * 0.1 if i else 0))], R * 0.07)
    # mouth
    mx, my = cx, cy + R * 0.48
    if talk > 0.08 or fc in ('shock', 'scared'):
        h = R * (0.12 + 0.3 * min(1, talk)) if fc not in ('shock', 'scared') else R * (0.22 + 0.15 * talk)
        wdt = R * (0.3 if fc != 'angry' else 0.42)
        pen.ell(mx, my, wdt, h, '#7a1d2a', INK, R * 0.06)
        if h > R * 0.15:
            pen.ell(mx, my + h * 0.45, wdt * 0.55, h * 0.35, '#e8596b')
        if fc == 'angry':
            pen.line([(mx - wdt * 0.8, my - h * 0.45), (mx + wdt * 0.8, my - h * 0.45)], R * 0.06, '#ffffff')
    elif fc == 'happy':
        pen.poly([(mx - R * 0.35, my - R * 0.08), (mx + R * 0.35, my - R * 0.08), (mx + R * 0.18, my + R * 0.2),
                  (mx - R * 0.18, my + R * 0.2)], '#7a1d2a', INK, R * 0.06)
    elif fc == 'smug':
        pen.arc(mx + f * R * 0.08, my - R * 0.2, R * 0.3, R * 0.2, 20, 150, R * 0.07)
    elif fc in ('sad', 'angry'):
        pen.arc(mx, my + R * 0.12, R * 0.26, R * 0.16, 200, 340, R * 0.07)
    elif fc == 'think':
        pen.line([(mx - R * 0.18, my), (mx + R * 0.2, my - R * 0.05)], R * 0.07)
    else:
        pen.arc(mx, my - R * 0.15, R * 0.24, R * 0.16, 30, 150, R * 0.07)
    if fc == 'sad':
        pen.ell(eyes[0][0] - erx * 0.25, eyes[0][1] + ery * 1.15, R * 0.065, R * 0.11, '#4caeff', '#266da8', R * 0.02)


def mark(pen, kind, x, top, R, font_fn):
    """Expression marks above a head: ? ؟ ! sweat anger sparkle. font_fn(px) returns a font."""
    if kind in ('?', '؟', '!'):
        is_ar_mark = kind == '؟'
        f = font_fn(max(12, int(R * 1.25 * pen.k)), arabic=is_ar_mark) if is_ar_mark else font_fn(max(12, int(R * 1.25 * pen.k)))
        pen.text(x + R * 0.95, top + R * 0.1, kind, f, '#ffffff', stroke=11)
    elif kind == 'sweat':
        # Anchor sweat drop cleanly at the upper-right temple (head center = top + 1.5*R).
        pen.ell(x + R * 0.68, top + R * 1.06, R * 0.11, R * 0.17, '#64c8ff', '#1e4e73', 4)
        pen.ell(x + R * 0.65, top + R * 1.02, R * 0.035, R * 0.055, '#dff6ff')
    elif kind == 'anger':
        cx, cy, r = x + R * 1.05, top + R * 1.1, R * 0.24
        for a in range(4):
            ang = math.pi / 4 + a * math.pi / 2
            pen.line([(cx + math.cos(ang) * r * 0.3, cy + math.sin(ang) * r * 0.3),
                      (cx + math.cos(ang) * r, cy + math.sin(ang) * r)], 9, '#e0283c')
    elif kind == 'sparkle':
        for (dx, dy, r) in ((-1.2, 0.1, 0.18), (1.25, -0.2, 0.22), (1.0, 0.7, 0.12)):
            cx, cy, rr = x + dx * R, top + dy * R, r * R
            pen.poly([(cx, cy - rr), (cx + rr * 0.25, cy - rr * 0.25), (cx + rr, cy), (cx + rr * 0.25, cy + rr * 0.25),
                      (cx, cy + rr), (cx - rr * 0.25, cy + rr * 0.25), (cx - rr, cy), (cx - rr * 0.25, cy - rr * 0.25)],
                     '#fff4a8', INK, 3)


def new_canvas(ss=2):
    return Image.new('RGB', (W * ss, H * ss), (255, 255, 255))
