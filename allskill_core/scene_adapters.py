"""Scene-level skill adapters producing editable schema-v1 multi-track timelines.

Preserves scene boundaries, exact timing, editable native Arabic/Latin text layers,
logo layers, and separate voice/music/SFX audio tracks without round-tripping through
a flattened pre-mixed MP4.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from .errors import ValidationError
from .export_profiles import get_export_profile
from .timeline import CameraMove, Clip, Keyframe, Project, Track, TrackKind, TransitionKind

_CAMERA_MAP = {
    "wide": CameraMove.STATIC,
    "medium": CameraMove.PUSH_IN,
    "close": CameraMove.DOLLY_ZOOM,
}


def stickman_to_scene_project(
    skit: Dict[str, Any],
    scene_assets: Mapping[int, str],
    voice_assets: Optional[Mapping[int, str]] = None,
    music_path: Optional[str] = None,
    sfx_events: Optional[List[Dict[str, Any]]] = None,
    endcard_asset: Optional[str] = None,
    width: int = 1080,
    height: int = 1920,
    fps: float = 30.0,
) -> Tuple[Project, Dict[str, str]]:
    """Build an editable scene-level Timeline Project from a loaded stickman skit."""
    lines = skit.get("lines") or []
    if not lines:
        raise ValidationError("stickman skit has no lines to adapt")
    visual_clips: List[Clip] = []
    caption_clips: List[Clip] = []
    voice_clips: List[Clip] = []
    assets: Dict[str, str] = {}
    scale = min(width, height) / 1080.0
    pad_x = int(round(72 * scale))

    for idx, ln in enumerate(lines):
        if idx not in scene_assets:
            raise ValidationError("Missing scene visual asset for stickman line %d" % idx)
        asset_id = "stickman-scene-%02d" % idx
        assets[asset_id] = os.path.abspath(scene_assets[idx])
        t0 = float(ln.get("_t0", 0.0))
        t1 = float(ln.get("_t1", t0 + max(0.5, float(ln.get("_dur", 2.0)))))
        next_t0 = float(lines[idx + 1]["_t0"]) if idx + 1 < len(lines) and "_t0" in lines[idx + 1] else (
            float(skit.get("_end_lines", t1))
        )
        start = 0.0 if idx == 0 else t0
        duration = max(0.1, next_t0 - start)
        is_video = Path(assets[asset_id]).suffix.lower() in (".mp4", ".mov", ".webm", ".mkv")
        shot = str(ln.get("shot", "wide"))
        visual_clips.append(Clip(
            asset_id=asset_id, start=start, duration=duration, id="scene-%02d" % idx,
            width=width, height=height,
            camera_move=_CAMERA_MAP.get(shot, CameraMove.STATIC),
            transition_in=TransitionKind.WHIP if idx > 0 and shot != lines[idx - 1].get("shot", "wide") else TransitionKind.NONE,
            metadata={
                "skill": "stickman", "scene_index": idx, "speaker": ln.get("who"),
                "shot": shot, "media_type": "video" if is_video else "image", "fit_mode": "cover",
            },
        ))
        say_text = str(ln.get("say", "")).replace("*", "").strip()
        if say_text:
            cap_h = int(round(height * 0.18))
            cap_y = int(height * float(skit.get("caption_y", 0.70))) - cap_h // 2
            caption_clips.append(Clip(
                asset_id="", start=t0, duration=max(0.1, t1 - t0), id="caption-%02d" % idx,
                x=pad_x, y=max(0, min(height - cap_h, cap_y)), width=max(120, width - pad_x * 2),
                height=cap_h, z_index=30,
                metadata={
                    "text": say_text, "font_size": max(18, int(round(48 * scale))), "color": "#FFFFFF",
                    "stroke_color": "#0F0F14", "stroke_width": max(1, int(round(3 * scale))),
                    "align": "center", "valign": "center", "layout_role": "caption",
                    "padding": max(6, int(round(12 * scale))),
                    "speaker": ln.get("who"),
                },
            ))
        if voice_assets and idx in voice_assets and voice_assets[idx]:
            v_id = "stickman-voice-%02d" % idx
            assets[v_id] = os.path.abspath(voice_assets[idx])
            voice_clips.append(Clip(
                asset_id=v_id, start=t0, duration=max(0.05, float(ln.get("_dur", t1 - t0))),
                id="voice-%02d" % idx,
                metadata={"media_type": "audio", "speaker": ln.get("who"), "scene_index": idx},
            ))

    card_dur = float(skit.get("_card", 0.0))
    if endcard_asset and card_dur > 0:
        end_id = "stickman-endcard"
        assets[end_id] = os.path.abspath(endcard_asset)
        visual_clips.append(Clip(
            asset_id=end_id, start=float(skit.get("_end_lines", visual_clips[-1].end)),
            duration=card_dur, id="scene-endcard", width=width, height=height,
            transition_in=TransitionKind.FADE,
            metadata={"skill": "stickman", "scene_index": len(lines), "media_type": "image", "role": "endcard"},
        ))

    tracks: List[Track] = [
        Track(TrackKind.VIDEO if any(c.metadata.get("media_type") == "video" for c in visual_clips) else TrackKind.IMAGE,
              "Stickman scenes", visual_clips, id="stickman-scenes-track"),
        Track(TrackKind.TEXT, "Stickman captions", caption_clips, id="stickman-captions-track"),
    ]
    if voice_clips:
        tracks.append(Track(TrackKind.VOICE, "Stickman voice lines", voice_clips, id="stickman-voice-track"))
    if music_path:
        assets["stickman-music"] = os.path.abspath(music_path)
        total_dur = max(c.end for c in visual_clips)
        tracks.append(Track(TrackKind.MUSIC, "Stickman music", [
            Clip("stickman-music", 0.0, total_dur, gain_db=-12.0,
                 metadata={"media_type": "audio", "duck_under_voice": True})
        ], id="stickman-music-track"))
    if sfx_events:
        sfx_clips = []
        for si, ev in enumerate(sfx_events):
            sid = "stickman-sfx-%02d" % si
            assets[sid] = os.path.abspath(ev["path"])
            sfx_clips.append(Clip(
                sid, float(ev["start"]), float(ev["duration"]),
                gain_db=float(ev.get("gain_db", -3.0)), id="sfx-%02d" % si,
                metadata={"media_type": "audio", "sfx_name": ev.get("name", "sfx")},
            ))
        tracks.append(Track(TrackKind.SOUND_EFFECTS, "Stickman SFX", sfx_clips, id="stickman-sfx-track"))

    project = Project(
        name=str(skit.get("title") or "stickman-scene-timeline"),
        width=width, height=height, fps=float(fps), tracks=tracks,
        metadata={"skill": "stickman", "adapter": "scene-level-v1", "audio_preserved": bool(voice_clips)},
    ).require_valid()
    return project, assets


def beats_to_scene_project(
    skill: str,
    story: Dict[str, Any],
    scene_assets: Mapping[int, str],
    voice_assets: Optional[Mapping[int, str]] = None,
    music_path: Optional[str] = None,
    sfx_events: Optional[List[Dict[str, Any]]] = None,
    endcard_asset: Optional[str] = None,
    width: int = 1080,
    height: int = 1920,
    fps: float = 30.0,
) -> Tuple[Project, Dict[str, str]]:
    """Shared scene-level adapter for beat-based skills (mony and mapdocs)."""
    states = story.get("_states") or story.get("beats") or []
    if not states:
        raise ValidationError("%s story has no beats to adapt" % skill)
    visual_clips: List[Clip] = []
    title_clips: List[Clip] = []
    caption_clips: List[Clip] = []
    voice_clips: List[Clip] = []
    assets: Dict[str, str] = {}
    t_cursor = 0.0
    scale = min(width, height) / 1080.0
    pad_x = max(16, int(round(64 * scale)))

    for idx, beat in enumerate(states):
        if idx not in scene_assets:
            raise ValidationError("Missing scene visual asset for %s beat %d" % (skill, idx))
        asset_id = "%s-beat-%02d" % (skill, idx)
        assets[asset_id] = os.path.abspath(scene_assets[idx])
        start = float(beat.get("t0", t_cursor))
        dur = max(0.1, float(beat.get("dur", 3.0)))
        t_cursor = start + dur
        is_video = Path(assets[asset_id]).suffix.lower() in (".mp4", ".mov", ".webm", ".mkv")
        visual_clips.append(Clip(
            asset_id=asset_id, start=start, duration=dur, id="beat-%02d" % idx,
            width=width, height=height,
            camera_move=CameraMove.PUSH_IN if idx % 2 == 0 else CameraMove.PARALLAX,
            transition_in=TransitionKind.CROSS_DISSOLVE if idx > 0 else TransitionKind.FADE,
            metadata={
                "skill": skill, "scene_index": idx,
                "media_type": "video" if is_video else "image", "fit_mode": "cover",
            },
        ))
        title_raw = beat.get("title")
        title_text = " ".join(title_raw) if isinstance(title_raw, list) else str(title_raw or "")
        title_clean = title_text.replace("*", "").replace("^", "").replace("_", "").replace("~", "").strip()
        if title_clean:
            title_h = int(round(height * 0.18))
            title_font = max(16, min(int(round(48 * scale)), int(round(title_h / max(2.2, len(title_clean) / 18.0 * 1.4)))))
            title_clips.append(Clip(
                asset_id="", start=start, duration=dur, id="title-%02d" % idx,
                x=pad_x, y=int(height * 0.08), width=max(120, width - pad_x * 2), height=title_h, z_index=25,
                transition_in=TransitionKind.FADE,
                metadata={
                    "text": title_clean, "font_size": title_font, "color": "#FFFFFF",
                    "stroke_color": "#0A101C", "stroke_width": max(1, int(round(3 * scale))),
                    "padding": max(6, int(round(12 * scale))),
                    "align": "center", "valign": "center", "layout_role": "headline",
                },
            ))
        say_text = str(beat.get("say", "")).replace("*", "").replace("^", "").replace("_", "").replace("~", "").strip()
        if say_text:
            cap_h = int(round(height * 0.22))
            cap_lines_est = max(1, int(round(len(say_text) / 24.0 + 0.49)))
            cap_font = max(14, min(int(round(38 * scale)), int(round(cap_h / (cap_lines_est * 1.9 + 0.8)))))
            caption_clips.append(Clip(
                asset_id="", start=start, duration=dur, id="caption-%02d" % idx,
                x=pad_x, y=int(height * 0.70), width=max(120, width - pad_x * 2), height=cap_h, z_index=30,
                metadata={
                    "text": say_text, "font_size": cap_font, "color": "#FFFFFF",
                    "stroke_color": "#0A101C", "stroke_width": max(1, int(round(2 * scale))),
                    "align": "center", "valign": "center", "layout_role": "caption",
                    "background": "#0B101CA8", "padding": max(6, int(round(14 * scale))),
                },
            ))
        if voice_assets and idx in voice_assets and voice_assets[idx]:
            v_id = "%s-voice-%02d" % (skill, idx)
            assets[v_id] = os.path.abspath(voice_assets[idx])
            v_offset = 0.25
            v_dur = max(0.05, float(beat.get("_speech_dur", max(0.1, dur - 0.3))))
            voice_clips.append(Clip(
                asset_id=v_id, start=start + v_offset, duration=min(v_dur, dur),
                id="voice-%02d" % idx,
                metadata={"media_type": "audio", "scene_index": idx},
            ))

    card_dur = float(story.get("_card", 0.0))
    if endcard_asset and card_dur > 0:
        end_id = "%s-endcard" % skill
        assets[end_id] = os.path.abspath(endcard_asset)
        visual_clips.append(Clip(
            asset_id=end_id, start=float(story.get("_end_beats", t_cursor)),
            duration=card_dur, id="beat-endcard", width=width, height=height,
            transition_in=TransitionKind.FADE,
            metadata={"skill": skill, "scene_index": len(states), "media_type": "image", "role": "endcard"},
        ))

    tracks: List[Track] = [
        Track(TrackKind.VIDEO if any(c.metadata.get("media_type") == "video" for c in visual_clips) else TrackKind.IMAGE,
              "%s scenes" % skill, visual_clips, id="%s-scenes-track" % skill),
    ]
    if title_clips:
        tracks.append(Track(TrackKind.TEXT, "%s titles" % skill, title_clips, id="%s-titles-track" % skill))
    if caption_clips:
        tracks.append(Track(TrackKind.TEXT, "%s captions" % skill, caption_clips, id="%s-captions-track" % skill))
    if voice_clips:
        tracks.append(Track(TrackKind.VOICE, "%s voiceover" % skill, voice_clips, id="%s-voice-track" % skill))
    if music_path:
        m_id = "%s-music" % skill
        assets[m_id] = os.path.abspath(music_path)
        total_dur = max(c.end for c in visual_clips)
        tracks.append(Track(TrackKind.MUSIC, "%s music" % skill, [
            Clip(m_id, 0.0, total_dur, gain_db=-11.0,
                 metadata={"media_type": "audio", "duck_under_voice": True})
        ], id="%s-music-track" % skill))
    if sfx_events:
        sfx_clips = []
        for si, ev in enumerate(sfx_events):
            sid = "%s-sfx-%02d" % (skill, si)
            assets[sid] = os.path.abspath(ev["path"])
            sfx_clips.append(Clip(
                sid, float(ev["start"]), float(ev["duration"]),
                gain_db=float(ev.get("gain_db", -3.0)), id="sfx-%02d" % si,
                metadata={"media_type": "audio", "sfx_name": ev.get("name", "sfx")},
            ))
        tracks.append(Track(TrackKind.SOUND_EFFECTS, "%s SFX" % skill, sfx_clips, id="%s-sfx-track" % skill))

    project = Project(
        name=str(story.get("title") or "%s-scene-timeline" % skill),
        width=width, height=height, fps=float(fps), tracks=tracks,
        metadata={"skill": skill, "adapter": "scene-level-v1", "audio_preserved": bool(voice_clips)},
    ).require_valid()
    return project, assets


def mony_to_scene_project(story, scene_assets, voice_assets=None, **kwargs):
    return beats_to_scene_project("mony", story, scene_assets, voice_assets=voice_assets, **kwargs)


def mapdocs_to_scene_project(story, scene_assets, voice_assets=None, **kwargs):
    return beats_to_scene_project("mapdocs", story, scene_assets, voice_assets=voice_assets, **kwargs)


def _strip_tokens(text: str) -> str:
    return text.replace("*", "").replace("^", "").replace("_", "").replace("~", "").strip()


def ad_studio_commercial_project(
    ad: Dict[str, Any],
    profile_name: str = "9:16",
    background_image: Optional[str] = None,
    logo_path: Optional[str] = None,
    voice_path: Optional[str] = None,
    music_path: Optional[str] = None,
    scene_duration: float = 2.4,
    fps: float = 30.0,
) -> Tuple[Project, Dict[str, str]]:
    """Convert an Ad Studio spec into a 7-scene editable commercial timeline.

    Scenes: hook -> product -> details -> benefits -> offer -> cta -> brand_end.
    All headlines, prices, badges, CTAs, contact numbers, and logos are placed as
    exact native local timeline layers rather than relying on generative video text.
    """
    profile = get_export_profile(profile_name)
    W, H = profile.width, profile.height
    assets: Dict[str, str] = {}
    bg_path = background_image or ad.get("_resolved_image")
    if not bg_path and ad.get("image"):
        base_dir = Path(ad.get("_dir") or ".")
        cand = Path(str(ad["image"]))
        for option in (cand, base_dir / cand, Path(__file__).resolve().parents[1] / "ad-studio" / cand):
            if option.is_file():
                bg_path = str(option.resolve())
                break
    lg_path = logo_path or ad.get("_resolved_logo")
    if not lg_path and ad.get("logo"):
        base_dir = Path(ad.get("_dir") or ".")
        cand = Path(str(ad["logo"]))
        for option in (cand, base_dir / cand, Path(__file__).resolve().parents[1] / "ad-studio" / cand):
            if option.is_file():
                lg_path = str(option.resolve())
                break

    if bg_path and os.path.isfile(bg_path):
        assets["ad-product-photo"] = os.path.abspath(bg_path)
    if lg_path and os.path.isfile(lg_path):
        assets["ad-logo"] = os.path.abspath(lg_path)

    custom_scenes = ad.get("scenes")
    if isinstance(custom_scenes, list) and custom_scenes:
        scene_defs = custom_scenes
    else:
        raw_hl = ad.get("headline") or [ad.get("brand_name") or "عرض مميز"]
        headline = _strip_tokens(" ".join(raw_hl) if isinstance(raw_hl, list) else str(raw_hl))
        sub = _strip_tokens(str(ad.get("subheadline") or ad.get("slogan") or ""))
        features = [_strip_tokens(str(f)) for f in (ad.get("features") or [])[:4]]
        price_str = " | ".join(
            part for part in (
                str(ad.get("price") or "").strip(),
                ("بدلاً من " + str(ad["old_price"]).strip()) if ad.get("old_price") else "",
            ) if part
        )
        scene_defs = [
            {"role": "hook", "title": ad.get("eyebrow") or headline, "subtitle": sub,
             "duration": scene_duration, "camera": CameraMove.WHIP_PAN.value, "transition": TransitionKind.WHIP.value},
            {"role": "product", "title": headline, "subtitle": ad.get("brand_name") or "",
             "duration": scene_duration, "camera": CameraMove.ORBIT.value, "transition": TransitionKind.SEAMLESS_ZOOM.value},
            {"role": "details", "title": sub or headline, "subtitle": features[0] if features else "",
             "duration": scene_duration, "camera": CameraMove.RACK_FOCUS.value, "transition": TransitionKind.FOCUS.value},
            {"role": "benefits", "title": "المزايا الأساسية", "subtitle": "\n".join(features[:3]) if features else sub,
             "duration": scene_duration + 0.4, "camera": CameraMove.PARALLAX.value, "transition": TransitionKind.MASK_REVEAL.value},
            {"role": "offer", "title": ad.get("badge") or "عرض لفترة محدودة", "subtitle": price_str or headline,
             "duration": scene_duration, "camera": CameraMove.PUSH_IN.value, "transition": TransitionKind.LIGHT_SWEEP.value},
            {"role": "cta", "title": ad.get("cta") or "اطلب الآن",
             "subtitle": " • ".join(str(x) for x in (ad.get("phone"), ad.get("website"), ad.get("contact")) if x),
             "duration": scene_duration, "camera": CameraMove.TRACKING.value, "transition": TransitionKind.MOTION_BLUR.value},
            {"role": "brand_end", "title": ad.get("brand_name") or ad.get("brand_en") or "Brand",
             "subtitle": ad.get("slogan") or ad.get("contact") or ad.get("website") or "",
             "duration": scene_duration, "camera": CameraMove.PULL_OUT.value, "transition": TransitionKind.FADE.value},
        ]

    bg_clips: List[Clip] = []
    text_clips: List[Clip] = []
    sub_clips: List[Clip] = []
    logo_clips: List[Clip] = []
    t_cursor = 0.0
    scale = min(W, H) / 1080.0
    accent_hex = "#ECBA38"

    for idx, sc in enumerate(scene_defs):
        dur = max(0.4, float(sc.get("duration", scene_duration)))
        cam = CameraMove(sc.get("camera", CameraMove.PUSH_IN.value))
        trans = TransitionKind(sc.get("transition", TransitionKind.CROSS_DISSOLVE.value))
        role = str(sc.get("role", "scene_%d" % idx))
        if "ad-product-photo" in assets:
            bg_clips.append(Clip(
                asset_id="ad-product-photo", start=t_cursor, duration=dur, id="ad-bg-%02d" % idx,
                width=W, height=H, opacity=0.88 if role in ("benefits", "offer", "cta") else 1.0,
                camera_move=cam, transition_in=trans,
                transition_out=TransitionKind.FADE if idx == len(scene_defs) - 1 else TransitionKind.NONE,
                metadata={"fit_mode": "cover", "layout_role": "background", "scene_role": role},
            ))
        title = _strip_tokens(str(sc.get("title") or ""))
        if title:
            box_w = profile.safe_width
            box_h = int(round(H * (0.20 if role != "brand_end" else 0.16)))
            box_y = int(round(H * (0.14 if role != "brand_end" else 0.44)))
            text_clips.append(Clip(
                asset_id="", start=t_cursor, duration=dur, id="ad-title-%02d" % idx,
                x=float(profile.safe_left), y=float(box_y), width=float(box_w), height=float(box_h),
                z_index=25, transition_in=TransitionKind.FADE,
                keyframes={"y": [Keyframe(0.0, float(box_y + 24)), Keyframe(min(0.35, dur * 0.4), float(box_y), "ease_in_out")]},
                metadata={
                    "text": title,
                    "font_size": max(28, int(round((62 if role in ("hook", "offer", "cta") else 52) * scale))),
                    "color": accent_hex if role in ("offer", "cta") else "#FFFFFF",
                    "stroke_color": "#090D16", "stroke_width": 4,
                    "align": "center", "valign": "center",
                    "background": "#0B101C99", "padding": 20,
                    "layout_role": "headline" if role != "cta" else "cta",
                    "scene_role": role,
                },
            ))
        subtitle = _strip_tokens(str(sc.get("subtitle") or ""))
        if subtitle:
            sub_h = int(round(H * 0.20))
            sub_y = int(round(H - profile.safe_bottom - sub_h))
            sub_clips.append(Clip(
                asset_id="", start=t_cursor, duration=dur, id="ad-sub-%02d" % idx,
                x=float(profile.safe_left), y=float(sub_y), width=float(profile.safe_width), height=float(sub_h),
                z_index=26, transition_in=TransitionKind.FADE,
                metadata={
                    "text": subtitle,
                    "font_size": max(22, int(round(36 * scale))),
                    "color": "#FFFFFF",
                    "stroke_color": "#090D16", "stroke_width": 2,
                    "align": "center", "valign": "center",
                    "background": "#0B101CBB", "padding": 18,
                    "layout_role": "price" if role == "offer" else "caption",
                    "scene_role": role,
                },
            ))
        t_cursor += dur

    if "ad-logo" in assets:
        lw = int(round(W * profile.max_logo_width_ratio * 0.85))
        lh = int(round(lw * 0.55))
        logo_clips.append(Clip(
            asset_id="ad-logo", start=0.0, duration=t_cursor, id="ad-logo-layer",
            x=0.0, y=0.0, width=float(lw), height=float(lh), z_index=40,
            metadata={"anchor": "top_right", "margin": profile.logo_margin, "layout_role": "logo"},
        ))

    tracks: List[Track] = []
    if bg_clips:
        tracks.append(Track(TrackKind.IMAGE, "Product scenes", bg_clips, id="ad-bg-track"))
    if text_clips:
        tracks.append(Track(TrackKind.TEXT, "Primary copy", text_clips, id="ad-title-track"))
    if sub_clips:
        tracks.append(Track(TrackKind.TEXT, "Details / Offer / CTA", sub_clips, id="ad-sub-track"))
    if logo_clips:
        tracks.append(Track(TrackKind.LOGO, "Brand logo", logo_clips, id="ad-logo-track"))
    if voice_path:
        assets["ad-voice"] = os.path.abspath(voice_path)
        tracks.append(Track(TrackKind.VOICE, "Voiceover", [
            Clip("ad-voice", 0.0, t_cursor, metadata={"media_type": "audio"})
        ], id="ad-voice-track"))
    if music_path:
        assets["ad-music"] = os.path.abspath(music_path)
        tracks.append(Track(TrackKind.MUSIC, "Music bed", [
            Clip("ad-music", 0.0, t_cursor, gain_db=-10.0,
                 metadata={"media_type": "audio", "duck_under_voice": True})
        ], id="ad-music-track"))

    project = Project(
        name="Ad commercial: %s" % (ad.get("name") or ad.get("brand_name") or "ad"),
        width=W, height=H, fps=float(fps), tracks=tracks,
        metadata={
            "skill": "ad-studio",
            "adapter": "multi-scene-commercial-v1",
            "scene_count": len(scene_defs),
            "export_profile_source": profile.name,
            "native_text_layers_only": True,
        },
    ).require_valid()
    return project, assets


def parking_to_scene_project(
    cfg: Dict[str, Any],
    phases: List[Dict[str, Any]],
    scene_assets: Mapping[int, str],
    voice_assets: Optional[Mapping[int, str]] = None,
    music_path: Optional[str] = None,
    width: int = 1080,
    height: int = 1920,
    fps: float = 30.0,
) -> Tuple[Project, Dict[str, str]]:
    """Build an editable scene-level Timeline Project from a parking tutorial lesson."""
    if not phases:
        raise ValidationError("parking lesson has no phases to adapt")
    scale = min(width, height) / 1080.0
    pad_x = max(20, int(round(64 * scale)))
    visual_clips: List[Clip] = []
    pill_clips: List[Clip] = []
    caption_clips: List[Clip] = []
    voice_clips: List[Clip] = []
    assets: Dict[str, str] = {}

    for idx, ph in enumerate(phases):
        if idx not in scene_assets:
            raise ValidationError("Missing scene asset for parking phase %d" % idx)
        asset_id = "parking-phase-%02d" % idx
        assets[asset_id] = os.path.abspath(scene_assets[idx])
        start = float(ph.get("t0", 0.0))
        dur = max(0.1, float(ph.get("dur", 1.5)))
        kind = str(ph.get("kind", "step"))
        is_video = Path(assets[asset_id]).suffix.lower() in (".mp4", ".mov", ".webm", ".mkv")
        visual_clips.append(Clip(
            asset_id=asset_id, start=start, duration=dur, id="phase-%02d" % idx,
            width=width, height=height,
            camera_move=(CameraMove.STATIC if kind in ("wrong_hit", "done", "card") else CameraMove.PUSH_IN),
            transition_in=(
                TransitionKind.WHIP if kind == "rewind" else (
                    TransitionKind.FADE if kind == "card" else TransitionKind.NONE
                )
            ),
            metadata={
                "skill": "parking-tutorial", "scene_index": idx, "phase_kind": kind,
                "media_type": "video" if is_video else "image", "fit_mode": "cover",
            },
        ))
        pill_txt = str(ph.get("pill") or "").strip()
        if pill_txt and kind != "card":
            pill_h = max(36, int(round(64 * scale)))
            pill_clips.append(Clip(
                asset_id="", start=start, duration=dur, id="pill-%02d" % idx,
                x=pad_x, y=int(round(height * 0.055)), width=max(120, int(round(width * 0.48))),
                height=pill_h, z_index=25,
                metadata={
                    "text": pill_txt,
                    "font_size": max(14, int(round(30 * scale))),
                    "color": "#0B0E1A",
                    "background": (
                        "#FF4646FF" if kind in ("wrong_drive", "wrong_hit") else (
                            "#3DDC84FF" if kind == "done" else (
                                "#6EA0FFFF" if kind == "rewind" else "#FFD43BFF"
                            )
                        )
                    ),
                    "padding": max(6, int(round(10 * scale))),
                    "align": "center", "valign": "center", "layout_role": "eyebrow",
                },
            ))
        raw_txt = _strip_tokens(str(ph.get("text") or ""))
        if raw_txt and kind != "card":
            cap_h = int(round(height * 0.17))
            cap_lines_est = max(1, int(round(len(raw_txt) / 24.0 + 0.49)))
            cap_font = max(14, min(int(round(40 * scale)), int(round(cap_h / (cap_lines_est * 1.9 + 0.8)))))
            caption_clips.append(Clip(
                asset_id="", start=start, duration=dur, id="caption-%02d" % idx,
                x=pad_x, y=int(round(height * 0.77)), width=max(120, width - pad_x * 2),
                height=cap_h, z_index=30,
                metadata={
                    "text": raw_txt,
                    "font_size": cap_font,
                    "color": "#FFFFFF",
                    "stroke_color": "#0B0E1A", "stroke_width": max(1, int(round(3 * scale))),
                    "background": "#0E101ACC", "padding": max(6, int(round(14 * scale))),
                    "align": "center", "valign": "center", "layout_role": "caption",
                },
            ))
        if voice_assets and idx in voice_assets and voice_assets[idx]:
            vid = "parking-voice-%02d" % idx
            assets[vid] = os.path.abspath(voice_assets[idx])
            voice_clips.append(Clip(
                asset_id=vid, start=start + 0.1, duration=max(0.05, min(dur, float(ph.get("voice_dur", dur)))),
                id="voice-%02d" % idx,
                metadata={"media_type": "audio", "scene_index": idx, "phase_kind": kind},
            ))

    tracks: List[Track] = [
        Track(TrackKind.VIDEO if any(c.metadata.get("media_type") == "video" for c in visual_clips) else TrackKind.IMAGE,
              "Parking scenes", visual_clips, id="parking-scenes-track"),
    ]
    if pill_clips:
        tracks.append(Track(TrackKind.TEXT, "Parking step badges", pill_clips, id="parking-pills-track"))
    if caption_clips:
        tracks.append(Track(TrackKind.TEXT, "Parking captions", caption_clips, id="parking-captions-track"))
    if voice_clips:
        tracks.append(Track(TrackKind.VOICE, "Parking voiceover", voice_clips, id="parking-voice-track"))
    if music_path:
        assets["parking-music"] = os.path.abspath(music_path)
        total_dur = max(c.end for c in visual_clips)
        tracks.append(Track(TrackKind.MUSIC, "Parking music", [
            Clip("parking-music", 0.0, total_dur, gain_db=-14.0,
                 metadata={"media_type": "audio", "duck_under_voice": True})
        ], id="parking-music-track"))

    project = Project(
        name=str(cfg.get("title") or "parking-tutorial"),
        width=width, height=height, fps=float(fps), tracks=tracks,
        metadata={
            "skill": "parking-tutorial",
            "adapter": "scene-level-v1",
            "method": cfg.get("method", "reverse_bay"),
            "audio_preserved": bool(voice_clips),
        },
    ).require_valid()
    return project, assets


def animated_ad_2d_to_scene_project(
    pack: Dict[str, Any],
    scene_assets: Mapping[int, str],
    voice_assets: Optional[Mapping[int, str]] = None,
    logo_path: Optional[str] = None,
    music_path: Optional[str] = None,
    endcard_asset: Optional[str] = None,
    profile_name: str = "9:16",
    width: Optional[int] = None,
    height: Optional[int] = None,
    fps: float = 30.0,
    pro_style: bool = False,
) -> Tuple[Project, Dict[str, str]]:
    """Build an editable scene-level Timeline Project from a 2D Animated Ad production pack."""
    profile = get_export_profile(profile_name)
    W = int(width or profile.width)
    H = int(height or profile.height)
    scale = min(W, H) / 1080.0
    pad_x = max(20, int(round(profile.safe_left * scale)))
    scenes = pack.get("scenes") or []
    if not scenes:
        raise ValidationError("2D animated ad pack has no scenes to adapt")

    visual_clips: List[Clip] = []
    headline_clips: List[Clip] = []
    caption_clips: List[Clip] = []
    voice_clips: List[Clip] = []
    logo_clips: List[Clip] = []
    assets: Dict[str, str] = {}
    accent_hex = str((pack.get("visual_bible") or {}).get("palette", {}).get("accent") or "#ECBA38")

    for idx, sc in enumerate(scenes):
        if idx not in scene_assets:
            raise ValidationError("Missing scene visual asset for 2D ad scene %d" % idx)
        aid = "ad2d-scene-%02d" % idx
        assets[aid] = os.path.abspath(scene_assets[idx])
        start = float(sc["start"])
        dur = max(0.1, float(sc["end"]) - start)
        is_video = Path(assets[aid]).suffix.lower() in (".mp4", ".mov", ".webm", ".mkv")
        cam_val = sc.get("timeline_camera_move", CameraMove.PUSH_IN.value)
        trans_val = sc.get("timeline_transition_in", TransitionKind.CROSS_DISSOLVE.value)
        try:
            cam = CameraMove(cam_val)
        except ValueError:
            cam = CameraMove.PUSH_IN
        try:
            trans = TransitionKind(trans_val)
        except ValueError:
            trans = TransitionKind.CROSS_DISSOLVE
        visual_clips.append(Clip(
            asset_id=aid, start=start, duration=dur, id="ad2d-shot-%02d" % idx,
            width=W, height=H, camera_move=cam, transition_in=trans,
            metadata={
                "skill": "animated-ad-2d", "scene_index": idx, "beat_role": sc.get("role", "scene"),
                "media_type": "video" if is_video else "image", "fit_mode": "cover",
            },
        ))
        on_screen = _strip_tokens(str(sc.get("on_screen_text") or ""))
        if on_screen:
            hl_h = int(round(H * 0.15))
            hl_lines_est = max(1, int(round(len(on_screen) / 22.0 + 0.49)))
            hl_font = max(14, min(int(round(48 * scale)), int(round(hl_h / (hl_lines_est * 2.0 + 0.8)))))
            hl_meta: Dict[str, Any] = {
                "text": on_screen, "font_size": hl_font,
                "color": accent_hex if sc.get("role") in ("offer", "cta") else "#FFFFFF",
                "stroke_color": "#090D16", "stroke_width": max(1, int(round(3 * scale))),
                "background": "#0B101C99", "padding": max(6, int(round(12 * scale))),
                "align": "center", "valign": "center",
                "layout_role": "cta" if sc.get("role") == "cta" else "headline",
            }
            if pro_style:
                hl_meta.update({
                    "style": "pill" if sc.get("role") == "cta" else "glass_card",
                    "background": "#121A2CE6" if sc.get("role") != "cta" else "#231A0CE8",
                    "corner_radius": max(12, int(round(28 * scale))),
                    "border_color": accent_hex + "88" if sc.get("role") in ("product", "cta") else "#FFFFFF36",
                    "border_width": max(1, int(round(2 * scale))),
                    "shadow_blur": max(4, int(round(14 * scale))),
                    "shadow_color": "#000000AA",
                    "accent_bar": "top" if sc.get("role") in ("product", "transformation") else "none",
                    "accent_color": accent_hex,
                    "highlight_color": accent_hex,
                    "padding": max(8, int(round(16 * scale))),
                })
            hl_kfs = (
                {"scale": [Keyframe(0.0, 0.92, "ease_out_back"), Keyframe(min(0.28, dur * 0.35), 1.0, "ease_out_cubic")]}
                if pro_style else {}
            )
            headline_clips.append(Clip(
                asset_id="", start=start, duration=dur, id="ad2d-text-%02d" % idx,
                x=pad_x, y=int(round(H * 0.075)), width=max(120, W - pad_x * 2),
                height=hl_h, z_index=25, transition_in=TransitionKind.FADE,
                keyframes=hl_kfs, metadata=hl_meta,
            ))
        vo_text = _strip_tokens(str(sc.get("voiceover") or ""))
        if vo_text:
            cap_h = int(round(H * 0.19))
            cap_lines_est = max(1, int(round(len(vo_text) / 26.0 + 0.49)))
            cap_font = max(14, min(int(round(36 * scale)), int(round(cap_h / (cap_lines_est * 2.0 + 0.8)))))
            cap_meta: Dict[str, Any] = {
                "text": vo_text, "font_size": cap_font, "color": "#FFFFFF",
                "stroke_color": "#090D16", "stroke_width": max(1, int(round(2 * scale))),
                "background": "#0B101CBB", "padding": max(6, int(round(12 * scale))),
                "align": "center", "valign": "center", "layout_role": "caption",
            }
            if pro_style:
                cap_meta.update({
                    "style": "lower_third",
                    "background": "#0C1220E2",
                    "corner_radius": max(10, int(round(22 * scale))),
                    "border_color": "#FFFFFF28",
                    "border_width": max(1, int(round(2 * scale))),
                    "shadow_blur": max(4, int(round(14 * scale))),
                    "shadow_color": "#000000AA",
                    "accent_bar": "right",
                    "accent_bar_width": max(4, int(round(8 * scale))),
                    "accent_color": accent_hex,
                    "highlight_color": accent_hex,
                    "padding": max(8, int(round(18 * scale))),
                })
            caption_clips.append(Clip(
                asset_id="", start=start, duration=dur, id="ad2d-cap-%02d" % idx,
                x=pad_x, y=int(round(H * 0.725)), width=max(120, W - pad_x * 2),
                height=cap_h, z_index=30, metadata=cap_meta,
            ))
        if voice_assets and idx in voice_assets and voice_assets[idx]:
            vid = "ad2d-voice-%02d" % idx
            assets[vid] = os.path.abspath(voice_assets[idx])
            voice_clips.append(Clip(
                asset_id=vid, start=start, duration=max(0.05, min(dur, float(sc.get("voice_dur", dur)))),
                id="ad2d-vo-%02d" % idx,
                metadata={"media_type": "audio", "scene_index": idx},
            ))

    t_end = max(c.end for c in visual_clips)
    endcard_dur = float(pack.get("endcard_duration", 0.0))
    if endcard_asset and endcard_dur > 0:
        assets["ad2d-endcard"] = os.path.abspath(endcard_asset)
        visual_clips.append(Clip(
            asset_id="ad2d-endcard", start=t_end, duration=endcard_dur, id="ad2d-endcard",
            width=W, height=H, transition_in=TransitionKind.FADE,
            metadata={"skill": "animated-ad-2d", "media_type": "image", "role": "endcard"},
        ))
        t_end += endcard_dur

    if logo_path and os.path.isfile(logo_path):
        assets["ad2d-logo"] = os.path.abspath(logo_path)
        lw = max(48, int(round(W * profile.max_logo_width_ratio * 0.78)))
        lh = max(24, int(round(lw * 0.55)))
        logo_clips.append(Clip(
            asset_id="ad2d-logo", start=0.0, duration=t_end, id="ad2d-logo-layer",
            x=0.0, y=0.0, width=float(lw), height=float(lh), z_index=40,
            metadata={"anchor": "top_right", "margin": max(12, int(round(profile.logo_margin * scale))), "layout_role": "logo"},
        ))

    tracks: List[Track] = [
        Track(TrackKind.VIDEO if any(c.metadata.get("media_type") == "video" for c in visual_clips) else TrackKind.IMAGE,
              "2D Ad scenes", visual_clips, id="ad2d-scenes-track"),
    ]
    if headline_clips:
        tracks.append(Track(TrackKind.TEXT, "2D Ad headlines", headline_clips, id="ad2d-headlines-track"))
    if caption_clips:
        tracks.append(Track(TrackKind.TEXT, "2D Ad captions", caption_clips, id="ad2d-captions-track"))
    if logo_clips:
        tracks.append(Track(TrackKind.LOGO, "2D Ad logo", logo_clips, id="ad2d-logo-track"))
    if voice_clips:
        tracks.append(Track(TrackKind.VOICE, "2D Ad voiceover", voice_clips, id="ad2d-voice-track"))
    if music_path:
        assets["ad2d-music"] = os.path.abspath(music_path)
        tracks.append(Track(TrackKind.MUSIC, "2D Ad music", [
            Clip("ad2d-music", 0.0, t_end, gain_db=-11.0,
                 metadata={"media_type": "audio", "duck_under_voice": True})
        ], id="ad2d-music-track"))

    project = Project(
        name=str(pack.get("title") or pack.get("name") or "2d-animated-ad"),
        width=W, height=H, fps=float(fps), tracks=tracks,
        metadata={
            "skill": "animated-ad-2d",
            "adapter": "scene-level-v1",
            "style": pack.get("style"),
            "framework": pack.get("framework"),
            "export_profile_source": profile.name,
            "native_text_layers_only": True,
            "audio_preserved": bool(voice_clips),
        },
    ).require_valid()
    return project, assets
