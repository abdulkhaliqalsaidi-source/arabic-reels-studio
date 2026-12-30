#!/usr/bin/env python3
"""Arabic-first top-down parking tutorial renderer (1080x1920 vertical MP4, drawn with code).

  python engine/render.py examples/reverse-bay-ar.json --voice none --pack
  python engine/render.py examples/parallel-park-ar.json --voice free --scene-timeline --pack
  python engine/render.py examples/forward-bay-ar.json --still 6.0 --out frame.png
  python engine/render.py examples/reverse-bay-ar.json --audio-only --voice free
"""
import argparse
import functools
import json
import math
import os
import random
import re
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
REPO_ROOT = os.path.dirname(SKILL_ROOT)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
from allskill_core.arabic import has_arabic, shape_text  # noqa: E402
from allskill_core.audio_engine import synthesize_procedural_music  # noqa: E402
from allskill_core.broadcast_cli import add_broadcast_args, render_with_broadcast_args  # noqa: E402
from allskill_core.io import load_json  # noqa: E402
from allskill_core.rendering import TimelineRenderer  # noqa: E402
from allskill_core.scene_adapters import parking_to_scene_project  # noqa: E402
from allskill_core.skill_adapter import export_rendered_skill  # noqa: E402

sys.path.insert(0, HERE)
import park  # noqa: E402
import sfx  # noqa: E402
import voice  # noqa: E402

W, H = park.W, park.H
RATE = voice.RATE
FONTS_DIR = os.path.join(SKILL_ROOT, 'fonts')
FONT_MAP = {
    'inter': os.path.join(FONTS_DIR, 'Inter-Black.otf'),
    'cairo': os.path.join(FONTS_DIR, 'Cairo-Black.ttf'),
    'tajawal': os.path.join(FONTS_DIR, 'Tajawal-Black.ttf'),
    'mono': os.path.join(FONTS_DIR, 'DejaVuSansMono-Bold.ttf'),
}
AR_FALLBACKS = [FONT_MAP['cairo'], FONT_MAP['tajawal'], r'C:\Windows\Fonts\arialbd.ttf', r'C:\Windows\Fonts\tahomabd.ttf']
HILITE = '#ffd43b'
ORANGE, GREEN, RED = (255, 166, 43), (61, 220, 132), (255, 59, 59)

TIPS_EN = {
    'reverse_bay': {
        'intro': 'How to *reverse* into a parking bay',
        'approach': 'Drive past the empty bay. Stop when your *mirror* reaches the red line.',
        'turn': 'Full lock *{dir}* and reverse slowly.',
        'straighten': 'Car straight? *Straighten* the wheel and reverse in.',
        'done': '*Perfect!* Parked nose-out.',
        'early': 'Turning too *early* hits the car next to you.',
        'late': 'Turning too *late* hits the car on the other side.',
    },
    'forward_bay': {
        'intro': 'How to drive *forward* into a parking bay',
        'approach': 'Drive slowly. Start turning when your *mirror* reaches the red line.',
        'turn': 'Full lock *{dir}* and roll in slowly.',
        'straighten': 'Straighten the wheel and drive *forward* to the end.',
        'done': '*Perfect!* Straight in the bay.',
        'early': 'Turning too *early* clips the parked car.',
        'late': 'Turning too *late* swings you into the next bay.',
    },
    'parallel': {
        'intro': 'How to *parallel* park in 3 moves',
        'approach': 'Stop when your *rear bumper* lines up with the car in front.',
        'turn': 'Full lock *{dir}* and reverse until the car is at about *{angle}°*.',
        'counter': 'Now full lock *{dir}* and keep reversing.',
        'done': '*Perfect!* Parallel parked.',
        'early': 'Reverse too *early* and you hit the car behind.',
        'late': 'Reverse too *late* and you hit the car in front.',
    },
}

TIPS_AR = {
    'reverse_bay': {
        'intro': 'كيف تركن *للخلف* في الموقف بسهولة؟',
        'approach': 'تجاوز الموقف الفارغ، وتوقف عند وصول *المرآة* للخط الأحمر.',
        'turn': 'لف المقود كاملاً *{dir}* وارجع للخلف ببطء.',
        'straighten': 'استقامت السيارة؟ *عدّل* المقود وارجع للداخل.',
        'done': '*ممتاز!* ركنة نظيفة وجاهزة للخروج.',
        'early': 'الانعطاف *المبكر* يصطدم بالسيارة المجاورة.',
        'late': 'الانعطاف *المتأخر* يصطدم بالسيارة الأخرى.',
    },
    'forward_bay': {
        'intro': 'كيف تركن *للأمام* داخل الموقف؟',
        'approach': 'قد ببطء، وابدأ باللف عند وصول *المرآة* للخط الأحمر.',
        'turn': 'لف المقود كاملاً *{dir}* وادخل ببطء.',
        'straighten': 'عدّل المقود وتقدّم *للأمام* حتى نهاية الموقف.',
        'done': '*ممتاز!* داخل الموقف باستقامة.',
        'early': 'اللف *المبكر* يلامس السيارة المتوقفة.',
        'late': 'اللف *المتأخر* يخرجك للموقف المجاور.',
    },
    'parallel': {
        'intro': 'الركن *الموازي* في 3 حركات فقط',
        'approach': 'توقف بحيث يتوازى *الصدام الخلفي* مع السيارة الأمامية.',
        'turn': 'لف المقود كاملاً *{dir}* وارجع حتى زاوية *{angle}°*.',
        'counter': 'الآن لف المقود كاملاً *{dir}* وأكمل الرجوع.',
        'done': '*ممتاز!* ركنة موازية مثالية.',
        'early': 'الرجوع *المبكر* يصطدم بالسيارة الخلفية.',
        'late': 'الرجوع *المتأخر* يصطدم بالسيارة الأمامية.',
    },
}

ERRORS = {
    ('reverse_bay', 'early'): -115, ('reverse_bay', 'late'): 115,
    ('forward_bay', 'early'): 115, ('forward_bay', 'late'): -115,
    ('parallel', 'early'): -170, ('parallel', 'late'): 170,
}


@functools.lru_cache(maxsize=128)
def font(size, arabic=False, family=None):
    cands = []
    if family:
        cands.append(FONT_MAP.get(family.lower(), family))
    cands += AR_FALLBACKS if arabic else [FONT_MAP['inter']]
    layout_engine = ImageFont.Layout.BASIC if hasattr(ImageFont, 'Layout') else None
    for path in cands:
        if path and os.path.exists(path):
            try:
                if layout_engine is not None:
                    return ImageFont.truetype(path, max(12, int(size)), layout_engine=layout_engine)
                return ImageFont.truetype(path, max(12, int(size)))
            except OSError:
                continue
    return ImageFont.load_default(size)


def ease(f):
    f = min(1.0, max(0.0, f))
    return f * f * (3 - 2 * f)


def load_brand(lesson_dir, brand_path=None):
    cands = [brand_path] if brand_path else [
        os.path.join(lesson_dir, 'brand.json'),
        os.path.join(SKILL_ROOT, 'brand.json'),
    ]
    for p in cands:
        if p and os.path.exists(p):
            return load_json(p)
    return {}


def load_lesson(path, voice_override=None, lang_override=None, brand_path=None):
    cfg = load_json(path)
    cfg['_path'] = os.path.abspath(path)
    cfg['_dir'] = os.path.dirname(cfg['_path'])

    # Preserve English legacy lessons automatically unless user explicitly overrides lang.
    explicit_lang = lang_override or cfg.get('lang')
    if not explicit_lang:
        narr_free = str((cfg.get('narrator') or {}).get('free') or '')
        if narr_free.lower().startswith('en-') or (
            cfg.get('title') and not has_arabic(str(cfg.get('title')))
            and not any(has_arabic(str(v)) for v in (cfg.get('tips') or {}).values())
        ):
            explicit_lang = 'en'

    if cfg.get('use_brand', True) and brand_path != 'none':
        br = load_brand(cfg['_dir'], None if brand_path in (None, 'auto') else brand_path)
        for k in ('font', 'handle', 'caption_box', 'endcard', 'end_text', 'end_tag', 'end_accent'):
            if k not in cfg and k in br:
                cfg[k] = br[k]
        if 'narrator' in br and not isinstance(cfg.get('narrator'), dict):
            cfg['narrator'] = dict(br['narrator'])
        elif 'narrator' in br and isinstance(cfg.get('narrator'), dict):
            merged = dict(br['narrator'])
            merged.update(cfg['narrator'])
            cfg['narrator'] = merged
        if not explicit_lang and br.get('lang'):
            explicit_lang = br['lang']

    cfg['lang'] = explicit_lang or 'ar'
    cfg['_ar'] = cfg['lang'] == 'ar' or has_arabic(str(cfg.get('title', ''))) or any(
        has_arabic(str(v)) for v in (cfg.get('tips') or {}).values()
    )
    cfg['voice'] = voice_override or cfg.get('voice', 'free')
    cfg.setdefault('method', 'reverse_bay')
    if cfg['method'] not in TIPS_EN:
        raise SystemExit('method must be reverse_bay, forward_bay or parallel')
    return cfg


def make_plan(cfg, error=0.0):
    m = cfg['method']
    if m == 'parallel':
        return park.plan_parallel(error=error, target_x=float(cfg.get('target_x', 600)))
    if m not in ('reverse_bay', 'forward_bay'):
        raise SystemExit("method must be reverse_bay, forward_bay or parallel")
    slot = int(cfg.get('slot', 3))
    if not 0 <= slot < park.lot_layout()['n']:
        raise SystemExit('slot must be 0-6')
    return park.plan_bay(m, slot, error=error)


def tip_text(cfg, plan, key, seg=None):
    table = TIPS_AR if cfg.get('_ar') else TIPS_EN
    t = dict(table[cfg['method']])
    t.update(cfg.get('tips', {}))
    s = t.get(key, '')
    is_left = (seg or {}).get('steer', 0) < 0
    side = ('لليسار' if is_left else 'لليمين') if cfg.get('_ar') else ('left' if is_left else 'right')
    return s.replace('{dir}', side).replace('{angle}', str(int(round(plan.get('alpha', 45) / 5) * 5)))


# ------------------------------------------------------------------ audio

def decode(path):
    out = subprocess.run([voice.ffmpeg_bin(), '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '1', '-ar', str(RATE), '-'],
                         check=True, capture_output=True).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


class Voices:
    def __init__(self, cfg, d, voice_preset=None, auto_diacritize=False, broadcast_audio=False):
        self.prov, self.cfg, self.dir, self.n = cfg['voice'], cfg, d, 0
        self.voice_preset = voice_preset
        self.auto_diacritize = bool(auto_diacritize)
        self.broadcast_audio = bool(broadcast_audio)
        self.lang = 'ar' if cfg.get('_ar') else 'en'
        self._prefetch = {}

    def prefetch_all(self, texts, max_workers=4):
        if self.prov in ('none', 'files') or not texts:
            return
        from allskill_core.voice_compat import synthesize_lines_parallel
        narr = dict(self.cfg.get('narrator', {}))
        if self.voice_preset:
            narr[self.prov] = self.voice_preset
        v = voice.voice_for(self.prov, {'voice': narr}, 0, lang=self.lang)
        cache_dir = os.path.join(self.dir, '.voice-cache')

        def _prep_one(raw_text):
            clean = re.sub(r'\*', '', raw_text)
            if not clean.strip():
                return raw_text, None
            if self.lang == 'ar':
                if self.auto_diacritize:
                    from allskill_core.arabic_tts import pre_diacritize_with_openrouter
                    clean = pre_diacritize_with_openrouter(clean)
                spoken = voice.clean_arabic_tts(clean)
            else:
                spoken = clean
            return raw_text, voice.make_line(self.prov, spoken, v, cache_dir, None)

        for raw_text, wav_p in synthesize_lines_parallel(list(texts), _prep_one, max_workers=max_workers):
            if wav_p:
                self._prefetch[raw_text] = wav_p

    def say(self, text):
        clean = re.sub(r'\*', '', text)
        self.n += 1
        if self.prov == 'none' or not clean.strip():
            return None
        from allskill_core.audio_engine import polish_voice_pcm
        if text in self._prefetch:
            pcm = decode(self._prefetch[text])
            return polish_voice_pcm(pcm, sample_rate=RATE) if self.broadcast_audio else pcm
        narr = dict(self.cfg.get('narrator', {}))
        if self.voice_preset:
            narr[self.prov] = self.voice_preset
        v = voice.voice_for(self.prov, {'voice': narr}, 0, lang=self.lang)
        if self.lang == 'ar':
            if self.auto_diacritize:
                from allskill_core.arabic_tts import pre_diacritize_with_openrouter
                clean = pre_diacritize_with_openrouter(clean)
            spoken = voice.clean_arabic_tts(clean)
        else:
            spoken = clean
        src = os.path.join(self.dir, 'voices', f'line{self.n:02d}.mp3') if self.prov == 'files' else None
        if self.prov == 'files' and not os.path.exists(src):
            raise SystemExit(f'Missing {src} (files mode needs one recording per spoken line, in order).')
        print(f'  voice {self.n}: {spoken[:60]}')
        pcm = decode(voice.make_line(self.prov, spoken, v, os.path.join(self.dir, '.voice-cache'), src))
        return polish_voice_pcm(pcm, sample_rate=RATE) if self.broadcast_audio else pcm


def vdur(pcm):
    return 0.0 if pcm is None else len(pcm) / RATE


# ------------------------------------------------------------------ timeline

def build(cfg, base_dir, voice_preset=None, auto_diacritize=False, broadcast_audio=False, tts_workers=4):
    plan = make_plan(cfg)
    speed = float(cfg.get('speed', 240))
    V = Voices(cfg, base_dir, voice_preset=voice_preset, auto_diacritize=auto_diacritize, broadcast_audio=broadcast_audio)
    # Prefetch all lesson lines concurrently before timeline assembly (3-4x faster TTS!)
    planned_lines = [tip_text(cfg, plan, 'intro')]
    wr = cfg.get('wrong')
    if wr:
        mistake = wr.get('mistake', 'early') if isinstance(wr, dict) else 'early'
        planned_lines.append((wr.get('say') if isinstance(wr, dict) else None) or tip_text(cfg, plan, mistake))
    for sg in plan['segs']:
        planned_lines.append(tip_text(cfg, plan, sg['kind'], sg))
    planned_lines.append(tip_text(cfg, plan, 'done'))
    V.prefetch_all(planned_lines, max_workers=tts_workers)
    is_ar = bool(cfg.get('_ar'))
    ph = []
    t = 0.0

    def add(**k):
        nonlocal t
        k['t0'] = t
        ph.append(k)
        t += k['dur']

    intro = tip_text(cfg, plan, 'intro')
    p = V.say(intro)
    add(kind='intro', text=intro, pill='نصيحة ركن' if is_ar else 'PARKING TIP',
        pcm=p, dur=max(1.7, vdur(p) + 0.35))

    wr = cfg.get('wrong')
    if wr:
        mistake = wr.get('mistake', 'early') if isinstance(wr, dict) else 'early'
        err = (wr.get('error') if isinstance(wr, dict) else None) or ERRORS[(cfg['method'], mistake)]
        wp = make_plan(cfg, error=float(err))
        boxes = park.obstacles(wp)
        poses = []
        axle, hd = wp['start'], wp['heading']
        crashed = False
        for i, sg in enumerate(wp['segs']):
            n = max(2, int(abs(sg['ds']) / 6))
            for k in range(n + 1):
                a, h = park.advance(axle, hd, sg['ds'] * k / n, sg['steer'])
                poses.append((a, h, sg['steer'] if (i > 0 or k > n - 3) else 0, sg['gear']))
                if i > 0 and park.hits(a, h, boxes):
                    crashed = True
                    break
            if crashed:
                break
            axle, hd = park.advance(axle, hd, sg['ds'], sg['steer'])
        if not crashed:
            print('  note: the mistake path did not hit anything; raise "error" in "wrong" for a clearer demo')
        drive_t = len(poses) * 6 / (speed * 1.6)
        add(kind='wrong_drive',
            text='لاحظ *الخطأ* الشائع' if is_ar else 'Watch the common *mistake*',
            pill='خطأ شائع' if is_ar else 'MISTAKE', poses=poses, pcm=None, dur=drive_t)
        txt = (wr.get('say') if isinstance(wr, dict) else None) or tip_text(cfg, plan, mistake)
        p = V.say(txt)
        add(kind='wrong_hit', text=txt, pill='خطأ شائع' if is_ar else 'MISTAKE',
            poses=poses, pcm=p, dur=max(1.3, vdur(p) + 0.35))
        add(kind='rewind',
            text='والآن الطريقة *الصحيحة*' if is_ar else 'Now the *right* way',
            pill='حاول مجدداً' if is_ar else 'TRY AGAIN', poses=poses, pcm=None, dur=0.9)

    axle, hd, prev = plan['start'], plan['heading'], 0.0
    nseg = len(plan['segs'])
    for i, sg in enumerate(plan['segs']):
        txt = tip_text(cfg, plan, sg['kind'], sg)
        p = V.say(txt)
        pre = 0.5 if (sg['steer'] != prev or i == 0) else 0.2
        motion = abs(sg['ds']) / (speed * (0.72 if sg['gear'] == 'R' else 1.0))
        add(kind='step', i=i, seg=sg, text=txt,
            pill=(f'خطوة {i + 1}/{nseg}' if is_ar else f'STEP {i + 1}/{nseg}'),
            axle=axle, hd=hd, prev=prev, pre=pre, motion=motion, pcm=p,
            dur=max(pre + motion + 0.2, vdur(p) + 0.35))
        axle, hd = park.advance(axle, hd, sg['ds'], sg['steer'])
        prev = sg['steer']
    done = tip_text(cfg, plan, 'done')
    p = V.say(done)
    add(kind='done', text=done, pill='ممتاز' if is_ar else 'DONE',
        axle=axle, hd=hd, pcm=p, dur=max(1.6, vdur(p) + 0.5))
    if cfg.get('handle') and cfg.get('endcard', True):
        add(kind='card', text='', pill='', pcm=None, dur=1.4)
    return plan, ph, t


def mix(cfg, ph, total, music=None):
    n = int(total * RATE) + RATE // 2
    out = np.zeros(n, dtype=np.float32)

    def put(sig, t, vol=1.0):
        if sig is None:
            return
        i = int(t * RATE)
        j = min(n, i + len(sig))
        if j > i:
            out[i:j] += sig[:j - i] * vol

    for p in ph:
        put(p['pcm'], p['t0'] + 0.1)
        if p['kind'] == 'wrong_hit':
            put(sfx.get('buzz'), p['t0'], 0.7)
        elif p['kind'] == 'rewind':
            put(sfx.get('rewind'), p['t0'], 0.6)
        elif p['kind'] == 'done':
            put(sfx.get('ding'), p['t0'], 0.7)
        elif p['kind'] == 'card':
            put(sfx.get('pop'), p['t0'], 0.6)
        elif p['kind'] == 'step':
            if p['seg']['steer'] != p['prev']:
                put(sfx.get('tick'), p['t0'] + 0.05, 0.8)
            if p['seg']['gear'] == 'R':
                tt = p['t0'] + p['pre']
                while tt < p['t0'] + p['pre'] + p['motion']:
                    put(sfx.get('beep'), tt, 0.55)
                    tt += 0.42
    music_src = music if music is not None else cfg.get('music')
    bed = None
    if isinstance(music_src, str) and music_src.lower() in ('calm', 'upbeat'):
        bed = synthesize_procedural_music(n / RATE, mood=music_src.lower(), sample_rate=RATE)[:n]
    elif isinstance(music_src, str) and music_src.lower() != 'none' and os.path.exists(music_src):
        raw_bed = decode(music_src)
        if len(raw_bed):
            bed = np.tile(raw_bed, int(math.ceil(n / len(raw_bed))))[:n]
    if bed is not None and len(bed):
        duck = np.full(n, 0.18, dtype=np.float32)
        for p in ph:
            if p['pcm'] is not None:
                a = max(0, int((p['t0'] + 0.1) * RATE))
                b = min(n, a + len(p['pcm']))
                duck[a:b] = 0.06
        out += bed[:n] * duck
    peak = float(np.max(np.abs(out))) or 1.0
    return out / peak * 0.95 if peak > 0.95 else out


# ------------------------------------------------------------------ drawing

def rich_lines(text, f, maxw, rtl=False):
    d = ImageDraw.Draw(Image.new('RGB', (4, 4)))
    words = [(w.replace('*', ''), '*' in w) for w in text.split()]
    lines, cur, cw = [], [], 0
    sp = d.textlength(' ', font=f) * (1.2 if rtl else 1.0)
    for w, hl in words:
        disp = shape_text(w, rtl=True) if rtl else w
        wd = d.textlength(disp, font=f)
        if cur and cw + sp + wd > maxw:
            lines.append(cur)
            cur, cw = [], 0
        cur.append((disp, hl, wd))
        cw += wd + (sp if len(cur) > 1 else 0)
    if cur:
        lines.append(cur)
    return lines, sp


def draw_rich(d, x0, y, text, size, maxw, rtl=False, family=None, box=False, lh=None):
    f = font(size, arabic=rtl, family=family)
    lines, sp = rich_lines(text, f, maxw, rtl=rtl)
    lh = lh or int(size * (1.38 if rtl else 1.18))
    if box and lines:
        max_lw = max(sum(wd for _, _, wd in ln) + sp * max(0, len(ln) - 1) for ln in lines)
        if rtl:
            bx1 = min(W - 18, x0 + maxw + 22)
            bx0 = max(270, bx1 - max_lw - 44)
        else:
            bx0 = x0 - 16
            bx1 = min(W - 18, x0 + max_lw + 18)
        by0 = max(0, y - 12)
        by1 = y + len(lines) * lh + 14
        d.rounded_rectangle([bx0, by0, bx1, by1], radius=22, fill=(14, 16, 26, 200))
    for li, ln in enumerate(lines):
        total_w = sum(wd for _, _, wd in ln) + sp * max(0, len(ln) - 1)
        xx = (x0 + maxw - total_w) if rtl else x0
        seq = list(reversed(ln)) if rtl else ln
        for disp, hl, wd in seq:
            d.text((xx, y + li * lh), disp, font=f, fill=HILITE if hl else '#ffffff',
                   stroke_width=max(3, size // 12), stroke_fill=(16, 18, 14))
            xx += wd + sp
    return len(lines) * lh


def pill(d, x, y, text, bg, fg='#0b0e1a', size=26, rtl=False, family=None, align_right_x=None):
    f = font(size, arabic=rtl, family=family)
    disp = shape_text(text, rtl=True) if rtl else text
    w = d.textlength(disp, font=f)
    pw = w + 34
    ph = size + 22
    px = (align_right_x - pw) if align_right_x is not None else x
    d.rounded_rectangle([px, y, px + pw, y + ph], ph // 2, fill=bg)
    d.text((px + pw / 2, y + ph / 2), disp, font=f, fill=fg, anchor='mm')
    return pw


def dashed_rect(d, box, color, width=6, dash=22, gap=14):
    x0, y0, x1, y1 = box
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        park.dashed(d, a, b, color, width, dash, gap)


class Renderer:
    def __init__(self, cfg, plan, ph, total):
        self.cfg, self.plan, self.ph, self.total = cfg, plan, ph, total
        cols = cfg.get('parked') or ['#f2f2f2', '#d4d8de', '#2b2d33', '#f2f2f2', '#9aa3ad', '#ece9e1', '#f2f2f2']
        random.Random(cfg.get('seed', 4)).shuffle(cols)
        self.bg = park.draw_street(plan, cols) if plan['scene'] == 'street' else park.draw_lot(plan, cols)
        self.car = cfg.get('car', '#f4c430')
        self.wheel = park.steering_wheel(170)
        L = plan['layout']
        if plan['scene'] == 'lot':
            sx, cy = plan['target']
            bw = L['bay_w']
            self.box = (sx - bw / 2 + 10, L['top0'] + 10, sx + bw / 2 - 10, L['open'] - 6)
        else:
            x0 = plan['back_car'] + park.CAR_L / 2 + 14
            x1 = plan['front_car'] - park.CAR_L / 2 - 14
            self.box = (x0, L['lane_mid'] - 78, x1, L['lane_mid'] + 78)

    def phase(self, t):
        cur = self.ph[0]
        for p in self.ph:
            if t >= p['t0']:
                cur = p
        return cur

    def pose(self, p, t):
        lt = t - p['t0']
        k = p['kind']
        if k == 'intro':
            return None
        if k in ('wrong_drive', 'wrong_hit', 'rewind'):
            ps = p['poses']
            if k == 'wrong_drive':
                idx = min(len(ps) - 1, int(lt / max(0.01, p['dur']) * (len(ps) - 1)))
                moving = True
            elif k == 'wrong_hit':
                idx, moving = len(ps) - 1, False
            else:
                idx = max(0, int((1 - lt / max(0.01, p['dur'])) * (len(ps) - 1)))
                moving = True
            a, h, st, g = ps[idx]
            return a, h, st, g, moving
        if k == 'step':
            sg = p['seg']
            if lt < p['pre']:
                f = ease(lt / max(0.01, p['pre']))
                st = p['prev'] + (sg['steer'] - p['prev']) * f
                return p['axle'], p['hd'], st, sg['gear'] if f > 0.5 else self.prev_gear(p), False
            f = ease((lt - p['pre']) / max(0.01, p['motion']))
            a, h = park.advance(p['axle'], p['hd'], sg['ds'] * f, sg['steer'])
            return a, h, sg['steer'], sg['gear'], f < 1.0
        if k == 'done':
            return p['axle'], p['hd'], 0, 'P', False
        return None

    def prev_gear(self, p):
        i = p['i']
        return self.plan['segs'][i - 1]['gear'] if i > 0 else 'D'

    def frame(self, t, include_text=True):
        p = self.phase(t)
        if p['kind'] == 'card':
            return self.card(t - p['t0'])
        im = self.bg.copy()
        ov = Image.new('RGBA', (W * 2, H * 2), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        S = 2
        lt = t - p['t0']
        bx = tuple(v * S for v in self.box)
        if p['kind'] == 'done':
            od.rectangle(bx, fill=GREEN + (70,))
            od.rectangle(bx, outline=GREEN + (255,), width=7 * S)
        else:
            a = int(150 + 105 * (0.5 + 0.5 * math.sin(t * 5)))
            dashed_rect(od, bx, ORANGE + (a,), 6 * S, 24 * S, 16 * S)
        pose = self.pose(p, t)
        if pose and self.show_cue(p, lt):
            self.cue(od, pose, S)
        im.alpha_composite(ov.reduce(2))
        if pose:
            axle, hd, st, gear, moving = pose
            if gear == 'R' and moving:
                lights = 'reverse'
            elif not moving and p['kind'] != 'done':
                lights = 'brake'
            elif moving and abs(st) > 12 and int(t * 3) % 2 == 0:
                lights = 'turn_left' if st < 0 else 'turn_right'
            else:
                lights = None
            park.paste_car(im, self.car, park.car_center(axle, hd), hd, st, lights)
        if p['kind'] in ('wrong_hit', 'done'):
            self.stamps(im, p, pose, lt, S)
        self.hud(im, p, pose, t, include_text=include_text)
        if p['kind'] == 'wrong_hit' and lt < 0.3:
            a = 16 * (1 - lt / 0.3)
            im = im.transform(im.size, Image.AFFINE, (1, 0, a * math.sin(t * 90), 0, 1, a * math.cos(t * 70)))
        if p['kind'] == 'rewind':
            im.alpha_composite(Image.new('RGBA', (W, H), (40, 60, 140, 40)))
        return im.convert('RGB')

    def stamps(self, im, p, pose, lt, S):
        top = Image.new('RGBA', (W * 2, H * 2), (0, 0, 0, 0))
        td = ImageDraw.Draw(top)
        if p['kind'] == 'wrong_hit' and pose:
            c = park.car_center(pose[0], pose[1])
            s = 1 + 0.35 * max(0, 1 - lt / 0.18)
            self.stamp_x(td, c[0] * S, c[1] * S, 64 * S * s)
        if p['kind'] == 'done':
            s = 1 + 0.35 * max(0, 1 - lt / 0.2)
            cx, cy = (self.box[0] + self.box[2]) / 2, self.box[1] - 4
            if self.plan['scene'] == 'street':
                cy = self.box[1] - 70
            self.stamp_check(td, cx * S, cy * S, 58 * S * s)
        im.alpha_composite(top.reduce(2))

    def show_cue(self, p, lt):
        if p['kind'] == 'step' and p['seg']['kind'] == 'approach':
            return lt > p['pre'] + p['motion'] * 0.5
        if p['kind'] == 'step' and p['i'] == 1:
            return lt < p['pre'] + 0.25
        return False

    def cue(self, od, pose, S):
        axle, hd = pose[0], pose[1]
        col = RED + (255,)
        if self.plan['scene'] == 'lot':
            m = park.mirror_point(axle, hd, -1)
            y0 = self.plan['layout']['open']
            od.line([(m[0] * S, y0 * S), (m[0] * S, m[1] * S)], fill=col, width=6 * S)
            od.ellipse([(m[0] - 9) * S, (m[1] - 9) * S, (m[0] + 9) * S, (m[1] + 9) * S], fill=col)
        else:
            x = self.plan['front_car'] - park.CAR_L / 2
            y0, y1 = self.plan['layout']['curb'], self.plan['layout']['travel_mid'] + 70
            od.line([(x * S, y0 * S), (x * S, y1 * S)], fill=col, width=6 * S)

    @staticmethod
    def stamp_x(d, cx, cy, r):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(235, 40, 50, 235), outline=(255, 255, 255, 255), width=int(r * 0.12))
        k = r * 0.45
        for a, b in (((cx - k, cy - k), (cx + k, cy + k)), ((cx + k, cy - k), (cx - k, cy + k))):
            d.line([a, b], fill=(255, 255, 255, 255), width=int(r * 0.22))

    @staticmethod
    def stamp_check(d, cx, cy, r):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(40, 190, 105, 240), outline=(255, 255, 255, 255), width=int(r * 0.12))
        d.line([(cx - r * 0.45, cy + r * 0.02), (cx - r * 0.1, cy + r * 0.38), (cx + r * 0.5, cy - r * 0.35)],
               fill=(255, 255, 255, 255), width=int(r * 0.2), joint='curve')

    def hud(self, im, p, pose, t, include_text=True):
        d = ImageDraw.Draw(im)
        is_ar = bool(self.cfg.get('_ar'))
        fam = self.cfg.get('font', 'cairo')
        st = pose[2] if pose else 0.0
        gear = pose[3] if pose else 'P'
        wh = self.wheel.rotate(-st / park.MAX_STEER * 450, resample=Image.BICUBIC)
        im.alpha_composite(wh, (75, 140))
        gc = {'D': (61, 220, 132), 'R': (255, 70, 70), 'P': (160, 168, 180)}[gear]
        if is_ar:
            lbl = {'D': 'D · أمام', 'R': 'R · خلف', 'P': 'P · توقف'}[gear]
        else:
            lbl = {'D': 'D · DRIVE', 'R': 'R · REVERSE', 'P': 'P · PARK'}[gear]
        f = font(24 if is_ar else 26, arabic=is_ar, family=fam if is_ar else None)
        disp_lbl = shape_text(lbl, rtl=True) if is_ar else lbl
        w = d.textlength(disp_lbl, font=f)
        d.rounded_rectangle([160 - w / 2 - 18, 322, 160 + w / 2 + 18, 366], 22, fill=gc)
        d.text((160, 344), disp_lbl, font=f, fill='#0b0e1a', anchor='mm')
        if pose and abs(st) > 3:
            turns = abs(st) / park.MAX_STEER * 1.5
            if is_ar:
                side = 'يسار' if st < 0 else 'يمين'
                txt = ('لف كامل ' if abs(st) > 30 else 'لف ') + side
                turn_txt = f'{turns:.1f} لفة {side}'
            else:
                side = 'LEFT' if st < 0 else 'RIGHT'
                txt = ('FULL LOCK ' if abs(st) > 30 else 'TURN ') + side
                turn_txt = f'{turns:.1f} turns {side}'
            f2 = font(22, arabic=is_ar, family=fam if is_ar else None)
            disp_t = shape_text(txt, rtl=True) if is_ar else txt
            d.text((160, 381), disp_t, font=f2, fill='#ffffff', anchor='mm', stroke_width=3, stroke_fill=(16, 18, 14))
            f3 = font(17, arabic=is_ar, family=fam if is_ar else None)
            disp_turn = shape_text(turn_txt, rtl=True) if is_ar else turn_txt
            tw = d.textlength(disp_turn, font=f3)
            d.rounded_rectangle([160 - tw / 2 - 12, 396, 160 + tw / 2 + 12, 422], 13, fill=(24, 30, 44, 220), outline=HILITE, width=2)
            d.text((160, 409), disp_turn, font=f3, fill=HILITE, anchor='mm')
        elif pose:
            f3 = font(18, arabic=is_ar, family=fam if is_ar else None)
            disp_st = shape_text('المقود مستقيم', rtl=True) if is_ar else 'WHEEL STRAIGHT'
            tw = d.textlength(disp_st, font=f3)
            d.rounded_rectangle([160 - tw / 2 - 12, 376, 160 + tw / 2 + 12, 408], 16, fill=(24, 30, 44, 200))
            d.text((160, 392), disp_st, font=f3, fill=(210, 222, 236), anchor='mm')
        # Live PiP Backup Camera Aid when reversing (real rear-bumper obstacle proximity + dynamic curved guide lines!)
        if pose and gear == 'R' and p['kind'] not in ('intro', 'card'):
            self._draw_backup_pip(im, d, pose, is_ar, fam)
        if not include_text:
            return
        x0 = 290
        maxw = W - x0 - 48
        colr = {
            'MISTAKE': (255, 70, 70), 'خطأ شائع': (255, 70, 70),
            'TRY AGAIN': (110, 160, 255), 'حاول مجدداً': (110, 160, 255),
            'DONE': (61, 220, 132), 'ممتاز': (61, 220, 132),
        }.get(p['pill'], (255, 212, 59))
        if p['pill']:
            pill(d, x0, 144, p['pill'], colr, size=25, rtl=is_ar, family=fam if is_ar else None,
                 align_right_x=(W - 48) if is_ar else None)
        size = 46 if is_ar else (58 if len(p['text']) < 48 else 50)
        if is_ar and len(p['text']) >= 46:
            size = 40
        draw_rich(d, x0, 210, p['text'], size, maxw, rtl=is_ar, family=fam if is_ar else None,
                  box=bool(self.cfg.get('caption_box', False)))
        if self.cfg.get('handle'):
            h_txt = str(self.cfg['handle'])
            h_ar = has_arabic(h_txt)
            d.text((W / 2, H - 150), shape_text(h_txt, rtl=True) if h_ar else h_txt,
                   font=font(30, arabic=h_ar, family=fam if h_ar else None),
                   fill=(255, 255, 255, 210), anchor='mm', stroke_width=3, stroke_fill=(16, 18, 14))

    def _draw_backup_pip(self, im, d, pose, is_ar, fam):
        """Render a crisp live Picture-in-Picture backup camera with steering guide arcs & real proximity distance."""
        axle, hd, st, _gear, _moving = pose
        pw, ph = 290, 210
        x0, y0 = 36, H - ph - 48
        x1, y1 = x0 + pw, y0 + ph

        # Compute real nearest obstacle distance from rear bumper center (3 samples)
        boxes = park.obstacles(self.plan)
        rear_pts = [
            park.body_point(axle, hd, -park.REAR_TO_AXLE, s_off)
            for s_off in (-park.CAR_W * 0.4, 0.0, park.CAR_W * 0.4)
        ]
        min_dist = 999.0
        for (bx0, by0, bx1, by1) in boxes:
            for (rx, ry) in rear_pts:
                dx = max(bx0 - rx, 0.0, rx - bx1)
                dy = max(by0 - ry, 0.0, ry - by1)
                dist = math.hypot(dx, dy)
                if dist < min_dist:
                    min_dist = dist
        if min_dist < 28:
            level_col, status_txt = (255, 62, 62), ('خطر! توقف' if is_ar else 'STOP!')
        elif min_dist < 78:
            level_col, status_txt = (255, 184, 48), ('انتبه' if is_ar else 'CAUTION')
        else:
            level_col, status_txt = (61, 220, 132), ('مسافة آمنة' if is_ar else 'CLEAR')

        # Glassmorphic dark camera monitor card
        pip = Image.new('RGBA', (pw, ph), (12, 16, 24, 232))
        pd = ImageDraw.Draw(pip)
        # Subtle asphalt perspective trapezoid floor inside camera feed
        pd.polygon([(0, ph), (pw, ph), (int(pw * 0.78), int(ph * 0.28)), (int(pw * 0.22), int(ph * 0.28))],
                   fill=(42, 46, 56, 235))
        pd.line([(0, int(ph * 0.28)), (pw, int(ph * 0.28))], fill=(88, 96, 114, 180), width=1)
        # Dynamic curved green/yellow/red trajectory lines shifted by steering angle
        curve_shift = (st / park.MAX_STEER) * 58.0
        for lx_base, side_s in ((int(pw * 0.16), -1), (int(pw * 0.84), 1)):
            pts = []
            for k in range(10):
                u = k / 9.0
                py_k = ph - 18 - u * (ph * 0.62)
                taper = side_s * (u * 52.0)
                bend = curve_shift * (u * u)
                pts.append((lx_base - taper + bend, py_k))
            pd.line(pts[:4], fill=(255, 64, 64, 235), width=4)
            pd.line(pts[3:7], fill=(255, 198, 42, 235), width=4)
            pd.line(pts[6:], fill=(61, 220, 132, 235), width=4)
        # Horizontal distance ticks
        for frac, col_t in ((0.76, (255, 64, 64, 210)), (0.56, (255, 198, 42, 210)), (0.38, (61, 220, 132, 210))):
            ry = int(ph * frac)
            span = int(pw * (0.28 + (frac - 0.38) * 0.45))
            bend = int(curve_shift * ((0.85 - frac) ** 2))
            pd.line([(pw // 2 - span + bend, ry), (pw // 2 + span + bend, ry)], fill=col_t, width=2)
        # Rear bumper bar indicator + border
        pd.rounded_rectangle([0, 0, pw - 1, ph - 1], radius=20, outline=level_col + (245,), width=3)
        hdr = 'كاميرا خلفية' if is_ar else 'REAR CAM'
        f_h = font(16, arabic=is_ar, family=fam if is_ar else None)
        pd.rounded_rectangle([10, 8, pw - 10, 38], radius=10, fill=(10, 14, 22, 210))
        pd.text((18, 23), shape_text(hdr, rtl=True) if is_ar else hdr, font=f_h, fill='#e6eef8', anchor='lm')
        pd.text((pw - 18, 23), shape_text(status_txt, rtl=True) if is_ar else status_txt, font=f_h, fill=level_col, anchor='rm')
        # Soft corner mask
        mask = Image.new('L', (pw, ph), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, pw - 1, ph - 1], radius=20, fill=255)
        im.paste(pip, (x0, y0), mask)

    def card(self, lt):
        is_ar = bool(self.cfg.get('_ar'))
        fam = self.cfg.get('font', 'cairo')
        accent = self.cfg.get('end_accent', '#f4c430')
        im = Image.new('RGBA', (W, H), (12, 16, 26, 255))
        d = ImageDraw.Draw(im)
        u = ease(lt / 0.35)
        dy = (1.0 - u) * 28.0
        for gx in range(0, W, 72):
            d.line([(gx, 0), (gx, H)], fill=(24, 30, 46, 140), width=1)
        for gy in range(0, H, 72):
            d.line([(0, gy), (W, gy)], fill=(24, 30, 46, 140), width=1)
        cx0, cy0, cx1, cy1 = 104, int(520 + dy), W - 104, int(1360 + dy)
        d.rounded_rectangle([cx0, cy0, cx1, cy1], radius=44, fill=(18, 22, 34, 240), outline=accent, width=3)
        tag = self.cfg.get('end_tag') or ('تعليم القيادة' if is_ar else 'PARKING TIPS')
        t_ar = has_arabic(tag)
        f_tag = font(26, arabic=t_ar, family=fam if t_ar else None)
        disp_tag = shape_text(tag, rtl=True) if t_ar else tag
        tw = d.textlength(disp_tag, font=f_tag) + 52
        d.rounded_rectangle([W / 2 - tw / 2, cy0 + 110, W / 2 + tw / 2, cy0 + 162], radius=26,
                            fill=(26, 32, 48), outline=accent, width=2)
        d.text((W / 2, cy0 + 136), disp_tag, font=f_tag, fill=accent, anchor='mm')

        cta = self.cfg.get('end_text') or ('تابع للمزيد من دروس الركن' if is_ar else 'FOLLOW FOR MORE')
        c_ar = has_arabic(cta)
        f_cta = font(50 if c_ar else 60, arabic=c_ar, family=fam if c_ar else None)
        d.text((W / 2, cy0 + 275), shape_text(cta, rtl=True) if c_ar else cta,
               font=f_cta, fill='#ffffff', anchor='mm')

        h_txt = str(self.cfg.get('handle') or '')
        if h_txt:
            h_ar = has_arabic(h_txt)
            f_h = font(38, arabic=h_ar, family=fam if h_ar else None)
            disp_h = shape_text(h_txt, rtl=True) if h_ar else h_txt
            pw = max(460, d.textlength(disp_h, font=f_h) + 120)
            hy = cy0 + 435
            d.rounded_rectangle([W / 2 - pw / 2, hy - 48, W / 2 + pw / 2, hy + 48], radius=48, fill=accent)
            d.text((W / 2, hy), disp_h, font=f_h, fill='#0b0e1a', anchor='mm')

        chips = [('حفظ', '#f4c430'), ('تعليق', '#27e0c4'), ('إعجاب', '#ff3b6b')] if is_ar else [('SAVE', '#f4c430'), ('COMMENT', '#27e0c4'), ('LIKE', '#ff3b6b')]
        f_ch = font(25, arabic=is_ar, family=fam if is_ar else None)
        chy = cy0 + 625
        for idx, (lbl, col) in enumerate(chips):
            chx = W / 2 + (idx - 1) * 230
            d.rounded_rectangle([chx - 94, chy - 36, chx + 94, chy + 36], radius=36, fill=(24, 28, 42), outline=(66, 74, 96), width=2)
            d.ellipse([chx - 62, chy - 10, chx - 42, chy + 10], fill=col)
            d.text((chx + 14, chy), shape_text(lbl, rtl=True) if is_ar else lbl, font=f_ch, fill='#f0f2f8', anchor='mm')
        return im.convert('RGB')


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


def _write_wav(path, samples):
    pcm = (np.clip(samples, -1, 1) * 32767).astype('<i2')
    with wave.open(path, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(pcm.tobytes())


_WORKER_R = None
_WORKER_FPS = 30


def _init_worker(cfg, plan, ph_lite, total, fps):
    global _WORKER_R, _WORKER_FPS
    _WORKER_R = Renderer(cfg, plan, ph_lite, total)
    _WORKER_FPS = fps


def _render_frame(i):
    return _WORKER_R.frame(i / _WORKER_FPS).tobytes()


# ------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('lesson')
    ap.add_argument('--voice', choices=['free', 'elevenlabs', 'openrouter', 'files', 'none'])
    ap.add_argument('--voice-preset', help='Arabic/ElevenLabs preset (hamed|saleh|taim|shakir|george|...) or voice ID')
    ap.add_argument('--lang', choices=['ar', 'en'])
    ap.add_argument('--brand', help='path to brand.json, or "none" to disable brand defaults')
    ap.add_argument('--out')
    ap.add_argument('--pack', action='store_true', help='output cleanly to out/<name>/video.mp4')
    ap.add_argument('--audio-only', action='store_true', help='export only mixed audio WAV to preview pronunciation')
    ap.add_argument('--fast', action='store_true', help='15 fps draft (540x960 for --scene-timeline)')
    ap.add_argument('--still', type=float, help='save one PNG frame at this second')
    ap.add_argument('--music', help='built-in mood (calm|upbeat|none) or path to a royalty-free audio file')
    ap.add_argument('--workers', type=int, default=0, help='parallel render workers (0 = auto, 1 = single process)')
    ap.add_argument('--engine', choices=['pillow', 'motion'], default='pillow',
                    help='visual renderer: pillow (lightweight default) or motion (Revideo MIT Canvas2D)')
    ap.add_argument('--auto-diacritize', action='store_true',
                    help='opt-in contextual Arabic diacritization via OpenRouter (requires OPENROUTER_API_KEY)')
    ap.add_argument('--broadcast-audio', action='store_true',
                    help='apply voice clarity polish + two-pass EBU R128 (-14 LUFS) broadcast loudness mastering')
    ap.add_argument('--publish-pack', action='store_true',
                    help='also export thumbnail.png, subtitles.ass, subtitles.srt, and post.txt next to the MP4')
    ap.add_argument('--tts-workers', type=int, default=4, help='concurrent TTS synthesis threads (default: 4)')
    ap.add_argument('--shared-timeline', action='store_true', help='finalize rendered MP4 through shared allskill_core timeline')
    ap.add_argument('--scene-timeline', action='store_true', help='export scene-level editable assets and compose via allskill_core')
    ap.add_argument('--export-project', help='write editable schema-v1 project JSON when using --scene-timeline')
    add_broadcast_args(ap)
    a = ap.parse_args()
    if (a.shared_timeline or a.scene_timeline) and (a.audio_only or a.still is not None):
        ap.error('--shared-timeline / --scene-timeline requires a full video render')
    if a.engine == 'motion' and (a.audio_only or a.still is not None):
        ap.error('--engine motion requires a full video render')

    cfg = load_lesson(a.lesson, a.voice, a.lang, a.brand)
    base = os.path.splitext(os.path.basename(a.lesson))[0]
    print(f'Lesson: {cfg.get("title", base)} | {cfg["method"]} | lang: {cfg["lang"]} | voice: {cfg["voice"]}')
    plan, ph, total = build(
        cfg, os.path.dirname(os.path.abspath(a.lesson)),
        voice_preset=a.voice_preset,
        auto_diacritize=bool(a.auto_diacritize),
        broadcast_audio=bool(a.broadcast_audio or a.voice_polish),
        tts_workers=max(1, int(a.tts_workers)),
    )
    r = Renderer(cfg, plan, ph, total)
    fps = 15 if a.fast else 30

    if a.audio_only:
        out_wav = a.out or os.path.join('out', base, 'preview-audio.wav')
        os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
        _write_wav(out_wav, mix(cfg, ph, total, a.music))
        print(f'audio -> {out_wav} ({total:.1f}s)')
        return
    if a.still is not None:
        out = a.out or f'{base}-{a.still:.1f}s.png'
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        r.frame(min(a.still, total - 0.01)).save(out)
        print('Saved', out)
        return

    out = a.out or (os.path.join('out', base, 'video.mp4') if a.pack else os.path.join('out', base + '.mp4'))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)

    if a.scene_timeline:
        asset_dir = os.path.splitext(os.path.abspath(out))[0] + '-scene-assets'
        os.makedirs(asset_dir, exist_ok=True)
        size = (540, 960) if a.fast else (W, H)
        scene_assets = {}
        voice_assets = {}
        for idx, p in enumerate(ph):
            sample_t = p['t0'] + min(p['dur'] * 0.65, max(0.05, p['dur'] - 0.05))
            im = r.frame(sample_t, include_text=False)
            if a.fast:
                im = im.resize(size, Image.BILINEAR)
            png_path = os.path.join(asset_dir, f'phase-{idx:02d}.png')
            im.save(png_path)
            scene_assets[idx] = png_path
            if p.get('pcm') is not None:
                v_path = os.path.join(asset_dir, f'voice-{idx:02d}.wav')
                _write_wav(v_path, p['pcm'])
                voice_assets[idx] = v_path
                p['voice_dur'] = len(p['pcm']) / RATE
        project, assets = parking_to_scene_project(
            cfg, ph, scene_assets, voice_assets=voice_assets or None,
            width=size[0], height=size[1], fps=fps,
        )
        proj_path = a.export_project or os.path.join(asset_dir, 'project.json')
        os.makedirs(os.path.dirname(os.path.abspath(proj_path)), exist_ok=True)
        with open(proj_path, 'w', encoding='utf-8') as fh:
            json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
        result = render_with_broadcast_args(
            project, assets, out, a, asset_dir=asset_dir,
            accent_color=str(cfg.get('end_accent', '#ffd43b')),
        )
        print(f'scene timeline -> {result.path} [{result.quality.status}] | project: {proj_path}')
        return

    from allskill_core.publish_pack import (
        build_video_encode_args,
        export_publish_pack,
        master_wav_broadcast,
        pcm_audio_summary,
    )
    wav = out + '.wav'
    mixed_pcm = mix(cfg, ph, total, a.music)
    _write_wav(wav, mixed_pcm)
    if a.broadcast_audio:
        m_res = master_wav_broadcast(wav, target_lufs=float(a.loudness_target or -14.0))
        if m_res.get('mastered'):
            print(f"broadcast audio -> {m_res.get('integrated_lufs')} LUFS | {m_res.get('true_peak_dbtp')} dBTP")
    dur_s, peak_db, vol_st = pcm_audio_summary(mixed_pcm, RATE)
    if a.engine == 'motion':
        repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        motion_dir = os.path.join(repo_root, 'motion-engine')
        render_script = os.path.join(motion_dir, 'render.mjs')
        if not os.path.isfile(render_script) or not os.path.isdir(os.path.join(motion_dir, 'node_modules')):
            if os.path.exists(wav):
                os.remove(wav)
            raise SystemExit('Revideo motion engine is not installed. Run: cd motion-engine && npm install')
        size = (540, 960) if a.fast else (W, H)
        bg_tmp = out + '.bg.png'
        r.bg.convert('RGB').save(bg_tmp)
        boxes = park.obstacles(plan)
        frames_data = []
        sample_n = int(total * 30)
        for i in range(sample_n):
            tt = i / 30.0
            p = r.phase(tt)
            pose = r.pose(p, tt)
            if pose:
                ax, hd, st_ang, gr, _mv = pose
                cx, cy = park.car_center(ax, hd)
                odist = 140.0
                for bx0, by0, bx1, by1 in boxes:
                    rx, ry = park.body_point(ax, hd, -park.REAR_TO_AXLE, 0)
                    dx = max(bx0 - rx, 0.0, rx - bx1)
                    dy = max(by0 - ry, 0.0, ry - by1)
                    odist = min(odist, math.hypot(dx, dy))
            else:
                cx, cy, hd, st_ang, gr, odist = 540.0, 960.0, 0.0, 0.0, 'P', 140.0
            frames_data.append({
                't': round(tt, 3),
                'cx': round(float(cx), 2),
                'cy': round(float(cy), 2),
                'hd': round(float(hd), 2),
                'steer': round(float(st_ang), 2),
                'gear': str(gr),
                'kind': str(p['kind']),
                'pill': str(p.get('pill') or ''),
                'text': str(p.get('text') or ''),
                'obs_dist': round(float(odist), 1),
            })
        bx0, by0, bx1, by1 = r.box
        spec_out = {
            'title': cfg.get('title'),
            'lang': cfg.get('lang', 'ar'),
            'font': cfg.get('font', 'cairo'),
            'car': cfg.get('car', '#f4c430'),
            'method': cfg.get('method'),
            'handle': cfg.get('handle'),
            'end_tag': cfg.get('end_tag'),
            'end_text': cfg.get('end_text'),
            'total': float(total),
            'target': {'x': (bx0 + bx1) / 2, 'y': (by0 + by1) / 2, 'w': bx1 - bx0, 'h': by1 - by0},
            'frames': frames_data,
        }
        spec_tmp = out + '.motion.json'
        vid_tmp = out + '.silent.mp4'
        with open(spec_tmp, 'w', encoding='utf-8') as fh:
            json.dump(spec_out, fh, ensure_ascii=False)
        try:
            subprocess.run(
                [
                    'node', render_script,
                    '--skill', 'parking',
                    '--spec', spec_tmp,
                    '--bg', bg_tmp,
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
            for tmp_p in (spec_tmp, bg_tmp, vid_tmp, wav):
                if os.path.exists(tmp_p):
                    os.remove(tmp_p)
        print(f'\nMotion Done: {out}')
        print(f'verify -> duration: {dur_s:.1f}s | max_volume: {peak_db:.1f} dB | {vol_st}')
        if a.publish_pack:
            segs = [{'t0': p['t0'], 'dur': p['dur'], 'text': p.get('text') or ''} for p in ph if p.get('text')]
            pp = export_publish_pack(out, title=str(cfg.get('title') or base), segments=segs, handle=cfg.get('handle'), total_duration=dur_s)
            print('publish pack ->', ', '.join(sorted(pp.keys())))
        return
    n = int(total * fps)
    workers = a.workers if a.workers > 0 else min(os.cpu_count() or 2, 6)
    ff_exe = voice.ffmpeg_bin()
    v_enc = build_video_encode_args(ff_exe, fast=bool(a.fast), fps=float(fps), hwaccel=bool(a.hwaccel))
    render_out = out
    temporary_dir = None
    if a.shared_timeline:
        temporary_dir = tempfile.TemporaryDirectory(prefix='allskill-parking-source-')
        render_out = os.path.join(temporary_dir.name, 'parking-render.mp4')
    print(f'Rendering {n} frames ({total:.1f}s at {fps} fps, {workers} workers, {v_enc[1]})...')
    ff = subprocess.Popen(
        [ff_exe, '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
         '-r', str(fps), '-i', '-', '-i', wav, *v_enc, '-c:a', 'aac', '-b:a', '160k', '-shortest',
         '-movflags', '+faststart', render_out],
        stdin=subprocess.PIPE,
    )
    if workers > 1 and n >= 30:
        from concurrent.futures import ProcessPoolExecutor
        ph_lite = [{k: v for k, v in p.items() if k != 'pcm'} for p in ph]
        with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker, initargs=(cfg, plan, ph_lite, total, fps)) as ex:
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
        segs = [{'t0': p['t0'], 'dur': p['dur'], 'text': p.get('text') or ''} for p in ph if p.get('text')]
        pp = export_publish_pack(render_out, title=str(cfg.get('title') or base), segments=segs, handle=cfg.get('handle'), total_duration=dur_s)
        print('publish pack ->', ', '.join(sorted(pp.keys())))
    if a.shared_timeline:
        try:
            export_rendered_skill('parking-tutorial', str(cfg.get('title', base)), render_out, out, n / fps, W, H, fps)
            print(f'shared timeline -> {out}')
        finally:
            temporary_dir.cleanup()


if __name__ == '__main__':
    main()
