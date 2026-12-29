"""Independent Project Management & 13-Step Coloring Storybook Production Orchestrator.

Each storybook lives in its own self-contained project directory supporting:
  - Create, open, save, duplicate projects
  - Edit story & characters without regenerating unrelated assets
  - Character reference generation & explicit approval gate
  - Storyboard generation, editing & explicit approval gate
  - Page-by-page illustration generation with incremental checkpoint persistence
  - Interrupted generation recovery (`resume_generation`)
  - Single-page regeneration (`regenerate_page`) without touching other pages
  - Custom illustration replacement (`replace_illustration`)
  - Page reordering (`reorder_pages`)
  - Full book assembly, preview summary, and 5-format export bundle
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence
from uuid import uuid4

from allskill_core.errors import ValidationError
from allskill_core.io import load_json, write_json_atomic

from .activities import ActivityEngine
from .character_bible import CharacterBible, build_character_bible_from_config
from .illustration_validator import validate_coloring_illustration
from .image_pipeline import ColoringImagePipeline, IllustrationGenerationRequest
from .layout_engine import AssembledPageSpec, BookLayoutEngine
from .models import (
    BookProject,
    CharacterProfile,
    GenerationHistoryEntry,
    LayoutConfig,
    ManualReviewState,
    ProviderConfig,
    StoryConfig,
    slugify,
    utc_now,
)
from .pdf_exporter import export_book_bundle
from .story_engine import StoryEngine
from .storyboard_engine import StoryboardEngine


WORKFLOW_STEPS: Sequence[str] = (
    "01_create_project",
    "02_configure_story",
    "03_generate_story",
    "04_review_story",
    "05_generate_character_references",
    "06_approve_characters",
    "07_generate_storyboard",
    "08_review_storyboard",
    "09_generate_illustrations",
    "10_review_pages",
    "11_assemble_book",
    "12_preview_book",
    "13_export_book",
)


class StorybookProjectManager:
    """Manages the complete lifecycle of an independent coloring storybook project."""

    def __init__(
        self,
        project_dir: str | Path,
        pipeline: Optional[ColoringImagePipeline] = None,
        progress_cb: Optional[Callable[[str, int, int, str], None]] = None,
    ):
        self.project_dir = Path(project_dir).resolve()
        self.project_file = self.project_dir / "project.json"
        self.progress_cb = progress_cb
        self._custom_pipeline = pipeline
        self.project: Optional[BookProject] = None

    def _emit(self, step: str, current: int, total: int, message: str) -> None:
        if self.progress_cb:
            self.progress_cb(step, current, total, message)

    def _ensure_dirs(self) -> None:
        for sub in ("characters", "storyboard", "illustrations", "pages", "exports", ".cache"):
            (self.project_dir / sub).mkdir(parents=True, exist_ok=True)

    def _pipeline(self) -> ColoringImagePipeline:
        if self._custom_pipeline is not None:
            return self._custom_pipeline
        assert self.project is not None
        return ColoringImagePipeline(
            provider_config=self.project.provider_config,
            cache_dir=self.project_dir / ".cache",
        )

    def _bible(self) -> CharacterBible:
        assert self.project is not None
        return CharacterBible(
            book_title=self.project.story_config.title,
            illustration_style=self.project.story_config.illustration_style,
            characters=self.project.characters,
        )

    def _rel(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.project_dir).as_posix()
        except ValueError:
            return str(path.resolve())

    def _abs(self, rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (self.project_dir / p)

    def _record_history(
        self,
        step: str,
        target: str,
        provider: str,
        status: str,
        estimated_cost_usd: float = 0.0,
        actual_cost_usd: Optional[float] = None,
        detail: str = "",
    ) -> None:
        assert self.project is not None
        self.project.history.append(
            GenerationHistoryEntry(
                timestamp=utc_now(),
                step=step,
                target=target,
                provider=provider,
                status=status,
                estimated_cost_usd=estimated_cost_usd,
                actual_cost_usd=actual_cost_usd,
                detail=detail,
            )
        )

    def _mark_step(self, step: str, state: str = "completed") -> None:
        assert self.project is not None
        self.project.workflow_state[step] = state
        self.project.updated_at = utc_now()

    # ------------------------------------------------------------------
    # Project CRUD (Create / Open / Save / Duplicate)
    # ------------------------------------------------------------------

    def create_project(
        self,
        story_config: StoryConfig,
        layout_config: Optional[LayoutConfig] = None,
        provider_config: Optional[ProviderConfig] = None,
        slug: Optional[str] = None,
        characters: Optional[Dict[str, CharacterProfile]] = None,
    ) -> BookProject:
        sc_errors = story_config.validate()
        if sc_errors:
            raise ValidationError("Invalid story_config: " + "; ".join(sc_errors))
        lc = layout_config or LayoutConfig()
        lc_errors = lc.validate()
        if lc_errors:
            raise ValidationError("Invalid layout_config: " + "; ".join(lc_errors))
        pc = provider_config or ProviderConfig()

        self._ensure_dirs()
        bible = build_character_bible_from_config(
            title=story_config.title,
            language=story_config.language,
            age_group=story_config.age_group,
            category=story_config.category,
            illustration_style=story_config.illustration_style,
            main_characters=story_config.main_characters,
            existing_characters=characters,
        )
        proj_slug = slugify(slug or story_config.title, "coloring-storybook")
        self.project = BookProject(
            project_id=str(uuid4())[:12],
            slug=proj_slug,
            story_config=story_config,
            layout_config=lc,
            provider_config=pc,
            characters=dict(bible.characters),
            workflow_state={step: "pending" for step in WORKFLOW_STEPS},
        )
        self._mark_step("01_create_project", "completed")
        self._mark_step("02_configure_story", "completed")
        self.save_project()
        return self.project

    def open_project(self) -> BookProject:
        if not self.project_file.is_file():
            raise ValidationError(f"Project file not found: {self.project_file}")
        raw = load_json(str(self.project_file))
        self.project = BookProject.from_dict(raw)
        self._ensure_dirs()
        return self.project

    def save_project(self) -> Path:
        if self.project is None:
            raise ValidationError("No active project loaded")
        self._ensure_dirs()
        self.project.updated_at = utc_now()
        write_json_atomic(str(self.project_file), self.project.to_dict())
        # Keep allskill_core VisualBible synced alongside project.json
        self._bible().to_visual_bible().save(str(self.project_dir / "visual-bible.json"))
        if self.project.storyboard is not None:
            write_json_atomic(
                str(self.project_dir / "storyboard" / "storyboard.json"),
                self.project.storyboard.to_dict(),
            )
        return self.project_file

    def duplicate_project(self, target_dir: str | Path, new_slug: Optional[str] = None) -> "StorybookProjectManager":
        if self.project is None:
            self.open_project()
        assert self.project is not None
        dst = Path(target_dir).resolve()
        if dst.exists() and any(dst.iterdir()):
            raise ValidationError(f"Destination directory is not empty: {dst}")
        shutil.copytree(self.project_dir, dst, dirs_exist_ok=True)
        dup_mgr = StorybookProjectManager(dst, pipeline=self._custom_pipeline)
        dup_mgr.open_project()
        assert dup_mgr.project is not None
        dup_mgr.project.project_id = str(uuid4())[:12]
        if new_slug:
            dup_mgr.project.slug = slugify(new_slug, dup_mgr.project.slug)
        dup_mgr.project.created_at = utc_now()
        dup_mgr.save_project()
        return dup_mgr

    # ------------------------------------------------------------------
    # STEPS 3 & 4: Story Generation, Editing, and Approval
    # ------------------------------------------------------------------

    def generate_story(self) -> BookProject:
        if self.project is None:
            self.open_project()
        assert self.project is not None
        self._emit("03_generate_story", 0, 1, "Generating age-adapted children's story...")
        bible = self._bible()
        self.project.story = StoryEngine().generate(
            self.project.story_config,
            bible,
            default_template=self.project.layout_config.default_story_template,
        )
        self._record_history("03_generate_story", "story", self.project.provider_config.story_provider, "completed", detail=f"{len(self.project.story.pages)} pages")
        self._mark_step("03_generate_story", "completed")
        self.save_project()
        self._emit("03_generate_story", 1, 1, f"Generated {len(self.project.story.pages)} story pages.")
        return self.project

    def edit_story(
        self,
        title: Optional[str] = None,
        introduction_text: Optional[str] = None,
        closing_text: Optional[str] = None,
        moral_takeaway: Optional[str] = None,
        page_updates: Optional[Dict[int, Dict[str, Any]]] = None,
    ) -> BookProject:
        if self.project is None:
            self.open_project()
        assert self.project is not None
        if self.project.story is None:
            raise ValidationError("Generate a story before editing it")
        if title is not None:
            self.project.story.title = title.strip()
            self.project.story_config.title = title.strip()
        if introduction_text is not None:
            self.project.story.introduction_text = introduction_text
        if closing_text is not None:
            self.project.story.closing_text = closing_text
        if moral_takeaway is not None:
            self.project.story.moral_takeaway = moral_takeaway
            self.project.story_config.moral_lesson = moral_takeaway
        if page_updates:
            by_num = {p.page_number: p for p in self.project.story.pages}
            for pnum, patch in page_updates.items():
                if pnum not in by_num:
                    raise ValidationError(f"Story page {pnum} not found")
                page = by_num[pnum]
                for field_name in ("heading", "text", "scene_summary", "environment", "main_action", "emotion", "template"):
                    if field_name in patch and patch[field_name] is not None:
                        setattr(page, field_name, str(patch[field_name]))
                if "important_objects" in patch:
                    page.important_objects = [str(o) for o in patch["important_objects"]]
                if "characters_appearing" in patch:
                    page.characters_appearing = [str(c) for c in patch["characters_appearing"]]
                # Sync text to existing storyboard scene without regenerating unrelated pages
                if self.project.storyboard:
                    for scene in self.project.storyboard.scenes:
                        if scene.page_number == pnum:
                            if "text" in patch:
                                scene.story_text = page.text
                            if "template" in patch:
                                scene.template = page.template
        self.save_project()
        return self.project

    def approve_story(self, approved: bool = True) -> BookProject:
        if self.project is None:
            self.open_project()
        assert self.project is not None
        if self.project.story is None:
            raise ValidationError("No story draft to approve")
        self.project.story.approved = bool(approved)
        self._mark_step("04_review_story", "completed" if approved else "pending")
        self.save_project()
        return self.project

    # ------------------------------------------------------------------
    # STEPS 5 & 6: Character Editing, Reference Generation & Approval
    # ------------------------------------------------------------------

    def edit_character(self, character_id: str, updates: Dict[str, Any]) -> CharacterProfile:
        if self.project is None:
            self.open_project()
        assert self.project is not None
        bible = self._bible()
        updated = bible.update_character(character_id, updates)
        self.project.characters[character_id] = updated
        self.save_project()
        return updated

    def generate_character_references(self, force: bool = False) -> Dict[str, Any]:
        if self.project is None:
            self.open_project()
        assert self.project is not None
        bible = self._bible()
        pipe = self._pipeline()
        chars = list(self.project.characters.values())
        report: Dict[str, Any] = {}
        for idx, char in enumerate(chars, start=1):
            out_path = self.project_dir / "characters" / f"{char.character_id}-ref.png"
            if not force and char.reference_image and self._abs(char.reference_image).is_file():
                report[char.character_id] = {"status": "cached", "path": char.reference_image}
                continue
            self._emit("05_generate_character_references", idx - 1, len(chars), f"Generating reference sheet for {char.name}...")
            prompts = bible.build_character_reference_prompt(char.character_id, age_group=self.project.story_config.age_group)
            req = IllustrationGenerationRequest(
                kind="character_reference",
                prompt=prompts["prompt"],
                negative_prompt=prompts["negative_prompt"],
                output_path=str(out_path),
                width=1200,
                height=1200,
                aspect_ratio="1:1",
                model=self.project.provider_config.image_model,
                age_group=self.project.story_config.age_group,
                illustration_style=self.project.story_config.illustration_style,
                character_profile=char,
                force=force,
            )
            outcome = pipe.generate(req)
            qc = validate_coloring_illustration(
                outcome.output_path,
                expected_width=1200,
                expected_height=1200,
                age_group=self.project.story_config.age_group,
            )
            char.reference_image = self._rel(Path(outcome.output_path))
            char.metadata["reference_quality"] = qc.to_dict()
            self._record_history(
                "05_generate_character_references",
                char.character_id,
                outcome.provider,
                qc.status,
                estimated_cost_usd=outcome.estimated_cost_usd,
                actual_cost_usd=outcome.actual_cost_usd,
                detail=f"cache_hit={outcome.cache_hit}",
            )
            report[char.character_id] = {"status": qc.status, "path": char.reference_image, "quality": qc.to_dict()}
            # Incremental checkpoint after every character reference!
            self.save_project()
            self._emit("05_generate_character_references", idx, len(chars), f"Validated reference for {char.name} ({qc.status}).")

        self._mark_step("05_generate_character_references", "completed")
        self.save_project()
        return report

    def approve_characters(self, character_ids: Optional[Sequence[str]] = None, approved: bool = True) -> BookProject:
        if self.project is None:
            self.open_project()
        assert self.project is not None
        targets = list(character_ids) if character_ids else list(self.project.characters.keys())
        for cid in targets:
            if cid not in self.project.characters:
                raise ValidationError(f"Unknown character_id: {cid}")
            self.project.characters[cid].approved = bool(approved)
        all_ok = all(c.approved for c in self.project.characters.values())
        self._mark_step("06_approve_characters", "completed" if all_ok else "pending")
        self.save_project()
        return self.project

    # ------------------------------------------------------------------
    # STEPS 7 & 8: Storyboard Planning, Editing & Approval Gate
    # ------------------------------------------------------------------

    def generate_storyboard(self) -> BookProject:
        if self.project is None:
            self.open_project()
        assert self.project is not None
        if self.project.story is None:
            raise ValidationError("Generate the story before generating the storyboard")
        self._emit("07_generate_storyboard", 0, 1, "Planning page-by-page storyboard...")
        bible = self._bible()
        self.project.storyboard = StoryboardEngine().build_storyboard(
            self.project.story_config, self.project.story, bible
        )
        self._record_history("07_generate_storyboard", "storyboard", "offline", "completed", detail=f"{len(self.project.storyboard.scenes)} scenes")
        self._mark_step("07_generate_storyboard", "completed")
        self.save_project()
        self._emit("07_generate_storyboard", 1, 1, f"Storyboard ready ({len(self.project.storyboard.scenes)} scenes).")
        return self.project

    def edit_storyboard_scene(self, page_number: int, updates: Dict[str, Any]) -> BookProject:
        if self.project is None:
            self.open_project()
        assert self.project is not None
        if self.project.storyboard is None:
            raise ValidationError("Generate storyboard before editing scenes")
        scene = next((s for s in self.project.storyboard.scenes if s.page_number == page_number), None)
        if scene is None:
            raise ValidationError(f"Storyboard scene for page {page_number} not found")
        for key in ("story_text", "scene_description", "environment", "main_action", "emotion", "camera_composition", "template", "generation_prompt", "negative_prompt"):
            if key in updates and updates[key] is not None:
                setattr(scene, key, str(updates[key]))
        if "important_objects" in updates:
            scene.important_objects = [str(x) for x in updates["important_objects"]]
        if "characters_appearing" in updates:
            scene.characters_appearing = [str(x) for x in updates["characters_appearing"]]
        if "generation_prompt" not in updates:
            StoryboardEngine().rebuild_scene_prompt(scene, self.project.story_config, self._bible())
        self.save_project()
        return self.project

    def approve_storyboard(self, approved: bool = True) -> BookProject:
        if self.project is None:
            self.open_project()
        assert self.project is not None
        if self.project.storyboard is None:
            raise ValidationError("No storyboard to approve")
        self.project.storyboard.approved = bool(approved)
        self._mark_step("08_review_storyboard", "completed" if approved else "pending")
        self.save_project()
        return self.project

    # ------------------------------------------------------------------
    # STEPS 9 & 10: Page-by-Page Illustration Generation, Recovery & Regeneration
    # ------------------------------------------------------------------

    def estimate_generation_cost(self) -> Dict[str, Any]:
        if self.project is None:
            self.open_project()
        assert self.project is not None
        pending_refs = sum(
            1 for c in self.project.characters.values()
            if not (c.reference_image and self._abs(c.reference_image).is_file())
        )
        pending_scenes = 0
        pending_cover = 1
        if self.project.storyboard:
            pending_scenes = sum(
                1 for s in self.project.storyboard.scenes
                if s.generation_status not in ("generated", "approved", "manual_replaced")
                or not (s.illustration_path and self._abs(s.illustration_path).is_file())
            )
            if self.project.storyboard.cover_image_path and self._abs(self.project.storyboard.cover_image_path).is_file():
                pending_cover = 0
        total_images = pending_refs + pending_cover + pending_scenes
        return self._pipeline().estimate_batch_cost(total_images)

    def _scene_pixel_dims(self) -> tuple[int, int]:
        assert self.project is not None
        fmt = self.project.layout_config.format_spec()
        if fmt.width_mm > fmt.height_mm:
            return (1800, 1200)
        if abs(fmt.width_mm - fmt.height_mm) < 1.0:
            return (1500, 1500)
        return (1600, 1200)

    def generate_illustrations(
        self,
        require_storyboard_approval: bool = True,
        page_numbers: Optional[Sequence[int]] = None,
        force: bool = False,
        include_cover: bool = True,
    ) -> Dict[str, Any]:
        """Generate cover + story illustrations page by page with checkpoint persistence."""
        if self.project is None:
            self.open_project()
        assert self.project is not None
        if self.project.storyboard is None:
            raise ValidationError("Generate storyboard before generating illustrations")
        if require_storyboard_approval and not self.project.storyboard.approved:
            raise ValidationError(
                "Storyboard must be approved before image generation begins. "
                "Review the storyboard and call approve_storyboard() (or pass --approve-all)."
            )

        bible = self._bible()
        pipe = self._pipeline()
        w_px, h_px = self._scene_pixel_dims()
        ratio = "1:1" if w_px == h_px else ("3:2" if w_px > h_px else "4:3")
        results: Dict[str, Any] = {"cover": None, "pages": {}, "flagged_for_regeneration": []}

        # Cover artwork
        if include_cover and (
            force
            or not self.project.storyboard.cover_image_path
            or not self._abs(self.project.storyboard.cover_image_path).is_file()
        ):
            cov_path = self.project_dir / "illustrations" / "cover.png"
            cov_chars = list(self.project.characters.keys())[:3]
            refs = bible.collect_reference_images(cov_chars, project_root=self.project_dir)
            req = IllustrationGenerationRequest(
                kind="cover",
                prompt=self.project.storyboard.cover_prompt,
                negative_prompt=self.project.storyboard.cover_negative_prompt,
                output_path=str(cov_path),
                width=1600,
                height=1350,
                aspect_ratio="4:3",
                model=self.project.provider_config.image_model,
                age_group=self.project.story_config.age_group,
                illustration_style=self.project.story_config.illustration_style,
                reference_images=refs,
                characters=self.project.characters,
                environment=self.project.storyboard.scenes[0].environment if self.project.storyboard.scenes else "meadow",
                force=force,
            )
            outcome = pipe.generate(req)
            ref_files = [self._abs(self.project.characters[c].reference_image) for c in cov_chars if self.project.characters[c].reference_image]
            qc = validate_coloring_illustration(
                outcome.output_path,
                expected_width=1600,
                expected_height=1350,
                age_group=self.project.story_config.age_group,
                reference_image_paths=ref_files,
            )
            self.project.storyboard.cover_image_path = self._rel(Path(outcome.output_path))
            self.project.storyboard.cover_quality = qc
            self._record_history("09_generate_illustrations", "cover", outcome.provider, qc.status, outcome.estimated_cost_usd, outcome.actual_cost_usd)
            results["cover"] = {"path": self.project.storyboard.cover_image_path, "quality": qc.to_dict()}
            self.save_project()

        target_set = set(page_numbers) if page_numbers is not None else None
        scenes = [s for s in self.project.storyboard.scenes if target_set is None or s.page_number in target_set]
        total = len(scenes)
        for idx, scene in enumerate(scenes, start=1):
            already_ok = (
                not force
                and scene.generation_status in ("generated", "approved", "manual_replaced")
                and scene.illustration_path
                and self._abs(scene.illustration_path).is_file()
            )
            if already_ok:
                results["pages"][scene.page_number] = {"status": "skipped_existing", "path": scene.illustration_path}
                continue

            self._emit("09_generate_illustrations", idx - 1, total, f"Generating page {scene.page_number}/{total}...")
            out_path = self.project_dir / "illustrations" / f"page-{scene.page_number:02d}.png"
            refs = bible.collect_reference_images(scene.characters_appearing, project_root=self.project_dir)
            req = IllustrationGenerationRequest(
                kind="scene",
                prompt=scene.generation_prompt,
                negative_prompt=scene.negative_prompt,
                output_path=str(out_path),
                width=w_px,
                height=h_px,
                aspect_ratio=ratio,
                model=self.project.provider_config.image_model,
                seed=scene.seed,
                age_group=self.project.story_config.age_group,
                illustration_style=scene.illustration_style,
                reference_images=refs,
                scene=scene,
                characters=self.project.characters,
                environment=scene.environment,
                force=force,
            )
            try:
                outcome = pipe.generate(req)
                ref_files = [
                    self._abs(self.project.characters[c].reference_image)
                    for c in scene.characters_appearing
                    if c in self.project.characters and self.project.characters[c].reference_image
                ]
                qc = validate_coloring_illustration(
                    outcome.output_path,
                    expected_width=w_px,
                    expected_height=h_px,
                    age_group=self.project.story_config.age_group,
                    reference_image_paths=ref_files,
                )
                scene.illustration_path = self._rel(Path(outcome.output_path))
                scene.quality_result = qc
                scene.generation_attempts += 1
                scene.generation_status = "generated" if not qc.flagged_for_regeneration else "failed"
                scene.manual_review = ManualReviewState(
                    status="needs_regeneration" if qc.flagged_for_regeneration else "pending_review",
                    reviewer_notes="Flagged by automated quality checks" if qc.flagged_for_regeneration else "",
                )
                if qc.flagged_for_regeneration:
                    results["flagged_for_regeneration"].append(scene.page_number)
                self._record_history(
                    "09_generate_illustrations",
                    f"page-{scene.page_number:02d}",
                    outcome.provider,
                    qc.status,
                    outcome.estimated_cost_usd,
                    outcome.actual_cost_usd,
                    detail="; ".join(outcome.warnings) if outcome.warnings else f"attempts={outcome.attempts}",
                )
                results["pages"][scene.page_number] = {
                    "status": qc.status,
                    "path": scene.illustration_path,
                    "flagged": qc.flagged_for_regeneration,
                    "warnings": outcome.warnings,
                }
            except Exception as exc:
                scene.generation_status = "failed"
                scene.generation_attempts += 1
                self._record_history(
                    "09_generate_illustrations",
                    f"page-{scene.page_number:02d}",
                    self.project.provider_config.image_provider,
                    "FAIL",
                    detail=str(exc),
                )
                self.save_project()
                raise
            # Persist checkpoint after every single page for rock-solid recovery!
            self.save_project()
            self._emit("09_generate_illustrations", idx, total, f"Page {scene.page_number} done ({scene.generation_status}).")

        all_generated = all(
            s.generation_status in ("generated", "approved", "manual_replaced")
            and s.illustration_path
            and self._abs(s.illustration_path).is_file()
            for s in self.project.storyboard.scenes
        )
        self._mark_step("09_generate_illustrations", "completed" if all_generated else "in_progress")
        self.save_project()
        return results

    def resume_generation(self) -> Dict[str, Any]:
        """Resume any interrupted character reference or scene illustration generation."""
        if self.project is None:
            self.open_project()
        assert self.project is not None
        ref_report = self.generate_character_references(force=False)
        if self.project.storyboard is None:
            return {"character_references": ref_report, "illustrations": None}
        ill_report = self.generate_illustrations(
            require_storyboard_approval=False,
            force=False,
            include_cover=True,
        )
        return {"character_references": ref_report, "illustrations": ill_report}

    def regenerate_page(
        self,
        page_number: int,
        new_prompt: Optional[str] = None,
        new_seed: Optional[int] = None,
        new_composition: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Regenerate ONE selected page without modifying or touching any other page."""
        if self.project is None:
            self.open_project()
        assert self.project is not None
        if self.project.storyboard is None:
            raise ValidationError("No storyboard present")
        scene = next((s for s in self.project.storyboard.scenes if s.page_number == page_number), None)
        if scene is None:
            raise ValidationError(f"Page {page_number} not found in storyboard")
        if new_composition:
            scene.camera_composition = new_composition
        if new_prompt:
            scene.generation_prompt = new_prompt
        scene.seed = int(new_seed) if new_seed is not None else (scene.seed + 7919)
        self.save_project()
        return self.generate_illustrations(
            require_storyboard_approval=False,
            page_numbers=[page_number],
            force=True,
            include_cover=False,
        )

    def replace_illustration(self, page_number: int, source_image_path: str | Path) -> Dict[str, Any]:
        """Replace a single page's illustration with a user-supplied image and validate it."""
        if self.project is None:
            self.open_project()
        assert self.project is not None
        if self.project.storyboard is None:
            raise ValidationError("No storyboard present")
        scene = next((s for s in self.project.storyboard.scenes if s.page_number == page_number), None)
        if scene is None:
            raise ValidationError(f"Page {page_number} not found")
        src = Path(source_image_path).resolve()
        if not src.is_file():
            raise ValidationError(f"Replacement image does not exist: {src}")
        dst = self.project_dir / "illustrations" / f"page-{page_number:02d}{src.suffix.lower() or '.png'}"
        shutil.copy2(src, dst)
        qc = validate_coloring_illustration(dst, age_group=self.project.story_config.age_group)
        scene.illustration_path = self._rel(dst)
        scene.quality_result = qc
        scene.generation_status = "manual_replaced"
        scene.manual_review = ManualReviewState(
            status="approved" if qc.status != "FAIL" else "needs_regeneration",
            reviewer_notes="Manually supplied illustration",
            reviewed_at=utc_now(),
        )
        self._record_history("10_review_pages", f"page-{page_number:02d}", "manual", qc.status, detail="replaced by user")
        self.save_project()
        return {"page_number": page_number, "path": scene.illustration_path, "quality": qc.to_dict()}

    def review_page(self, page_number: int, status: str, notes: str = "") -> BookProject:
        if status not in ("pending_review", "approved", "needs_regeneration"):
            raise ValidationError("Manual review status must be pending_review, approved, or needs_regeneration")
        if self.project is None:
            self.open_project()
        assert self.project is not None
        if self.project.storyboard is None:
            raise ValidationError("No storyboard present")
        scene = next((s for s in self.project.storyboard.scenes if s.page_number == page_number), None)
        if scene is None:
            raise ValidationError(f"Page {page_number} not found")
        scene.manual_review = ManualReviewState(status=status, reviewer_notes=notes, reviewed_at=utc_now())
        if status == "approved" and scene.illustration_path:
            scene.generation_status = "approved"
        all_reviewed = all(s.manual_review.status == "approved" for s in self.project.storyboard.scenes)
        self._mark_step("10_review_pages", "completed" if all_reviewed else "in_progress")
        self.save_project()
        return self.project

    def reorder_pages(self, new_order: Sequence[int]) -> BookProject:
        """Reorder story & storyboard pages according to `new_order` (1-indexed page numbers)."""
        if self.project is None:
            self.open_project()
        assert self.project is not None
        if self.project.story is None:
            raise ValidationError("No story loaded to reorder")
        existing = [p.page_number for p in self.project.story.pages]
        if sorted(new_order) != sorted(existing) or len(new_order) != len(existing):
            raise ValidationError(f"new_order {list(new_order)} must be a permutation of {existing}")
        page_map = {p.page_number: p for p in self.project.story.pages}
        reordered_story = []
        for idx, old_num in enumerate(new_order, start=1):
            p = page_map[old_num]
            p.page_number = idx
            reordered_story.append(p)
        self.project.story.pages = reordered_story

        if self.project.storyboard is not None:
            scene_map = {s.page_number: s for s in self.project.storyboard.scenes}
            reordered_scenes = []
            for idx, old_num in enumerate(new_order, start=1):
                s = scene_map[old_num]
                s.page_number = idx
                s.scene_id = f"scene-{idx:02d}"
                reordered_scenes.append(s)
            self.project.storyboard.scenes = reordered_scenes
        self.save_project()
        return self.project

    # ------------------------------------------------------------------
    # STEPS 11, 12, 13: Assembly, Preview & Multi-Format Export
    # ------------------------------------------------------------------

    def assemble_book(self) -> List[AssembledPageSpec]:
        if self.project is None:
            self.open_project()
        assert self.project is not None
        self._emit("11_assemble_book", 0, 1, "Generating optional activities & assembling book pages...")

        # Generate optional educational activity pages & render their crisp B&W line art
        if self.project.story_config.activities:
            act_engine = ActivityEngine()
            if not self.project.activities:
                self.project.activities = act_engine.create_activities(self.project.story_config)
            for act in self.project.activities:
                act_out = self.project_dir / "illustrations" / f"{act.activity_id}.png"
                if not act_out.is_file():
                    act_engine.render_activity_image(act, act_out)
                act.illustration_path = self._rel(act_out)

        layout_engine = BookLayoutEngine()
        assembled = layout_engine.assemble(self.project, self.project_dir)
        for idx, page in enumerate(assembled, start=1):
            self._emit("11_assemble_book", idx - 1, len(assembled), f"Rendering page {idx}/{len(assembled)} ({page.page_kind})...")
            png_out = self.project_dir / "pages" / f"page-{page.book_page_index:03d}-{page.page_kind}.png"
            layout_engine.render_page_png(page, png_out)
        self.project.assembled_pages = [p.to_dict() for p in assembled]
        self._mark_step("11_assemble_book", "completed")
        self._mark_step("12_preview_book", "completed")
        self.save_project()
        self._emit("11_assemble_book", len(assembled), len(assembled), f"Assembled {len(assembled)} print-ready pages.")
        return assembled

    def preview_summary(self) -> Dict[str, Any]:
        if self.project is None:
            self.open_project()
        assert self.project is not None
        pages_info = []
        for p in self.project.assembled_pages:
            pages_info.append({
                "book_page_index": p["book_page_index"],
                "page_kind": p["page_kind"],
                "template": p["template"],
                "display_page_number": p["display_page_number"],
                "title": p["title"],
                "png_path": p.get("rendered_png_path"),
            })
        review_queue = []
        if self.project.storyboard:
            for s in self.project.storyboard.scenes:
                review_queue.append({
                    "page_number": s.page_number,
                    "generation_status": s.generation_status,
                    "manual_review": s.manual_review.status,
                    "quality_status": s.quality_result.status if s.quality_result else "not_validated",
                    "flagged": s.quality_result.flagged_for_regeneration if s.quality_result else False,
                })
        return {
            "project_id": self.project.project_id,
            "slug": self.project.slug,
            "title": self.project.story_config.title,
            "language": self.project.story_config.language,
            "age_group": self.project.story_config.age_group,
            "page_format": self.project.layout_config.page_format,
            "total_assembled_pages": len(pages_info),
            "pages": pages_info,
            "manual_review_queue": review_queue,
            "workflow_state": dict(self.project.workflow_state),
        }

    def export_project(self, export_dir: Optional[str | Path] = None) -> Dict[str, Any]:
        if self.project is None:
            self.open_project()
        assert self.project is not None
        assembled = self.assemble_book()
        target_dir = Path(export_dir).resolve() if export_dir else (self.project_dir / "exports")
        self._emit("13_export_book", 0, 1, "Exporting print-ready PDF, PNG pages, ZIP archive, JSON, and story docs...")
        result = export_book_bundle(self.project, assembled, target_dir)
        self.project.exports = result
        self._record_history("13_export_book", "export_bundle", "offline", "completed", detail=f"pdf={result['pdf']}")
        self._mark_step("13_export_book", "completed")
        self.save_project()
        self._emit("13_export_book", 1, 1, f"Exported {result['page_count']} pages to {result['pdf']}")
        return result

    def run_full_pipeline(
        self,
        story_config: StoryConfig,
        layout_config: Optional[LayoutConfig] = None,
        provider_config: Optional[ProviderConfig] = None,
        slug: Optional[str] = None,
        auto_approve: bool = True,
        export_dir: Optional[str | Path] = None,
    ) -> Dict[str, Any]:
        """Run the complete 13-step workflow cleanly end-to-end (with optional auto-approval)."""
        self.create_project(story_config, layout_config=layout_config, provider_config=provider_config, slug=slug)
        self.generate_story()
        if auto_approve:
            self.approve_story(True)
        self.generate_character_references()
        if auto_approve:
            self.approve_characters(approved=True)
        self.generate_storyboard()
        if auto_approve:
            self.approve_storyboard(True)
        self.generate_illustrations(require_storyboard_approval=not auto_approve)
        export_res = self.export_project(export_dir=export_dir)
        return {
            "project_dir": str(self.project_dir),
            "project_file": str(self.project_file),
            "preview": self.preview_summary(),
            "exports": export_res,
        }
