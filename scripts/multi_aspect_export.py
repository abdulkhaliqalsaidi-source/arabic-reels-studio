#!/usr/bin/env python3
"""One-click Multi-Aspect Export (9:16 Reels/Shorts + 16:9 YouTube + 1:1 Square + 4:5 Feed).

Uses native multi-aspect layouts for skills that support them (ad-studio, kids-stories),
and renders the vertical master once + applies studio-framed blurred ambient reframing
(zero Arabic text clipping!) for vertical-native video skills (mony, mapdocs, stickman,
parking-tutorial, animated-ad-2d).

Usage:
  python scripts/multi_aspect_export.py --skill mony --spec mony/examples/emergency-fund-ar.json --aspects 9:16,16:9,1:1 --fast
  python scripts/multi_aspect_export.py --master out/my-reel/video.mp4 --aspects 16:9,1:1,4:5 --fast
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from allskill_core.publish_pack import ASPECT_DIMENSIONS, reframe_video_aspect  # noqa: E402
from scripts.batch_render import SKILL_RENDERERS, build_command  # noqa: E402

AD_STUDIO_SIZE_MAP = {
    "9:16": "story",
    "16:9": "banner",
    "1:1": "square",
    "4:5": "portrait",
}


def export_multi_aspect(
    *,
    aspects: List[str],
    out_dir: Path,
    master_video: Path | None = None,
    skill: str | None = None,
    spec: Path | None = None,
    engine: str = "pillow",
    voice: str = "none",
    fast: bool = False,
    broadcast_audio: bool = False,
    hwaccel: bool = False,
    beat: int | None = None,
) -> Dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs: Dict[str, str] = {}

    for asp in aspects:
        if asp not in ASPECT_DIMENSIONS:
            raise ValueError(f"Unsupported aspect ratio {asp!r}. Valid: {', '.join(ASPECT_DIMENSIONS)}")

    # Mode A: Already have a rendered master MP4 -> reframe every requested aspect
    if master_video is not None:
        if not master_video.is_file():
            raise FileNotFoundError(f"Master video not found: {master_video}")
        stem = master_video.stem
        for asp in aspects:
            tag = asp.replace(":", "x")
            dst = out_dir / f"{stem}-{tag}.mp4"
            reframe_video_aspect(str(master_video), str(dst), asp, fast=fast, hwaccel=hwaccel)
            outputs[asp] = str(dst)
        return outputs

    if not skill or not spec:
        raise ValueError("Provide either --master <video.mp4> OR both --skill and --spec")

    slug = spec.stem

    # Mode B: Native aspect layouts for ad-studio
    if skill == "ad-studio":
        for asp in aspects:
            tag = asp.replace(":", "x")
            dst = out_dir / f"{slug}-{tag}.mp4"
            cmd = build_command({
                "skill": "ad-studio",
                "spec": str(spec),
                "video": True,
                "size": AD_STUDIO_SIZE_MAP[asp],
                "engine": engine,
                "out": str(dst),
                "pack": False,
            })
            subprocess.run(cmd, cwd=str(ROOT), check=True)
            outputs[asp] = str(dst)
        return outputs

    # Mode C: Render 9:16 master once (+ publish pack), then studio-reframe other aspects
    master_out = out_dir / f"{slug}-9x16.mp4"
    cmd = build_command({
        "skill": skill,
        "spec": str(spec),
        "engine": engine,
        "voice": voice,
        "fast": fast,
        "broadcast_audio": broadcast_audio,
        "publish_pack": True,
        "hwaccel": hwaccel,
        "beat": beat,
        "out": str(master_out),
        "pack": False,
    })
    subprocess.run(cmd, cwd=str(ROOT), check=True)

    for asp in aspects:
        tag = asp.replace(":", "x")
        dst = out_dir / f"{slug}-{tag}.mp4"
        if asp == "9:16":
            outputs[asp] = str(master_out)
        else:
            reframe_video_aspect(str(master_out), str(dst), asp, fast=fast, hwaccel=hwaccel)
            outputs[asp] = str(dst)

    if "9:16" not in aspects and master_out.is_file():
        # Keep master cleanly alongside outputs as reference unless user only asked for others
        shutil.copy2(master_out, out_dir / f"{slug}-master-9x16.mp4")

    return outputs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--master", help="Existing master MP4 to reframe into multiple aspect ratios")
    ap.add_argument("--skill", choices=sorted(SKILL_RENDERERS))
    ap.add_argument("--spec", help="Path to skill JSON spec")
    ap.add_argument("--aspects", default="9:16,16:9,1:1", help="Comma-separated aspect ratios (9:16,16:9,1:1,4:5)")
    ap.add_argument("--engine", choices=("pillow", "motion"), default="pillow")
    ap.add_argument("--voice", default="none")
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--broadcast-audio", action="store_true")
    ap.add_argument("--hwaccel", action="store_true")
    ap.add_argument("--beat", type=int, default=None, help="Optional 1-indexed single beat (mony/mapdocs)")
    ap.add_argument("--out-dir", help="Output directory (defaults to out/multi-aspect/<slug>)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    aspects = [a.strip() for a in args.aspects.split(",") if a.strip()]
    master_p = Path(args.master).resolve() if args.master else None
    spec_p = Path(args.spec).resolve() if args.spec else None
    slug = master_p.stem if master_p else (spec_p.stem if spec_p else "export")
    out_dir = Path(args.out_dir).resolve() if args.out_dir else (ROOT / "out" / "multi-aspect" / slug)

    res = export_multi_aspect(
        aspects=aspects,
        out_dir=out_dir,
        master_video=master_p,
        skill=args.skill,
        spec=spec_p,
        engine=args.engine,
        voice=args.voice,
        fast=args.fast,
        broadcast_audio=args.broadcast_audio,
        hwaccel=args.hwaccel,
        beat=args.beat,
    )
    if args.json:
        print(json.dumps({"out_dir": str(out_dir), "outputs": res}, ensure_ascii=False, indent=2))
    else:
        print(f"Multi-aspect export complete -> {out_dir}")
        for asp, p in res.items():
            print(f"  [{asp}] {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
