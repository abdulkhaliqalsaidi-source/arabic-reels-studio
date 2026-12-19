"""Timeline Audio Mixer (Music + SFX + Real-Duration Voiceover + Auto-Ducking) for kids-stories."""
import os
import sys
import wave
import numpy as np

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, SKILL_ROOT)
from music.original_synth import synthesize_music  # noqa: E402
from effects import cartoon_sfx  # noqa: E402
from engine.audio import voice as V  # noqa: E402
from engine.audio.lipsync import analyze_lipsync  # noqa: E402

RATE = V.RATE


def build_audio_and_timeline(story, character_bible, age_profile, voice_provider='elevenlabs', fps=30):
    """Build real-duration scene timeline & master WAV PCM with v1/v2/v3 lip-sync tracks."""
    chars = character_bible.get('characters', {})
    scenes_out = []
    speech_events = []
    sfx_events = []

    t_cursor = 0.0
    start_frame = 0
    pause_pre = float(age_profile.get('pause_before_speech_sec', 0.45))
    pause_post = float(age_profile.get('pause_after_speech_sec', 0.65))
    min_scene = float(age_profile.get('min_scene_sec', 4.2))
    speed = float(age_profile.get('speech_speed', 0.94))

    cache_dir = os.path.join(story.get('_dir', SKILL_ROOT), '.voice-cache')

    for idx, sc in enumerate(story.get('scenes', [])):
        speaker_id = sc.get('speaker', 'owl')
        char_def = chars.get(speaker_id, {})
        v_cfg = char_def.get('voice') or {}
        voice_preset = v_cfg.get('preset', 'lily')
        pitch_st = float(v_cfg.get('pitch_semitones', 0.0))
        tts_txt = V.clean_arabic_tts(sc.get('tts_text') or sc.get('text') or '')

        pcm = None
        if voice_provider == 'elevenlabs' and tts_txt:
            mp3_path = V.synthesize_elevenlabs(tts_txt, voice_preset, cache_dir)
            pcm = V.decode_pcm(mp3_path, pitch_semitones=pitch_st)
            speech_dur = len(pcm) / float(RATE)
        elif voice_provider == 'files' and sc.get('audio_file'):
            pcm = V.decode_pcm(sc['audio_file'], pitch_semitones=pitch_st)
            speech_dur = len(pcm) / float(RATE)
        else:
            speech_dur = V.estimate_speech_duration_sec(tts_txt, speed=speed)

        scene_dur = max(float(sc.get('min_dur', 0.0)), min_scene, pause_pre + speech_dur + pause_post)
        frames = max(int(round(min_scene * fps)), int(round(scene_dur * fps)))
        dur_exact = frames / float(fps)

        speech_start_sec = t_cursor + pause_pre
        speech_start_frame = int(round(pause_pre * fps))
        speech_frames = max(12, int(round(speech_dur * fps)))

        if pcm is not None:
            speech_events.append((speech_start_sec, pcm))

        for s_idx, sfx_name in enumerate(sc.get('sfx') or []):
            sig = cartoon_sfx.get(sfx_name)
            if sig is not None:
                sfx_events.append((t_cursor + 0.12 + s_idx * 0.25, sig, 0.42))

        if idx > 0 and sc.get('transition', 'none') != 'none':
            whoosh_sig = cartoon_sfx.get('whoosh')
            if whoosh_sig is not None:
                sfx_events.append((t_cursor, whoosh_sig, 0.22))

        ls = analyze_lipsync(
            sc.get('text', ''),
            pcm=pcm,
            scene_frames=frames,
            speech_start_frame=speech_start_frame,
            speech_frames=speech_frames,
            fps=fps,
        )

        sc_payload = {
            'id': sc['id'],
            'act': sc['act'],
            'bg': sc['bg'],
            'time': sc.get('time', 'day'),
            'weather': sc.get('weather', 'clear'),
            'speaker': speaker_id,
            'text': sc['text'],
            'startFrame': start_frame,
            'frames': frames,
            'speechStartFrame': speech_start_frame,
            'speechFrames': speech_frames,
            'transition': sc.get('transition', 'wipe_soft'),
            'camera': sc.get('camera', {'zoom': 1.04, 'pan_x': 0, 'pan_y': 0}),
            'dialogueBubble': bool(sc.get('dialogue_bubble', speaker_id != 'owl')),
            'props': sc.get('props', []),
            'fx': sc.get('fx', []),
            'edu': sc.get('edu'),
            'cast': sc.get('cast', []),
            'mouthFrames': ls['mouthFrames'],
            'wordCues': ls['wordCues'],
            'emotion': next((c['emotion'] for c in sc.get('cast', []) if c['id'] == speaker_id), 'happy'),
        }
        scenes_out.append(sc_payload)
        start_frame += frames
        t_cursor += dur_exact

    # Build master audio mix
    total_dur = start_frame / float(fps)
    n_samples = max(1, int(RATE * (total_dur + 0.3)))
    mix = np.zeros(n_samples, dtype=np.float32)

    music_mood = story.get('music', 'playful')
    if music_mood and music_mood != 'none':
        bed = synthesize_music(total_dur + 0.3, mood=music_mood)[:n_samples]
        duck = np.ones(n_samples, dtype=np.float32)
        fi, fo, low = int(0.14 * RATE), int(0.22 * RATE), 0.24
        for sp_t, pcm in speech_events:
            i0 = max(0, int(sp_t * RATE))
            i1 = min(n_samples, i0 + len(pcm))
            duck[i0:i1] = np.minimum(duck[i0:i1], low)
            if i0 > 0:
                a = max(0, i0 - fi)
                duck[a:i0] = np.minimum(duck[a:i0], np.linspace(1.0, low, i0 - a, dtype=np.float32))
            if i1 < n_samples:
                c = min(n_samples, i1 + fo)
                duck[i1:c] = np.minimum(duck[i1:c], np.linspace(low, 1.0, c - i1, dtype=np.float32))
        mix += bed[:n_samples] * duck

    for st_sec, sig, gain in sfx_events:
        i0 = max(0, int(st_sec * RATE))
        seg = sig[:max(0, n_samples - i0)] * gain
        mix[i0:i0 + len(seg)] += seg

    for st_sec, pcm in speech_events:
        i0 = max(0, int(st_sec * RATE))
        seg = pcm[:max(0, n_samples - i0)]
        mix[i0:i0 + len(seg)] += seg

    peak = float(np.max(np.abs(mix))) or 1.0
    if peak > 0.89:
        mix = mix * (0.89 / peak)

    return {
        'fps': fps,
        'totalFrames': start_frame,
        'totalSec': round(total_dur, 2),
        'scenes': scenes_out,
        'audioPcm': mix,
    }


def write_wav(path, pcm):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    pcm_i16 = (np.clip(pcm, -1.0, 1.0) * 32767).astype('<i2')
    with wave.open(path, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(pcm_i16.tobytes())
