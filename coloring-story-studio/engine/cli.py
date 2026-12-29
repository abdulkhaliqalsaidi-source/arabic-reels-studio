#!/usr/bin/env python3
"""Command-line interface for Children's Coloring Storybook Studio (`coloring-story-studio`).

Supports all 13 guided production steps individually as well as end-to-end builds:
  python coloring-story-studio/engine/cli.py build coloring-story-studio/examples/arnoub-forest-adventure-ar.json
  python allskill.py coloring-book build coloring-story-studio/examples/arnoub-forest-adventure-ar.json
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

HERE = Path(__file__).resolve().parent
SKILL_ROOT = HERE.parent
REPO_ROOT = SKILL_ROOT.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SKILL_ROOT) not in sys.path:
    sys.path.insert(0, str(SKILL_ROOT))

from allskill_core.errors import AllSkillError  # noqa: E402
from allskill_core.io import load_json  # noqa: E402
from allskill_core.schema_validation import validate_skill_document  # noqa: E402

from engine.image_pipeline import ColoringImagePipeline  # noqa: E402
from engine.models import (  # noqa: E402
    ACTIVITY_TYPES,
    AGE_GROUPS,
    CharacterProfile,
    ILLUSTRATION_STYLES,
    LayoutConfig,
    PAGE_FORMATS,
    ProviderConfig,
    STORY_CATEGORIES,
    StoryConfig,
    slugify,
)
from engine.project_manager import StorybookProjectManager  # noqa: E402


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2, default=str))


def _stderr_progress(step: str, current: int, total: int, message: str) -> None:
    pct = int(round((current / max(1, total)) * 100))
    print(f"[{step}] ({current}/{total} {pct:3d}%) {message}", file=sys.stderr)


def _load_spec_configs(spec_path: str) -> tuple[StoryConfig, LayoutConfig, ProviderConfig, Optional[str], Dict[str, CharacterProfile]]:
    raw = load_json(spec_path)
    validate_skill_document("coloring-story-studio", raw, document_path=spec_path)
    sc = StoryConfig.from_dict(raw["story_config"])
    lc = LayoutConfig.from_dict(raw.get("layout_config"))
    pc = ProviderConfig.from_dict(raw.get("provider_config"))
    slug = raw.get("slug") or slugify(Path(spec_path).stem, slugify(sc.title, "storybook"))
    chars = {
        cid: CharacterProfile.from_dict({**c, "character_id": c.get("character_id", cid)})
        for cid, c in (raw.get("characters") or {}).items()
    }
    return sc, lc, pc, slug, chars


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="coloring-story-studio",
        description="Children's Coloring Storybook Studio — complete 13-step printable storybook production pipeline",
    )
    parser.add_argument("--quiet", action="store_true", help="suppress progress lines on stderr")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("providers", help="list registered image providers, capabilities, and cost info")

    # STEP 1-2: Create project
    p_create = sub.add_parser("create", help="create a new storybook project from a JSON spec or flags")
    p_create.add_argument("--project-dir", required=True, help="target directory for the independent project")
    p_create.add_argument("--spec", help="optional JSON spec matching schemas/coloring-storybook.schema.json")
    p_create.add_argument("--title", help="story title (when --spec is not given)")
    p_create.add_argument("--language", default="ar", choices=("ar", "en"))
    p_create.add_argument("--age-group", default="6-8", choices=tuple(AGE_GROUPS))
    p_create.add_argument("--category", default="adventure", choices=tuple(STORY_CATEGORIES))
    p_create.add_argument("--pages", type=int, default=8)
    p_create.add_argument("--style", default="classic_coloring_book", choices=tuple(ILLUSTRATION_STYLES))
    p_create.add_argument("--page-format", default="a4_portrait", choices=(*PAGE_FORMATS, "custom"))
    p_create.add_argument("--character", action="append", default=[], help="main character preset key or name (repeatable)")
    p_create.add_argument("--activity", action="append", default=[], choices=tuple(ACTIVITY_TYPES), help="optional educational activity (repeatable)")
    p_create.add_argument("--location", default="")
    p_create.add_argument("--objective", default="")
    p_create.add_argument("--moral", default="")
    p_create.add_argument("--educational-message", default="")
    p_create.add_argument("--provider", default="local-lineart")
    p_create.add_argument("--slug")

    # STEP 3-4: Story
    p_story = sub.add_parser("generate-story", help="generate the age-adapted children's story")
    p_story.add_argument("project_dir")

    p_edit_story = sub.add_parser("edit-story", help="edit title, moral, or a specific story page text")
    p_edit_story.add_argument("project_dir")
    p_edit_story.add_argument("--title")
    p_edit_story.add_argument("--moral")
    p_edit_story.add_argument("--page", type=int, help="1-indexed story page number to edit")
    p_edit_story.add_argument("--text", help="new story text for --page")
    p_edit_story.add_argument("--template", choices=("full_page", "text_above", "text_below", "text_side"))

    p_app_story = sub.add_parser("approve-story", help="mark the story draft as reviewed and approved")
    p_app_story.add_argument("project_dir")

    # STEP 5-6: Characters
    p_chars = sub.add_parser("generate-characters", help="generate and validate Character Bible reference sheets")
    p_chars.add_argument("project_dir")
    p_chars.add_argument("--force", action="store_true")

    p_edit_char = sub.add_parser("edit-character", help="update a character's visual traits or accessories")
    p_edit_char.add_argument("project_dir")
    p_edit_char.add_argument("--id", required=True, dest="character_id")
    p_edit_char.add_argument("--name")
    p_edit_char.add_argument("--clothing")
    p_edit_char.add_argument("--hair-or-fur")
    p_edit_char.add_argument("--instructions")
    p_edit_char.add_argument("--accessory", action="append")

    p_app_chars = sub.add_parser("approve-characters", help="approve character references before storyboarding")
    p_app_chars.add_argument("project_dir")
    p_app_chars.add_argument("--id", action="append", dest="character_ids")

    # STEP 7-8: Storyboard
    p_sb = sub.add_parser("generate-storyboard", help="plan page-by-page scene storyboard and prompts")
    p_sb.add_argument("project_dir")

    p_app_sb = sub.add_parser("approve-storyboard", help="approve storyboard before generating illustrations")
    p_app_sb.add_argument("project_dir")

    # Cost estimate
    p_cost = sub.add_parser("estimate-cost", help="estimate provider cost for pending illustrations")
    p_cost.add_argument("project_dir")

    # STEP 9-10: Illustrations, recovery & single-page editing
    p_ill = sub.add_parser("generate-illustrations", help="generate coloring illustrations page by page")
    p_ill.add_argument("project_dir")
    p_ill.add_argument("--page", type=int, action="append", dest="pages", help="optional specific page number(s)")
    p_ill.add_argument("--force", action="store_true")
    p_ill.add_argument("--skip-approval-check", action="store_true")

    p_resume = sub.add_parser("resume", help="resume interrupted character or illustration generation")
    p_resume.add_argument("project_dir")

    p_regen = sub.add_parser("regenerate-page", help="regenerate a single page without affecting other pages")
    p_regen.add_argument("project_dir")
    p_regen.add_argument("--page", required=True, type=int)
    p_regen.add_argument("--prompt")
    p_regen.add_argument("--composition")
    p_regen.add_argument("--seed", type=int)

    p_replace = sub.add_parser("replace-illustration", help="replace a page illustration with a custom image file")
    p_replace.add_argument("project_dir")
    p_replace.add_argument("--page", required=True, type=int)
    p_replace.add_argument("--image", required=True)

    p_review = sub.add_parser("review-page", help="record manual visual review status for a page")
    p_review.add_argument("project_dir")
    p_review.add_argument("--page", required=True, type=int)
    p_review.add_argument("--status", required=True, choices=("pending_review", "approved", "needs_regeneration"))
    p_review.add_argument("--notes", default="")

    p_reorder = sub.add_parser("reorder-pages", help="reorder story pages (comma-separated 1-indexed order, e.g. 1,3,2,4)")
    p_reorder.add_argument("project_dir")
    p_reorder.add_argument("--order", required=True)

    # STEP 11-13: Assemble, Preview, Export, Duplicate
    p_asm = sub.add_parser("assemble", help="assemble page layouts and render high-DPI PNG pages")
    p_asm.add_argument("project_dir")

    p_prev = sub.add_parser("preview", help="print complete book preview metadata & manual review checklist")
    p_prev.add_argument("project_dir")

    p_exp = sub.add_parser("export", help="export print-ready PDF, PNG pages, ZIP archive, JSON, and story text")
    p_exp.add_argument("project_dir")
    p_exp.add_argument("--out-dir", help="optional custom export directory")

    p_dup = sub.add_parser("duplicate", help="duplicate an existing project into a new folder")
    p_dup.add_argument("project_dir")
    p_dup.add_argument("--target-dir", required=True)
    p_dup.add_argument("--slug")

    # End-to-end guided build command (ideal for quick demos & Showcase Studio publishing)
    p_build = sub.add_parser("build", help="run the complete 13-step production pipeline from a spec JSON")
    p_build.add_argument("spec_json", help="path to coloring storybook spec JSON")
    p_build.add_argument("--project-dir", help="project directory (defaults to coloring-story-studio/out/<slug>)")
    p_build.add_argument("--export-dir", help="export directory (defaults to <project-dir> for Studio showcase visibility)")
    p_build.add_argument("--provider", help="override image provider (default from spec or local-lineart)")
    p_build.add_argument("--allow-paid", action="store_true", help="explicitly authorize paid image providers")
    p_build.add_argument("--budget-usd", type=float, help="hard USD budget cap for paid providers")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    cb = None if args.quiet else _stderr_progress

    try:
        if args.command == "providers":
            _print_json(ColoringImagePipeline().list_providers())
            return 0

        if args.command == "create":
            mgr = StorybookProjectManager(args.project_dir, progress_cb=cb)
            if args.spec:
                sc, lc, pc, slug, chars = _load_spec_configs(args.spec)
                if args.slug:
                    slug = args.slug
                proj = mgr.create_project(sc, layout_config=lc, provider_config=pc, slug=slug, characters=chars)
            else:
                if not args.title:
                    raise ValueError("Provide either --spec or --title")
                sc = StoryConfig(
                    title=args.title,
                    language=args.language,
                    age_group=args.age_group,
                    category=args.category,
                    page_count=args.pages,
                    main_characters=list(args.character),
                    location=args.location,
                    main_objective=args.objective,
                    educational_message=args.educational_message,
                    moral_lesson=args.moral,
                    illustration_style=args.style,
                    activities=list(args.activity),
                )
                lc = LayoutConfig(page_format=args.page_format)
                pc = ProviderConfig(image_provider=args.provider)
                proj = mgr.create_project(sc, layout_config=lc, provider_config=pc, slug=args.slug)
            _print_json({"project_id": proj.project_id, "slug": proj.slug, "project_file": str(mgr.project_file), "characters": list(proj.characters.keys())})
            return 0

        if args.command == "build":
            sc, lc, pc, slug, chars = _load_spec_configs(args.spec_json)
            if args.provider:
                pc.image_provider = args.provider
            if args.allow_paid:
                pc.allow_paid_providers = True
            if args.budget_usd is not None:
                pc.max_budget_usd = args.budget_usd
            proj_dir = Path(args.project_dir) if args.project_dir else (SKILL_ROOT / "out" / slug)
            exp_dir = Path(args.export_dir) if args.export_dir else proj_dir
            mgr = StorybookProjectManager(proj_dir, progress_cb=cb)
            mgr.create_project(sc, layout_config=lc, provider_config=pc, slug=slug, characters=chars)
            mgr.generate_story()
            mgr.approve_story(True)
            mgr.generate_character_references()
            mgr.approve_characters(approved=True)
            mgr.generate_storyboard()
            mgr.approve_storyboard(True)
            mgr.generate_illustrations(require_storyboard_approval=True)
            exports = mgr.export_project(export_dir=exp_dir)
            _print_json({"project_dir": str(proj_dir.resolve()), "exports": exports, "preview": mgr.preview_summary()})
            return 0

        mgr = StorybookProjectManager(args.project_dir, progress_cb=cb)
        mgr.open_project()

        if args.command == "generate-story":
            proj = mgr.generate_story()
            _print_json(proj.story.to_dict() if proj.story else {})
        elif args.command == "edit-story":
            updates = {}
            if args.page is not None:
                patch: Dict[str, Any] = {}
                if args.text is not None:
                    patch["text"] = args.text
                if args.template is not None:
                    patch["template"] = args.template
                updates[args.page] = patch
            proj = mgr.edit_story(title=args.title, moral_takeaway=args.moral, page_updates=updates or None)
            _print_json({"saved": True, "title": proj.story.title if proj.story else ""})
        elif args.command == "approve-story":
            mgr.approve_story(True)
            _print_json({"story_approved": True})
        elif args.command == "generate-characters":
            _print_json(mgr.generate_character_references(force=args.force))
        elif args.command == "edit-character":
            patch = {}
            if args.name:
                patch["name"] = args.name
            if args.clothing:
                patch["clothing"] = args.clothing
            if args.hair_or_fur:
                patch["hair_or_fur"] = args.hair_or_fur
            if args.instructions:
                patch["visual_instructions"] = args.instructions
            if args.accessory:
                patch["accessories"] = list(args.accessory)
            _print_json(mgr.edit_character(args.character_id, patch).to_dict())
        elif args.command == "approve-characters":
            mgr.approve_characters(args.character_ids, True)
            _print_json({"characters_approved": True})
        elif args.command == "generate-storyboard":
            proj = mgr.generate_storyboard()
            _print_json(proj.storyboard.to_dict() if proj.storyboard else {})
        elif args.command == "approve-storyboard":
            mgr.approve_storyboard(True)
            _print_json({"storyboard_approved": True})
        elif args.command == "estimate-cost":
            _print_json(mgr.estimate_generation_cost())
        elif args.command == "generate-illustrations":
            _print_json(
                mgr.generate_illustrations(
                    require_storyboard_approval=not args.skip_approval_check,
                    page_numbers=args.pages,
                    force=args.force,
                )
            )
        elif args.command == "resume":
            _print_json(mgr.resume_generation())
        elif args.command == "regenerate-page":
            _print_json(
                mgr.regenerate_page(
                    args.page,
                    new_prompt=args.prompt,
                    new_seed=args.seed,
                    new_composition=args.composition,
                )
            )
        elif args.command == "replace-illustration":
            _print_json(mgr.replace_illustration(args.page, args.image))
        elif args.command == "review-page":
            mgr.review_page(args.page, args.status, args.notes)
            _print_json({"page": args.page, "status": args.status})
        elif args.command == "reorder-pages":
            order = [int(x.strip()) for x in args.order.split(",") if x.strip()]
            mgr.reorder_pages(order)
            _print_json({"reordered": order})
        elif args.command == "assemble":
            pages = mgr.assemble_book()
            _print_json({"assembled_pages": len(pages), "pages": [p.rendered_png_path for p in pages]})
        elif args.command == "preview":
            _print_json(mgr.preview_summary())
        elif args.command == "export":
            _print_json(mgr.export_project(export_dir=args.out_dir))
        elif args.command == "duplicate":
            dup = mgr.duplicate_project(args.target_dir, new_slug=args.slug)
            _print_json({"duplicated_to": str(dup.project_dir), "project_id": dup.project.project_id if dup.project else ""})
        return 0
    except (AllSkillError, OSError, ValueError, RuntimeError) as exc:
        print(f"coloring-story-studio: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
