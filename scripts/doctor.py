#!/usr/bin/env python3
"""Production readiness diagnostics CLI for Arabic Reels Studio.

Read-only inspection: never writes project files, never prints secret API key values.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]


def _check_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _find_browser() -> str | None:
    candidates = [
        os.environ.get("CHROME_PATH"),
        os.environ.get("PUPPETEER_EXECUTABLE_PATH"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ]
    for c in candidates:
        if c and Path(c).is_file():
            return c
    return None


def collect_diagnostics() -> Dict[str, Any]:
    required_fonts = (
        "Cairo-Black.ttf",
        "Cairo-Variable.ttf",
        "Tajawal-Regular.ttf",
        "Tajawal-Medium.ttf",
        "Tajawal-Bold.ttf",
        "Tajawal-Black.ttf",
        "Inter-Black.otf",
        "Inter-Bold.otf",
    )
    fonts_dir = ROOT / "assets" / "fonts"
    missing_fonts = [f for f in required_fonts if not (fonts_dir / f).is_file()]

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg and _check_module("imageio_ffmpeg"):
        try:
            import imageio_ffmpeg

            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            ffmpeg = None

    motion_dir = ROOT / "motion-engine"
    browser = _find_browser()
    motion_ready = (
        bool(shutil.which("node"))
        and (motion_dir / "render.mjs").is_file()
        and (motion_dir / "node_modules").is_dir()
        and bool(browser)
    )

    pron_path = ROOT / "pronunciation_ar.json"
    pron_count = 0
    pron_valid = False
    if pron_path.is_file():
        try:
            data = json.loads(pron_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                pron_count = len([k for k in data if not str(k).startswith("_")])
                pron_valid = True
        except Exception:
            pron_valid = False

    sat_path = ROOT / "mapdocs" / "data" / "world_satellite.jpg"
    geo_path = ROOT / "mapdocs" / "data" / "world.geojson"

    checks: List[Dict[str, Any]] = [
        {"name": "python", "ok": sys.version_info >= (3, 10), "detail": sys.version.split()[0]},
        {"name": "pillow", "ok": _check_module("PIL"), "detail": "installed" if _check_module("PIL") else "missing"},
        {"name": "numpy", "ok": _check_module("numpy"), "detail": "installed" if _check_module("numpy") else "missing"},
        {"name": "edge-tts", "ok": _check_module("edge_tts"), "detail": "installed" if _check_module("edge_tts") else "missing"},
        {"name": "jsonschema", "ok": _check_module("jsonschema"), "detail": "installed" if _check_module("jsonschema") else "missing"},
        {"name": "ffmpeg", "ok": bool(ffmpeg), "detail": ffmpeg or "missing"},
        {"name": "arabic_fonts", "ok": len(missing_fonts) == 0, "detail": "ok" if not missing_fonts else f"missing: {', '.join(missing_fonts)}"},
        {"name": "pronunciation_dict", "ok": pron_valid, "detail": f"{pron_count} entries" if pron_valid else "missing/invalid"},
        {"name": "satellite_map", "ok": sat_path.is_file() and geo_path.is_file(), "detail": f"{round(sat_path.stat().st_size / 1024 / 1024, 2)} MB" if sat_path.is_file() else "missing"},
        {"name": "motion_engine", "ok": motion_ready, "detail": f"browser={browser}" if motion_ready else "incomplete (need node, node_modules, Chrome/Edge)"},
    ]

    optional_env = {
        "ELEVENLABS_API_KEY": bool(os.environ.get("ELEVENLABS_API_KEY") or os.environ.get("ELEVENLABS_API_KEYS")),
        "ELEVENLABS_MODEL": os.environ.get("ELEVENLABS_MODEL") or "eleven_multilingual_v2 (default)",
        "OPENROUTER_API_KEY": bool(os.environ.get("OPENROUTER_API_KEY")),
        "mishkal_installed": _check_module("mishkal"),
    }

    all_ok = all(c["ok"] for c in checks)
    return {"ready": all_ok, "checks": checks, "optional": optional_env}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true", help="print machine-readable JSON report")
    args = ap.parse_args()
    report = collect_diagnostics()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("Arabic Reels Studio — Production Doctor")
        print("-" * 44)
        for c in report["checks"]:
            tag = "OK  " if c["ok"] else "WARN"
            print(f"[{tag}] {c['name']:<20} {c['detail']}")
        print("-" * 44)
        print("Optional:")
        for k, v in report["optional"].items():
            state = "set" if v is True else ("missing" if v is False else str(v))
            print(f"  - {k}: {state}")
        print(f"\nOverall: {'READY' if report['ready'] else 'NEEDS ATTENTION'}")
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
