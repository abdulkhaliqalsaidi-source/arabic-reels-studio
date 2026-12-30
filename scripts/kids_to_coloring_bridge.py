#!/usr/bin/env python3
"""Bridge: convert any kids-stories video JSON into a printable coloring-story-studio book JSON.

Optionally invokes coloring-story-studio CLI (--build-pdf) to generate the print-ready PDF
right away, turning every Arabic kids reel into a dual Video + Printable Coloring Book product!
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

VALID_COLORING_PRESETS = ("arnoub", "salma", "karim", "mishmish", "boma", "jaddo")

BG_TO_LOCATION_AR = {
    "forest": "الغابة المضيئة الجميلة",
    "garden": "بستان الجزر والزهور",
    "meadow": "المروج الخضراء الواسعة",
    "beach": "الشاطئ الذهبي الهادئ",
    "sea": "شاطئ البحر الصافي",
    "home": "البيت الدافئ المريح",
    "village": "القرية الهادئة",
}


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_-]+", "-", (text or "kids-book").strip().lower()).strip("-")
    return s or "kids-coloring-book"


def _map_age_group(raw: str) -> str:
    r = (raw or "").strip()
    if r in ("3-5", "6-8", "9-11"):
        return r
    if "3" in r or "4" in r or "5" in r:
        return "3-5"
    if "9" in r or "10" in r or "11" in r:
        return "9-11"
    return "6-8"


def convert_kids_story_to_coloring_spec(kids_data: Dict[str, Any], page_count: int = 8) -> Dict[str, Any]:
    """Build a schema-valid coloring-storybook v1.0 spec from a kids-stories JSON dict."""
    story_id = str(kids_data.get("id") or "kids-story")
    slug = _slugify(f"{story_id}-coloring")
    title = str(kids_data.get("title") or "حكاية الأطفال للتلوين").strip()
    moral = str(kids_data.get("moral") or "التعاون واللطف يصنعان السعادة").strip()
    age_group = _map_age_group(str(kids_data.get("age_group") or "6-8"))

    # Select valid main characters (up to 3) from cast_bible_ids or scene casts
    seen_chars: List[str] = []
    for cid in kids_data.get("cast_bible_ids") or []:
        c = str(cid).strip().lower()
        if c in VALID_COLORING_PRESETS and c not in seen_chars:
            seen_chars.append(c)
    for sc in kids_data.get("scenes") or []:
        for ch in sc.get("cast") or []:
            cid = str(ch.get("id") if isinstance(ch, dict) else ch).strip().lower()
            if cid in VALID_COLORING_PRESETS and cid not in seen_chars:
                seen_chars.append(cid)
    if not seen_chars:
        seen_chars = ["arnoub", "salma"]
    main_chars = seen_chars[:3]

    # Infer primary location & objective from scenes
    scenes = kids_data.get("scenes") or []
    bg = str(scenes[0].get("bg") or "forest").lower() if scenes else "forest"
    location = BG_TO_LOCATION_AR.get(bg, "الغابة المضيئة الجميلة")
    first_text = str(scenes[0].get("text") or "").strip() if scenes else ""
    objective = first_text if len(first_text) >= 12 else f"مغامرة ممتعة يتعلّم فيها الأصدقاء قيمة: {moral}"

    clamped_pages = max(4, min(24, int(page_count)))
    return {
        "schema_version": "1.0",
        "slug": slug,
        "story_config": {
            "title": title,
            "subtitle": f"كتاب قصة وتلوين مستوحى من حلقة «{title}»",
            "language": "ar",
            "age_group": age_group,
            "category": "friendship_cooperation",
            "page_count": clamped_pages,
            "main_characters": main_chars,
            "location": location,
            "main_objective": objective,
            "educational_message": f"تنمية الخيال والتفكير الإيجابي من خلال: {moral}",
            "moral_lesson": moral,
            "complexity": "simple" if age_group == "3-5" else "moderate",
            "writing_style": "warm_storybook",
            "narration_style": "third_person_warm",
            "illustration_style": "classic_coloring_book",
            "activities": ["simple_maze", "find_differences", "draw_your_ending"],
            "include_intro_page": True,
            "include_character_intro_page": True,
            "include_closing_page": True,
            "author": "استوديو قصص وتلوين الأطفال",
            "dedication": "إهداء إلى كل فنانٍ صغير يلوّن الحكاية بخياله.",
        },
        "layout_config": {
            "page_format": "a4_portrait",
            "dpi": 300,
            "default_story_template": "text_below",
            "font_family": "tajawal",
            "font_size_pt": 16,
            "text_alignment": "right",
            "illustration_position": "top",
            "margin_mm": 16,
            "border_style": "storybook",
            "page_background": "#FFFFFF",
            "show_page_numbers": True,
        },
        "provider_config": {
            "image_provider": "local-lineart",
            "image_model": "coloring-lineart-v1",
            "fallback_providers": [],
            "allow_paid_providers": False,
            "max_budget_usd": None,
            "story_provider": "offline",
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("kids_story_json", help="Path to a kids-stories JSON file")
    ap.add_argument("--out", help="Output path for the generated coloring-story-studio JSON spec")
    ap.add_argument("--pages", type=int, default=8, help="Number of story pages (4..24, default: 8)")
    ap.add_argument("--build-pdf", action="store_true", help="Also build the printable PDF immediately")
    ap.add_argument("--pdf-dir", help="Optional output directory for built coloring book PDF")
    args = ap.parse_args()

    src = Path(args.kids_story_json).resolve()
    if not src.is_file():
        raise SystemExit(f"Kids story JSON not found: {src}")
    kids_data = json.loads(src.read_text(encoding="utf-8"))
    spec = convert_kids_story_to_coloring_spec(kids_data, page_count=args.pages)

    # Validate against checked-in coloring-storybook schema when jsonschema is installed
    schema_p = ROOT / "schemas" / "coloring-storybook.schema.json"
    if schema_p.is_file():
        try:
            import jsonschema  # type: ignore[import-not-found]

            jsonschema.validate(instance=spec, schema=json.loads(schema_p.read_text(encoding="utf-8")))
        except ImportError:
            pass

    out_p = Path(args.out).resolve() if args.out else (ROOT / "coloring-story-studio" / "out" / f"{spec['slug']}.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"coloring spec -> {out_p} (title={spec['story_config']['title']!r}, chars={spec['story_config']['main_characters']})")

    if args.build_pdf:
        pdf_out = Path(args.pdf_dir).resolve() if args.pdf_dir else (out_p.parent / spec["slug"])
        cmd = [
            sys.executable,
            str(ROOT / "coloring-story-studio" / "engine" / "cli.py"),
            "build",
            str(out_p),
            "--out",
            str(pdf_out),
        ]
        subprocess.run(cmd, check=True)
        print(f"coloring book built -> {pdf_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
