#!/usr/bin/env python3
"""Stickman comedy skit renderer: skit JSON -> vertical 1080x1920 MP4, drawn 100% with code.

  python engine/render.py examples/tunnel-wifi.json                 # uses "voice" from the file
  python engine/render.py my-skit.json --voice free --out out/skit.mp4
  python engine/render.py my-skit.json --still 3.2 --out frame.png  # one frame, to check a look
  python engine/render.py my-skit.json --fast                       # quick draft (15 fps)

Needs: Python 3.9+, Pillow, numpy, ffmpeg. Free voice also needs `pip install edge-tts`.
"""
import argparse
import json
import math
import os
import random
import re
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
from allskill_core.arabic import has_arabic, shape_text  # noqa: E402
from allskill_core.broadcast_cli import add_broadcast_args, render_with_broadcast_args  # noqa: E402
from allskill_core.io import load_json  # noqa: E402
from allskill_core.rendering import TimelineRenderer  # noqa: E402
from allskill_core.scene_adapters import stickman_to_scene_project  # noqa: E402
from allskill_core.skill_adapter import export_rendered_skill  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import draw  # noqa: E402
import sfx  # noqa: E402
import voice  # noqa: E402

W, H, FLOOR = draw.W, draw.H, draw.FLOOR
RATE = voice.RATE
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, '..', 'fonts', 'Inter-Black.otf')
AR_FONT = os.path.join(HERE, '..', 'fonts', 'Cairo-Black.ttf')
FONT_MAP = {
    'inter': FONT,
    'cairo': AR_FONT,
    'tajawal': os.path.join(HERE, '..', 'fonts', 'Tajawal-Black.ttf'),
}
AR_FALLBACKS = [
    AR_FONT,
    FONT_MAP['tajawal'],
    r'C:\Windows\Fonts\arialbd.ttf',
    r'C:\Windows\Fonts\tahomabd.ttf',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
]
HILITE = ['#ff3b6b', '#27e0c4', '#ffd43b']
import functools


@functools.lru_cache(maxsize=256)
def font(size, arabic=False, family=None):
    candidates = []
    if family:
        mapped = FONT_MAP.get(family.lower(), family)
        candidates.append(mapped)
    candidates += AR_FALLBACKS if arabic else [FONT]
    layout_engine = ImageFont.Layout.BASIC if hasattr(ImageFont, 'Layout') else None
    for path in candidates:
        if path and os.path.exists(path):
            try:
                if layout_engine is not None:
                    return ImageFont.truetype(path, size, layout_engine=layout_engine)
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default(size)


# ------------------------------------------------------------------ skit loading

def load_brand(skit_dir, brand_path=None):
    skill_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [brand_path] if brand_path else [
        os.path.join(skit_dir, 'brand.json'),
        os.path.join(skill_root, 'brand.json'),
    ]
    for p in candidates:
        if p and os.path.exists(p):
            return load_json(p)
    return {}


def load(path, voice_override=None, brand_path=None):
    sk = load_json(path)
    sk['_path'] = os.path.abspath(path)
    sk['_dir'] = os.path.dirname(sk['_path'])
    if sk.get('use_brand', True) and brand_path != 'none':
        br = load_brand(sk['_dir'], None if brand_path in (None, 'auto') else brand_path)
        for k in ('font', 'handle', 'caption_box', 'endcard', 'end_text', 'end_tag', 'end_accent'):
            if k not in sk and k in br:
                sk[k] = br[k]
    sk['voice'] = voice_override or sk.get('voice', 'free')
    cast = sk['cast']
    names = list(cast)
    xs = {1: [540], 2: [300, 780], 3: [210, 540, 870]}.get(len(names), [200 + i * 680 / max(1, len(names) - 1) for i in range(len(names))])
    for i, n in enumerate(names):
        c = cast[n]
        # Older examples used `color` to mean the character's shirt color.
        # Keep that spelling readable while the documented fields stay explicit.
        if c.get('color') and not c.get('shirt'):
            c['shirt'] = c['color']
        c.setdefault('x', xs[i])
        c.setdefault('scale', 1.3)
        c.setdefault('facing', 1 if c['x'] < 540 else -1)
        c['slot'] = i
        c['face'], c['pose'] = c.get('face', 'normal'), c.get('pose', 'idle')
    for ln in sk['lines']:
        if ln['who'] not in cast:
            raise SystemExit(f"Line speaker '{ln['who']}' is not in cast {names}")
        words = ln['say'].split()
        ln['_words'] = [(w.replace('*', ''), w.startswith('*') or w.rstrip('?!.,؟،؛…"\'').endswith('*')) for w in words]
        ln['_tts'] = re.sub(r'\*', '', ln.get('tts') or ln['say'])
    sk['_ar'] = sk.get('lang') == 'ar' or any(has_arabic(ln['say']) for ln in sk['lines'])
    return sk


# ------------------------------------------------------------------ audio

def decode(path):
    out = subprocess.run([voice.ffmpeg_bin(), '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '1', '-ar', str(RATE), '-'],
                         check=True, capture_output=True).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def build_audio(sk, voice_preset=None, auto_diacritize=False, broadcast_audio=False, tts_workers=4):
    from allskill_core.audio_engine import polish_voice_pcm
    from allskill_core.voice_compat import compute_mouth_envelope, load_or_estimate_word_timings, synthesize_lines_parallel

    prov = sk['voice']
    cache = os.path.join(sk['_dir'], '.voice-cache')
    is_ar = bool(sk.get('_ar'))
    slot_off = sum(ord(ch) for ch in os.path.basename(sk.get('_path', ''))) % 4
    tasks = []
    for i, ln in enumerate(sk['lines']):
        if prov == 'none':
            ln['_pcm'] = None
            ln['_dur'] = 0.3 + 0.3 * len(ln['_words'])
            continue
        mem = dict(sk['cast'][ln['who']])
        if voice_preset:
            mv = dict(mem.get('voice', {}))
            mv[prov] = voice_preset
            mem['voice'] = mv
        v = voice.voice_for(prov, mem, mem['slot'] + slot_off, lang='ar' if is_ar else 'en', line=ln)
        src = os.path.join(sk['_dir'], 'voices', f'line{i + 1:02d}.mp3') if prov == 'files' else None
        if prov == 'files' and not os.path.exists(src):
            raise SystemExit(f'Missing {src} (files mode needs one recording per line).')
        tasks.append((i, ln, v, src))

    def _synth_one(item):
        i, ln, v, src = item
        if is_ar:
            raw_txt = ln['_tts']
            if auto_diacritize:
                from allskill_core.arabic_tts import pre_diacritize_with_openrouter
                raw_txt = pre_diacritize_with_openrouter(raw_txt)
            spoken = voice.clean_arabic_tts(raw_txt)
        else:
            spoken = ln['_tts']
        print(f'  voice {i + 1}/{len(sk["lines"])}: {spoken[:50]}')
        wav_path = voice.make_line(prov, spoken, v, cache, src)
        pcm = decode(wav_path)
        if broadcast_audio:
            pcm = polish_voice_pcm(pcm, sample_rate=RATE)
        timings = load_or_estimate_word_timings(wav_path, ln.get('say') or spoken, pcm=pcm, sample_rate=RATE)
        mouth = compute_mouth_envelope(pcm, fps=30, sample_rate=RATE)
        return i, pcm, timings, mouth

    for i, pcm, timings, mouth in synthesize_lines_parallel(tasks, _synth_one, max_workers=tts_workers):
        ln = sk['lines'][i]
        ln['_pcm'] = pcm
        ln['_dur'] = len(pcm) / RATE
        if timings:
            ln['_word_timings'] = timings
        if mouth:
            ln['_mouth'] = mouth
    t = float(sk.get('lead', 0.25))
    for ln in sk['lines']:
        ln['_t0'] = t
        ln['_t1'] = t + ln['_dur']
        t = ln['_t1'] + float(ln.get('pause', 0.2))
    sk['_end_lines'] = sk['lines'][-1]['_t1'] + float(sk.get('tail', 1.1))
    sk['_card'] = 1.4 if sk.get('handle') and sk.get('endcard', True) else 0
    sk['_total'] = sk['_end_lines'] + sk['_card']


def mix_audio(sk, music=None):
    n = int(sk['_total'] * RATE) + RATE // 2
    mix = np.zeros(n, dtype=np.float32)

    def put(sig, t, vol=1.0):
        if sig is None:
            return
        i = int(t * RATE)
        j = min(n, i + len(sig))
        mix[i:j] += sig[:j - i] * vol

    prev = None
    for ln in sk['lines']:
        put(ln['_pcm'], ln['_t0'])
        shot = ln.get('shot', 'wide')
        if prev is not None and shot != prev and shot in ('close', 'medium'):
            put(sfx.get('whoosh'), max(0, ln['_t0'] - 0.18), 0.22)
        prev = shot
        names = ln.get('sfx', [])
        for s in ([names] if isinstance(names, str) else names):
            put(sfx.get(s), ln['_t0'], 0.55)
        if ln.get('after_sfx'):
            after = ln['after_sfx']
            t_a = ln['_t1'] + 0.05
            for s in ([after] if isinstance(after, str) else after):
                sig = sfx.get(s)
                put(sig, t_a, 0.75 if s == 'laugh' else 0.6)
                t_a += 0.22
    if sk['_card']:
        put(sfx.get('pop'), sk['_end_lines'], 0.6)
    music_src = music if music is not None else sk.get('music')
    bed = None
    if music_src is True or (isinstance(music_src, str) and music_src.lower() == 'comedy'):
        bed = sfx.comedy_bed(n / RATE)
    elif isinstance(music_src, str) and os.path.exists(music_src):
        raw_bed = decode(music_src)
        if len(raw_bed):
            reps = int(math.ceil(n / len(raw_bed)))
            bed = np.tile(raw_bed, reps)[:n]
    if bed is not None and len(bed):
        # Smooth audio ducking: louder during pauses, ducked during speech
        duck = np.full(n, 0.15, dtype=np.float32)
        fade = int(0.08 * RATE)
        for ln in sk['lines']:
            if ln['_pcm'] is None and sk['voice'] == 'none':
                continue
            a = max(0, int(ln['_t0'] * RATE))
            b = min(n, int(ln['_t1'] * RATE))
            duck[a:b] = 0.055
            if a >= fade:
                duck[a - fade:a] = np.minimum(duck[a - fade:a], np.linspace(0.15, 0.055, fade, dtype=np.float32))
            if b + fade <= n:
                duck[b:b + fade] = np.minimum(duck[b:b + fade], np.linspace(0.055, 0.15, fade, dtype=np.float32))
        mix += bed[:n] * duck
    peak = float(np.max(np.abs(mix))) or 1.0
    mix = mix / peak * 0.95 if peak > 0.95 else mix
    return mix


def envelope(ln, fps):
    """0..1 mouth opening per frame for a line."""
    frames = int(math.ceil(ln['_dur'] * fps)) + 1
    if ln['_pcm'] is None:
        return np.array([0.55 + 0.45 * math.sin(i * 2.1) if i % 5 else 0.15 for i in range(frames)])
    hop = RATE // fps
    pcm = ln['_pcm']
    rms = np.array([float(np.sqrt(np.mean(pcm[i * hop:(i + 1) * hop] ** 2) + 1e-9)) if len(pcm[i * hop:(i + 1) * hop])
                    else 0.0 for i in range(frames)])
    ref = np.percentile(rms, 90) or 1
    return np.clip(rms / ref, 0, 1)


# ------------------------------------------------------------------ camera

def shot_cam(sk, ln):
    shot = ln.get('shot', 'wide')
    who = sk['cast'][ln.get('focus', ln['who'])]
    s = who['scale']
    if shot == 'close':
        cx, cy, z = who['x'] + who['facing'] * 25 * s, FLOOR - 560 * s, 2.35
    elif shot == 'medium':
        cx, cy, z = who['x'] + who['facing'] * 60 * s, FLOOR - 430 * s, 1.55
    else:
        cx, cy, z = 540, 960, 1.0
    hw, hh = W / 2 / z, H / 2 / z
    cx = min(max(cx, -560 + hw), W + 560 - hw)
    cy = min(max(cy, -380 + hh), H + 760 - hh)
    return cx, cy, z


# ------------------------------------------------------------------ captions

def chunks(ln):
    words = ln['_words']
    rtl = any(has_arabic(w) for w, _ in words)
    max_chars = 19 if rtl else 15
    out, cur = [], []
    for w in words:
        if cur and (len(cur) >= 3 or len(' '.join(x[0] for x in cur + [w])) > max_chars):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    total = sum(len(w[0]) + 2 for w in words)
    t, res = 0.0, []
    for c in out:
        share = sum(len(w[0]) + 2 for w in c) / total
        t0, t1 = t * ln['_dur'], (t + share) * ln['_dur']
        res.append((t0, t1, c))
        t += share
    return res


def caption_img(words, color_i, active_i=None, box=False, font_family=None):
    rtl = any(has_arabic(w) for w, _ in words)
    f = font(80 if rtl else 96, arabic=rtl, family=font_family)
    d = ImageDraw.Draw(Image.new('RGB', (10, 10)))
    space_w = d.textlength(' ', font=f) * (1.3 if rtl else 1.0)
    toks = [(shape_text(w, rtl=True) if rtl else w.upper(), hl, i) for i, (w, hl) in enumerate(words)]
    widths = [d.textlength(t, font=f) for t, _, _ in toks]
    lines, cur, cw = [], [], 0
    for tok, wd in zip(toks, widths):
        step = wd + (space_w if cur else 0)
        if cur and cw + step > 900:
            lines.append(cur)
            cur, cw = [], 0
        cur.append((tok, wd))
        cw += wd + (space_w if len(cur) > 1 else 0)
    lines.append(cur)
    lh = 132 if rtl else 112
    pad_top = 34 if box else (30 if rtl else 20)
    sw = 7 if rtl else 10
    sh_dx, sh_dy = (4, 6) if rtl else (5, 7)
    img = Image.new('RGBA', (1000, lh * len(lines) + pad_top * 2), (0, 0, 0, 0))
    dd = ImageDraw.Draw(img)
    if box:
        max_lw = max(sum(w for _, w in ln) + space_w * max(0, len(ln) - 1) for ln in lines)
        bx0 = max(12, int((1000 - max_lw) / 2 - 34))
        bx1 = min(988, int((1000 + max_lw) / 2 + 34))
        by0 = max(6, pad_top - 16)
        by1 = min(img.height - 6, pad_top + lh * len(lines) + 8)
        dd.rounded_rectangle([bx0, by0, bx1, by1], radius=30, fill=(14, 16, 26, 175))
    for li, ln in enumerate(lines):
        total_w = sum(w for _, w in ln) + space_w * max(0, len(ln) - 1)
        x = (1000 - total_w) / 2
        y = pad_top + li * lh
        ordered = list(reversed(ln)) if rtl else ln
        for (tok, hl, wi), wd in ordered:
            if hl:
                col = HILITE[color_i % len(HILITE)]
            elif active_i is not None and wi == active_i:
                col = '#ffd43b'
            else:
                col = '#ffffff'
            dd.text((x + sh_dx, y + sh_dy), tok, font=f, fill=(0, 0, 0, 165), stroke_width=sw, stroke_fill=(0, 0, 0, 165))
            dd.text((x, y), tok, font=f, fill=col, stroke_width=sw, stroke_fill=(15, 15, 20))
            x += wd + space_w
    return img


# ------------------------------------------------------------------ frames

class Renderer:
    def __init__(self, sk, fps):
        self.sk, self.fps = sk, fps
        self.bg_cache, self.cap_cache = {}, {}
        rnd = random.Random(11)
        self.blinks = {n: [rnd.uniform(0.8, 3.2) + k * 3.1 for k in range(60)] for n in sk['cast']}
        for ln in sk['lines']:
            if '_env' not in ln:
                ln['_env'] = envelope(ln, fps)
            if '_caps' not in ln:
                ln['_caps'] = chunks(ln)

    def bg(self, cam):
        key = tuple(round(v, 2) for v in cam)
        if key not in self.bg_cache:
            im = draw.new_canvas(2)
            pen = draw.Pen(im, (*cam, 0, 0))
            draw.SCENES.get(self.sk.get('scene', 'jail'), draw.bg_plain)(pen, self.sk.get('props', []))
            if self.sk.get('sign'):
                raw_sign = self.sk['sign']
                ar_sign = has_arabic(raw_sign)
                sign_txt = shape_text(raw_sign, rtl=True) if ar_sign else raw_sign.upper()
                sz = int((72 if ar_sign else 84) * pen.k)
                fam = self.sk.get('font')
                sf = font(sz, arabic=ar_sign, family=fam if ar_sign else None)
                tw = pen.d.textlength(sign_txt, font=sf)
                max_w = 430 * pen.k
                if tw > max_w > 0:
                    sf = font(max(12, int(sz * max_w / tw)), arabic=ar_sign, family=fam if ar_sign else None)
                draw.draw_sign(pen, sign_txt, sf)
            self.bg_cache[key] = im.reduce(2)
        return self.bg_cache[key]

    def state_at(self, t):
        lines = self.sk['lines']
        idx = 0
        for i, ln in enumerate(lines):
            if t >= ln['_t0'] - 0.05:
                idx = i
        return idx, lines[idx]

    def frame(self, t, include_captions=True):
        sk = self.sk
        if sk['_card'] and t >= sk['_end_lines']:
            return self.card(t - sk['_end_lines'])
        idx, ln = self.state_at(t)
        cx, cy, z0 = shot_cam(sk, ln)
        if sk.get('end_shot') and idx == len(sk['lines']) - 1 and t > ln['_t1'] + 0.3:
            ec = shot_cam(sk, dict(ln, shot=sk['end_shot']))
            et = min(1.0, (t - (ln['_t1'] + 0.3)) / 0.18)
            ee = et * et * (3 - 2 * et)
            cx, cy, z0 = cx + (ec[0] - cx) * ee, cy + (ec[1] - cy) * ee, z0 + (ec[2] - z0) * ee
        elif idx > 0 and 0 <= t - (ln['_t0'] - 0.05) < 0.16 and not ln.get('shake') and not ln.get('flash'):
            pc = shot_cam(sk, sk['lines'][idx - 1])
            ct = (t - (ln['_t0'] - 0.05)) / 0.16
            ce = ct * ct * (3 - 2 * ct)
            cx, cy, z0 = pc[0] + (cx - pc[0]) * ce, pc[1] + (cy - pc[1]) * ce, pc[2] + (z0 - pc[2]) * ce
        span = max(0.4, (sk['lines'][idx + 1]['_t0'] if idx + 1 < len(sk['lines']) else sk['_end_lines']) - ln['_t0'])
        prog = min(1, max(0, (t - ln['_t0']) / span))
        m = 1 + 0.045 * prog                      # slow push-in
        ox = oy = 0.0
        if ln.get('shake') and 0 <= t - ln['_t0'] < 0.5:
            a = 22 * (1 - (t - ln['_t0']) / 0.5)
            ox, oy = a * math.sin(t * 93), a * math.cos(t * 71)
            m += 0.06                             # zoom in a bit so the shake never shows an edge
        base = self.bg((cx, cy, z0))
        cw, ch = W / m, H / m
        x0 = min(max(0.0, (W - cw) / 2 - ox / m), W - cw)
        y0 = min(max(0.0, (H - ch) / 2 - oy / m), H - ch)
        frame = base.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch)).convert('RGBA')
        layer = Image.new('RGBA', (W * 2, H * 2), (0, 0, 0, 0))
        pen = draw.Pen(layer, (cx, cy, z0 * m, ox, oy))
        self.people(pen, t, idx, ln)
        frame.alpha_composite(layer.reduce(2))
        if ln.get('flash') and 0 <= t - ln['_t0'] < 0.09:
            frame.alpha_composite(Image.new('RGBA', (W, H), (255, 255, 255, 170)))
        if include_captions:
            self.caption(frame, t, idx, ln)
        if include_captions and sk.get('handle'):
            h_txt = sk['handle']
            h_ar = has_arabic(h_txt)
            ImageDraw.Draw(frame).text((44, H * 0.115), shape_text(h_txt) if h_ar else h_txt,
                                       font=font(32, arabic=h_ar), fill=(255, 255, 255, 190),
                                       anchor='lm', stroke_width=3, stroke_fill=(0, 0, 0, 140))
        return frame.convert('RGB')

    def people(self, pen, t, idx, ln):
        sk = self.sk
        # faces/poses/props persist: walk all earlier lines so listeners keep their last reaction
        cur = {n: {'face': c['face'], 'pose': c['pose'], 'mark': None, 'prop': c.get('prop')} for n, c in sk['cast'].items()}
        prev_poses = {n: c['pose'] for n, c in sk['cast'].items()}
        for j in range(idx + 1):
            L = sk['lines'][j]
            if j == idx:
                prev_poses = {n: cur[n]['pose'] for n in sk['cast']}
                if t < L['_t0']:
                    break
            cur[L['who']].update(face=L.get('face', cur[L['who']]['face']), pose=L.get('pose', 'idle'),
                                 mark=L.get('mark') if j == idx else None)
            if 'prop' in L:
                cur[L['who']]['prop'] = L['prop']
            r = L.get('react', {})
            for n in sk['cast']:
                if n == L['who']:
                    continue
                rv = r if isinstance(r, str) else r.get(n)
                if isinstance(rv, str):
                    cur[n]['face'] = rv
                elif isinstance(rv, dict):
                    cur[n].update({k: v for k, v in rv.items() if k in ('face', 'pose', 'prop')})
                    if j == idx:
                        cur[n]['mark'] = rv.get('mark')
                if j == idx and n != L['who'] and not isinstance(rv, dict):
                    cur[n]['mark'] = None
        pose_t = min(1.0, max(0.0, (t - ln['_t0']) / 0.16)) if t >= ln['_t0'] else 1.0
        spk = sk['cast'][ln['who']]
        for n, c in sk['cast'].items():
            talking = n == ln['who'] and ln['_t0'] <= t <= ln['_t1']
            amp = 0.0
            if talking:
                i = int((t - ln['_t0']) * self.fps)
                amp = float(ln['_env'][min(i, len(ln['_env']) - 1)])
            target = spk if n != ln['who'] else min((o for k, o in sk['cast'].items() if k != n),
                                                    key=lambda o: abs(o['x'] - c['x']), default=c)
            look = 1 if target['x'] > c['x'] else -1
            blink = any(b <= t < b + 0.12 for b in self.blinks[n])
            bob = math.sin(t * 2.4 + c['slot']) * 4
            st = dict(x=c['x'], y=FLOOR + bob * 0.3, facing=c['facing'], outfit=c.get('outfit', 'casual'),
                      head=c.get('head', '#ffffff'), shirt=c.get('shirt'), pants=c.get('pants'),
                      face=cur[n]['face'], pose=cur[n]['pose'], pose_prev=prev_poses[n], pose_t=pose_t,
                      prop=cur[n]['prop'], talk=amp, blink=blink, scale=c['scale'],
                      look=look, t=t)
            draw.stickman(pen, st)
            if cur[n]['mark']:
                R = 92 * c['scale']
                draw.mark(pen, cur[n]['mark'], c['x'], FLOOR - 540 * c['scale'] - R * 1.5, R, font)

    def caption(self, frame, t, idx, ln):
        if not (ln['_t0'] <= t <= ln['_t1'] + 0.25):
            return
        caps = ln['_caps']
        rel = t - ln['_t0']
        k = 0
        for i, (ct0, _, _) in enumerate(caps):
            if rel >= ct0:
                k = i
        ct0, ct1, cwords = caps[k]
        active_i = None
        if self.sk.get('karaoke', True) and len(cwords) > 1:
            span = max(0.05, ct1 - ct0)
            prog = min(0.999, max(0.0, (rel - ct0) / span))
            wtot = sum(len(w[0]) + 2 for w in cwords)
            acc = 0.0
            for wi, w in enumerate(cwords):
                acc += (len(w[0]) + 2) / wtot
                if prog <= acc:
                    active_i = wi
                    break
        box = bool(self.sk.get('caption_box', False))
        fam = self.sk.get('font')
        key = (idx, k, active_i, box, fam)
        if key not in self.cap_cache:
            self.cap_cache[key] = caption_img(cwords, idx, active_i=active_i, box=box, font_family=fam)
        img = self.cap_cache[key]
        age = rel - ct0
        s = 1 + 0.14 * max(0, 1 - age / 0.12)
        if s > 1.001:
            img = img.resize((int(img.width * s), int(img.height * s)), Image.BILINEAR)
        y = int(H * float(self.sk.get('caption_y', 0.865)))
        frame.alpha_composite(img, (int((W - img.width) / 2), int(y - img.height / 2)))

    def card(self, t):
        im = Image.new('RGBA', (W, H), (11, 14, 24, 255))
        d = ImageDraw.Draw(im)
        u = min(1.0, t / 0.35)
        u = u * u * (3 - 2 * u)
        u2 = min(1.0, max(0.0, (t - 0.14) / 0.32))
        u2 = u2 * u2 * (3 - 2 * u2)
        a, a2 = int(255 * u), int(255 * u2)
        dy = (1.0 - u) * 30.0
        accent = draw.rgb(self.sk.get('end_accent', '#ff3b6b'))
        gold = (232, 184, 58)
        cyan = (39, 224, 196)
        fam = self.sk.get('font')
        is_ar = bool(self.sk.get('_ar'))

        # Subtle background grid
        for gx in range(0, W, 72):
            d.line([(gx, 0), (gx, H)], fill=(22, 28, 44, 140), width=1)
        for gy in range(0, H, 72):
            d.line([(0, gy), (W, gy)], fill=(22, 28, 44, 140), width=1)
        # Corner framing brackets
        m, bl = 64, 54
        for cx, cy, sx, sy in ((m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)):
            d.line([(cx, cy + sy * bl), (cx, cy), (cx + sx * bl, cy)], fill=accent + (int(165 * u),), width=4)

        # Elevated central card
        cx0, cy0, cx1, cy1 = 104, int(495 + dy), W - 104, int(1385 + dy)
        d.rounded_rectangle([cx0, cy0, cx1, cy1], radius=44, fill=(16, 20, 32, int(238 * u)),
                            outline=accent + (a,), width=3)
        d.line([(cx0 + 80, cy0 + 4), (cx1 - 80, cy0 + 4)], fill=accent + (int(220 * u),), width=4)

        # Top emblem badge (smiling stickman face inside glowing ring)
        ex, ey = W // 2, cy0 + 135
        d.ellipse([ex - 76, ey - 76, ex + 76, ey + 76], fill=(24, 28, 44, a), outline=accent + (a,), width=5)
        d.ellipse([ex - 58, ey - 58, ex + 58, ey + 58], outline=(110, 122, 148, int(140 * u)), width=2)
        d.ellipse([ex - 20, ey - 18, ex - 8, ey - 6], fill=(255, 255, 255, a))
        d.ellipse([ex + 8, ey - 18, ex + 20, ey - 6], fill=(255, 255, 255, a))
        d.arc([ex - 24, ey - 8, ex + 24, ey + 28], 15, 165, fill=gold + (a,), width=6)

        # Eyebrow pill
        eyebrow = self.sk.get('end_tag') or ('كوميديا يومية' if is_ar else 'DAILY COMEDY SKITS')
        eb_ar = has_arabic(eyebrow)
        f_eb = font(26 if eb_ar else 24, arabic=eb_ar, family=fam if eb_ar else None)
        disp_eb = shape_text(eyebrow, rtl=True) if eb_ar else eyebrow
        eb_w = d.textlength(disp_eb, font=f_eb) + 52
        ey_y = cy0 + 258
        d.rounded_rectangle([W / 2 - eb_w / 2, ey_y - 25, W / 2 + eb_w / 2, ey_y + 25], radius=25,
                            fill=(24, 30, 46, a), outline=accent + (a,), width=2)
        d.text((W / 2, ey_y), disp_eb, font=f_eb, fill=accent + (a,), anchor='mm')

        # Main CTA headline
        cta = self.sk.get('end_text') or ('تابع للجزء الثاني' if is_ar else 'FOLLOW FOR PART 2')
        cta_ar = has_arabic(cta)
        f_cta = font(56 if cta_ar else 62, arabic=cta_ar, family=fam if cta_ar else None)
        d.text((W / 2, cy0 + 365), shape_text(cta, rtl=True) if cta_ar else cta,
               font=f_cta, fill=(255, 255, 255, a), anchor='mm')

        # Decorative divider
        d.line([(W / 2 - 90, cy0 + 442), (W / 2 + 90, cy0 + 442)], fill=accent + (int(190 * u),), width=4)

        # Handle pill with verified check icon
        h_txt = self.sk['handle']
        h_ar = has_arabic(h_txt)
        f_h = font(40 if h_ar else 38, arabic=h_ar, family=fam if h_ar else None)
        disp_h = shape_text(h_txt, rtl=True) if h_ar else h_txt
        pw = max(460, d.textlength(disp_h, font=f_h) + 135)
        hy = cy0 + 545
        d.rounded_rectangle([W / 2 - pw / 2, hy - 50, W / 2 + pw / 2, hy + 50], radius=50, fill=accent + (a,))
        vx = W / 2 - pw / 2 + 46
        d.ellipse([vx - 20, hy - 20, vx + 20, hy + 20], fill=(255, 255, 255, a))
        d.line([(vx - 8, hy + 1), (vx - 2, hy + 8), (vx + 9, hy - 7)], fill=accent + (a,), width=4)
        d.text((W / 2 + 16, hy), disp_h, font=f_h, fill=(255, 255, 255, a), anchor='mm')

        # 3 Engagement chips
        chips = [('حفظ', gold), ('تعليق', cyan), ('إعجاب', accent)] if is_ar else [('SAVE', gold), ('COMMENT', cyan), ('LIKE', accent)]
        f_ch = font(26 if is_ar else 24, arabic=is_ar, family=fam if is_ar else None)
        chy = cy0 + 735
        for idx, (lbl, ccol) in enumerate(chips):
            chx = W / 2 + (idx - 1) * 230
            d.rounded_rectangle([chx - 94, chy - 36, chx + 94, chy + 36], radius=36,
                                fill=(22, 26, 40, a2), outline=(66, 74, 96, a2), width=2)
            d.ellipse([chx - 66, chy - 10, chx - 46, chy + 10], fill=ccol + (a2,))
            disp_c = shape_text(lbl, rtl=True) if is_ar else lbl
            d.text((chx + 14, chy), disp_c, font=f_ch, fill=(240, 242, 248, a2), anchor='mm')

        return im.convert('RGB')


# ------------------------------------------------------------------ parallel worker

_WORKER_R = None


def _init_worker(sk_lite, fps):
    global _WORKER_R
    _WORKER_R = Renderer(sk_lite, fps)


def _render_frame(i):
    return _WORKER_R.frame(i / _WORKER_R.fps).tobytes()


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


# ------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('skit')
    ap.add_argument('--voice', choices=['free', 'elevenlabs', 'openrouter', 'files', 'none'])
    ap.add_argument('--voice-preset', help='Arabic/ElevenLabs preset (hamed|saleh|taim|shakir|george|charlie|auto) or voice ID')
    ap.add_argument('--audio-only', action='store_true', help='export only the mixed audio WAV in seconds to preview pronunciation')
    ap.add_argument('--out')
    ap.add_argument('--pack', action='store_true', help='output cleanly to out/<name>/video.mp4')
    ap.add_argument('--brand', help='path to brand.json, or "none" to disable brand defaults')
    ap.add_argument('--fast', action='store_true', help='15 fps draft')
    ap.add_argument('--still', type=float, help='save one PNG frame at this second')
    ap.add_argument('--music', help='optional royalty-free music file, or "comedy" for built-in comedy loop')
    ap.add_argument('--workers', type=int, default=0, help='parallel render workers (0 = auto, 1 = single process)')
    ap.add_argument('--engine', choices=['pillow', 'motion'], default='pillow',
                    help='visual renderer: pillow (lightweight default) or motion (Revideo MIT Canvas2D)')
    ap.add_argument('--auto-diacritize', action='store_true',
                    help='opt-in contextual Arabic diacritization via OpenRouter (requires OPENROUTER_API_KEY)')
    ap.add_argument('--broadcast-audio', action='store_true',
                    help='apply voice clarity polish + two-pass EBU R128 (-14 LUFS) broadcast loudness mastering')
    ap.add_argument('--publish-pack', action='store_true',
                    help='also export thumbnail.png, subtitles.ass, subtitles.srt, and post.txt next to the MP4')
    ap.add_argument('--tts-workers', type=int, default=4,
                    help='concurrent TTS synthesis threads (default: 4)')
    ap.add_argument('--shared-timeline', action='store_true',
                    help='finalize the skit through the shared allskill_core timeline')
    ap.add_argument('--scene-timeline', action='store_true',
                    help='export scene-level editable assets and compose directly via allskill_core (no intermediate MP4)')
    ap.add_argument('--export-project', help='write the editable schema-v1 project JSON when using --scene-timeline')
    add_broadcast_args(ap)
    a = ap.parse_args()
    if (a.shared_timeline or a.scene_timeline) and (a.audio_only or a.still is not None):
        ap.error('--shared-timeline / --scene-timeline requires a full video render')
    if a.engine == 'motion' and (a.audio_only or a.still is not None):
        ap.error('--engine motion requires a full video render')
    sk = load(a.skit, a.voice, a.brand)
    fps = 15 if a.fast else 30
    base = os.path.splitext(os.path.basename(a.skit))[0]
    print(f'Skit: {sk.get("title", base)} | voice: {sk["voice"]}')
    build_audio(
        sk, a.voice_preset,
        auto_diacritize=bool(a.auto_diacritize),
        broadcast_audio=bool(a.broadcast_audio or a.voice_polish),
        tts_workers=max(1, int(a.tts_workers)),
    )
    r = Renderer(sk, fps)
    if a.scene_timeline:
        out = a.out or (os.path.join('out', base, 'video.mp4') if a.pack else os.path.join('out', base + '.mp4'))
        asset_dir = os.path.splitext(os.path.abspath(out))[0] + '-scene-assets'
        os.makedirs(asset_dir, exist_ok=True)
        import wave
        scene_assets = {}
        voice_assets = {}
        for idx, ln in enumerate(sk['lines']):
            sample_t = min(ln['_t1'], ln['_t0'] + max(0.05, ln['_dur'] * 0.4))
            png_path = os.path.join(asset_dir, f'scene-{idx:02d}.png')
            r.frame(sample_t, include_captions=False).save(png_path)
            scene_assets[idx] = png_path
            if ln.get('_pcm') is not None:
                v_path = os.path.join(asset_dir, f'voice-{idx:02d}.wav')
                pcm = (np.clip(ln['_pcm'], -1, 1) * 32767).astype('<i2')
                with wave.open(v_path, 'wb') as wf:
                    wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(RATE); wf.writeframes(pcm.tobytes())
                voice_assets[idx] = v_path
        endcard_path = None
        if sk.get('_card', 0) > 0:
            endcard_path = os.path.join(asset_dir, 'endcard.png')
            r.card(0.6).save(endcard_path)
        project, assets = stickman_to_scene_project(
            sk, scene_assets, voice_assets=voice_assets or None, endcard_asset=endcard_path,
            width=W, height=H, fps=fps,
        )
        proj_path = a.export_project or os.path.join(asset_dir, 'project.json')
        os.makedirs(os.path.dirname(os.path.abspath(proj_path)), exist_ok=True)
        with open(proj_path, 'w', encoding='utf-8') as fh:
            json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
        result = render_with_broadcast_args(
            project, assets, out, a, asset_dir=asset_dir,
            accent_color=str(sk.get('end_accent', '#ffd43b')),
        )
        print(f'scene timeline -> {result.path} [{result.quality.status}] | project: {proj_path}')
        return
    if a.audio_only:
        out_wav = a.out or os.path.join('out', base, 'preview-audio.wav')
        os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
        pcm = (np.clip(mix_audio(sk, a.music), -1, 1) * 32767).astype(np.int16)
        import wave
        with wave.open(out_wav, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(RATE)
            wf.writeframes(pcm.tobytes())
        print(f'audio -> {out_wav} ({sk["_total"]:.1f}s)')
        return
    if a.still is not None:
        out = a.out or f'{base}-{a.still:.1f}s.png'
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        r.frame(a.still).save(out)
        print('Saved', out)
        return
    if a.out:
        out = a.out
    elif a.pack:
        out = os.path.join('out', base, 'video.mp4')
    else:
        out = os.path.join('out', base + '.mp4')
    from allskill_core.publish_pack import (
        build_video_encode_args,
        export_publish_pack,
        master_wav_broadcast,
        pcm_audio_summary,
    )
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    wav = out + '.wav'
    mixed_f32 = mix_audio(sk, a.music)
    pcm = (np.clip(mixed_f32, -1, 1) * 32767).astype(np.int16)
    import wave
    with wave.open(wav, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(pcm.tobytes())
    if a.broadcast_audio:
        m_res = master_wav_broadcast(wav, target_lufs=float(a.loudness_target or -14.0))
        if m_res.get('mastered'):
            print(f"broadcast audio -> {m_res.get('integrated_lufs')} LUFS | {m_res.get('true_peak_dbtp')} dBTP")
    dur_s, peak_db, vol_st = pcm_audio_summary(mixed_f32, RATE)
    if a.engine == 'motion':
        repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        motion_dir = os.path.join(repo_root, 'motion-engine')
        render_script = os.path.join(motion_dir, 'render.mjs')
        if not os.path.isfile(render_script) or not os.path.isdir(os.path.join(motion_dir, 'node_modules')):
            if os.path.exists(wav):
                os.remove(wav)
            raise SystemExit('Revideo motion engine is not installed. Run: cd motion-engine && npm install')
        cast_names = list((sk.get('cast') or {}).keys())
        tl = []
        for ln in sk.get('lines') or []:
            raw_react = ln.get('react')
            norm_react = {}
            if isinstance(raw_react, str):
                for cname in cast_names:
                    if cname != ln.get('who'):
                        norm_react[cname] = {'face': raw_react}
            elif isinstance(raw_react, dict):
                for cname, rv in raw_react.items():
                    if isinstance(rv, str):
                        norm_react[cname] = {'face': rv}
                    elif isinstance(rv, dict):
                        norm_react[cname] = {k: v for k, v in rv.items() if k in ('face', 'pose', 'mark')}
            tl.append({
                'who': ln.get('who'),
                'say': ln.get('say', ''),
                't0': float(ln.get('_t0', 0.0)),
                't1': float(ln.get('_t1', 0.0)),
                'face': ln.get('face'),
                'pose': ln.get('pose'),
                'prop': ln.get('prop'),
                'shot': ln.get('shot', 'wide'),
                'focus': ln.get('focus'),
                'mark': ln.get('mark'),
                'shake': bool(ln.get('shake', False)),
                'flash': bool(ln.get('flash', False)),
                'react': norm_react,
                'word_timings': ln.get('_word_timings') or [],
                'mouth': ln.get('_mouth') or [],
            })
        card_dur = float(sk.get('_card', 0.0))
        total_dur = float(sk.get('_total', 4.0))
        spec_out = {
            'title': sk.get('title'),
            'lang': 'ar' if sk.get('_ar') else 'en',
            'font': sk.get('font'),
            'scene': sk.get('scene', 'cafe'),
            'sign': sk.get('sign'),
            'props': sk.get('props', []),
            'handle': sk.get('handle'),
            'endcard': bool(sk.get('endcard', True)),
            'end_tag': sk.get('end_tag'),
            'end_text': sk.get('end_text'),
            'caption_y': float(sk.get('caption_y', 0.855)),
            'caption_box': False,
            'karaoke': bool(sk.get('karaoke', True)),
            '_ar': bool(sk.get('_ar', False)),
            '_end_lines': max(0.0, total_dur - card_dur),
            '_card': card_dur,
            '_len': total_dur,
            'cast': sk.get('cast', {}),
            '_timeline': tl,
        }
        spec_tmp = out + '.motion.json'
        vid_tmp = out + '.silent.mp4'
        with open(spec_tmp, 'w', encoding='utf-8') as fh:
            json.dump(spec_out, fh, ensure_ascii=False, indent=2)
        size = (540, 960) if a.fast else (W, H)
        try:
            subprocess.run(
                [
                    'node', render_script,
                    '--skill', 'stickman',
                    '--spec', spec_tmp,
                    '--out', os.path.abspath(vid_tmp),
                    '--width', str(size[0]),
                    '--height', str(size[1]),
                    '--fps', str(fps),
                ],
                check=True,
                cwd=motion_dir,
            )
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
        print(f'\nMotion Done: {out}')
        print(f'verify -> duration: {dur_s:.1f}s | max_volume: {peak_db:.1f} dB | {vol_st}')
        if a.publish_pack:
            segs = [{'t0': ln['_t0'], 't1': ln['_t1'], 'text': ln.get('say') or '', 'speaker': ln.get('who'), 'word_timings': ln.get('_word_timings')} for ln in sk['lines']]
            pp = export_publish_pack(out, title=str(sk.get('title') or base), segments=segs, handle=sk.get('handle'), total_duration=dur_s)
            print('publish pack ->', ', '.join(sorted(pp.keys())))
        return
    n = int(sk['_total'] * fps)
    workers = a.workers if a.workers > 0 else min(os.cpu_count() or 2, 6)
    ff_exe = voice.ffmpeg_bin()
    v_enc = build_video_encode_args(ff_exe, fast=bool(a.fast), fps=float(fps), hwaccel=bool(a.hwaccel))
    print(f'Rendering {n} frames ({sk["_total"]:.1f}s at {fps} fps, {workers} workers, {v_enc[1]})...')
    render_out = out
    temporary_dir = None
    if a.shared_timeline:
        temporary_dir = tempfile.TemporaryDirectory(prefix='allskill-stickman-source-')
        render_out = os.path.join(temporary_dir.name, 'stickman-render.mp4')
    ff = subprocess.Popen([ff_exe, '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                           '-s', f'{W}x{H}', '-r', str(fps), '-i', '-', '-i', wav,
                           *v_enc, '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', render_out],
                          stdin=subprocess.PIPE)
    if workers > 1 and n >= 30:
        from concurrent.futures import ProcessPoolExecutor
        sk_lite = dict(sk)
        sk_lite['lines'] = [{k: v for k, v in ln.items() if k != '_pcm'} for ln in sk['lines']]
        with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker, initargs=(sk_lite, fps)) as ex:
            for i, raw in enumerate(ex.map(_render_frame, range(n), chunksize=6)):
                ff.stdin.write(raw)
                if i % fps == 0:
                    print(f'  {i / fps:4.1f}s', end='\r', flush=True)
    else:
        for i in range(n):
            ff.stdin.write(r.frame(i / fps).tobytes())
            if i % fps == 0:
                print(f'  {i / fps:4.1f}s', end='\r', flush=True)
    ff.stdin.close()
    ff.wait()
    os.remove(wav)
    if ff.returncode:
        if temporary_dir:
            temporary_dir.cleanup()
        raise SystemExit('ffmpeg failed')
    print(f'\nDone: {render_out}')
    print(f'verify -> duration: {dur_s:.1f}s | max_volume: {peak_db:.1f} dB | {vol_st}')
    if a.publish_pack and not a.shared_timeline:
        segs = [{'t0': ln['_t0'], 't1': ln['_t1'], 'text': ln.get('say') or '', 'speaker': ln.get('who'), 'word_timings': ln.get('_word_timings')} for ln in sk['lines']]
        pp = export_publish_pack(render_out, title=str(sk.get('title') or base), segments=segs, handle=sk.get('handle'), total_duration=dur_s)
        print('publish pack ->', ', '.join(sorted(pp.keys())))
    if a.shared_timeline:
        try:
            export_rendered_skill(
                'stickman', str(sk.get('title', base)), render_out, out,
                n / fps, W, H, fps,
            )
            print(f'shared timeline -> {out}')
        finally:
            temporary_dir.cleanup()


if __name__ == '__main__':
    main()
