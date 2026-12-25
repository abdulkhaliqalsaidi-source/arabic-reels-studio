"""Local integration and contract tests for extended allSkill studio capabilities.

NOTE: Provider adapter tests (Runway, Veo, Gemini, Kling, ElevenLabs, OpenRouter) use
FakeTransport only and verify REST request/response contracts. They do NOT test live or
paid remote API generation.
"""

from __future__ import annotations

import base64
import json
import math
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from allskill_core.audio_engine import (
    AudioMixClip,
    AudioMixer,
    BUILTIN_VOICE_PROFILES,
    ElevenLabsTTSProvider,
    LocalFileTTSProvider,
    MusicSfxRegistry,
    OpenRouterTTSProvider,
    VoiceProfile,
    clean_arabic_tts,
    estimate_word_timings_from_pcm,
    measure_loudness,
    measure_sync_offset_ms,
    normalize_loudness,
    synthesize_procedural_music,
    synthesize_procedural_sfx,
    write_wav,
)
from allskill_core.cli import main as cli_main
from allskill_core.delivery import build_delivery_bundle
from allskill_core.director import ProductionBrief
from allskill_core.errors import BudgetError, ProviderError, ProviderNotSupportedError, ValidationError
from allskill_core.export_profiles import get_export_profile, list_export_profiles, reframe_project
from allskill_core.jobs import TaskStore
from allskill_core.pipeline import PIPELINE_STAGES, ProductionPipeline
from allskill_core.preflight import preflight_project, preflight_skill_document
from allskill_core.providers.gemini import GoogleGeminiDirector
from allskill_core.providers.kling import KlingProvider
from allskill_core.providers.manager import ProviderManager
from allskill_core.providers.reliability import HealthTracker, RetryPolicy, RetryTransport
from allskill_core.providers.runway import RunwayProvider
from allskill_core.providers.veo import GoogleVeoProvider
from allskill_core.quality import (
    detect_ocr_backend,
    ffmpeg_path,
    generate_contact_sheet,
    inspect_project_layout,
    inspect_video,
)
from allskill_core.rendering import TimelineRenderer
from allskill_core.repair import apply_targeted_repair, suggest_repairs
from allskill_core.scene_adapters import (
    ad_studio_commercial_project,
    mapdocs_to_scene_project,
    mony_to_scene_project,
    stickman_to_scene_project,
)
from allskill_core.service import GenerationService
from allskill_core.subtitles import (
    SubtitleCue,
    WordTiming,
    check_subtitle_safe_zone,
    cues_from_word_timings,
    format_srt,
    format_vtt,
    parse_srt,
    parse_vtt,
    subtitles_to_timeline_track,
    wrap_subtitle_lines,
)
from allskill_core.timeline import CameraMove, Clip, Keyframe, Project, Track, TrackKind, TransitionKind
from allskill_core.types import ImageRequest, ProviderTask, TaskStatus, VideoRequest
from allskill_core.visual_bible import CharacterReference, ProductReference, VisualBible, from_kids_stories_bible


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, headers=None, body=None, timeout=60):
        self.calls.append((method, url, headers or {}, body, timeout))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item if isinstance(item, bytes) else json.dumps(item).encode("utf-8")


class TestTimelineAndExportProfiles(unittest.TestCase):
    def test_all_new_camera_moves_and_transitions_render(self):
        if not ffmpeg_path():
            self.skipTest("FFmpeg is unavailable")
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            scene = root / "scene.png"
            img = Image.new("RGB", (200, 120), "#102030")
            draw = ImageDraw.Draw(img)
            draw.rectangle((40, 30, 160, 90), fill="#ecba38")
            draw.ellipse((80, 40, 120, 80), fill="#e03a44")
            img.save(scene)

            new_moves = [
                CameraMove.ORBIT,
                CameraMove.PARALLAX,
                CameraMove.WHIP_PAN,
                CameraMove.RACK_FOCUS,
                CameraMove.TRACKING,
                CameraMove.DOLLY_ZOOM,
            ]
            new_transitions = [
                TransitionKind.WHIP,
                TransitionKind.LIGHT_SWEEP,
                TransitionKind.MASK_REVEAL,
                TransitionKind.PARALLAX,
                TransitionKind.MOTION_BLUR,
                TransitionKind.FOCUS,
                TransitionKind.SEAMLESS_ZOOM,
            ]
            clips = []
            for idx in range(max(len(new_moves), len(new_transitions))):
                move = new_moves[idx % len(new_moves)]
                trans = new_transitions[idx % len(new_transitions)]
                clips.append(Clip(
                    "scene", idx * 0.5, 0.5,
                    camera_move=move, transition_in=trans,
                    metadata={"depth": 1.2 if move == CameraMove.PARALLAX else 1.0},
                ))
            project = Project("all-moves-transitions", 200, 120, 10, [
                Track(TrackKind.IMAGE, "scenes", clips, id="scenes"),
            ])
            result = TimelineRenderer().render(project, {"scene": str(scene)}, str(root / "moves.mp4"))
            self.assertTrue(Path(result.path).is_file())
            self.assertEqual(result.quality.metadata["width"], 200)
            self.assertEqual(result.quality.metadata["height"], 120)
            self.assertIn("decode", {c.name for c in result.quality.checks if c.status == "PASS"})

    def test_rotation_crop_keyframes_and_logo_anchor_and_rejections(self):
        if not ffmpeg_path():
            self.skipTest("FFmpeg is unavailable")
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            bg = root / "bg.png"
            logo = root / "logo.png"
            Image.new("RGB", (200, 120), "#182838").save(bg)
            lg = Image.new("RGBA", (60, 30), (236, 186, 56, 255))
            lg.save(logo)

            project = Project("rot-crop-logo", 200, 120, 10, [
                Track(TrackKind.BACKGROUND, "bg", [Clip(
                    "bg", 0, 0.8,
                    keyframes={
                        "rotation": [Keyframe(0, 0), Keyframe(0.8, 12)],
                        "crop_x": [Keyframe(0, 0.0), Keyframe(0.8, 0.1)],
                        "crop_w": [Keyframe(0, 1.0), Keyframe(0.8, 0.8)],
                    },
                )], id="bg-track"),
                Track(TrackKind.LOGO, "logo", [Clip(
                    "logo", 0, 0.8, width=60, height=30, z_index=5,
                    metadata={"anchor": "top_right", "margin": 12},
                )], id="logo-track"),
            ])
            res = TimelineRenderer().render(project, {"bg": str(bg), "logo": str(logo)}, str(root / "rcl.mp4"))
            self.assertTrue(Path(res.path).is_file())

            bad_kf = Project("bad-kf", 200, 120, 10, [
                Track(TrackKind.IMAGE, "img", [Clip("bg", 0, 0.8, keyframes={"skew_x": [Keyframe(0, 1)]})], id="t1"),
            ])
            with self.assertRaisesRegex(ValidationError, "does not implement keyframes"):
                TimelineRenderer().render(bad_kf, {"bg": str(bg)}, str(root / "bad.mp4"))

    def test_export_profiles_relayout_not_uniform_crop(self):
        self.assertEqual([p.name for p in list_export_profiles()], ["9:16", "16:9", "1:1", "4:5"])
        base = Project("relayout-demo", 1080, 1920, 30, [
            Track(TrackKind.BACKGROUND, "bg", [Clip("bg", 0, 3, width=1080, height=1920)], id="bg"),
            Track(TrackKind.IMAGE, "left-actor", [Clip("a", 0, 3, x=150, y=700, width=260, height=520,
                                                       metadata={"layout_role": "side_left"})], id="left"),
            Track(TrackKind.IMAGE, "right-actor", [Clip("b", 0, 3, x=670, y=700, width=260, height=520,
                                                        metadata={"layout_role": "side_right"})], id="right"),
            Track(TrackKind.LOGO, "logo", [Clip("lg", 0, 3, x=780, y=100, width=200, height=100,
                                                metadata={"anchor": "top_right", "layout_role": "logo"})], id="logo"),
            Track(TrackKind.TEXT, "caption", [Clip("", 0, 3, x=72, y=1400, width=900, height=180,
                                                   metadata={"text": "عنوان تجريبي عربي", "font_size": 48,
                                                             "layout_role": "caption"})], id="cap"),
        ])
        wide = reframe_project(base, "16:9")
        sq = reframe_project(base, "1:1")
        p45 = reframe_project(base, "4:5")
        self.assertEqual((wide.width, wide.height), (1920, 1080))
        self.assertEqual((sq.width, sq.height), (1080, 1080))
        self.assertEqual((p45.width, p45.height), (1080, 1350))

        # Side actors spread horizontally wider in 16:9 than in 9:16.
        wide_left = wide.tracks[1].clips[0]
        wide_right = wide.tracks[2].clips[0]
        self.assertGreater(wide_right.x - wide_left.x, 700)
        # Caption fits inside 16:9 safe zone.
        cap_wide = wide.tracks[4].clips[0]
        self.assertLessEqual(cap_wide.x + cap_wide.width, 1920 - get_export_profile("16:9").safe_right + 1)
        # Logo stays in top-right safe area.
        logo_sq = sq.tracks[3].clips[0]
        self.assertGreater(logo_sq.x, sq.width / 2)


class TestAudioAndSubtitles(unittest.TestCase):
    def test_audio_engine_ducking_loudness_sync_and_registry(self):
        if not ffmpeg_path():
            self.skipTest("FFmpeg is unavailable")
        self.assertEqual(clean_arabic_tts("خصم 20% كاش الآن"), "خصم 20 بالمئة نقداً الآن")
        reg = MusicSfxRegistry()
        self.assertTrue(all(item["commercial_allowed"] for item in reg.license_report()))
        sr = 44100
        music = synthesize_procedural_music(3.0, mood="documentary", sample_rate=sr) * 1.2
        sfx_whoosh = synthesize_procedural_sfx("whoosh", sample_rate=sr)
        t = np.arange(int(1.0 * sr), dtype=np.float32) / sr
        voice = (0.55 * np.sin(2 * np.pi * 240 * t)).astype(np.float32)

        mixer = AudioMixer(sample_rate=sr, duck_db=-12.0, attack_ms=60, release_ms=100)
        mixed, diag = mixer.mix([
            AudioMixClip("music", "music", 0.0, music, duck_under_voice=True),
            AudioMixClip("whoosh", "sfx", 0.1, sfx_whoosh, gain_db=-6.0, duck_under_voice=False),
            AudioMixClip("v1", "voice", 1.0, voice),
        ], total_duration=3.0)
        self.assertLess(diag["duck_min_gain"], 0.30)
        # Verify isolated music bus is attenuated during voice window compared to before voice.
        music_only_duck, _ = mixer.mix([
            AudioMixClip("music", "music", 0.0, music, duck_under_voice=True),
            AudioMixClip("v1", "voice", 1.0, np.zeros_like(voice)),
        ], total_duration=3.0)
        rms_open = float(np.sqrt(np.mean(music_only_duck[int(0.4 * sr):int(0.8 * sr)] ** 2)))
        rms_ducked = float(np.sqrt(np.mean(music_only_duck[int(1.2 * sr):int(1.8 * sr)] ** 2)))
        self.assertLess(rms_ducked, rms_open * 0.4)

        # Verify onset sync detection.
        offset = measure_sync_offset_ms(mixed, expected_onset_sec=0.0, sample_rate=sr, threshold=0.01)
        self.assertIsNotNone(offset)
        self.assertLess(abs(offset), 80.0)

        with tempfile.TemporaryDirectory() as root:
            raw_wav = str(Path(root) / "raw.wav")
            norm_wav = str(Path(root) / "norm.wav")
            write_wav(raw_wav, mixed, sr)
            metrics = measure_loudness(raw_wav)
            self.assertIsNotNone(metrics.integrated_lufs)
            self.assertIsNotNone(metrics.true_peak_dbtp)
            norm_metrics = normalize_loudness(raw_wav, norm_wav, target_lufs=-14.0, target_tp=-1.0)
            self.assertIsNotNone(norm_metrics.integrated_lufs)
            self.assertLessEqual(norm_metrics.true_peak_dbtp or 0.0, 0.2)

            # Local file TTS provider + acoustic word timing estimate.
            timings = estimate_word_timings_from_pcm("مرحبا بكم في الاستوديو", voice, sr)
            self.assertEqual(len(timings), 4)
            self.assertEqual(timings[0].source, "acoustic_energy_estimate")
            local_res = LocalFileTTSProvider().synthesize(
                "مرحبا بكم في الاستوديو",
                BUILTIN_VOICE_PROFILES["ar_sa_hamed"],
                cache_dir=str(Path(root) / "cache"),
                source_file=raw_wav,
            )
            self.assertGreater(local_res.duration_seconds, 2.5)

    def test_tts_provider_contracts_with_fake_transport(self):
        # NOTE: FakeTransport contract test only — not a live paid ElevenLabs/OpenRouter call.
        audio_b64 = base64.b64encode(b"fake-mp3-bytes").decode("ascii")
        el_transport = FakeTransport([{
            "audio_base64": audio_b64,
            "alignment": {
                "characters": list("أهلا بك"),
                "character_start_times_seconds": [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
                "character_end_times_seconds": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8],
            },
        }])
        with tempfile.TemporaryDirectory() as root:
            el = ElevenLabsTTSProvider(api_key="test-key", transport=el_transport)
            res = el.synthesize("أهلا بك", BUILTIN_VOICE_PROFILES["elevenlabs_george"], cache_dir=root)
            self.assertEqual(res.timing_source, "provider_alignment")
            self.assertEqual([w.word for w in res.word_timings], ["أهلا", "بك"])
            self.assertIn("/with-timestamps", el_transport.calls[0][1])

            or_transport = FakeTransport([b"fake-openrouter-mp3"])
            orp = OpenRouterTTSProvider(api_key="test-key", transport=or_transport)
            profile = VoiceProfile("or1", "openrouter", "george", emotion="excited")
            or_res = orp.synthesize("مرحبا", profile, cache_dir=root)
            self.assertTrue(any("emotion" in w for w in or_res.warnings))

    def test_subtitles_srt_vtt_word_tags_safe_zones_and_timeline_track(self):
        words = [
            WordTiming("أهلاً", 0.0, 0.5),
            WordTiming("بكم", 0.5, 0.9),
            WordTiming("في", 0.9, 1.1),
            WordTiming("استوديو", 1.1, 1.8),
            WordTiming("الفيديو", 1.8, 2.5),
        ]
        cues = cues_from_word_timings(words, max_chars_per_line=20, max_lines=2, speaker="الراوي")
        self.assertGreaterEqual(len(cues), 1)
        srt_text = format_srt(cues)
        parsed_srt = parse_srt(srt_text)
        self.assertEqual(len(parsed_srt), len(cues))
        vtt_text = format_vtt(cues, include_word_tags=True)
        self.assertIn("WEBVTT", vtt_text)
        self.assertIn("<00:00:00.500>", vtt_text)
        parsed_vtt = parse_vtt(vtt_text)
        self.assertEqual(parsed_vtt[0].speaker, "الراوي")

        # Safe zone checks catch overlaps, short cues, and heavy diacritics.
        bad_cues = [
            SubtitleCue(1, 0.0, 1.5, "مَرْحَباً بِكُمْ فِي اسْتُودِيُو الفِيدِيُو"),
            SubtitleCue(2, 1.0, 1.2, "قصير"),
        ]
        issues = check_subtitle_safe_zone(bad_cues, profile_name="9:16")
        codes = {item["code"] for item in issues}
        self.assertIn("overlap", codes)
        self.assertIn("too_short", codes)
        self.assertIn("heavy_diacritics", codes)

        track = subtitles_to_timeline_track(cues, profile_name="16:9")
        self.assertEqual(track.kind, TrackKind.TEXT)
        self.assertEqual(len(track.clips), len(cues))
        self.assertGreaterEqual(len(wrap_subtitle_lines("هذا نص عربي طويل نسبياً للتقسيم المتوازن", 22, 2)), 2)


class TestQualityRepairVisualBibleAndAdCommercial(unittest.TestCase):
    def test_qc_ocr_honesty_static_review_contact_sheet_and_targeted_repair(self):
        if not ffmpeg_path():
            self.skipTest("FFmpeg is unavailable")
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            bg = root / "bg.png"
            logo = root / "logo.png"
            Image.new("RGB", (320, 180), "#102030").save(bg)
            Image.new("RGBA", (200, 50), (236, 186, 56, 255)).save(logo)

            # Intentional static clip: freeze check is review heuristic and silenced by expected_static_ranges.
            project = Project("repair-demo", 320, 180, 10, [
                Track(TrackKind.IMAGE, "bg", [Clip("bg", 0, 3.0, width=320, height=180)], id="bg-track"),
                Track(TrackKind.TEXT, "t1", [Clip("", 0, 3.0, x=20, y=30, width=280, height=80,
                                                  metadata={"text": "سعر 99 ريال", "font_size": 30})], id="t1"),
                Track(TrackKind.TEXT, "t2", [Clip("", 0, 3.0, x=20, y=50, width=280, height=80,
                                                  metadata={"text": "عرض خاص", "font_size": 30})], id="t2"),
                Track(TrackKind.LOGO, "logo", [Clip("logo", 0, 3.0, id="lg-clip", x=10, y=10, width=100, height=100)], id="lg"),
            ], metadata={"expected_static_ranges": [[0.0, 3.0]]})
            assets = {"bg": str(bg), "logo": str(logo)}
            render_res = TimelineRenderer().render(project, assets, str(root / "before.mp4"))

            qc = inspect_video(
                render_res.path,
                expected_width=320, expected_height=180, expected_fps=10, expected_aspect_ratio="16:9",
                project=project, asset_paths=assets, expected_numbers=["99", "500"], run_ocr=True,
            )
            check_map = {c.name: c for c in qc.checks}
            self.assertEqual(check_map["aspect_ratio"].status, "PASS")
            self.assertEqual(check_map["black_freeze"].classification, "heuristic_review")
            self.assertEqual(check_map["overlay_overlap"].status, "WARN")
            self.assertEqual(check_map["logo_aspect:lg-clip"].status, "WARN")
            self.assertEqual(check_map["expected_numbers"].status, "WARN")
            if detect_ocr_backend() is None:
                self.assertIn("no local OCR backend installed", check_map["ocr"].detail)

            sheet_path = generate_contact_sheet(
                render_res.path, str(root / "sheet.png"),
                scenes=[{"label": "المشهد 1", "start": 0.0, "duration": 1.5},
                        {"label": "المشهد 2", "start": 1.5, "duration": 1.5}],
            )
            self.assertTrue(sheet_path.is_file())

            actions = suggest_repairs(qc, project)
            repair_codes = {a.code for a in actions}
            self.assertIn("separate_overlapping_text", repair_codes)
            self.assertIn("preserve_logo_aspect", repair_codes)
            repair_rep = apply_targeted_repair(project, assets, qc, actions, str(root / "after.mp4"))
            self.assertTrue(Path(repair_rep.output_path).is_file())
            self.assertIn(project.tracks[3].clips[0].id, repair_rep.re_rendered_elements)
            self.assertIn(project.tracks[0].clips[0].id, repair_rep.unchanged_cached_elements)

    def test_visual_bible_and_kids_stories_import(self):
        bible = VisualBible(
            name="coffee-bible",
            brand_name="بن اليمن",
            palette={"bg": "#0B101C", "text": "#FFFFFF", "accent": "#ECBA38"},
            logos=["logo.png"],
            characters={"host": CharacterReference("host", "مقدم", palette={"coat": "#0B101C"},
                                                   locked_traits=["warm smile"], voice_profile_id="ar_ye_saleh")},
            products={"bag": ProductReference("bag", "عبوة البن", exact_price="99 ريال",
                                              locked_features=["kraft pouch", "gold seal"])},
        )
        self.assertEqual(bible.validate(), [])
        prompt = bible.build_continuity_prompt("Product reveal on marble", character_ids=["host"], product_ids=["bag"])
        self.assertIn("no baked-in Arabic text", prompt)
        self.assertIn("kraft pouch", prompt)

        kids_bible_path = REPO_ROOT / "kids-stories" / "characters" / "character-bible" / "bible.json"
        imported = from_kids_stories_bible(str(kids_bible_path))
        self.assertGreaterEqual(len(imported.characters), 6)

    def test_ad_studio_multi_scene_commercial(self):
        if not ffmpeg_path():
            self.skipTest("FFmpeg is unavailable")
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            photo = root / "product.png"
            logo = root / "logo.png"
            Image.new("RGB", (360, 640), "#1c2838").save(photo)
            Image.new("RGBA", (180, 90), (236, 186, 56, 255)).save(logo)
            ad = {
                "name": "coffee-comm",
                "eyebrow": "بن يمني فاخر",
                "headline": ["مذاق الأصالة", "في كل كوب"],
                "subheadline": "تحميص يومي طازج",
                "features": ["حبوب مختارة", "تغليف محكم", "توصيل سريع"],
                "badge": "خصم 25%",
                "price": "75 ريال",
                "old_price": "100 ريال",
                "cta": "اطلب الآن",
                "phone": "+967770000000",
                "brand_name": "محامص صنعاء",
            }
            project, assets = ad_studio_commercial_project(
                ad, profile_name="9:16", background_image=str(photo), logo_path=str(logo), scene_duration=0.6
            )
            self.assertEqual(project.metadata["scene_count"], 7)
            roles = [c.metadata["scene_role"] for c in project.tracks[0].clips]
            self.assertEqual(roles, ["hook", "product", "details", "benefits", "offer", "cta", "brand_end"])
            self.assertTrue(project.metadata["native_text_layers_only"])
            # Render scaled-down version quickly to verify full FFmpeg composition of all 7 scenes!
            small = Project(
                project.name, 270, 480, 10,
                tracks=[Track(t.kind, t.name, [
                    Clip(c.asset_id, c.start, c.duration, id=c.id,
                         x=c.x * 0.25, y=c.y * 0.25,
                         width=(c.width * 0.25 if c.width else None),
                         height=(c.height * 0.25 if c.height else None),
                         opacity=c.opacity, z_index=c.z_index,
                         camera_move=c.camera_move, transition_in=c.transition_in, transition_out=c.transition_out,
                         metadata={**c.metadata, **({"font_size": max(12, int(c.metadata["font_size"] * 0.25)),
                                                     "padding": 4, "stroke_width": 1}
                                                    if "font_size" in c.metadata else {})})
                    for c in t.clips
                ], id=t.id) for t in project.tracks],
            )
            res = TimelineRenderer().render(small, assets, str(root / "comm.mp4"))
            self.assertTrue(Path(res.path).is_file())
            self.assertAlmostEqual(res.quality.metadata["duration_seconds"], 4.6, delta=0.4)


class TestProvidersReliabilityCacheAndBudget(unittest.TestCase):
    def test_runway_veo_kling_reference_conditioning_fake_transport(self):
        # NOTE: Offline FakeTransport contract tests only — NOT live generation.
        r_transport = FakeTransport([{"id": "rw-ref-1", "status": "PENDING"}])
        rw = RunwayProvider(api_key="k", transport=r_transport)
        rw.generate(VideoRequest(
            "shot of @Hero", "gen4_turbo", duration_seconds=5, aspect_ratio="16:9",
            reference_images=[{"uri": "https://example.com/hero.png", "tag": "Hero"}],
        ))
        self.assertEqual(r_transport.calls[0][3]["referenceImages"][0]["tag"], "Hero")

        v_transport = FakeTransport([{"name": "ops/veo-ref-1"}])
        veo = GoogleVeoProvider(project="demo", token_provider=lambda: "tok", transport=v_transport)
        veo.generate(VideoRequest(
            "hero walking", "veo-3.1-fast-generate-001", duration_seconds=8, aspect_ratio="9:16",
            reference_images=[{"uri": "data:image/png;base64,AA==", "reference_type": "asset"}],
        ))
        self.assertEqual(v_transport.calls[0][3]["instances"][0]["referenceImages"][0]["referenceType"], "asset")
        with self.assertRaisesRegex(ValidationError, "duration_seconds=8"):
            veo.generate(VideoRequest(
                "invalid", "veo-3.1-fast-generate-001", duration_seconds=6,
                reference_images=[{"uri": "data:image/png;base64,AA=="}],
            ))
        with self.assertRaisesRegex(ValidationError, "does not combine referenceImages with lastFrame"):
            veo.generate(VideoRequest(
                "conflict", "veo-3.1-fast-generate-001", duration_seconds=8,
                last_frame_uri="data:image/png;base64,AA==",
                reference_images=[{"uri": "data:image/png;base64,AA=="}],
            ))

        k_transport = FakeTransport([
            {"code": 0, "data": {"task_id": "kl-1", "task_status": "submitted"}},
            {"code": 0, "data": {"task_id": "kl-1", "task_status": "succeed",
                                 "task_result": {"videos": [{"url": "https://cdn.example/kl.mp4"}]}}},
            b"kling-bytes",
        ])
        kling = KlingProvider(api_key="kling-key", transport=k_transport)
        kt = kling.generate(VideoRequest(
            "smooth dolly", "kling-v2-6", duration_seconds=5,
            image_uri="https://example.com/start.png", last_frame_uri="https://example.com/end.png",
        ))
        self.assertEqual(kt.task_id, "image2video:kl-1")
        self.assertEqual(k_transport.calls[0][3]["image_tail"], "https://example.com/end.png")
        kp = kling.get_status(kt.task_id)
        self.assertEqual(kp.status, TaskStatus.COMPLETED)
        self.assertTrue(k_transport.calls[1][1].endswith("/v1/videos/image2video/kl-1"))
        with tempfile.TemporaryDirectory() as root:
            out = kling.download(kp, str(Path(root) / "kl.mp4"))
            self.assertEqual(Path(out).read_bytes(), b"kling-bytes")

    def test_retry_policy_health_cache_fallback_reconciliation_and_gemini_budget(self):
        slept = []
        tr = FakeTransport([ProviderError("Provider HTTP 503: busy"), b"ok"])
        rt = RetryTransport(tr, RetryPolicy(max_attempts=3, base_delay_seconds=0.1, jitter=0.0), sleep_fn=slept.append)
        self.assertEqual(rt.request("GET", "https://example.invalid"), b"ok")
        self.assertEqual(len(slept), 1)
        tr_401 = FakeTransport([ProviderError("Provider HTTP 401: bad key")])
        with self.assertRaises(ProviderError):
            RetryTransport(tr_401, RetryPolicy(max_attempts=3, jitter=0.0), sleep_fn=slept.append).request("GET", "https://x")
        self.assertEqual(len(tr_401.calls), 1)

        clock_val = [0.0]
        health = HealthTracker(failure_threshold=2, cooldown_seconds=10.0, clock=lambda: clock_val[0])
        health.record_failure("p1", "timeout")
        self.assertTrue(health.is_available("p1"))
        health.record_failure("p1", "timeout")
        self.assertFalse(health.is_available("p1"))
        clock_val[0] = 15.0
        self.assertTrue(health.is_available("p1"))

        class CountingProvider:
            def __init__(self, name, fail=False):
                self.name = name
                self.fail = fail
                self.calls = 0

            def generate(self, request):
                self.calls += 1
                if self.fail:
                    raise ProviderError("down")
                return ProviderTask(self.name, "tid-%d" % self.calls, TaskStatus.COMPLETED,
                                    output_uris=["https://example.invalid/v.mp4"])

            def get_status(self, task_id):
                return ProviderTask(self.name, task_id, TaskStatus.COMPLETED)

        with tempfile.TemporaryDirectory() as root:
            db_path = Path(root) / "legacy.sqlite3"
            # Verify smooth migration from older schema lacking request_hash/currency/reconciled_at.
            con = sqlite3.connect(str(db_path))
            con.execute("""CREATE TABLE tasks (
                id TEXT PRIMARY KEY, project_id TEXT, provider TEXT NOT NULL, provider_task_id TEXT NOT NULL,
                status TEXT NOT NULL, estimated_cost_usd REAL, actual_cost_usd REAL,
                output_uris_json TEXT NOT NULL DEFAULT '[]', local_path TEXT, error TEXT,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}')""")
            con.commit()
            con.close()

            store = TaskStore(str(db_path))
            p_bad = CountingProvider("p_bad", fail=True)
            p_good = CountingProvider("p_good")
            mgr = ProviderManager(video={"p_bad": p_bad, "p_good": p_good})
            svc = GenerationService(mgr, store, budget_limit_usd=5.0)
            req = VideoRequest("same prompt", "m", estimated_cost_usd=1.5)
            t1 = svc.submit_video("p_good", req, "proj1")
            t2 = svc.submit_video("p_good", req, "proj1")
            self.assertEqual(p_good.calls, 1)  # Duplicate prevented by cache!
            self.assertTrue(t2.metadata.get("cache_hit"))
            svc.reconcile_cost(t1.metadata["local_task_id"], 1.2)
            summary = svc.cost_summary("proj1")
            self.assertAlmostEqual(summary["actual_total_usd"], 1.2)
            self.assertAlmostEqual(summary["variance_usd"], -0.3)

            # Controlled explicit fallback.
            t_fb = svc.submit_video("p_bad", VideoRequest("fallback shot", "m", estimated_cost_usd=1.0),
                                    "proj1", fallback_providers=["p_good"])
            self.assertEqual(t_fb.provider, "p_good")
            self.assertTrue(t_fb.metadata.get("fallback_used"))

            # Gemini director wired to budget gate.
            g_resp = {
                "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 200, "totalTokenCount": 300},
                "candidates": [{"content": {"parts": [{"text": json.dumps({"shots": [
                    {"duration_seconds": 4.0, "shot_type": "wide", "camera_move": "static",
                     "visual_action": "open", "narration": "افتتاحية", "prompt": "wide shot",
                     "transition_in": "fade", "transition_out": "fade"},
                ]})}]}}],
            }
            director = GoogleGeminiDirector(project="p", model="gemini-t",
                                            token_provider=lambda: "tok", transport=FakeTransport([g_resp]))
            brief = ProductionBrief("idea", "ad-studio", "users", "sell", "clean", 4.0)
            board, gid = svc.submit_storyboard(director, brief, ["افتتاحية"], project_id="proj1",
                                               estimated_cost_usd=0.05,
                                               actual_cost_calculator=lambda u: u["totalTokenCount"] * 0.0001)
            self.assertEqual(len(board.shots), 1)
            self.assertAlmostEqual(store.get(gid)["actual_cost_usd"], 0.03)
            with self.assertRaises(BudgetError):
                svc.submit_storyboard(director, brief, ["افتتاحية"], project_id="proj1", estimated_cost_usd=9.9)


class TestSceneAdaptersPreflightPipelineAndDelivery(unittest.TestCase):
    def test_scene_level_adapters_for_stickman_mony_mapdocs(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            s0, s1 = root / "s0.png", root / "s1.png"
            v0, v1 = root / "v0.wav", root / "v1.wav"
            Image.new("RGB", (180, 320), "#223344").save(s0)
            Image.new("RGB", (180, 320), "#443322").save(s1)
            sr = 44100
            write_wav(str(v0), 0.3 * np.sin(2 * np.pi * 300 * np.arange(sr // 2) / sr), sr)
            write_wav(str(v1), 0.3 * np.sin(2 * np.pi * 400 * np.arange(sr // 2) / sr), sr)

            skit = {"title": "skit-demo", "lines": [
                {"who": "a", "say": "مرحبا", "shot": "wide", "_t0": 0.0, "_t1": 0.6, "_dur": 0.5},
                {"who": "b", "say": "أهلا بك", "shot": "close", "_t0": 0.7, "_t1": 1.3, "_dur": 0.5},
            ], "_end_lines": 1.4, "_card": 0.0}
            p_st, a_st = stickman_to_scene_project(skit, {0: str(s0), 1: str(s1)}, {0: str(v0), 1: str(v1)},
                                                   width=180, height=320, fps=10)
            self.assertEqual(p_st.metadata["adapter"], "scene-level-v1")
            self.assertEqual(len(p_st.tracks[0].clips), 2)
            self.assertEqual(len(p_st.tracks[1].clips), 2)
            self.assertEqual(len(p_st.tracks[2].clips), 2)

            story = {"title": "beats-demo", "_states": [
                {"t0": 0.0, "dur": 1.0, "title": ["الجزء 1"], "say": "مقدمة", "_speech_dur": 0.5},
                {"t0": 1.0, "dur": 1.0, "title": ["الجزء 2"], "say": "خاتمة", "_speech_dur": 0.5},
            ], "_card": 0.0}
            p_mn, _ = mony_to_scene_project(story, {0: str(s0), 1: str(s1)}, {0: str(v0), 1: str(v1)},
                                            width=180, height=320, fps=10)
            p_md, _ = mapdocs_to_scene_project(story, {0: str(s0), 1: str(s1)}, {0: str(v0), 1: str(v1)},
                                               width=180, height=320, fps=10)
            self.assertEqual(p_mn.metadata["skill"], "mony")
            self.assertEqual(p_md.metadata["skill"], "mapdocs")
            if ffmpeg_path():
                rendered = TimelineRenderer().render(p_st, a_st, str(root / "stickman-scene.mp4"))
                self.assertTrue(Path(rendered.path).is_file())
                self.assertTrue(rendered.quality.metadata["audio_present"])

    def test_preflight_pipeline_resume_delivery_bundle_and_cli(self):
        if not ffmpeg_path():
            self.skipTest("FFmpeg is unavailable")
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            asset_dir = root / "assets"
            asset_dir.mkdir()
            s0 = asset_dir / "shot0.png"
            s1 = asset_dir / "shot1.png"
            unused = asset_dir / "orphan.txt"
            Image.new("RGB", (270, 480), "#102840").save(s0)
            Image.new("RGB", (270, 480), "#284010").save(s1)
            unused.write_text("leftover", encoding="utf-8")

            bad_skit = root / "bad.json"
            bad_skit.write_text(json.dumps({
                "cast": {"ali": {}},
                "lines": [{"who": "ali", "say": "hi", "focus": "ghost"}],
            }), encoding="utf-8")
            pf = preflight_skill_document("stickman", str(bad_skit), asset_dir=str(asset_dir))
            self.assertFalse(pf.passed)
            self.assertTrue(any("focus='ghost'" in e for e in pf.errors))
            self.assertIn("orphan.txt", pf.unused_files)

            work = root / "pipe"
            pipe = ProductionPipeline(str(work), project_id="demo-pipe")
            brief = ProductionBrief("إطلاق منتج جديد", "ad-studio", "العائلات", "إعلان", "editorial", 4.0, "9:16")
            state = pipe.run(brief, ["لقطة أولى", "لقطة ثانية"], local_scene_assets={0: str(s0), 1: str(s1)})
            self.assertEqual(state["status"], "completed")
            for stage in PIPELINE_STAGES:
                self.assertIn(state["stages"][stage]["status"], ("completed", "skipped"))
            self.assertEqual(state["stages"]["provider_jobs"]["status"], "skipped")
            export_dir = work / "export"
            for name in ("video.mp4", "thumbnail.png", "contact-sheet.png", "subtitles.srt", "subtitles.vtt",
                         "project.json", "assets-manifest.json", "qc-report.json", "cost-report.json",
                         "delivery-manifest.json"):
                self.assertTrue((export_dir / name).is_file(), "missing %s" % name)

            # Verify resume does NOT re-run completed stages.
            before_ts = state["stages"]["storyboard"]["finished_at"]
            resumed = ProductionPipeline(str(work), project_id="demo-pipe").run(
                brief, ["لقطة أولى", "لقطة ثانية"], local_scene_assets={0: str(s0), 1: str(s1)}
            )
            self.assertEqual(resumed["stages"]["storyboard"]["finished_at"], before_ts)

            # CLI smoke checks: export-profile, subtitles, contact-sheet, preflight.
            reframed_out = root / "proj-16x9.json"
            with redirect_stdout(StringIO()):
                self.assertEqual(cli_main([
                    "export-profile", str(export_dir / "project.json"),
                    "--profile", "16:9", "--out", str(reframed_out),
                ]), 0)
            self.assertEqual(json.loads(reframed_out.read_text(encoding="utf-8"))["width"], 1920)
            cues_json = root / "cues.json"
            cues_json.write_text(json.dumps([{"start": 0.0, "end": 1.2, "text": "مرحبا"}]), encoding="utf-8")
            with redirect_stdout(StringIO()):
                self.assertEqual(cli_main(["subtitles", str(cues_json), "--out", str(root / "c.vtt")]), 0)
            self.assertTrue((root / "c.vtt").is_file())


if __name__ == "__main__":
    unittest.main()
