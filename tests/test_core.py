import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from allskill_core.arabic import has_arabic, shape_text
from allskill_core.assets import AssetManager
from allskill_core.director import ProductionBrief, ShotPlanner
from allskill_core.errors import BudgetError, ValidationError
from allskill_core.jobs import BudgetPolicy, TaskStore
from allskill_core.providers.runway import RunwayProvider
from allskill_core.providers.veo import GoogleVeoProvider
from allskill_core.providers.gemini import GoogleGeminiDirector
from allskill_core.quality import ffmpeg_path, inspect_audio, inspect_image, inspect_video
from allskill_core.rendering import TimelineRenderer
from allskill_core.schema_validation import validate_skill_document
from allskill_core.skill_adapter import export_rendered_skill, rendered_skill_project
from allskill_core.service import GenerationService
from allskill_core.timeline import (
    CameraMove, Clip, Keyframe, Project, Track, TrackKind, TransitionKind,
    evaluate_keyframes, project_from_dict,
)
from allskill_core.types import ImageRequest, ProviderTask, TaskStatus, VideoRequest


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, headers=None, body=None, timeout=60):
        self.calls.append((method, url, headers or {}, body, timeout))
        response = self.responses.pop(0)
        return response if isinstance(response, bytes) else json.dumps(response).encode("utf-8")


class FakeVideoProvider:
    name = "fake"

    def generate(self, request):
        return ProviderTask("fake", "remote-accepted", TaskStatus.SUBMITTED)

    def get_status(self, task_id):
        return ProviderTask("fake", task_id, TaskStatus.COMPLETED, output_uris=["https://example.invalid/out.mp4"])

    def cancel(self, task_id):
        return ProviderTask("fake", task_id, TaskStatus.CANCELLED)

    def download(self, task, destination, output_index=0):
        return destination


class FakeProviders:
    def __init__(self):
        self.provider = FakeVideoProvider()

    def video_provider(self, name):
        return self.provider

    def image_provider(self, name):
        return self.provider


class TestCoreTextAndTimeline(unittest.TestCase):
    def test_arabic_shaping(self):
        self.assertTrue(has_arabic("استوديو الفيديو"))
        self.assertFalse(has_arabic("allSkill"))
        self.assertEqual(shape_text("allSkill", rtl=False), "allSkill")
        self.assertTrue(shape_text("مرحبا", rtl=True))

    def test_timeline_contract_and_keyframes(self):
        clip = Clip(
            id="shot-1", asset_id="asset-1", start=0, duration=4,
            camera_move=CameraMove.PUSH_IN, transition_in=TransitionKind.FADE,
            keyframes={"scale": [Keyframe(0, 1.0), Keyframe(4, 1.2)]},
        )
        project = Project("demo", 1080, 1920, 30, [Track(TrackKind.VIDEO, "Video", [clip], id="video")])
        self.assertEqual(project.validate(), [])
        self.assertEqual(project.duration, 4)
        self.assertAlmostEqual(evaluate_keyframes(clip.keyframes["scale"], 2, 1), 1.1)
        serialized = project.to_dict()
        restored = project_from_dict(serialized)
        self.assertEqual(restored.tracks[0].clips[0].camera_move, CameraMove.PUSH_IN)
        import jsonschema
        schema = json.loads((Path(__file__).resolve().parents[1] / "schemas" / "project-v1.schema.json").read_text(encoding="utf-8"))
        jsonschema.validate(serialized, schema)
        self.assertTrue(Clip("bad", 0, float("nan")).validate())
        self.assertTrue(Clip("bad", 0, 2, keyframes={"x": [Keyframe(float("nan"), 0)]}).validate())

    def test_old_scene_draft_migrates(self):
        project = project_from_dict({"name": "legacy", "scenes": [{"id": "s1", "source": "a.mp4", "start": 0, "duration": 3}]})
        self.assertEqual(project.schema_version, "1.0")
        self.assertEqual(project.tracks[0].clips[0].asset_id, "a.mp4")
        self.assertEqual(project.duration, 3)

    def test_existing_skill_video_adapts_to_shared_timeline_with_audio(self):
        if not ffmpeg_path():
            self.skipTest("FFmpeg/imageio-ffmpeg is unavailable")
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "mapdocs-source.mp4"
            output = Path(root) / "mapdocs-shared.mp4"
            subprocess.run([
                ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "color=c=#245e8a:s=160x90:r=10:d=0.8",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=0.8",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(source),
            ], check=True, timeout=30)
            project, assets = rendered_skill_project("mapdocs", "mapdocs adapter", str(source), 0.8, 160, 90, 10)
            self.assertEqual([track.kind for track in project.tracks], [TrackKind.VIDEO, TrackKind.SOUND_EFFECTS])
            self.assertEqual(project.tracks[0].clips[0].asset_id, project.tracks[1].clips[0].asset_id)
            result = export_rendered_skill("mapdocs", "mapdocs adapter", str(source), str(output), 0.8, 160, 90, 10)
            self.assertTrue(output.is_file())
            self.assertEqual(result.quality.metadata["width"], 160)
            self.assertTrue(result.quality.metadata["audio_present"])
            self.assertEqual(result.quality.metadata["audio_quality"]["status"], "PASS")

    def test_legacy_schemas_validate_all_skill_examples_and_cli(self):
        root = Path(__file__).resolve().parents[1]
        groups = {
            "stickman": [root / "stickman" / "examples", root / "stickman" / "skits"],
            "mony": [root / "mony" / "examples"],
            "mapdocs": [root / "mapdocs" / "examples"],
            "ad-studio": [root / "ad-studio" / "examples"],
            "kids-stories": [root / "kids-stories" / "examples"],
            "parking-tutorial": [root / "parking-tutorial-video-skill" / "examples"],
            "animated-ad-2d": [root / "2d-animated-ad-creator-skill" / "examples"],
        }
        sample_path = None
        count = 0
        for skill, folders in groups.items():
            for folder in folders:
                paths = sorted(folder.rglob("*.json"))
                if skill == "kids-stories":
                    paths = [path for path in paths if path.name.startswith("story")]
                else:
                    paths = [path for path in paths if path.parent == folder]
                for path in paths:
                    with self.subTest(skill=skill, example=path.name):
                        document = json.loads(path.read_text(encoding="utf-8"))
                        validate_skill_document(skill, document, document_path=str(path))
                        sample_path = sample_path or (skill, path)
                        count += 1
        self.assertEqual(count, 44)
        with self.assertRaisesRegex(ValidationError, "Invalid mapdocs document"):
            validate_skill_document("mapdocs", {"beats": []})
        with self.assertRaisesRegex(ValidationError, "references a speaker missing from cast"):
            validate_skill_document("stickman", {
                "cast": {"hero": {}}, "lines": [{"who": "ghost", "say": "Hello"}],
            })
        with self.assertRaisesRegex(ValidationError, "image references a missing local asset"):
            validate_skill_document("ad-studio", {
                "headline": ["Test"], "image": "missing-local-image.png",
            })
        from contextlib import redirect_stdout
        from io import StringIO
        from allskill_core.cli import main as cli_main
        skill, path = next(
            (skill, path)
            for skill, folders in groups.items()
            for folder in folders
            for path in sorted(folder.rglob("*.json"))
            if skill != "kids-stories" and path.parent == folder
        )
        with redirect_stdout(StringIO()):
            self.assertEqual(cli_main(["skill-check", skill, str(path)]), 0)


class TestCoreAssetsAndJobs(unittest.TestCase):
    def test_asset_manifest_hash_and_path_guard(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as outside:
            asset_path = Path(root) / "voice.wav"
            asset_path.write_bytes(b"voice")
            manager = AssetManager(root)
            record = manager.add("voice.wav", license="user-provided")
            self.assertEqual(record.size_bytes, 5)
            self.assertEqual(len(record.sha256), 64)
            self.assertEqual(manager.check(["voice.wav", "missing.png"]), ["missing asset: missing.png"])
            with self.assertRaises(ValidationError):
                manager.add(str(Path(outside) / "private.wav"))
            manager.write_manifest("manifest.json")
            self.assertTrue((Path(root) / "manifest.json").is_file())

    def test_task_store_resume_and_budget_gate(self):
        with tempfile.TemporaryDirectory() as root:
            store = TaskStore(str(Path(root) / "tasks.sqlite3"))
            pending = ProviderTask("runway", "remote-1", TaskStatus.SUBMITTED,
                                   estimated_cost_usd=2.0, metadata={"local_task_id": "local-1"})
            store.save(pending, project_id="project-a")
            self.assertEqual(len(store.list_resumable("project-a")), 1)
            self.assertEqual(store.committed_cost("project-a"), 2.0)
            BudgetPolicy(3.0).check(0.5, store.committed_cost("project-a"))
            with self.assertRaises(BudgetError):
                BudgetPolicy(3.0).check(2.0, store.committed_cost("project-a"))
            with self.assertRaises(BudgetError):
                BudgetPolicy(3.0).check(None, 0)
            completed = ProviderTask("runway", "remote-1", TaskStatus.COMPLETED,
                                     output_uris=["https://example.invalid/output.mp4"],
                                     metadata={"local_task_id": "local-1"})
            store.save(completed)
            self.assertEqual(store.get("local-1")["status"], TaskStatus.COMPLETED)
            self.assertEqual(store.list_resumable(), [])

    def test_generation_service_persists_and_resumes_without_provider_fallback(self):
        with tempfile.TemporaryDirectory() as root:
            store = TaskStore(str(Path(root) / "tasks.sqlite3"))
            service = GenerationService(FakeProviders(), store, budget_limit_usd=5.0)
            submitted = service.submit_video(
                "fake", VideoRequest("one shot", "model", estimated_cost_usd=2.0), "project-a")
            local_id = submitted.metadata["local_task_id"]
            self.assertEqual(store.get(local_id)["status"], TaskStatus.SUBMITTED)
            completed = service.poll(local_id)
            self.assertEqual(completed.status, TaskStatus.COMPLETED)
            self.assertEqual(store.get(local_id)["provider_task_id"], "remote-accepted")
            self.assertEqual(service.resume("project-a"), [])
            with self.assertRaises(BudgetError):
                service.submit_video("fake", VideoRequest("unknown cost", "model"), "project-a")


class TestCoreProviders(unittest.TestCase):
    def test_gemini_director_structured_storyboard(self):
        response = {"candidates": [{"content": {"parts": [{"text": json.dumps({"shots": [
            {"duration_seconds": 3.5, "shot_type": "wide", "camera_move": "static",
             "visual_action": "Open on the old harbor", "narration": "نبدأ من الميناء القديم",
             "prompt": "Original wide harbor establishing shot", "transition_in": "fade", "transition_out": "none"},
            {"duration_seconds": 4.5, "shot_type": "close_up", "camera_move": "slow_push_in",
             "visual_action": "Reveal a hand-drawn route", "narration": "ثم نكشف مسار الرحلة",
             "prompt": "Original close shot of a route being drawn", "transition_in": "none", "transition_out": "fade"},
        ]})}]}}]}
        transport = FakeTransport([response])
        director = GoogleGeminiDirector(project="demo", location="us-central1", model="gemini-test",
                                        token_provider=lambda: "test-token", transport=transport)
        brief = ProductionBrief("An old harbor opens", "mapdocs", "families", "introduce the route",
                                "editorial documentary", 8)
        board = director.create_storyboard(brief, ["Open at the harbor", "Reveal the route"],
                                           {"palette": ["navy", "sand"]})
        self.assertEqual(len(board.shots), 2)
        self.assertAlmostEqual(board.duration_seconds, 8)
        self.assertEqual(board.validate(), [])
        self.assertEqual(transport.calls[0][2]["Authorization"], "Bearer test-token")
        self.assertEqual(transport.calls[0][3]["generationConfig"]["responseMimeType"], "application/json")
        self.assertEqual(board.to_dict()["shots"][1]["camera_move"], "slow_push_in")

    def test_runway_submit_poll_and_download(self):
        transport = FakeTransport([
            {"id": "runway-1", "status": "PENDING"},
            {"id": "runway-1", "status": "SUCCEEDED", "output": ["https://cdn.example/video.mp4"]},
            b"fake-mp4-bytes",
        ])
        provider = RunwayProvider(api_key="test-key", transport=transport)
        submitted = provider.generate(VideoRequest("slow camera move", "test-model", duration_seconds=5))
        self.assertEqual(submitted.status, TaskStatus.SUBMITTED)
        self.assertEqual(transport.calls[0][1], "https://api.dev.runwayml.com/v1/text_to_video")
        self.assertEqual(transport.calls[0][2]["X-Runway-Version"], "2024-11-06")
        completed = provider.get_status(submitted.task_id)
        self.assertEqual(completed.status, TaskStatus.COMPLETED)
        with tempfile.TemporaryDirectory() as root:
            path = provider.download(completed, str(Path(root) / "result.mp4"))
            self.assertEqual(Path(path).read_bytes(), b"fake-mp4-bytes")

    def test_runway_image_and_validation(self):
        transport = FakeTransport([{"id": "img-1", "status": "PENDING"}])
        provider = RunwayProvider(api_key="test-key", transport=transport)
        task = provider.generate_image(ImageRequest("clean product photo", "image-model"))
        self.assertEqual(task.task_id, "img-1")
        self.assertEqual(transport.calls[0][1], "https://api.dev.runwayml.com/v1/text_to_image")
        with self.assertRaises(ValidationError):
            VideoRequest("", "model").validate()

    def test_veo_submit_and_completed_operation(self):
        transport = FakeTransport([
            {"name": "projects/demo/locations/us-central1/publishers/google/models/veo/operations/1"},
            {"done": True, "response": {"videos": [{"gcsUri": "gs://bucket/shot.mp4"}]}},
            b"veo-bytes",
        ])
        provider = GoogleVeoProvider(project="demo", token_provider=lambda: "test-token", transport=transport)
        request = VideoRequest("historical map movement", "veo-3.1-fast-generate-001", duration_seconds=6)
        task = provider.generate(request)
        self.assertEqual(task.status, TaskStatus.SUBMITTED)
        self.assertEqual(transport.calls[0][2]["Authorization"], "Bearer test-token")
        completed = provider.get_status(task.task_id)
        self.assertEqual(completed.status, TaskStatus.COMPLETED)
        with tempfile.TemporaryDirectory() as root:
            path = provider.download(completed, str(Path(root) / "shot.mp4"))
            self.assertEqual(Path(path).read_bytes(), b"veo-bytes")


class TestCoreQualityAndDirector(unittest.TestCase):
    def test_image_quality_check(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as root:
            path = str(Path(root) / "still.png")
            Image.new("RGB", (32, 48), "navy").save(path)
            report = inspect_image(path)
            self.assertEqual(report.status, "PASS")
            self.assertEqual(report.metadata["width"], 32)
            broken = Path(root) / "broken.png"
            broken.write_bytes(b"this is not a PNG")
            self.assertEqual(inspect_image(str(broken)).status, "FAIL")

    def test_video_quality_check_rejects_corrupt_media(self):
        if not ffmpeg_path():
            self.skipTest("FFmpeg/imageio-ffmpeg is unavailable")
        with tempfile.TemporaryDirectory() as root:
            broken = Path(root) / "broken.mp4"
            broken.write_bytes(b"not an mp4")
            report = inspect_video(str(broken))
            self.assertEqual(report.status, "FAIL")
            self.assertIn("decode", {check.name for check in report.checks})

    def test_video_quality_check_detects_long_black_and_frozen_sections(self):
        if not ffmpeg_path():
            self.skipTest("FFmpeg/imageio-ffmpeg is unavailable")
        with tempfile.TemporaryDirectory() as root:
            clip = Path(root) / "black.mp4"
            subprocess.run([
                ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "color=c=black:s=160x90:r=10:d=4",
                "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip),
            ], check=True, timeout=30)
            report = inspect_video(str(clip))
            self.assertEqual(len(report.metadata["black_segments"]), 1)
            self.assertEqual(len(report.metadata["freeze_segments"]), 1)
            check = next(check for check in report.checks if check.name == "black_freeze")
            self.assertEqual(check.status, "WARN")

    def test_timeline_renderer_exports_decodable_mp4(self):
        if not ffmpeg_path():
            self.skipTest("FFmpeg/imageio-ffmpeg is unavailable")
        from contextlib import redirect_stdout
        from io import StringIO
        from PIL import Image
        from allskill_core.cli import main as cli_main
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            still = root / "still.png"
            tone = root / "tone.wav"
            Image.new("RGB", (160, 90), "#245e8a").save(still)
            subprocess.run([ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
                            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
                            "-t", "0.8", "-ac", "1", "-c:a", "pcm_s16le", str(tone)],
                           check=True, timeout=30)
            tone_report = inspect_audio(str(tone))
            self.assertEqual(tone_report.status, "PASS")
            self.assertGreater(tone_report.metadata["mean_volume_db"], -50)
            with redirect_stdout(StringIO()):
                self.assertEqual(cli_main(["qc", str(tone)]), 0)
            silence = root / "silence.wav"
            subprocess.run([ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
                            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                            "-t", "0.8", "-c:a", "pcm_s16le", str(silence)],
                           check=True, timeout=30)
            silence_report = inspect_audio(str(silence))
            self.assertEqual(silence_report.status, "WARN")
            self.assertIn("silence", {check.name for check in silence_report.checks})
            project = Project("local-render", 160, 90, 10, [
                Track(TrackKind.IMAGE, "background", [Clip(
                    "asset-1", 0, 0.8, transition_in=TransitionKind.FADE,
                    transition_out=TransitionKind.FADE,
                )], id="image-track"),
                Track(TrackKind.VOICE, "voice", [Clip("asset-audio", 0, 0.8, gain_db=-6)], id="voice-track"),
            ])
            result = TimelineRenderer().render(
                project, {"asset-1": str(still), "asset-audio": str(tone)}, str(root / "preview.mp4"))
            self.assertTrue(Path(result.path).is_file())
            self.assertGreater(Path(result.path).stat().st_size, 1000)
            self.assertIn("decode", {check.name for check in result.quality.checks})
            self.assertEqual(result.quality.metadata["width"], 160)
            self.assertTrue(result.quality.metadata["audio_present"])
            self.assertEqual(result.quality.metadata["audio_quality"]["status"], "PASS")
            self.assertAlmostEqual(result.quality.metadata["duration_seconds"], 0.8, delta=0.15)

    def test_timeline_renderer_applies_keyframes_camera_and_cross_dissolve(self):
        if not ffmpeg_path():
            self.skipTest("FFmpeg/imageio-ffmpeg is unavailable")
        from PIL import Image, ImageDraw
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            moving_asset = root / "moving.png"
            Image.new("RGB", (40, 40), "#ffff00").save(moving_asset)
            moving = Project("animated-overlay", 160, 90, 10, [
                Track(TrackKind.IMAGE, "overlay", [Clip(
                    "moving", 0, 1, x=0, y=20, width=40, height=40,
                    keyframes={
                        "x": [Keyframe(0, 0), Keyframe(1, 80)],
                        "opacity": [Keyframe(0, 0.05), Keyframe(1, 0.8)],
                    },
                )], id="overlay-track"),
            ])
            moved_path = root / "keyframed.mp4"
            TimelineRenderer().render(moving, {"moving": str(moving_asset)}, str(moved_path))

            def frame_at(video, at, name):
                output = root / name
                subprocess.run(
                    [ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-ss", str(at),
                     "-i", str(video), "-frames:v", "1", str(output)],
                    check=True, timeout=30,
                )
                with Image.open(output) as image:
                    return image.convert("RGB").copy()

            early = frame_at(moved_path, 0.1, "early.png")
            late = frame_at(moved_path, 0.8, "late.png")
            early_box = early.crop((0, 20, 50, 65))
            late_box = late.crop((60, 20, 120, 65))
            self.assertGreater(late_box.getpixel((24, 20))[0], early_box.getpixel((28, 20))[0] + 70)
            self.assertGreater(late_box.getpixel((24, 20))[1], early_box.getpixel((28, 20))[1] + 70)

            camera_asset = root / "camera.png"
            camera_image = Image.new("RGB", (160, 90), "#18354d")
            ImageDraw.Draw(camera_image).rectangle((60, 30, 99, 59), fill="#ffff00")
            camera_image.save(camera_asset)
            camera = Project("camera-move", 160, 90, 10, [
                Track(TrackKind.IMAGE, "scene", [Clip(
                    "camera", 0, 1, camera_move=CameraMove.PUSH_IN,
                    keyframes={"scale": [Keyframe(0, 1), Keyframe(1, 1.05)]},
                )], id="camera-track"),
            ])
            camera_path = root / "camera.mp4"
            TimelineRenderer().render(camera, {"camera": str(camera_asset)}, str(camera_path))
            camera_early = frame_at(camera_path, 0.1, "camera-early.png")
            camera_late = frame_at(camera_path, 0.8, "camera-late.png")
            early_yellow = sum(1 for pixel in camera_early.get_flattened_data()
                               if pixel[0] > 180 and pixel[1] > 180 and pixel[2] < 80)
            late_yellow = sum(1 for pixel in camera_late.get_flattened_data()
                              if pixel[0] > 180 and pixel[1] > 180 and pixel[2] < 80)
            self.assertGreater(late_yellow, early_yellow * 1.2)

            other_moves = [
                CameraMove.PULL_OUT,
                CameraMove.PAN_LEFT,
                CameraMove.PAN_RIGHT,
                CameraMove.TILT_UP,
                CameraMove.TILT_DOWN,
            ]
            movement_clips = [
                Clip("camera", index * 0.3, 0.3, camera_move=move)
                for index, move in enumerate(other_moves)
            ]
            movement_project = Project("camera-library", 160, 90, 10, [
                Track(TrackKind.IMAGE, "scenes", movement_clips, id="movement-track"),
            ])
            movement_result = TimelineRenderer().render(
                movement_project, {"camera": str(camera_asset)}, str(root / "camera-library.mp4")
            )
            self.assertEqual(movement_result.quality.status, "WARN")
            self.assertIn("decode", {check.name for check in movement_result.quality.checks})

            red_asset = root / "red.png"
            blue_asset = root / "blue.png"
            Image.new("RGB", (160, 90), "#ff0000").save(red_asset)
            Image.new("RGB", (160, 90), "#0000ff").save(blue_asset)
            dissolve = Project("cross-dissolve", 160, 90, 10, [
                Track(TrackKind.BACKGROUND, "red", [Clip("red", 0, 0.8)], id="red-track"),
                Track(TrackKind.IMAGE, "blue", [Clip(
                    "blue", 0, 0.8, z_index=1, transition_in=TransitionKind.CROSS_DISSOLVE,
                )], id="blue-track"),
            ])
            dissolve_path = root / "dissolve.mp4"
            TimelineRenderer().render(
                dissolve, {"red": str(red_asset), "blue": str(blue_asset)}, str(dissolve_path)
            )
            dissolve_early = frame_at(dissolve_path, 0.1, "dissolve-early.png").getpixel((80, 45))
            dissolve_late = frame_at(dissolve_path, 0.7, "dissolve-late.png").getpixel((80, 45))
            self.assertGreater(dissolve_early[0], dissolve_early[2])
            self.assertGreater(dissolve_late[2], dissolve_late[0])

            orbit_project = Project("orbit-camera", 160, 90, 10, [
                Track(TrackKind.IMAGE, "scene", [Clip(
                    "camera", 0, 1, camera_move=CameraMove.ORBIT,
                )], id="orbit-track"),
            ])
            orbit_result = TimelineRenderer().render(
                orbit_project, {"camera": str(camera_asset)}, str(root / "orbit.mp4")
            )
            self.assertEqual(orbit_result.quality.metadata["width"], 160)

            unsupported = Project("unsupported-effect", 160, 90, 10, [
                Track(TrackKind.IMAGE, "scene", [Clip(
                    "camera", 0, 1, metadata={"effect": "nonexistent_fx"},
                )], id="unsupported-track"),
            ])
            with self.assertRaisesRegex(ValidationError, "does not implement effect"):
                TimelineRenderer().render(
                    unsupported, {"camera": str(camera_asset)}, str(root / "unsupported.mp4")
                )

    def test_timeline_renderer_renders_native_arabic_text_without_asset_path(self):
        if not ffmpeg_path():
            self.skipTest("FFmpeg/imageio-ffmpeg is unavailable")
        from contextlib import redirect_stdout
        from io import StringIO
        from PIL import Image
        from allskill_core.cli import main as cli_main
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            project = Project("arabic-caption", 320, 180, 10, [
                Track(TrackKind.TEXT, "caption", [Clip(
                    "", 0, 1, width=320, height=180,
                    metadata={
                        "text": "استوديو عربي AllSkill",
                        "font_size": 44,
                        "color": "#FFFFFF",
                        "stroke_color": "#102030",
                        "stroke_width": 2,
                        "align": "center",
                        "valign": "center",
                        "background": "#00000055",
                    },
                )], id="text-track"),
            ])
            project.require_valid()
            import jsonschema
            schema_path = Path(__file__).resolve().parents[1] / "schemas" / "project-v1.schema.json"
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            jsonschema.validate(project.to_dict(), schema)

            project_path = root / "project.json"
            project_path.write_text(json.dumps(project.to_dict(), ensure_ascii=False), encoding="utf-8")
            assets_path = root / "assets.json"
            assets_path.write_text("{}", encoding="utf-8")
            output = root / "arabic-caption.mp4"
            with redirect_stdout(StringIO()):
                exit_code = cli_main([
                    "timeline-render", str(project_path), "--assets", str(assets_path), "--out", str(output),
                ])
            self.assertEqual(exit_code, 0)
            self.assertTrue(output.is_file())
            frame_path = root / "arabic-frame.png"
            subprocess.run(
                [ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-ss", "0.5",
                 "-i", str(output), "-frames:v", "1", str(frame_path)],
                check=True, timeout=30,
            )
            with Image.open(frame_path) as frame:
                bright = sum(1 for pixel in frame.convert("RGB").get_flattened_data()
                             if pixel[0] > 180 and pixel[1] > 180 and pixel[2] > 180)
            self.assertGreater(bright, 100)

    def test_storyboard_plan_is_typed_and_duration_balanced(self):
        brief = ProductionBrief("A small shop opens", "ad-studio", "families", "announce a new opening",
                                "warm editorial", 12, constraints=["do not render price into generated footage"])
        board = ShotPlanner().plan(brief, ["The lights turn on", "A family enters", "Show the storefront"],
                                   {"palette": ["navy", "gold"]})
        self.assertEqual(len(board.shots), 3)
        self.assertAlmostEqual(board.duration_seconds, 12)
        self.assertEqual(board.validate(), [])
        self.assertIn("navy, gold", board.shots[0].prompt)


if __name__ == "__main__":
    unittest.main()
