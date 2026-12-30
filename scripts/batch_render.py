#!/usr/bin/env python3
"""Batch production runner across multiple specs and skills with optional concurrency."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]

SKILL_RENDERERS: Dict[str, str] = {
    "mony": "mony/engine/render.py",
    "mapdocs": "mapdocs/engine/render.py",
    "stickman": "stickman/engine/render.py",
    "parking-tutorial": "parking-tutorial-video-skill/engine/render.py",
    "animated-ad-2d": "2d-animated-ad-creator-skill/engine/render.py",
    "ad-studio": "ad-studio/engine/render.py",
    "kids-stories": "kids-stories/engine/renderer/render.py",
}


def build_command(job: Dict[str, Any]) -> List[str]:
    skill = str(job["skill"]).strip()
    if skill not in SKILL_RENDERERS:
        raise ValueError(f"Unsupported skill {skill!r}. Choices: {', '.join(sorted(SKILL_RENDERERS))}")
    spec_path = str((ROOT / job["spec"]).resolve()) if not Path(job["spec"]).is_absolute() else str(job["spec"])
    cmd = [sys.executable, str(ROOT / SKILL_RENDERERS[skill]), spec_path]

    engine = job.get("engine", "pillow")
    voice = job.get("voice", "none")
    if skill == "ad-studio":
        if job.get("video", True):
            cmd.append("--video")
        if job.get("size"):
            cmd.extend(["--size", str(job["size"])])
        if engine == "motion":
            cmd.extend(["--engine", "motion"])
        if job.get("duration"):
            cmd.extend(["--duration", str(job["duration"])])
    elif skill == "kids-stories":
        cmd.extend(["--format", str(job.get("format", "vertical"))])
        cmd.extend(["--voice", str(voice)])
        if voice == "none":
            cmd.append("--allow-unvoiced-render")
        if engine == "motion":
            cmd.extend(["--engine", "motion"])
    else:
        cmd.extend(["--voice", str(voice)])
        if engine == "motion":
            cmd.extend(["--engine", "motion"])
        if job.get("fast"):
            cmd.append("--fast")
        if job.get("theme") and skill in ("mony", "mapdocs"):
            cmd.extend(["--theme", str(job["theme"])])
        if job.get("broadcast_audio"):
            cmd.append("--broadcast-audio")
        if job.get("publish_pack"):
            cmd.append("--publish-pack")
        if job.get("hwaccel"):
            cmd.append("--hwaccel")
        if job.get("beat") and skill in ("mony", "mapdocs"):
            cmd.extend(["--beat", str(job["beat"])])

    if job.get("out"):
        cmd.extend(["--out", str(job["out"])])
    elif job.get("pack", True) and skill != "kids-stories":
        cmd.append("--pack")
    return cmd


def run_one(job: Dict[str, Any]) -> Dict[str, Any]:
    t0 = time.monotonic()
    cmd = build_command(job)
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    elapsed = round(time.monotonic() - t0, 2)
    return {
        "skill": job["skill"],
        "spec": job["spec"],
        "engine": job.get("engine", "pillow"),
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "elapsed_s": elapsed,
        "tail": (proc.stdout + "\n" + proc.stderr).strip()[-400:],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--queue", help="JSON file containing a list of job dicts")
    ap.add_argument("--skill", choices=sorted(SKILL_RENDERERS), help="Run all specs matching --glob for one skill")
    ap.add_argument("--glob", help="Glob pattern relative to repo root (e.g. mony/examples/*-ar.json)")
    ap.add_argument("--engine", choices=("pillow", "motion"), default="pillow")
    ap.add_argument("--voice", default="none")
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--broadcast-audio", action="store_true")
    ap.add_argument("--publish-pack", action="store_true")
    ap.add_argument("--hwaccel", action="store_true")
    ap.add_argument("--concurrency", type=int, default=2, help="Parallel render jobs (default: 2)")
    ap.add_argument("--json", action="store_true", help="Print JSON summary")
    args = ap.parse_args()

    jobs: List[Dict[str, Any]] = []
    if args.queue:
        raw = json.loads(Path(args.queue).read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise SystemExit("--queue JSON must be a list of job objects")
        jobs = raw
    elif args.skill and args.glob:
        for p in sorted(ROOT.glob(args.glob)):
            if p.is_file():
                jobs.append({
                    "skill": args.skill,
                    "spec": p.relative_to(ROOT).as_posix(),
                    "engine": args.engine,
                    "voice": args.voice,
                    "fast": args.fast,
                    "broadcast_audio": args.broadcast_audio,
                    "publish_pack": args.publish_pack,
                    "hwaccel": args.hwaccel,
                    "pack": True,
                })
    else:
        ap.error("Provide either --queue <file.json> OR both --skill and --glob")

    if not jobs:
        raise SystemExit("No matching jobs found.")

    workers = max(1, min(int(args.concurrency), len(jobs)))
    results: List[Dict[str, Any]] = []
    t_start = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(run_one, j): j for j in jobs}
        for fut in as_completed(futs):
            res = fut.result()
            results.append(res)
            if not args.json:
                tag = "OK  " if res["ok"] else "FAIL"
                print(f"[{tag}] {res['skill']}:{res['spec']} ({res['engine']}) in {res['elapsed_s']}s")

    total_s = round(time.monotonic() - t_start, 2)
    failed = [r for r in results if not r["ok"]]
    summary = {"total": len(results), "passed": len(results) - len(failed), "failed": len(failed), "elapsed_s": total_s, "results": results}
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"\nBatch complete: {summary['passed']}/{summary['total']} passed in {total_s}s")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
