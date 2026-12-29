"""Coloring Illustration Quality & Consistency Validation Pipeline.

Combines deterministic pixel/format checks (via `allskill_core.quality.inspect_image`
plus coloring-book constraints) with honest heuristic screening for reference
consistency. Never claims automated inspection replaces human visual review.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
from PIL import Image

from allskill_core.quality import inspect_image

from .models import AGE_GROUPS, IllustrationQualityResult


def _block_max_black_ratio(gray: np.ndarray, grid: int = 8) -> float:
    """Measure the darkest grid tile to catch heavy black filled regions."""
    h, w = gray.shape
    bh = max(1, h // grid)
    bw = max(1, w // grid)
    dark = gray < 64
    max_ratio = 0.0
    for r in range(grid):
        for c in range(grid):
            tile = dark[r * bh : min(h, (r + 1) * bh), c * bw : min(w, (c + 1) * bw)]
            if tile.size:
                ratio = float(np.mean(tile))
                if ratio > max_ratio:
                    max_ratio = ratio
    return max_ratio


def _edge_outline_density(gray: np.ndarray) -> float:
    """Measure clean black-to-white contour transition density."""
    binary = gray < 128
    dx = np.abs(binary[:, 1:].astype(np.int8) - binary[:, :-1].astype(np.int8))
    dy = np.abs(binary[1:, :].astype(np.int8) - binary[:-1, :].astype(np.int8))
    return float((np.mean(dx) + np.mean(dy)) / 2.0)


def validate_coloring_illustration(
    image_path: str | Path,
    expected_width: Optional[int] = None,
    expected_height: Optional[int] = None,
    age_group: str = "6-8",
    reference_image_paths: Optional[Sequence[str | Path]] = None,
) -> IllustrationQualityResult:
    """Validate an illustration against strict black-and-white coloring book criteria."""
    path_str = str(image_path)
    base_report = inspect_image(path_str, expected_width=expected_width, expected_height=expected_height)
    checks: List[Dict[str, Any]] = [
        {
            "name": c.name,
            "status": c.status,
            "detail": c.detail,
            "classification": c.classification,
            "review_required": c.review_required,
        }
        for c in base_report.checks
    ]
    metrics: Dict[str, Any] = dict(base_report.metadata)

    if base_report.status == "FAIL":
        return IllustrationQualityResult(
            image_path=path_str,
            status="FAIL",
            checks=checks,
            metrics=metrics,
            flagged_for_regeneration=True,
        )

    with Image.open(path_str) as img:
        rgb = np.asarray(img.convert("RGB"), dtype=np.uint8)

    # 1. Color contamination check (must be pure black & white, zero colored fills)
    channel_spread = np.max(rgb, axis=2).astype(np.int16) - np.min(rgb, axis=2).astype(np.int16)
    color_pixel_ratio = float(np.mean(channel_spread > 18))
    metrics["color_pixel_ratio"] = round(color_pixel_ratio, 5)
    if color_pixel_ratio > 0.01:
        checks.append({
            "name": "no_color_contamination",
            "status": "FAIL",
            "detail": f"{color_pixel_ratio * 100:.2f}% colored pixels detected (must be pure B&W line art)",
            "classification": "deterministic",
            "review_required": True,
        })
    else:
        checks.append({
            "name": "no_color_contamination",
            "status": "PASS",
            "detail": "Pure monochrome image (no colored areas detected)",
            "classification": "deterministic",
            "review_required": False,
        })

    # Convert to luminance
    gray = np.round(0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]).astype(np.uint8)

    # 2. Pure white background check
    white_ratio = float(np.mean(gray >= 238))
    border_pixels = np.concatenate([gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]])
    border_white_ratio = float(np.mean(border_pixels >= 238))
    metrics["white_background_ratio"] = round(white_ratio, 4)
    metrics["border_white_ratio"] = round(border_white_ratio, 4)
    if white_ratio < 0.58:
        checks.append({
            "name": "pure_white_background",
            "status": "FAIL",
            "detail": f"White background coverage is only {white_ratio * 100:.1f}% (expected >= 58%)",
            "classification": "deterministic",
            "review_required": True,
        })
    elif border_white_ratio < 0.80:
        checks.append({
            "name": "pure_white_background",
            "status": "WARN",
            "detail": f"White background {white_ratio * 100:.1f}%, but border whiteness is {border_white_ratio * 100:.1f}%",
            "classification": "heuristic_review",
            "review_required": True,
        })
    else:
        checks.append({
            "name": "pure_white_background",
            "status": "PASS",
            "detail": f"Pure white background ({white_ratio * 100:.1f}% white, {border_white_ratio * 100:.1f}% clean border)",
            "classification": "deterministic",
            "review_required": False,
        })

    # 3. Gray shading / gradient detection
    mid_gray_ratio = float(np.mean((gray > 64) & (gray < 225)))
    metrics["mid_gray_shading_ratio"] = round(mid_gray_ratio, 4)
    if mid_gray_ratio > 0.08:
        checks.append({
            "name": "no_gray_shading",
            "status": "FAIL",
            "detail": f"{mid_gray_ratio * 100:.2f}% mid-tone gray pixels detected (shading/gradients forbidden)",
            "classification": "deterministic",
            "review_required": True,
        })
    elif mid_gray_ratio > 0.03:
        checks.append({
            "name": "no_gray_shading",
            "status": "WARN",
            "detail": f"{mid_gray_ratio * 100:.2f}% soft gray transition pixels detected; verify print crispness",
            "classification": "heuristic_review",
            "review_required": True,
        })
    else:
        checks.append({
            "name": "no_gray_shading",
            "status": "PASS",
            "detail": f"Crisp high-contrast line art ({mid_gray_ratio * 100:.2f}% mid-gray)",
            "classification": "deterministic",
            "review_required": False,
        })

    # 4. Heavy black fill & ink coverage check
    black_ratio = float(np.mean(gray <= 64))
    max_tile_black = _block_max_black_ratio(gray, grid=8)
    metrics["black_ink_ratio"] = round(black_ratio, 4)
    metrics["max_tile_black_ratio"] = round(max_tile_black, 4)
    if black_ratio < 0.008:
        checks.append({
            "name": "outline_visibility",
            "status": "FAIL",
            "detail": f"Image appears nearly blank ({black_ratio * 100:.2f}% black ink)",
            "classification": "deterministic",
            "review_required": True,
        })
    elif black_ratio > 0.35 or max_tile_black > 0.55:
        checks.append({
            "name": "no_heavy_black_fill",
            "status": "FAIL",
            "detail": f"Heavy black filled region detected (total={black_ratio * 100:.1f}%, peak tile={max_tile_black * 100:.1f}%)",
            "classification": "deterministic",
            "review_required": True,
        })
    else:
        checks.append({
            "name": "no_heavy_black_fill",
            "status": "PASS",
            "detail": f"Balanced line-art ink ratio ({black_ratio * 100:.2f}%, peak tile {max_tile_black * 100:.1f}%)",
            "classification": "deterministic",
            "review_required": False,
        })

    # 5. Age-appropriate line density heuristic
    edge_density = _edge_outline_density(gray)
    metrics["edge_density"] = round(edge_density, 5)
    max_edge_by_age = {"3-5": 0.055, "6-8": 0.075, "9-12": 0.11}
    cap = max_edge_by_age.get(age_group, 0.08)
    if edge_density > cap:
        checks.append({
            "name": "age_detail_density",
            "status": "WARN",
            "detail": f"Outline edge density {edge_density:.4f} may be too dense for age {age_group} (threshold {cap:.3f})",
            "classification": "heuristic_review",
            "review_required": True,
        })
    else:
        checks.append({
            "name": "age_detail_density",
            "status": "PASS",
            "detail": f"Line density {edge_density:.4f} is suitable for age {age_group}",
            "classification": "heuristic_review",
            "review_required": False,
        })

    # 6. Reference-image style/line-weight heuristic comparison (never overclaims semantic perfection)
    valid_refs = [Path(r) for r in (reference_image_paths or []) if Path(r).is_file()]
    if valid_refs:
        ref_ink_ratios: List[float] = []
        ref_edge_densities: List[float] = []
        for rp in valid_refs:
            try:
                with Image.open(rp) as rimg:
                    rg = np.asarray(rimg.convert("L"), dtype=np.uint8)
                ref_ink_ratios.append(float(np.mean(rg <= 64)))
                ref_edge_densities.append(_edge_outline_density(rg))
            except Exception:
                continue
        if ref_ink_ratios:
            mean_ref_ink = sum(ref_ink_ratios) / len(ref_ink_ratios)
            mean_ref_edge = sum(ref_edge_densities) / len(ref_edge_densities)
            # Stroke-width ratio proxy: ink / edge_density correlates with average stroke thickness.
            scene_stroke_proxy = black_ratio / max(1e-5, edge_density)
            ref_stroke_proxy = mean_ref_ink / max(1e-5, mean_ref_edge)
            ratio_diff = abs(scene_stroke_proxy - ref_stroke_proxy) / max(0.5, ref_stroke_proxy)
            metrics["reference_stroke_consistency_delta"] = round(ratio_diff, 3)
            if ratio_diff > 0.85:
                checks.append({
                    "name": "reference_line_consistency",
                    "status": "WARN",
                    "detail": (
                        f"Line thickness/ink profile diverged {ratio_diff * 100:.0f}% from character reference; "
                        "manual consistency inspection recommended"
                    ),
                    "classification": "heuristic_review",
                    "review_required": True,
                })
            else:
                checks.append({
                    "name": "reference_line_consistency",
                    "status": "PASS",
                    "detail": (
                        f"Line profile aligns with {len(ref_ink_ratios)} character reference(s) "
                        "(manual facial/clothing verification still recommended)"
                    ),
                    "classification": "heuristic_review",
                    "review_required": True,
                })

    has_fail = any(c["status"] == "FAIL" for c in checks)
    has_warn = any(c["status"] == "WARN" for c in checks)
    status = "FAIL" if has_fail else ("WARN" if has_warn else "PASS")
    return IllustrationQualityResult(
        image_path=path_str,
        status=status,
        checks=checks,
        metrics=metrics,
        flagged_for_regeneration=has_fail,
    )
