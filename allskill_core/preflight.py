"""Expanded preflight checker for skill specs, schema-v1 projects, Visual Bibles, and unused assets."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Set

from .errors import ValidationError
from .io import load_json
from .quality import inspect_image
from .schema_validation import validate_skill_document
from .timeline import Project, TrackKind
from .visual_bible import VisualBible


@dataclass
class PreflightReport:
    target: str
    passed: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    referenced_files: List[str] = field(default_factory=list)
    unused_files: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _resolve_local(value: str, base_dir: Optional[Path], extra_roots: List[Path]) -> Optional[Path]:
    if not value or value.startswith(("http://", "https://", "data:", "gs://")):
        return None
    raw = Path(os.path.expanduser(value))
    candidates = [raw] if raw.is_absolute() else (
        ([base_dir / raw] if base_dir else []) + [root / raw for root in extra_roots]
    )
    for cand in candidates:
        if cand.is_file():
            return cand.resolve()
    return None


def _collect_unused(asset_dir: Optional[str], referenced: Set[str]) -> List[str]:
    if not asset_dir or not os.path.isdir(asset_dir):
        return []
    root = Path(asset_dir).resolve()
    unused: List[str] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if path.name.startswith(".") or "__pycache__" in path.parts or ".voice-cache" in path.parts:
            continue
        resolved = str(path.resolve())
        if resolved not in referenced:
            unused.append(path.relative_to(root).as_posix())
    return unused


def preflight_skill_document(
    skill: str,
    document_path: str,
    asset_dir: Optional[str] = None,
    visual_bible: Optional[VisualBible] = None,
) -> PreflightReport:
    """Validate schema, cross-field references, asset health, and unused local files."""
    doc_path = Path(document_path).resolve()
    repo_root = Path(__file__).resolve().parents[1]
    skill_root = repo_root / skill
    errors: List[str] = []
    warnings: List[str] = []
    referenced: Set[str] = {str(doc_path)}

    try:
        document = load_json(str(doc_path))
    except (OSError, ValidationError) as exc:
        return PreflightReport(str(doc_path), False, [str(exc)])

    try:
        validate_skill_document(skill, document, document_path=str(doc_path))
    except ValidationError as exc:
        errors.append(str(exc))

    base_dir = doc_path.parent
    extra_roots = [skill_root]
    if asset_dir:
        extra_roots.append(Path(asset_dir).resolve())

    if skill == "stickman" and isinstance(document, dict):
        cast = document.get("cast") or {}
        if isinstance(cast, dict):
            for idx, line in enumerate(document.get("lines") or []):
                if not isinstance(line, dict):
                    continue
                focus = line.get("focus")
                if focus and focus not in cast:
                    errors.append("lines.%d.focus=%r is not in cast" % (idx, focus))
                react = line.get("react")
                if isinstance(react, dict):
                    for key in react:
                        if key not in cast:
                            warnings.append("lines.%d.react references unknown cast member %r" % (idx, key))

    if skill == "mapdocs" and isinstance(document, dict):
        t_range = document.get("timeline_range")
        if isinstance(t_range, list) and len(t_range) == 2 and t_range[0] > t_range[1]:
            errors.append("timeline_range start %s is after end %s" % (t_range[0], t_range[1]))
        for bi, beat in enumerate(document.get("beats") or []):
            if not isinstance(beat, dict):
                continue
            for ri, route in enumerate(beat.get("routes") or []):
                for pi, pt in enumerate(route.get("points") or []):
                    if isinstance(pt, list) and len(pt) == 2:
                        lon, lat = pt
                        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                            errors.append("beats.%d.routes.%d.points.%d out of bounds: %s" % (bi, ri, pi, pt))

    if skill == "ad-studio" and isinstance(document, dict):
        for field_name in ("image", "logo"):
            value = document.get(field_name)
            if isinstance(value, str) and value:
                resolved = _resolve_local(value, base_dir, extra_roots)
                if resolved is None:
                    errors.append("missing %s asset: %s" % (field_name, value))
                else:
                    referenced.add(str(resolved))
                    img_qc = inspect_image(str(resolved))
                    if img_qc.status != "PASS":
                        errors.append("%s failed image decode: %s" % (field_name, resolved))
        if document.get("old_price") and not document.get("price"):
            warnings.append("old_price is set without price")
        for si, scene in enumerate(document.get("scenes") or []):
            if isinstance(scene, dict) and scene.get("image"):
                resolved = _resolve_local(str(scene["image"]), base_dir, extra_roots)
                if resolved is None:
                    errors.append("scenes.%d.image missing: %s" % (si, scene["image"]))
                else:
                    referenced.add(str(resolved))

    if skill in ("parking-tutorial", "parking-tutorial-video-skill") and isinstance(document, dict):
        method = document.get("method", "reverse_bay")
        if method in ("reverse_bay", "forward_bay"):
            slot = document.get("slot", 3)
            if not isinstance(slot, int) or not 0 <= slot <= 6:
                errors.append("parking slot must be an integer between 0 and 6 (got %r)" % (slot,))
        wrong = document.get("wrong")
        if isinstance(wrong, dict) and wrong.get("mistake") not in (None, "early", "late"):
            errors.append("parking wrong.mistake must be 'early' or 'late'")

    if skill in ("animated-ad-2d", "2d-animated-ad-creator-skill") and isinstance(document, dict):
        prod = document.get("product") or {}
        if isinstance(prod, dict):
            if prod.get("old_price") and not prod.get("price"):
                warnings.append("product.old_price is set without product.price")
            if isinstance(prod.get("image"), str) and prod["image"]:
                resolved = _resolve_local(prod["image"], base_dir, [_repository_root() / "2d-animated-ad-creator-skill", *extra_roots])
                if resolved is None:
                    errors.append("missing product.image asset: %s" % prod["image"])
                else:
                    referenced.add(str(resolved))
        if isinstance(document.get("logo"), str) and document["logo"]:
            resolved = _resolve_local(document["logo"], base_dir, [_repository_root() / "2d-animated-ad-creator-skill", *extra_roots])
            if resolved is None:
                errors.append("missing logo asset: %s" % document["logo"])
            else:
                referenced.add(str(resolved))
        for si, scene in enumerate(document.get("scenes") or []):
            if isinstance(scene, dict) and scene.get("image"):
                resolved = _resolve_local(str(scene["image"]), base_dir, [_repository_root() / "2d-animated-ad-creator-skill", *extra_roots])
                if resolved is None:
                    errors.append("scenes.%d.image missing: %s" % (si, scene["image"]))
                else:
                    referenced.add(str(resolved))

    if skill == "coloring-story-studio" and isinstance(document, dict):
        chars = document.get("characters") or {}
        if isinstance(chars, dict):
            for cid, ch in chars.items():
                if isinstance(ch, dict) and isinstance(ch.get("reference_image"), str) and ch["reference_image"]:
                    resolved = _resolve_local(ch["reference_image"], base_dir, [_repository_root() / "coloring-story-studio", *extra_roots])
                    if resolved is None:
                        errors.append("characters.%s.reference_image missing: %s" % (cid, ch["reference_image"]))
                    else:
                        referenced.add(str(resolved))
        sb = document.get("storyboard")
        if isinstance(sb, dict):
            for si, scene in enumerate(sb.get("scenes") or []):
                if isinstance(scene, dict) and isinstance(scene.get("illustration_path"), str) and scene["illustration_path"]:
                    resolved = _resolve_local(scene["illustration_path"], base_dir, [_repository_root() / "coloring-story-studio", *extra_roots])
                    if resolved is None:
                        errors.append("storyboard.scenes.%d.illustration_path missing: %s" % (si, scene["illustration_path"]))
                    else:
                        referenced.add(str(resolved))

    music = document.get("music") if isinstance(document, dict) else None
    builtins = {"comedy", "calm", "hopeful", "tense", "upbeat", "documentary", "tension", "epic", "none", "playful", "lullaby", "adventure", "magic"}
    if isinstance(music, str) and music and music.lower() not in builtins:
        resolved = _resolve_local(music, base_dir, extra_roots)
        if resolved is None:
            errors.append("music file missing: %s" % music)
        else:
            referenced.add(str(resolved))

    if skill in ("stickman", "mony", "mapdocs") and isinstance(document, dict) and document.get("voice") == "files":
        count = len(document.get("lines") or []) if skill == "stickman" else sum(
            1 for b in (document.get("beats") or []) if isinstance(b, dict) and (b.get("tts") or b.get("say"))
        )
        for idx in range(1, count + 1):
            rec = base_dir / "voices" / ("line%02d.mp3" % idx)
            if rec.is_file():
                referenced.add(str(rec.resolve()))

    if visual_bible is not None:
        errors.extend(visual_bible.validate(asset_root=asset_dir))

    unused = _collect_unused(asset_dir, referenced)
    if unused:
        warnings.append("%d unused file(s) found in asset_dir" % len(unused))

    return PreflightReport(
        target=str(doc_path),
        passed=not errors,
        errors=errors,
        warnings=warnings,
        referenced_files=sorted(referenced),
        unused_files=unused,
    )


def preflight_project(
    project: Project,
    asset_paths: Mapping[str, str],
    asset_dir: Optional[str] = None,
    visual_bible: Optional[VisualBible] = None,
) -> PreflightReport:
    """Validate a schema-v1 Project, its assets, voice overlaps, Visual Bible locks, and unused files."""
    errors = list(project.validate())
    warnings: List[str] = []
    referenced: Set[str] = set()
    voice_spans: List[tuple] = []

    for track in project.tracks:
        if not track.enabled:
            continue
        for clip in track.clips:
            meta = clip.metadata if isinstance(clip.metadata, dict) else {}
            is_native_text = track.kind == TrackKind.TEXT and isinstance(meta.get("text"), str) and bool(meta["text"].strip())
            if not is_native_text:
                if clip.asset_id not in asset_paths:
                    errors.append("clip %s references unmapped asset_id %r" % (clip.id, clip.asset_id))
                else:
                    p = Path(asset_paths[clip.asset_id]).resolve()
                    if not p.is_file():
                        errors.append("clip %s asset file does not exist: %s" % (clip.id, p))
                    elif p.stat().st_size == 0:
                        errors.append("clip %s asset file is empty: %s" % (clip.id, p))
                    else:
                        referenced.add(str(p))
            if track.kind == TrackKind.VOICE:
                for prev_s, prev_e, prev_id in voice_spans:
                    if clip.start < prev_e - 0.05 and clip.end > prev_s + 0.05:
                        warnings.append("overlapping voice clips %s and %s" % (prev_id, clip.id))
                voice_spans.append((clip.start, clip.end, clip.id))

    if visual_bible is not None:
        warnings.extend(visual_bible.check_project_consistency(project, asset_paths=dict(asset_paths)))
        errors.extend(visual_bible.validate(asset_root=asset_dir))

    unused = _collect_unused(asset_dir, referenced)
    if unused:
        warnings.append("%d unused file(s) found in asset_dir" % len(unused))

    return PreflightReport(
        target=project.name,
        passed=not errors,
        errors=errors,
        warnings=warnings,
        referenced_files=sorted(referenced),
        unused_files=unused,
    )
