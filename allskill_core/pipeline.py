"""Resumable end-to-end production pipeline from brief to export bundle."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

from .assets import AssetManager
from .delivery import build_delivery_bundle
from .director import ProductionBrief, ShotPlanner, Storyboard
from .errors import AllSkillError, ValidationError
from .io import load_json, write_json_atomic
from .preflight import preflight_project
from .quality import inspect_video
from .rendering import TimelineRenderer
from .subtitles import SubtitleCue, WordTiming
from .timeline import CameraMove, Clip, Project, Track, TrackKind, TransitionKind, project_from_dict
from .types import utc_now
from .visual_bible import VisualBible

PIPELINE_STAGES = (
    "brief",
    "script",
    "storyboard",
    "visual_bible",
    "assets",
    "provider_jobs",
    "timeline",
    "qc",
    "export",
)


@dataclass
class StageRecord:
    name: str
    status: str = "pending"  # pending | completed | failed | skipped
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    error: Optional[str] = None
    artifacts: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


class ProductionPipeline:
    """Persist and resume multi-stage video production locally without re-running completed stages."""

    def __init__(self, work_dir: str, project_id: Optional[str] = None):
        self.work_dir = Path(work_dir).resolve()
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.work_dir / "pipeline-state.json"
        self.project_id = project_id or self.work_dir.name
        self.state = self._load_or_init()

    def _load_or_init(self) -> Dict[str, Any]:
        if self.state_path.is_file():
            data = load_json(str(self.state_path))
            if isinstance(data, dict) and "stages" in data:
                return data
        return {
            "project_id": self.project_id,
            "status": "pending",
            "created_at": utc_now(),
            "updated_at": utc_now(),
            "cost_usd": 0.0,
            "scenes": {},
            "artifacts": {},
            "stages": {name: asdict(StageRecord(name=name)) for name in PIPELINE_STAGES},
        }

    def save(self) -> None:
        self.state["updated_at"] = utc_now()
        write_json_atomic(str(self.state_path), self.state)

    def _mark(self, stage: str, status: str, artifacts: Optional[List[str]] = None,
              error: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None) -> None:
        rec = self.state["stages"][stage]
        if status == "running":
            rec["started_at"] = utc_now()
            rec["error"] = None
        else:
            rec["finished_at"] = utc_now()
        rec["status"] = status
        if error is not None:
            rec["error"] = error
        if artifacts is not None:
            rec["artifacts"] = artifacts
        if metadata:
            rec["metadata"].update(metadata)
        self.save()

    def run(
        self,
        brief: ProductionBrief,
        script_lines: List[str],
        visual_bible: Optional[VisualBible] = None,
        local_scene_assets: Optional[Mapping[int, str]] = None,
        audio_path: Optional[str] = None,
        profiles: Optional[List[str]] = None,
        director_fn: Optional[Callable[[ProductionBrief, List[str], Dict[str, Any]], Storyboard]] = None,
        provider_job_fn: Optional[Callable[[Storyboard, VisualBible], Dict[str, Any]]] = None,
        task_store=None,
    ) -> Dict[str, Any]:
        """Run all pending/failed stages offline by default; paid providers only run if explicitly supplied."""
        brief.validate()
        stages = self.state["stages"]

        try:
            # 1. brief
            if stages["brief"]["status"] != "completed":
                brief_path = self.work_dir / "brief.json"
                write_json_atomic(str(brief_path), asdict(brief))
                self.state["artifacts"]["brief"] = str(brief_path)
                self._mark("brief", "completed", [str(brief_path)])

            # 2. script
            if stages["script"]["status"] != "completed":
                clean_lines = [line.strip() for line in script_lines if line and line.strip()]
                if not clean_lines:
                    clean_lines = [brief.idea.strip()]
                script_path = self.work_dir / "script.json"
                write_json_atomic(str(script_path), {"language": brief.language, "lines": clean_lines})
                self.state["artifacts"]["script"] = str(script_path)
                self._mark("script", "completed", [str(script_path)], metadata={"line_count": len(clean_lines)})
            else:
                clean_lines = load_json(self.state["artifacts"]["script"])["lines"]

            # 3. visual_bible (created before storyboard prompt constraints if supplied)
            if stages["visual_bible"]["status"] != "completed":
                bible = visual_bible or VisualBible(
                    name="%s-bible" % self.project_id,
                    style=brief.style,
                    palette={"bg": "#0B101C", "text": "#FFFFFF", "accent": "#ECBA38"},
                )
                bible_errors = bible.validate()
                if bible_errors:
                    raise ValidationError("Invalid Visual Bible: " + "; ".join(bible_errors))
                bible_path = self.work_dir / "visual-bible.json"
                bible.save(str(bible_path))
                self.state["artifacts"]["visual_bible"] = str(bible_path)
                self._mark("visual_bible", "completed", [str(bible_path)])
            else:
                bible = VisualBible.from_dict(load_json(self.state["artifacts"]["visual_bible"]))

            # 4. storyboard
            if stages["storyboard"]["status"] != "completed":
                if director_fn is not None:
                    storyboard = director_fn(brief, clean_lines, bible.to_dict())
                else:
                    storyboard = ShotPlanner().plan(brief, clean_lines, bible.to_dict())
                sb_dict = storyboard.to_dict()
                sb_path = self.work_dir / "storyboard.json"
                write_json_atomic(str(sb_path), sb_dict)
                self.state["artifacts"]["storyboard"] = str(sb_path)
                for shot in storyboard.shots:
                    self.state["scenes"][shot.id] = {
                        "index": shot.index,
                        "status": "planned",
                        "duration_seconds": shot.duration_seconds,
                        "narration": shot.narration,
                        "camera_move": shot.camera_move.value,
                    }
                self._mark("storyboard", "completed", [str(sb_path)],
                           metadata={"shot_count": len(storyboard.shots), "mode": "custom" if director_fn else "offline"})
            else:
                sb_dict = load_json(self.state["artifacts"]["storyboard"])

            # 5. assets (register supplied local assets; fail honestly if none exist when expected)
            if stages["assets"]["status"] != "completed":
                assets_dir = self.work_dir / "assets"
                assets_dir.mkdir(parents=True, exist_ok=True)
                asset_map: Dict[str, str] = {}
                manager = AssetManager(str(self.work_dir))
                for idx, shot in enumerate(sb_dict["shots"]):
                    if local_scene_assets and idx in local_scene_assets:
                        src = Path(local_scene_assets[idx]).resolve()
                        if not src.is_file():
                            raise ValidationError("Scene %d asset does not exist: %s" % (idx, src))
                        asset_map["scene-%02d" % idx] = str(src)
                        self.state["scenes"].setdefault(shot["id"], {})["asset_path"] = str(src)
                        self.state["scenes"][shot["id"]]["status"] = "asset_ready"
                        try:
                            manager.add(str(src), source="local-supplied")
                        except ValidationError:
                            # External absolute asset path outside work_dir stays mapped cleanly.
                            pass
                if audio_path:
                    resolved_audio = Path(audio_path).resolve()
                    if not resolved_audio.is_file():
                        raise ValidationError("Audio asset does not exist: %s" % resolved_audio)
                    asset_map["master-audio"] = str(resolved_audio)
                map_path = self.work_dir / "assets-map.json"
                write_json_atomic(str(map_path), asset_map)
                manifest_path = self.work_dir / "assets-manifest.json"
                write_json_atomic(str(manifest_path), manager.manifest())
                self.state["artifacts"]["assets_map"] = str(map_path)
                self.state["artifacts"]["assets_manifest"] = str(manifest_path)
                self._mark("assets", "completed", [str(map_path), str(manifest_path)],
                           metadata={"registered_assets": len(asset_map)})
            else:
                asset_map = load_json(self.state["artifacts"]["assets_map"])

            # 6. provider_jobs (strictly opt-in; never calls paid APIs automatically)
            if stages["provider_jobs"]["status"] not in ("completed", "skipped"):
                if provider_job_fn is None:
                    self._mark("provider_jobs", "skipped", metadata={"reason": "offline mode; no paid provider invoked"})
                else:
                    sb_obj = ShotPlanner().plan(brief, clean_lines, bible.to_dict())
                    result_meta = provider_job_fn(sb_obj, bible) or {}
                    self.state["cost_usd"] = float(result_meta.get("cost_usd", self.state["cost_usd"]))
                    self._mark("provider_jobs", "completed", metadata=result_meta)

            # 7. timeline
            if stages["timeline"]["status"] != "completed":
                w, h = (1920, 1080) if brief.aspect_ratio == "16:9" else (
                    (1080, 1080) if brief.aspect_ratio == "1:1" else (
                        (1080, 1350) if brief.aspect_ratio == "4:5" else (1080, 1920)
                    )
                )
                visual_clips: List[Clip] = []
                text_clips: List[Clip] = []
                cues: List[SubtitleCue] = []
                t_cursor = 0.0
                for idx, shot in enumerate(sb_dict["shots"]):
                    dur = float(shot["duration_seconds"])
                    asset_id = "scene-%02d" % idx
                    if asset_id in asset_map:
                        ext = Path(asset_map[asset_id]).suffix.lower()
                        is_vid = ext in (".mp4", ".mov", ".webm", ".mkv")
                        visual_clips.append(Clip(
                            asset_id=asset_id, start=t_cursor, duration=dur,
                            id="shot-%02d" % idx, width=w, height=h,
                            camera_move=CameraMove(shot["camera_move"]),
                            transition_in=TransitionKind(shot.get("transition_in", "none")),
                            transition_out=TransitionKind(shot.get("transition_out", "none")),
                            metadata={"media_type": "video" if is_vid else "image", "fit_mode": "cover",
                                      "scene_label": shot.get("shot_type", "scene")},
                        ))
                    text_clips.append(Clip(
                        asset_id="", start=t_cursor, duration=dur, id="cap-%02d" % idx,
                        x=72, y=int(h * 0.72), width=w - 144, height=int(h * 0.16), z_index=20,
                        metadata={
                            "text": shot["narration"],
                            "font_size": max(24, int(min(w, h) * 0.045)),
                            "color": bible.palette.get("text", "#FFFFFF"),
                            "stroke_color": "#000000",
                            "stroke_width": 2,
                            "align": "center",
                            "valign": "center",
                            "layout_role": "caption",
                        },
                    ))
                    cues.append(SubtitleCue(index=idx + 1, start=t_cursor, end=t_cursor + dur, text=shot["narration"]))
                    t_cursor += dur
                tracks = []
                if visual_clips:
                    tracks.append(Track(TrackKind.VIDEO if any(c.metadata.get("media_type") == "video" for c in visual_clips) else TrackKind.IMAGE,
                                        "Scenes", visual_clips, id="scenes-track"))
                tracks.append(Track(TrackKind.TEXT, "Captions", text_clips, id="captions-track"))
                if "master-audio" in asset_map:
                    tracks.append(Track(TrackKind.VOICE, "Audio", [Clip("master-audio", 0.0, t_cursor)], id="audio-track"))
                project = Project(
                    name=self.project_id, width=w, height=h, fps=30.0, tracks=tracks,
                    metadata={"skill": brief.skill, "export_profile_source": brief.aspect_ratio},
                ).require_valid()
                project_path = self.work_dir / "project.json"
                write_json_atomic(str(project_path), project.to_dict())
                cues_path = self.work_dir / "subtitles-cues.json"
                write_json_atomic(str(cues_path), [c.to_dict() for c in cues])
                self.state["artifacts"]["project"] = str(project_path)
                self.state["artifacts"]["subtitles_cues"] = str(cues_path)
                self._mark("timeline", "completed", [str(project_path), str(cues_path)])
            else:
                project = project_from_dict(load_json(self.state["artifacts"]["project"]))
                raw_cues = load_json(self.state["artifacts"]["subtitles_cues"])
                cues = [
                    SubtitleCue(
                        index=int(item["index"]), start=float(item["start"]), end=float(item["end"]),
                        text=item["text"], speaker=item.get("speaker"),
                        word_timings=[WordTiming(**w) for w in item.get("word_timings", [])],
                    ) for item in raw_cues
                ]

            # 8. qc (preflight before rendering)
            if stages["qc"]["status"] != "completed":
                pf = preflight_project(project, asset_map, visual_bible=bible)
                pf_path = self.work_dir / "preflight-report.json"
                write_json_atomic(str(pf_path), pf.to_dict())
                self.state["artifacts"]["preflight"] = str(pf_path)
                if not pf.passed:
                    raise ValidationError("Preflight failed: " + "; ".join(pf.errors))
                self._mark("qc", "completed", [str(pf_path)], metadata={"warnings": len(pf.warnings)})

            # 9. export (delivery bundle with video, thumbnail, contact sheet, SRT/VTT, project, QC, cost)
            if stages["export"]["status"] != "completed":
                bundle_dir = self.work_dir / "export"
                video_out = bundle_dir / "video.mp4"
                render_result = TimelineRenderer().render(
                    project, asset_map, str(video_out),
                    background=bible.palette.get("bg", "#0B101C"),
                )
                scenes = [
                    {"label": shot.get("shot_type", "scene"), "start": sum(float(s["duration_seconds"]) for s in sb_dict["shots"][:i]),
                     "duration": float(shot["duration_seconds"])}
                    for i, shot in enumerate(sb_dict["shots"])
                ]
                cost_summary = task_store.cost_summary(self.project_id) if task_store is not None else None
                bundle = build_delivery_bundle(
                    output_dir=str(bundle_dir),
                    project=project,
                    asset_paths=asset_map,
                    rendered_video=render_result.path,
                    quality_report=render_result.quality,
                    cues=cues,
                    scenes=scenes,
                    cost_summary=cost_summary,
                    extra_profiles=profiles or [],
                    visual_bible=bible,
                )
                self.state["artifacts"]["delivery_manifest"] = str(bundle_dir / "delivery-manifest.json")
                for shot in sb_dict["shots"]:
                    self.state["scenes"].setdefault(shot["id"], {})["status"] = "exported"
                self._mark("export", "completed", list(bundle["artifacts"].values()),
                           metadata={"qc_status": render_result.quality.status})

            self.state["status"] = "completed"
            self.save()
            return self.state
        except Exception as exc:
            # Mark the first incomplete stage as failed so resume restarts cleanly there.
            for name in PIPELINE_STAGES:
                if stages[name]["status"] not in ("completed", "skipped"):
                    self._mark(name, "failed", error=str(exc))
                    break
            self.state["status"] = "failed"
            self.save()
            raise
