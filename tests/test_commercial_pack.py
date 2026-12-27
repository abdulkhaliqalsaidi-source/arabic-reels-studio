"""Tests for commercial White-Label bundle builder and brand setup CLI."""

from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.build_release_bundle import FORBIDDEN_LEAK_TOKENS, build_bundle
from setup_brand import BRAND_FILES, KIDS_SETTINGS_FILE, apply_brand

REPO_ROOT = Path(__file__).resolve().parents[1]


class CommercialPackTests(unittest.TestCase):
    def test_setup_brand_updates_all_brand_configs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in (*BRAND_FILES, KIDS_SETTINGS_FILE):
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_text((REPO_ROOT / rel).read_text(encoding="utf-8"), encoding="utf-8")

            updated = apply_brand(
                root,
                brand_name="متجر النور",
                handle="@noor_store",
                contact="0500000000",
                designer="تصميم: متجر النور",
                channel_name="عالم النور للأطفال",
                font="tajawal",
                accent="emerald",
            )
            self.assertEqual(len(updated), 7)
            ad_brand = json.loads((root / "ad-studio/brand.json").read_text(encoding="utf-8"))
            self.assertEqual(ad_brand["brand_name"], "متجر النور")
            self.assertEqual(ad_brand["handle"], "@noor_store")
            self.assertEqual(ad_brand["contact"], "0500000000")
            self.assertEqual(ad_brand["font"], "tajawal")
            self.assertEqual(ad_brand["accent"], "emerald")
            kids_cfg = json.loads((root / KIDS_SETTINGS_FILE).read_text(encoding="utf-8"))
            self.assertEqual(kids_cfg["channel"]["name_ar"], "عالم النور للأطفال")
            self.assertEqual(kids_cfg["channel"]["handle"], "@noor_store")

    def test_release_bundle_is_clean_white_label_and_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = build_bundle(REPO_ROOT, Path(tmp), version="test")
            zip_path = Path(str(res["zip_path"]))
            self.assertTrue(zip_path.is_file())
            self.assertTrue(res["white_label_verified"])
            with zipfile.ZipFile(zip_path, "r") as zf:
                names = set(zf.namelist())
                prefix = "arabic-reels-studio-bundle-vtest/"
                for req in (
                    "START_HERE_AR.md",
                    "EULA_AR.md",
                    "THIRD_PARTY_NOTICES.md",
                    "setup_brand.py",
                    "install.ps1",
                    "install.sh",
                    "RELEASE_MANIFEST.json",
                ):
                    self.assertIn(prefix + req, names)
                # Ensure no git/venv/out/client assets leaked in
                for n in names:
                    self.assertFalse(n.startswith(prefix + ".git/"), n)
                    self.assertFalse(n.startswith(prefix + ".venv/"), n)
                    self.assertFalse(n.startswith(prefix + "out/"), n)
                    self.assertNotIn("al-aulaqi", n.lower())
                    self.assertNotIn("usth-emergency", n.lower())
                    self.assertNotIn("aulaqi-logo", n.lower())
                # Verify brand.json inside bundle is neutral White-Label
                ad_brand = json.loads(zf.read(prefix + "ad-studio/brand.json").decode("utf-8"))
                self.assertEqual(ad_brand["handle"], "@yourbrand")
                # Double-check posts.json is valid JSON without client entries
                posts = json.loads(zf.read(prefix + "studio/posts.json").decode("utf-8"))
                self.assertNotIn("ad-studio/al-aulaqi-lab-ad-ar", posts)
                self.assertNotIn("ad-studio/usth-emergency-ad-ar", posts)
                for tok in FORBIDDEN_LEAK_TOKENS:
                    self.assertNotIn(tok.lower(), json.dumps(posts, ensure_ascii=False).lower())


if __name__ == "__main__":
    unittest.main()
