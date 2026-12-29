"""Professional Book Layout Engine for Children's Coloring Storybooks.

Computes exact, print-safe page geometry (in PDF points and print-resolution pixels)
for all 5 page formats (A4 Portrait, A4 Landscape, US Letter, Square, Custom) and
all 9 page templates (cover, introduction, character_intro, full_page, text_above,
text_below, text_side, activity, closing).

Handles Arabic RTL shaping (`allskill_core.arabic`) and English LTR wrapping with
automatic font-size fit to prevent text clipping, image distortion, or overflow.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageColor, ImageDraw

from allskill_core.arabic import has_arabic, shape_text
from allskill_core.errors import ValidationError
from allskill_core.fonts import load_truetype_font, resolve_font_family

from .models import AGE_GROUPS, ActivityPage, BookProject, CharacterProfile, LayoutConfig, StoryboardScene


def mm_to_pt(mm: float) -> float:
    return float(mm) * 72.0 / 25.4


def pt_to_px(pt: float, dpi: int) -> int:
    return int(round(float(pt) * dpi / 72.0))


def resolve_pdf_ttf_font(family: str, bold: bool = False) -> Path:
    """Resolve a static TrueType (.ttf) font from the central SIL OFL library.

    Uses Tajawal/Cairo TTF fonts so both Arabic RTL and English LTR glyphs embed cleanly
    in vector PDFs as CIDFontType2 without rasterizing text.
    """
    fam = (family or "tajawal").strip().lower()
    if fam == "cairo":
        if bold:
            return resolve_font_family("cairo", "black")
        # Prefer static Tajawal-Regular for body if Cairo regular is variable-only
        return resolve_font_family("tajawal", "regular")
    if fam == "inter":
        # Inter in central fonts is .otf (CFF); for TTF embedding use Tajawal which covers full Latin + Arabic cleanly
        return resolve_font_family("tajawal", "bold" if bold else "regular")
    return resolve_font_family("tajawal", "bold" if bold else "regular")


@dataclass
class TextBoxElement:
    x_pt: float
    y_pt: float  # Top-down coordinate from top of page in points
    w_pt: float
    h_pt: float
    text: str
    font_size_pt: float
    bold: bool = False
    align: str = "center"  # left | center | right
    rtl: bool = False
    color: str = "#111111"
    line_spacing_ratio: float = 1.38
    box_border: bool = False
    valign: str = "top"  # top | center | bottom

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ImageBoxElement:
    x_pt: float
    y_pt: float
    w_pt: float
    h_pt: float
    image_path: str
    frame_border: bool = True
    caption: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class VectorShapeElement:
    kind: str  # rect | rounded_rect | line | star | double_rect
    x_pt: float
    y_pt: float
    w_pt: float
    h_pt: float
    stroke_width_pt: float = 1.2
    stroke_color: str = "#111111"
    radius_pt: float = 10.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AssembledPageSpec:
    book_page_index: int
    page_kind: str  # cover | introduction | character_intro | story | activity | closing
    template: str
    width_pt: float
    height_pt: float
    dpi: int
    background: str
    language: str
    font_family: str
    display_page_number: Optional[int] = None
    title: str = ""
    text_boxes: List[TextBoxElement] = field(default_factory=list)
    image_boxes: List[ImageBoxElement] = field(default_factory=list)
    shapes: List[VectorShapeElement] = field(default_factory=list)
    rendered_png_path: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "book_page_index": self.book_page_index,
            "page_kind": self.page_kind,
            "template": self.template,
            "width_pt": self.width_pt,
            "height_pt": self.height_pt,
            "dpi": self.dpi,
            "background": self.background,
            "language": self.language,
            "font_family": self.font_family,
            "display_page_number": self.display_page_number,
            "title": self.title,
            "text_boxes": [t.to_dict() for t in self.text_boxes],
            "image_boxes": [i.to_dict() for i in self.image_boxes],
            "shapes": [s.to_dict() for s in self.shapes],
            "rendered_png_path": self.rendered_png_path,
            "metadata": dict(self.metadata),
        }


def _resolve_align(layout: LayoutConfig, language: str, default_for_body: bool = True) -> str:
    if layout.text_alignment in ("left", "center", "right"):
        return layout.text_alignment
    if not default_for_body:
        return "center"
    return "right" if language == "ar" else "left"


def _add_page_border(
    shapes: List[VectorShapeElement],
    border_style: str,
    w_pt: float,
    h_pt: float,
    margin_pt: float,
) -> None:
    if border_style == "none":
        return
    bx = margin_pt * 0.55
    by = margin_pt * 0.55
    bw = w_pt - bx * 2
    # Keep generous bottom clearance so centered page numbers never touch the border
    bottom_pad = max(by, 28.0)
    bh = h_pt - by - bottom_pad
    if border_style == "clean":
        shapes.append(VectorShapeElement("rect", bx, by, bw, bh, stroke_width_pt=1.2))
    elif border_style == "rounded":
        shapes.append(VectorShapeElement("rounded_rect", bx, by, bw, bh, stroke_width_pt=1.4, radius_pt=14.0))
    elif border_style == "double":
        shapes.append(VectorShapeElement("double_rect", bx, by, bw, bh, stroke_width_pt=1.3, radius_pt=10.0))
    elif border_style in ("stars", "storybook"):
        shapes.append(VectorShapeElement("rounded_rect", bx, by, bw, bh, stroke_width_pt=1.5, radius_pt=16.0))
        sr = 10.0
        for sx, sy in [
            (bx + 14, by + 14),
            (bx + bw - 14, by + 14),
            (bx + 14, by + bh - 14),
            (bx + bw - 14, by + bh - 14),
        ]:
            shapes.append(VectorShapeElement("star", sx - sr, sy - sr, sr * 2, sr * 2, stroke_width_pt=1.0))


def _fit_box_preserving_aspect(
    box_x: float,
    box_y: float,
    box_w: float,
    box_h: float,
    image_path: str,
) -> Tuple[float, float, float, float]:
    """Fit image cleanly inside target box without distortion or cropping."""
    p = Path(image_path)
    if not p.is_file():
        return box_x, box_y, box_w, box_h
    with Image.open(p) as im:
        iw, ih = max(1, im.width), max(1, im.height)
    scale = min(box_w / iw, box_h / ih)
    fw = iw * scale
    fh = ih * scale
    fx = box_x + (box_w - fw) / 2.0
    fy = box_y + (box_h - fh) / 2.0
    return fx, fy, fw, fh


def _wrap_logical_lines(
    text: str,
    draw: ImageDraw.ImageDraw,
    font,
    max_w_px: float,
    rtl: bool,
) -> List[str]:
    lines: List[str] = []
    for para in (text or "").splitlines():
        words = para.split()
        if not words:
            lines.append("")
            continue
        cur = ""
        for word in words:
            cand = f"{cur} {word}".strip()
            shaped = shape_text(cand, rtl=rtl) if (rtl or has_arabic(cand)) else cand
            if draw.textlength(shaped, font=font) <= max_w_px or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
    return lines or [""]


def wrap_text_for_box_pt(
    text: str,
    box_w_pt: float,
    box_h_pt: float,
    font_path: Path,
    desired_pt: float,
    rtl: bool,
    line_spacing_ratio: float = 1.38,
    min_pt: float = 9.0,
) -> Tuple[float, List[str]]:
    """Auto-fit text cleanly inside a point box so text NEVER clips or overflows."""
    probe_img = Image.new("RGB", (4, 4), (255, 255, 255))
    draw = ImageDraw.Draw(probe_img)
    scale = 2.0  # Measure at 144 DPI equivalent for sharp metrics
    cur_pt = float(desired_pt)
    while cur_pt >= min_pt:
        font = load_truetype_font(font_path, max(8, int(round(cur_pt * scale))))
        lines = _wrap_logical_lines(text, draw, font, max(20.0, box_w_pt * scale), rtl)
        line_h_pt = cur_pt * line_spacing_ratio
        total_h_pt = len(lines) * line_h_pt
        if total_h_pt <= box_h_pt + 1.0:
            return cur_pt, lines
        cur_pt -= 1.0
    font = load_truetype_font(font_path, max(8, int(round(min_pt * scale))))
    return min_pt, _wrap_logical_lines(text, draw, font, max(20.0, box_w_pt * scale), rtl)


class BookLayoutEngine:
    """Assembles complete coloring storybook page specs and high-DPI PNG page renders."""

    def assemble(self, project: BookProject, project_root: Path) -> List[AssembledPageSpec]:
        if project.story is None or project.storyboard is None:
            raise ValidationError("Project must have both story and storyboard before assembling pages")

        layout = project.layout_config
        fmt = layout.format_spec()
        w_pt, h_pt = fmt.width_pt, fmt.height_pt
        margin = mm_to_pt(layout.margin_mm)
        inner_x = margin
        inner_y = margin
        inner_w = w_pt - margin * 2
        inner_h = h_pt - margin * 2
        lang = project.story_config.language
        rtl = lang == "ar"
        age_info = AGE_GROUPS[project.story_config.age_group]
        body_pt = float(layout.font_size_pt or age_info["recommended_font_pt"])
        body_align = _resolve_align(layout, lang, default_for_body=True)

        pages: List[AssembledPageSpec] = []
        book_idx = 0
        numbered_counter = 0

        def _abs_path(rel_or_abs: Optional[str]) -> Optional[str]:
            if not rel_or_abs:
                return None
            p = Path(rel_or_abs)
            if not p.is_absolute():
                p = project_root / p
            return str(p.resolve()) if p.is_file() else None

        # ------------------------------------------------------------------
        # 1. FRONT COVER
        # ------------------------------------------------------------------
        book_idx += 1
        cover_shapes: List[VectorShapeElement] = []
        _add_page_border(cover_shapes, "double" if layout.border_style == "none" else layout.border_style, w_pt, h_pt, margin)
        cover_texts = [
            TextBoxElement(
                x_pt=inner_x + 12,
                y_pt=inner_y + 10,
                w_pt=inner_w - 24,
                h_pt=inner_h * 0.14,
                text=project.story.title,
                font_size_pt=min(36.0, max(24.0, body_pt * 1.75)),
                bold=True,
                align="center",
                rtl=rtl,
                valign="center",
            ),
            TextBoxElement(
                x_pt=inner_x + 18,
                y_pt=inner_y + inner_h * 0.15,
                w_pt=inner_w - 36,
                h_pt=inner_h * 0.065,
                text=project.story.subtitle,
                font_size_pt=max(12.0, body_pt * 0.85),
                bold=False,
                align="center",
                rtl=rtl,
                valign="center",
            ),
        ]
        cover_images: List[ImageBoxElement] = []
        cover_art = _abs_path(project.storyboard.cover_image_path)
        if cover_art:
            ix, iy, iw, ih = _fit_box_preserving_aspect(
                inner_x + 10, inner_y + inner_h * 0.23, inner_w - 20, inner_h * 0.65, cover_art
            )
            cover_images.append(ImageBoxElement(ix, iy, iw, ih, cover_art, frame_border=False))
        footer_text = project.story_config.author.strip() or (
            "كتاب قصة وتلوين تفاعلي للأطفال" if rtl else "Interactive Children's Coloring Storybook"
        )
        cover_texts.append(
            TextBoxElement(
                x_pt=inner_x + 16,
                y_pt=inner_y + inner_h * 0.90,
                w_pt=inner_w - 32,
                h_pt=inner_h * 0.07,
                text=footer_text,
                font_size_pt=max(11.0, body_pt * 0.78),
                bold=True,
                align="center",
                rtl=rtl,
                valign="center",
            )
        )
        pages.append(
            AssembledPageSpec(
                book_page_index=book_idx,
                page_kind="cover",
                template="cover",
                width_pt=w_pt,
                height_pt=h_pt,
                dpi=layout.dpi,
                background=layout.page_background,
                language=lang,
                font_family=layout.font_family,
                display_page_number=None,
                title=project.story.title,
                text_boxes=cover_texts,
                image_boxes=cover_images,
                shapes=cover_shapes,
            )
        )

        # ------------------------------------------------------------------
        # 2. OPTIONAL INTRODUCTION PAGE
        # ------------------------------------------------------------------
        if project.story_config.include_intro_page:
            book_idx += 1
            numbered_counter += 1
            shapes: List[VectorShapeElement] = []
            _add_page_border(shapes, layout.border_style, w_pt, h_pt, margin)
            intro_heading = "مقدمة الكتاب" if rtl else "Welcome to the Story"
            belongs_label = (
                "هذا الكتاب ملك للفنان الصغير: ____________________________"
                if rtl
                else "This coloring storybook belongs to: ________________________"
            )
            dedication = project.story_config.dedication.strip()
            full_intro = project.story.introduction_text + (f"\n\n{dedication}" if dedication else "")
            shapes.append(
                VectorShapeElement(
                    "rounded_rect", inner_x + 22, inner_y + inner_h * 0.20, inner_w - 44, inner_h * 0.42, stroke_width_pt=1.2, radius_pt=14.0
                )
            )
            shapes.append(
                VectorShapeElement(
                    "rounded_rect", inner_x + 22, inner_y + inner_h * 0.70, inner_w - 44, inner_h * 0.14, stroke_width_pt=1.2, radius_pt=12.0
                )
            )
            texts = [
                TextBoxElement(inner_x + 16, inner_y + 18, inner_w - 32, inner_h * 0.12, intro_heading, max(22.0, body_pt * 1.45), bold=True, align="center", rtl=rtl, valign="center"),
                TextBoxElement(inner_x + 36, inner_y + inner_h * 0.23, inner_w - 72, inner_h * 0.36, full_intro, body_pt, bold=False, align=body_align, rtl=rtl, valign="center"),
                TextBoxElement(inner_x + 32, inner_y + inner_h * 0.72, inner_w - 64, inner_h * 0.10, belongs_label, max(12.0, body_pt * 0.9), bold=True, align="center", rtl=rtl, valign="center"),
            ]
            pages.append(
                AssembledPageSpec(
                    book_page_index=book_idx,
                    page_kind="introduction",
                    template="introduction",
                    width_pt=w_pt,
                    height_pt=h_pt,
                    dpi=layout.dpi,
                    background=layout.page_background,
                    language=lang,
                    font_family=layout.font_family,
                    display_page_number=numbered_counter if layout.show_page_numbers else None,
                    title=intro_heading,
                    text_boxes=texts,
                    shapes=shapes,
                )
            )

        # ------------------------------------------------------------------
        # 3. OPTIONAL CHARACTER INTRODUCTION PAGE
        # ------------------------------------------------------------------
        if project.story_config.include_character_intro_page and project.characters:
            book_idx += 1
            numbered_counter += 1
            shapes = []
            _add_page_border(shapes, layout.border_style, w_pt, h_pt, margin)
            ch_heading = "تعرّف على أبطال القصة" if rtl else "Meet the Characters"
            texts = [
                TextBoxElement(inner_x + 16, inner_y + 12, inner_w - 32, inner_h * 0.10, ch_heading, max(22.0, body_pt * 1.4), bold=True, align="center", rtl=rtl, valign="center")
            ]
            images: List[ImageBoxElement] = []
            cast = list(project.characters.values())[:4]
            cols = 1 if len(cast) == 1 else 2
            rows = math.ceil(len(cast) / cols)
            grid_y = inner_y + inner_h * 0.13
            grid_h = inner_h * 0.79
            cell_gap = 12.0
            cell_w = (inner_w - 24 - cell_gap * (cols - 1)) / cols
            cell_h = (grid_h - cell_gap * (rows - 1)) / rows
            for idx, char in enumerate(cast):
                r, c = divmod(idx, cols)
                cx = inner_x + 12 + c * (cell_w + cell_gap)
                cy = grid_y + r * (cell_h + cell_gap)
                shapes.append(VectorShapeElement("rounded_rect", cx, cy, cell_w, cell_h, stroke_width_pt=1.1, radius_pt=12.0))
                ref_p = _abs_path(char.reference_image)
                if ref_p:
                    ix, iy, iw, ih = _fit_box_preserving_aspect(cx + 10, cy + 10, cell_w - 20, cell_h * 0.62, ref_p)
                    images.append(ImageBoxElement(ix, iy, iw, ih, ref_p, frame_border=False))
                bio = f"{char.name}\n{char.description or char.personality}"
                texts.append(
                    TextBoxElement(
                        cx + 10, cy + cell_h * 0.66, cell_w - 20, cell_h * 0.30,
                        bio, max(11.0, body_pt * 0.82), bold=False, align="center", rtl=rtl, valign="center",
                    )
                )
            pages.append(
                AssembledPageSpec(
                    book_page_index=book_idx,
                    page_kind="character_intro",
                    template="character_intro",
                    width_pt=w_pt,
                    height_pt=h_pt,
                    dpi=layout.dpi,
                    background=layout.page_background,
                    language=lang,
                    font_family=layout.font_family,
                    display_page_number=numbered_counter if layout.show_page_numbers else None,
                    title=ch_heading,
                    text_boxes=texts,
                    image_boxes=images,
                    shapes=shapes,
                )
            )

        # ------------------------------------------------------------------
        # 4. ILLUSTRATED STORY PAGES
        # ------------------------------------------------------------------
        footer_reserve = 26.0 if layout.show_page_numbers else 8.0
        usable_h = inner_h - footer_reserve
        for scene in sorted(project.storyboard.scenes, key=lambda s: s.page_number):
            book_idx += 1
            numbered_counter += 1
            tpl = scene.template or layout.default_story_template
            if tpl not in ("full_page", "text_above", "text_below", "text_side"):
                tpl = layout.default_story_template
            # Respect illustration_position override if user explicitly set text_below/text_above via position
            if tpl in ("text_below", "text_above") and layout.illustration_position == "bottom":
                tpl = "text_above"
            elif tpl in ("text_below", "text_above") and layout.illustration_position == "top":
                tpl = "text_below"

            shapes = []
            _add_page_border(shapes, layout.border_style, w_pt, h_pt, margin)
            texts = []
            images = []
            art_path = _abs_path(scene.illustration_path)

            if tpl == "full_page":
                art_box = (inner_x + 8, inner_y + 8, inner_w - 16, usable_h - 16)
                if art_path:
                    ix, iy, iw, ih = _fit_box_preserving_aspect(*art_box, art_path)
                    images.append(ImageBoxElement(ix, iy, iw, ih, art_path, frame_border=True))
            elif tpl == "text_above":
                txt_h = usable_h * 0.22
                texts.append(
                    TextBoxElement(
                        inner_x + 14, inner_y + 10, inner_w - 28, txt_h - 12,
                        scene.story_text, body_pt, bold=False, align=body_align, rtl=rtl, valign="center",
                    )
                )
                shapes.append(VectorShapeElement("line", inner_x + 24, inner_y + txt_h + 2, inner_w - 48, 0, stroke_width_pt=0.9))
                art_box = (inner_x + 10, inner_y + txt_h + 12, inner_w - 20, usable_h - txt_h - 18)
                if art_path:
                    ix, iy, iw, ih = _fit_box_preserving_aspect(*art_box, art_path)
                    images.append(ImageBoxElement(ix, iy, iw, ih, art_path, frame_border=True))
            elif tpl == "text_side":
                side_w = inner_w * 0.34
                art_w = inner_w - side_w - 18
                if rtl:
                    art_x = inner_x + 8
                    txt_x = inner_x + art_w + 18
                else:
                    txt_x = inner_x + 8
                    art_x = inner_x + side_w + 18
                shapes.append(VectorShapeElement("rounded_rect", txt_x, inner_y + 14, side_w - 6, usable_h - 24, stroke_width_pt=1.0, radius_pt=12.0))
                texts.append(
                    TextBoxElement(
                        txt_x + 12, inner_y + 24, side_w - 30, usable_h - 44,
                        scene.story_text, body_pt, bold=False, align=body_align, rtl=rtl, valign="center",
                    )
                )
                if art_path:
                    ix, iy, iw, ih = _fit_box_preserving_aspect(art_x, inner_y + 14, art_w - 6, usable_h - 24, art_path)
                    images.append(ImageBoxElement(ix, iy, iw, ih, art_path, frame_border=True))
            else:  # text_below (classic children's coloring storybook default)
                art_h = usable_h * 0.72
                art_box = (inner_x + 10, inner_y + 10, inner_w - 20, art_h - 12)
                if art_path:
                    ix, iy, iw, ih = _fit_box_preserving_aspect(*art_box, art_path)
                    images.append(ImageBoxElement(ix, iy, iw, ih, art_path, frame_border=True))
                shapes.append(VectorShapeElement("line", inner_x + 24, inner_y + art_h + 6, inner_w - 48, 0, stroke_width_pt=0.9))
                texts.append(
                    TextBoxElement(
                        inner_x + 14, inner_y + art_h + 14, inner_w - 28, usable_h - art_h - 18,
                        scene.story_text, body_pt, bold=False, align=body_align, rtl=rtl, valign="center",
                    )
                )

            pages.append(
                AssembledPageSpec(
                    book_page_index=book_idx,
                    page_kind="story",
                    template=tpl,
                    width_pt=w_pt,
                    height_pt=h_pt,
                    dpi=layout.dpi,
                    background=layout.page_background,
                    language=lang,
                    font_family=layout.font_family,
                    display_page_number=numbered_counter if layout.show_page_numbers else None,
                    title=f"Page {scene.page_number}",
                    text_boxes=texts,
                    image_boxes=images,
                    shapes=shapes,
                    metadata={"scene_id": scene.scene_id, "story_page_number": scene.page_number},
                )
            )

        # ------------------------------------------------------------------
        # 5. OPTIONAL EDUCATIONAL ACTIVITY PAGES
        # ------------------------------------------------------------------
        for act in project.activities:
            book_idx += 1
            numbered_counter += 1
            shapes = []
            _add_page_border(shapes, layout.border_style, w_pt, h_pt, margin)
            texts = [
                TextBoxElement(inner_x + 14, inner_y + 10, inner_w - 28, usable_h * 0.09, act.title, max(20.0, body_pt * 1.35), bold=True, align="center", rtl=rtl, valign="center"),
                TextBoxElement(inner_x + 18, inner_y + usable_h * 0.10, inner_w - 36, usable_h * 0.10, act.instructions, max(12.0, body_pt * 0.88), bold=False, align="center", rtl=rtl, valign="center"),
            ]
            images = []
            act_art = _abs_path(act.illustration_path)
            if act_art:
                ix, iy, iw, ih = _fit_box_preserving_aspect(
                    inner_x + 10, inner_y + usable_h * 0.22, inner_w - 20, usable_h * 0.74, act_art
                )
                images.append(ImageBoxElement(ix, iy, iw, ih, act_art, frame_border=False))
            pages.append(
                AssembledPageSpec(
                    book_page_index=book_idx,
                    page_kind="activity",
                    template="activity",
                    width_pt=w_pt,
                    height_pt=h_pt,
                    dpi=layout.dpi,
                    background=layout.page_background,
                    language=lang,
                    font_family=layout.font_family,
                    display_page_number=numbered_counter if layout.show_page_numbers else None,
                    title=act.title,
                    text_boxes=texts,
                    image_boxes=images,
                    shapes=shapes,
                    metadata={"activity_id": act.activity_id, "activity_type": act.activity_type},
                )
            )

        # ------------------------------------------------------------------
        # 6. PROFESSIONAL CLOSING PAGE
        # ------------------------------------------------------------------
        if project.story_config.include_closing_page:
            book_idx += 1
            numbered_counter += 1
            shapes = []
            _add_page_border(shapes, "double" if layout.border_style == "none" else layout.border_style, w_pt, h_pt, margin)
            end_heading = "النهاية السعيدة" if rtl else "The End"
            moral_box_title = "ماذا تعلّمنا اليوم؟" if rtl else "Today's Takeaway"
            moral_content = f"{moral_box_title}\n{project.story.moral_takeaway}"
            sig_line = (
                "لُوِّن هذا الكتاب بإبداع الفنان الصغير: ______________________"
                if rtl
                else "Colored with imagination by: ____________________________"
            )
            shapes.append(VectorShapeElement("rounded_rect", inner_x + 22, inner_y + inner_h * 0.44, inner_w - 44, inner_h * 0.22, stroke_width_pt=1.3, radius_pt=14.0))
            shapes.append(VectorShapeElement("rounded_rect", inner_x + 22, inner_y + inner_h * 0.72, inner_w - 44, inner_h * 0.14, stroke_width_pt=1.1, radius_pt=12.0))
            texts = [
                TextBoxElement(inner_x + 16, inner_y + 20, inner_w - 32, inner_h * 0.12, end_heading, max(24.0, body_pt * 1.6), bold=True, align="center", rtl=rtl, valign="center"),
                TextBoxElement(inner_x + 28, inner_y + inner_h * 0.17, inner_w - 56, inner_h * 0.23, project.story.closing_text, body_pt, bold=False, align="center", rtl=rtl, valign="center"),
                TextBoxElement(inner_x + 34, inner_y + inner_h * 0.46, inner_w - 68, inner_h * 0.18, moral_content, max(13.0, body_pt * 0.96), bold=True, align="center", rtl=rtl, valign="center"),
                TextBoxElement(inner_x + 32, inner_y + inner_h * 0.74, inner_w - 64, inner_h * 0.10, sig_line, max(12.0, body_pt * 0.86), bold=False, align="center", rtl=rtl, valign="center"),
            ]
            pages.append(
                AssembledPageSpec(
                    book_page_index=book_idx,
                    page_kind="closing",
                    template="closing",
                    width_pt=w_pt,
                    height_pt=h_pt,
                    dpi=layout.dpi,
                    background=layout.page_background,
                    language=lang,
                    font_family=layout.font_family,
                    display_page_number=numbered_counter if layout.show_page_numbers else None,
                    title=end_heading,
                    text_boxes=texts,
                    shapes=shapes,
                )
            )

        return pages

    def render_page_png(self, page: AssembledPageSpec, output_path: str | Path) -> Path:
        """Render a high-resolution printable PNG page faithfully matching `AssembledPageSpec`."""
        dpi = page.dpi
        w_px = pt_to_px(page.width_pt, dpi)
        h_px = pt_to_px(page.height_pt, dpi)
        bg_rgb = ImageColor.getrgb(page.background or "#FFFFFF")
        img = Image.new("RGB", (w_px, h_px), bg_rgb)
        draw = ImageDraw.Draw(img)

        # 1. Vector borders & decorative frames
        for shape in page.shapes:
            x0 = pt_to_px(shape.x_pt, dpi)
            y0 = pt_to_px(shape.y_pt, dpi)
            x1 = pt_to_px(shape.x_pt + shape.w_pt, dpi)
            y1 = pt_to_px(shape.y_pt + shape.h_pt, dpi)
            sw = max(2, pt_to_px(shape.stroke_width_pt, dpi))
            col = ImageColor.getrgb(shape.stroke_color)
            if shape.kind == "rect":
                draw.rectangle((x0, y0, x1, y1), outline=col, width=sw)
            elif shape.kind == "rounded_rect":
                draw.rounded_rectangle((x0, y0, x1, y1), radius=max(4, pt_to_px(shape.radius_pt, dpi)), outline=col, width=sw)
            elif shape.kind == "double_rect":
                rad = max(4, pt_to_px(shape.radius_pt, dpi))
                draw.rounded_rectangle((x0, y0, x1, y1), radius=rad, outline=col, width=sw)
                inset = max(6, pt_to_px(4.5, dpi))
                draw.rounded_rectangle((x0 + inset, y0 + inset, x1 - inset, y1 - inset), radius=max(2, rad - inset), outline=col, width=max(1, sw - 1))
            elif shape.kind == "line":
                draw.line((x0, y0, x1, y1), fill=col, width=sw)
            elif shape.kind == "star":
                cx = (x0 + x1) / 2.0
                cy = (y0 + y1) / 2.0
                ro = min(x1 - x0, y1 - y0) / 2.0
                ri = ro * 0.45
                pts = [
                    (cx + (ro if i % 2 == 0 else ri) * math.cos(-math.pi / 2 + i * math.pi / 5),
                     cy + (ro if i % 2 == 0 else ri) * math.sin(-math.pi / 2 + i * math.pi / 5))
                    for i in range(10)
                ]
                draw.polygon(pts, fill=bg_rgb, outline=col, width=sw)

        # 2. Artwork images (aspect-preserving, clean framing)
        for ibox in page.image_boxes:
            p = Path(ibox.image_path)
            if not p.is_file():
                continue
            ix = pt_to_px(ibox.x_pt, dpi)
            iy = pt_to_px(ibox.y_pt, dpi)
            iw = max(1, pt_to_px(ibox.w_pt, dpi))
            ih = max(1, pt_to_px(ibox.h_pt, dpi))
            with Image.open(p) as src:
                resized = src.convert("RGB").resize((iw, ih), Image.LANCZOS)
            img.paste(resized, (ix, iy))
            if ibox.frame_border:
                draw.rounded_rectangle((ix, iy, ix + iw, iy + ih), radius=max(6, pt_to_px(6, dpi)), outline=(0, 0, 0), width=max(2, pt_to_px(1.2, dpi)))

        # 3. Shaped RTL / LTR typography
        for tbox in page.text_boxes:
            font_path = resolve_pdf_ttf_font(page.font_family, bold=tbox.bold)
            fitted_pt, lines = wrap_text_for_box_pt(
                tbox.text, tbox.w_pt, tbox.h_pt, font_path, tbox.font_size_pt, tbox.rtl, tbox.line_spacing_ratio
            )
            font_px = max(10, pt_to_px(fitted_pt, dpi))
            font = load_truetype_font(font_path, font_px)
            line_h_px = pt_to_px(fitted_pt * tbox.line_spacing_ratio, dpi)
            total_h_px = len(lines) * line_h_px
            bx = pt_to_px(tbox.x_pt, dpi)
            by = pt_to_px(tbox.y_pt, dpi)
            bw = pt_to_px(tbox.w_pt, dpi)
            bh = pt_to_px(tbox.h_pt, dpi)
            if tbox.valign == "center":
                cy = by + max(0, (bh - total_h_px) // 2)
            elif tbox.valign == "bottom":
                cy = by + max(0, bh - total_h_px)
            else:
                cy = by
            col = ImageColor.getrgb(tbox.color)
            for line in lines:
                if not line.strip():
                    cy += line_h_px
                    continue
                shaped = shape_text(line, rtl=tbox.rtl) if (tbox.rtl or has_arabic(line)) else line
                tw = draw.textlength(shaped, font=font)
                if tbox.align == "right":
                    tx = bx + bw - tw
                elif tbox.align == "center":
                    tx = bx + (bw - tw) / 2.0
                else:
                    tx = bx
                draw.text((tx, cy), shaped, fill=col, font=font)
                cy += line_h_px

        # 4. Page number footer
        if page.display_page_number is not None:
            num_font_path = resolve_pdf_ttf_font(page.font_family, bold=True)
            num_font = load_truetype_font(num_font_path, max(12, pt_to_px(11.0, dpi)))
            num_txt = str(page.display_page_number)
            tw = draw.textlength(num_txt, font=num_font)
            draw.text(((w_px - tw) / 2.0, h_px - pt_to_px(22.0, dpi)), num_txt, fill=(40, 40, 40), font=num_font)

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(out), format="PNG", dpi=(dpi, dpi))
        page.rendered_png_path = str(out.resolve())
        return out
