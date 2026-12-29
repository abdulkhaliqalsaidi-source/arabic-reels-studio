"""Validation helpers for the existing skill-specific JSON formats."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, List, Optional

from .errors import ValidationError


_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_SCHEMAS = {
    "stickman": _REPOSITORY_ROOT / "schemas" / "stickman-skit.schema.json",
    "mony": _REPOSITORY_ROOT / "schemas" / "mony-story.schema.json",
    "mapdocs": _REPOSITORY_ROOT / "schemas" / "mapdocs-story.schema.json",
    "ad-studio": _REPOSITORY_ROOT / "schemas" / "ad-studio-spec.schema.json",
    "kids-stories": _REPOSITORY_ROOT / "kids-stories" / "schemas" / "story.schema.json",
    "parking-tutorial": _REPOSITORY_ROOT / "schemas" / "parking-lesson.schema.json",
    "parking-tutorial-video-skill": _REPOSITORY_ROOT / "schemas" / "parking-lesson.schema.json",
    "animated-ad-2d": _REPOSITORY_ROOT / "schemas" / "animated-ad-2d.schema.json",
    "2d-animated-ad-creator-skill": _REPOSITORY_ROOT / "schemas" / "animated-ad-2d.schema.json",
    "coloring-story-studio": _REPOSITORY_ROOT / "schemas" / "coloring-storybook.schema.json",
}


def skill_schema_path(skill: str) -> Path:
    """Return the checked-in schema path for a production skill."""
    try:
        return _SCHEMAS[skill]
    except KeyError as exc:
        raise ValidationError("Unknown skill schema: %s" % skill) from exc


def _local_path_exists(value: str, base_dir: Optional[Path], skill_root: Path) -> bool:
    if not value or value.startswith(("http://", "https://")):
        return False
    raw = Path(os.path.expanduser(value))
    candidates = [raw]
    if not raw.is_absolute():
        if base_dir is not None:
            candidates.append(base_dir / raw)
        candidates.append(skill_root / raw)
    return any(candidate.is_file() for candidate in candidates)


def _preflight_errors(skill: str, document: Any, document_path: Optional[str]) -> List[str]:
    if not isinstance(document, dict):
        return []
    base_dir = Path(document_path).resolve().parent if document_path else None
    skill_root = _REPOSITORY_ROOT / skill
    errors: List[str] = []

    if skill == "stickman":
        cast = document.get("cast", {})
        if isinstance(cast, dict):
            for index, line in enumerate(document.get("lines", [])):
                if isinstance(line, dict) and line.get("who") not in cast:
                    errors.append("lines.%d.who references a speaker missing from cast" % index)

    if skill in ("ad-studio", "animated-ad-2d", "2d-animated-ad-creator-skill"):
        skill_root = _REPOSITORY_ROOT / ("2d-animated-ad-creator-skill" if skill != "ad-studio" else "ad-studio")
        for field in ("image", "logo"):
            value = document.get(field)
            if isinstance(value, str) and value and not _local_path_exists(value, base_dir, skill_root):
                errors.append("%s references a missing local asset: %s" % (field, value))
        prod = document.get("product")
        if isinstance(prod, dict) and isinstance(prod.get("image"), str) and prod["image"]:
            if not _local_path_exists(prod["image"], base_dir, skill_root):
                errors.append("product.image references a missing local asset: %s" % prod["image"])

    builtin_music = {
        "stickman": {"comedy", "none"},
        "mony": {"calm", "hopeful", "tense", "none"},
        "mapdocs": {"documentary", "tension", "epic", "none"},
        "parking-tutorial": {"calm", "upbeat", "none"},
        "parking-tutorial-video-skill": {"calm", "upbeat", "none"},
        "animated-ad-2d": {"calm", "upbeat", "documentary", "tense", "none"},
        "2d-animated-ad-creator-skill": {"calm", "upbeat", "documentary", "tense", "none"},
    }
    music = document.get("music")
    if skill in builtin_music and isinstance(music, str) and music and \
            music.lower() not in builtin_music[skill] and not _local_path_exists(music, base_dir, skill_root):
        errors.append("music references a missing local file or unknown built-in mood: %s" % music)

    if skill in {"stickman", "mony", "mapdocs"} and document.get("voice") == "files":
        if skill == "stickman":
            spoken_count = len(document.get("lines", []))
        else:
            spoken_count = sum(
                1 for beat in document.get("beats", [])
                if isinstance(beat, dict) and (beat.get("tts") or beat.get("say"))
            )
        if base_dir is not None:
            missing = [
                "voices/line%02d.mp3" % index
                for index in range(1, spoken_count + 1)
                if not (base_dir / "voices" / ("line%02d.mp3" % index)).is_file()
            ]
            if missing:
                errors.append("voice=files is missing local recordings: " + ", ".join(missing[:8]))

    return errors


def validate_skill_document(skill: str, document: Any, document_path: Optional[str] = None) -> None:
    """Validate schema fields and known local references for a skill document."""
    try:
        import jsonschema
    except ImportError as exc:
        raise ValidationError("Skill schema checks require the jsonschema package") from exc
    path = skill_schema_path(skill)
    try:
        schema = json.loads(path.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
    except (OSError, json.JSONDecodeError, jsonschema.SchemaError) as exc:
        raise ValidationError("Could not load skill schema %s: %s" % (path, exc)) from exc

    errors = sorted(
        jsonschema.Draft202012Validator(schema).iter_errors(document),
        key=lambda error: tuple(str(item) for item in error.absolute_path),
    )
    preflight_errors = _preflight_errors(skill, document, document_path)
    if errors or preflight_errors:
        details = []
        for error in errors[:12]:
            location = ".".join(str(part) for part in error.absolute_path) or "$"
            details.append("%s: %s" % (location, error.message))
        details.extend(preflight_errors)
        total = len(errors) + len(preflight_errors)
        suffix = " (and %d more)" % (total - len(details)) if total > len(details) else ""
        raise ValidationError("Invalid %s document: %s%s" % (skill, "; ".join(details), suffix))
