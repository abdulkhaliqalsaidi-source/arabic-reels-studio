#!/usr/bin/env python3
"""Sync or verify single-source fonts, public-domain maps, and storybook SVGs in motion-engine/public/."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import shutil
import sys
from typing import List, Tuple

ROOT = Path(__file__).resolve().parents[1]
PUB = ROOT / "motion-engine" / "public"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _asset_mappings() -> List[Tuple[Path, Path]]:
    pairs: List[Tuple[Path, Path]] = []
    for src_dir, dst_dir, patterns in (
        (ROOT / "assets" / "fonts", PUB / "fonts", ("*.ttf", "*.otf")),
        (ROOT / "mapdocs" / "data", PUB / "mapdocs", ("world.geojson", "world_satellite.jpg")),
    ):
        for pat in patterns:
            for src in sorted(src_dir.glob(pat)):
                if src.is_file():
                    pairs.append((src, dst_dir / src.name))
    for svg in sorted((ROOT / "kids-stories" / "characters").rglob("*.svg")):
        if svg.is_file():
            pairs.append((svg, PUB / "kids" / svg.name))
    return pairs


def sync_all() -> int:
    copied = 0
    for src, dst in _asset_mappings():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1
    return copied


def check_all() -> List[str]:
    drift: List[str] = []
    for src, dst in _asset_mappings():
        if not dst.is_file():
            drift.append(f"missing: {dst.relative_to(ROOT).as_posix()}")
        elif src.stat().st_size != dst.stat().st_size or _sha256(src) != _sha256(dst):
            drift.append(f"out_of_sync: {dst.relative_to(ROOT).as_posix()}")
    return drift


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="verify SHA-256 parity without copying files")
    args = ap.parse_args()
    if args.check:
        drift = check_all()
        if drift:
            print("Asset drift detected:")
            for item in drift:
                print(f"  - {item}")
            return 1
        print(f"OK: {len(_asset_mappings())} motion asset(s) in sync.")
        return 0
    n = sync_all()
    print(f"Synced {n} asset(s) into {PUB}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
