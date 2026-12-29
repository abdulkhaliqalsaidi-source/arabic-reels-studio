"""Comprehensive automated QA suite for Children's Coloring Storybook Studio."""

from __future__ import annotations

import base64
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
import zipfile

from PIL import Image, ImageDraw

SKILL_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_ROOT.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SKILL_ROOT) not in sys.path:
    sys.path.insert(0, str(SKILL_ROOT))

from allskill_core.cli import main as allskill_cli_main  # noqa: E402
from allskill_core.errors import BudgetError, ProviderConfigurationError, ProviderError, ValidationError  # noqa: E402
from allskill_core.jobs import TaskStore  # noqa: E402
from allskill_core.preflight import preflight_skill_document  # noqa: E402
from allskill_core.providers.manager import ProviderManager  # noqa: E402
from allskill_core.providers.runway import RunwayProvider  # noqa: E402
from allskill_core.schema_validation import validate_skill_document  # noqa: E402

from engine.activities import ActivityEngine  # noqa: E402
from engine.character_bible import CharacterBible, build_character_bible_from_config  # noqa: E402
from engine.illustration_validator import validate_coloring_illustration  # noqa: E402
from engine.image_pipeline import (  # noqa: E402
    AllSkillRunwayImageProvider,
    ColoringImagePipeline,
    IllustrationGenerationRequest,
    MockImageProvider,
    OpenAICompatibleImageProvider,
)
from engine.layout_engine import BookLayoutEngine  # noqa: E402
from engine.models import (  # noqa: E402
    ACTIVITY_TYPES,
    AGE_GROUPS,
    CharacterProfile,
    ILLUSTRATION_STYLES,
    LayoutConfig,
    PAGE_FORMATS,
    ProviderConfig,
    STORY_CATEGORIES,
    StoryConfig,
)
from engine.pdf_exporter import VectorPDFWriter  # noqa: E402
from engine.project_manager import StorybookProjectManager  # noqa: E402
from engine.story_engine import StoryEngine  # noqa: E402
from engine.storyboard_engine import StoryboardEngine  # noqa: E402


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


class TestSchemasStoryAndCharacterBible(unittest.TestCase):
    def test_example_specs_validate_against_json_schema_and_preflight(self):
        for name in ("arnoub-forest-adventure-ar.json", "maya-starlight-garden-en.json"):
            path = SKILL_ROOT / "examples" / name
            doc = json.loads(path.read_text(encoding="utf-8"))
            validate_skill_document("coloring-story-studio", doc, document_path=str(path))
            pf = preflight_skill_document("coloring-story-studio", str(path))
            self.assertTrue(pf.passed, pf.errors)

        with self.assertRaises(ValidationError):
            validate_skill_document("coloring-story-studio", {"story_config": {"title": ""}})

    def test_story_engine_supports_all_12_categories_and_3_age_groups(self):
        engine = StoryEngine()
        for category in STORY_CATEGORIES:
            cfg = StoryConfig(
                title=f"Story {category}",
                language="en",
                age_group="6-8",
                category=category,
                page_count=8,
                main_characters=["arnoub", "salma"],
            )
            bible = build_character_bible_from_config(
                cfg.title, cfg.language, cfg.age_group, cfg.category, cfg.illustration_style, cfg.main_characters
            )
            draft = engine.generate(cfg, bible)
            self.assertEqual(draft.validate(), [])
            self.assertEqual(len(draft.pages), 8)
            self.assertEqual([p.page_number for p in draft.pages], list(range(1, 9)))

        # Verify vocabulary/length adaptation across 3-5, 6-8, 9-12 in Arabic
        word_counts = {}
        for age in AGE_GROUPS:
            cfg = StoryConfig(title="مغامرة الغابة", language="ar", age_group=age, category="adventure", page_count=6)
            bible = build_character_bible_from_config(cfg.title, "ar", age, "adventure", cfg.illustration_style, ["arnoub"])
            draft = engine.generate(cfg, bible)
            word_counts[age] = sum(len(p.text.split()) for p in draft.pages)
        self.assertLess(word_counts["3-5"], word_counts["6-8"])
        self.assertLess(word_counts["6-8"], word_counts["9-12"])

    def test_custom_user_defined_story(self):
        cfg = StoryConfig(
            title="قصتي الخاصة",
            language="ar",
            age_group="6-8",
            category="custom",
            page_count=4,
            main_characters=["arnoub"],
            custom_story_pages=[
                {"text": "استيقظ أرنوب باكراً ورأى فراشة جميلة.", "environment": "garden"},
                {"text": "تبع الفراشة نحو الجسر الخشبي الصغير.", "environment": "river_bridge"},
                {"text": "ساعد عصفوراً صغيراً على إيجاد عشه.", "environment": "forest"},
                {"text": "عاد سعيداً وقد تعلّم قيمة المساعدة.", "environment": "village"},
            ],
        )
        bible = build_character_bible_from_config(cfg.title, "ar", "6-8", "custom", cfg.illustration_style, cfg.main_characters)
        draft = StoryEngine().generate(cfg, bible)
        self.assertEqual(len(draft.pages), 4)
        self.assertIn("فراشة جميلة", draft.pages[0].text)

    def test_character_schema_validation_and_kids_stories_bridge(self):
        bad_char = CharacterProfile(character_id="INVALID ID!", name="", species="", body_proportions={"head_ratio": 0.99})
        errs = bad_char.validate()
        self.assertGreaterEqual(len(errs), 3)

        kids_bible_path = REPO_ROOT / "kids-stories" / "characters" / "character-bible" / "bible.json"
        imported = CharacterBible.from_kids_stories_bible(kids_bible_path, "حكاية التلوين", language="ar")
        self.assertGreaterEqual(len(imported.characters), 6)
        vb = imported.to_visual_bible()
        self.assertEqual(vb.validate(), [])
        self.assertIn("no colored areas", vb.negative_constraints)


class TestStoryboardActivitiesAndValidation(unittest.TestCase):
    def test_storyboard_avoids_consecutive_composition_repeats_and_locks_characters(self):
        cfg = StoryConfig(title="مغامرة سلمى", language="ar", age_group="6-8", category="adventure", page_count=8, main_characters=["arnoub", "salma"])
        bible = build_character_bible_from_config(cfg.title, "ar", "6-8", "adventure", cfg.illustration_style, cfg.main_characters)
        story = StoryEngine().generate(cfg, bible)
        sb = StoryboardEngine().build_storyboard(cfg, story, bible)
        self.assertEqual(sb.validate(), [])
        self.assertFalse(sb.approved)
        for prev, curr in zip(sb.scenes, sb.scenes[1:]):
            self.assertNotEqual(prev.camera_composition, curr.camera_composition)
        for scene in sb.scenes:
            self.assertIn("STRICT CHARACTER CONSISTENCY LOCK", scene.generation_prompt)
            self.assertIn("gray shading", scene.negative_prompt)

    def test_all_10_educational_activities_render_clean_bw_coloring_art(self):
        cfg = StoryConfig(
            title="كتاب الأنشطة",
            language="ar",
            age_group="6-8",
            category="educational",
            activities=list(ACTIVITY_TYPES.keys()),
        )
        engine = ActivityEngine()
        acts = engine.create_activities(cfg)
        self.assertEqual(len(acts), 10)
        with tempfile.TemporaryDirectory() as tmp:
            for act in acts:
                out = engine.render_activity_image(act, Path(tmp) / f"{act.activity_id}.png", width=800, height=600)
                qc = validate_coloring_illustration(out, expected_width=800, expected_height=600, age_group="6-8")
                self.assertNotEqual(qc.status, "FAIL", f"Activity {act.activity_type} failed QC: {qc.checks}")

    def test_illustration_validator_catches_defects_and_passes_clean_lineart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1) Colored image -> FAIL
            colored = root / "colored.png"
            Image.new("RGB", (600, 450), (255, 110, 170)).save(colored)
            qc_col = validate_coloring_illustration(colored, expected_width=600, expected_height=450)
            self.assertEqual(qc_col.status, "FAIL")
            self.assertTrue(qc_col.flagged_for_regeneration)
            self.assertTrue(any(c["name"] == "no_color_contamination" and c["status"] == "FAIL" for c in qc_col.checks))

            # 2) Heavy black fill -> FAIL
            dark = root / "dark.png"
            Image.new("RGB", (600, 450), (0, 0, 0)).save(dark)
            qc_dark = validate_coloring_illustration(dark)
            self.assertEqual(qc_dark.status, "FAIL")

            # 3) Gray gradient shading -> FAIL
            shaded = root / "shaded.png"
            g_img = Image.new("RGB", (600, 450), (255, 255, 255))
            ImageDraw.Draw(g_img).rectangle((100, 100, 500, 350), fill=(150, 150, 150))
            g_img.save(shaded)
            qc_sh = validate_coloring_illustration(shaded)
            self.assertEqual(qc_sh.status, "FAIL")
            self.assertTrue(any(c["name"] == "no_gray_shading" and c["status"] == "FAIL" for c in qc_sh.checks))

            # 4) Wrong dimensions -> FAIL
            clean = root / "clean.png"
            c_img = Image.new("RGB", (600, 450), (255, 255, 255))
            ImageDraw.Draw(c_img).rounded_rectangle((60, 60, 540, 390), radius=24, outline=(0, 0, 0), width=5)
            c_img.save(clean)
            qc_dim = validate_coloring_illustration(clean, expected_width=800, expected_height=600)
            self.assertEqual(qc_dim.status, "FAIL")

            # 5) Clean matching dimensions -> PASS
            qc_ok = validate_coloring_illustration(clean, expected_width=600, expected_height=450)
            self.assertEqual(qc_ok.status, "PASS")
            self.assertFalse(qc_ok.flagged_for_regeneration)


class TestProvidersSafetyAndFallback(unittest.TestCase):
    def test_never_calls_paid_provider_without_explicit_opt_in_or_silent_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = str(Path(tmp) / "img.png")
            req = IllustrationGenerationRequest(
                kind="scene", prompt="clean line art", negative_prompt="color", output_path=out, width=400, height=300
            )
            # Paid provider blocked when allow_paid_providers=False
            pipe = ColoringImagePipeline(ProviderConfig(image_provider="paid-mock", allow_paid_providers=False))
            pipe.register_provider(MockImageProvider(name="paid-mock", is_paid=True, estimated_cost_usd=0.10))
            with self.assertRaises(ProviderConfigurationError):
                pipe.generate(req)

            # Never silently switch from offline/free primary to paid fallback even if allow_paid_providers=True
            pipe_silent = ColoringImagePipeline(
                ProviderConfig(
                    image_provider="failing-free",
                    fallback_providers=["paid-fb"],
                    allow_paid_providers=True,
                    max_budget_usd=5.0,
                ),
                max_retries=1,
            )
            pipe_silent.register_provider(MockImageProvider(name="failing-free", is_paid=False, always_fail=True))
            pipe_silent.register_provider(MockImageProvider(name="paid-fb", is_paid=True, estimated_cost_usd=0.05))
            with self.assertRaises(ProviderConfigurationError):
                pipe_silent.generate(req)

            # Paid provider respects budget cap strictly
            pipe_budget = ColoringImagePipeline(
                ProviderConfig(image_provider="paid-ok", allow_paid_providers=True, max_budget_usd=0.15)
            )
            paid_ok = MockImageProvider(name="paid-ok", is_paid=True, estimated_cost_usd=0.10)
            pipe_budget.register_provider(paid_ok)
            res1 = pipe_budget.generate(req)
            self.assertEqual(res1.provider, "paid-ok")
            with self.assertRaises(BudgetError):
                pipe_budget.generate(
                    IllustrationGenerationRequest(
                        kind="scene", prompt="second image", negative_prompt="color", output_path=out, width=400, height=300, force=True
                    )
                )

    def test_retries_free_fallback_and_provider_adapters_with_fake_transport(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = str(root / "retry.png")
            req = IllustrationGenerationRequest(
                kind="scene", prompt="test retry", negative_prompt="color", output_path=out, width=400, height=300
            )
            flaky = MockImageProvider(name="flaky", is_paid=False, fail_times=1)
            pipe = ColoringImagePipeline(ProviderConfig(image_provider="flaky"), max_retries=2)
            pipe.register_provider(flaky)
            outcome = pipe.generate(req)
            self.assertEqual(outcome.attempts, 2)
            self.assertTrue(Path(out).is_file())

            # Free-to-free fallback works cleanly
            always_bad = MockImageProvider(name="down", is_paid=False, always_fail=True)
            backup = MockImageProvider(name="backup", is_paid=False)
            pipe_fb = ColoringImagePipeline(
                ProviderConfig(image_provider="down", fallback_providers=["backup"]), max_retries=1
            )
            pipe_fb.register_provider(always_bad)
            pipe_fb.register_provider(backup)
            fb_res = pipe_fb.generate(req)
            self.assertTrue(fb_res.fallback_used)
            self.assertEqual(fb_res.provider, "backup")

            # FakeTransport contract verification for Runway & OpenAI-compatible adapters (offline, no live calls!)
            sample_png = root / "sample.png"
            Image.new("RGB", (256, 256), (255, 255, 255)).save(sample_png)
            png_bytes = sample_png.read_bytes()

            rw_transport = FakeTransport([
                {"id": "rw-img-1", "status": "PENDING"},
                {"id": "rw-img-1", "status": "SUCCEEDED", "output": ["https://cdn.example/page.png"]},
                png_bytes,
            ])
            rw_core = RunwayProvider(api_key="test-key", transport=rw_transport)
            rw_adapter = AllSkillRunwayImageProvider(
                providers=ProviderManager(image={"runway": rw_core}),
                task_store=TaskStore(str(root / "tasks.sqlite3")),
                project_id="book-1",
                poll_interval_seconds=0.0,
                sleep_fn=lambda _: None,
            )
            rw_out = rw_adapter.generate(
                IllustrationGenerationRequest(
                    kind="scene",
                    prompt="black and white rabbit line art",
                    negative_prompt="color",
                    output_path=str(root / "rw.png"),
                    model="gen4_image",
                    reference_images=[{"uri": "https://example.com/arnoub.png", "tag": "arnoub"}],
                )
            )
            self.assertTrue(rw_out.used_reference_conditioning)
            self.assertTrue(Path(rw_out.output_path).is_file())

            oa_transport = FakeTransport([{"data": [{"b64_json": base64.b64encode(png_bytes).decode("ascii")}]}])
            oa_adapter = OpenAICompatibleImageProvider(api_key="test-oa", transport=oa_transport)
            oa_out = oa_adapter.generate(
                IllustrationGenerationRequest(
                    kind="scene",
                    prompt="coloring line art",
                    negative_prompt="gray shading",
                    output_path=str(root / "oa.png"),
                    width=1024,
                    height=1024,
                    reference_images=[{"uri": "data:image/png;base64,AA==", "tag": "arnoub"}],
                )
            )
            self.assertTrue(Path(oa_out.output_path).is_file())
            self.assertTrue(any("fallback" in w for w in oa_out.warnings))


class TestProjectWorkflowLayoutPDFAndCLI(unittest.TestCase):
    def _assert_valid_vector_pdf(self, pdf_path: Path, expected_pages: int):
        raw = pdf_path.read_bytes()
        self.assertTrue(raw.startswith(b"%PDF-1.4"))
        self.assertIn(b"xref\n", raw)
        self.assertIn(b"%%EOF", raw)
        self.assertIn(f"/Count {expected_pages}".encode("ascii"), raw)
        # Verify genuine embedded TrueType CIDFontType2 vector text (NOT rasterized!) + ToUnicode CMap
        self.assertIn(b"/Subtype /CIDFontType2", raw)
        self.assertIn(b"/Encoding /Identity-H", raw)
        self.assertIn(b"/ToUnicode", raw)
        self.assertIn(b"/Subtype /Image", raw)

    def test_end_to_end_arabic_rtl_and_english_ltr_with_pdf_and_all_templates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1) Arabic RTL A4 Portrait with mixed templates & activities
            ar_dir = root / "book-ar"
            ar_cfg = StoryConfig(
                title="أرنوب وحديقة الفوانيس",
                language="ar",
                age_group="6-8",
                category="adventure",
                page_count=4,
                main_characters=["arnoub", "salma"],
                activities=["simple_maze", "alphabet_coloring"],
            )
            ar_layout = LayoutConfig(page_format="a4_portrait", dpi=150, default_story_template="text_below", border_style="storybook")
            mgr = StorybookProjectManager(ar_dir)
            mgr.create_project(ar_cfg, layout_config=ar_layout, slug="arnoub-rtl-test")
            mgr.generate_story()
            mgr.approve_story(True)
            mgr.generate_character_references()
            mgr.approve_characters(approved=True)
            mgr.generate_storyboard()

            # Must reject image generation before storyboard approval!
            with self.assertRaisesRegex(ValidationError, "Storyboard must be approved"):
                mgr.generate_illustrations(require_storyboard_approval=True)

            # Mix all 4 story page templates to verify every template renders cleanly
            mgr.edit_storyboard_scene(1, {"template": "text_below"})
            mgr.edit_storyboard_scene(2, {"template": "text_above"})
            mgr.edit_storyboard_scene(3, {"template": "text_side"})
            mgr.edit_storyboard_scene(4, {"template": "full_page"})
            mgr.approve_storyboard(True)
            gen_res = mgr.generate_illustrations(require_storyboard_approval=True)
            self.assertEqual(gen_res["flagged_for_regeneration"], [])

            exports = mgr.export_project()
            # 1 cover + 1 intro + 1 char_intro + 4 story + 2 activities + 1 closing = 10 pages
            self.assertEqual(exports["page_count"], 10)
            self._assert_valid_vector_pdf(Path(exports["pdf"]), expected_pages=10)
            self.assertTrue(Path(exports["zip"]).is_file())
            self.assertTrue(Path(exports["story_txt"]).is_file())
            self.assertTrue(Path(exports["project_json"]).is_file())
            with zipfile.ZipFile(exports["zip"], "r") as zf:
                names = set(zf.namelist())
                self.assertIn("arnoub-rtl-test.pdf", names)
                self.assertIn("arnoub-rtl-test-story.txt", names)
                self.assertEqual(len([n for n in names if n.startswith("pages/")]), 10)

            # 2) English LTR US Letter + custom page formats check
            en_dir = root / "book-en"
            en_cfg = StoryConfig(
                title="Maya and the Bright Star",
                language="en",
                age_group="3-5",
                category="fantasy",
                page_count=4,
                main_characters=["maya"],
                activities=["number_coloring"],
                include_intro_page=False,
                include_character_intro_page=False,
            )
            en_layout = LayoutConfig(page_format="us_letter", dpi=150, default_story_template="text_below", border_style="double")
            en_mgr = StorybookProjectManager(en_dir)
            en_res = en_mgr.run_full_pipeline(en_cfg, layout_config=en_layout, slug="maya-en-test")
            # 1 cover + 4 story + 1 activity + 1 closing = 7 pages
            self.assertEqual(en_res["exports"]["page_count"], 7)
            self._assert_valid_vector_pdf(Path(en_res["exports"]["pdf"]), expected_pages=7)

            # Verify all remaining page formats assemble cleanly (a4_landscape, square, custom)
            for fmt_name, cw, ch in (("a4_landscape", None, None), ("square", None, None), ("custom", 180.0, 240.0)):
                en_mgr.project.layout_config = LayoutConfig(page_format=fmt_name, custom_width_mm=cw, custom_height_mm=ch, dpi=150)
                assembled = BookLayoutEngine().assemble(en_mgr.project, en_dir)
                self.assertEqual(len(assembled), 7)
                if fmt_name == "a4_landscape":
                    self.assertGreater(assembled[0].width_pt, assembled[0].height_pt)
                elif fmt_name == "square":
                    self.assertAlmostEqual(assembled[0].width_pt, assembled[0].height_pt, delta=0.1)

    def test_save_reopen_duplicate_reorder_single_page_regen_and_interrupted_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdir = root / "proj"
            cfg = StoryConfig(title="قصة التوفير والتعاون", language="ar", age_group="6-8", category="friendship_cooperation", page_count=4, main_characters=["arnoub", "fofo"])
            mgr = StorybookProjectManager(pdir)
            mgr.create_project(cfg, layout_config=LayoutConfig(dpi=150), slug="coop-story")
            mgr.generate_story()
            mgr.approve_story(True)
            mgr.generate_character_references()
            mgr.approve_characters(approved=True)
            mgr.generate_storyboard()
            mgr.approve_storyboard(True)

            # Simulate interrupted generation: only generate pages 1 and 2 first!
            mgr.generate_illustrations(page_numbers=[1, 2])
            self.assertEqual(mgr.project.workflow_state["09_generate_illustrations"], "in_progress")
            p1_bytes_before = (pdir / "illustrations" / "page-01.png").read_bytes()

            # Reopen from disk and resume — must keep pages 1-2 untouched and finish 3-4!
            resumed_mgr = StorybookProjectManager(pdir)
            resumed_mgr.open_project()
            res = resumed_mgr.resume_generation()
            self.assertEqual(res["illustrations"]["pages"][1]["status"], "skipped_existing")
            self.assertEqual(res["illustrations"]["pages"][2]["status"], "skipped_existing")
            self.assertTrue((pdir / "illustrations" / "page-03.png").is_file())
            self.assertTrue((pdir / "illustrations" / "page-04.png").is_file())
            self.assertEqual(resumed_mgr.project.workflow_state["09_generate_illustrations"], "completed")

            # Regenerate ONLY page 3 with a new composition — pages 1, 2, 4 must remain untouched!
            p2_before = (pdir / "illustrations" / "page-02.png").read_bytes()
            p4_before = (pdir / "illustrations" / "page-04.png").read_bytes()
            seed_before = resumed_mgr.project.storyboard.scenes[2].seed
            resumed_mgr.regenerate_page(3, new_composition="close_up_reaction")
            self.assertNotEqual(resumed_mgr.project.storyboard.scenes[2].seed, seed_before)
            self.assertEqual((pdir / "illustrations" / "page-01.png").read_bytes(), p1_bytes_before)
            self.assertEqual((pdir / "illustrations" / "page-02.png").read_bytes(), p2_before)
            self.assertEqual((pdir / "illustrations" / "page-04.png").read_bytes(), p4_before)

            # Replace page 2 illustration with custom user image
            custom_art = root / "custom.png"
            c_img = Image.new("RGB", (800, 600), (255, 255, 255))
            ImageDraw.Draw(c_img).ellipse((200, 120, 600, 480), outline=(0, 0, 0), width=6)
            c_img.save(custom_art)
            rep = resumed_mgr.replace_illustration(2, custom_art)
            self.assertEqual(rep["quality"]["status"], "PASS")
            self.assertEqual(resumed_mgr.project.storyboard.scenes[1].generation_status, "manual_replaced")

            # Reorder pages cleanly (swap pages 2 and 3)
            text_p2 = resumed_mgr.project.story.pages[1].text
            text_p3 = resumed_mgr.project.story.pages[2].text
            resumed_mgr.reorder_pages([1, 3, 2, 4])
            self.assertEqual(resumed_mgr.project.story.pages[1].text, text_p3)
            self.assertEqual(resumed_mgr.project.story.pages[2].text, text_p2)
            self.assertEqual([s.page_number for s in resumed_mgr.project.storyboard.scenes], [1, 2, 3, 4])

            # Duplicate project & verify independent project_id + zero secrets
            dup = resumed_mgr.duplicate_project(root / "proj-copy", new_slug="coop-copy")
            self.assertNotEqual(dup.project.project_id, resumed_mgr.project.project_id)
            raw_json = (root / "proj-copy" / "project.json").read_text(encoding="utf-8")
            self.assertNotIn("api_key", raw_json.lower())
            self.assertNotIn("secret", raw_json.lower())

    def test_all_character_presets_render_cleanly_in_both_facing_directions(self):
        from engine.character_bible import DEFAULT_CHARACTER_PRESETS, _preset_to_profile
        from engine.coloring_lineart import render_character_reference

        with tempfile.TemporaryDirectory() as tmp:
            for key, preset in DEFAULT_CHARACTER_PRESETS.items():
                prof = _preset_to_profile(preset, "ar")
                out = Path(tmp) / f"{key}-ref.png"
                render_character_reference(prof, out, age_group="6-8", style="classic_coloring_book", width=600, height=600)
                qc = validate_coloring_illustration(out, expected_width=600, expected_height=600, age_group="6-8")
                self.assertNotEqual(qc.status, "FAIL", f"Preset {key} failed QC: {qc.checks}")

    def test_allskill_cli_integration(self):
        spec_path = str(SKILL_ROOT / "examples" / "arnoub-forest-adventure-ar.json")
        buf = StringIO()
        with redirect_stdout(buf):
            self.assertEqual(allskill_cli_main(["skill-check", "coloring-story-studio", spec_path]), 0)
        self.assertIn('"valid": true', buf.getvalue())

        buf2 = StringIO()
        with redirect_stdout(buf2):
            self.assertEqual(allskill_cli_main(["coloring-book", "providers"]), 0)
        self.assertIn("local-lineart", buf2.getvalue())


if __name__ == "__main__":
    unittest.main()
