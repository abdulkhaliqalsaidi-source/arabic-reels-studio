"""Command line entry points for shared allSkill services."""

import argparse
import json
import os
import sys

from .assets import AssetManager
from .color_grading import COLOR_LOOKS, ENCODING_PRESETS
from .config import CoreConfig
from .delivery import build_delivery_bundle
from .director import ProductionBrief, ShotPlanner
from .errors import AllSkillError
from .export_profiles import EXPORT_PROFILES, reframe_project
from .io import load_json, write_json_atomic
from .jobs import TaskStore
from .pipeline import ProductionPipeline
from .preflight import preflight_project, preflight_skill_document
from .providers.gemini import GoogleGeminiDirector
from .providers.manager import ProviderManager
from .quality import generate_contact_sheet, inspect_audio, inspect_image, inspect_video, write_report
from .rendering import TimelineRenderer
from .schema_validation import validate_skill_document
from .service import GenerationService
from .subtitles import SubtitleCue, WordTiming, check_subtitle_safe_zone, write_subtitles
from .timeline import TrackKind, project_from_dict
from .types import ImageRequest, VideoRequest
from .visual_bible import VisualBible


def _json(value):
    print(json.dumps(value, ensure_ascii=False, indent=2, default=lambda item: getattr(item, "value", str(item))))


def _load_asset_map(project, assets_json_path, asset_root_override=None):
    asset_map = load_json(assets_json_path)
    if not isinstance(asset_map, dict):
        raise ValueError("assets mapping must be a JSON object")
    root = asset_root_override or os.path.dirname(os.path.abspath(assets_json_path))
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
    return asset_paths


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
    director.add_argument("--estimate-usd", type=float)
    director.add_argument("--project-id")

    video = sub.add_parser("video-submit", help="explicitly submit one paid video generation task")
    video.add_argument("--provider", required=True, choices=("runway", "google-veo", "kling"))
    video.add_argument("--model", required=True)
    video.add_argument("--prompt", required=True)
    video.add_argument("--duration", type=int, default=5)
    video.add_argument("--ratio", default="9:16")
    video.add_argument("--image-uri")
    video.add_argument("--last-frame-uri")
    video.add_argument("--estimate-usd", type=float)
    video.add_argument("--project-id")
    video.add_argument("--force", action="store_true", help="bypass duplicate-request cache")

    image = sub.add_parser("image-submit", help="explicitly submit one paid image generation task")
    image.add_argument("--provider", required=True, choices=("runway",))
    image.add_argument("--model", required=True)
    image.add_argument("--prompt", required=True)
    image.add_argument("--ratio", default="1:1")
    image.add_argument("--estimate-usd", type=float)
    image.add_argument("--project-id")
    image.add_argument("--force", action="store_true", help="bypass duplicate-request cache")

    poll = sub.add_parser("task-poll", help="poll a locally stored generation task")
    poll.add_argument("task_id", help="local task id printed by video-submit/image-submit")
    resume = sub.add_parser("task-resume", help="poll locally stored non-terminal tasks")
    resume.add_argument("--project-id")

    costs = sub.add_parser("cost-report", help="print estimated vs actual reconciled spend from SQLite task store")
    costs.add_argument("--project-id")

    timeline = sub.add_parser("timeline-check", help="validate a schema v1 multi-track project")
    timeline.add_argument("project_json")

    export_prof = sub.add_parser("export-profile", help="re-layout a schema-v1 project for 9:16, 16:9, 1:1, or 4:5")
    export_prof.add_argument("project_json")
    export_prof.add_argument("--profile", required=True, choices=tuple(EXPORT_PROFILES))
    export_prof.add_argument("--out", required=True)

    skill_check = sub.add_parser("skill-check", help="validate a legacy skill JSON input against its checked-in schema")
    skill_check.add_argument("skill", choices=("stickman", "mony", "mapdocs", "ad-studio", "kids-stories",
                                                "parking-tutorial", "parking-tutorial-video-skill",
                                                "animated-ad-2d", "2d-animated-ad-creator-skill",
                                                "coloring-story-studio"))
    skill_check.add_argument("spec_json")

    preflight = sub.add_parser("preflight", help="run expanded preflight checks on a skill spec or project JSON")
    preflight.add_argument("target", help="path to spec JSON or schema-v1 project JSON")
    preflight.add_argument("--skill", choices=("stickman", "mony", "mapdocs", "ad-studio", "kids-stories",
                                               "parking-tutorial", "parking-tutorial-video-skill",
                                               "animated-ad-2d", "2d-animated-ad-creator-skill",
                                               "coloring-story-studio"))
    preflight.add_argument("--assets", help="assets map JSON (required for project JSON)")
    preflight.add_argument("--asset-dir", help="optional directory to scan for unused files")
    preflight.add_argument("--visual-bible", help="optional Visual Bible JSON")

    render = sub.add_parser("timeline-render", help="compose local timeline assets into an MP4")
    render.add_argument("project_json")
    render.add_argument("--assets", required=True, help="JSON object mapping asset_id to a local relative path")
    render.add_argument("--asset-root", help="root directory for local assets; defaults to the project file directory")
    render.add_argument("--out", required=True)
    render.add_argument("--background", default="#000000")
    render.add_argument("--loudness-target", type=float, help="optional integrated loudness target in LUFS (e.g. -14)")
    render.add_argument("--preset", choices=tuple(ENCODING_PRESETS), help="broadcast encoding preset")
    render.add_argument("--look", choices=tuple(COLOR_LOOKS), help="cinema/commercial color grading look")
    render.add_argument("--lut", help="optional custom .cube 3D LUT file")
    render.add_argument("--hwaccel", action="store_true", help="auto-probe GPU H.264 encoder with libx264 fallback")
    render.add_argument("--progress-bar", action="store_true", help="add animated bottom progress bar")
    render.add_argument("--voice-polish", action="store_true", help="apply broadcast voice EQ/compression to voice track")
    render.add_argument("--auto-sfx", action="store_true", help="synthesize stereo transition SFX on scene cuts")

    quality = sub.add_parser("qc", help="decode-check an image, audio, or video and print a quality report")
    quality.add_argument("media_path")
    quality.add_argument("--report")
    quality.add_argument("--expected-width", type=int)
    quality.add_argument("--expected-height", type=int)
    quality.add_argument("--expected-fps", type=float)
    quality.add_argument("--expected-aspect")
    quality.add_argument("--expected-duration", type=float)
    quality.add_argument("--run-ocr", action="store_true")
    quality.add_argument("--contact-sheet", help="optional output PNG path for scene contact sheet")

    sheet = sub.add_parser("contact-sheet", help="generate a labeled contact sheet PNG from a video")
    sheet.add_argument("video_path")
    sheet.add_argument("--out", required=True)
    sheet.add_argument("--cols", type=int, default=3)
    sheet.add_argument("--thumb-width", type=int, default=320)

    subs = sub.add_parser("subtitles", help="export SRT/VTT from a cues JSON file and run safe-zone checks")
    subs.add_argument("cues_json")
    subs.add_argument("--out", required=True)
    subs.add_argument("--format", choices=("srt", "vtt"))
    subs.add_argument("--profile", default="9:16")
    subs.add_argument("--word-tags", action="store_true")

    assets = sub.add_parser("asset-manifest", help="hash files and write a local project asset manifest")
    assets.add_argument("root")
    assets.add_argument("paths", nargs="+")
    assets.add_argument("--out", default="assets-manifest.json")

    bundle = sub.add_parser("delivery-bundle", help="package video, thumbnail, contact sheet, project, manifest, QC, and cost report")
    bundle.add_argument("project_json")
    bundle.add_argument("--assets", required=True)
    bundle.add_argument("--video", required=True)
    bundle.add_argument("--out-dir", required=True)
    bundle.add_argument("--profile", action="append", default=[])
    bundle.add_argument("--project-id")

    pipe = sub.add_parser("pipeline-run", help="run or resume an offline brief-to-export production pipeline")
    pipe.add_argument("--work-dir", required=True)
    pipe.add_argument("--idea", required=True)
    pipe.add_argument("--skill", required=True)
    pipe.add_argument("--audience", required=True)
    pipe.add_argument("--goal", required=True)
    pipe.add_argument("--style", required=True)
    pipe.add_argument("--duration", required=True, type=float)
    pipe.add_argument("--ratio", default="9:16")
    pipe.add_argument("--language", default="ar")
    pipe.add_argument("--script-line", action="append", default=[])
    pipe.add_argument("--scene-asset", action="append", default=[], help="INDEX=PATH mapping for local scene visuals")
    pipe.add_argument("--audio")
    pipe.add_argument("--profile", action="append", default=[])

    coloring = sub.add_parser(
        "coloring-book",
        help="run Children's Coloring Storybook Studio commands (create, build, export, regenerate-page, ...)",
    )
    coloring.add_argument("coloring_args", nargs=argparse.REMAINDER, help="arguments forwarded to coloring-story-studio CLI")

    create = sub.add_parser(
        "create",
        help="turn a 1-sentence Arabic/English idea into a schema-valid skill JSON spec (and optional rendered MP4)",
    )
    create.add_argument("create_args", nargs=argparse.REMAINDER, help="arguments forwarded to scripts/idea_to_video.py")

    return parser


def main(argv=None):
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv and raw_argv[0] == "create":
        import importlib.util
        from pathlib import Path
        cli_file = Path(__file__).resolve().parents[1] / "scripts" / "idea_to_video.py"
        spec = importlib.util.spec_from_file_location("ars_idea_to_video_cli", str(cli_file))
        if spec is None or spec.loader is None:
            raise RuntimeError("Could not load idea_to_video CLI at %s" % cli_file)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        forwarded = raw_argv[1:]
        if forwarded and forwarded[0] == "--":
            forwarded = forwarded[1:]
        return int(mod.main(forwarded))
    if raw_argv and raw_argv[0] == "coloring-book":
        import importlib.util
        from pathlib import Path
        cli_file = Path(__file__).resolve().parents[1] / "coloring-story-studio" / "engine" / "cli.py"
        spec = importlib.util.spec_from_file_location("coloring_story_studio_cli", str(cli_file))
        if spec is None or spec.loader is None:
            raise RuntimeError("Could not load coloring-story-studio CLI at %s" % cli_file)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        forwarded = raw_argv[1:]
        if forwarded and forwarded[0] == "--":
            forwarded = forwarded[1:]
        return int(mod.main(forwarded))
    args = build_parser().parse_args(raw_argv)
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
                _json(storyboard.to_dict())
            else:
                director_service = GoogleGeminiDirector(
                    project=config.google_cloud_project, location=config.google_cloud_location,
                    model=args.model or config.google_gemini_model)
                store = TaskStore(config.database_path)
                service = GenerationService(ProviderManager.from_env(config), store,
                                            budget_limit_usd=config.project_budget_usd)
                storyboard, local_id = service.submit_storyboard(
                    director_service, brief, args.script_line, bible,
                    project_id=args.project_id, estimated_cost_usd=args.estimate_usd,
                )
                payload = storyboard.to_dict()
                payload["local_task_id"] = local_id
                _json(payload)
        elif args.command in ("video-submit", "image-submit", "task-poll", "task-resume", "cost-report"):
            providers = ProviderManager.from_env(config)
            store = TaskStore(config.database_path)
            service = GenerationService(providers, store, budget_limit_usd=config.project_budget_usd)
            if args.command == "video-submit":
                request = VideoRequest(args.prompt, args.model, args.duration, args.ratio, args.image_uri,
                                       last_frame_uri=args.last_frame_uri,
                                       estimated_cost_usd=args.estimate_usd)
                task = service.submit_video(args.provider, request, args.project_id, force=args.force)
                _json({"local_task_id": task.metadata.get("local_task_id"), "task": task.to_dict()})
            elif args.command == "image-submit":
                request = ImageRequest(args.prompt, args.model, args.ratio,
                                       estimated_cost_usd=args.estimate_usd)
                task = service.submit_image(args.provider, request, args.project_id, force=args.force)
                _json({"local_task_id": task.metadata.get("local_task_id"), "task": task.to_dict()})
            elif args.command == "task-poll":
                _json(service.poll(args.task_id).to_dict())
            elif args.command == "cost-report":
                _json(service.cost_summary(args.project_id))
            else:
                _json([task.to_dict() for task in service.resume(args.project_id)])
        elif args.command == "timeline-check":
            project = project_from_dict(load_json(args.project_json))
            _json({"valid": True, "name": project.name, "duration": project.duration,
                   "tracks": len(project.tracks), "schema_version": project.schema_version})
        elif args.command == "export-profile":
            project = project_from_dict(load_json(args.project_json))
            reframed = reframe_project(project, args.profile)
            write_json_atomic(args.out, reframed.to_dict())
            _json({"profile": args.profile, "width": reframed.width, "height": reframed.height, "out": os.path.abspath(args.out)})
        elif args.command == "skill-check":
            document = load_json(args.spec_json)
            validate_skill_document(args.skill, document, document_path=args.spec_json)
            _json({"valid": True, "skill": args.skill, "spec": os.path.abspath(args.spec_json)})
        elif args.command == "preflight":
            bible = VisualBible.from_dict(load_json(args.visual_bible)) if args.visual_bible else None
            if args.skill:
                report = preflight_skill_document(args.skill, args.target, asset_dir=args.asset_dir, visual_bible=bible)
            else:
                project = project_from_dict(load_json(args.target))
                asset_paths = _load_asset_map(project, args.assets) if args.assets else {}
                report = preflight_project(project, asset_paths, asset_dir=args.asset_dir, visual_bible=bible)
            _json(report.to_dict())
            return 0 if report.passed else 1
        elif args.command == "timeline-render":
            project = project_from_dict(load_json(args.project_json))
            root = args.asset_root or os.path.dirname(os.path.abspath(args.project_json))
            asset_paths = _load_asset_map(project, args.assets, asset_root_override=root)
            if args.auto_sfx:
                from .motion_gfx import build_cut_sfx_track
                sfx_dir = os.path.splitext(os.path.abspath(args.out))[0] + "-sfx"
                sfx_track, sfx_assets = build_cut_sfx_track(project, sfx_dir, stereo=True)
                if sfx_track:
                    project.tracks.append(sfx_track)
                    asset_paths.update(sfx_assets)
            result = TimelineRenderer().render(
                project, asset_paths, args.out, background=args.background,
                loudness_target_lufs=args.loudness_target,
                preset=args.preset, color_look=args.look, lut_path=args.lut,
                hwaccel=bool(args.hwaccel),
                progress_bar={"enabled": True, "position": "bottom"} if args.progress_bar else None,
                voice_polish=bool(args.voice_polish),
            )
            _json({"path": result.path, "quality": result.quality.to_dict()})
            return 1 if result.quality.status == "FAIL" else 0
        elif args.command == "qc":
            ext = os.path.splitext(args.media_path)[1].lower()
            if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                report = inspect_image(args.media_path, args.expected_width, args.expected_height)
            elif ext in (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma"):
                report = inspect_audio(args.media_path)
            else:
                report = inspect_video(
                    args.media_path,
                    expected_width=args.expected_width,
                    expected_height=args.expected_height,
                    expected_fps=args.expected_fps,
                    expected_aspect_ratio=args.expected_aspect,
                    expected_duration=args.expected_duration,
                    run_ocr=args.run_ocr,
                )
                if args.contact_sheet:
                    generate_contact_sheet(args.media_path, args.contact_sheet)
            if args.report:
                write_report(report, args.report)
            _json(report.to_dict())
            return 1 if report.status == "FAIL" else 0
        elif args.command == "contact-sheet":
            out_path = generate_contact_sheet(args.video_path, args.out, cols=args.cols, thumb_width=args.thumb_width)
            _json({"contact_sheet": str(out_path)})
        elif args.command == "subtitles":
            raw = load_json(args.cues_json)
            cues = [
                SubtitleCue(
                    index=int(item.get("index", idx + 1)),
                    start=float(item["start"]),
                    end=float(item["end"]),
                    text=str(item["text"]),
                    speaker=item.get("speaker"),
                    word_timings=[WordTiming(**w) for w in item.get("word_timings", [])],
                ) for idx, item in enumerate(raw)
            ]
            out_path = write_subtitles(cues, args.out, fmt=args.format, include_word_tags=args.word_tags)
            issues = check_subtitle_safe_zone(cues, profile_name=args.profile)
            _json({"out": str(out_path), "cues": len(cues), "safe_zone_issues": issues})
        elif args.command == "asset-manifest":
            manager = AssetManager(args.root)
            for path in args.paths:
                manager.add(path)
            manager.write_manifest(args.out)
            _json(manager.manifest())
        elif args.command == "delivery-bundle":
            project = project_from_dict(load_json(args.project_json))
            asset_paths = _load_asset_map(project, args.assets)
            store = TaskStore(config.database_path) if os.path.isfile(config.database_path) else None
            cost_summary = store.cost_summary(args.project_id) if store else None
            manifest = build_delivery_bundle(
                args.out_dir, project, asset_paths, args.video,
                cost_summary=cost_summary, extra_profiles=args.profile,
            )
            _json(manifest)
        elif args.command == "coloring-book":
            import importlib.util
            from pathlib import Path
            cli_file = Path(__file__).resolve().parents[1] / "coloring-story-studio" / "engine" / "cli.py"
            spec = importlib.util.spec_from_file_location("coloring_story_studio_cli", str(cli_file))
            if spec is None or spec.loader is None:
                raise RuntimeError("Could not load coloring-story-studio CLI at %s" % cli_file)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            forwarded = list(args.coloring_args or [])
            if forwarded and forwarded[0] == "--":
                forwarded = forwarded[1:]
            return int(mod.main(forwarded))
        elif args.command == "pipeline-run":
            brief = ProductionBrief(args.idea, args.skill, args.audience, args.goal, args.style,
                                    args.duration, args.ratio, args.language)
            scene_assets = {}
            for item in args.scene_asset:
                if "=" not in item:
                    raise ValueError("--scene-asset must use INDEX=PATH")
                idx_s, path_s = item.split("=", 1)
                scene_assets[int(idx_s)] = path_s
            pipe = ProductionPipeline(args.work_dir)
            result = pipe.run(
                brief, args.script_line, local_scene_assets=scene_assets,
                audio_path=args.audio, profiles=args.profile,
            )
            _json(result)
        return 0
    except (AllSkillError, OSError, ValueError, RuntimeError) as exc:
        print("allskill: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
