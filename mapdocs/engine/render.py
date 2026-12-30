#!/usr/bin/env python3
"""Interactive Map Documentary Studio Renderer (1080x1920 vertical MP4).

  python engine/render.py examples/bab-el-mandeb-ar.json --pack --voice elevenlabs
  python engine/render.py story.json --still 5.0 --out check.png
  python engine/render.py story.json --voice elevenlabs --audio-only
  python engine/render.py story.json --theme vox --fast
"""
import argparse
import copy
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageChops

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo_lookup  # noqa: E402
import map_draw as D  # noqa: E402
import sfx  # noqa: E402
import voice  # noqa: E402
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
from allskill_core.broadcast_cli import add_broadcast_args, render_with_broadcast_args  # noqa: E402
from allskill_core.io import deep_merge, load_json  # noqa: E402
from allskill_core.rendering import TimelineRenderer  # noqa: E402
from allskill_core.scene_adapters import mapdocs_to_scene_project  # noqa: E402
from allskill_core.skill_adapter import export_rendered_skill  # noqa: E402

W, H = D.W, D.H
RATE = sfx.RATE


def ease(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def merge(base, new):
    return deep_merge(base, new)


# ------------------------------------------------------------------ load
def load_brand(story_dir, brand_path=None):
    skill_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cands = [brand_path] if brand_path else [
        os.path.join(story_dir, 'brand.json'),
        os.path.join(skill_root, 'brand.json'),
    ]
    for p in cands:
        if p and os.path.exists(p):
            return load_json(p)
    return {}


def load(path, voice_override=None, music_override=None, brand_path=None, theme_override=None):
    st = load_json(path)
    st['_path'] = os.path.abspath(path)
    st['_dir'] = os.path.dirname(st['_path'])
    if st.get('use_brand', True) and brand_path != 'none':
        br = load_brand(st['_dir'], None if brand_path in (None, 'auto') else brand_path)
        for k in ('font', 'handle', 'karaoke', 'endcard', 'end_text', 'end_tag', 'end_accent', 'theme'):
            if k not in st and k in br:
                st[k] = br[k]
        if 'narrator' in br:
            st['narrator'] = merge(br['narrator'], st.get('narrator', {}))
    st['voice'] = voice_override or st.get('voice', 'none')
    st['theme'] = theme_override or st.get('theme', 'dark_geo')
    st['music'] = music_override if music_override is not None else st.get('music', 'documentary')

    cur = {
        'cam': {'lon': 43.0, 'lat': 16.0, 'zoom': 4.0, 'drift': 0.06},
        'highlight': {}, 'zones': [], 'routes': [], 'pins': [], 'measure': None, 'stat': None,
        'year': None, 'era': '',
        'tag': '', 'title': [], 'label': '', 'quote': '', 'say': '', 'tts': '', 'sfx': [],
    }
    states = []
    for raw_b in st['beats']:
        b = geo_lookup.resolve_beat_places(raw_b)
        nxt = copy.deepcopy(cur)
        nxt['say'] = ''
        nxt['tts'] = ''
        nxt['sfx'] = []
        nxt['stat'] = None
        nxt['measure'] = None
        nxt['quote'] = ''
        for k, v in b.items():
            if k == 'cam':
                nxt['cam'] = merge(nxt['cam'], v)
            elif k == 'highlight':
                nxt['highlight'] = v  # explicit per-beat highlight map (or inherit if omitted)
            else:
                nxt[k] = v
        nxt['dur'] = float(b.get('dur', 3.8))
        states.append(nxt)
        cur = nxt
    st['_states'] = states
    st['_ar'] = st.get('lang') == 'ar' or any(
        D.has_arabic(b.get(k, '')) for b in states for k in ('tag', 'label', 'quote', 'say', 'tts')
    ) or any(D.has_arabic(ln) for b in states for ln in (b.get('title') or []))
    return st


def decode(path):
    out = subprocess.run([voice.ffmpeg_bin(), '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '1', '-ar', str(RATE), '-'],
                         check=True, capture_output=True).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def build_voice(st, voice_preset=None, auto_diacritize=False, broadcast_audio=False, tts_workers=4):
    prov = st['voice']
    if prov == 'none':
        return
    from allskill_core.audio_engine import polish_voice_pcm
    from allskill_core.voice_compat import load_or_estimate_word_timings, synthesize_lines_parallel

    cache = os.path.join(st['_dir'], '.voice-cache')
    narr = dict(st.get('narrator', {}))
    if voice_preset:
        narr[prov] = voice_preset
    lang = 'ar' if st.get('_ar') else 'en'
    slot = sum(ord(ch) for ch in os.path.basename(st.get('_path', ''))) % 4
    tasks = []
    n = 0
    for idx, b in enumerate(st['_states']):
        spoken = b.get('tts') or b.get('say')
        if not spoken:
            continue
        n += 1
        src = os.path.join(st['_dir'], 'voices', f'line{n:02d}.mp3') if prov == 'files' else None
        if prov == 'files' and not os.path.exists(src):
            raise SystemExit(f'Missing {src}')
        v = (voice.voice_for(prov, narr, slot, lang=lang, beat=b) if prov != 'files'
             else {'id': '', 'speed': float(b.get('speed', narr.get('speed', 1.0)))})
        tasks.append((idx, b, spoken, v, src))

    def _synth_one(item):
        idx, b, spoken, v, src = item
        clean = re.sub(r'[*^_~]', '', spoken)
        if lang == 'ar':
            if auto_diacritize:
                from allskill_core.arabic_tts import pre_diacritize_with_openrouter
                clean = pre_diacritize_with_openrouter(clean)
            clean = voice.clean_arabic_tts(clean)
        wav_path = voice.make_line(prov, clean, v, cache, src)
        pcm = decode(wav_path)
        if broadcast_audio:
            pcm = polish_voice_pcm(pcm, sample_rate=RATE)
        disp = b.get('say') or spoken
        timings = load_or_estimate_word_timings(wav_path, disp, pcm=pcm, sample_rate=RATE)
        return idx, pcm, timings

    for idx, pcm, timings in synthesize_lines_parallel(tasks, _synth_one, max_workers=tts_workers):
        b = st['_states'][idx]
        b['_pcm'] = pcm
        b['_speech_dur'] = len(pcm) / RATE
        if timings:
            b['word_timings'] = timings
        b['dur'] = max(b['dur'], b['_speech_dur'] + 0.75)


def timeline(st):
    t = 0.0
    for b in st['_states']:
        b['t0'] = t
        t += b['dur']
    st['_end_beats'] = t
    st['_card'] = 1.6 if (st.get('endcard') and st.get('handle')) else 0.0
    st['_len'] = t + st['_card']


# ------------------------------------------------------------------ text helpers
def parse_tokens(line):
    out, buf, col = [], '', 'white'
    for ch in line:
        if ch in D.TOK:
            if buf:
                out.append((buf, col))
            buf = ''
            col = D.TOK[ch] if col == 'white' else 'white'
        else:
            buf += ch
    if buf:
        out.append((buf, col))
    return out


def fit_font(name, size, lines, maxw, arabic=False, family=None, min_size=24):
    sz = size
    while sz > min_size:
        f = D.font(name, sz * D.K, arabic=arabic, family=family)
        widest = 0.0
        for ln in lines:
            plain = re.sub(r'[*^_~]', '', ln)
            if arabic or D.has_arabic(plain):
                plain = D.shape_text(plain, rtl=True)
            widest = max(widest, f.getlength(plain) / D.K)
        if widest <= maxw:
            return f
        sz -= 2
    return D.font(name, min_size * D.K, arabic=arabic, family=family)


def draw_line(pen, y, line, f, alpha=255, default_col='white', light=False, stroke_w=0):
    parts = parse_tokens(line)
    rtl = D.has_arabic(line)
    if rtl:
        parts = [(D.shape_text(s, rtl=True), c) for s, c in reversed(parts)]
    widths = [f.getlength(s) / D.K for s, _ in parts]
    x = W / 2.0 - sum(widths) / 2.0
    sf = (248, 244, 236) if light else (8, 12, 22)
    for (s, c), w in zip(parts, widths):
        if c == 'white':
            col = default_col
        elif light and c == 'gold':
            col = (186, 118, 14)
        else:
            col = c
        pen.text((x, y), s, f, col, anchor='lm', alpha=alpha, shaped=rtl,
                 stroke_w=stroke_w, stroke_fill=sf if stroke_w else None)
        x += w


def wrap(text, f, maxw):
    words, lines, cur = text.split(), [], ''
    is_ar = D.has_arabic(text)
    for wd in words:
        test = (cur + ' ' + wd).strip()
        plain = re.sub(r'[*^_~]', '', test)
        if is_ar:
            plain = D.shape_text(plain, rtl=True)
        if f.getlength(plain) / D.K > maxw and cur:
            lines.append(cur)
            cur = wd
        else:
            cur = test
    if cur:
        lines.append(cur)
    return lines


# ------------------------------------------------------------------ renderer
class Renderer:
    def __init__(self, st):
        self.st = st
        self.th = D.THEMES.get(st.get('theme', 'dark_geo'), D.THEMES['dark_geo'])
        self.world = D.WorldMap()

    def _beat_at(self, t):
        S = self.st['_states']
        i = 0
        while i + 1 < len(S) and S[i + 1]['t0'] <= t:
            i += 1
        cur = S[i]
        prev = S[i - 1] if i > 0 else cur
        lt = t - cur['t0']
        u = ease(lt / float(cur.get('ease', 1.25)))
        return i, cur, prev, lt, u

    def _end_card(self, ct):
        st, th = self.st, self.th
        is_light = th['light']
        img = Image.new('RGB', (W, H), th['card_bg'])
        accent = st.get('end_accent', th['accent'])
        if not is_light:
            glow = Image.new('L', (W // 2, H // 2), 0)
            from PIL import ImageDraw as _ID, ImageFilter as _IF
            _ID.Draw(glow).ellipse([W / 4 - 240, H * 0.22 - 240, W / 4 + 240, H * 0.22 + 240], fill=255)
            glow = glow.filter(_IF.GaussianBlur(120)).resize((W, H), Image.BILINEAR)
            r, g, b = D.rgb(accent)
            gl = Image.merge('RGB', [glow.point(lambda v, c=c: int(v * c / 255 * 0.22)) for c in (r, g, b)])
            img = ImageChops.add(img, gl)

        pen = D.Pen()
        u = ease(ct / 0.38)
        u2 = ease((ct - 0.14) / 0.35)
        a, a2 = int(255 * u), int(255 * u2)
        dy = (1.0 - u) * 30.0
        fam = st.get('font')
        is_ar = bool(st.get('_ar'))

        for gx in range(0, W, 72):
            pen.line([(gx, 0), (gx, H)], th['grid'], 1.2, alpha=110)
        for gy in range(0, H, 72):
            pen.line([(0, gy), (W, gy)], th['grid'], 1.2, alpha=110)
        m, bl = 64, 54
        for cx, cy, sx, sy in ((m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)):
            pen.line([(cx, cy + sy * bl), (cx, cy), (cx + sx * bl, cy)], accent, 4, alpha=int(155 * u))

        cx0, cy0, cx1, cy1 = 104, 495 + dy, W - 104, 1385 + dy
        card_fill = (252, 249, 242) if is_light else (12, 20, 34)
        pen.rect([cx0, cy0, cx1, cy1], fill=card_fill, outline=accent, w=3, r=44, alpha=int(238 * u))
        pen.line([(cx0 + 80, cy0 + 4), (cx1 - 80, cy0 + 4)], accent, 4, alpha=int(215 * u))

        # Globe / compass emblem
        ex, ey = W / 2, cy0 + 135
        pen.circle(ex, ey, 76, fill=(18, 30, 48) if not is_light else (238, 231, 218), outline=accent, w=5, alpha=a)
        pen.circle(ex, ey, 44, outline=accent, w=3, alpha=a)
        pen.line([(ex - 44, ey), (ex + 44, ey)], accent, 2.5, alpha=a)
        pen.line([(ex, ey - 44), (ex, ey + 44)], accent, 2.5, alpha=a)
        pen.circle(ex + 18, ey - 16, 7, fill='red', alpha=a)
        if 0.15 < ct < 0.85:
            su = (ct - 0.15) / 0.7
            D.sparkle(pen, ex + 82, ey - 58, su)
            D.sparkle(pen, ex - 84, ey + 44, su)

        eyebrow = st.get('end_tag') or ('وثائقيات الخرائط' if is_ar else 'MAP DOCUMENTARIES')
        eb_ar = D.has_arabic(eyebrow)
        f_eb = D.font('mono', (24 if eb_ar else 22) * D.K, arabic=eb_ar, family=fam)
        disp_eb = D.shape_text(eyebrow, rtl=True) if eb_ar else eyebrow
        eb_w = f_eb.getlength(disp_eb) / D.K + 48
        ey_y = cy0 + 258
        pen.rect([W / 2 - eb_w / 2, ey_y - 24, W / 2 + eb_w / 2, ey_y + 24],
                 fill=(18, 28, 46) if not is_light else (238, 231, 218), outline=accent, w=2, r=24, alpha=a)
        pen.text((W / 2, ey_y), disp_eb, f_eb, accent if not is_light else (180, 110, 14), alpha=a, shaped=eb_ar)

        cta = st.get('end_text') or ('تابع للمزيد من الوثائقيات' if is_ar else 'FOLLOW FOR MORE')
        cta_ar = D.has_arabic(cta)
        f_cta = fit_font('black', 54 if cta_ar else 58, [cta], 780, arabic=cta_ar, family=fam, min_size=34)
        pen.text((W / 2, cy0 + 365), cta, f_cta, th['text'], alpha=a)
        pen.line([(W / 2 - 90, cy0 + 442), (W / 2 + 90, cy0 + 442)], accent, 4, alpha=int(190 * u))

        h_txt = st['handle']
        h_ar = D.has_arabic(h_txt)
        f_h = fit_font('mono', 40 if h_ar else 36, [h_txt], 640, arabic=h_ar, family=fam, min_size=24)
        disp_h = D.shape_text(h_txt, rtl=True) if h_ar else h_txt
        pw = max(460, f_h.getlength(disp_h) / D.K + 130)
        hy = cy0 + 545
        btn_fg = (255, 255, 255) if accent == 'red' else (14, 16, 22)
        pen.rect([W / 2 - pw / 2, hy - 50, W / 2 + pw / 2, hy + 50], fill=accent, r=50, alpha=a)
        vx = W / 2 - pw / 2 + 46
        pen.circle(vx, hy, 20, fill=btn_fg, alpha=a)
        pen.line([(vx - 8, hy + 1), (vx - 2, hy + 8), (vx + 9, hy - 7)], accent, 4, alpha=a)
        pen.text((W / 2 + 16, hy), disp_h, f_h, btn_fg, alpha=a, shaped=h_ar)

        chips = [('حفظ', 'gold'), ('تعليق', 'cyan'), ('إعجاب', 'red')] if is_ar else [('SAVE', 'gold'), ('COMMENT', 'cyan'), ('LIKE', 'red')]
        f_ch = D.font('mono', 24 * D.K, arabic=is_ar, family=fam)
        chy = cy0 + 735
        for idx, (lbl, ccol) in enumerate(chips):
            chx = W / 2 + (idx - 1) * 230
            pen.rect([chx - 94, chy - 36, chx + 94, chy + 36],
                     fill=(18, 26, 42) if not is_light else (238, 232, 220),
                     outline=th['pill_ol'], w=2, r=36, alpha=a2)
            pen.circle(chx - 56, chy, 10, fill=ccol, alpha=a2)
            disp_c = D.shape_text(lbl, rtl=True) if is_ar else lbl
            pen.text((chx + 14, chy), disp_c, f_ch, th['text'], alpha=a2, shaped=is_ar)

        ov = pen.done()
        img.paste(ov, (0, 0), ov)
        return img

    def frame(self, t, include_text=True):
        st, th = self.st, self.th
        if st.get('_card', 0) > 0 and t >= st['_end_beats']:
            return self._end_card(t - st['_end_beats'])

        i, cur, prev, lt, u = self._beat_at(t)
        c0, c1 = prev['cam'], cur['cam']
        # Smooth Mercator fly-to + gentle continuous zoom drift
        lon = c0['lon'] + (c1['lon'] - c0['lon']) * u
        lat = c0['lat'] + (c1['lat'] - c0['lat']) * u
        z0, z1 = max(1.0, float(c0['zoom'])), max(1.0, float(c1['zoom']))
        drift = float(c1.get('drift', 0.06)) * (lt / max(0.1, cur['dur']))
        zoom = (z0 * ((z1 / z0) ** u)) * (1.0 + drift)

        img, cx, cy, scale = self.world.render_base(lon, lat, zoom, st['theme'], cur.get('highlight'))
        pen = D.Pen()
        fam = st.get('font')
        to_scr = lambda lo, la: self.world.project(*D.lonlat_to_merc(lo, la), cx, cy, scale)  # noqa: E731

        # Animated historical expansion zones (territories / beyliks / imperial borders)
        for zn in cur.get('zones') or []:
            z_prog = 1.0 if zn.get('keep') else ease((lt - float(zn.get('delay', 0.1))) / float(zn.get('draw_sec', 1.5)))
            D.draw_zone(pen, to_scr, zn, progress=z_prog, t=t, th=th, fam=fam)

        # Animated trade / shipping routes
        for rt in cur.get('routes') or []:
            pts = [to_scr(p[0], p[1]) for p in rt.get('points', [])]
            r_prog = ease((lt - float(rt.get('delay', 0.15))) / float(rt.get('draw_sec', 1.6)))
            if rt.get('keep'):
                r_prog = 1.0
            D.draw_route(pen, pts, rt.get('color', 'gold'), progress=r_prog,
                         dashed=bool(rt.get('dashed', False)), width=float(rt.get('width', 6)), t=t)

        # Chokepoint / distance measurement bracket
        meas = cur.get('measure')
        if meas:
            ma = int(255 * ease((lt - 0.3) / 0.45))
            if ma > 5:
                p0 = to_scr(*meas['from'])
                p1 = to_scr(*meas['to'])
                D.draw_measure(pen, p0, p1, meas.get('label', ''), meas.get('color', 'red'), th, fam, ma)

        # Pulsing radar pins + labels with automatic vertical collision avoidance
        placed_boxes = []
        for pin in cur.get('pins') or []:
            pa = int(255 * ease((lt - float(pin.get('delay', 0.1))) / 0.4))
            if pa <= 5:
                continue
            sx, sy = to_scr(pin['lon'], pin['lat'])
            ox, oy = tuple(pin.get('offset', (0, -56)))
            lbl = pin.get('label', '')
            if lbl:
                is_ar_l = D.has_arabic(lbl)
                f_chk = D.font('bold', (26 if is_ar_l else 24) * D.K, arabic=is_ar_l, family=fam)
                disp_l = D.shape_text(lbl, rtl=True) if is_ar_l else lbl
                pw = f_chk.getlength(disp_l) / D.K + 36
                lx = max(pw / 2 + 24, min(W - pw / 2 - 24, sx + ox))
                for _attempt in range(6):
                    ly = sy + oy
                    bx = (lx - pw / 2 - 6, ly - 28, lx + pw / 2 + 6, ly + 28)
                    clash = any(
                        not (bx[2] < ob[0] or bx[0] > ob[2] or bx[3] < ob[1] or bx[1] > ob[3])
                        for ob in placed_boxes
                    )
                    if not clash:
                        placed_boxes.append(bx)
                        break
                    oy += -64 if oy <= 0 else 64
                ox = lx - sx
            D.draw_pin(pen, sx, sy, lbl, pin.get('color', 'gold'), t, th, fam,
                       offset=(ox, oy), pulse=bool(pin.get('pulse', True)), alpha=pa)

        # Animated stat counter card
        if cur.get('stat'):
            su = ease((lt - 0.2) / 1.1)
            sa = int(255 * ease((lt - 0.1) / 0.4))
            D.draw_stat_card(pen, cur['stat'], su, th, fam, sa)

        if include_text:
            # Top documentary title / tag / location label + bottom karaoke captions
            self._draw_text(pen, i, cur, prev, lt)
        ov = pen.done()
        img.paste(ov, (0, 0), ov)
        return img

    def _draw_text(self, pen, bi, cur, prev, lt):
        st, th = self.st, self.th
        fam = st.get('font')
        txt_col, muted_col, is_light = th['text'], th['muted'], th['light']

        def fade(key):
            if bi > 0 and cur.get(key) == prev.get(key):
                return 255
            return int(255 * ease(lt / 0.45))

        y = 140
        if cur.get('year') is not None:
            yr_u = ease(lt / float(cur.get('year_sec', 1.1)))
            yr_a = 255 if (bi > 0 and prev.get('year') is not None) else int(255 * ease(lt / 0.4))
            D.draw_timeline_year(pen, cur['year'], prev.get('year'), yr_u,
                                 era=cur.get('era', ''), span=st.get('timeline_range'),
                                 th=th, fam=fam, alpha=yr_a)
            y = 166
        if cur.get('tag'):
            is_ar = D.has_arabic(cur['tag'])
            f = D.font('mono', (24 if is_ar else 22) * D.K, arabic=is_ar, family=fam)
            disp = D.shape_text(cur['tag'], rtl=True) if is_ar else cur['tag']
            w = f.getlength(disp) / D.K + 44
            a = fade('tag')
            pen.rect([W / 2 - w / 2, y - 24, W / 2 + w / 2, y + 24],
                     fill=th['pill_bg'], outline=th['accent'], w=2.5, r=24, alpha=int(a * 0.9))
            pen.text((W / 2, y), disp, f, th['accent'] if not is_light else txt_col, alpha=a, shaped=is_ar)
            y += 78
        if cur.get('title'):
            is_ar = any(D.has_arabic(ln) for ln in cur['title'])
            f = fit_font('mono', 64 if is_ar else 68, cur['title'], 960, arabic=is_ar, family=fam, min_size=36)
            a = fade('title')
            step = 98 if is_ar else 88
            for ln in cur['title']:
                draw_line(pen, y, ln, f, a, default_col=txt_col, light=is_light)
                y += step
            y += 14
        if cur.get('label'):
            is_ar = D.has_arabic(cur['label'])
            f = D.font('mono', (30 if is_ar else 28) * D.K, arabic=is_ar, family=fam)
            pen.text((W / 2, max(y, 195)), cur['label'], f, muted_col, alpha=fade('label'))

        if cur.get('quote'):
            is_ar = D.has_arabic(cur['quote'])
            lines = cur['quote'].split('\n')
            f = fit_font('italic', 54 if is_ar else 60, lines, 940, arabic=is_ar, family=fam, min_size=32)
            a = fade('quote')
            qy = cur.get('quote_y', 1480)
            step = 88 if is_ar else 78
            for k, ln in enumerate(lines):
                draw_line(pen, qy + k * step, ln, f, a, default_col=txt_col, light=is_light)
        elif cur.get('say') and st.get('captions', True):
            is_ar = D.has_arabic(cur['say'])
            f = D.font('black', (44 if is_ar else 46) * D.K, arabic=is_ar, family=fam)
            a = int(255 * ease(lt / 0.3))
            step = 70 if is_ar else 62
            all_lines = wrap(cur['say'], f, 900)
            pages = [all_lines[i:i + 3] for i in range(0, len(all_lines), 3)]
            s_dur = float(cur.get('_speech_dur') or max(0.8, cur['dur'] - 0.6))
            all_words = [word for line in all_lines for word in line.split()]
            prog = max(0.0, min(0.999, (lt - 0.22) / max(0.2, s_dur)))
            active_idx = int(prog * len(all_words)) if all_words else -1
            page_start = 0
            page_idx = 0
            for idx, page in enumerate(pages):
                page_end = page_start + sum(len(line.split()) for line in page)
                if active_idx < page_end or idx == len(pages) - 1:
                    page_idx = idx
                    break
                page_start = page_end
            wrapped = pages[page_idx] if pages else []
            sy = cur.get('say_y', 1560)
            if wrapped:
                if st.get('karaoke', True):
                    wc = page_start
                    for k, ln in enumerate(wrapped):
                        marked = []
                        for wd in ln.split():
                            marked.append(f'^{wd}^' if (wc == active_idx and not any(ch in wd for ch in D.TOK)) else wd)
                            wc += 1
                        draw_line(pen, sy + k * step, ' '.join(marked), f, a, default_col=txt_col, light=is_light, stroke_w=4)
                else:
                    for k, ln in enumerate(wrapped):
                        draw_line(pen, sy + k * step, ln, f, a, default_col=txt_col, light=is_light, stroke_w=4)

        if st.get('handle'):
            is_ar = D.has_arabic(st['handle'])
            pen.text((W / 2, 1815), st['handle'], D.font('mono', 22 * D.K, arabic=is_ar, family=fam), th['handle'])

    # -------------------------------------------------------------- audio
    def audio(self):
        st = self.st
        n = int(RATE * (st['_len'] + 0.5))
        mix = np.zeros(n, np.float32)

        def put(sig, t, gain=1.0):
            if sig is None:
                return
            i = int(t * RATE)
            if i >= n:
                return
            seg = sig[:n - i] * gain
            mix[i:i + len(seg)] += seg

        music_src = st.get('music', 'documentary')
        bed = None
        if music_src and music_src != 'none':
            if isinstance(music_src, str) and os.path.exists(music_src):
                raw_bed = decode(music_src)
                if len(raw_bed):
                    bed = np.tile(raw_bed, int(math.ceil(n / len(raw_bed))))[:n] * 0.26
            else:
                bed = (1.3 * sfx.music(st['_len'] + 0.5, music_src)[:n]).astype(np.float32)
        if bed is not None and len(bed):
            duck = np.ones(n, dtype=np.float32)
            fi, fo, low = int(0.12 * RATE), int(0.18 * RATE), 0.34
            for b in st['_states']:
                if b.get('_pcm') is None:
                    continue
                i0 = max(0, int((b['t0'] + 0.25) * RATE))
                i1 = min(n, i0 + len(b['_pcm']))
                duck[i0:i1] = np.minimum(duck[i0:i1], low)
                if i0 > 0:
                    a = max(0, i0 - fi)
                    duck[a:i0] = np.minimum(duck[a:i0], np.linspace(1.0, low, i0 - a, dtype=np.float32))
                if i1 < n:
                    c = min(n, i1 + fo)
                    duck[i1:c] = np.minimum(duck[i1:c], np.linspace(low, 1.0, c - i1, dtype=np.float32))
            tail = min(n, int(0.45 * RATE))
            duck[n - tail:] *= np.linspace(1.0, 0.0, tail, dtype=np.float32)
            mix += bed[:n] * duck

        for i, b in enumerate(st['_states']):
            if i > 0 and b.get('cam') != st['_states'][i - 1].get('cam'):
                put(sfx.get('whoosh'), b['t0'], 0.32)
            for name in b.get('sfx', []) or []:
                put(sfx.get(name), b['t0'] + 0.08, 0.65)
            if b.get('_pcm') is not None:
                put(b['_pcm'], b['t0'] + 0.25, 1.0)
        if st.get('_card', 0) > 0:
            put(sfx.get('pop'), st['_end_beats'], 0.5)
        peak = float(np.max(np.abs(mix))) or 1.0
        return mix / max(1.0, peak / 0.89)


def write_wav(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype('<i2')
    with wave.open(path, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(pcm.tobytes())


def verify_video(path):
    proc = subprocess.run([voice.ffmpeg_bin(), '-i', path, '-af', 'volumedetect', '-f', 'null', '-'],
                          capture_output=True, text=True, encoding='utf8', errors='replace')
    err = proc.stderr or ''
    m_dur = re.search(r'Duration:\s*(\d+):(\d+):([\d.]+)', err)
    dur_s = (int(m_dur.group(1)) * 3600 + int(m_dur.group(2)) * 60 + float(m_dur.group(3))) if m_dur else None
    m_vol = re.search(r'max_volume:\s*([-\d.]+)\s*dB', err)
    max_db = float(m_vol.group(1)) if m_vol else None
    status = 'WARN (silent!)' if (max_db is not None and max_db <= -60.0) else 'OK'
    print(f'verify -> duration: {dur_s:.1f}s | max_volume: {max_db:.1f} dB | {status}' if (dur_s and max_db is not None) else f'verify -> {status}')


# ------------------------------------------------------------------ parallel worker
_WORKER_R = None
_WORKER_FPS = 30
_WORKER_SIZE = None


def _init_worker(st_lite, fps, size):
    global _WORKER_R, _WORKER_FPS, _WORKER_SIZE
    _WORKER_R = Renderer(st_lite)
    _WORKER_FPS = fps
    _WORKER_SIZE = size


def _render_frame(i):
    im = _WORKER_R.frame(i / _WORKER_FPS)
    if _WORKER_SIZE is not None:
        im = im.resize(_WORKER_SIZE, Image.BILINEAR)
    return im.tobytes()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('story')
    ap.add_argument('--out')
    ap.add_argument('--pack', action='store_true', help='output cleanly to out/<name>/video.mp4')
    ap.add_argument('--still', type=float)
    ap.add_argument('--audio-only', action='store_true')
    ap.add_argument('--fast', action='store_true')
    ap.add_argument('--voice', choices=['none', 'free', 'elevenlabs', 'openrouter', 'files'])
    ap.add_argument('--voice-preset')
    ap.add_argument('--music')
    ap.add_argument('--theme', choices=['dark_geo', 'vox', 'vintage', 'satellite'])
    ap.add_argument('--engine', choices=['pillow', 'motion'], default='pillow',
                    help='visual renderer: pillow (lightweight default) or motion (Revideo MIT Canvas2D + animated ships/planes)')
    ap.add_argument('--auto-diacritize', action='store_true',
                    help='opt-in contextual Arabic diacritization via OpenRouter (requires OPENROUTER_API_KEY)')
    ap.add_argument('--beat', type=int, default=None,
                    help='render ONLY a single 1-indexed beat for instant 2-3s visual iteration')
    ap.add_argument('--broadcast-audio', action='store_true',
                    help='apply voice clarity polish + two-pass EBU R128 (-14 LUFS) broadcast loudness mastering')
    ap.add_argument('--publish-pack', action='store_true',
                    help='also export thumbnail.png, subtitles.ass, subtitles.srt, and post.txt next to the MP4')
    ap.add_argument('--tts-workers', type=int, default=4,
                    help='concurrent TTS synthesis threads (default: 4)')
    ap.add_argument('--brand')
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--workers', type=int, default=0)
    ap.add_argument('--shared-timeline', action='store_true',
                    help='finalize the rendered documentary through the shared allskill_core timeline')
    ap.add_argument('--scene-timeline', action='store_true',
                    help='export scene-level editable assets and compose directly via allskill_core (no intermediate MP4)')
    ap.add_argument('--export-project', help='write the editable schema-v1 project JSON when using --scene-timeline')
    add_broadcast_args(ap)
    a = ap.parse_args()
    if (a.shared_timeline or a.scene_timeline) and (a.audio_only or a.still is not None):
        ap.error('--shared-timeline / --scene-timeline requires a full video render')
    if a.engine == 'motion' and (a.audio_only or a.still is not None):
        ap.error('--engine motion requires a full video render')

    st = load(a.story, a.voice, a.music, a.brand, a.theme)
    if a.still is None:
        build_voice(
            st, a.voice_preset,
            auto_diacritize=bool(a.auto_diacritize),
            broadcast_audio=bool(a.broadcast_audio or a.voice_polish),
            tts_workers=max(1, int(a.tts_workers)),
        )
    timeline(st)
    if a.beat is not None:
        if a.beat < 1 or a.beat > len(st['_states']):
            ap.error(f'--beat must be between 1 and {len(st["_states"])}')
    r = Renderer(st)
    base = os.path.splitext(os.path.abspath(a.story))[0]
    name = os.path.splitext(os.path.basename(a.story))[0]
    if a.scene_timeline:
        out = a.out or (os.path.join('out', name, 'video.mp4') if a.pack else base + '.mp4')
        asset_dir = os.path.splitext(os.path.abspath(out))[0] + '-scene-assets'
        os.makedirs(asset_dir, exist_ok=True)
        size = (540, 960) if a.fast else (W, H)
        scene_assets = {}
        voice_assets = {}
        for idx, b in enumerate(st['_states']):
            sample_t = b['t0'] + min(b['dur'] * 0.65, max(0.2, b['dur'] - 0.1))
            im = r.frame(sample_t, include_text=False)
            if a.fast:
                im = im.resize(size, Image.BILINEAR)
            png_path = os.path.join(asset_dir, f'beat-{idx:02d}.png')
            im.save(png_path)
            scene_assets[idx] = png_path
            if b.get('_pcm') is not None:
                v_path = os.path.join(asset_dir, f'voice-{idx:02d}.wav')
                write_wav(v_path, b['_pcm'])
                voice_assets[idx] = v_path
        endcard_path = None
        if st.get('_card', 0) > 0:
            ec = r._end_card(0.6)
            if a.fast:
                ec = ec.resize(size, Image.BILINEAR)
            endcard_path = os.path.join(asset_dir, 'endcard.png')
            ec.save(endcard_path)
        project, assets = mapdocs_to_scene_project(
            st, scene_assets, voice_assets=voice_assets or None, endcard_asset=endcard_path,
            width=size[0], height=size[1], fps=a.fps,
        )
        proj_path = a.export_project or os.path.join(asset_dir, 'project.json')
        os.makedirs(os.path.dirname(os.path.abspath(proj_path)), exist_ok=True)
        with open(proj_path, 'w', encoding='utf-8') as fh:
            json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
        result = render_with_broadcast_args(
            project, assets, out, a, asset_dir=asset_dir,
            accent_color=str(st.get('end_accent', '#f4c430')),
        )
        print(f'scene timeline -> {result.path} [{result.quality.status}] | project: {proj_path}')
        return

    if a.audio_only:
        out_wav = a.out or os.path.join('out', name, 'preview-audio.wav')
        os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
        write_wav(out_wav, r.audio())
        print(f'audio -> {out_wav} ({st["_len"]:.1f}s)')
        return
    if a.still is not None:
        out = a.out or f'{base}-{a.still:.1f}s.png'
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        r.frame(a.still).save(out)
        print('still ->', out)
        return

    from allskill_core.publish_pack import (
        build_video_encode_args,
        export_publish_pack,
        master_wav_broadcast,
        pcm_audio_summary,
    )
    out = a.out or (os.path.join('out', name, 'video.mp4') if a.pack else base + '.mp4')
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    wav = out + '.wav'
    mixed_pcm = r.audio()
    t_range = None
    if a.beat is not None:
        tb = st['_states'][a.beat - 1]
        t_range = (float(tb['t0']), float(tb['t0'] + tb['dur']))
        s0 = int(t_range[0] * RATE)
        s1 = int(t_range[1] * RATE)
        mixed_pcm = mixed_pcm[s0:s1]
    write_wav(wav, mixed_pcm)
    if a.broadcast_audio:
        m_res = master_wav_broadcast(wav, target_lufs=float(a.loudness_target or -14.0))
        if m_res.get('mastered'):
            print(f"broadcast audio -> {m_res.get('integrated_lufs')} LUFS | {m_res.get('true_peak_dbtp')} dBTP")
    dur_s, peak_db, vol_st = pcm_audio_summary(mixed_pcm, RATE)
    size = (540, 960) if a.fast else (W, H)
    if a.engine == 'motion':
        motion_dir = os.path.join(REPO_ROOT, 'motion-engine')
        render_script = os.path.join(motion_dir, 'render.mjs')
        if not os.path.isfile(render_script) or not os.path.isdir(os.path.join(motion_dir, 'node_modules')):
            if os.path.exists(wav):
                os.remove(wav)
            raise SystemExit(
                'Revideo motion engine is not installed. Run: cd motion-engine && npm install'
            )
        st_lite = {k: v for k, v in st.items() if k not in ('_path', '_dir')}
        st_lite['_states'] = [{k: v for k, v in b.items() if k != '_pcm'} for b in st['_states']]
        spec_tmp = out + '.motion.json'
        vid_tmp = out + '.silent.mp4'
        with open(spec_tmp, 'w', encoding='utf-8') as fh:
            json.dump(st_lite, fh, ensure_ascii=False, indent=2)
        node_cmd = [
            'node', render_script,
            '--skill', 'mapdocs',
            '--spec', spec_tmp,
            '--out', os.path.abspath(vid_tmp),
            '--width', str(size[0]),
            '--height', str(size[1]),
            '--fps', str(a.fps),
        ]
        if t_range is not None:
            node_cmd.extend(['--range', f'{t_range[0]:.3f},{t_range[1]:.3f}'])
        try:
            subprocess.run(node_cmd, check=True, cwd=motion_dir)
            subprocess.run(
                [
                    voice.ffmpeg_bin(), '-y', '-v', 'error',
                    '-i', vid_tmp, '-i', wav,
                    '-map', '0:v:0', '-map', '1:a:0',
                    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k',
                    '-shortest', '-movflags', '+faststart', out,
                ],
                check=True,
            )
        finally:
            for tmp_p in (spec_tmp, vid_tmp, wav):
                if os.path.exists(tmp_p):
                    os.remove(tmp_p)
        print(f'\nmotion video -> {out} ({dur_s:.1f}s)')
        print(f'verify -> duration: {dur_s:.1f}s | max_volume: {peak_db:.1f} dB | {vol_st}')
        if a.publish_pack:
            segs = [{'t0': b['t0'], 'dur': b['dur'], 'text': b.get('say') or '', 'word_timings': b.get('word_timings')} for b in st['_states']]
            pp = export_publish_pack(out, title=str(st.get('title') or name), segments=segs, handle=st.get('handle'), total_duration=dur_s)
            print('publish pack ->', ', '.join(sorted(pp.keys())))
        return
    resize_to = size if a.fast else None
    start_f = int(t_range[0] * a.fps) if t_range else 0
    end_f = int(t_range[1] * a.fps) if t_range else int(st['_len'] * a.fps)
    frame_indices = list(range(start_f, max(start_f + 1, end_f)))
    total = len(frame_indices)
    workers = a.workers if a.workers > 0 else min(os.cpu_count() or 2, 6)
    ff_exe = voice.ffmpeg_bin()
    v_enc = build_video_encode_args(ff_exe, fast=bool(a.fast), fps=float(a.fps), hwaccel=bool(a.hwaccel))
    print(f'rendering {total} frames ({dur_s:.1f}s at {a.fps} fps, {workers} workers, {v_enc[1]})...')
    render_out = out
    temporary_dir = None
    if a.shared_timeline:
        temporary_dir = tempfile.TemporaryDirectory(prefix='allskill-mapdocs-source-')
        render_out = os.path.join(temporary_dir.name, 'mapdocs-render.mp4')
    ff = subprocess.Popen([ff_exe, '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                           '-s', f'{size[0]}x{size[1]}', '-r', str(a.fps), '-i', '-', '-i', wav,
                           *v_enc, '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', render_out],
                          stdin=subprocess.PIPE)
    if workers > 1 and total >= 30:
        from concurrent.futures import ProcessPoolExecutor
        st_lite = dict(st)
        st_lite['_states'] = [{k: v for k, v in b.items() if k != '_pcm'} for b in st['_states']]
        with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker, initargs=(st_lite, a.fps, resize_to)) as ex:
            for i, raw in enumerate(ex.map(_render_frame, frame_indices, chunksize=6)):
                ff.stdin.write(raw)
                if i % 60 == 0:
                    print(f'\rframe {i}/{total}', end='', flush=True)
    else:
        for i, fi in enumerate(frame_indices):
            im = r.frame(fi / a.fps)
            if a.fast:
                im = im.resize(size, Image.BILINEAR)
            ff.stdin.write(im.tobytes())
            if i % 60 == 0:
                print(f'\rframe {i}/{total}', end='', flush=True)
    ff.stdin.close()
    ff.wait()
    os.remove(wav)
    if ff.returncode:
        if temporary_dir:
            temporary_dir.cleanup()
        raise SystemExit('ffmpeg failed')
    print(f'\nvideo -> {render_out} ({dur_s:.1f}s)')
    print(f'verify -> duration: {dur_s:.1f}s | max_volume: {peak_db:.1f} dB | {vol_st}')
    if a.publish_pack and not a.shared_timeline:
        segs = [{'t0': b['t0'], 'dur': b['dur'], 'text': b.get('say') or '', 'word_timings': b.get('word_timings')} for b in st['_states']]
        pp = export_publish_pack(render_out, title=str(st.get('title') or name), segments=segs, handle=st.get('handle'), total_duration=dur_s)
        print('publish pack ->', ', '.join(sorted(pp.keys())))
    if a.shared_timeline:
        try:
            width, height = size
            frame_count = int(st['_len'] * a.fps)
            export_rendered_skill(
                'mapdocs', name,
                render_out, out, frame_count / a.fps, width, height, a.fps,
            )
            print(f'shared timeline -> {out}')
        finally:
            temporary_dir.cleanup()


if __name__ == '__main__':
    main()
