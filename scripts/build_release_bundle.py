#!/usr/bin/env python3
"""Build a clean, White-Label, store-ready All-in-One commercial release ZIP.

Never modifies personal files in the working repository; all scrubbing happens
inside a temporary staging copy before creating dist/<name>.zip and verifying
zero personal/client data leaks.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from setup_brand import apply_brand  # noqa: E402

SKIP_DIR_NAMES = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "_render_tmp",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".voice-cache",
    ".text-cache",
    ".cache",
    ".allskill",
    "dist",
    "out",
    "output",
    "voice-samples",
    "voice-samples-ep3",
    "music-samples",
}

SKIP_FILE_SUFFIXES = {".pyc", ".pyo", ".mp4", ".mov", ".webm", ".wav", ".mp3", ".tmp", ".sqlite3"}

# Real client specs & assets excluded from the public White-Label commercial bundle.
EXCLUDED_REL_PATHS = {
    ".env",
    "STORE_PAGE_AR.md",
    "ad-studio/examples/al-aulaqi-lab-ad-ar.json",
    "ad-studio/examples/usth-emergency-ad-ar.json",
    "ad-studio/assets/aulaqi-favicon.png",
    "ad-studio/assets/aulaqi-logo.png",
    "ad-studio/assets/medical-lab-tubes.jpg",
    "ad-studio/assets/usth-emergency-split.jpg",
    "ad-studio/assets/usth-logo-clean.png",
    "ad-studio/assets/usth-tg-avatar.jpg",
    "ad-studio/assets/ust-logo.png",
}

# Strings that must NOT appear anywhere in text files inside the White-Label release.
FORBIDDEN_LEAK_TOKENS = (
    "Abdulkhaliq",
    "عبدالخالق",
    "771523243",
    "773339222",
    "01-211702",
    "aulaqilabs",
    "al-aulaqi",
    "usth-emergency",
    "usth_hospital",
)

TEXT_SUFFIXES = {".py", ".json", ".md", ".txt", ".ps1", ".sh", ".yml", ".yaml", ".toml", ".ts", ".tsx", ".html", ".css", ".js", ".svg"}


def _should_skip_rel(rel: Path) -> bool:
    if any(part in SKIP_DIR_NAMES for part in rel.parts):
        return True
    rel_posix = rel.as_posix()
    if rel_posix in EXCLUDED_REL_PATHS:
        return True
    if rel.name.startswith(".env") and rel.name != ".env.example":
        return True
    if rel.suffix.lower() in SKIP_FILE_SUFFIXES:
        return True
    return False


def _scrub_staged_copy(stage: Path) -> None:
    # 1) Apply neutral White-Label defaults to all 6 brand.json + kids-stories/config/settings.json
    apply_brand(
        stage,
        brand_name="اسم علامتك",
        handle="@yourbrand",
        contact="05XXXXXXXX",
        designer="تصميم: اسم علامتك",
        channel_name="قناة حكايات الأطفال",
        font="cairo",
    )

    # 2) Scrub hardcoded personal defaults & client labels across staged text files
    replacements: Tuple[Tuple[str, str], ...] = (
        ("تصميم: عبدالخالق علي الصايدي  •  771523243", "تصميم: اسم علامتك"),
        ("تصميم: عبدالخالق علي الصايدي • 771523243", "تصميم: اسم علامتك"),
        ("Abdulkhaliq Ali Al-Saidi", "@yourbrand"),
        ("عبدالخالق علي الصايدي", "اسم علامتك"),
        ("771523243", "05XXXXXXXX"),
    )
    for rel in (
        "ad-studio/reference/ad-format.md",
        "kids-stories/engine/remotion/src/active-story.json",
        "kids-stories/engine/renderer/render.py",
        "mony/examples/plant-vs-spend-ar.json",
        "mony/examples/rule-50-30-20-ar.json",
        "mony/examples/upgrades-vs-savings-ar.json",
        "mony/tests/test_engine.py",
    ):
        p = stage / rel
        if p.is_file():
            txt = p.read_text(encoding="utf-8")
            for old, new in replacements:
                txt = txt.replace(old, new)
            p.write_text(txt, encoding="utf-8")

    # 3) Remove client-specific entries from studio/posts.json
    posts_p = stage / "studio" / "posts.json"
    if posts_p.is_file():
        posts = json.loads(posts_p.read_text(encoding="utf-8"))
        for k in ("ad-studio/al-aulaqi-lab-ad-ar", "ad-studio/usth-emergency-ad-ar"):
            posts.pop(k, None)
        posts_p.write_text(json.dumps(posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 4) Remove client-specific entries from studio/server.py FALLBACK_TITLES & ad-studio/engine/render.py
    server_p = stage / "studio" / "server.py"
    if server_p.is_file():
        lines = server_p.read_text(encoding="utf-8").splitlines(keepends=True)
        filtered = [ln for ln in lines if "al-aulaqi-lab-ad-ar" not in ln and "usth-emergency-ad-ar" not in ln]
        server_p.write_text("".join(filtered), encoding="utf-8")

    # 5) Remove client-specific theme blocks ('aulaqi_lab', 'usth_hospital') inside staged ad-studio renderer
    ad_render_p = stage / "ad-studio" / "engine" / "render.py"
    if ad_render_p.is_file():
        src = ad_render_p.read_text(encoding="utf-8")
        for token, repl in (("usth_hospital", "brand_blue"), ("aulaqi_lab", "lab_blue")):
            src = src.replace(token, repl)
        ad_render_p.write_text(src, encoding="utf-8")

    # 6) Adjust expected example count in staged tests/test_core.py for the 2 excluded client specs (44 -> 42)
    test_core_p = stage / "tests" / "test_core.py"
    if test_core_p.is_file():
        tc = test_core_p.read_text(encoding="utf-8")
        tc = tc.replace("self.assertEqual(count, 44)", "self.assertEqual(count, 42)")
        test_core_p.write_text(tc, encoding="utf-8")


def _scan_leaks(stage: Path) -> List[str]:
    leaks: List[str] = []
    for p in stage.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(stage).as_posix()
        if rel in ("scripts/build_release_bundle.py", "tests/test_commercial_pack.py"):
            continue
        if p.suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for tok in FORBIDDEN_LEAK_TOKENS:
            if tok.lower() in text.lower():
                leaks.append(f"{rel}: contains forbidden token {tok!r}")
    return leaks


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def build_bundle(
    root: Path = ROOT_DIR,
    out_dir: Path | None = None,
    version: str = "1.1.0",
) -> Dict[str, object]:
    out_dir = Path(out_dir or (root / "dist")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    bundle_name = f"arabic-reels-studio-bundle-v{version}"
    zip_path = out_dir / f"{bundle_name}.zip"
    manifest_path = out_dir / f"{bundle_name}-manifest.json"

    with tempfile.TemporaryDirectory(prefix="ars-release-") as tmp:
        stage = Path(tmp) / bundle_name
        stage.mkdir(parents=True, exist_ok=True)
        copied = 0
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIR_NAMES)
            base_p = Path(dirpath)
            for fname in sorted(filenames):
                src = base_p / fname
                rel = src.relative_to(root)
                if _should_skip_rel(rel):
                    continue
                dst = stage / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                copied += 1

        _scrub_staged_copy(stage)

        leaks = _scan_leaks(stage)
        if leaks:
            raise RuntimeError("Release bundle leak check FAILED:\n  - " + "\n  - ".join(leaks))

        # Check required buyer docs & v1.1 assets are present
        required = (
            "START_HERE_AR.md",
            "EULA_AR.md",
            "THIRD_PARTY_NOTICES.md",
            "setup_brand.py",
            "install.ps1",
            "install.sh",
            "requirements-studio.txt",
            "pronunciation_ar.json",
            "motion-engine/package.json",
            "motion-engine/render.mjs",
            "motion-engine/server.mjs",
            "mapdocs/data/cities_ar.json",
            "scripts/sync_motion_assets.py",
            "scripts/doctor.py",
            "scripts/validate_specs.py",
            "scripts/batch_render.py",
            "scripts/idea_to_video.py",
            "scripts/multi_aspect_export.py",
            "scripts/kids_to_coloring_bridge.py",
        )
        missing = [r for r in required if not (stage / r).is_file()]
        if missing:
            raise RuntimeError(f"Missing required commercial release file(s): {', '.join(missing)}")

        # Write manifest inside the staged bundle AND next to the zip
        manifest_data: Dict[str, object] = {
            "bundle": bundle_name,
            "version": version,
            "built_at": datetime.now(timezone.utc).isoformat(),
            "file_count": copied,
            "skills": [
                "ad-studio",
                "mapdocs",
                "mony",
                "stickman",
                "kids-stories",
                "parking-tutorial-video-skill",
                "2d-animated-ad-creator-skill",
            ],
            "engines": {
                "pillow": "built-in Python/Pillow default renderer",
                "motion": "optional Revideo 0.11.0 MIT motion-graphics engine (motion-engine/, run `npm install` + `scripts/sync_motion_assets.py`)",
            },
            "tts_pipeline": {
                "module": "allskill_core/arabic_tts.py",
                "dictionary": "pronunciation_ar.json",
                "opt_in_auto_diacritize": "--auto-diacritize (requires OPENROUTER_API_KEY)",
            },
            "white_label_verified": True,
            "seller_warnings": [
                "Review mony/SKILL.md third-party credit (warmupacc.com) before commercial distribution.",
                "Fill in seller name/support email inside EULA_AR.md before publishing.",
                "edge-tts free voices remain flagged commercial_allowed=False; advise buyers to use ElevenLabs or recordings for commercial ads.",
                "Optional motion-engine ships source-only (without node_modules); buyers run `cd motion-engine && npm install` with system Chrome/Edge.",
            ],
        }
        (stage / "RELEASE_MANIFEST.json").write_text(
            json.dumps(manifest_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

        if zip_path.exists():
            zip_path.unlink()
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for item in sorted(stage.rglob("*")):
                if item.is_file():
                    zf.write(item, arcname=f"{bundle_name}/{item.relative_to(stage).as_posix()}")

    manifest_data["zip_path"] = str(zip_path)
    manifest_data["zip_size_mb"] = round(zip_path.stat().st_size / (1024 * 1024), 2)
    manifest_data["zip_sha256"] = _sha256_file(zip_path)
    manifest_path.write_text(json.dumps(manifest_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest_data


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a White-Label store-ready commercial release ZIP.")
    parser.add_argument("--version", default="1.1.0")
    parser.add_argument("--out-dir", default=str(ROOT_DIR / "dist"))
    args = parser.parse_args()
    result = build_bundle(ROOT_DIR, Path(args.out_dir), args.version)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("\n[WARNING] Pre-sale checklist:")
    for w in result["seller_warnings"]:  # type: ignore[index]
        print(f"  ! {w}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
