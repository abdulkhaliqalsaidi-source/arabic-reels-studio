#!/usr/bin/env python3
"""Configure buyer brand identity across all 7 skills in one command.

Usage:
  python setup_brand.py --name "متجرك" --handle "@yourbrand" --contact "05XXXXXXXX"
  python setup_brand.py --reset-demo
  python setup_brand.py   # interactive Arabic prompts
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent

BRAND_FILES = (
    "ad-studio/brand.json",
    "mapdocs/brand.json",
    "mony/brand.json",
    "stickman/brand.json",
    "parking-tutorial-video-skill/brand.json",
    "2d-animated-ad-creator-skill/brand.json",
)
KIDS_SETTINGS_FILE = "kids-stories/config/settings.json"


def _read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: Dict[str, Any]) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def apply_brand(
    root: Path,
    *,
    brand_name: str,
    handle: str,
    contact: str,
    designer: str,
    channel_name: str,
    font: str = "cairo",
    accent: str | None = None,
) -> List[str]:
    updated: List[str] = []
    for rel in BRAND_FILES:
        p = root / rel
        if not p.is_file():
            continue
        data = _read_json(p)
        data["handle"] = handle
        if font:
            data["font"] = font
        if "brand_name" in data:
            data["brand_name"] = brand_name
        if "contact" in data:
            data["contact"] = contact
        if "designer" in data:
            data["designer"] = designer
        if accent and "accent" in data:
            data["accent"] = accent
        _write_json(p, data)
        updated.append(rel)

    kids_p = root / KIDS_SETTINGS_FILE
    if kids_p.is_file():
        ks = _read_json(kids_p)
        ch = ks.setdefault("channel", {})
        ch["name_ar"] = channel_name
        ch["handle"] = handle
        ch["designer"] = designer
        _write_json(kids_p, ks)
        updated.append(KIDS_SETTINGS_FILE)

    return updated


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply your brand identity across all Arabic Reels Studio skills.")
    parser.add_argument("--root", default=str(ROOT_DIR), help="workspace root directory")
    parser.add_argument("--name", help="brand display name (Arabic or English)")
    parser.add_argument("--handle", help="social media handle/watermark (e.g. @yourbrand)")
    parser.add_argument("--contact", help="phone/WhatsApp/email for ad footers")
    parser.add_argument("--designer", help="footer designer signature text")
    parser.add_argument("--channel-name", help="Arabic channel name for kids-stories")
    parser.add_argument("--font", default="cairo", choices=("cairo", "tajawal"), help="default Arabic font family")
    parser.add_argument("--accent", help="optional accent color name or hex (e.g. gold, #f4c430)")
    parser.add_argument("--reset-demo", action="store_true", help="reset all brand files to neutral White-Label defaults")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    if args.reset_demo:
        brand_name = "اسم علامتك"
        handle = "@yourbrand"
        contact = "05XXXXXXXX"
        designer = "تصميم: اسم علامتك"
        channel_name = "قناة حكايات الأطفال"
    else:
        brand_name = args.name or input("اسم العلامة التجارية [اسم علامتك]: ").strip() or "اسم علامتك"
        handle = args.handle or input("حساب السوشيال / العلامة المائية [@yourbrand]: ").strip() or "@yourbrand"
        contact = args.contact or input("رقم التواصل أو واتساب [05XXXXXXXX]: ").strip() or "05XXXXXXXX"
        designer = args.designer or f"تصميم: {brand_name}"
        channel_name = args.channel_name or f"عالم {brand_name} للأطفال"

    updated = apply_brand(
        root,
        brand_name=brand_name,
        handle=handle,
        contact=contact,
        designer=designer,
        channel_name=channel_name,
        font=args.font,
        accent=args.accent,
    )
    print(f"Updated {len(updated)} brand configuration file(s):")
    for rel in updated:
        print(f"  - {rel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
