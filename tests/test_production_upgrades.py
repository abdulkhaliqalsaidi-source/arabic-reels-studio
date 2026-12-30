"""Unit & integration tests for Wave 2 + Wave 3 production upgrades."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class ProductionUpgradesTests(unittest.TestCase):
    def test_geo_lookup_resolves_arabic_and_english_places(self) -> None:
        sys.path.insert(0, str(ROOT / "mapdocs" / "engine"))
        import geo_lookup  # type: ignore[import-not-found]

        self.assertIsNotNone(geo_lookup.resolve_place("باب المندب"))
        self.assertIsNotNone(geo_lookup.resolve_place("السويس"))
        self.assertIsNotNone(geo_lookup.resolve_place("هرمز"))
        self.assertIsNotNone(geo_lookup.resolve_place("عدن"))
        self.assertIsNotNone(geo_lookup.resolve_place("Istanbul"))

        beat = {
            "dur": 4.0,
            "cam": {"place": "باب المندب", "zoom": 9},
            "pins": ["عدن", {"place": "مضيق هرمز", "color": "red"}],
            "routes": [{"points": ["السويس", "باب المندب", "مضيق هرمز"], "color": "gold"}],
            "measure": {"from": "باب المندب", "to": "جيبوتي", "label": "29 كم"},
        }
        resolved = geo_lookup.resolve_beat_places(beat)
        self.assertAlmostEqual(resolved["cam"]["lon"], 43.33, places=1)
        self.assertEqual(len(resolved["pins"]), 2)
        self.assertEqual(resolved["pins"][0]["label"], "عدن")
        self.assertEqual(len(resolved["routes"][0]["points"]), 3)
        self.assertIsInstance(resolved["measure"]["from"], list)
        self.assertIsInstance(resolved["measure"]["to"], list)

    def test_idea_to_video_generates_schema_valid_specs_for_all_7_skills(self) -> None:
        from scripts.idea_to_video import SUPPORTED_SKILLS, generate_spec

        topics = {
            "mony": "كيف تبني صندوق طوارئ يحميك من الأزمات",
            "mapdocs": "رحلة التجارة بين قناة السويس وباب المندب ومضيق هرمز",
            "stickman": "صديقك الذي يستلف ويختفي يوم الراتب",
            "parking-tutorial": "طريقة الركن الموازي بين سيارتين بسهولة",
            "animated-ad-2d": "تطبيق مذاكرة ذكي ينظم وقت الطالب",
            "ad-studio": "عروض القهوة اليمنية الفاخرة للشهر الجديد",
            "kids-stories": "أرنوب يتعلم الصدق والتعاون في الغابة",
        }
        with tempfile.TemporaryDirectory(prefix="ars-idea-test-") as tmp:
            for sk in SUPPORTED_SKILLS:
                out_p = Path(tmp) / f"{sk}.json"
                res = generate_spec(sk, topics[sk], provider="offline", voice="none", out_spec=out_p)
                self.assertTrue(res["schema_valid"], sk)
                self.assertTrue(out_p.is_file(), sk)
                data = json.loads(out_p.read_text(encoding="utf-8"))
                self.assertIsInstance(data, dict)

    def test_pro_thumbnail_designer_and_voice_helpers(self) -> None:
        from allskill_core.publish_pack import design_pro_thumbnail, pcm_audio_summary
        from allskill_core.voice_compat import (
            align_timings_to_display_words,
            compute_mouth_envelope,
            synthesize_lines_parallel,
        )

        with tempfile.TemporaryDirectory(prefix="ars-thumb-test-") as tmp:
            raw_p = Path(tmp) / "raw.png"
            out_p = Path(tmp) / "thumb.png"
            Image.new("RGB", (540, 960), (22, 34, 58)).save(raw_p)
            design_pro_thumbnail(str(raw_p), str(out_p), title="صندوق الطوارئ المالي", handle="@yourbrand")
            self.assertTrue(out_p.is_file())
            im = Image.open(out_p)
            self.assertEqual(im.size, (540, 960))
            # Verify text/scrim actually modified pixels compared to flat input
            diff = np.abs(np.asarray(im, dtype=np.int16) - np.asarray(Image.open(raw_p), dtype=np.int16)).mean()
            self.assertGreater(diff, 4.0)

        self.assertEqual(synthesize_lines_parallel([1, 2, 3], lambda x: x + 5, max_workers=3), [6, 7, 8])
        wt = align_timings_to_display_words("في عام 2026 ارتفع النمو", [{"word": "a", "start": 0.0, "end": 0.5}], 2.0)
        self.assertEqual(len(wt), 5)
        t = np.linspace(0, 1.0, 44100, dtype=np.float32)
        sig = np.sin(2 * np.pi * 220 * t) * 0.4
        env = compute_mouth_envelope(sig, fps=30)
        self.assertGreaterEqual(len(env), 30)
        dur, peak_db, status = pcm_audio_summary(sig, 44100)
        self.assertEqual(status, "OK")
        self.assertAlmostEqual(dur, 1.0, places=1)
        self.assertGreater(peak_db, -15.0)

    def test_kids_to_coloring_bridge_produces_valid_spec(self) -> None:
        from allskill_core.schema_validation import validate_skill_document
        from scripts.kids_to_coloring_bridge import convert_kids_story_to_coloring_spec

        sample = json.loads(
            (ROOT / "kids-stories" / "examples" / "arnoub-learns-sharing" / "story-shorts-ar.json").read_text(
                encoding="utf-8"
            )
        )
        coloring = convert_kids_story_to_coloring_spec(sample, page_count=6)
        validate_skill_document("coloring-story-studio", coloring)
        self.assertEqual(coloring["story_config"]["category"], "friendship_cooperation")

    def test_studio_fastapi_endpoints_and_security_guards(self) -> None:
        try:
            from fastapi.testclient import TestClient  # type: ignore[import-not-found]
        except ImportError:
            self.skipTest("fastapi / httpx not installed")

        from studio.server import app

        client = TestClient(app)
        self.assertEqual(client.get("/api/gallery").status_code, 200)
        self.assertEqual(client.get("/api/engines").status_code, 200)
        self.assertEqual(client.get("/api/doctor").status_code, 200)
        self.assertEqual(client.get("/api/specs").status_code, 200)
        self.assertEqual(client.get("/api/jobs").status_code, 200)

        audit_r = client.post("/api/tts-audit", json={"text": "في 2026 ارتفع النمو بنسبة 12.5%"})
        self.assertEqual(audit_r.status_code, 200)
        self.assertIn("prepared", audit_r.json())

        # Security: block path traversal on spec-content & render queue
        self.assertEqual(client.get("/api/spec-content", params={"path": "../../etc/passwd"}).status_code, 400)
        self.assertEqual(
            client.put(
                "/api/spec-content",
                json={"skill_id": "mony", "path": "pronunciation_ar.json", "content": {"beats": [{"dur": 1}]}},
            ).status_code,
            400,
        )
        self.assertEqual(
            client.post(
                "/api/jobs/render",
                json={"skill_id": "mony", "spec_path": "../../evil.json", "engine": "pillow", "voice": "none"},
            ).status_code,
            400,
        )

        # Create a real spec via Studio API, read it back, validate save, then clean up
        created_path = None
        try:
            cr = client.post(
                "/api/specs/create",
                json={
                    "skill_id": "mony",
                    "topic": "اختبار توليد سكربت من الاستوديو",
                    "provider": "offline",
                    "voice": "none",
                },
            )
            self.assertEqual(cr.status_code, 200, cr.text)
            payload = cr.json()
            created_path = Path(payload["spec_path"])
            rel = payload["rel_spec_path"]
            rd = client.get("/api/spec-content", params={"path": rel})
            self.assertEqual(rd.status_code, 200)
            content = rd.json()["content"]
            content["title"] = "عنوان معدّل من المحرر المرئي"
            sv = client.put("/api/spec-content", json={"skill_id": "mony", "path": rel, "content": content})
            self.assertEqual(sv.status_code, 200, sv.text)
            # Reject schema-invalid save cleanly with 422
            bad = client.put("/api/spec-content", json={"skill_id": "mony", "path": rel, "content": {"beats": []}})
            self.assertEqual(bad.status_code, 422)
        finally:
            if created_path and created_path.is_file():
                os.remove(created_path)


if __name__ == "__main__":
    unittest.main()
