"""Tests for Phase 1 Week-1 foundation hygiene, central fonts, and packaging."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from PIL import ImageFont

from allskill_core.errors import ValidationError
from allskill_core.fonts import (
    CENTRAL_FONTS_DIR,
    default_arabic_font_path,
    default_latin_font_path,
    list_available_fonts,
    load_truetype_font,
    resolve_font_path,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


class FoundationHygieneTests(unittest.TestCase):
    def test_central_fonts_library_and_licenses_exist(self):
        self.assertTrue(CENTRAL_FONTS_DIR.is_dir())
        fonts = {p.name for p in list_available_fonts()}
        self.assertIn("Cairo-Black.ttf", fonts)
        self.assertIn("Tajawal-Black.ttf", fonts)
        self.assertIn("Inter-Black.otf", fonts)
        self.assertIn("Inter-Bold.otf", fonts)
        self.assertTrue((CENTRAL_FONTS_DIR / "OFL.txt").is_file())
        self.assertTrue((CENTRAL_FONTS_DIR / "DejaVu-LICENSE.txt").is_file())

    def test_default_fonts_resolve_from_central_library(self):
        ar_path = default_arabic_font_path()
        lat_path = default_latin_font_path()
        lat_bold = default_latin_font_path(bold_only=True)
        self.assertEqual(ar_path.parent, CENTRAL_FONTS_DIR)
        self.assertEqual(lat_path.parent, CENTRAL_FONTS_DIR)
        self.assertEqual(lat_bold.parent, CENTRAL_FONTS_DIR)
        font = load_truetype_font(ar_path, 20)
        self.assertIsInstance(font, ImageFont.FreeTypeFont)
        if hasattr(ImageFont, "Layout"):
            self.assertEqual(font.layout_engine, ImageFont.Layout.BASIC)

    def test_missing_font_raises_validation_error(self):
        with self.assertRaises(ValidationError):
            resolve_font_path("does-not-exist-font.ttf")

    def test_quality_py_not_coupled_to_ad_studio_fonts(self):
        src = (REPO_ROOT / "allskill_core" / "quality.py").read_text(encoding="utf-8")
        self.assertNotIn("ad-studio", src)
        self.assertIn("load_truetype_font", src)

    def test_stale_nested_kids_stories_folder_removed(self):
        stale = REPO_ROOT / "kids-stories" / "storytelling" / "storytelling"
        self.assertFalse(stale.exists(), "Stale duplicate kids-stories/storytelling/storytelling should not exist")
        real_db = REPO_ROOT / "kids-stories" / "storytelling" / "series-manager" / "series_db.json"
        self.assertTrue(real_db.is_file())
        data = json.loads(real_db.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(data.get("episodes", [])), 1)

    def test_packaging_studio_deps_and_ci_present(self):
        pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        req_studio = (REPO_ROOT / "requirements-studio.txt").read_text(encoding="utf-8")
        ci_yml = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        for pkg in ("fastapi", "uvicorn", "pydantic"):
            self.assertIn(pkg, pyproject)
            self.assertIn(pkg, req_studio)
        self.assertIn("unittest discover -s tests", ci_yml)
        self.assertIn("parking-tutorial-video-skill/tests", ci_yml)
        self.assertIn("2d-animated-ad-creator-skill/tests", ci_yml)


if __name__ == "__main__":
    unittest.main()
