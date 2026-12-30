"""Shared production acceleration, Pro Thumbnail Designer, Multi-Aspect reframing & Publish Pack helpers.

Provides:
  - GPU-accelerated H.264 encoder resolution (nvenc/qsv/amf with libx264 fallback).
  - Broadcast audio mastering (two-pass EBU R128 -14 LUFS).
  - Instant NumPy PCM peak/RMS verification (skips extra FFmpeg volumedetect pass).
  - Pro Thumbnail Designer (cinematic scrim + crisp shaped Arabic RTL Cairo-Black hook + gold badge).
  - Studio-framed Multi-Aspect video reframing (9:16, 16:9, 1:1, 4:5 with ambient blurred backdrop, zero text clipping).
  - One-click Publish Pack export: thumbnail.png + thumbnail-raw.png + subtitles.ass + subtitles.srt + post.txt.
"""

from __future__ import annotations

import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .arabic import has_arabic, shape_text
from .audio_engine import normalize_loudness
from .color_grading import get_encoding_preset, resolve_encoder_args
from .fonts import default_arabic_font_path, default_latin_font_path, load_truetype_font
from .subtitles import SubtitleCue, WordTiming, write_subtitles
from .voice_compat import ffmpeg_bin

ASPECT_DIMENSIONS: Dict[str, Tuple[int, int]] = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
}

ASPECT_DIMENSIONS_FAST: Dict[str, Tuple[int, int]] = {
    "9:16": (540, 960),
    "16:9": (1280, 720),
    "1:1": (720, 720),
    "4:5": (720, 900),
}


def build_video_encode_args(
    executable: str,
    *,
    fast: bool = False,
    fps: float = 30.0,
    hwaccel: bool = False,
) -> List[str]:
    """Return FFmpeg video codec + tuning flags with optional safe GPU acceleration."""
    if hwaccel:
        preset = get_encoding_preset("draft" if fast else "social_hq")
        codec, args = resolve_encoder_args(executable, preset, fps, hwaccel=True)
        return ["-c:v", codec, *args, "-pix_fmt", "yuv420p"]
    return [
        "-c:v", "libx264",
        "-preset", "veryfast" if fast else "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
    ]


def master_wav_broadcast(
    wav_path: str,
    *,
    target_lufs: float = -14.0,
    target_tp: float = -1.0,
) -> Dict[str, Any]:
    """Apply exact two-pass EBU R128 loudness mastering in place on a mixed WAV."""
    src = Path(wav_path)
    if not src.is_file():
        return {"mastered": False, "reason": "wav_missing"}
    with tempfile.TemporaryDirectory(prefix="ars-master-") as tmp:
        out_tmp = os.path.join(tmp, "mastered.wav")
        metrics = normalize_loudness(
            str(src),
            out_tmp,
            target_lufs=target_lufs,
            target_tp=target_tp,
            two_pass=True,
        )
        os.replace(out_tmp, str(src))
        return {
            "mastered": True,
            "integrated_lufs": metrics.integrated_lufs,
            "true_peak_dbtp": metrics.true_peak_dbtp,
        }


def pcm_audio_summary(samples: np.ndarray, sample_rate: int = 44100) -> Tuple[float, float, str]:
    """Instant NumPy audio peak & duration summary (zero extra FFmpeg subprocess!)."""
    arr = np.asarray(samples, dtype=np.float32)
    dur = len(arr) / float(max(1, sample_rate))
    peak = float(np.max(np.abs(arr))) if len(arr) else 0.0
    peak_db = 20.0 * math.log10(max(peak, 1e-9))
    status = "WARN (silent!)" if peak_db <= -60.0 else "OK"
    return round(dur, 1), round(peak_db, 1), status


def build_cues_from_segments(
    segments: Sequence[Dict[str, Any]],
) -> List[SubtitleCue]:
    """Convert beat/line dicts (`t0`, `dur`/`t1`, `text`, optional `word_timings`) into SubtitleCue list."""
    cues: List[SubtitleCue] = []
    for seg in segments:
        raw_txt = re.sub(r"[*^_~]", "", str(seg.get("text") or "")).strip()
        if not raw_txt:
            continue
        t0 = float(seg.get("t0", 0.0))
        t1 = float(seg["t1"]) if "t1" in seg else (t0 + float(seg.get("dur", 2.0)))
        if t1 <= t0 + 0.05:
            continue
        wts: List[WordTiming] = []
        for wt in seg.get("word_timings") or []:
            w_str = str(wt.get("word") or wt.get("text") or "").strip()
            if not w_str:
                continue
            ws = float(wt.get("start", wt.get("t0", 0.0)))
            we = float(wt.get("end", wt.get("t1", ws + 0.1)))
            if ws < t0 and we <= (t1 - t0) + 0.25:
                ws += t0
                we += t0
            wts.append(WordTiming(word=w_str, start=round(ws, 3), end=round(max(ws + 0.02, we), 3)))
        cues.append(
            SubtitleCue(
                index=len(cues) + 1,
                start=round(t0, 3),
                end=round(t1, 3),
                text=raw_txt,
                speaker=str(seg.get("speaker") or "") or None,
                word_timings=wts,
            )
        )
    return cues


def _wrap_headline(text: str, font: Any, max_w: float, is_ar: bool, max_lines: int = 2) -> List[str]:
    words = [w for w in re.split(r"\s+", text.strip()) if w]
    if not words:
        return []
    lines: List[str] = []
    cur = ""
    for wd in words:
        cand = f"{cur} {wd}".strip()
        shaped = shape_text(cand, rtl=True) if is_ar else cand
        if font.getlength(shaped) > max_w and cur:
            lines.append(cur)
            cur = wd
            if len(lines) >= max_lines - 1:
                break
        else:
            cur = cand
    if cur:
        lines.append(cur)
    # Append remaining words cleanly if truncated
    used = sum(len(ln.split()) for ln in lines)
    if used < len(words) and lines:
        rem = " ".join(words[used:])
        cand = f"{lines[-1]} {rem}".strip()
        shaped = shape_text(cand, rtl=True) if is_ar else cand
        if font.getlength(shaped) <= max_w * 1.08:
            lines[-1] = cand
        elif not lines[-1].endswith("…"):
            lines[-1] = lines[-1] + "…"
    return lines[:max_lines]


def design_pro_thumbnail(
    raw_image_path: str,
    out_path: str,
    *,
    title: str,
    badge: Optional[str] = None,
    handle: Optional[str] = None,
    accent_rgb: Tuple[int, int, int] = (245, 196, 69),
) -> str:
    """Create a YouTube/Reels-grade designed thumbnail from a raw video frame.

    Adds subtle top/bottom dark cinematic gradient scrims, crisp gold accent bars,
    a top pill badge, and bold Arabic RTL (Cairo-Black) hook typography with thick
    dark stroke (no heavy opaque boxes obscuring the frame).
    """
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

    img = Image.open(raw_image_path).convert("RGBA")
    w, h = img.size

    # Slight contrast + vibrance punch so the thumbnail pops in feeds
    rgb_base = ImageEnhance.Contrast(img.convert("RGB")).enhance(1.07)
    rgb_base = ImageEnhance.Color(rgb_base).enhance(1.10)

    # Frosted dark top/bottom studio gradient so any baked-in video title/handle never double-overlaps!
    blurred = rgb_base.filter(ImageFilter.GaussianBlur(radius=max(10, int(min(w, h) * 0.025)))).convert("RGBA")
    canvas = rgb_base.convert("RGBA")
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    top_solid = int(h * 0.21)
    top_fade = int(h * 0.31)
    for y in range(top_fade):
        a = 255 if y < top_solid else int(255 * (1.0 - (y - top_solid) / max(1, top_fade - top_solid)))
        md.line([(0, y), (w, y)], fill=a)
    bot_solid = int(h * 0.065)
    bot_fade = int(h * 0.14)
    for i in range(bot_fade):
        y = h - 1 - i
        a = 255 if i < bot_solid else int(255 * (1.0 - (i - bot_solid) / max(1, bot_fade - bot_solid)))
        md.line([(0, y), (w, y)], fill=a)
    canvas = Image.composite(blurred, canvas, mask)

    # Deep dark cinematic scrim over the frosted header/footer strips
    scrim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    for y in range(top_fade):
        if y < top_solid:
            a = 228
        else:
            u = 1.0 - (y - top_solid) / max(1, top_fade - top_solid)
            a = int(228 * (u ** 1.5))
        sd.line([(0, y), (w, y)], fill=(6, 10, 18, a))
    for i in range(bot_fade):
        y = h - 1 - i
        if i < bot_solid:
            a = 232
        else:
            u = 1.0 - (i - bot_solid) / max(1, bot_fade - bot_solid)
            a = int(232 * (u ** 1.5))
        sd.line([(0, y), (w, y)], fill=(6, 10, 18, a))
    canvas = Image.alpha_composite(canvas, scrim)

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    ar, ag, ab = accent_rgb

    # Subtle golden corner accents (broadcast magazine polish)
    pad = max(18, int(min(w, h) * 0.032))
    arm = max(28, int(min(w, h) * 0.065))
    lw = max(3, int(min(w, h) * 0.0055))
    for cx, cy, dx, dy in (
        (pad, pad, 1, 1),
        (w - pad, pad, -1, 1),
        (pad, h - pad, 1, -1),
        (w - pad, h - pad, -1, -1),
    ):
        draw.line([(cx, cy + dy * arm), (cx, cy), (cx + dx * arm, cy)], fill=(ar, ag, ab, 215), width=lw)

    clean_title = re.sub(r"[*^_~]+", "", (title or "")).strip()
    is_ar = has_arabic(clean_title)
    font_path = default_arabic_font_path("black", "cairo") if is_ar else default_latin_font_path()

    # Optional pill badge at top center
    badge_txt = (badge or ("ملخص سريع" if is_ar else "FEATURED")).strip()
    if badge_txt:
        b_ar = has_arabic(badge_txt)
        b_font_path = default_arabic_font_path("bold", "cairo") if b_ar else default_latin_font_path(bold_only=True)
        b_sz = max(16, int(min(w, h) * 0.036))
        b_font = load_truetype_font(b_font_path, b_sz, weight="bold")
        b_disp = shape_text(badge_txt, rtl=True) if b_ar else badge_txt
        bw = b_font.getlength(b_disp)
        pill_w = bw + b_sz * 2.1
        pill_h = b_sz * 1.95
        px0 = (w - pill_w) / 2.0
        py0 = pad + int(h * 0.015)
        draw.rounded_rectangle(
            [px0, py0, px0 + pill_w, py0 + pill_h],
            radius=pill_h / 2.0,
            fill=(10, 14, 24, 205),
            outline=(ar, ag, ab, 235),
            width=max(2, lw - 1),
        )
        draw.text((w / 2.0, py0 + pill_h / 2.0), b_disp, font=b_font, fill=(ar, ag, ab, 255), anchor="mm")
        title_top = py0 + pill_h + int(h * 0.025)
    else:
        title_top = pad + int(h * 0.04)

    # Bold high-CTR headline in upper safe zone (auto-fit font size)
    if clean_title:
        max_w = w * 0.86
        sz = max(28, int(min(w, h) * (0.095 if h >= w else 0.11)))
        min_sz = max(20, int(sz * 0.55))
        fnt = load_truetype_font(font_path, sz)
        lines = _wrap_headline(clean_title, fnt, max_w, is_ar, max_lines=2)
        while sz > min_sz:
            fnt = load_truetype_font(font_path, sz)
            lines = _wrap_headline(clean_title, fnt, max_w, is_ar, max_lines=2)
            widest = max((fnt.getlength(shape_text(ln, rtl=True) if is_ar else ln) for ln in lines), default=0.0)
            if widest <= max_w:
                break
            sz -= 3

        stroke_w = max(4, int(sz * 0.11))
        step = int(sz * 1.32)
        y_cur = title_top + sz * 0.55
        for idx, ln in enumerate(lines):
            disp = shape_text(ln, rtl=True) if is_ar else ln
            fill_col = (255, 255, 255, 255) if idx == 0 else (ar, ag, ab, 255)
            # Soft drop shadow
            draw.text(
                (w / 2.0, y_cur + max(3, stroke_w // 2)),
                disp,
                font=fnt,
                fill=(0, 0, 0, 175),
                anchor="mm",
                stroke_width=stroke_w + 2,
                stroke_fill=(0, 0, 0, 175),
            )
            draw.text(
                (w / 2.0, y_cur),
                disp,
                font=fnt,
                fill=fill_col,
                anchor="mm",
                stroke_width=stroke_w,
                stroke_fill=(10, 13, 20, 255),
            )
            y_cur += step

    # Brand handle pill at bottom center
    if handle and str(handle).strip():
        h_txt = str(handle).strip()
        h_ar = has_arabic(h_txt)
        h_sz = max(15, int(min(w, h) * 0.032))
        h_font_path = default_arabic_font_path("bold", "cairo") if h_ar else default_latin_font_path(bold_only=True)
        h_font = load_truetype_font(h_font_path, h_sz, weight="bold")
        h_disp = shape_text(h_txt, rtl=True) if h_ar else h_txt
        draw.text(
            (w / 2.0, h - pad - h_sz * 0.8),
            h_disp,
            font=h_font,
            fill=(240, 244, 252, 230),
            anchor="mm",
            stroke_width=max(2, h_sz // 7),
            stroke_fill=(8, 10, 16, 220),
        )

    final_img = Image.alpha_composite(canvas, overlay).convert("RGB")
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    final_img.save(out_path, format="PNG", optimize=True)
    return str(out_path)


def reframe_video_aspect(
    src_video: str,
    dst_video: str,
    aspect: str,
    *,
    fast: bool = False,
    hwaccel: bool = False,
) -> str:
    """Reframe a master video cleanly into 9:16, 16:9, 1:1, or 4:5 with studio blurred backdrop (never clips text)."""
    dims_map = ASPECT_DIMENSIONS_FAST if fast else ASPECT_DIMENSIONS
    if aspect not in dims_map:
        raise ValueError(f"Unsupported aspect {aspect!r}. Choose from: {', '.join(dims_map)}")
    tw, th = dims_map[aspect]
    src_p = Path(src_video).resolve()
    dst_p = Path(dst_video).resolve()
    dst_p.parent.mkdir(parents=True, exist_ok=True)

    ff = ffmpeg_bin()
    v_enc = build_video_encode_args(ff, fast=fast, fps=30.0, hwaccel=hwaccel)
    # Studio ambient framing: blurred darkened full-bleed background + crisp aspect-preserved foreground centered
    vf = (
        f"[0:v]split=2[bg][fg];"
        f"[bg]scale={tw}:{th}:force_original_aspect_ratio=increase,"
        f"crop={tw}:{th},gblur=sigma=28,eq=brightness=-0.16:saturation=0.88[bg_blur];"
        f"[fg]scale={tw}:{th}:force_original_aspect_ratio=decrease[fg_fit];"
        f"[bg_blur][fg_fit]overlay=(W-w)/2:(H-h)/2:shortest=1[vout]"
    )
    cmd = [
        ff, "-y", "-v", "error",
        "-i", str(src_p),
        "-filter_complex", vf,
        "-map", "[vout]",
        "-map", "0:a?",
        *v_enc,
        "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart",
        str(dst_p),
    ]
    subprocess.run(cmd, check=True, timeout=600)
    return str(dst_p)


def export_publish_pack(
    video_path: str,
    *,
    title: str,
    segments: Sequence[Dict[str, Any]],
    handle: Optional[str] = None,
    thumb_time: Optional[float] = None,
    total_duration: Optional[float] = None,
    pro_thumbnail: bool = True,
    thumb_badge: Optional[str] = None,
) -> Dict[str, str]:
    """Generate a ready-to-publish bundle right next to the rendered video:

      - thumbnail.png (Pro designed high-CTR thumbnail with Arabic hook typography)
      - thumbnail-raw.png (clean raw frame backup)
      - subtitles.ass (transparent Arabic RTL karaoke)
      - subtitles.srt (BiDi RLM marked)
      - post.txt (Arabic social caption ready to paste)
    """
    vpath = Path(video_path).resolve()
    out_dir = vpath.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = vpath.stem
    prefix = "" if stem == "video" else f"{stem}-"
    created: Dict[str, str] = {}

    # 1) Thumbnail frame + Pro Thumbnail Designer
    thumb_p = out_dir / f"{prefix}thumbnail.png"
    raw_thumb_p = out_dir / f"{prefix}thumbnail-raw.png"
    sample_t = thumb_time if thumb_time is not None else min(3.2, max(0.8, (total_duration or 6.0) * 0.25))
    try:
        subprocess.run(
            [
                ffmpeg_bin(), "-y", "-v", "error",
                "-ss", f"{max(0.0, sample_t):.2f}",
                "-i", str(vpath),
                "-frames:v", "1",
                str(raw_thumb_p),
            ],
            check=True,
            timeout=45,
        )
        if raw_thumb_p.is_file():
            created["thumbnail_raw"] = str(raw_thumb_p)
            if pro_thumbnail:
                try:
                    design_pro_thumbnail(
                        str(raw_thumb_p),
                        str(thumb_p),
                        title=title or stem,
                        badge=thumb_badge,
                        handle=handle,
                    )
                    created["thumbnail"] = str(thumb_p)
                except Exception:
                    shutil.copy2(raw_thumb_p, thumb_p)
                    created["thumbnail"] = str(thumb_p)
            else:
                shutil.copy2(raw_thumb_p, thumb_p)
                created["thumbnail"] = str(thumb_p)
    except Exception:
        pass

    # 2) ASS karaoke + BiDi SRT subtitles
    cues = build_cues_from_segments(segments)
    if cues:
        ass_p = out_dir / f"{prefix}subtitles.ass"
        srt_p = out_dir / f"{prefix}subtitles.srt"
        write_subtitles(cues, str(ass_p), fmt="ass")
        write_subtitles(cues, str(srt_p), fmt="srt", rtl_mark=True)
        created["subtitles_ass"] = str(ass_p)
        created["subtitles_srt"] = str(srt_p)

    # 3) Social post text
    post_p = out_dir / f"{prefix}post.txt"
    clean_title = re.sub(r"[*^_~]", "", title or stem).strip()
    hook = cues[0].text if cues else ""
    lines = [clean_title]
    if hook and hook != clean_title:
        lines.extend(["", hook])
    lines.append("")
    lines.append("شاهد الفيديو كاملاً وشاركنا رأيك في التعليقات!")
    if handle:
        lines.append(str(handle).strip())
    lines.append("#ريلز #فيديو #محتوى_عربي")
    post_p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    created["post"] = str(post_p)
    return created
