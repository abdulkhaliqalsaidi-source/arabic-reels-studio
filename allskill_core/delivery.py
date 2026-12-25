"""Export delivery bundle generator (video, profiles, thumbnail, contact sheet, subtitles, manifests, QC, cost)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from .assets import AssetManager
from .errors import ValidationError
from .export_profiles import reframe_project
from .io import write_json_atomic
from .quality import QualityReport, ffmpeg_path, generate_contact_sheet, inspect_video, write_report
from .rendering import TimelineRenderer
from .subtitles import SubtitleCue, write_subtitles
from .timeline import Project
from .types import utc_now
from .visual_bible import VisualBible


def extract_thumbnail(video_path: str, output_path: str, at_seconds: float = 0.5,
                      width: int = 1280, height: int = 720,
                      executable: Optional[str] = None) -> Path:
    """Extract a thumbnail PNG scaled/padded cleanly without distortion."""
    from PIL import Image, ImageOps

    exe = executable or ffmpeg_path()
    if not exe:
        raise ValidationError("FFmpeg is required to extract a thumbnail")
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    raw_frame = target.with_suffix(".raw.png")
    subprocess.run(
        [exe, "-hide_banner", "-loglevel", "error", "-y",
         "-ss", "%.3f" % max(0.0, at_seconds), "-i", video_path, "-frames:v", "1", str(raw_frame)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
    )
    if not raw_frame.is_file():
        subprocess.run(
            [exe, "-hide_banner", "-loglevel", "error", "-y",
             "-i", video_path, "-frames:v", "1", str(raw_frame)],
            check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
        )
    try:
        with Image.open(raw_frame) as img:
            thumb = ImageOps.fit(img.convert("RGB"), (width, height), method=Image.LANCZOS)
            thumb.save(str(target))
    finally:
        if raw_frame.exists():
            raw_frame.unlink()
    return target


def build_delivery_bundle(
    output_dir: str,
    project: Project,
    asset_paths: Mapping[str, str],
    rendered_video: str,
    quality_report: Optional[QualityReport] = None,
    cues: Optional[Sequence[SubtitleCue]] = None,
    scenes: Optional[Sequence[Dict[str, Any]]] = None,
    cost_summary: Optional[Dict[str, Any]] = None,
    extra_profiles: Optional[Sequence[str]] = None,
    visual_bible: Optional[VisualBible] = None,
    repair_report: Optional[Dict[str, Any]] = None,
    thumbnail_time: float = 0.5,
) -> Dict[str, Any]:
    """Write a self-contained delivery bundle alongside honest QC, license, and cost records."""
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    artifacts: Dict[str, str] = {}

    video_src = Path(rendered_video).resolve()
    if not video_src.is_file():
        raise ValidationError("Rendered video does not exist: %s" % video_src)
    primary_video = out / "video.mp4"
    if video_src != primary_video:
        shutil.copy2(str(video_src), str(primary_video))
    artifacts["primary_video"] = str(primary_video)

    # Editable project JSON
    project_json = out / "project.json"
    write_json_atomic(str(project_json), project.to_dict())
    artifacts["project_json"] = str(project_json)

    # Visual Bible if provided
    if visual_bible is not None:
        bible_path = out / "visual-bible.json"
        visual_bible.save(str(bible_path))
        artifacts["visual_bible"] = str(bible_path)

    # Asset / license manifest (hashing every existing local asset)
    assets_list: List[Dict[str, Any]] = []
    for asset_id, path in sorted(asset_paths.items()):
        p = Path(path).resolve()
        if not p.is_file():
            continue
        mgr = AssetManager(str(p.parent))
        rec = mgr.add(p.name, source="local-project-asset", license="unspecified")
        assets_list.append({
            "asset_id": asset_id,
            "path": str(p),
            "kind": rec.kind,
            "size_bytes": rec.size_bytes,
            "sha256": rec.sha256,
            "mime_type": rec.mime_type,
            "source": rec.source,
            "license": rec.license,
        })
    assets_manifest_path = out / "assets-manifest.json"
    write_json_atomic(str(assets_manifest_path), {"schema_version": "1.0", "assets": assets_list})
    artifacts["assets_manifest"] = str(assets_manifest_path)

    # Thumbnail & Contact Sheet
    if ffmpeg_path():
        thumb_path = out / "thumbnail.png"
        extract_thumbnail(str(primary_video), str(thumb_path), at_seconds=thumbnail_time)
        artifacts["thumbnail"] = str(thumb_path)

        sheet_path = out / "contact-sheet.png"
        generate_contact_sheet(str(primary_video), str(sheet_path), scenes=scenes)
        artifacts["contact_sheet"] = str(sheet_path)

    # Subtitles SRT + VTT
    if cues:
        srt_path = write_subtitles(cues, str(out / "subtitles.srt"), fmt="srt")
        vtt_path = write_subtitles(cues, str(out / "subtitles.vtt"), fmt="vtt",
                                   include_word_tags=any(c.word_timings for c in cues))
        artifacts["subtitles_srt"] = str(srt_path)
        artifacts["subtitles_vtt"] = str(vtt_path)

    # Optional additional aspect-ratio exports (re-laid out via export_profiles)
    profile_exports: Dict[str, Dict[str, Any]] = {}
    if extra_profiles:
        renderer = TimelineRenderer()
        for prof_name in extra_profiles:
            reframed = reframe_project(project, prof_name)
            safe_slug = prof_name.replace(":", "x")
            prof_mp4 = out / ("video-%s.mp4" % safe_slug)
            prof_proj = out / ("project-%s.json" % safe_slug)
            write_json_atomic(str(prof_proj), reframed.to_dict())
            res = renderer.render(reframed, asset_paths, str(prof_mp4))
            profile_exports[prof_name] = {
                "video": res.path,
                "project_json": str(prof_proj),
                "width": reframed.width,
                "height": reframed.height,
                "qc_status": res.quality.status,
            }
            artifacts["video_%s" % safe_slug] = res.path

    # QC report
    qc = quality_report or inspect_video(
        str(primary_video),
        expected_width=project.width,
        expected_height=project.height,
        expected_fps=project.fps,
        expected_duration=project.duration,
        project=project,
        asset_paths=asset_paths,
    )
    qc_path = out / "qc-report.json"
    write_report(qc, str(qc_path))
    artifacts["qc_report"] = str(qc_path)

    if repair_report is not None:
        rep_path = out / "repair-report.json"
        write_json_atomic(str(rep_path), repair_report)
        artifacts["repair_report"] = str(rep_path)

    # Generation & cost ledger
    cost_payload = cost_summary or {
        "project_id": project.id,
        "task_count": 0,
        "estimated_total_usd": 0.0,
        "actual_total_usd": 0.0,
        "committed_total_usd": 0.0,
        "variance_usd": 0.0,
        "unreconciled_count": 0,
        "note": "No paid generation tasks recorded for this export.",
        "tasks": [],
    }
    cost_path = out / "cost-report.json"
    write_json_atomic(str(cost_path), cost_payload)
    artifacts["cost_report"] = str(cost_path)

    manifest = {
        "schema_version": "1.0",
        "project_id": project.id,
        "project_name": project.name,
        "created_at": utc_now(),
        "qc_status": qc.status,
        "ocr_backend": qc.metadata.get("ocr_backend"),
        "live_paid_generation_recorded": bool(cost_payload.get("task_count", 0) > 0),
        "artifacts": artifacts,
        "profile_exports": profile_exports,
    }
    manifest_path = out / "delivery-manifest.json"
    write_json_atomic(str(manifest_path), manifest)
    artifacts["delivery_manifest"] = str(manifest_path)
    return manifest
