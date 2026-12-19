"""Automated Quality Control Verifier for kids-stories MP4 outputs (Audio + Frames + Flicker + Sync)."""
import json
import os
import re
import subprocess
import sys
import numpy as np
from PIL import Image

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'engine', 'audio'))
import voice as V  # noqa: E402

QUALITY_RULES_PATH = os.path.join(SKILL_ROOT, 'config', 'quality_rules.json')


def verify_lipsync_alignment(payload):
    """Ensure every scene's lip-sync frame track matches exact scene duration & speech window."""
    issues = []
    fps = payload.get('fps', 30)
    for sc in payload.get('scenes', []):
        frames = sc.get('frames', 0)
        mf = sc.get('mouthFrames', [])
        if len(mf) != frames:
            issues.append(f"{sc['id']}: mouthFrames length {len(mf)} != scene frames {frames}")
            continue
        sp0 = sc.get('speechStartFrame', 0)
        sp1 = min(frames, sp0 + sc.get('speechFrames', 0))
        if sp0 > 3:
            pre_open = [f['o'] for f in mf[:sp0 - 2]]
            if any(v > 0.15 for v in pre_open):
                issues.append(f"{sc['id']}: mouth opened before speechStartFrame ({sp0})")
        if sp1 > sp0 + 4:
            active_max = max(f['o'] for f in mf[sp0:sp1])
            if active_max <= 0.05:
                issues.append(f"{sc['id']}: zero mouth movement during active speech window.")
    return {'passed': len(issues) == 0, 'issues': issues, 'scenes_checked': len(payload.get('scenes', [])), 'fps': fps}


def verify_video_file(mp4_path, expected_width=None, expected_height=None, check_audio_signal=True):
    """Inspect real rendered MP4 using FFmpeg + Pillow pixel metrics."""
    if not os.path.exists(mp4_path) or os.path.getsize(mp4_path) < 1024:
        return {'passed': False, 'file': mp4_path, 'issues': ['Output MP4 missing or empty']}

    with open(QUALITY_RULES_PATH, encoding='utf8') as fh:
        rules = json.load(fh)
    vqc = rules['visual_qc']
    aqc = rules['audio_qc']
    ff = V.ffmpeg_bin()
    issues = []

    # 1. Audio volumedetect & resolution check
    proc = subprocess.run(
        [ff, '-i', mp4_path, '-af', 'volumedetect', '-f', 'null', '-'],
        capture_output=True, text=True, encoding='utf8', errors='replace',
    )
    err = proc.stderr or ''
    m_res = re.search(r'Video:.*?(\d{3,4})x(\d{3,4})', err)
    width = int(m_res.group(1)) if m_res else None
    height = int(m_res.group(2)) if m_res else None
    m_dur = re.search(r'Duration:\s*(\d+):(\d+):([\d.]+)', err)
    dur_s = (int(m_dur.group(1)) * 3600 + int(m_dur.group(2)) * 60 + float(m_dur.group(3))) if m_dur else 0.0
    m_vol = re.search(r'max_volume:\s*([-\d.]+)\s*dB', err)
    max_db = float(m_vol.group(1)) if m_vol else -99.0

    if expected_width and width != expected_width:
        issues.append(f'Width {width} != expected {expected_width}')
    if expected_height and height != expected_height:
        issues.append(f'Height {height} != expected {expected_height}')
    if check_audio_signal:
        if max_db <= float(aqc['forbid_silent_track_below_dbfs']):
            issues.append(f'Silent audio track detected ({max_db:.1f} dB)')
        if max_db > float(aqc['max_peak_dbfs']):
            issues.append(f'Audio peak clipping risk ({max_db:.1f} dB > {aqc["max_peak_dbfs"]} dB)')

    # 2. Sample video frames at 4 fps for black-frame & photosensitive flicker checks
    sample_w, sample_h = 160, (284 if (height and width and height > width) else 90)
    raw = subprocess.run(
        [ff, '-v', 'error', '-i', mp4_path, '-vf', f'fps=4,scale={sample_w}:{sample_h}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
        check=True, capture_output=True,
    ).stdout
    frame_bytes = sample_w * sample_h * 3
    n_frames = len(raw) // frame_bytes if frame_bytes else 0
    lumas = []
    black_count = 0
    if n_frames > 0:
        arr = np.frombuffer(raw[:n_frames * frame_bytes], dtype=np.uint8).reshape((n_frames, sample_h, sample_w, 3)).astype(np.float32)
        for idx in range(n_frames):
            mean_l = float(arr[idx].mean())
            lumas.append(mean_l)
            if mean_l < float(vqc['min_mean_luma']):
                black_count += 1
        black_ratio = black_count / float(n_frames)
        deltas = [abs(lumas[i] - lumas[i - 1]) for i in range(1, len(lumas))]
        max_delta = max(deltas) if deltas else 0.0
        # High-frequency flicker guard (only flag repeated extreme strobes > threshold * 2.5 across neighbors)
        severe_flashes = sum(1 for d in deltas if d > float(vqc['max_flicker_luma_delta_per_frame']) * 2.2)
        if black_ratio > float(vqc['max_black_frame_ratio']):
            issues.append(f'Black frames detected ({black_count}/{n_frames}, ratio {black_ratio:.2%})')
        if severe_flashes > int(vqc['max_consecutive_flash_frames']):
            issues.append(f'Rapid luminance flicker detected ({severe_flashes} severe spikes, max delta {max_delta:.1f})')
    else:
        max_delta = 0.0
        black_ratio = 1.0
        issues.append('Zero video frames decoded from MP4.')

    return {
        'passed': len(issues) == 0,
        'file': mp4_path,
        'resolution': f'{width}x{height}',
        'duration_sec': round(dur_s, 2),
        'max_volume_dbfs': max_db,
        'sampled_frames': n_frames,
        'black_frame_ratio': round(black_ratio, 4),
        'max_luma_delta': round(max_delta, 2),
        'issues': issues,
    }
