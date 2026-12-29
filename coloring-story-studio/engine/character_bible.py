"""Character Bible & Cross-Page Visual Consistency Engine.

Maintains immutable visual identity locks for every storybook character, bridges
natively with `allskill_core.visual_bible.VisualBible` and `kids-stories` character
bibles, builds reference-image conditioning payloads for image providers, and tracks
character approval gates.
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from allskill_core.errors import ValidationError
from allskill_core.io import load_json, write_json_atomic
from allskill_core.visual_bible import CharacterReference, VisualBible

from .models import CharacterProfile, ILLUSTRATION_STYLES, slugify


# Curated child-friendly preset templates for quick cast creation when users
# provide character names or rely on category defaults.
DEFAULT_CHARACTER_PRESETS: Dict[str, Dict[str, Any]] = {
    "arnoub": {
        "character_id": "arnoub",
        "name_ar": "أرنوب الصغير",
        "name_en": "Little Arnoub",
        "species": "rabbit",
        "age_category": "child_5_7",
        "face_shape": "round",
        "clothing": "buttoned overalls with front carrot pocket over a striped t-shirt",
        "hair_or_fur": "soft fluffy fur tuft between two tall upright rabbit ears",
        "accessories": ["carrot_pocket_badge", "explorer_satchel"],
        "distinctive_features": ["tall upright ears with one slight tip curve", "big cheerful eyes", "fluffy round tail"],
        "body_proportions": {"head_ratio": 0.42, "torso_ratio": 0.34, "limb_ratio": 0.24, "height_scale": 0.95},
        "personality": "curious, cheerful, generous, and eager to help friends",
        "personality_ar": "فضولي ومرح وكريم، ويحب مساعدة أصدقائه دائماً",
        "visual_instructions": "Always show tall rabbit ears, round cheeks, and buttoned overalls with small carrot emblem on the chest pocket.",
    },
    "salma": {
        "character_id": "salma",
        "name_ar": "سلمى",
        "name_en": "Salma",
        "species": "girl",
        "age_category": "child_6_8",
        "face_shape": "round",
        "clothing": "knee-length storybook dress with a big star emblem and comfortable shoes",
        "hair_or_fur": "shoulder-length wavy hair tied with a prominent ribbon bow",
        "accessories": ["ribbon_bow", "star_emblem", "backpack"],
        "distinctive_features": ["large hair bow on top left", "star emblem on dress front", "bright expressive smile"],
        "body_proportions": {"head_ratio": 0.39, "torso_ratio": 0.35, "limb_ratio": 0.26, "height_scale": 1.02},
        "personality": "imaginative, observant, kind, and courageous",
        "personality_ar": "ذكية وخيالية، لطيفة وشجاعة وتحب الاستكشاف",
        "visual_instructions": "Keep ribbon hair bow, wavy hair length, and star-emblem dress identical in every scene.",
    },
    "karim": {
        "character_id": "karim",
        "name_ar": "كريم",
        "name_en": "Karim",
        "species": "boy",
        "age_category": "child_6_8",
        "face_shape": "oval",
        "clothing": "striped adventurer t-shirt, explorer vest with pockets, and rolled-cuff trousers",
        "hair_or_fur": "short curly hair with a playful front wave",
        "accessories": ["round_glasses", "magnifying_glass"],
        "distinctive_features": ["neat round glasses", "curly front wave", "two-pocket explorer vest"],
        "body_proportions": {"head_ratio": 0.39, "torso_ratio": 0.35, "limb_ratio": 0.26, "height_scale": 1.04},
        "personality": "thoughtful, inventive, loyal, and enthusiastic about discovery",
        "personality_ar": "مبتكر ومحب للاكتشاف، مخلص ومتحمس لتجربة الأفكار الجديدة",
        "visual_instructions": "Keep round glasses, short curly hair, and pocketed explorer vest identical across all pages.",
    },
    "mishmish": {
        "character_id": "mishmish",
        "name_ar": "القط مشمش",
        "name_en": "Mishmish the Cat",
        "species": "cat",
        "age_category": "young_pet",
        "face_shape": "round",
        "clothing": "striped scarf and cozy neck collar with a small round bell",
        "hair_or_fur": "soft fur with three forehead stripes and fluffy curved tail",
        "accessories": ["bell_collar", "striped_scarf"],
        "distinctive_features": ["pointed cat ears", "three forehead stripes", "round collar bell", "long curved tail"],
        "body_proportions": {"head_ratio": 0.43, "torso_ratio": 0.33, "limb_ratio": 0.24, "height_scale": 0.88},
        "personality": "playful, gentle, agile, and affectionate",
        "personality_ar": "لعوب ولطيف ورشيق، ينشر البهجة أينما ذهب",
        "visual_instructions": "Always keep pointed ears, whiskers, three forehead stripes, and bell collar visible.",
    },
    "hekma": {
        "character_id": "hekma",
        "name_ar": "البومة حكمة",
        "name_en": "Wise Owl Hekma",
        "species": "owl",
        "age_category": "wise_mentor",
        "face_shape": "heart",
        "clothing": "cozy knitted scarf and mentor vest",
        "hair_or_fur": "layered scalloped wing feathers and small ear tufts",
        "accessories": ["round_glasses", "lantern"],
        "distinctive_features": ["large round glasses", "scalloped belly feathers", "small tufted ears"],
        "body_proportions": {"head_ratio": 0.46, "torso_ratio": 0.38, "limb_ratio": 0.16, "height_scale": 0.92},
        "personality": "wise, patient, warm storyteller who encourages children",
        "personality_ar": "حكيمة وصبورة، تحب القصص وتشجّع الأطفال بلطف",
        "visual_instructions": "Preserve large round spectacles, scalloped chest feathers, and cozy scarf in every appearance.",
    },
    "fofo": {
        "character_id": "fofo",
        "name_ar": "الثعلب فوفو",
        "name_en": "Fofo the Fox",
        "species": "fox",
        "age_category": "child_6_8",
        "face_shape": "heart",
        "clothing": "adventure tunic with wooden belt and boots",
        "hair_or_fur": "pointed fox ears and big bushy tail with white tip pattern",
        "accessories": ["explorer_hat", "compass"],
        "distinctive_features": ["big bushy tail", "pointed ears", "friendly snout", "explorer hat"],
        "body_proportions": {"head_ratio": 0.41, "torso_ratio": 0.34, "limb_ratio": 0.25, "height_scale": 0.96},
        "personality": "clever, upbeat, helpful, and adventurous",
        "personality_ar": "ذكي ومتفائل، يحب المغامرة ومساعدة الجميع",
        "visual_instructions": "Always draw pointed fox ears, big bushy tail with tip outline, and adventure tunic.",
    },
    "dobo": {
        "character_id": "dobo",
        "name_ar": "الدب دبدوب",
        "name_en": "Dobo the Bear",
        "species": "bear",
        "age_category": "child_5_8",
        "face_shape": "round",
        "clothing": "cozy buttoned sweater with star patch",
        "hair_or_fur": "round bear ears and soft round snout",
        "accessories": ["striped_scarf", "backpack"],
        "distinctive_features": ["round ears", "friendly oval muzzle", "star-patch sweater"],
        "body_proportions": {"head_ratio": 0.40, "torso_ratio": 0.38, "limb_ratio": 0.22, "height_scale": 1.12},
        "personality": "warm-hearted, calm, strong, and protective of friends",
        "personality_ar": "طيب القلب وهادئ، قوي ويحمي أصدقاءه بحب",
        "visual_instructions": "Keep round bear ears, broad huggable torso, and star-patch sweater consistent.",
    },
    "lulu": {
        "character_id": "lulu",
        "name_ar": "السلحفاة لولو",
        "name_en": "Lulu the Turtle",
        "species": "turtle",
        "age_category": "child_5_8",
        "face_shape": "oval",
        "clothing": "patterned hexagonal shell with a small bow ribbon on top",
        "hair_or_fur": "smooth friendly turtle head with cheerful eyes",
        "accessories": ["ribbon_bow", "star_badge"],
        "distinctive_features": ["geometric hexagonal shell", "gentle smile", "small bow on shell rim"],
        "body_proportions": {"head_ratio": 0.35, "torso_ratio": 0.45, "limb_ratio": 0.20, "height_scale": 0.85},
        "personality": "patient, steady, kind, and thoughtful",
        "personality_ar": "صبورة وهادئة، لطيفة وتفكّر بحكمة قبل كل خطوة",
        "visual_instructions": "Keep the geometric hexagonal shell pattern and bow consistent on every page.",
    },
    "maya": {
        "character_id": "maya",
        "name_ar": "مايا",
        "name_en": "Maya",
        "species": "girl",
        "age_category": "child_3_5",
        "face_shape": "round",
        "clothing": "pinafore dress with cloud pocket and striped sleeves",
        "hair_or_fur": "two cute curly pigtails with star hair clips",
        "accessories": ["star_clips", "lantern"],
        "distinctive_features": ["two curly pigtails", "cloud-shaped pocket on dress", "joyful big eyes"],
        "body_proportions": {"head_ratio": 0.43, "torso_ratio": 0.33, "limb_ratio": 0.24, "height_scale": 0.96},
        "personality": "gentle, curious, imaginative, and caring",
        "personality_ar": "لطيفة وفضولية، تحب الخيال والاعتناء بمن حولها",
        "visual_instructions": "Always show twin curly pigtails with star clips and cloud-pocket pinafore dress.",
    },
}

_SPECIES_KEYWORDS = {
    "rabbit": ("rabbit", "bunny", "أرنب", "أرنوب", "ارنب", "ارنوب"),
    "cat": ("cat", "kitten", "قط", "قطة", "مشمش", "هر"),
    "owl": ("owl", "بومة", "حكمة"),
    "fox": ("fox", "ثعلب", "فوفو"),
    "bear": ("bear", "دب", "دبدوب"),
    "turtle": ("turtle", "tortoise", "سلحفاة"),
    "dragon": ("dragon", "تنين"),
    "bird": ("bird", "عصفور", "طائر", "حمامة"),
    "girl": ("girl", "سلمى", "مايا", "لينا", "نور", "سارة", "مريم", "بنت", "فتاة", "أميرة"),
    "boy": ("boy", "كريم", "عمر", "أحمد", "يوسف", "سامي", "ولد", "فتى", "أمير"),
    "robot": ("robot", "روبوت", "آلي"),
}


def infer_species_from_name(name: str, fallback: str = "child") -> str:
    low = (name or "").lower()
    for species, words in _SPECIES_KEYWORDS.items():
        if any(w in low for w in words):
            return species
    return fallback


class CharacterBible:
    """Manages the complete cast of a coloring storybook and enforces visual continuity."""

    def __init__(
        self,
        book_title: str,
        illustration_style: str = "classic_coloring_book",
        characters: Optional[Dict[str, CharacterProfile]] = None,
    ):
        self.book_title = book_title
        self.illustration_style = illustration_style
        self.characters: Dict[str, CharacterProfile] = dict(characters or {})

    def add_character(self, profile: CharacterProfile) -> CharacterProfile:
        errors = profile.validate()
        if errors:
            raise ValidationError("Invalid character profile: " + "; ".join(errors))
        self.characters[profile.character_id] = profile
        return profile

    def update_character(self, character_id: str, updates: Dict[str, Any]) -> CharacterProfile:
        if character_id not in self.characters:
            raise ValidationError("Unknown character_id: %s" % character_id)
        merged = self.characters[character_id].to_dict()
        merged.update(updates)
        merged["character_id"] = character_id
        updated = CharacterProfile.from_dict(merged)
        errors = updated.validate()
        if errors:
            raise ValidationError("Invalid character update: " + "; ".join(errors))
        self.characters[character_id] = updated
        return updated

    def get(self, character_id: str) -> CharacterProfile:
        try:
            return self.characters[character_id]
        except KeyError as exc:
            raise ValidationError("Unknown character_id in Character Bible: %s" % character_id) from exc

    def approve_character(self, character_id: str, approved: bool = True) -> CharacterProfile:
        char = self.get(character_id)
        char.approved = bool(approved)
        return char

    def all_approved(self) -> bool:
        return bool(self.characters) and all(c.approved for c in self.characters.values())

    def validate(self, project_root: Optional[Path] = None) -> List[str]:
        errors: List[str] = []
        if not self.characters:
            errors.append("Character Bible must contain at least one character")
        for cid, char in self.characters.items():
            if char.character_id != cid:
                errors.append("Character Bible key %r mismatches character_id %r" % (cid, char.character_id))
            errors.extend(char.validate())
            if project_root and char.reference_image:
                ref = Path(char.reference_image)
                if not ref.is_absolute():
                    ref = project_root / ref
                if not ref.is_file():
                    errors.append("Character %s missing reference image: %s" % (cid, char.reference_image))
        return errors

    def build_character_reference_prompt(self, character_id: str, age_group: str = "6-8") -> Dict[str, str]:
        """Generate a clean character turnaround reference sheet prompt for B&W coloring consistency."""
        char = self.get(character_id)
        style_info = ILLUSTRATION_STYLES.get(self.illustration_style, ILLUSTRATION_STYLES["classic_coloring_book"])
        positive = (
            f"Children's coloring book character reference sheet for {char.name}. "
            f"Front full-body view and friendly portrait bust side by side on pure white background. "
            f"{char.consistency_lock_prompt()}. "
            f"Style: {style_info['prompt_directive']}. "
            f"Target age group {age_group}. Crisp uniform pure black outlines only, closed colorable shapes, "
            f"pure white #FFFFFF background, zero text labels, zero color fills, zero gray shading."
        )
        negative = (
            "color, colored areas, gray shading, gradients, crosshatching, photorealistic textures, "
            "heavy black filled regions, background clutter, text, letters, numbers, watermarks, "
            "broken outlines, inconsistent proportions, extra limbs"
        )
        return {"prompt": positive, "negative_prompt": negative}

    def build_scene_consistency_block(self, character_ids: Sequence[str]) -> str:
        """Return verbatim consistency instructions for all characters appearing in a scene."""
        blocks: List[str] = []
        for cid in character_ids:
            if cid in self.characters:
                blocks.append(self.characters[cid].consistency_lock_prompt())
        if not blocks:
            return ""
        return (
            "STRICT CHARACTER CONSISTENCY LOCK (preserve face shape, hair/fur, clothing, accessories, "
            "body proportions, and distinctive features identically across every page): "
            + " | ".join(blocks)
        )

    def collect_reference_images(
        self,
        character_ids: Sequence[str],
        project_root: Optional[Path] = None,
        as_data_uri: bool = True,
    ) -> List[Dict[str, str]]:
        """Build ImageRequest-compatible reference_images entries for providers supporting conditioning."""
        refs: List[Dict[str, str]] = []
        for cid in character_ids:
            char = self.characters.get(cid)
            if not char or not char.reference_image:
                continue
            raw = char.reference_image
            if raw.startswith(("https://", "data:image/", "gs://")):
                refs.append({"uri": raw, "tag": cid, "character_name": char.name})
                continue
            path = Path(raw)
            if not path.is_absolute() and project_root is not None:
                path = project_root / path
            if not path.is_file():
                continue
            if as_data_uri:
                encoded = base64.b64encode(path.read_bytes()).decode("ascii")
                mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
                refs.append({
                    "uri": f"data:{mime};base64,{encoded}",
                    "tag": cid,
                    "local_path": str(path.resolve()),
                    "character_name": char.name,
                })
            else:
                refs.append({"uri": str(path.resolve()), "tag": cid, "character_name": char.name})
        return refs

    def to_visual_bible(self) -> VisualBible:
        """Convert to `allskill_core.visual_bible.VisualBible` for cross-ecosystem preflight & compatibility."""
        style_info = ILLUSTRATION_STYLES.get(self.illustration_style, ILLUSTRATION_STYLES["classic_coloring_book"])
        core_chars: Dict[str, CharacterReference] = {}
        for cid, char in self.characters.items():
            traits = [
                f"species: {char.species}",
                f"face_shape: {char.face_shape}",
                f"hair_or_fur: {char.hair_or_fur}",
                f"clothing: {char.clothing}",
                *[f"accessory: {a}" for a in char.accessories],
                *[f"feature: {f}" for f in char.distinctive_features],
            ]
            core_chars[cid] = CharacterReference(
                id=cid,
                name=char.name,
                description=char.description or char.personality,
                palette={"background": "#FFFFFF", "line": "#000000"},
                locked_traits=traits,
                reference_images=[char.reference_image] if char.reference_image else [],
                metadata={
                    "age_category": char.age_category,
                    "body_proportions": dict(char.body_proportions),
                    "visual_instructions": char.visual_instructions,
                    "approved": char.approved,
                },
            )
        return VisualBible(
            name=f"{self.book_title} — Coloring Character Bible",
            style=style_info["prompt_directive"],
            tone="child-friendly, pure black-and-white coloring book line art",
            palette={"background": "#FFFFFF", "outline": "#000000"},
            characters=core_chars,
            negative_constraints=[
                "no colored areas",
                "no gray shading or gradients",
                "no heavy black filled regions",
                "no baked-in text or watermarks",
                "no photorealistic textures",
            ],
            metadata={"skill": "coloring-story-studio", "illustration_style": self.illustration_style},
        )

    def save_json(self, path: str | Path) -> None:
        write_json_atomic(str(path), {
            "book_title": self.book_title,
            "illustration_style": self.illustration_style,
            "characters": {k: v.to_dict() for k, v in self.characters.items()},
        })

    @classmethod
    def from_kids_stories_bible(cls, path: str | Path, book_title: str, language: str = "ar") -> "CharacterBible":
        """Import reusable character definitions from the existing `kids-stories` character bible."""
        data = load_json(str(path))
        chars: Dict[str, CharacterProfile] = {}
        for cid, entry in (data.get("characters") or {}).items():
            if not isinstance(entry, dict):
                continue
            outfit = entry.get("outfit") or {}
            props = entry.get("proportions") or {}
            name = str(entry.get("name_ar") if language == "ar" else entry.get("name_en") or entry.get("name_ar") or cid)
            species = str(entry.get("species") or "child")
            chars[cid] = CharacterProfile(
                character_id=slugify(cid, "hero"),
                name=name,
                description=str(entry.get("role") or ""),
                species=species,
                age_category=str(entry.get("age_display") or "child_6_8"),
                face_shape="round",
                clothing=str(outfit.get("signature_item") or "classic storybook outfit"),
                hair_or_fur=f"distinctive {species} silhouette",
                accessories=[str(a) for a in (outfit.get("accessories_unlockable") or [])[:2]],
                distinctive_features=[str(outfit.get("signature_item") or f"friendly {species}")],
                body_proportions={
                    "head_ratio": float(props.get("head_ratio", 0.40)),
                    "torso_ratio": float(props.get("torso_ratio", 0.34)),
                    "limb_ratio": float(props.get("limb_ratio", 0.26)),
                    "height_scale": round(float(props.get("height_units", 200)) / 200.0, 2),
                },
                personality="warm, expressive, child-friendly",
                visual_instructions=f"Imported from kids-stories bible ({cid}); render strictly as pure B&W coloring line art.",
                metadata={"imported_from": "kids-stories"},
            )
        return cls(book_title=book_title, characters=chars)


def build_character_bible_from_config(
    title: str,
    language: str,
    age_group: str,
    category: str,
    illustration_style: str,
    main_characters: Sequence[Any],
    existing_characters: Optional[Dict[str, CharacterProfile]] = None,
) -> CharacterBible:
    """Resolve explicit character dicts, preset keys, or plain names into a validated CharacterBible."""
    bible = CharacterBible(title, illustration_style=illustration_style)
    if existing_characters:
        for cid, char in existing_characters.items():
            bible.add_character(char)

    if main_characters:
        for idx, item in enumerate(main_characters):
            if isinstance(item, CharacterProfile):
                bible.add_character(item)
            elif isinstance(item, dict):
                raw = dict(item)
                if "character_id" not in raw and "id" not in raw:
                    raw["character_id"] = slugify(str(raw.get("name", f"char-{idx + 1}")), f"char-{idx + 1}")
                if not raw.get("species"):
                    raw["species"] = infer_species_from_name(str(raw.get("name", "")))
                bible.add_character(CharacterProfile.from_dict(raw))
            elif isinstance(item, str) and item.strip():
                key = item.strip().lower()
                if key in DEFAULT_CHARACTER_PRESETS:
                    preset = DEFAULT_CHARACTER_PRESETS[key]
                    profile = _preset_to_profile(preset, language)
                    bible.add_character(profile)
                else:
                    cid = slugify(item, f"char-{idx + 1}")
                    if cid in bible.characters:
                        continue
                    species = infer_species_from_name(item, fallback="rabbit" if idx == 0 and category == "animals" else "child")
                    bible.add_character(
                        CharacterProfile(
                            character_id=cid,
                            name=item.strip(),
                            description=f"Main character in {title}",
                            species=species,
                            age_category=f"child_{age_group.replace('-', '_')}",
                            face_shape="round",
                            clothing="storybook overalls with star button" if idx % 2 == 0 else "cozy storybook tunic with scarf",
                            hair_or_fur="soft tufted ears" if species in ("rabbit", "cat", "fox", "bear") else "neat cheerful hair",
                            accessories=["star_badge"] if idx == 0 else ["backpack"],
                            distinctive_features=["expressive cheerful eyes", "consistent signature outfit"],
                            personality="curious, kind, and helpful" if idx == 0 else "friendly, supportive, and playful",
                            visual_instructions=f"Keep {item.strip()}'s face shape, {species} silhouette, clothing, and accessories identical on every page.",
                        )
                    )

    if not bible.characters:
        # Select charming category-appropriate default cast (protagonist + companion).
        defaults_by_category = {
            "animals": ("arnoub", "mishmish"),
            "nature_environment": ("arnoub", "lulu"),
            "fantasy": ("maya" if age_group == "3-5" else "salma", "hekma"),
            "science_discovery": ("karim", "hekma"),
            "educational": ("salma", "karim"),
            "bedtime": ("dobo", "hekma"),
            "friendship_cooperation": ("arnoub", "fofo"),
        }
        chosen = defaults_by_category.get(category, ("arnoub", "salma") if language == "ar" else ("maya", "fofo"))
        for key in chosen:
            bible.add_character(_preset_to_profile(DEFAULT_CHARACTER_PRESETS[key], language))

    return bible


def _preset_to_profile(preset: Dict[str, Any], language: str) -> CharacterProfile:
    name = preset["name_ar"] if language == "ar" else preset["name_en"]
    desc = preset.get("personality_ar", preset["personality"]) if language == "ar" else preset["personality"]
    return CharacterProfile(
        character_id=preset["character_id"],
        name=name,
        description=desc,
        species=preset["species"],
        age_category=preset["age_category"],
        face_shape=preset["face_shape"],
        clothing=preset["clothing"],
        hair_or_fur=preset["hair_or_fur"],
        accessories=list(preset["accessories"]),
        distinctive_features=list(preset["distinctive_features"]),
        body_proportions=dict(preset["body_proportions"]),
        personality=preset["personality"],
        visual_instructions=preset["visual_instructions"],
    )
