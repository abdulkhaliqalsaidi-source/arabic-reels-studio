"""Scene Planning / Storyboard Engine for Children's Coloring Storybooks.

Builds a structured, editable, page-by-page Storyboard before any image generation
occurs, guaranteeing varied camera compositions, strict Character Bible visual
locks, and strict black-and-white coloring-book positive and negative prompts.
"""

from __future__ import annotations

import hashlib
from typing import Dict, List, Optional, Sequence

from allskill_core.errors import ValidationError

from .character_bible import CharacterBible
from .models import (
    AGE_GROUPS,
    ILLUSTRATION_STYLES,
    StoryConfig,
    StoryDraft,
    Storyboard,
    StoryboardScene,
)


CAMERA_COMPOSITIONS: Dict[str, str] = {
    "wide_establishing": "wide establishing view showing the full environment and characters in balanced midground",
    "medium_two_shot": "medium friendly eye-level shot focusing clearly on character interaction and expressions",
    "close_up_reaction": "warm medium-close shot emphasizing expressive faces, signature accessories, and key prop",
    "low_angle_hero": "gentle low-angle storybook framing making the characters feel brave and uplifting",
    "panoramic_journey": "sweeping horizontal journey framing with winding path leading across the scene",
    "over_shoulder_discovery": "curious discovery framing showing characters looking toward the key object in clear view",
    "centered_celebration": "joyful symmetrical celebratory composition with open sky and festive decorative elements",
    "framing_archway": "inviting storybook framing bordered naturally by trees, flowers, or gentle archway lines",
}

_STAGE_PREFERRED_COMPOSITIONS: Dict[str, List[str]] = {
    "introduction": ["wide_establishing", "framing_archway"],
    "character_introduction": ["medium_two_shot", "close_up_reaction"],
    "main_event": ["panoramic_journey", "wide_establishing"],
    "challenge": ["low_angle_hero", "medium_two_shot"],
    "discovery_exploration": ["over_shoulder_discovery", "close_up_reaction"],
    "resolution": ["medium_two_shot", "low_angle_hero"],
    "positive_conclusion": ["centered_celebration", "wide_establishing"],
    "moral_takeaway": ["framing_archway", "centered_celebration"],
}

COLORING_MANDATORY_POSITIVE = (
    "Professional children's black-and-white coloring book illustration. "
    "Pure #FFFFFF white background, crisp uniform pure black outlines, smooth clean edges, "
    "closed colorable regions, large clearly distinguishable shapes, balanced storybook composition, "
    "no embedded text, no letters, no numbers, no watermarks."
)

COLORING_STRICT_NEGATIVE = (
    "color, colored areas, pastel fill, watercolor, gray shading, greyscale tones, gradients, "
    "shadows, crosshatching, stippling, photorealistic textures, 3D render, heavy black filled areas, "
    "dark backgrounds, noisy clutter, excessive micro-details, watermarks, signatures, random text, "
    "letters, Arabic text, broken outlines, overlapping messy lines, distorted faces, inconsistent character clothes"
)


def _deterministic_seed(title: str, page_number: int, attempt: int = 0) -> int:
    digest = hashlib.sha256(f"{title}::page-{page_number}::attempt-{attempt}".encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def _assign_character_positions(character_ids: Sequence[str], composition: str) -> Dict[str, str]:
    n = len(character_ids)
    if n == 0:
        return {}
    if n == 1:
        pos = "center_foreground" if composition in ("close_up_reaction", "centered_celebration") else "center_midground"
        return {character_ids[0]: pos}
    if n == 2:
        if composition == "over_shoulder_discovery":
            return {character_ids[0]: "left_foreground", character_ids[1]: "center_left_midground"}
        return {character_ids[0]: "left_midground", character_ids[1]: "right_midground"}
    slots = ["center_foreground", "left_midground", "right_midground", "far_left_midground"]
    return {cid: slots[i % len(slots)] for i, cid in enumerate(character_ids)}


class StoryboardEngine:
    """Plans non-repetitive, character-locked coloring book storyboards."""

    def build_storyboard(
        self,
        config: StoryConfig,
        story: StoryDraft,
        bible: CharacterBible,
    ) -> Storyboard:
        story_errors = story.validate()
        if story_errors:
            raise ValidationError("Cannot build storyboard from invalid story: " + "; ".join(story_errors))

        style_key = config.illustration_style
        style_info = ILLUSTRATION_STYLES.get(style_key, ILLUSTRATION_STYLES["classic_coloring_book"])
        age_info = AGE_GROUPS[config.age_group]
        density_directive = {
            "low": "Extra simple preschool density: thick bold outlines, large open spaces, 2-3 large objects max.",
            "medium": "Balanced early-reader density: medium clean outlines, charming distinct props, uncluttered sky.",
            "high": "Rich middle-grade density: crisp refined outlines, layered background scenery, clear closed regions.",
        }[age_info["detail_density"]]

        scenes: List[StoryboardScene] = []
        prev_composition: Optional[str] = None
        all_comp_keys = list(CAMERA_COMPOSITIONS.keys())

        for idx, page in enumerate(story.pages):
            preferred = _STAGE_PREFERRED_COMPOSITIONS.get(page.stage, all_comp_keys)
            chosen_comp = preferred[0]
            if chosen_comp == prev_composition:
                # Guarantee consecutive pages never repeat the exact same composition.
                alternatives = [c for c in preferred if c != prev_composition] + [
                    c for c in all_comp_keys if c != prev_composition
                ]
                chosen_comp = alternatives[idx % len(alternatives)]
            prev_composition = chosen_comp

            valid_chars = [cid for cid in page.characters_appearing if cid in bible.characters]
            if not valid_chars:
                valid_chars = [next(iter(bible.characters))]

            positions = _assign_character_positions(valid_chars, chosen_comp)
            pos_desc = ", ".join(f"{bible.characters[c].name} at {pos.replace('_', ' ')}" for c, pos in positions.items())
            obj_list = list(page.important_objects)
            obj_desc = ", ".join(obj_list) if obj_list else "simple storybook props"

            scene_desc = (
                f"{page.scene_summary} Camera: {CAMERA_COMPOSITIONS[chosen_comp]}. "
                f"Placement: {pos_desc}. Environment: {page.environment.replace('_', ' ')}. "
                f"Action: {page.main_action}, mood: {page.emotion}. Key objects: {obj_desc}."
            )

            char_lock = bible.build_scene_consistency_block(valid_chars)
            generation_prompt = (
                f"{COLORING_MANDATORY_POSITIVE} "
                f"Style: {style_info['prompt_directive']}. "
                f"Age adaptation ({config.age_group}): {density_directive} "
                f"Scene: {scene_desc} "
                f"{char_lock}"
            ).strip()

            expected_elements = [
                *[f"character:{cid}" for cid in valid_chars],
                f"environment:{page.environment}",
                f"action:{page.main_action}",
                *[f"object:{o}" for o in obj_list],
            ]

            scenes.append(
                StoryboardScene(
                    scene_id=f"scene-{page.page_number:02d}",
                    page_number=page.page_number,
                    story_text=page.text,
                    scene_description=scene_desc,
                    characters_appearing=valid_chars,
                    character_positions=positions,
                    environment=page.environment,
                    main_action=page.main_action,
                    emotion=page.emotion,
                    important_objects=obj_list,
                    camera_composition=chosen_comp,
                    illustration_style=style_key,
                    generation_prompt=generation_prompt,
                    negative_prompt=COLORING_STRICT_NEGATIVE,
                    expected_visual_elements=expected_elements,
                    template=page.template,
                    seed=_deterministic_seed(config.title, page.page_number),
                )
            )

        cover_chars = list(bible.characters.keys())[:3]
        cover_lock = bible.build_scene_consistency_block(cover_chars)
        first_env = story.pages[0].environment if story.pages else "meadow"
        cover_prompt = (
            f"{COLORING_MANDATORY_POSITIVE} "
            f"Children's coloring storybook front cover hero illustration (leave clean top margin for title typography). "
            f"Style: {style_info['prompt_directive']}. {density_directive} "
            f"Joyful welcoming hero composition set in {first_env.replace('_', ' ')} with decorative storybook stars and flowers. "
            f"{cover_lock}"
        )

        storyboard = Storyboard(
            scenes=scenes,
            cover_prompt=cover_prompt,
            cover_negative_prompt=COLORING_STRICT_NEGATIVE,
            approved=False,
        )
        errors = storyboard.validate()
        if errors:
            raise ValidationError("Generated storyboard invalid: " + "; ".join(errors))
        return storyboard

    def rebuild_scene_prompt(
        self,
        scene: StoryboardScene,
        config: StoryConfig,
        bible: CharacterBible,
    ) -> StoryboardScene:
        """Refresh a single scene's generation prompt after manual storyboard edits."""
        style_info = ILLUSTRATION_STYLES.get(scene.illustration_style, ILLUSTRATION_STYLES["classic_coloring_book"])
        age_info = AGE_GROUPS[config.age_group]
        density_directive = {
            "low": "Extra simple preschool density: thick bold outlines, large open spaces.",
            "medium": "Balanced early-reader density: medium clean outlines, charming distinct props.",
            "high": "Rich middle-grade density: crisp refined outlines, layered background scenery.",
        }[age_info["detail_density"]]
        char_lock = bible.build_scene_consistency_block(scene.characters_appearing)
        scene.generation_prompt = (
            f"{COLORING_MANDATORY_POSITIVE} "
            f"Style: {style_info['prompt_directive']}. "
            f"Age adaptation ({config.age_group}): {density_directive} "
            f"Scene: {scene.scene_description} "
            f"{char_lock}"
        ).strip()
        if not scene.negative_prompt:
            scene.negative_prompt = COLORING_STRICT_NEGATIVE
        return scene
