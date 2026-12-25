"""Visual Bible and continuity validation for multi-shot AI/hybrid productions."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .errors import ValidationError
from .io import load_json
from .timeline import Project, TrackKind

_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


@dataclass
class CharacterReference:
    id: str
    name: str
    description: str = ""
    palette: Dict[str, str] = field(default_factory=dict)
    locked_traits: List[str] = field(default_factory=list)
    reference_images: List[str] = field(default_factory=list)
    voice_profile_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ProductReference:
    id: str
    name: str
    description: str = ""
    exact_price: Optional[str] = None
    old_price: Optional[str] = None
    exact_copy: List[str] = field(default_factory=list)
    locked_features: List[str] = field(default_factory=list)
    reference_images: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class VisualBible:
    name: str
    brand_name: str = ""
    brand_en: str = ""
    style: str = ""
    tone: str = ""
    palette: Dict[str, str] = field(default_factory=dict)
    fonts: Dict[str, str] = field(default_factory=dict)
    logos: List[str] = field(default_factory=list)
    characters: Dict[str, CharacterReference] = field(default_factory=dict)
    products: Dict[str, ProductReference] = field(default_factory=dict)
    negative_constraints: List[str] = field(default_factory=lambda: [
        "no baked-in Arabic text",
        "no generated prices, numbers, or phone numbers",
        "no distorted logos or watermarks",
    ])
    metadata: Dict[str, Any] = field(default_factory=dict)

    def validate(self, asset_root: Optional[str] = None) -> List[str]:
        errors: List[str] = []
        if not self.name.strip():
            errors.append("Visual Bible name cannot be empty")
        for role, color in self.palette.items():
            if not isinstance(color, str) or not _HEX_COLOR_RE.match(color.strip()):
                errors.append("palette.%s must be a valid hex color (got %r)" % (role, color))
        root = Path(asset_root).resolve() if asset_root else None
        if root is not None:
            for logo in self.logos:
                if not _exists_under(logo, root):
                    errors.append("missing logo reference: %s" % logo)
            for font_role, font_path in self.fonts.items():
                if ("/" in font_path or "\\" in font_path or font_path.lower().endswith((".ttf", ".otf"))) \
                        and not _exists_under(font_path, root):
                    errors.append("missing font file for fonts.%s: %s" % (font_role, font_path))
            for char in self.characters.values():
                for ref in char.reference_images:
                    if not ref.startswith(("https://", "data:image/")) and not _exists_under(ref, root):
                        errors.append("character %s missing reference image: %s" % (char.id, ref))
            for prod in self.products.values():
                for ref in prod.reference_images:
                    if not ref.startswith(("https://", "data:image/")) and not _exists_under(ref, root):
                        errors.append("product %s missing reference image: %s" % (prod.id, ref))
        for char_id, char in self.characters.items():
            if char.id != char_id:
                errors.append("character key %r does not match id %r" % (char_id, char.id))
            for k, col in char.palette.items():
                if isinstance(col, str) and col.startswith("#") and not _HEX_COLOR_RE.match(col):
                    errors.append("character %s palette.%s invalid hex %r" % (char_id, k, col))
        for prod_id, prod in self.products.items():
            if prod.id != prod_id:
                errors.append("product key %r does not match id %r" % (prod_id, prod.id))
        return errors

    def build_continuity_prompt(
        self,
        base_prompt: str,
        character_ids: Optional[List[str]] = None,
        product_ids: Optional[List[str]] = None,
    ) -> str:
        """Append visual continuity constraints while reserving text/prices/logos for local layers."""
        parts = [base_prompt.strip()]
        if self.style:
            parts.append("Visual style: %s." % self.style)
        if self.tone:
            parts.append("Tone: %s." % self.tone)
        if self.palette:
            palette_desc = ", ".join("%s=%s" % (k, v) for k, v in sorted(self.palette.items()))
            parts.append("Locked color palette: %s." % palette_desc)
        for cid in character_ids or []:
            char = self.characters.get(cid)
            if not char:
                raise ValidationError("Unknown character in Visual Bible: %s" % cid)
            traits = "; ".join(char.locked_traits)
            colors = ", ".join("%s=%s" % (k, v) for k, v in sorted(char.palette.items()))
            desc = "Character %s (%s)" % (char.name, char.id)
            if char.description:
                desc += ": " + char.description
            if colors:
                desc += " [palette: %s]" % colors
            if traits:
                desc += " [keep locked: %s]" % traits
            parts.append(desc + ".")
        for pid in product_ids or []:
            prod = self.products.get(pid)
            if not prod:
                raise ValidationError("Unknown product in Visual Bible: %s" % pid)
            features = "; ".join(prod.locked_features)
            desc = "Product %s (%s)" % (prod.name, prod.id)
            if prod.description:
                desc += ": " + prod.description
            if features:
                desc += " [keep locked: %s]" % features
            parts.append(desc + ".")
        if self.negative_constraints:
            parts.append("Constraints: " + "; ".join(self.negative_constraints) + ".")
        return " ".join(part for part in parts if part)

    def check_project_consistency(self, project: Project, asset_paths: Optional[Dict[str, str]] = None) -> List[str]:
        """Check whether a timeline respects Visual Bible fonts, palette, logos, and voice locks."""
        warnings: List[str] = []
        allowed_colors = {c.strip().lower() for c in self.palette.values()}
        expected_ar_font = self.fonts.get("arabic")
        has_logo_track = any(
            (t.kind == TrackKind.LOGO or any(c.metadata.get("layout_role") == "logo" for c in t.clips))
            and t.enabled and t.clips
            for t in project.tracks
        )
        if self.logos and not has_logo_track:
            warnings.append("Visual Bible defines logo(s), but project has no enabled logo layer")
        for track in project.tracks:
            if not track.enabled:
                continue
            for clip in track.clips:
                meta = clip.metadata or {}
                if track.kind == TrackKind.TEXT:
                    color = meta.get("color")
                    if allowed_colors and isinstance(color, str) and color.startswith("#"):
                        if color.lower() not in allowed_colors and meta.get("allow_off_palette") is not True:
                            warnings.append("clip %s text color %s is not in Visual Bible palette" % (clip.id, color))
                    if expected_ar_font and meta.get("font_path") and str(meta["font_path"]) != expected_ar_font:
                        warnings.append("clip %s font_path %s differs from Visual Bible arabic font %s" %
                                        (clip.id, meta["font_path"], expected_ar_font))
                char_id = meta.get("character_id")
                if char_id and char_id in self.characters:
                    expected_voice = self.characters[char_id].voice_profile_id
                    actual_voice = meta.get("voice_profile_id")
                    if expected_voice and actual_voice and expected_voice != actual_voice:
                        warnings.append("clip %s voice_profile_id %s drifts from character %s lock %s" %
                                        (clip.id, actual_voice, char_id, expected_voice))
        if asset_paths:
            for char in self.characters.values():
                if char.palette and char.id in (project.metadata.get("character_overrides") or {}):
                    warnings.append("project contains character_overrides for locked character %s" % char.id)
        return warnings

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "brand_name": self.brand_name,
            "brand_en": self.brand_en,
            "style": self.style,
            "tone": self.tone,
            "palette": dict(self.palette),
            "fonts": dict(self.fonts),
            "logos": list(self.logos),
            "characters": {k: asdict(v) for k, v in self.characters.items()},
            "products": {k: asdict(v) for k, v in self.products.items()},
            "negative_constraints": list(self.negative_constraints),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "VisualBible":
        if not isinstance(data, dict):
            raise ValidationError("Visual Bible must be a JSON object")
        palette = data.get("palette", {})
        if isinstance(palette, list):
            # Support legacy simple palette lists like ["navy", "gold"].
            palette = {"color_%d" % i: str(c) for i, c in enumerate(palette)}
        characters = {
            cid: CharacterReference(
                id=str(raw.get("id", cid)),
                name=str(raw.get("name", cid)),
                description=str(raw.get("description", "")),
                palette=dict(raw.get("palette", {})),
                locked_traits=list(raw.get("locked_traits", [])),
                reference_images=list(raw.get("reference_images", [])),
                voice_profile_id=raw.get("voice_profile_id"),
                metadata=dict(raw.get("metadata", {})),
            )
            for cid, raw in (data.get("characters") or {}).items()
        }
        products = {
            pid: ProductReference(
                id=str(raw.get("id", pid)),
                name=str(raw.get("name", pid)),
                description=str(raw.get("description", "")),
                exact_price=raw.get("exact_price"),
                old_price=raw.get("old_price"),
                exact_copy=list(raw.get("exact_copy", [])),
                locked_features=list(raw.get("locked_features", [])),
                reference_images=list(raw.get("reference_images", [])),
                metadata=dict(raw.get("metadata", {})),
            )
            for pid, raw in (data.get("products") or {}).items()
        }
        return cls(
            name=str(data.get("name") or data.get("brand_name") or "Visual Bible"),
            brand_name=str(data.get("brand_name", "")),
            brand_en=str(data.get("brand_en", "")),
            style=str(data.get("style", "")),
            tone=str(data.get("tone", "")),
            palette={str(k): str(v) for k, v in (palette or {}).items()},
            fonts={str(k): str(v) for k, v in (data.get("fonts") or {}).items()},
            logos=[str(item) for item in (data.get("logos") or [])],
            characters=characters,
            products=products,
            negative_constraints=[str(item) for item in data.get("negative_constraints", [
                "no baked-in Arabic text",
                "no generated prices, numbers, or phone numbers",
                "no distorted logos or watermarks",
            ])],
            metadata=dict(data.get("metadata") or {}),
        )

    def save(self, path: str) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _exists_under(value: str, root: Path) -> bool:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    return candidate.is_file()


def from_kids_stories_bible(path: str) -> VisualBible:
    """Import an existing kids-stories character bible JSON into a core VisualBible."""
    data = load_json(path)
    characters: Dict[str, CharacterReference] = {}
    for cid, entry in (data.get("characters") or {}).items():
        if not isinstance(entry, dict):
            continue
        voice = entry.get("voice") or {}
        palette = {k: str(v) for k, v in (entry.get("palette") or {}).items() if isinstance(v, str)}
        traits = []
        if entry.get("species"):
            traits.append("species: " + str(entry["species"]))
        if entry.get("signature_accessory"):
            traits.append("accessory: " + str(entry["signature_accessory"]))
        if isinstance(entry.get("proportions"), dict):
            traits.append("proportions locked")
        characters[cid] = CharacterReference(
            id=cid,
            name=str(entry.get("name_ar") or entry.get("name") or cid),
            description=str(entry.get("personality") or entry.get("role") or ""),
            palette=palette,
            locked_traits=traits,
            reference_images=[str(entry["svg_path"])] if entry.get("svg_path") else [],
            voice_profile_id=str(voice.get("preset")) if voice.get("preset") else None,
            metadata={"source": "kids-stories-bible"},
        )
    return VisualBible(
        name="kids-stories-visual-bible",
        brand_name="حكايات الصغار",
        style="2D flat parametric vector cartoon, child-safe",
        tone="warm, educational, playful",
        characters=characters,
        metadata={"imported_from": str(path)},
    )
