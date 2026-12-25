import os
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np
from PIL import Image

from allskill_core.audio_engine import (
    MusicSfxRegistry,
    measure_loudness,
    synthesize_procedural_music,
    synthesize_procedural_music_stereo,
    synthesize_procedural_sfx,
    synthesize_procedural_sfx_stereo,
)
from allskill_core.color_grading import (
    COLOR_LOOKS,
    ENCODING_PRESETS,
    build_grade_filter_chain,
    detect_hardware_h264_encoder,
    get_color_look,
    get_encoding_preset,
)
from allskill_core.errors import ValidationError
from allskill_core.motion_gfx import build_cut_sfx_track, build_kinetic_caption_clips
from allskill_core.quality import ffmpeg_path
from allskill_core.rendering import TimelineRenderer
from allskill_core.subtitles import SubtitleCue
from allskill_core.text_layer import render_text_layer
from allskill_core.timeline import CameraMove, Clip, Keyframe, Project, Track, TrackKind, TransitionKind


def _write_tone(path: Path, seconds: float = 2.0, freq: float = 440.0, amp: float = 0.25, sr: int = 48000):
    t = np.linspace(0, seconds, int(sr * seconds), endpoint=False)
    samples = (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)
    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


class TestBroadcastUpgrades(unittest.TestCase):
    def test_color_looks_presets_and_validation(self):
        for name in COLOR_LOOKS:
            look = get_color_look(name)
            chain = build_grade_filter_chain(color_look=name)
            if name == "none":
                self.assertEqual(chain, [])
            else:
                self.assertTrue(look.filter_chain and chain)
        for name in ENCODING_PRESETS:
            self.assertEqual(get_encoding_preset(name).name, name)
        with self.assertRaises(ValidationError):
            get_color_look("unknown_look")
        with self.assertRaises(ValidationError):
            build_grade_filter_chain(polish={"bogus": 1.0})
        with self.assertRaises(ValidationError):
            build_grade_filter_chain(lut_path="nonexistent.cube")
        chain = build_grade_filter_chain(
            color_look="warm_golden",
            polish={"contrast": 1.1, "saturation": 1.15, "vignette": 0.4, "grain": 3.0, "sharpen": 0.5},
        )
        self.assertGreaterEqual(len(chain), 5)

    def test_styled_glass_card_pill_lower_third_and_arabic_highlight(self):
        for style in ("glass_card", "pill", "lower_third"):
            with self.subTest(style=style):
                img = render_text_layer(
                    "جرّب *القهوة* اليمنية الآن",
                    640, 180,
                    {
                        "style": style,
                        "font_size": 36,
                        "background": "#101828DD",
                        "color": "#FFFFFF",
                        "highlight_color": "#F4C430",
                        "border_color": "#FFFFFF44",
                        "shadow_blur": 10,
                        "padding": 16,
                        "align": "center",
                    },
                )
                self.assertEqual(img.size, (640, 180))
                arr = np.asarray(img)
                # Ensure translucent alpha pixels and golden highlight pixels exist.
                self.assertGreater(int((arr[:, :, 3] > 200).sum()), 1000)
                gold_pixels = (arr[:, :, 0] > 210) & (arr[:, :, 1] > 160) & (arr[:, :, 2] < 100)
                self.assertGreater(int(gold_pixels.sum()), 40)

    def test_procedural_studio_music_moods_and_sfx(self):
        reg = MusicSfxRegistry()
        for mood in ("calm", "documentary", "upbeat", "commercial", "cinematic", "luxury", "tense"):
            self.assertIn(f"music:{mood}", reg.assets)
            bed = synthesize_procedural_music(3.0, mood=mood, sample_rate=44100)
            self.assertEqual(len(bed), 3 * 44100)
            self.assertGreater(float(np.abs(bed).max()), 0.05)
        for sfx in ("pop", "whoosh", "chime", "boom", "impact", "riser"):
            self.assertIn(f"sfx:{sfx}", reg.assets)
            wav = synthesize_procedural_sfx(sfx, sample_rate=44100)
            self.assertGreater(float(np.abs(wav).max()), 0.1)
            wav_st = synthesize_procedural_sfx_stereo(sfx, sample_rate=44100)
            self.assertEqual(wav_st.ndim, 2)
            self.assertEqual(wav_st.shape[1], 2)
        bed_st = synthesize_procedural_music_stereo(2.5, mood="commercial", sample_rate=48000)
        self.assertEqual(bed_st.shape, (int(2.5 * 48000), 2))
        # Genuine stereo width: L and R channels are not identical.
        self.assertGreater(float(np.abs(bed_st[:, 0] - bed_st[:, 1]).max()), 0.01)

    def test_kinetic_captions_never_overlap_on_dense_hook(self):
        dense = [
            SubtitleCue(1, 0.0, 2.0, "هذه ليلى وكل يوم تعيش نفس المعاناة مع تراكم الدروس وتشتت التركيز الآن"),
            SubtitleCue(2, 2.0, 6.0, "تراكم الدروس وتشتت التركيز قبل الامتحان"),
        ]
        track = build_kinetic_caption_clips(dense, 1080, 1920, max_words_per_card=4)
        self.assertGreaterEqual(len(track.clips), 15)
        for prev, curr in zip(track.clips, track.clips[1:]):
            self.assertLessEqual(prev.end, curr.start + 0.001, f"Overlap between {prev.id} and {curr.id}")

    def test_kinetic_captions_and_cut_sfx_and_broadcast_render(self):
        ff = ffmpeg_path()
        if not ff:
            self.skipTest("FFmpeg is unavailable")
        # Hardware encoder probe must return either None or a valid encoder name without raising.
        hw = detect_hardware_h264_encoder(ff)
        self.assertTrue(hw is None or hw in ("h264_nvenc", "h264_qsv", "h264_amf"))

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            p1, p2 = tdir / "s1.png", tdir / "s2.png"
            v_wav = tdir / "voice.wav"
            Image.new("RGB", (360, 640), (35, 65, 110)).save(p1)
            Image.new("RGB", (360, 640), (120, 75, 45)).save(p2)
            _write_tone(v_wav, seconds=2.0, freq=320.0, amp=0.12)

            proj = Project(
                name="broadcast-smoke",
                width=360,
                height=640,
                fps=15,
                tracks=[
                    Track(
                        id="scenes", kind=TrackKind.IMAGE, name="scenes",
                        clips=[
                            Clip("s1", 0.0, 1.2, id="c1", width=360, height=640,
                                 camera_move=CameraMove.PUSH_IN, metadata={"media_type": "image", "fit_mode": "cover"}),
                            Clip("s2", 1.2, 1.2, id="c2", width=360, height=640,
                                 transition_in=TransitionKind.WHIP,
                                 keyframes={"scale": [Keyframe(0.0, 0.95, "ease_out_back"), Keyframe(0.3, 1.0, "spring")]},
                                 metadata={"media_type": "image", "fit_mode": "cover"}),
                        ],
                    ),
                    Track(
                        id="vo", kind=TrackKind.VOICE, name="vo",
                        clips=[Clip("vo1", 0.1, 2.0, id="v1", metadata={"media_type": "audio"})],
                    ),
                ],
            )
            cues = [SubtitleCue(1, 0.0, 2.2, "تجربة *جودة* الاستوديو العالمية")]
            proj.tracks.append(build_kinetic_caption_clips(cues, 360, 640, max_words_per_card=4))
            sfx_tr, sfx_assets = build_cut_sfx_track(proj, str(tdir / "sfx"))
            self.assertIsNotNone(sfx_tr)
            proj.tracks.append(sfx_tr)
            assets = {"s1": str(p1), "s2": str(p2), "vo1": str(v_wav), **sfx_assets}

            out_mp4 = tdir / "master.mp4"
            res = TimelineRenderer().render(
                proj, assets, str(out_mp4),
                preset="social_hq",
                color_look="cinematic_teal_orange",
                loudness_target_lufs=-14.0,
                two_pass_loudnorm=True,
                progress_bar={"enabled": True, "color": "#F4C430", "position": "bottom"},
                voice_polish=True,
                cache_dir=str(tdir / "cache"),
            )
            self.assertTrue(out_mp4.is_file())
            self.assertEqual(res.quality.metadata["width"], 360)
            self.assertEqual(res.quality.metadata["height"], 640)
            # Confirm two-pass loudnorm brought integrated loudness close to -14 LUFS.
            loud = measure_loudness(str(out_mp4), executable=ff)
            self.assertAlmostEqual(loud.integrated_lufs, -14.0, delta=2.5)
            # Confirm broadcast triple bt709 metadata and stereo AAC audio stream.
            import subprocess
            probe = subprocess.run([ff, "-hide_banner", "-i", str(out_mp4)], capture_output=True, text=True)
            self.assertIn("bt709", probe.stderr)
            self.assertNotIn("bt709/unknown", probe.stderr)
            self.assertIn("48000 Hz, stereo", probe.stderr)
            # Confirm text layer cache populated cleanly.
            self.assertTrue(list((tdir / "cache").glob("text-*.png")))


if __name__ == "__main__":
    unittest.main()
