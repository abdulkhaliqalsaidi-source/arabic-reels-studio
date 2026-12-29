"""Typed schemas and domain models for Children's Coloring Storybook Studio."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

from allskill_core.errors import ValidationError


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def slugify(value: str, fallback: str = "storybook") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", (value or "").strip().lower()).strip("-_")
    return cleaned or fallback


STORY_CATEGORIES: Dict[str, Dict[str, str]] = {
    "adventure": {"ar": "مغامرة واستكشاف", "en": "Adventure"},
    "animals": {"ar": "قصص الحيوانات", "en": "Animal Stories"},
    "fantasy": {"ar": "خيال وعوالم سحرية", "en": "Fantasy & Magical Worlds"},
    "educational": {"ar": "قصص تعليمية", "en": "Educational Stories"},
    "moral_values": {"ar": "القيم والأخلاق", "en": "Moral & Values"},
    "friendship_cooperation": {"ar": "الصداقة والتعاون", "en": "Friendship & Cooperation"},
    "nature_environment": {"ar": "الطبيعة والبيئة", "en": "Nature & Environment"},
    "historical_cultural": {"ar": "تاريخ وثقافة", "en": "Historical & Cultural"},
    "bedtime": {"ar": "قصص ما قبل النوم", "en": "Bedtime Stories"},
    "science_discovery": {"ar": "العلوم والاكتشاف", "en": "Science & Discovery"},
    "religious_cultural": {"ar": "قيم دينية وتراثية", "en": "Religious & Cultural"},
    "custom": {"ar": "قصة مخصصة", "en": "Custom Story"},
}

AGE_GROUPS: Dict[str, Dict[str, Any]] = {
    "3-5": {
        "label_ar": "3–5 سنوات (مرحلة ما قبل المدرسة)",
        "label_en": "3–5 years (Preschool)",
        "max_words_per_page": 26,
        "sentences_per_page": (1, 2),
        "recommended_font_pt": 20.0,
        "detail_density": "low",
        "stroke_width_px": 7,
        "max_scene_objects": 3,
        "maze_grid": 5,
        "dot_count": 10,
    },
    "6-8": {
        "label_ar": "6–8 سنوات (المرحلة الابتدائية المبكرة)",
        "label_en": "6–8 years (Early Readers)",
        "max_words_per_page": 48,
        "sentences_per_page": (2, 4),
        "recommended_font_pt": 16.0,
        "detail_density": "medium",
        "stroke_width_px": 5,
        "max_scene_objects": 5,
        "maze_grid": 8,
        "dot_count": 16,
    },
    "9-12": {
        "label_ar": "9–12 سنة (القارئ المستقل)",
        "label_en": "9–12 years (Middle Grade)",
        "max_words_per_page": 78,
        "sentences_per_page": (3, 5),
        "recommended_font_pt": 14.0,
        "detail_density": "high",
        "stroke_width_px": 4,
        "max_scene_objects": 7,
        "maze_grid": 11,
        "dot_count": 24,
    },
}

STORY_STAGES: Tuple[str, ...] = (
    "introduction",
    "character_introduction",
    "main_event",
    "challenge",
    "discovery_exploration",
    "resolution",
    "positive_conclusion",
    "moral_takeaway",
)

WRITING_STYLES: Tuple[str, ...] = (
    "playful",
    "warm_storybook",
    "rhyming",
    "curious_explorer",
    "gentle_bedtime",
    "classic_fable",
)

NARRATION_STYLES: Tuple[str, ...] = (
    "third_person_warm",
    "first_person_child",
    "interactive_questions",
    "mentor_narrator",
)

ILLUSTRATION_STYLES: Dict[str, Dict[str, Any]] = {
    "cute_cartoon_line_art": {
        "name_ar": "رسوم كرتونية لطيفة (خطوط واضحة)",
        "name_en": "Cute Cartoon Line Art",
        "prompt_directive": (
            "cute children's cartoon coloring book line art, smooth rounded black outlines, "
            "expressive big friendly eyes, clean closed coloring shapes, pure white background"
        ),
        "stroke_multiplier": 1.05,
        "roundness": 1.0,
        "ornament_level": 1,
    },
    "classic_coloring_book": {
        "name_ar": "كتاب تلوين كلاسيكي للأطفال",
        "name_en": "Classic Children's Coloring Book",
        "prompt_directive": (
            "classic published children's coloring book illustration, crisp uniform black ink line art, "
            "balanced large colorable regions, pure white background, no shading"
        ),
        "stroke_multiplier": 1.0,
        "roundness": 0.85,
        "ornament_level": 1,
    },
    "kawaii_coloring": {
        "name_ar": "أسلوب كاواي لطيف للتلوين",
        "name_en": "Kawaii Coloring Style",
        "prompt_directive": (
            "kawaii children's coloring page, adorable chibi proportions, bold clean black outlines, "
            "simple joyful shapes, little star sparkles, pure white background"
        ),
        "stroke_multiplier": 1.15,
        "roundness": 1.2,
        "ornament_level": 2,
    },
    "simple_preschool": {
        "name_ar": "تلوين بسيط لرياض الأطفال",
        "name_en": "Simple Preschool Coloring",
        "prompt_directive": (
            "simple preschool coloring book page, very thick bold clean black outlines, "
            "extra large easy-to-color closed shapes, minimal uncluttered background, pure white background"
        ),
        "stroke_multiplier": 1.4,
        "roundness": 1.1,
        "ornament_level": 0,
    },
    "detailed_advanced": {
        "name_ar": "تلوين مفصّل متقدم",
        "name_en": "Detailed Advanced Coloring",
        "prompt_directive": (
            "detailed children's coloring book line art for older kids, fine crisp consistent black outlines, "
            "layered botanical and architectural background details, clean closed regions, pure white background"
        ),
        "stroke_multiplier": 0.8,
        "roundness": 0.75,
        "ornament_level": 3,
    },
    "whimsical_fantasy": {
        "name_ar": "خطوط خيالية ساحرة",
        "name_en": "Whimsical Fantasy Line Art",
        "prompt_directive": (
            "whimsical fairytale coloring book line art, enchanting curved black ink lines, "
            "magical stars and swirling clouds in clean line art, pure white background"
        ),
        "stroke_multiplier": 0.95,
        "roundness": 1.05,
        "ornament_level": 2,
    },
    "educational_illustration": {
        "name_ar": "رسوم تعليمية واضحة",
        "name_en": "Educational Illustration",
        "prompt_directive": (
            "clear educational children's coloring illustration, accurate well-defined objects, "
            "clean black technical-friendly outlines, easy to identify parts, pure white background"
        ),
        "stroke_multiplier": 0.95,
        "roundness": 0.65,
        "ornament_level": 1,
    },
    "storybook_character": {
        "name_ar": "رسوم شخصيات قصصية",
        "name_en": "Storybook Character Illustration",
        "prompt_directive": (
            "classic picture-book character line art for coloring, expressive body language, "
            "charming storybook framing, clean black outlines on pure white background"
        ),
        "stroke_multiplier": 1.0,
        "roundness": 0.9,
        "ornament_level": 2,
    },
}

ACTIVITY_TYPES: Dict[str, Dict[str, str]] = {
    "find_differences": {"ar": "أوجد الاختلافات", "en": "Find the Differences"},
    "connect_the_dots": {"ar": "وصّل النقاط", "en": "Connect the Dots"},
    "complete_drawing": {"ar": "أكمل الرسم", "en": "Complete the Drawing"},
    "match_objects": {"ar": "طابق الأشكال", "en": "Match the Objects"},
    "count_animals": {"ar": "عُدّ الكائنات", "en": "Count the Animals"},
    "hidden_objects": {"ar": "ابحث عن الأشياء المخفية", "en": "Find Hidden Objects"},
    "simple_maze": {"ar": "متاهة المغامرة", "en": "Adventure Maze"},
    "alphabet_coloring": {"ar": "لوّن الحرف", "en": "Alphabet Coloring"},
    "number_coloring": {"ar": "لوّن الرقم", "en": "Number Coloring"},
    "draw_your_ending": {"ar": "ارسم نهايتك الخاصة", "en": "Draw Your Own Ending"},
}

PAGE_TEMPLATES: Tuple[str, ...] = (
    "full_page",
    "text_above",
    "text_below",
    "text_side",
    "cover",
    "introduction",
    "character_intro",
    "activity",
    "closing",
)


@dataclass(frozen=True)
class PageFormatSpec:
    name: str
    width_mm: float
    height_mm: float

    @property
    def width_pt(self) -> float:
        return round(self.width_mm * 72.0 / 25.4, 3)

    @property
    def height_pt(self) -> float:
        return round(self.height_mm * 72.0 / 25.4, 3)

    def pixel_size(self, dpi: int = 300) -> Tuple[int, int]:
        return (
            max(300, int(round(self.width_mm * dpi / 25.4))),
            max(300, int(round(self.height_mm * dpi / 25.4))),
        )


PAGE_FORMATS: Dict[str, PageFormatSpec] = {
    "a4_portrait": PageFormatSpec("a4_portrait", 210.0, 297.0),
    "a4_landscape": PageFormatSpec("a4_landscape", 297.0, 210.0),
    "us_letter": PageFormatSpec("us_letter", 215.9, 279.4),
    "square": PageFormatSpec("square", 210.0, 210.0),
}


def resolve_page_format(
    page_format: str,
    custom_width_mm: Optional[float] = None,
    custom_height_mm: Optional[float] = None,
) -> PageFormatSpec:
    key = (page_format or "a4_portrait").strip().lower()
    if key == "custom":
        w = float(custom_width_mm or 210.0)
        h = float(custom_height_mm or 297.0)
        if not (80.0 <= w <= 450.0 and 80.0 <= h <= 450.0):
            raise ValidationError("Custom page dimensions must be between 80mm and 450mm")
        return PageFormatSpec("custom", w, h)
    if key not in PAGE_FORMATS:
        raise ValidationError("Unsupported page_format %r; expected one of %s" % (page_format, sorted(PAGE_FORMATS)))
    return PAGE_FORMATS[key]


@dataclass
class CharacterProfile:
    character_id: str
    name: str
    description: str = ""
    species: str = "child"
    age_category: str = "child_6_8"
    face_shape: str = "round"
    clothing: str = "classic overalls and t-shirt"
    hair_or_fur: str = "short neat hair"
    accessories: List[str] = field(default_factory=list)
    distinctive_features: List[str] = field(default_factory=list)
    body_proportions: Dict[str, float] = field(
        default_factory=lambda: {
            "head_ratio": 0.40,
            "torso_ratio": 0.34,
            "limb_ratio": 0.26,
            "height_scale": 1.0,
        }
    )
    personality: str = "curious, kind, and brave"
    reference_image: Optional[str] = None
    visual_instructions: str = ""
    approved: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> List[str]:
        errors: List[str] = []
        if not re.match(r"^[a-z0-9][a-z0-9_-]*$", self.character_id or ""):
            errors.append("character_id must match ^[a-z0-9][a-z0-9_-]*$ (got %r)" % self.character_id)
        if not (self.name or "").strip():
            errors.append("character %s name cannot be empty" % self.character_id)
        if not (self.species or "").strip():
            errors.append("character %s species cannot be empty" % self.character_id)
        props = self.body_proportions or {}
        for k, (lo, hi) in (
            ("head_ratio", (0.2, 0.65)),
            ("torso_ratio", (0.15, 0.55)),
            ("limb_ratio", (0.1, 0.45)),
            ("height_scale", (0.5, 1.6)),
        ):
            val = props.get(k)
            if val is not None and not (lo <= float(val) <= hi):
                errors.append("character %s body_proportions.%s=%r out of [%s, %s]" % (self.character_id, k, val, lo, hi))
        return errors

    def consistency_lock_prompt(self) -> str:
        """Build a deterministic, verbatim visual lock sentence for every scene prompt."""
        acc = ", ".join(self.accessories) if self.accessories else "no extra accessories"
        feats = ", ".join(self.distinctive_features) if self.distinctive_features else "friendly warm smile"
        base = (
            f"Character {self.name} (id={self.character_id}): {self.species}, {self.age_category}, "
            f"{self.face_shape} face shape, {self.hair_or_fur}, wearing {self.clothing}, "
            f"accessories: {acc}, distinctive features: {feats}, "
            f"proportions head={self.body_proportions.get('head_ratio', 0.4):.2f}/scale={self.body_proportions.get('height_scale', 1.0):.2f}"
        )
        if self.visual_instructions:
            base += f". Extra lock: {self.visual_instructions}"
        return base

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CharacterProfile":
        if not isinstance(data, dict):
            raise ValidationError("CharacterProfile must be a JSON object")
        cid = str(data.get("character_id") or data.get("id") or slugify(str(data.get("name", "hero")), "hero"))
        props = dict(
            {
                "head_ratio": 0.40,
                "torso_ratio": 0.34,
                "limb_ratio": 0.26,
                "height_scale": 1.0,
            }
        )
        if isinstance(data.get("body_proportions"), dict):
            for k, v in data["body_proportions"].items():
                props[str(k)] = float(v)
        return cls(
            character_id=cid,
            name=str(data.get("name") or cid),
            description=str(data.get("description") or ""),
            species=str(data.get("species") or "child"),
            age_category=str(data.get("age_category") or "child_6_8"),
            face_shape=str(data.get("face_shape") or "round"),
            clothing=str(data.get("clothing") or "classic overalls and t-shirt"),
            hair_or_fur=str(data.get("hair_or_fur") or "short neat hair"),
            accessories=[str(x) for x in (data.get("accessories") or []) if str(x).strip()],
            distinctive_features=[str(x) for x in (data.get("distinctive_features") or []) if str(x).strip()],
            body_proportions=props,
            personality=str(data.get("personality") or "curious, kind, and brave"),
            reference_image=data.get("reference_image"),
            visual_instructions=str(data.get("visual_instructions") or ""),
            approved=bool(data.get("approved", False)),
            metadata=dict(data.get("metadata") or {}),
        )


@dataclass
class StoryConfig:
    title: str
    language: str = "ar"
    age_group: str = "6-8"
    category: str = "adventure"
    page_count: int = 8
    main_characters: List[Any] = field(default_factory=list)
    location: str = ""
    main_objective: str = ""
    educational_message: str = ""
    moral_lesson: str = ""
    complexity: str = "moderate"
    writing_style: str = "warm_storybook"
    narration_style: str = "third_person_warm"
    illustration_style: str = "classic_coloring_book"
    subtitle: str = ""
    author: str = ""
    dedication: str = ""
    activities: List[str] = field(default_factory=list)
    custom_story_pages: List[Dict[str, Any]] = field(default_factory=list)
    include_intro_page: bool = True
    include_character_intro_page: bool = True
    include_closing_page: bool = True

    def validate(self) -> List[str]:
        errors: List[str] = []
        if not (self.title or "").strip():
            errors.append("story_config.title cannot be empty")
        if self.language not in ("ar", "en"):
            errors.append("story_config.language must be 'ar' or 'en' (got %r)" % self.language)
        if self.age_group not in AGE_GROUPS:
            errors.append("story_config.age_group must be one of %s" % sorted(AGE_GROUPS))
        if self.category not in STORY_CATEGORIES:
            errors.append("story_config.category must be one of %s" % sorted(STORY_CATEGORIES))
        if isinstance(self.page_count, bool) or not (4 <= int(self.page_count) <= 32):
            errors.append("story_config.page_count must be between 4 and 32")
        if self.complexity not in ("simple", "moderate", "rich"):
            errors.append("story_config.complexity must be simple, moderate, or rich")
        if self.writing_style not in WRITING_STYLES:
            errors.append("story_config.writing_style must be one of %s" % list(WRITING_STYLES))
        if self.narration_style not in NARRATION_STYLES:
            errors.append("story_config.narration_style must be one of %s" % list(NARRATION_STYLES))
        if self.illustration_style not in ILLUSTRATION_STYLES:
            errors.append("story_config.illustration_style must be one of %s" % sorted(ILLUSTRATION_STYLES))
        for act in self.activities:
            if act not in ACTIVITY_TYPES:
                errors.append("Unsupported activity type: %r" % act)
        return errors

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "StoryConfig":
        if not isinstance(data, dict):
            raise ValidationError("story_config must be a JSON object")
        return cls(
            title=str(data.get("title") or ""),
            subtitle=str(data.get("subtitle") or ""),
            language=str(data.get("language") or "ar").lower(),
            age_group=str(data.get("age_group") or "6-8"),
            category=str(data.get("category") or "adventure"),
            page_count=int(data.get("page_count", 8)),
            main_characters=list(data.get("main_characters") or []),
            location=str(data.get("location") or ""),
            main_objective=str(data.get("main_objective") or ""),
            educational_message=str(data.get("educational_message") or ""),
            moral_lesson=str(data.get("moral_lesson") or ""),
            complexity=str(data.get("complexity") or "moderate"),
            writing_style=str(data.get("writing_style") or "warm_storybook"),
            narration_style=str(data.get("narration_style") or "third_person_warm"),
            illustration_style=str(data.get("illustration_style") or "classic_coloring_book"),
            author=str(data.get("author") or ""),
            dedication=str(data.get("dedication") or ""),
            activities=[str(a) for a in (data.get("activities") or [])],
            custom_story_pages=list(data.get("custom_story_pages") or []),
            include_intro_page=bool(data.get("include_intro_page", True)),
            include_character_intro_page=bool(data.get("include_character_intro_page", True)),
            include_closing_page=bool(data.get("include_closing_page", True)),
        )


@dataclass
class LayoutConfig:
    page_format: str = "a4_portrait"
    custom_width_mm: Optional[float] = None
    custom_height_mm: Optional[float] = None
    dpi: int = 300
    default_story_template: str = "text_below"
    font_family: str = "tajawal"
    font_size_pt: Optional[float] = None
    text_alignment: str = "auto"
    illustration_position: str = "top"
    margin_mm: float = 16.0
    border_style: str = "rounded"
    page_background: str = "#FFFFFF"
    show_page_numbers: bool = True

    def format_spec(self) -> PageFormatSpec:
        return resolve_page_format(self.page_format, self.custom_width_mm, self.custom_height_mm)

    def validate(self) -> List[str]:
        errors: List[str] = []
        try:
            self.format_spec()
        except ValidationError as exc:
            errors.append(str(exc))
        if not (150 <= int(self.dpi) <= 600):
            errors.append("layout_config.dpi must be between 150 and 600")
        if self.default_story_template not in ("full_page", "text_above", "text_below", "text_side"):
            errors.append("layout_config.default_story_template invalid: %r" % self.default_story_template)
        if self.font_family not in ("tajawal", "cairo", "inter"):
            errors.append("layout_config.font_family must be tajawal, cairo, or inter")
        if self.text_alignment not in ("auto", "left", "center", "right"):
            errors.append("layout_config.text_alignment invalid: %r" % self.text_alignment)
        if self.illustration_position not in ("top", "bottom", "left", "right", "center"):
            errors.append("layout_config.illustration_position invalid: %r" % self.illustration_position)
        if not (8.0 <= float(self.margin_mm) <= 40.0):
            errors.append("layout_config.margin_mm must be between 8 and 40")
        if self.border_style not in ("none", "clean", "rounded", "double", "stars", "storybook"):
            errors.append("layout_config.border_style invalid: %r" % self.border_style)
        if not re.match(r"^#[0-9a-fA-F]{6}$", self.page_background or ""):
            errors.append("layout_config.page_background must be a 6-digit hex color")
        return errors

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "LayoutConfig":
        if not data:
            return cls()
        return cls(
            page_format=str(data.get("page_format") or "a4_portrait"),
            custom_width_mm=float(data["custom_width_mm"]) if data.get("custom_width_mm") is not None else None,
            custom_height_mm=float(data["custom_height_mm"]) if data.get("custom_height_mm") is not None else None,
            dpi=int(data.get("dpi", 300)),
            default_story_template=str(data.get("default_story_template") or "text_below"),
            font_family=str(data.get("font_family") or "tajawal").lower(),
            font_size_pt=float(data["font_size_pt"]) if data.get("font_size_pt") is not None else None,
            text_alignment=str(data.get("text_alignment") or "auto").lower(),
            illustration_position=str(data.get("illustration_position") or "top").lower(),
            margin_mm=float(data.get("margin_mm", 16.0)),
            border_style=str(data.get("border_style") or "rounded").lower(),
            page_background=str(data.get("page_background") or "#FFFFFF"),
            show_page_numbers=bool(data.get("show_page_numbers", True)),
        )


@dataclass
class ProviderConfig:
    """Provider settings persisted in project files (never stores API secrets)."""

    image_provider: str = "local-lineart"
    image_model: str = "coloring-lineart-v1"
    fallback_providers: List[str] = field(default_factory=list)
    allow_paid_providers: bool = False
    max_budget_usd: Optional[float] = None
    story_provider: str = "offline"

    def sanitized_dict(self) -> Dict[str, Any]:
        return {
            "image_provider": self.image_provider,
            "image_model": self.image_model,
            "fallback_providers": list(self.fallback_providers),
            "allow_paid_providers": bool(self.allow_paid_providers),
            "max_budget_usd": self.max_budget_usd,
            "story_provider": self.story_provider,
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "ProviderConfig":
        if not data:
            return cls()
        return cls(
            image_provider=str(data.get("image_provider") or "local-lineart"),
            image_model=str(data.get("image_model") or "coloring-lineart-v1"),
            fallback_providers=[str(x) for x in (data.get("fallback_providers") or [])],
            allow_paid_providers=bool(data.get("allow_paid_providers", False)),
            max_budget_usd=float(data["max_budget_usd"]) if data.get("max_budget_usd") is not None else None,
            story_provider=str(data.get("story_provider") or "offline"),
        )


@dataclass
class StoryPage:
    page_number: int
    stage: str
    heading: str
    text: str
    scene_summary: str
    characters_appearing: List[str] = field(default_factory=list)
    environment: str = "forest"
    main_action: str = "exploring"
    emotion: str = "happy"
    important_objects: List[str] = field(default_factory=list)
    template: str = "text_below"

    def validate(self) -> List[str]:
        errors: List[str] = []
        if self.page_number < 1:
            errors.append("StoryPage page_number must be >= 1")
        if not (self.text or "").strip():
            errors.append("StoryPage %d text cannot be empty" % self.page_number)
        if not (self.scene_summary or "").strip():
            errors.append("StoryPage %d scene_summary cannot be empty" % self.page_number)
        return errors

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "StoryPage":
        return cls(
            page_number=int(data["page_number"]),
            stage=str(data.get("stage") or "main_event"),
            heading=str(data.get("heading") or ""),
            text=str(data.get("text") or ""),
            scene_summary=str(data.get("scene_summary") or ""),
            characters_appearing=[str(c) for c in (data.get("characters_appearing") or [])],
            environment=str(data.get("environment") or "forest"),
            main_action=str(data.get("main_action") or "exploring"),
            emotion=str(data.get("emotion") or "happy"),
            important_objects=[str(o) for o in (data.get("important_objects") or [])],
            template=str(data.get("template") or "text_below"),
        )


@dataclass
class StoryDraft:
    title: str
    subtitle: str
    language: str
    age_group: str
    category: str
    introduction_text: str
    closing_text: str
    moral_takeaway: str
    educational_takeaway: str
    pages: List[StoryPage] = field(default_factory=list)
    approved: bool = False

    def validate(self) -> List[str]:
        errors: List[str] = []
        if not self.title.strip():
            errors.append("StoryDraft title cannot be empty")
        if not self.pages:
            errors.append("StoryDraft must have at least one page")
        seen_nums = set()
        for page in self.pages:
            errors.extend(page.validate())
            if page.page_number in seen_nums:
                errors.append("Duplicate story page_number: %d" % page.page_number)
            seen_nums.add(page.page_number)
        return errors

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "subtitle": self.subtitle,
            "language": self.language,
            "age_group": self.age_group,
            "category": self.category,
            "introduction_text": self.introduction_text,
            "closing_text": self.closing_text,
            "moral_takeaway": self.moral_takeaway,
            "educational_takeaway": self.educational_takeaway,
            "pages": [p.to_dict() for p in self.pages],
            "approved": self.approved,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "StoryDraft":
        return cls(
            title=str(data.get("title") or ""),
            subtitle=str(data.get("subtitle") or ""),
            language=str(data.get("language") or "ar"),
            age_group=str(data.get("age_group") or "6-8"),
            category=str(data.get("category") or "adventure"),
            introduction_text=str(data.get("introduction_text") or ""),
            closing_text=str(data.get("closing_text") or ""),
            moral_takeaway=str(data.get("moral_takeaway") or ""),
            educational_takeaway=str(data.get("educational_takeaway") or ""),
            pages=[StoryPage.from_dict(p) for p in (data.get("pages") or [])],
            approved=bool(data.get("approved", False)),
        )


@dataclass
class ManualReviewState:
    status: str = "pending_review"  # pending_review | approved | needs_regeneration
    reviewer_notes: str = ""
    reviewed_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "ManualReviewState":
        if not data:
            return cls()
        return cls(
            status=str(data.get("status") or "pending_review"),
            reviewer_notes=str(data.get("reviewer_notes") or ""),
            reviewed_at=data.get("reviewed_at"),
        )


@dataclass
class IllustrationQualityResult:
    image_path: str
    status: str  # PASS | WARN | FAIL
    checks: List[Dict[str, Any]] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    flagged_for_regeneration: bool = False
    manual_review_note: str = (
        "Automated pixel/line-art metrics check dimensions, white background, color contamination, "
        "and contrast heuristics, but cannot detect all artistic or anatomical defects. Manual visual review is required."
    )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> Optional["IllustrationQualityResult"]:
        if not data:
            return None
        return cls(
            image_path=str(data.get("image_path") or ""),
            status=str(data.get("status") or "WARN"),
            checks=list(data.get("checks") or []),
            metrics=dict(data.get("metrics") or {}),
            flagged_for_regeneration=bool(data.get("flagged_for_regeneration", False)),
            manual_review_note=str(data.get("manual_review_note") or ""),
        )


@dataclass
class StoryboardScene:
    scene_id: str
    page_number: int
    story_text: str
    scene_description: str
    characters_appearing: List[str] = field(default_factory=list)
    character_positions: Dict[str, str] = field(default_factory=dict)
    environment: str = "forest"
    main_action: str = "exploring"
    emotion: str = "happy"
    important_objects: List[str] = field(default_factory=list)
    camera_composition: str = "wide_establishing"
    illustration_style: str = "classic_coloring_book"
    generation_prompt: str = ""
    negative_prompt: str = ""
    expected_visual_elements: List[str] = field(default_factory=list)
    template: str = "text_below"
    seed: int = 1001
    illustration_path: Optional[str] = None
    quality_result: Optional[IllustrationQualityResult] = None
    manual_review: ManualReviewState = field(default_factory=ManualReviewState)
    generation_status: str = "pending"  # pending | generated | approved | failed | manual_replaced
    generation_attempts: int = 0

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["quality_result"] = self.quality_result.to_dict() if self.quality_result else None
        d["manual_review"] = self.manual_review.to_dict()
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "StoryboardScene":
        return cls(
            scene_id=str(data.get("scene_id") or f"scene-{int(data.get('page_number', 1)):02d}"),
            page_number=int(data["page_number"]),
            story_text=str(data.get("story_text") or ""),
            scene_description=str(data.get("scene_description") or ""),
            characters_appearing=[str(c) for c in (data.get("characters_appearing") or [])],
            character_positions={str(k): str(v) for k, v in (data.get("character_positions") or {}).items()},
            environment=str(data.get("environment") or "forest"),
            main_action=str(data.get("main_action") or "exploring"),
            emotion=str(data.get("emotion") or "happy"),
            important_objects=[str(o) for o in (data.get("important_objects") or [])],
            camera_composition=str(data.get("camera_composition") or "wide_establishing"),
            illustration_style=str(data.get("illustration_style") or "classic_coloring_book"),
            generation_prompt=str(data.get("generation_prompt") or ""),
            negative_prompt=str(data.get("negative_prompt") or ""),
            expected_visual_elements=[str(e) for e in (data.get("expected_visual_elements") or [])],
            template=str(data.get("template") or "text_below"),
            seed=int(data.get("seed", 1001)),
            illustration_path=data.get("illustration_path"),
            quality_result=IllustrationQualityResult.from_dict(data.get("quality_result")),
            manual_review=ManualReviewState.from_dict(data.get("manual_review")),
            generation_status=str(data.get("generation_status") or "pending"),
            generation_attempts=int(data.get("generation_attempts", 0)),
        )


@dataclass
class Storyboard:
    scenes: List[StoryboardScene] = field(default_factory=list)
    cover_prompt: str = ""
    cover_negative_prompt: str = ""
    cover_image_path: Optional[str] = None
    cover_quality: Optional[IllustrationQualityResult] = None
    approved: bool = False

    def validate(self) -> List[str]:
        errors: List[str] = []
        if not self.scenes:
            errors.append("Storyboard must contain at least one scene")
        expected_nums = list(range(1, len(self.scenes) + 1))
        actual_nums = [s.page_number for s in self.scenes]
        if actual_nums != expected_nums:
            errors.append("Storyboard page numbers must be sequential 1..N (got %s)" % actual_nums)
        for scene in self.scenes:
            if not scene.generation_prompt.strip():
                errors.append("Scene %d missing generation_prompt" % scene.page_number)
            if not scene.negative_prompt.strip():
                errors.append("Scene %d missing negative_prompt" % scene.page_number)
        return errors

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenes": [s.to_dict() for s in self.scenes],
            "cover_prompt": self.cover_prompt,
            "cover_negative_prompt": self.cover_negative_prompt,
            "cover_image_path": self.cover_image_path,
            "cover_quality": self.cover_quality.to_dict() if self.cover_quality else None,
            "approved": self.approved,
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> Optional["Storyboard"]:
        if not data:
            return None
        return cls(
            scenes=[StoryboardScene.from_dict(s) for s in (data.get("scenes") or [])],
            cover_prompt=str(data.get("cover_prompt") or ""),
            cover_negative_prompt=str(data.get("cover_negative_prompt") or ""),
            cover_image_path=data.get("cover_image_path"),
            cover_quality=IllustrationQualityResult.from_dict(data.get("cover_quality")),
            approved=bool(data.get("approved", False)),
        )


@dataclass
class ActivityPage:
    activity_id: str
    activity_type: str
    title: str
    instructions: str
    age_group: str
    language: str
    payload: Dict[str, Any] = field(default_factory=dict)
    illustration_path: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ActivityPage":
        return cls(
            activity_id=str(data.get("activity_id") or str(uuid4())[:8]),
            activity_type=str(data["activity_type"]),
            title=str(data.get("title") or ""),
            instructions=str(data.get("instructions") or ""),
            age_group=str(data.get("age_group") or "6-8"),
            language=str(data.get("language") or "ar"),
            payload=dict(data.get("payload") or {}),
            illustration_path=data.get("illustration_path"),
        )


@dataclass
class GenerationHistoryEntry:
    timestamp: str
    step: str
    target: str
    provider: str
    status: str
    estimated_cost_usd: float = 0.0
    actual_cost_usd: Optional[float] = None
    detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GenerationHistoryEntry":
        return cls(
            timestamp=str(data.get("timestamp") or utc_now()),
            step=str(data.get("step") or ""),
            target=str(data.get("target") or ""),
            provider=str(data.get("provider") or "offline"),
            status=str(data.get("status") or "ok"),
            estimated_cost_usd=float(data.get("estimated_cost_usd", 0.0)),
            actual_cost_usd=float(data["actual_cost_usd"]) if data.get("actual_cost_usd") is not None else None,
            detail=str(data.get("detail") or ""),
        )


@dataclass
class BookProject:
    project_id: str
    slug: str
    story_config: StoryConfig
    layout_config: LayoutConfig = field(default_factory=LayoutConfig)
    provider_config: ProviderConfig = field(default_factory=ProviderConfig)
    characters: Dict[str, CharacterProfile] = field(default_factory=dict)
    story: Optional[StoryDraft] = None
    storyboard: Optional[Storyboard] = None
    activities: List[ActivityPage] = field(default_factory=list)
    assembled_pages: List[Dict[str, Any]] = field(default_factory=list)
    exports: Dict[str, Any] = field(default_factory=dict)
    workflow_state: Dict[str, str] = field(default_factory=dict)
    history: List[GenerationHistoryEntry] = field(default_factory=list)
    schema_version: str = "1.0"
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "project_id": self.project_id,
            "slug": self.slug,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "story_config": self.story_config.to_dict(),
            "layout_config": self.layout_config.to_dict(),
            "provider_config": self.provider_config.sanitized_dict(),
            "characters": {k: v.to_dict() for k, v in self.characters.items()},
            "story": self.story.to_dict() if self.story else None,
            "storyboard": self.storyboard.to_dict() if self.storyboard else None,
            "activities": [a.to_dict() for a in self.activities],
            "assembled_pages": list(self.assembled_pages),
            "exports": dict(self.exports),
            "workflow_state": dict(self.workflow_state),
            "history": [h.to_dict() for h in self.history],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BookProject":
        if not isinstance(data, dict):
            raise ValidationError("BookProject JSON must be an object")
        sc = StoryConfig.from_dict(data["story_config"])
        lc = LayoutConfig.from_dict(data.get("layout_config"))
        pc = ProviderConfig.from_dict(data.get("provider_config"))
        chars = {
            cid: CharacterProfile.from_dict({**raw, "character_id": raw.get("character_id", cid)})
            for cid, raw in (data.get("characters") or {}).items()
        }
        story = StoryDraft.from_dict(data["story"]) if data.get("story") else None
        sb = Storyboard.from_dict(data.get("storyboard"))
        acts = [ActivityPage.from_dict(a) for a in (data.get("activities") or [])]
        hist = [GenerationHistoryEntry.from_dict(h) for h in (data.get("history") or [])]
        return cls(
            schema_version=str(data.get("schema_version") or "1.0"),
            project_id=str(data.get("project_id") or str(uuid4())[:12]),
            slug=str(data.get("slug") or slugify(sc.title, "storybook")),
            created_at=str(data.get("created_at") or utc_now()),
            updated_at=str(data.get("updated_at") or utc_now()),
            story_config=sc,
            layout_config=lc,
            provider_config=pc,
            characters=chars,
            story=story,
            storyboard=sb,
            activities=acts,
            assembled_pages=list(data.get("assembled_pages") or []),
            exports=dict(data.get("exports") or {}),
            workflow_state=dict(data.get("workflow_state") or {}),
            history=hist,
        )
