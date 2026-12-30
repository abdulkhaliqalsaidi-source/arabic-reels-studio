#!/usr/bin/env python3
"""Money-mindset stickman video renderer.

  python3 engine/render.py examples/plant-vs-spend.json            -> MP4 (1080x1920, 30 fps)
  python3 engine/render.py story.json --still 9.5                   -> one PNG frame at 9.5 s
  python3 engine/render.py story.json --fast                        -> quick 540x960 preview
  python3 engine/render.py story.json --voice free                  -> override the voice provider

A story is a list of beats. Each beat changes the scene (poses, props, lights, labels);
numbers glide from the last beat to the new one, so the world grows on screen.
See reference/story-format.md for every field.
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
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import draw as D  # noqa: E402
import sfx  # noqa: E402
import voice  # noqa: E402
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
from allskill_core.broadcast_cli import add_broadcast_args, render_with_broadcast_args  # noqa: E402
from allskill_core.io import deep_merge, load_json  # noqa: E402
from allskill_core.rendering import TimelineRenderer  # noqa: E402
from allskill_core.scene_adapters import mony_to_scene_project  # noqa: E402
from allskill_core.skill_adapter import export_rendered_skill  # noqa: E402

W, H, G = D.W, D.H, D.GROUND
RATE = sfx.RATE
SIDES = ('left', 'right')
NUM_PROPS = ('tree', 'fruit', 'pile', 'bars', 'debt', 'jar', 'bills', 'bags', 'chart', 'wallet')
FLAG_PROPS = ('tv', 'car', 'hammock', 'phone', 'card', 'hourglass')
OFFS = {'tree': -150, 'pile': 100, 'bars': 100, 'debt': -120, 'jar': 105, 'tv': -150, 'car': -150, 'bills': -70,
        'bags': 90, 'card': -115, 'chart': 155, 'wallet': 95, 'hourglass': -125}
DEFAULT_SIDE = {
    'left': {'x': 290, 'face': 1, 'pose': 'stand', 'expr': 'none', 'tone': 'white', 'show': True, 'props': {}, 'flow': 'none', 'sign': '', 'at': {}},
    'right': {'x': 790, 'face': -1, 'pose': 'stand', 'expr': 'none', 'tone': 'white', 'show': True, 'props': {}, 'flow': 'none', 'sign': '', 'at': {}},
}


def ease(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def merge(base, new):
    return deep_merge(base, new)


# ------------------------------------------------------------------ load
def load_brand(story_dir, brand_path=None):
    """Load optional brand.json defaults (story dir -> skill root, or explicit path)."""
    skill_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [brand_path] if brand_path else [
        os.path.join(story_dir, 'brand.json'),
        os.path.join(skill_root, 'brand.json'),
    ]
    for p in candidates:
        if p and os.path.exists(p):
            return load_json(p)
    return {}


def load(path, voice_override=None, music_override=None, brand_path=None, theme_override=None):
    st = load_json(path)
    st['_path'] = os.path.abspath(path)
    st['_dir'] = os.path.dirname(st['_path'])
    if st.get('use_brand', True) and brand_path != 'none':
        br = load_brand(st['_dir'], None if brand_path in (None, 'auto') else brand_path)
        for k in ('font', 'handle', 'karaoke', 'endcard', 'end_text', 'end_accent', 'theme'):
            if k not in st and k in br:
                st[k] = br[k]
        if 'narrator' in br:
            st['narrator'] = merge(br['narrator'], st.get('narrator', {}))
    st['voice'] = voice_override or st.get('voice', 'none')
    st.setdefault('stage', 'street')
    st['theme'] = theme_override or st.get('theme', 'dark')
    th = D.THEMES.get(st['theme'], D.THEMES['dark'])
    st['music'] = music_override if music_override is not None else st.get('music', 'calm')
    cur = {'left': copy.deepcopy(DEFAULT_SIDE['left']), 'right': copy.deepcopy(DEFAULT_SIDE['right']),
           'lights': {}, 'cam': {}, 'storm': 0, 'crowd': 0,
           'label': '', 'quote': '', 'title': [], 'tag': '', 'badge': '', 'say': '', 'tts': '', 'shake': False, 'end': False}
    for side in SIDES:
        cur[side]['tone'] = th['actor']
        cur[side] = merge(cur[side], st.get('cast', {}).get(side, {}))
    states = []
    for b in st['beats']:
        nxt = copy.deepcopy(cur)
        nxt['say'] = ''
        nxt['tts'] = ''
        nxt['badge'] = ''
        nxt['sfx'] = []
        nxt['shake'] = False
        for k, v in b.items():
            if k in SIDES:
                nxt[k] = merge(nxt[k], v)
            elif k in ('lights', 'cam'):
                nxt[k] = merge(nxt[k], v)
            else:
                nxt[k] = v
        nxt['dur'] = float(b.get('dur', 3.0))
        states.append(nxt)
        cur = nxt
    st['_states'] = states
    st['_ar'] = st.get('lang') == 'ar' or any(
        D.has_arabic(b.get(k, ''))
        for b in states for k in ('label', 'tag', 'quote', 'say', 'tts')
    ) or any(
        D.has_arabic(ln) for b in states for ln in (b.get('title') or [])
    ) or any(
        D.has_arabic(b[s].get('sign', '')) for b in states for s in SIDES
    )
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
    from allskill_core.voice_compat import (
        compute_mouth_envelope,
        load_or_estimate_word_timings,
        synthesize_lines_parallel,
    )

    cache = os.path.join(st['_dir'], '.voice-cache')
    narr = dict(st.get('narrator', {}))
    if voice_preset:
        narr[prov] = voice_preset
    member = {'voice': narr}
    lang = 'ar' if st.get('_ar') else 'en'
    # Deterministic variety per story when narrator voice is "auto"
    slot = sum(ord(ch) for ch in os.path.basename(st.get('_path', ''))) % 6
    tasks = []
    n = 0
    for idx, b in enumerate(st['_states']):
        spoken = b.get('tts') or b.get('say')
        if not spoken:
            continue
        n += 1
        src = os.path.join(st['_dir'], 'voices', f'line{n:02d}.mp3') if prov == 'files' else None
        if prov == 'files' and not os.path.exists(src):
            raise SystemExit(f'Missing {src} (files mode needs one recording per "say" line).')
        v = (voice.voice_for(prov, member, slot, lang=lang, beat=b) if prov != 'files'
             else {'id': '', 'cartoon': 1.0, 'speed': float(b.get('speed', narr.get('speed', 1.0)))})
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
        mouth = compute_mouth_envelope(pcm, sample_rate=RATE, fps=30)
        return idx, pcm, timings, mouth

    for idx, pcm, timings, mouth in synthesize_lines_parallel(tasks, _synth_one, max_workers=tts_workers):
        b = st['_states'][idx]
        b['_pcm'] = pcm
        b['_speech_dur'] = len(pcm) / RATE
        if timings:
            b['word_timings'] = timings
        if mouth:
            b['mouth'] = mouth
        b['dur'] = max(b['dur'], b['_speech_dur'] + 0.7)


def timeline(st):
    t = 0.0
    for b in st['_states']:
        b['t0'] = t
        t += b['dur']
    st['_end_beats'] = t
    st['_card'] = 1.6 if (st.get('endcard') and st.get('handle')) else 0.0
    st['_len'] = t + st['_card']


# ------------------------------------------------------------------ state at time t
def num(prev, cur, key, u):
    a, b = float(prev.get(key, 0) or 0), float(cur.get(key, 0) or 0)
    return a + (b - a) * u


def scene_at(st, t):
    S = st['_states']
    i = 0
    while i + 1 < len(S) and S[i + 1]['t0'] <= t:
        i += 1
    cur = S[i]
    prev = S[i - 1] if i > 0 else cur
    lt = t - cur['t0']
    u = ease(lt / float(cur.get('ease', 1.1)))
    out = {'i': i, 'cur': cur, 'prev': prev, 'lt': lt, 'u': u}
    lights = {}
    for k in set(prev['lights']) | set(cur['lights']):
        lights[k] = num(prev['lights'], cur['lights'], k, u)
    out['lights'] = lights
    out['storm'] = num(prev, cur, 'storm', u)
    out['crowd'] = cur.get('crowd', 0)
    out['crowd_a'] = num(prev, cur, 'crowd', u)
    for side in SIDES:
        p, c = prev[side], cur[side]
        s = {'x': num(p, c, 'x', u), 'face': c['face'], 'tone': c['tone'], 'show': c['show'], 'flow': c['flow'],
             'sign': c['sign'], 'signc': c.get('signc'), 'pose': c['pose'], 'ppose': p['pose'],
             'expr': c.get('expr', 'none'), 'at': c.get('at', {})}
        s['props'] = {k: num(p['props'], c['props'], k, u) for k in NUM_PROPS}
        for k in FLAG_PROPS:
            s['props'][k] = c['props'].get(k, 0)
        s['pu'] = ease(lt / 0.55)
        out[side] = s
    return out


# ------------------------------------------------------------------ text
def parse_tokens(line):
    """'*TRIPS* VS ^GOLD^' -> [('TRIPS','red'),(' VS ','white'),('GOLD','gold')]"""
    out, buf, col = [], '', 'white'
    i = 0
    while i < len(line):
        ch = line[i]
        if ch in D.TOK:
            if buf:
                out.append((buf, col))
            buf = ''
            col = D.TOK[ch] if col == 'white' else 'white'
        else:
            buf += ch
        i += 1
    if buf:
        out.append((buf, col))
    return out


def fit_font(name, size, lines, maxw, arabic=False, family=None, min_size=24):
    """Shrink font size if any line exceeds maxw so long titles/quotes never clip."""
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


def draw_line(pen, y, line, f, alpha=255, spacing=0, default_col='white', light=False, stroke_w=0):
    parts = parse_tokens(line)
    rtl = D.has_arabic(line)
    if rtl:
        parts = [(D.shape_text(s, rtl=True), c) for s, c in reversed(parts)]
    widths = [f.getlength(s) / D.K for s, _ in parts]
    x = W / 2 - sum(widths) / 2
    sf = (248, 244, 236) if light else (8, 10, 14)
    for (s, c), w in zip(parts, widths):
        if c == 'white':
            col = default_col
        elif light and c == 'gold':
            col = (186, 120, 12)  # deeper amber for crisp contrast on light paper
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


def text_layer(pen, st, sc, t):
    cur, prev, lt = sc['cur'], sc['prev'], sc['lt']
    fam = st.get('font')
    th = D.THEMES.get(st.get('theme', 'dark'), D.THEMES['dark'])
    txt_col, muted_col, is_light = th['text'], th['muted'], th['light']

    def fade(key):
        if sc['i'] > 0 and cur.get(key) == prev.get(key):
            return 255
        return int(255 * ease(lt / 0.45))

    title = cur.get('title') or []
    y = 160
    if cur.get('tag'):
        is_ar = D.has_arabic(cur['tag'])
        f = D.font('mono', (24 if is_ar else 22) * D.K, arabic=is_ar, family=fam)
        disp = D.shape_text(cur['tag'], rtl=True) if is_ar else cur['tag']
        w = f.getlength(disp) / D.K + 40
        a = fade('tag')
        pen.rect([W / 2 - w / 2, y - 22, W / 2 + w / 2, y + 22], outline=muted_col, w=3, r=22, alpha=a)
        pen.text((W / 2, y), disp, f, txt_col if is_light else (200, 200, 206), alpha=a, shaped=is_ar)
        y += 80
    if title:
        is_ar = any(D.has_arabic(ln) for ln in title)
        f = fit_font('mono', 66 if is_ar else 70, title, 960, arabic=is_ar, family=fam, min_size=36)
        a = fade('title')
        step = 102 if is_ar else 92
        for ln in title:
            draw_line(pen, y, ln, f, a, default_col=txt_col, light=is_light)
            y += step
        y += 20
    if cur.get('label'):
        is_ar = D.has_arabic(cur['label'])
        f = D.font('mono', (34 if is_ar else 30) * D.K, arabic=is_ar, family=fam)
        pen.text((W / 2, max(y, 210)), cur['label'], f, muted_col, alpha=fade('label'), spacing=0 if is_ar else 10)
        y = max(y, 210) + 52
    if cur.get('badge'):
        btxt = str(cur['badge'])
        b_ar = D.has_arabic(btxt)
        a = int(255 * ease(lt / 0.25))
        fb = D.font('black', (46 if b_ar else 52) * D.K, arabic=b_ar, family=fam)
        disp_b = D.shape_text(btxt, rtl=True) if b_ar else btxt
        bw = max(96, fb.getlength(disp_b) / D.K + 48)
        by = max(y + 34, 430)
        accent = cur.get('badge_col') or th['accent']
        pen.rect([W / 2 - bw / 2, by - 46, W / 2 + bw / 2, by + 46], fill=accent, r=46, alpha=a)
        pen.text((W / 2, by), disp_b, fb, (255, 255, 255) if accent == 'red' else (14, 14, 18), alpha=a, shaped=b_ar)
    if cur.get('quote'):
        is_ar = D.has_arabic(cur['quote'])
        lines = cur['quote'].split('\n')
        f = fit_font('italic', 56 if is_ar else 62, lines, 960, arabic=is_ar, family=fam, min_size=32)
        a = fade('quote')
        qy = cur.get('quote_y', 1420)
        step = 92 if is_ar else 82
        for k, ln in enumerate(lines):
            draw_line(pen, qy + k * step, ln, f, a, default_col=txt_col, light=is_light)
    if cur.get('say') and st.get('captions', True) and not cur.get('quote'):
        is_ar = D.has_arabic(cur['say'])
        f = D.font('black', (44 if is_ar else 46) * D.K, arabic=is_ar, family=fam)
        a = int(255 * ease(lt / 0.3))
        step = 70 if is_ar else 62
        wrapped = wrap(cur['say'], f, 900)[:3]
        sy = cur.get('say_y', 1600)
        karaoke = bool(cur.get('karaoke', st.get('karaoke', False)))
        if karaoke and wrapped:
            all_words = [w for ln in wrapped for w in ln.split()]
            s_dur = float(cur.get('_speech_dur') or max(0.8, cur['dur'] - 0.6))
            prog = max(0.0, min(0.999, (lt - 0.22) / max(0.2, s_dur)))
            active_idx = int(prog * len(all_words)) if all_words else -1
            w_cursor = 0
            for k, ln in enumerate(wrapped):
                wds = ln.split()
                marked = []
                for wd in wds:
                    if w_cursor == active_idx and not any(ch in wd for ch in D.TOK):
                        marked.append(f'^{wd}^')
                    else:
                        marked.append(wd)
                    w_cursor += 1
                draw_line(pen, sy + k * step, ' '.join(marked), f, a, default_col=txt_col, light=is_light, stroke_w=4)
        else:
            for k, ln in enumerate(wrapped):
                draw_line(pen, sy + k * step, ln, f, a, default_col=txt_col, light=is_light, stroke_w=4)
    if st.get('handle'):
        is_ar = D.has_arabic(st['handle'])
        pen.text((W / 2, 1790), st['handle'], D.font('mono', 22 * D.K, arabic=is_ar, family=fam), th['handle'])


# ------------------------------------------------------------------ renderer
class Renderer:
    def __init__(self, st):
        self.st = st
        self.th = D.THEMES.get(st.get('theme', 'dark'), D.THEMES['dark'])
        self.base = D.stage_base(st['stage'], st.get('seed', 1), st.get('theme', 'dark'))
        self.lights = D.Lights(st['stage'])
        self.events = []  # (time, sound) for coin landings etc.
        self._plan_coins()

    # coins that fly between people and props, planned once so audio matches video
    def _plan_coins(self):
        self.coins = []
        for b in self.st['_states']:
            for side in SIDES:
                flow = b[side].get('flow', 'none')
                if flow == 'none':
                    continue
                rate = float(b[side].get('rate', 0.5))
                k = 0
                while True:
                    ts = b['t0'] + 0.35 + k * rate
                    if ts > b['t0'] + b['dur'] - 0.7:
                        break
                    self.coins.append({'t': ts, 'side': side, 'flow': flow, 'beat': b, 'k': k})
                    snd = {'save': 'coin', 'harvest': 'coin', 'payday': 'coin', 'spend': 'pop'}.get(flow)
                    self.events.append((ts + (0.75 if flow != 'spend' else 0.05), snd, 0.14 if flow == 'spend' else 0.20))
                    k += 1

    def anchors(self, sc, side):
        s = sc[side]
        x, f = s['x'], s['face']
        at = lambda k: x + s['at'].get(k, OFFS.get(k, 0)) * f  # noqa: E731
        return at

    def target(self, sc, side, flow):
        s = sc[side]
        at = self.anchors(sc, side)
        if flow in ('save', 'harvest'):
            for k in ('pile', 'bars', 'jar'):
                if s['props'].get(k, 0) > 0 or sc['cur'][side]['props'].get(k, 0):
                    return at(k), G - 40 - (min(60, s['props'].get('pile', 0)) ** 0.5) * 9
            if s['props'].get('tree', 0) > 0 or sc['cur'][side]['props'].get('tree', 0):
                return at('tree'), G - 90
            return at('pile'), G - 20
        if flow == 'spend':
            return s['x'] - 60 * s['face'] + 40, 360
        return s['x'] + 40 * s['face'], G - 170

    def end_card(self, ct):
        st = self.st
        th = self.th
        is_light = th['light']
        img = Image.new('RGB', (W, H), th['card_bg'])
        accent = st.get('end_accent', th['accent'])
        # Layered ambient glow + subtle architectural background texture
        if not is_light:
            img = D.ImageChops.add(img, D._glow(W / 2, H * 0.44, 520, accent, 0.24))
            img = D.ImageChops.add(img, D._glow(W / 2, H * 0.62, 360, 'blue' if accent == 'gold' else 'gold', 0.10))
        pen = D.Pen()
        u = ease(ct / 0.38)
        u2 = ease((ct - 0.14) / 0.35)
        a = int(255 * u)
        a2 = int(255 * u2)
        dy = (1.0 - u) * 32.0
        fam = st.get('font')
        # Subtle grid + outer corner frame brackets
        if th.get('grid'):
            for gx in range(0, W, 72):
                pen.line([(gx, 0), (gx, H)], th['grid'], 1.2, alpha=110)
            for gy in range(0, H, 72):
                pen.line([(0, gy), (W, gy)], th['grid'], 1.2, alpha=110)
        # Decorative corner accents
        m, bl = 64, 54
        bc = accent
        for cx, cy, sx, sy in ((m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)):
            pen.line([(cx, cy + sy * bl), (cx, cy), (cx + sx * bl, cy)], bc, 4, alpha=int(150 * u))

        # Main elevated card container
        cx0, cy0, cx1, cy1 = 104, 495 + dy, W - 104, 1385 + dy
        card_fill = (252, 249, 242) if is_light else (16, 20, 30)
        card_ol = accent if not is_light else (196, 186, 170)
        pen.rect([cx0, cy0, cx1, cy1], fill=card_fill, outline=card_ol, w=3, r=44, alpha=int(235 * u))
        # Subtle inner top highlight line
        pen.line([(cx0 + 80, cy0 + 4), (cx1 - 80, cy0 + 4)], accent, 4, alpha=int(210 * u))

        # Emblem badge at top of card (coin + rising chart icon inside glowing ring)
        ex, ey = W / 2, cy0 + 135
        pen.circle(ex, ey, 76, fill=(24, 28, 40) if not is_light else (240, 234, 222), outline=accent, w=5, alpha=a)
        pen.circle(ex, ey, 58, outline=th['muted'], w=2, alpha=int(130 * u))
        # Mini rising wealth chart inside emblem
        pen.line([(ex - 30, ey + 20), (ex - 8, ey - 2), (ex + 8, ey + 8), (ex + 30, ey - 22)], accent, 7, alpha=a)
        pen.circle(ex + 30, ey - 22, 6, fill='green' if is_light else 'yellow', alpha=a)
        if 0.15 < ct < 0.85:
            su = (ct - 0.15) / 0.7
            D.sparkle(pen, ex + 82, ey - 58, su)
            D.sparkle(pen, ex - 84, ey + 44, su)

        # Eyebrow tag
        eyebrow = st.get('end_tag') or ('محتوى مالي يومي' if st.get('_ar') else 'DAILY MONEY MINDSET')
        eb_ar = D.has_arabic(eyebrow)
        f_eb = D.font('mono', (24 if eb_ar else 22) * D.K, arabic=eb_ar, family=fam)
        disp_eb = D.shape_text(eyebrow, rtl=True) if eb_ar else eyebrow
        eb_w = f_eb.getlength(disp_eb) / D.K + 48
        ey_y = cy0 + 258
        pen.rect([W / 2 - eb_w / 2, ey_y - 24, W / 2 + eb_w / 2, ey_y + 24],
                 fill=(24, 30, 44) if not is_light else (238, 231, 218), outline=accent, w=2, r=24, alpha=a)
        pen.text((W / 2, ey_y), disp_eb, f_eb, accent if not is_light else (180, 114, 12), alpha=a, shaped=eb_ar)

        # Main CTA headline
        cta = st.get('end_text') or ('تابع للمزيد من النصائح المالية' if st.get('_ar') else 'FOLLOW FOR MORE')
        cta_ar = D.has_arabic(cta)
        f_cta = fit_font('black', 54 if cta_ar else 58, [cta], 780, arabic=cta_ar, family=fam, min_size=34)
        pen.text((W / 2, cy0 + 365), cta, f_cta, th['text'], alpha=a)

        # Short decorative divider
        pen.line([(W / 2 - 90, cy0 + 442), (W / 2 + 90, cy0 + 442)], accent, 4, alpha=int(190 * u))

        # Sleek Handle Pill with verified check icon
        h_txt = st['handle']
        h_ar = D.has_arabic(h_txt)
        f_h = fit_font('mono', 40 if h_ar else 36, [h_txt], 640, arabic=h_ar, family=fam, min_size=24)
        disp_h = D.shape_text(h_txt, rtl=True) if h_ar else h_txt
        pw = max(460, f_h.getlength(disp_h) / D.K + 130)
        hy = cy0 + 545
        btn_fg = (255, 255, 255) if accent == 'red' else (14, 16, 22)
        pen.rect([W / 2 - pw / 2, hy - 50, W / 2 + pw / 2, hy + 50], fill=accent, r=50, alpha=a)
        # Small verified badge circle on the left side of the pill
        vx = W / 2 - pw / 2 + 46
        pen.circle(vx, hy, 20, fill=btn_fg, alpha=a)
        pen.line([(vx - 8, hy + 1), (vx - 2, hy + 8), (vx + 9, hy - 7)], accent, 4, alpha=a)
        pen.text((W / 2 + 16, hy), disp_h, f_h, btn_fg, alpha=a, shaped=h_ar)

        # Bottom 3 engagement action chips (Save / Comment / Follow)
        chips = [('حفظ', 'gold'), ('تعليق', 'cyan'), ('إعجاب', 'red')] if st.get('_ar') else [('SAVE', 'gold'), ('COMMENT', 'cyan'), ('LIKE', 'red')]
        f_ch = D.font('mono', 24 * D.K, arabic=st.get('_ar', False), family=fam)
        chy = cy0 + 735
        for idx, (lbl, ccol) in enumerate(chips):
            chx = W / 2 + (idx - 1) * 230
            pen.rect([chx - 94, chy - 36, chx + 94, chy + 36],
                     fill=(22, 26, 38) if not is_light else (240, 234, 222),
                     outline=th['pill_ol'], w=2, r=36, alpha=a2)
            pen.circle(chx - 56, chy, 10, fill=ccol, alpha=a2)
            disp_c = D.shape_text(lbl, rtl=True) if st.get('_ar') else lbl
            pen.text((chx + 14, chy), disp_c, f_ch, th['text'], alpha=a2, shaped=st.get('_ar', False))

        ov = pen.done()
        img.paste(ov, (0, 0), ov)
        return img

    def frame(self, t, include_text=True):
        st = self.st
        if st.get('_card', 0) > 0 and t >= st['_end_beats']:
            return self.end_card(t - st['_end_beats'])
        sc = scene_at(st, t)
        img = self.base.copy()
        lv = dict(sc['lights'])
        storm = sc['storm']
        if storm > 0.05:
            lv = {k: v * (1 - 0.6 * storm) for k, v in lv.items()}
        if not self.th['light']:
            img = self.lights.apply(img, lv, t)
        pen = D.Pen()
        if lv.get('moon', 0) > 0.05:
            pen.circle(170, 300, 26, fill=(210, 210, 222), alpha=int(255 * min(1, lv['moon'])))
            pen.circle(162, 292, 6, fill=(180, 180, 194), alpha=int(255 * min(1, lv['moon'])))
        if storm > 0.05:
            a = int(255 * min(1, storm))
            D.cloud(pen, 330, 400, 1.2, a)
            D.rain(pen, 0, 620, 440, t, int(190 * min(1, storm)))
            if sc['cur'].get('lightning') and 0.2 < sc['lt'] < 0.32:
                img = Image.blend(img, Image.new('RGB', (W, H), (60, 60, 80)), 0.5)
        # crowd of gray party people around the left person
        n = int(round(sc['crowd_a']))
        lx = sc['left']['x']
        for k in range(n):
            ox = (-1) ** k * (70 + 55 * (k // 2))
            ph = t * 2.2 + k * 1.7
            pose = D.pose_at('dance', ph / 2.2)
            D.stickman(pen, lx + ox, pose, face=1 if ox < 0 else -1, tone='gray', scale=0.95, alpha=235)
        for side in SIDES:
            self.draw_side(pen, sc, side, t)
        self.draw_coins(pen, sc, t)
        ov = pen.done()
        img.paste(ov, (0, 0), ov)
        # Cinematic camera (zoom / focus / push-in / shake) applied to stage+actors before sharp text overlay
        cur_cam, prev_cam = sc['cur'].get('cam') or {}, sc['prev'].get('cam') or {}
        z0 = float(prev_cam.get('zoom', 1.0))
        z1 = float(cur_cam.get('zoom', 1.0))
        push = float(cur_cam.get('push', 0.0)) * min(1.0, sc['lt'] / max(0.1, sc['cur']['dur']))
        zoom = z0 + (z1 - z0) * sc['u'] + push
        shake = cur_cam.get('shake') or sc['cur'].get('shake')
        ox = oy = 0.0
        if shake and sc['lt'] < 0.6:
            amp = (10.0 if shake is True else float(shake) * 10.0) * (1.0 - sc['lt'] / 0.6)
            ox = math.sin(t * 70.0) * amp
            oy = math.cos(t * 83.0) * amp * 0.7
        if zoom > 1.002 or abs(ox) > 0.3 or abs(oy) > 0.3:
            focus = cur_cam.get('focus', 'center')
            fx = sc['left']['x'] if focus == 'left' else (sc['right']['x'] if focus == 'right' else W / 2)
            fy = G - 180
            z = max(1.0, zoom)
            cw, ch = W / z, H / z
            x0 = max(0.0, min(W - cw, fx - cw / 2 + ox))
            y0 = max(0.0, min(H - ch, fy - ch / 2 + oy))
            img = img.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.BILINEAR)
        if include_text:
            tpen = D.Pen()
            text_layer(tpen, st, sc, t)
            tov = tpen.done()
            img.paste(tov, (0, 0), tov)
        return img

    def draw_side(self, pen, sc, side, t):
        s = sc[side]
        at = self.anchors(sc, side)
        P = s['props']
        ff = D.font
        is_ar = self.st.get('_ar', False)
        fam = self.st.get('font')
        if P['tree'] > 0.01:
            D.tree(pen, at('tree'), P['tree'], P['fruit'], t)
        if P['tv']:
            D.tv(pen, at('tv'), t)
        if P['car']:
            D.car(pen, at('car'), 'gray' if P['car'] != 'owned' else (150, 150, 160))
        if P['debt'] > 0.02:
            D.debt_bag(pen, at('debt'), min(1.6, P['debt']), ff, arabic=is_ar, family=fam)
        if P['bills'] >= 1:
            D.bills(pen, at('bills'), P['bills'], ff, arabic=is_ar, family=fam)
        if P['jar'] > 0.01:
            D.jar(pen, at('jar'), P['jar'])
        if P['pile'] >= 1:
            D.pile(pen, at('pile'), P['pile'])
        if P['bars'] >= 1:
            D.pile(pen, at('bars'), P['bars'], 'bars')
        if P['bags'] >= 1:
            D.bags(pen, at('bags'), int(P['bags']))
        if P['card']:
            D.card(pen, at('card'), 'gold' if P['card'] == 'gold' else 'debt', t)
        if abs(P['chart']) >= 0.02:
            D.chart(pen, at('chart'), P['chart'], t)
        if P['wallet'] > 0.02:
            D.wallet(pen, at('wallet'), P['wallet'])
        if P['hourglass']:
            D.hourglass(pen, at('hourglass'), t)
        if not s['show']:
            return
        if P['hammock']:
            D.hammock(pen, at('tree'), s['x'], s['tone'], s['face'])
        else:
            pa = D.pose_at(s['ppose'], t)
            pb = D.pose_at(s['pose'], t)
            pose = D.blend(pa, pb, s['pu'])
            bob = math.sin(t * 2.0 + (0 if side == 'left' else 1.3)) * 2.5
            D.stickman(pen, s['x'], pose, face=s['face'], tone=s['tone'], bob=bob, expr=s.get('expr', 'none'))
            if P['phone']:
                hx = s['x'] + pose['ah'][0] * s['face']
                hy = G + pose['ah'][1]
                pen.rect([hx - 12, hy - 22, hx + 12, hy + 18], fill=(30, 40, 60), outline=(150, 190, 255), w=3, r=4)
        D.sign(pen, s['x'] if not P['hammock'] else (s['x'] + at('tree')) / 2, s['sign'], ff,
               s.get('signc') or ('red' if side == 'left' else ('gold' if not self.th['light'] else 'green')),
               family=fam, bg=self.th['pill_bg'])

    def draw_coins(self, pen, sc, t):
        for c in self.coins:
            u = (t - c['t']) / 0.8
            if not 0 <= u <= 1:
                continue
            side, flow = c['side'], c['flow']
            s = sc[side]
            pose = D.pose_at(s['pose'], t)
            hand = (s['x'] + pose['ah'][0] * s['face'], G + pose['ah'][1])
            if flow == 'payday':
                p0, p2 = (hand[0] + (c['k'] % 3 - 1) * 30, 200), hand
            elif flow == 'harvest':
                at = self.anchors(sc, side)
                tx = at('tree')
                h = 90 + 400 * s['props']['tree']
                R = 60 + 115 * s['props']['tree']
                p0 = (tx + ((c['k'] * 37) % 100 - 50) / 100 * R, G - 82 - h - R * 0.2)
                p2 = self.target(sc, side, 'save')
            else:
                p0, p2 = hand, self.target(sc, side, flow)
            mid = ((p0[0] + p2[0]) / 2, min(p0[1], p2[1]) - (160 if flow != 'payday' else 0))
            x = (1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * mid[0] + u * u * p2[0]
            y = (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * mid[1] + u * u * p2[1]
            if flow == 'spend':
                a = int(255 * (1 - u) ** 0.6)
                D.coin_icon(pen, x, y, 14, a, spin=t * 9)
                if u > 0.7:
                    D.sparkle(pen, x, y, (u - 0.7) / 0.3)
            else:
                D.coin_icon(pen, x, y, 14, 255, spin=t * 9)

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

        # Build music bed (built-in mood or external royalty-free audio file)
        music_src = st.get('music', 'calm')
        bed = None
        if music_src and music_src != 'none':
            if isinstance(music_src, str) and os.path.exists(music_src):
                raw_bed = decode(music_src)
                if len(raw_bed):
                    reps = int(math.ceil(n / len(raw_bed)))
                    bed = np.tile(raw_bed, reps)[:n] * 0.28
            else:
                bed = (1.5 * sfx.music(st['_len'] + 0.5, music_src)[:n]).astype(np.float32)
        if bed is not None and len(bed):
            # Smooth auto-ducking under voice-over lines
            duck = np.ones(n, dtype=np.float32)
            fade_in = int(0.12 * RATE)
            fade_out = int(0.18 * RATE)
            low = 0.34
            for b in st['_states']:
                if b.get('_pcm') is None:
                    continue
                i0 = max(0, int((b['t0'] + 0.25) * RATE))
                i1 = min(n, i0 + len(b['_pcm']))
                duck[i0:i1] = np.minimum(duck[i0:i1], low)
                if i0 > 0:
                    a = max(0, i0 - fade_in)
                    duck[a:i0] = np.minimum(duck[a:i0], np.linspace(1.0, low, i0 - a, dtype=np.float32))
                if i1 < n:
                    c = min(n, i1 + fade_out)
                    duck[i1:c] = np.minimum(duck[i1:c], np.linspace(low, 1.0, c - i1, dtype=np.float32))
            # Gentle tail fade-out on the last 0.45s
            tail = min(n, int(0.45 * RATE))
            duck[n - tail:] *= np.linspace(1.0, 0.0, tail, dtype=np.float32)
            mix += bed[:n] * duck

        for t, name, g in self.events:
            put(sfx.get(name), t, g)
        for b in st['_states']:
            for name in b.get('sfx', []) or []:
                put(sfx.get(name), b['t0'] + 0.05)
            if b.get('storm', 0) > 0.3:
                put(sfx.rain(b['dur']) * min(1, b['storm']), b['t0'])
            if b.get('lightning'):
                put(sfx.get('thunder'), b['t0'] + 0.2)
            if b.get('_pcm') is not None:
                put(b['_pcm'], b['t0'] + 0.25, 1.0)
        if st.get('_card', 0) > 0:
            put(sfx.get('pop'), st['_end_beats'], 0.55)
        peak = float(np.max(np.abs(mix))) or 1.0
        mix = mix / max(1.0, peak / 0.89)
        return mix


def write_wav(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype('<i2')
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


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


def verify_video(path):
    """Run ffmpeg volumedetect + duration check on the rendered MP4."""
    proc = subprocess.run(
        [voice.ffmpeg_bin(), '-i', path, '-af', 'volumedetect', '-f', 'null', '-'],
        capture_output=True, text=True, encoding='utf8', errors='replace'
    )
    err = proc.stderr or ''
    m_dur = re.search(r'Duration:\s*(\d+):(\d+):([\d.]+)', err)
    dur_s = (int(m_dur.group(1)) * 3600 + int(m_dur.group(2)) * 60 + float(m_dur.group(3))) if m_dur else None
    m_vol = re.search(r'max_volume:\s*([-\d.]+)\s*dB', err)
    max_db = float(m_vol.group(1)) if m_vol else None
    dur_txt = f'{dur_s:.1f}s' if dur_s is not None else '?'
    vol_txt = f'{max_db:.1f} dB' if max_db is not None else '?'
    status = 'WARN (silent!)' if (max_db is not None and max_db <= -60.0) else 'OK'
    print(f'verify -> duration: {dur_txt} | max_volume: {vol_txt} | {status}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('story')
    ap.add_argument('--out')
    ap.add_argument('--pack', action='store_true', help='output cleanly to out/<name>/video.mp4')
    ap.add_argument('--still', type=float)
    ap.add_argument('--fast', action='store_true', help='540x960 preview, quicker')
    ap.add_argument('--voice', choices=['none', 'free', 'elevenlabs', 'openrouter', 'files'])
    ap.add_argument('--voice-preset', help='Arabic voice preset (hamed|hamdan|saleh|taim|laith|shakir|rami|zariyah|fatima|auto) or full voice ID')
    ap.add_argument('--audio-only', action='store_true', help='export only the mixed audio WAV in seconds to preview pronunciation before full render')
    ap.add_argument('--music', help='built-in mood (calm|hopeful|tense|none) or path to a royalty-free audio file')
    ap.add_argument('--theme', choices=['dark', 'paper', 'blueprint', 'emerald'], help='override visual color theme')
    ap.add_argument('--brand', help='path to brand.json, or "none" to disable brand defaults')
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--workers', type=int, default=0, help='parallel render workers (0 = auto, 1 = single process)')
    ap.add_argument('--shared-timeline', action='store_true',
                    help='finalize the financial story through the shared allskill_core timeline')
    ap.add_argument('--scene-timeline', action='store_true',
                    help='export scene-level editable assets and compose directly via allskill_core (no intermediate MP4)')
    ap.add_argument('--engine', choices=['pillow', 'motion'], default='pillow',
                    help='visual renderer: pillow (lightweight default) or motion (Revideo MIT Canvas2D motion graphics)')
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
            sample_t = b['t0'] + min(b['dur'] * 0.6, max(0.2, b['dur'] - 0.1))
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
            ec = r.end_card(0.6)
            if a.fast:
                ec = ec.resize(size, Image.BILINEAR)
            endcard_path = os.path.join(asset_dir, 'endcard.png')
            ec.save(endcard_path)
        project, assets = mony_to_scene_project(
            st, scene_assets, voice_assets=voice_assets or None, endcard_asset=endcard_path,
            width=size[0], height=size[1], fps=a.fps,
        )
        proj_path = a.export_project or os.path.join(asset_dir, 'project.json')
        os.makedirs(os.path.dirname(os.path.abspath(proj_path)), exist_ok=True)
        with open(proj_path, 'w', encoding='utf-8') as fh:
            json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
        result = render_with_broadcast_args(
            project, assets, out, a, asset_dir=asset_dir,
            accent_color=str(st.get('end_accent', '#27e0c4')),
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
    if a.out:
        out = a.out
    elif a.pack:
        out = os.path.join('out', name, 'video.mp4')
    else:
        out = base + '.mp4'
    from allskill_core.publish_pack import (
        build_video_encode_args,
        export_publish_pack,
        master_wav_broadcast,
        pcm_audio_summary,
    )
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
            '--skill', 'mony',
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
        temporary_dir = tempfile.TemporaryDirectory(prefix='allskill-mony-source-')
        render_out = os.path.join(temporary_dir.name, 'mony-render.mp4')
    ff = subprocess.Popen([ff_exe, '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                           '-s', f'{size[0]}x{size[1]}', '-r', str(a.fps), '-i', '-', '-i', wav,
                           *v_enc, '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', render_out], stdin=subprocess.PIPE)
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
            export_rendered_skill(
                'mony', name, render_out, out, int(st['_len'] * a.fps) / a.fps,
                width, height, a.fps,
            )
            print(f'shared timeline -> {out}')
        finally:
            temporary_dir.cleanup()


if __name__ == '__main__':
    main()
