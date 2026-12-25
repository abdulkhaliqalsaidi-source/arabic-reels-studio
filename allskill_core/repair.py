"""Targeted repair suggestions and selective scene/element re-render with QC re-verification."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from .errors import ValidationError
from .quality import QualityReport
from .rendering import RenderResult, TimelineRenderer
from .timeline import Project, TrackKind


@dataclass
class RepairAction:
    code: str
    target_id: str
    description: str
    parameters: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RepairReport:
    before_status: str
    after_status: str
    actions_applied: List[Dict[str, Any]]
    re_rendered_elements: List[str]
    unchanged_cached_elements: List[str]
    output_path: str
    after_quality: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _element_fingerprint(track_kind: str, clip, asset_path: Optional[str]) -> str:
    stat_sig = None
    if asset_path and Path(asset_path).is_file():
        st = Path(asset_path).stat()
        stat_sig = (st.st_size, st.st_mtime_ns)
    payload = {
        "kind": track_kind,
        "id": clip.id,
        "asset_id": clip.asset_id,
        "start": clip.start,
        "duration": clip.duration,
        "x": clip.x,
        "y": clip.y,
        "width": clip.width,
        "height": clip.height,
        "opacity": clip.opacity,
        "camera_move": clip.camera_move.value,
        "transition_in": clip.transition_in.value,
        "transition_out": clip.transition_out.value,
        "metadata": clip.metadata,
        "stat": stat_sig,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()[:16]


def suggest_repairs(report: QualityReport, project: Optional[Project] = None) -> List[RepairAction]:
    """Translate QC findings into structured, targeted repair actions."""
    actions: List[RepairAction] = []
    for check in report.checks:
        if check.status == "PASS":
            continue
        if check.name == "audio_loudness":
            actions.append(RepairAction(
                code="normalize_loudness",
                target_id="audio_mix",
                description="Normalize integrated loudness to -14.0 LUFS / -1.0 dBTP",
                parameters={"target_lufs": -14.0},
            ))
        elif check.name == "audio_peak_level" or check.name == "audio_true_peak":
            actions.append(RepairAction(
                code="reduce_audio_gain",
                target_id="audio_mix",
                description="Reduce audio track gain by 3 dB to avoid clipping",
                parameters={"delta_db": -3.0},
            ))
        elif check.name.startswith("text_clip:") or check.name.startswith("text_bounds:"):
            clip_id = check.name.split(":", 1)[1]
            actions.append(RepairAction(
                code="refit_text_layer",
                target_id=clip_id,
                description="Shrink font_size/padding and clamp text box inside canvas bounds",
                parameters={"font_scale": 0.85},
            ))
        elif check.name.startswith("logo_aspect:"):
            clip_id = check.name.split(":", 1)[1]
            actions.append(RepairAction(
                code="preserve_logo_aspect",
                target_id=clip_id,
                description="Adjust logo height to match source aspect ratio without distortion",
            ))
        elif check.name == "overlay_overlap":
            actions.append(RepairAction(
                code="separate_overlapping_text",
                target_id="overlays",
                description="Shift colliding text layers vertically to remove overlap",
            ))
        elif check.name == "black_freeze":
            actions.append(RepairAction(
                code="review_static_intervals",
                target_id="timeline",
                description="Human review required: confirm whether static intervals are intentional or add subtle camera motion",
                parameters={"human_review_required": True},
            ))
        elif check.name == "missing_scenes":
            actions.append(RepairAction(
                code="inspect_scene_gaps",
                target_id="timeline",
                description="Fill uncovered timeline gap or trim trailing empty span",
            ))
    return actions


def apply_targeted_repair(
    project: Project,
    asset_paths: Mapping[str, str],
    before_report: QualityReport,
    actions: List[RepairAction],
    output_path: str,
    background: str = "#000000",
) -> RepairReport:
    """Apply repair mutations only to affected clips/elements, re-render, and re-run QC."""
    from PIL import Image

    patched = deepcopy(project)
    before_fingerprints: Dict[str, str] = {}
    for track in patched.tracks:
        for clip in track.clips:
            before_fingerprints[clip.id] = _element_fingerprint(track.kind.value, clip, asset_paths.get(clip.asset_id))

    applied_log: List[Dict[str, Any]] = []
    loudness_target: Optional[float] = None
    clip_index: Dict[str, tuple] = {
        clip.id: (track, clip)
        for track in patched.tracks
        for clip in track.clips
    }

    for action in actions:
        if action.code == "normalize_loudness":
            loudness_target = float(action.parameters.get("target_lufs", -14.0))
            applied_log.append(action.to_dict())
        elif action.code == "reduce_audio_gain":
            delta = float(action.parameters.get("delta_db", -3.0))
            for track in patched.tracks:
                if track.kind in (TrackKind.VOICE, TrackKind.MUSIC, TrackKind.SOUND_EFFECTS):
                    track.gain_db += delta
            applied_log.append(action.to_dict())
        elif action.code == "refit_text_layer" and action.target_id in clip_index:
            _track, clip = clip_index[action.target_id]
            scale = float(action.parameters.get("font_scale", 0.85))
            meta = dict(clip.metadata or {})
            if isinstance(meta.get("font_size"), int):
                meta["font_size"] = max(14, int(round(meta["font_size"] * scale)))
            if isinstance(meta.get("padding"), int):
                meta["padding"] = max(4, int(round(meta["padding"] * 0.8)))
            clip.metadata = meta
            if clip.width:
                clip.x = max(0.0, min(patched.width - clip.width, clip.x))
            if clip.height:
                clip.y = max(0.0, min(patched.height - clip.height, clip.y))
            applied_log.append(action.to_dict())
        elif action.code == "preserve_logo_aspect" and action.target_id in clip_index:
            _track, clip = clip_index[action.target_id]
            path = asset_paths.get(clip.asset_id)
            if path and Path(path).is_file() and clip.width:
                with Image.open(path) as img:
                    clip.height = round(float(clip.width) * (img.height / max(1.0, img.width)), 2)
                applied_log.append(action.to_dict())
        elif action.code == "separate_overlapping_text":
            text_clips = [c for t in patched.tracks if t.enabled and t.kind == TrackKind.TEXT for c in t.clips]
            text_clips.sort(key=lambda c: (c.start, c.y))
            for i in range(1, len(text_clips)):
                prev, cur = text_clips[i - 1], text_clips[i]
                if cur.start < prev.end - 0.05:
                    prev_bottom = prev.y + (prev.height or 100.0)
                    if cur.y < prev_bottom + 8.0:
                        new_y = prev_bottom + 12.0
                        if new_y + (cur.height or 80.0) <= patched.height:
                            cur.y = round(new_y, 2)
            applied_log.append(action.to_dict())
        elif action.code == "review_static_intervals":
            # Never auto-alter deliberate static shots; record for human review.
            applied_log.append({**action.to_dict(), "status": "flagged_for_human_review"})
        else:
            raise ValidationError("Unsupported repair action or missing target: %s (%s)" % (action.code, action.target_id))

    re_rendered: List[str] = []
    unchanged: List[str] = []
    for track in patched.tracks:
        for clip in track.clips:
            after_fp = _element_fingerprint(track.kind.value, clip, asset_paths.get(clip.asset_id))
            if after_fp != before_fingerprints.get(clip.id):
                re_rendered.append(clip.id)
            else:
                unchanged.append(clip.id)

    result: RenderResult = TimelineRenderer().render(
        patched, asset_paths, output_path, background=background,
        loudness_target_lufs=loudness_target,
    )
    return RepairReport(
        before_status=before_report.status,
        after_status=result.quality.status,
        actions_applied=applied_log,
        re_rendered_elements=re_rendered,
        unchanged_cached_elements=unchanged,
        output_path=result.path,
        after_quality=result.quality.to_dict(),
    )
