#!/usr/bin/env python3
"""Master Orchestrator & Remotion Renderer for Kids Stories Studio (16:9 YouTube + 9:16 Shorts + Thumbnail)."""
import argparse
import copy
import json
import os
import subprocess
import sys

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, SKILL_ROOT)
sys.path.insert(0, os.path.join(SKILL_ROOT, 'characters', 'character-bible'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'environments'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'engine', 'audio'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'engine', 'renderer'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'licenses'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'storytelling', 'story-validator'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'storytelling', 'script-writer'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'storytelling', 'series-manager'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'youtube', 'publishing-checklist'))

from bible_manager import load_bible  # noqa: E402
from env_manager import load_environments  # noqa: E402
import voice as V  # noqa: E402
from mixer import build_audio_and_timeline, write_wav  # noqa: E402
from qc_verifier import verify_lipsync_alignment, verify_video_file  # noqa: E402
from license_auditor import audit_release_licenses  # noqa: E402
from story_validator import validate_story  # noqa: E402
from script_writer import make_shorts_cut  # noqa: E402
from checklist_generator import build_publishing_checklist, build_youtube_metadata  # noqa: E402

REMOTION_DIR = os.path.join(SKILL_ROOT, 'engine', 'remotion')
SETTINGS_PATH = os.path.join(SKILL_ROOT, 'config', 'settings.json')
AGE_PROFILES_PATH = os.path.join(SKILL_ROOT, 'config', 'age_profiles.json')


def run_remotion(args):
    extra = ['--timeout=90000']
    if args and args[0] == 'render':
        extra.append('--concurrency=2')
    cmd = ['node', '--require', './scripts/remotion-localhost-ipv4.cjs',
           './node_modules/@remotion/cli/remotion-cli.js'] + args + extra
    subprocess.run(cmd, cwd=REMOTION_DIR, check=True)


def prepare_remotion_payload(story, bible, envs, age_profile, settings, voice_provider='elevenlabs', write_audio=True):
    timeline = build_audio_and_timeline(story, bible, age_profile, voice_provider=voice_provider, fps=30)
    closing_frames = 90
    total_frames = timeline['totalFrames'] + closing_frames

    audio_rel = ''
    if write_audio:
        wav_path = os.path.join(REMOTION_DIR, 'public', 'audio', 'active-mix.wav')
        write_wav(wav_path, timeline['audioPcm'])
        audio_rel = 'audio/active-mix.wav'

    ch = settings.get('channel', {})
    payload = {
        'storyId': story['id'],
        'title': story['title'],
        'moral': story['moral'],
        'ageGroup': story['age_group'],
        'mode': story.get('mode', 'story'),
        'fps': 30,
        'totalFrames': total_frames,
        'closingFrames': closing_frames,
        'audioFile': audio_rel,
        'channelName': ch.get('name_ar', 'عالم حكايات الصغار'),
        'handle': ch.get('handle', 'Abdulkhaliq Ali Al-Saidi'),
        'designer': ch.get('designer', 'تصميم: عبدالخالق علي الصايدي • 771523243'),
        'transitionFrames': int(age_profile.get('transition_frames', 22)),
        'characters': bible['characters'],
        'environments': envs,
        'scenes': timeline['scenes'],
    }
    payload_path = os.path.join(REMOTION_DIR, 'src', 'active-story.json')
    with open(payload_path, 'w', encoding='utf8') as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return payload, timeline


def render_story(story_path, fmt='both', voice_provider='elevenlabs', audio_only=False, still_sec=None,
                 out_dir=None, commercial=False, allow_unvoiced_render=False):
    with open(story_path, encoding='utf8') as fh:
        story = json.load(fh)
    story['_dir'] = os.path.dirname(os.path.abspath(story_path))
    with open(SETTINGS_PATH, encoding='utf8') as fh:
        settings = json.load(fh)
    with open(AGE_PROFILES_PATH, encoding='utf8') as fh:
        profiles = json.load(fh)

    # Mandatory Child Safety + Identity + Continuity Validation BEFORE anything runs
    val_errors = validate_story(story)
    if val_errors:
        raise SystemExit('Story validation failed:\n  - ' + '\n  - '.join(val_errors))

    bible = load_bible()
    envs = load_environments()
    age_profile = profiles[story['age_group']]

    # ElevenLabs subscription / commercial rights gate
    el_info = V.check_elevenlabs_subscription() if voice_provider == 'elevenlabs' else None
    license_report = audit_release_licenses(voice_provider, elevenlabs_tier_info=el_info)
    if commercial and not license_report['commercial_publish_ready']:
        raise SystemExit('Commercial release blocked by Asset License Auditor:\n  - ' + '\n  - '.join(license_report['blockers']))

    base_out = os.path.abspath(out_dir) if out_dir else os.path.join(SKILL_ROOT, 'output', story['id'])
    os.makedirs(base_out, exist_ok=True)

    # Audio-Only Preview Gate
    if audio_only:
        payload, timeline = prepare_remotion_payload(story, bible, envs, age_profile, settings, voice_provider=voice_provider, write_audio=False)
        wav_out = os.path.join(base_out, f'{story["id"]}-preview-audio.wav')
        write_wav(wav_out, timeline['audioPcm'])
        lip_qc = verify_lipsync_alignment(payload)
        return {'mode': 'audio-only', 'audio': wav_out, 'duration_sec': timeline['totalSec'], 'lipsync_qc': lip_qc, 'license_report': license_report}

    if voice_provider == 'none' and not allow_unvoiced_render and still_sec is None:
        print('Notice: rendering with --voice none (visual/music preview only; voiceover requires user approval of --audio-only first).')

    outputs = {}
    qc_reports = []

    # 1. Primary Horizontal (1920x1080) or Single-Frame Still
    if fmt in ('horizontal', 'both', 'thumbnail'):
        payload_h, timeline_h = prepare_remotion_payload(
            story, bible, envs, age_profile, settings,
            voice_provider=(voice_provider if still_sec is None else 'none'),
            write_audio=(still_sec is None),
        )
        lip_h = verify_lipsync_alignment(payload_h)
        if not lip_h['passed']:
            raise SystemExit(f'Lip-sync alignment check failed: {lip_h["issues"]}')

        if still_sec is not None:
            fidx = max(0, min(payload_h['totalFrames'] - 1, int(round(still_sec * 30))))
            h_png = os.path.join(base_out, f'still-horizontal-{still_sec:.1f}s.png')
            run_remotion(['still', 'KidsStoryHorizontal', h_png, f'--frame={fidx}'])
            outputs['horizontal_still'] = h_png
        elif fmt in ('horizontal', 'both'):
            h_mp4 = os.path.join(base_out, f'{story["id"]}-horizontal-16x9.mp4')
            run_remotion(['render', 'KidsStoryHorizontal', h_mp4])
            qc_h = verify_video_file(h_mp4, 1920, 1080, check_audio_signal=(story.get('music') != 'none' or voice_provider != 'none'))
            outputs['horizontal_mp4'] = h_mp4
            qc_reports.append(qc_h)

        # Always produce crisp 1280x720 YouTube Thumbnail
        thumb_png = os.path.join(base_out, f'{story["id"]}-thumbnail.png')
        run_remotion(['still', 'KidsThumbnail', thumb_png, '--frame=0'])
        outputs['thumbnail_png'] = thumb_png

    # 2. Adaptive Vertical Shorts (1080x1920) — True Re-Layout (NEVER cropped!)
    if fmt in ('vertical', 'both'):
        v_story = make_shorts_cut(story) if (fmt == 'both' and len(story['scenes']) > 8) else copy.deepcopy(story)
        v_story['_dir'] = story['_dir']
        payload_v, _ = prepare_remotion_payload(
            v_story, bible, envs, age_profile, settings,
            voice_provider=(voice_provider if still_sec is None else 'none'),
            write_audio=(still_sec is None),
        )
        if still_sec is not None:
            fidx = max(0, min(payload_v['totalFrames'] - 1, int(round(still_sec * 30))))
            v_png = os.path.join(base_out, f'still-vertical-{still_sec:.1f}s.png')
            run_remotion(['still', 'KidsStoryVertical', v_png, f'--frame={fidx}'])
            outputs['vertical_still'] = v_png
        else:
            v_mp4 = os.path.join(base_out, f'{story["id"]}-vertical-shorts-9x16.mp4')
            run_remotion(['render', 'KidsStoryVertical', v_mp4])
            qc_v = verify_video_file(v_mp4, 1080, 1920, check_audio_signal=(story.get('music') != 'none' or voice_provider != 'none'))
            outputs['vertical_mp4'] = v_mp4
            qc_reports.append(qc_v)

    # Save License Manifest + YouTube Metadata + Publishing Checklist when rendering video
    if still_sec is None and fmt in ('horizontal', 'vertical', 'both'):
        meta = build_youtube_metadata(story, license_report, outputs)
        checklist = build_publishing_checklist(meta, qc_reports, license_report)
        with open(os.path.join(base_out, 'youtube-metadata.json'), 'w', encoding='utf8') as fh:
            json.dump(meta, fh, ensure_ascii=False, indent=2)
        with open(os.path.join(base_out, 'license-manifest.json'), 'w', encoding='utf8') as fh:
            json.dump(license_report, fh, ensure_ascii=False, indent=2)
        with open(os.path.join(base_out, 'publishing-checklist.json'), 'w', encoding='utf8') as fh:
            json.dump(checklist, fh, ensure_ascii=False, indent=2)
        with open(os.path.join(base_out, 'qc-report.json'), 'w', encoding='utf8') as fh:
            json.dump(qc_reports, fh, ensure_ascii=False, indent=2)
        outputs['metadata_json'] = os.path.join(base_out, 'youtube-metadata.json')
        outputs['license_json'] = os.path.join(base_out, 'license-manifest.json')
        outputs['checklist_json'] = os.path.join(base_out, 'publishing-checklist.json')

    return {'mode': 'still' if still_sec is not None else 'render', 'outputs': outputs, 'qc': qc_reports, 'license': license_report}


def main():
    ap = argparse.ArgumentParser(description='Kids Stories Remotion Studio Renderer')
    ap.add_argument('story')
    ap.add_argument('--format', choices=['horizontal', 'vertical', 'both', 'thumbnail'], default='both')
    ap.add_argument('--voice', choices=['elevenlabs', 'files', 'none'], default='elevenlabs')
    ap.add_argument('--audio-only', action='store_true')
    ap.add_argument('--still', type=float)
    ap.add_argument('--out-dir')
    ap.add_argument('--commercial', action='store_true')
    ap.add_argument('--allow-unvoiced-render', action='store_true')
    ap.add_argument('--engine', choices=['remotion', 'motion'], default='remotion',
                    help='visual renderer: remotion (default) or motion (shared MIT Revideo Canvas2D)')
    a = ap.parse_args()
    if a.engine == 'motion':
        with open(a.story, encoding='utf8') as fh:
            story = json.load(fh)
        story['_dir'] = os.path.dirname(os.path.abspath(a.story))
        with open(SETTINGS_PATH, encoding='utf8') as fh:
            settings = json.load(fh)
        with open(AGE_PROFILES_PATH, encoding='utf8') as fh:
            profiles = json.load(fh)
        bible = load_bible()
        envs = load_environments()
        age_profile = profiles[story['age_group']]
        payload, timeline = prepare_remotion_payload(
            story, bible, envs, age_profile, settings, voice_provider=a.voice, write_audio=False,
        )
        base_out = os.path.abspath(a.out_dir) if a.out_dir else os.path.join(SKILL_ROOT, 'output', story['id'])
        os.makedirs(base_out, exist_ok=True)
        w, h = (1080, 1920) if a.format == 'vertical' else (1920, 1080)
        out_mp4 = os.path.join(base_out, f'{story["id"]}-motion-{"9x16" if a.format == "vertical" else "16x9"}.mp4')
        wav_tmp = out_mp4 + '.wav'
        vid_tmp = out_mp4 + '.silent.mp4'
        spec_tmp = out_mp4 + '.motion.json'
        write_wav(wav_tmp, timeline['audioPcm'])
        with open(spec_tmp, 'w', encoding='utf8') as fh:
            json.dump(payload, fh, ensure_ascii=False)
        repo_root = os.path.dirname(SKILL_ROOT)
        motion_dir = os.path.join(repo_root, 'motion-engine')
        render_script = os.path.join(motion_dir, 'render.mjs')
        if not os.path.isfile(render_script) or not os.path.isdir(os.path.join(motion_dir, 'node_modules')):
            raise SystemExit('Revideo motion engine is not installed. Run: cd motion-engine && npm install')
        try:
            subprocess.run(
                [
                    'node', render_script, '--skill', 'kids',
                    '--spec', spec_tmp, '--out', os.path.abspath(vid_tmp),
                    '--width', str(w), '--height', str(h), '--fps', '30',
                ],
                check=True, cwd=motion_dir,
            )
            subprocess.run(
                [
                    V.ffmpeg_bin(), '-y', '-v', 'error',
                    '-i', vid_tmp, '-i', wav_tmp,
                    '-map', '0:v:0', '-map', '1:a:0',
                    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k',
                    '-shortest', '-movflags', '+faststart', out_mp4,
                ],
                check=True,
            )
        finally:
            for tmp_p in (spec_tmp, vid_tmp, wav_tmp):
                if os.path.exists(tmp_p):
                    os.remove(tmp_p)
        print(json.dumps({'mode': 'motion', 'output': out_mp4, 'width': w, 'height': h}, ensure_ascii=False, indent=2))
        return
    res = render_story(
        a.story, fmt=a.format, voice_provider=a.voice, audio_only=a.audio_only,
        still_sec=a.still, out_dir=a.out_dir, commercial=a.commercial,
        allow_unvoiced_render=a.allow_unvoiced_render,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
