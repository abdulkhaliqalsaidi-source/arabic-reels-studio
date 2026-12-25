"""Aspect-ratio export profiles and layout-aware project reframing.

Reframing repositions backgrounds, logos, captions, headlines, CTAs, and side-by-side
characters using each profile's safe zones rather than applying a blind center crop.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Tuple

from .errors import ValidationError
from .timeline import Clip, Keyframe, Project, Track, TrackKind


@dataclass(frozen=True)
class ExportProfile:
    name: str
    width: int
    height: int
    aspect_ratio: str
    safe_left: int
    safe_right: int
    safe_top: int
    safe_bottom: int
    logo_margin: int
    max_logo_width_ratio: float
    caption_bottom_margin: int
    caption_height_ratio: float
    max_caption_chars: int
    description: str

    @property
    def safe_width(self) -> int:
        return self.width - self.safe_left - self.safe_right

    @property
    def safe_height(self) -> int:
        return self.height - self.safe_top - self.safe_bottom

    @property
    def is_wide(self) -> bool:
        return self.width > self.height

    @property
    def is_tall(self) -> bool:
        return self.height > self.width

    def to_dict(self) -> Dict[str, object]:
        data = asdict(self)
        data["safe_width"] = self.safe_width
        data["safe_height"] = self.safe_height
        return data


EXPORT_PROFILES: Dict[str, ExportProfile] = {
    "9:16": ExportProfile(
        name="9:16",
        width=1080,
        height=1920,
        aspect_ratio="9:16",
        safe_left=72,
        safe_right=120,  # Leave room for right-side social UI buttons on Reels/TikTok/Shorts.
        safe_top=160,
        safe_bottom=260,
        logo_margin=56,
        max_logo_width_ratio=0.28,
        caption_bottom_margin=320,
        caption_height_ratio=0.14,
        max_caption_chars=24,
        description="Vertical short-form (Reels, TikTok, Shorts)",
    ),
    "16:9": ExportProfile(
        name="16:9",
        width=1920,
        height=1080,
        aspect_ratio="16:9",
        safe_left=96,
        safe_right=96,
        safe_top=72,
        safe_bottom=96,
        logo_margin=52,
        max_logo_width_ratio=0.16,
        caption_bottom_margin=92,
        caption_height_ratio=0.16,
        max_caption_chars=44,
        description="Landscape widescreen (YouTube, web hero, presentations)",
    ),
    "1:1": ExportProfile(
        name="1:1",
        width=1080,
        height=1080,
        aspect_ratio="1:1",
        safe_left=64,
        safe_right=64,
        safe_top=64,
        safe_bottom=80,
        logo_margin=48,
        max_logo_width_ratio=0.24,
        caption_bottom_margin=96,
        caption_height_ratio=0.18,
        max_caption_chars=32,
        description="Square social feed (Instagram, Facebook, LinkedIn)",
    ),
    "4:5": ExportProfile(
        name="4:5",
        width=1080,
        height=1350,
        aspect_ratio="4:5",
        safe_left=64,
        safe_right=64,
        safe_top=84,
        safe_bottom=112,
        logo_margin=48,
        max_logo_width_ratio=0.25,
        caption_bottom_margin=132,
        caption_height_ratio=0.16,
        max_caption_chars=30,
        description="Vertical feed post (Instagram/Facebook 4:5)",
    ),
}

_ALIASES = {
    "story": "9:16",
    "vertical": "9:16",
    "shorts": "9:16",
    "reels": "9:16",
    "banner": "16:9",
    "landscape": "16:9",
    "horizontal": "16:9",
    "youtube": "16:9",
    "square": "1:1",
    "portrait": "4:5",
    "feed": "4:5",
}


def get_export_profile(name: str) -> ExportProfile:
    """Resolve an export profile by canonical ratio or common social alias."""
    key = (name or "").strip().lower()
    canonical = _ALIASES.get(key, key)
    if canonical not in EXPORT_PROFILES:
        supported = ", ".join(sorted(EXPORT_PROFILES))
        raise ValidationError("Unknown export profile %r (supported: %s)" % (name, supported))
    return EXPORT_PROFILES[canonical]


def list_export_profiles() -> List[ExportProfile]:
    return [EXPORT_PROFILES[key] for key in ("9:16", "16:9", "1:1", "4:5")]


def anchor_position(
    anchor: str,
    canvas_w: int,
    canvas_h: int,
    elem_w: float,
    elem_h: float,
    margin_x: float,
    margin_y: float,
) -> Tuple[float, float]:
    """Compute top-left (x, y) for a named anchor inside a canvas with margins."""
    key = (anchor or "center").strip().lower()
    if key == "top_left":
        return margin_x, margin_y
    if key == "top_right":
        return max(0.0, canvas_w - elem_w - margin_x), margin_y
    if key == "top_center":
        return (canvas_w - elem_w) / 2.0, margin_y
    if key == "bottom_left":
        return margin_x, max(0.0, canvas_h - elem_h - margin_y)
    if key == "bottom_right":
        return max(0.0, canvas_w - elem_w - margin_x), max(0.0, canvas_h - elem_h - margin_y)
    if key == "bottom_center":
        return (canvas_w - elem_w) / 2.0, max(0.0, canvas_h - elem_h - margin_y)
    if key == "center_left":
        return margin_x, (canvas_h - elem_h) / 2.0
    if key == "center_right":
        return max(0.0, canvas_w - elem_w - margin_x), (canvas_h - elem_h) / 2.0
    if key == "center":
        return (canvas_w - elem_w) / 2.0, (canvas_h - elem_h) / 2.0
    raise ValidationError("Unsupported layout anchor: %s" % anchor)


def _scale_keyframes(
    keyframes: Dict[str, List[Keyframe]],
    old_x: float,
    old_y: float,
    new_x: float,
    new_y: float,
    sx: float,
    sy: float,
) -> Dict[str, List[Keyframe]]:
    result: Dict[str, List[Keyframe]] = {}
    for prop, frames in keyframes.items():
        if prop == "x":
            result[prop] = [
                Keyframe(f.at, round(new_x + (float(f.value) - old_x) * sx, 3), f.interpolation)
                for f in frames
            ]
        elif prop == "y":
            result[prop] = [
                Keyframe(f.at, round(new_y + (float(f.value) - old_y) * sy, 3), f.interpolation)
                for f in frames
            ]
        else:
            result[prop] = [Keyframe(f.at, f.value, f.interpolation) for f in frames]
    return result


def _reframe_clip(clip: Clip, track_kind: TrackKind, src_w: int, src_h: int,
                  profile: ExportProfile) -> Clip:
    dst_w, dst_h = profile.width, profile.height
    sx = dst_w / float(src_w)
    sy = dst_h / float(src_h)
    uniform_scale = min(dst_w, dst_h) / float(min(src_w, src_h))

    new_clip = deepcopy(clip)
    meta = dict(new_clip.metadata or {})
    role = str(meta.get("layout_role", "")).strip().lower()
    old_w = float(clip.width or src_w)
    old_h = float(clip.height or src_h)
    is_full_canvas = (
        abs(clip.x) <= 2.0
        and abs(clip.y) <= 2.0
        and abs(old_w - src_w) <= 2.0
        and abs(old_h - src_h) <= 2.0
    )

    if track_kind in (TrackKind.VOICE, TrackKind.MUSIC, TrackKind.SOUND_EFFECTS):
        return new_clip

    if track_kind == TrackKind.BACKGROUND or role == "background" or (
        track_kind == TrackKind.VIDEO and is_full_canvas and role not in ("inset", "side_left", "side_right")
    ):
        new_clip.x = 0.0
        new_clip.y = 0.0
        new_clip.width = float(dst_w)
        new_clip.height = float(dst_h)
        meta.setdefault("fit_mode", "cover" if role != "contain" else "contain")
        new_clip.metadata = meta
        new_clip.keyframes = _scale_keyframes(clip.keyframes, clip.x, clip.y, 0.0, 0.0, sx, sy)
        return new_clip

    if track_kind == TrackKind.LOGO or role == "logo":
        aspect = old_w / max(1.0, old_h)
        target_w = min(old_w * uniform_scale, dst_w * profile.max_logo_width_ratio)
        target_h = target_w / max(0.05, aspect)
        max_h = dst_h * 0.16
        if target_h > max_h:
            target_h = max_h
            target_w = target_h * aspect
        anchor = str(meta.get("anchor", "top_right"))
        margin = float(meta.get("margin", profile.logo_margin))
        mx = max(margin, profile.safe_left if "left" in anchor else (profile.safe_right if "right" in anchor else 0.0))
        my = max(margin, profile.safe_top if "top" in anchor else (profile.safe_bottom if "bottom" in anchor else 0.0))
        nx, ny = anchor_position(anchor, dst_w, dst_h, target_w, target_h, mx, my)
        new_clip.x = round(nx, 2)
        new_clip.y = round(ny, 2)
        new_clip.width = round(target_w, 2)
        new_clip.height = round(target_h, 2)
        meta["anchor"] = anchor
        meta["margin"] = margin
        new_clip.metadata = meta
        new_clip.keyframes = _scale_keyframes(clip.keyframes, clip.x, clip.y, nx, ny, sx, sy)
        return new_clip

    if track_kind == TrackKind.TEXT or role in ("caption", "subtitle", "headline", "title", "cta", "badge", "footer", "eyebrow", "price", "feature"):
        inferred_role = role
        if not inferred_role:
            rel_y = (clip.y + old_h / 2.0) / float(src_h)
            if rel_y >= 0.72:
                inferred_role = "caption"
            elif rel_y <= 0.30:
                inferred_role = "headline"
            else:
                inferred_role = "body"
        if inferred_role in ("caption", "subtitle"):
            tw = float(profile.safe_width)
            th = max(84.0, round(dst_h * profile.caption_height_ratio))
            tx = float(profile.safe_left)
            ty = float(dst_h - profile.caption_bottom_margin - th)
            if isinstance(meta.get("font_size"), int):
                meta["font_size"] = max(24, min(96, int(round(meta["font_size"] * uniform_scale))))
            meta.setdefault("valign", "center")
            meta.setdefault("align", "center")
            meta["max_chars_per_line"] = profile.max_caption_chars
        elif inferred_role in ("headline", "title"):
            tw = float(profile.safe_width if not profile.is_wide else int(profile.safe_width * 0.62))
            th = max(90.0, round(dst_h * (0.20 if profile.is_wide else 0.16)))
            tx = (dst_w - profile.safe_right - tw) if profile.is_wide and meta.get("align") == "right" else float(profile.safe_left + (profile.safe_width - tw) / 2.0)
            ty = float(profile.safe_top + (18 if profile.is_tall else 10))
            if isinstance(meta.get("font_size"), int):
                meta["font_size"] = max(28, min(116, int(round(meta["font_size"] * uniform_scale))))
        elif inferred_role == "eyebrow":
            tw = min(float(profile.safe_width), max(220.0, old_w * uniform_scale))
            th = max(48.0, min(96.0, old_h * uniform_scale))
            tx = float(profile.safe_left + (profile.safe_width - tw) / 2.0)
            ty = float(profile.safe_top)
            if isinstance(meta.get("font_size"), int):
                meta["font_size"] = max(18, min(48, int(round(meta["font_size"] * uniform_scale))))
        elif inferred_role == "cta":
            tw = min(float(profile.safe_width), max(280.0, old_w * uniform_scale))
            th = max(72.0, min(130.0, old_h * uniform_scale))
            tx = float(profile.safe_left + (profile.safe_width - tw) / 2.0)
            ty = float(dst_h - profile.safe_bottom - th)
            if isinstance(meta.get("font_size"), int):
                meta["font_size"] = max(22, min(60, int(round(meta["font_size"] * uniform_scale))))
        elif inferred_role == "price":
            tw = min(float(profile.safe_width), max(260.0, old_w * uniform_scale))
            th = max(70.0, min(140.0, old_h * uniform_scale))
            tx = float(profile.safe_left + (profile.safe_width - tw) / 2.0)
            ty = float(dst_h - profile.safe_bottom - th - max(90.0, dst_h * 0.08))
            if isinstance(meta.get("font_size"), int):
                meta["font_size"] = max(26, min(92, int(round(meta["font_size"] * uniform_scale))))
        elif inferred_role == "footer":
            tw = float(profile.safe_width)
            th = max(42.0, min(80.0, old_h * uniform_scale))
            tx = float(profile.safe_left)
            ty = float(dst_h - max(24.0, profile.safe_bottom * 0.35) - th)
            if isinstance(meta.get("font_size"), int):
                meta["font_size"] = max(16, min(38, int(round(meta["font_size"] * uniform_scale))))
        elif inferred_role == "badge":
            tw = max(140.0, min(profile.safe_width * 0.45, old_w * uniform_scale))
            th = max(60.0, min(dst_h * 0.14, old_h * uniform_scale))
            anchor = str(meta.get("anchor", "top_left"))
            tx, ty = anchor_position(anchor, dst_w, dst_h, tw, th, float(profile.safe_left), float(profile.safe_top))
            if isinstance(meta.get("font_size"), int):
                meta["font_size"] = max(20, min(60, int(round(meta["font_size"] * uniform_scale))))
        else:
            # Generic body/feature block: keep inside safe bounds and preserve relative band.
            tw = min(float(profile.safe_width), max(120.0, old_w * (sx if profile.is_wide == (src_w > src_h) else uniform_scale)))
            th = min(float(profile.safe_height), max(60.0, old_h * uniform_scale))
            rel_cx = (clip.x + old_w / 2.0) / float(src_w)
            rel_cy = (clip.y + old_h / 2.0) / float(src_h)
            tx = profile.safe_left + rel_cx * profile.safe_width - tw / 2.0
            ty = profile.safe_top + rel_cy * profile.safe_height - th / 2.0
            tx = max(float(profile.safe_left), min(dst_w - profile.safe_right - tw, tx))
            ty = max(float(profile.safe_top), min(dst_h - profile.safe_bottom - th, ty))
            if isinstance(meta.get("font_size"), int):
                meta["font_size"] = max(18, min(96, int(round(meta["font_size"] * uniform_scale))))
        if "padding" in meta and isinstance(meta["padding"], int):
            meta["padding"] = max(4, min(int(min(tw, th) // 4), int(round(meta["padding"] * uniform_scale))))
        new_clip.x = round(tx, 2)
        new_clip.y = round(ty, 2)
        new_clip.width = round(tw, 2)
        new_clip.height = round(th, 2)
        meta["layout_role"] = inferred_role
        new_clip.metadata = meta
        new_clip.keyframes = _scale_keyframes(clip.keyframes, clip.x, clip.y, tx, ty, sx, sy)
        return new_clip

    # Characters, hero product images, motion graphics, and inset videos.
    if is_full_canvas:
        new_clip.x = 0.0
        new_clip.y = 0.0
        new_clip.width = float(dst_w)
        new_clip.height = float(dst_h)
        meta.setdefault("fit_mode", "cover")
        new_clip.metadata = meta
        new_clip.keyframes = _scale_keyframes(clip.keyframes, clip.x, clip.y, 0.0, 0.0, sx, sy)
        return new_clip

    aspect = old_w / max(1.0, old_h)
    target_h = min(float(profile.safe_height) * 0.85, old_h * sy)
    target_w = target_h * aspect
    max_w = float(profile.safe_width) * (0.44 if role in ("side_left", "side_right") else 0.92)
    if target_w > max_w:
        target_w = max_w
        target_h = target_w / max(0.05, aspect)

    if role == "side_left":
        nx = profile.safe_left + profile.safe_width * (0.24 if profile.is_wide else 0.27) - target_w / 2.0
        ny = profile.safe_top + profile.safe_height * 0.56 - target_h / 2.0
    elif role == "side_right":
        nx = profile.safe_left + profile.safe_width * (0.76 if profile.is_wide else 0.73) - target_w / 2.0
        ny = profile.safe_top + profile.safe_height * 0.56 - target_h / 2.0
    elif role == "hero":
        if profile.is_wide:
            nx = profile.safe_left + profile.safe_width * 0.27 - target_w / 2.0
            ny = (dst_h - target_h) / 2.0
        else:
            nx = (dst_w - target_w) / 2.0
            ny = profile.safe_top + profile.safe_height * 0.50 - target_h / 2.0
    else:
        rel_cx = (clip.x + old_w / 2.0) / float(src_w)
        rel_cy = (clip.y + old_h / 2.0) / float(src_h)
        nx = profile.safe_left + rel_cx * profile.safe_width - target_w / 2.0
        ny = profile.safe_top + rel_cy * profile.safe_height - target_h / 2.0

    nx = max(0.0, min(dst_w - target_w, nx))
    ny = max(0.0, min(dst_h - target_h, ny))
    new_clip.x = round(nx, 2)
    new_clip.y = round(ny, 2)
    new_clip.width = round(target_w, 2)
    new_clip.height = round(target_h, 2)
    new_clip.metadata = meta
    new_clip.keyframes = _scale_keyframes(clip.keyframes, clip.x, clip.y, nx, ny, sx, sy)
    return new_clip


def reframe_project(project: Project, profile_name: str) -> Project:
    """Return a new validated Project re-laid out for the requested export profile."""
    project.require_valid()
    profile = get_export_profile(profile_name)
    tracks: List[Track] = []
    for track in project.tracks:
        new_clips = [
            _reframe_clip(clip, track.kind, project.width, project.height, profile)
            for clip in track.clips
        ]
        tracks.append(Track(
            kind=track.kind,
            name=track.name,
            clips=new_clips,
            id=track.id,
            enabled=track.enabled,
            gain_db=track.gain_db,
            metadata=deepcopy(track.metadata),
        ))
    metadata = deepcopy(project.metadata)
    metadata["export_profile"] = profile.name
    metadata["safe_zone"] = profile.to_dict()
    metadata["reframed_from"] = {
        "width": project.width,
        "height": project.height,
        "aspect_ratio": metadata.get("export_profile_source", "%dx%d" % (project.width, project.height)),
    }
    reframed = Project(
        name="%s (%s)" % (project.name, profile.name),
        width=profile.width,
        height=profile.height,
        fps=project.fps,
        tracks=tracks,
        id="%s-%s" % (project.id, profile.name.replace(":", "x")),
        schema_version=project.schema_version,
        metadata=metadata,
    )
    return reframed.require_valid()
