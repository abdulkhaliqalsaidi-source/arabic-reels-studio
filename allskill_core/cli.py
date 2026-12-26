"""Command line entry points for shared allSkill services."""

import argparse
import json
import os
import sys

from .assets import AssetManager
from .config import CoreConfig
from .director import ProductionBrief, ShotPlanner
from .errors import AllSkillError
from .io import load_json
from .jobs import TaskStore
from .providers.manager import ProviderManager
from .providers.gemini import GoogleGeminiDirector
from .quality import inspect_audio, inspect_image, inspect_video, write_report
from .rendering import TimelineRenderer
from .schema_validation import validate_skill_document
from .service import GenerationService
from .timeline import TrackKind, project_from_dict
from .types import ImageRequest, VideoRequest


def _json(value):
    print(json.dumps(value, ensure_ascii=False, indent=2, default=lambda item: getattr(item, "value", str(item))))


def build_parser():
    parser = argparse.ArgumentParser(prog="allskill", description="Shared allSkill provider, timeline, asset, and QC tools")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("providers", help="show providers configured by environment (does not call providers)")

    director = sub.add_parser("director-plan", help="create a storyboard with offline rules or explicit Gemini API call")
    director.add_argument("--provider", required=True, choices=("offline", "google-gemini"))
    director.add_argument("--idea", required=True)
    director.add_argument("--skill", required=True)
    director.add_argument("--audience", required=True)
    director.add_argument("--goal", required=True)
    director.add_argument("--style", required=True)
    director.add_argument("--duration", required=True, type=float)
    director.add_argument("--ratio", default="9:16")
    director.add_argument("--language", default="ar")
    director.add_argument("--script-line", action="append", default=[])
    director.add_argument("--visual-bible", help="optional JSON object file")
    director.add_argument("--model")

    video = sub.add_parser("video-submit", help="explicitly submit one paid video generation task")
    video.add_argument("--provider", required=True, choices=("runway", "google-veo"))
    video.add_argument("--model", required=True)
    video.add_argument("--prompt", required=True)
    video.add_argument("--duration", type=int, default=5)
    video.add_argument("--ratio", default="9:16")
    video.add_argument("--image-uri")
    video.add_argument("--estimate-usd", type=float)
    video.add_argument("--project-id")

    image = sub.add_parser("image-submit", help="explicitly submit one paid image generation task")
    image.add_argument("--provider", required=True, choices=("runway",))
    image.add_argument("--model", required=True)
    image.add_argument("--prompt", required=True)
    image.add_argument("--ratio", default="1:1")
    image.add_argument("--estimate-usd", type=float)
    image.add_argument("--project-id")

    poll = sub.add_parser("task-poll", help="poll a locally stored generation task")
    poll.add_argument("task_id", help="local task id printed by video-submit/image-submit")
    resume = sub.add_parser("task-resume", help="poll locally stored non-terminal tasks")
    resume.add_argument("--project-id")

    timeline = sub.add_parser("timeline-check", help="validate a schema v1 multi-track project")
    timeline.add_argument("project_json")

    skill_check = sub.add_parser("skill-check", help="validate a legacy skill JSON input against its checked-in schema")
    skill_check.add_argument("skill", choices=("stickman", "mony", "mapdocs", "ad-studio", "kids-stories"))
    skill_check.add_argument("spec_json")

    render = sub.add_parser("timeline-render", help="compose local timeline assets into an MP4")
    render.add_argument("project_json")
    render.add_argument("--assets", required=True, help="JSON object mapping asset_id to a local relative path")
    render.add_argument("--asset-root", help="root directory for local assets; defaults to the project file directory")
    render.add_argument("--out", required=True)
    render.add_argument("--background", default="#000000")

    quality = sub.add_parser("qc", help="decode-check an image or video and print a quality report")
    quality.add_argument("media_path")
    quality.add_argument("--report")

    assets = sub.add_parser("asset-manifest", help="hash files and write a local project asset manifest")
    assets.add_argument("root")
    assets.add_argument("paths", nargs="+")
    assets.add_argument("--out", default="assets-manifest.json")

    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    config = CoreConfig.from_env()
    try:
        if args.command == "providers":
            _json(ProviderManager.from_env(config).status())
        elif args.command == "director-plan":
            brief = ProductionBrief(args.idea, args.skill, args.audience, args.goal, args.style,
                                    args.duration, args.ratio, args.language)
            bible = load_json(args.visual_bible) if args.visual_bible else {}
            if not isinstance(bible, dict):
                raise ValueError("visual-bible must be a JSON object")
            if args.provider == "offline":
                storyboard = ShotPlanner().plan(brief, args.script_line, bible)
            else:
                director_service = GoogleGeminiDirector(
                    project=config.google_cloud_project, location=config.google_cloud_location,
                    model=args.model or config.google_gemini_model)
                storyboard = director_service.create_storyboard(brief, args.script_line, bible)
            _json(storyboard.to_dict())
        elif args.command in ("video-submit", "image-submit", "task-poll", "task-resume"):
            providers = ProviderManager.from_env(config)
            store = TaskStore(config.database_path)
            service = GenerationService(providers, store, budget_limit_usd=config.project_budget_usd)
            if args.command == "video-submit":
                request = VideoRequest(args.prompt, args.model, args.duration, args.ratio, args.image_uri,
                                       estimated_cost_usd=args.estimate_usd)
                task = service.submit_video(args.provider, request, args.project_id)
                _json({"local_task_id": task.metadata.get("local_task_id"), "task": task.to_dict()})
            elif args.command == "image-submit":
                request = ImageRequest(args.prompt, args.model, args.ratio,
                                       estimated_cost_usd=args.estimate_usd)
                task = service.submit_image(args.provider, request, args.project_id)
                _json({"local_task_id": task.metadata.get("local_task_id"), "task": task.to_dict()})
            elif args.command == "task-poll":
                _json(service.poll(args.task_id).to_dict())
            else:
                _json([task.to_dict() for task in service.resume(args.project_id)])
        elif args.command == "timeline-check":
            project = project_from_dict(load_json(args.project_json))
            _json({"valid": True, "name": project.name, "duration": project.duration,
                   "tracks": len(project.tracks), "schema_version": project.schema_version})
        elif args.command == "skill-check":
            document = load_json(args.spec_json)
            validate_skill_document(args.skill, document, document_path=args.spec_json)
            _json({"valid": True, "skill": args.skill, "spec": os.path.abspath(args.spec_json)})
        elif args.command == "timeline-render":
            project = project_from_dict(load_json(args.project_json))
            asset_map = load_json(args.assets)
            if not isinstance(asset_map, dict):
                raise ValueError("assets mapping must be a JSON object")
            root = args.asset_root or os.path.dirname(os.path.abspath(args.project_json))
            manager = AssetManager(root)
            asset_paths = {}
            for track in project.tracks:
                if not track.enabled:
                    continue
                for clip in track.clips:
                    is_native_text = (
                        track.kind == TrackKind.TEXT
                        and isinstance(clip.metadata, dict)
                        and isinstance(clip.metadata.get("text"), str)
                        and bool(clip.metadata["text"].strip())
                    )
                    if is_native_text:
                        continue
                    if clip.asset_id not in asset_map:
                        raise ValueError("assets mapping is missing asset_id %s" % clip.asset_id)
                    asset = manager.add(asset_map[clip.asset_id])
                    asset_paths[clip.asset_id] = str(manager.root / asset.path)
            result = TimelineRenderer().render(project, asset_paths, args.out, background=args.background)
            _json({"path": result.path, "quality": result.quality.to_dict()})
            return 1 if result.quality.status == "FAIL" else 0
        elif args.command == "qc":
            ext = os.path.splitext(args.media_path)[1].lower()
            if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                report = inspect_image(args.media_path)
            elif ext in (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma"):
                report = inspect_audio(args.media_path)
            else:
                report = inspect_video(args.media_path)
            if args.report:
                write_report(report, args.report)
            _json(report.to_dict())
            return 1 if report.status == "FAIL" else 0
        elif args.command == "asset-manifest":
            manager = AssetManager(args.root)
            for path in args.paths:
                manager.add(path)
            manager.write_manifest(args.out)
            _json(manager.manifest())
        return 0
    except (AllSkillError, OSError, ValueError, RuntimeError) as exc:
        print("allskill: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
