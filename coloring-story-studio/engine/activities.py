"""Optional Educational Activities Engine for Children's Coloring Storybooks.

Generates age-adapted, pure black-and-white printable activity pages across all 10
supported activity types:
  1. find_differences
  2. connect_the_dots
  3. complete_drawing
  4. match_objects
  5. count_animals
  6. hidden_objects
  7. simple_maze
  8. alphabet_coloring
  9. number_coloring
  10. draw_your_ending
"""

from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw

from allskill_core.arabic import has_arabic, shape_text
from allskill_core.errors import ValidationError
from allskill_core.fonts import default_arabic_font_path, default_latin_font_path, load_truetype_font

from .models import ACTIVITY_TYPES, AGE_GROUPS, ActivityPage, StoryConfig


def _line_width_for_age(age_group: str, scale: int = 2) -> int:
    base = AGE_GROUPS.get(age_group, AGE_GROUPS["6-8"])["stroke_width_px"]
    return max(3, int(round(base * scale)))


def _draw_star(draw: ImageDraw.ImageDraw, cx: float, cy: float, r_outer: float, r_inner: float, width: int, fill=None):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        r = r_outer if i % 2 == 0 else r_inner
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    draw.polygon(pts, fill=fill or (255, 255, 255), outline=(0, 0, 0), width=width)


def _draw_cloud(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, width: int):
    # Pure white cloud interior with clean black contour (draw circles then clear interior seams).
    circles = [
        (cx - r * 0.85, cy + r * 0.12, r * 0.52),
        (cx - r * 0.30, cy - r * 0.22, r * 0.64),
        (cx + r * 0.38, cy - r * 0.14, r * 0.58),
        (cx + r * 0.88, cy + r * 0.15, r * 0.46),
    ]
    for x, y, rad in circles:
        draw.ellipse((x - rad, y - rad, x + rad, y + rad), fill=(0, 0, 0))
    draw.rectangle((cx - r * 0.85, cy + r * 0.05, cx + r * 0.88, cy + r * 0.62), fill=(0, 0, 0))
    inset = width
    for x, y, rad in circles:
        ir = max(2, rad - inset)
        draw.ellipse((x - ir, y - ir, x + ir, y + ir), fill=(255, 255, 255))
    draw.rectangle(
        (cx - r * 0.85 + inset * 0.3, cy + r * 0.05, cx + r * 0.88 - inset * 0.3, cy + r * 0.62 - inset),
        fill=(255, 255, 255),
    )


def _draw_sun(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, width: int, rays: int = 8):
    for i in range(rays):
        ang = i * (2 * math.pi / rays)
        x1 = cx + (r * 1.2) * math.cos(ang)
        y1 = cy + (r * 1.2) * math.sin(ang)
        x2 = cx + (r * 1.65) * math.cos(ang)
        y2 = cy + (r * 1.65) * math.sin(ang)
        draw.line((x1, y1, x2, y2), fill=(0, 0, 0), width=width)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255), outline=(0, 0, 0), width=width)


def _draw_flower(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, width: int, petals: int = 6):
    draw.line((cx, cy + r * 0.6, cx, cy + r * 2.2), fill=(0, 0, 0), width=width)
    draw.ellipse((cx, cy + r * 1.2, cx + r * 0.75, cy + r * 1.65), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    for i in range(petals):
        ang = i * (2 * math.pi / petals)
        px = cx + r * 0.68 * math.cos(ang)
        py = cy + r * 0.68 * math.sin(ang)
        pr = r * 0.42
        draw.ellipse((px - pr, py - pr, px + pr, py + pr), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    cr = r * 0.36
    draw.ellipse((cx - cr, cy - cr, cx + cr, cy + cr), fill=(255, 255, 255), outline=(0, 0, 0), width=width)


def _draw_butterfly(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, width: int):
    # Wings (pure white colorable regions with clean black outlines)
    draw.ellipse((cx - r * 1.15, cy - r * 0.8, cx - r * 0.08, cy + r * 0.15), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.ellipse((cx + r * 0.08, cy - r * 0.8, cx + r * 1.15, cy + r * 0.15), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.ellipse((cx - r * 0.85, cy + r * 0.02, cx - r * 0.08, cy + r * 0.78), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.ellipse((cx + r * 0.08, cy + r * 0.02, cx + r * 0.85, cy + r * 0.78), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    # Body
    draw.rounded_rectangle((cx - r * 0.14, cy - r * 0.55, cx + r * 0.14, cy + r * 0.65), radius=int(r * 0.14), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.line((cx - r * 0.06, cy - r * 0.55, cx - r * 0.35, cy - r * 0.95), fill=(0, 0, 0), width=max(2, width - 1))
    draw.line((cx + r * 0.06, cy - r * 0.55, cx + r * 0.35, cy - r * 0.95), fill=(0, 0, 0), width=max(2, width - 1))


def _draw_house(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, width: int, with_chimney: bool = True, with_window_bars: bool = True):
    if with_chimney:
        draw.rectangle((cx + r * 0.35, cy - r * 1.15, cx + r * 0.65, cy - r * 0.35), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.rectangle((cx - r * 0.9, cy - r * 0.25, cx + r * 0.9, cy + r * 0.95), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.polygon([(cx - r * 1.1, cy - r * 0.22), (cx, cy - r * 1.15), (cx + r * 1.1, cy - r * 0.22)], fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.rounded_rectangle((cx - r * 0.22, cy + r * 0.22, cx + r * 0.22, cy + r * 0.95), radius=int(r * 0.12), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    # Windows
    for wx in (cx - r * 0.58, cx + r * 0.58):
        draw.rectangle((wx - r * 0.18, cy + r * 0.02, wx + r * 0.18, cy + r * 0.38), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
        if with_window_bars:
            draw.line((wx, cy + r * 0.02, wx, cy + r * 0.38), fill=(0, 0, 0), width=max(2, width - 2))
            draw.line((wx - r * 0.18, cy + r * 0.20, wx + r * 0.18, cy + r * 0.20), fill=(0, 0, 0), width=max(2, width - 2))


def _draw_apple(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, width: int):
    draw.ellipse((cx - r * 0.85, cy - r * 0.55, cx + r * 0.18, cy + r * 0.85), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.ellipse((cx - r * 0.18, cy - r * 0.55, cx + r * 0.85, cy + r * 0.85), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    # Smooth central interior clear
    draw.ellipse((cx - r * 0.55, cy - r * 0.35, cx + r * 0.55, cy + r * 0.72), fill=(255, 255, 255))
    draw.line((cx, cy - r * 0.48, cx + r * 0.08, cy - r * 0.98), fill=(0, 0, 0), width=width)
    draw.ellipse((cx + r * 0.08, cy - r * 0.96, cx + r * 0.58, cy - r * 0.62), fill=(255, 255, 255), outline=(0, 0, 0), width=width)


def _draw_simple_bunny_icon(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, width: int):
    # Two tall ears + round head + friendly smile
    draw.ellipse((cx - r * 0.55, cy - r * 1.45, cx - r * 0.12, cy - r * 0.25), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.ellipse((cx + r * 0.12, cy - r * 1.45, cx + r * 0.55, cy - r * 0.25), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.ellipse((cx - r * 0.75, cy - r * 0.55, cx + r * 0.75, cy + r * 0.85), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    er = max(3, int(r * 0.10))
    draw.ellipse((cx - r * 0.30 - er, cy - er, cx - r * 0.30 + er, cy + er), fill=(0, 0, 0))
    draw.ellipse((cx + r * 0.30 - er, cy - er, cx + r * 0.30 + er, cy + er), fill=(0, 0, 0))
    draw.arc((cx - r * 0.28, cy + r * 0.10, cx + r * 0.28, cy + r * 0.52), 15, 165, fill=(0, 0, 0), width=max(2, width - 1))


def _draw_simple_bird_icon(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, width: int):
    draw.ellipse((cx - r * 0.85, cy - r * 0.50, cx + r * 0.65, cy + r * 0.65), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.polygon([(cx + r * 0.58, cy - r * 0.12), (cx + r * 1.05, cy + r * 0.05), (cx + r * 0.58, cy + r * 0.22)], fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.polygon([(cx - r * 0.78, cy - r * 0.05), (cx - r * 1.20, cy - r * 0.35), (cx - r * 1.15, cy + r * 0.30)], fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.arc((cx - r * 0.35, cy - r * 0.15, cx + r * 0.25, cy + r * 0.35), 0, 180, fill=(0, 0, 0), width=width)
    er = max(3, int(r * 0.09))
    draw.ellipse((cx + r * 0.22 - er, cy - r * 0.18 - er, cx + r * 0.22 + er, cy - r * 0.18 + er), fill=(0, 0, 0))


def _draw_simple_cat_icon(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, width: int):
    draw.polygon([(cx - r * 0.68, cy - r * 0.25), (cx - r * 0.52, cy - r * 1.05), (cx - r * 0.10, cy - r * 0.55)], fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.polygon([(cx + r * 0.68, cy - r * 0.25), (cx + r * 0.52, cy - r * 1.05), (cx + r * 0.10, cy - r * 0.55)], fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    draw.ellipse((cx - r * 0.75, cy - r * 0.58, cx + r * 0.75, cy + r * 0.80), fill=(255, 255, 255), outline=(0, 0, 0), width=width)
    er = max(3, int(r * 0.09))
    draw.ellipse((cx - r * 0.28 - er, cy - r * 0.04 - er, cx - r * 0.28 + er, cy - r * 0.04 + er), fill=(0, 0, 0))
    draw.ellipse((cx + r * 0.28 - er, cy - r * 0.04 - er, cx + r * 0.28 + er, cy - r * 0.04 + er), fill=(0, 0, 0))
    for dy in (-0.05, 0.14):
        draw.line((cx - r * 0.88, cy + r * dy, cx - r * 0.48, cy + r * (dy + 0.04)), fill=(0, 0, 0), width=max(2, width - 2))
        draw.line((cx + r * 0.48, cy + r * (dy + 0.04), cx + r * 0.88, cy + r * dy), fill=(0, 0, 0), width=max(2, width - 2))


def _generate_solvable_maze(cols: int, rows: int, seed: int = 42) -> Dict[str, Any]:
    """Generate a guaranteed-solvable perfect maze using iterative randomized DFS."""
    rng = random.Random(seed)
    # Walls: N, E, S, W for each cell
    walls = [[[True, True, True, True] for _ in range(cols)] for _ in range(rows)]
    visited = [[False] * cols for _ in range(rows)]
    stack = [(0, 0)]
    visited[0][0] = True
    dirs = [(0, -1, 0, 2), (1, 0, 1, 3), (0, 1, 2, 0), (-1, 0, 3, 1)]
    while stack:
        x, y = stack[-1]
        neighbors = []
        for dx, dy, w_cur, w_nxt in dirs:
            nx, ny = x + dx, y + dy
            if 0 <= nx < cols and 0 <= ny < rows and not visited[ny][nx]:
                neighbors.append((nx, ny, w_cur, w_nxt))
        if neighbors:
            nx, ny, w_cur, w_nxt = rng.choice(neighbors)
            walls[y][x][w_cur] = False
            walls[ny][nx][w_nxt] = False
            visited[ny][nx] = True
            stack.append((nx, ny))
        else:
            stack.pop()
    walls[0][0][3] = False  # Entrance on west of top-left
    walls[rows - 1][cols - 1][1] = False  # Exit on east of bottom-right
    return {"cols": cols, "rows": rows, "walls": walls}


class ActivityEngine:
    """Plans and renders age-appropriate pure black-and-white printable educational activities."""

    def create_activities(self, config: StoryConfig) -> List[ActivityPage]:
        pages: List[ActivityPage] = []
        lang = config.language
        age = config.age_group
        age_info = AGE_GROUPS[age]
        for idx, act_type in enumerate(config.activities):
            if act_type not in ACTIVITY_TYPES:
                raise ValidationError("Unsupported educational activity type: %r" % act_type)
            title = ACTIVITY_TYPES[act_type]["ar" if lang == "ar" else "en"]
            instr, payload = self._activity_spec(act_type, lang, age, age_info, config.title, idx)
            pages.append(
                ActivityPage(
                    activity_id=f"activity-{idx + 1:02d}-{act_type}",
                    activity_type=act_type,
                    title=title,
                    instructions=instr,
                    age_group=age,
                    language=lang,
                    payload=payload,
                )
            )
        return pages

    def _activity_spec(
        self,
        act_type: str,
        lang: str,
        age: str,
        age_info: Dict[str, Any],
        book_title: str,
        idx: int,
    ) -> Tuple[str, Dict[str, Any]]:
        if act_type == "find_differences":
            count = 3 if age == "3-5" else (5 if age == "6-8" else 6)
            instr = (
                f"تأمّل الصورتين بعناية وضع دائرة حول {count} اختلافات بينهما، ثم لوّنهما!"
                if lang == "ar"
                else f"Look closely at both pictures, circle {count} differences, and color them in!"
            )
            return instr, {"difference_count": count}
        if act_type == "connect_the_dots":
            dots = int(age_info["dot_count"])
            instr = (
                f"وصّل النقاط بالترتيب من 1 إلى {dots} لاكتشاف الشكل المخفي ثم لوّنه!"
                if lang == "ar"
                else f"Connect the dots in order from 1 to {dots} to reveal the shape, then color it!"
            )
            return instr, {"dot_count": dots, "shape": "star"}
        if act_type == "complete_drawing":
            instr = (
                "أكمل النصف الآخر من الفراشة والزهرة فوق الخط المنقط ثم لوّن الرسم كاملاً!"
                if lang == "ar"
                else "Complete the missing half of the butterfly along the dotted line, then color it!"
            )
            return instr, {"subject": "butterfly"}
        if act_type == "match_objects":
            pairs = 3 if age == "3-5" else 4
            instr = (
                "صل بخط بين كل شكل في العمود الأيمن ونظيره المطابق في العمود الأيسر، ثم لوّن الأشكال!"
                if lang == "ar"
                else "Draw a line to match each shape on the left with its twin on the right, then color them!"
            )
            return instr, {"pairs": pairs}
        if act_type == "count_animals":
            total_bunnies = 3 if age == "3-5" else 5
            total_birds = 2 if age == "3-5" else 4
            total_cats = 2 if age == "3-5" else 3
            instr = (
                "عُدّ كل نوع من الأصدقاء في الصورة واكتب العدد داخل المربع في الأسفل، ثم لوّنهم!"
                if lang == "ar"
                else "Count each friendly animal below, write the number in the box, and color them all!"
            )
            return instr, {"bunnies": total_bunnies, "birds": total_birds, "cats": total_cats}
        if act_type == "hidden_objects":
            targets = ["star", "apple", "butterfly"] if age == "3-5" else ["star", "apple", "butterfly", "flower"]
            instr = (
                "ابحث داخل المشهد عن الأشكال المرسومة في الشريط السفلي وضع دائرة حولها!"
                if lang == "ar"
                else "Search the scene to find and circle every hidden shape shown in the bottom bar!"
            )
            return instr, {"targets": targets}
        if act_type == "simple_maze":
            grid = int(age_info["maze_grid"])
            instr = (
                "ساعد بطل القصة في إيجاد الطريق الصحيح عبر المتاهة للوصول إلى النجمة!"
                if lang == "ar"
                else "Help our storybook friend trace the path through the maze to reach the star!"
            )
            return instr, {"cols": grid, "rows": grid, "seed": 100 + idx}
        if act_type == "alphabet_coloring":
            letter = "أ" if lang == "ar" else "A"
            word = "أرنب" if lang == "ar" else "Adventure"
            instr = (
                f"لوّن الحرف الكبير ({letter}) وتعرّف على كلمة «{word}»، ثم لوّن الشكل المرافق!"
                if lang == "ar"
                else f"Color the big letter ({letter}) for \"{word}\" and color the friendly picture beside it!"
            )
            return instr, {"letter": letter, "word": word}
        if act_type == "number_coloring":
            num = 3 if age == "3-5" else (5 if age == "6-8" else 7)
            instr = (
                f"لوّن الرقم ({num}) وعدّ النجوم بجانبه ثم لوّنها بألوانٍ زاهية!"
                if lang == "ar"
                else f"Color the number ({num}), count each star beside it, and color them brightly!"
            )
            return instr, {"number": num}
        # draw_your_ending
        instr = (
            f"تخيّل نهايةً جديدةً لقصة «{book_title}» وارسمها داخل الإطار الجميل ثم لوّنها!"
            if lang == "ar"
            else f"Imagine your own ending to \"{book_title}\" and draw it inside the storybook frame!"
        )
        return instr, {"prompt_frame": True}

    def render_activity_image(
        self,
        activity: ActivityPage,
        output_path: str | Path,
        width: int = 1600,
        height: int = 1200,
    ) -> Path:
        """Render a crisp, 2x-supersampled pure B&W printable activity illustration PNG."""
        ss = 2
        W, H = width * ss, height * ss
        img = Image.new("RGB", (W, H), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        lw = _line_width_for_age(activity.age_group, scale=ss)
        act = activity.activity_type
        payload = activity.payload or {}

        if act == "find_differences":
            self._render_find_differences(draw, W, H, lw, int(payload.get("difference_count", 5)))
        elif act == "connect_the_dots":
            self._render_connect_the_dots(draw, W, H, lw, int(payload.get("dot_count", 16)))
        elif act == "complete_drawing":
            self._render_complete_drawing(draw, W, H, lw)
        elif act == "match_objects":
            self._render_match_objects(draw, W, H, lw, int(payload.get("pairs", 4)))
        elif act == "count_animals":
            self._render_count_animals(draw, W, H, lw, payload)
        elif act == "hidden_objects":
            self._render_hidden_objects(draw, W, H, lw, list(payload.get("targets", ["star", "apple", "butterfly"])))
        elif act == "simple_maze":
            self._render_maze(
                draw, W, H, lw, int(payload.get("cols", 8)), int(payload.get("rows", 8)), int(payload.get("seed", 101))
            )
        elif act == "alphabet_coloring":
            self._render_alphabet(draw, W, H, lw, str(payload.get("letter", "A")), activity.language)
        elif act == "number_coloring":
            self._render_number(draw, W, H, lw, int(payload.get("number", 5)))
        else:
            self._render_draw_your_ending(draw, W, H, lw)

        # Downsample cleanly with thresholded B&W line art so there is zero color/gray shading.
        small = img.resize((width, height), Image.LANCZOS).convert("L")
        bw = small.point(lambda p: 0 if p < 200 else 255).convert("RGB")
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        bw.save(str(out), format="PNG", dpi=(300, 300))
        return out

    def _render_find_differences(self, draw: ImageDraw.ImageDraw, W: int, H: int, lw: int, diff_count: int):
        gap = int(W * 0.04)
        panel_w = (W - gap * 3) // 2
        panel_h = int(H * 0.86)
        top = int(H * 0.07)
        for panel_idx in (0, 1):
            x0 = gap + panel_idx * (panel_w + gap)
            y0 = top
            draw.rounded_rectangle((x0, y0, x0 + panel_w, y0 + panel_h), radius=36, fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
            # Ground hill
            draw.arc((x0 + 20, y0 + int(panel_h * 0.62), x0 + panel_w - 20, y0 + int(panel_h * 1.15)), 195, 345, fill=(0, 0, 0), width=lw)
            # Sun (diff 1: ray count 8 vs 6)
            _draw_sun(draw, x0 + panel_w * 0.22, y0 + panel_h * 0.20, panel_w * 0.08, lw, rays=8 if panel_idx == 0 else (6 if diff_count >= 1 else 8))
            # Cloud (always left, diff 2: second cloud only on panel 1)
            _draw_cloud(draw, x0 + panel_w * 0.72, y0 + panel_h * 0.18, panel_w * 0.11, lw)
            if panel_idx == 1 and diff_count >= 2:
                _draw_cloud(draw, x0 + panel_w * 0.45, y0 + panel_h * 0.24, panel_w * 0.07, lw)
            # House (diff 3: chimney present vs missing; diff 4: window bars)
            _draw_house(
                draw,
                x0 + panel_w * 0.50,
                y0 + panel_h * 0.55,
                panel_w * 0.20,
                lw,
                with_chimney=(panel_idx == 0 or diff_count < 3),
                with_window_bars=(panel_idx == 0 or diff_count < 4),
            )
            # Flowers (diff 5: extra flower on panel 0)
            _draw_flower(draw, x0 + panel_w * 0.18, y0 + panel_h * 0.68, panel_w * 0.055, lw)
            if panel_idx == 0 or diff_count < 5:
                _draw_flower(draw, x0 + panel_w * 0.82, y0 + panel_h * 0.68, panel_w * 0.055, lw)
            # Butterfly (diff 6: extra star on panel 1)
            _draw_butterfly(draw, x0 + panel_w * 0.26, y0 + panel_h * 0.40, panel_w * 0.06, lw)
            if panel_idx == 1 and diff_count >= 6:
                _draw_star(draw, x0 + panel_w * 0.80, y0 + panel_h * 0.42, panel_w * 0.055, panel_w * 0.025, lw)

    def _render_connect_the_dots(self, draw: ImageDraw.ImageDraw, W: int, H: int, lw: int, dot_count: int):
        cx, cy = W / 2, H / 2
        r_out = min(W, H) * 0.36
        r_in = r_out * 0.46
        # Build polygon contour of a 5-point star and sample dot_count points evenly along edges.
        vertices = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            r = r_out if i % 2 == 0 else r_in
            vertices.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        dots: List[Tuple[float, float]] = []
        total_edges = len(vertices)
        for i in range(dot_count):
            pos = (i / float(dot_count)) * total_edges
            e_idx = int(pos) % total_edges
            frac = pos - int(pos)
            x1, y1 = vertices[e_idx]
            x2, y2 = vertices[(e_idx + 1) % total_edges]
            dots.append((x1 + (x2 - x1) * frac, y1 + (y2 - y1) * frac))

        font = load_truetype_font(default_latin_font_path(bold_only=True), max(34, int(min(W, H) * 0.026)))
        # Starter segment between dot 1 and dot 2 so the child knows where to begin.
        draw.line((dots[0], dots[1]), fill=(0, 0, 0), width=max(3, lw // 2))
        dot_r = max(12, lw + 4)
        for idx, (dx, dy) in enumerate(dots, start=1):
            draw.ellipse((dx - dot_r, dy - dot_r, dx + dot_r, dy + dot_r), fill=(0, 0, 0))
            # Push label outward from center to avoid overlap.
            vx, vy = dx - cx, dy - cy
            dist = max(1.0, math.hypot(vx, vy))
            lx = dx + (vx / dist) * (dot_r * 3.1) - 16
            ly = dy + (vy / dist) * (dot_r * 3.1) - 20
            draw.text((lx, ly), str(idx), fill=(0, 0, 0), font=font)
        # Cute friendly eyes inside the star center for coloring charm.
        draw.ellipse((cx - r_in * 0.34, cy - r_in * 0.16, cx - r_in * 0.16, cy + r_in * 0.02), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.ellipse((cx + r_in * 0.16, cy - r_in * 0.16, cx + r_in * 0.34, cy + r_in * 0.02), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.arc((cx - r_in * 0.28, cy + r_in * 0.02, cx + r_in * 0.28, cy + r_in * 0.36), 15, 165, fill=(0, 0, 0), width=lw)

    def _render_complete_drawing(self, draw: ImageDraw.ImageDraw, W: int, H: int, lw: int):
        cx, cy = W // 2, H // 2
        # Symmetry center dashed line
        for y in range(int(H * 0.08), int(H * 0.92), 48):
            draw.line((cx, y, cx, min(int(H * 0.92), y + 24)), fill=(0, 0, 0), width=max(3, lw // 2))
        r = min(W, H) * 0.32
        # Complete LEFT half of a big decorative butterfly
        draw.ellipse((cx - r * 1.18, cy - r * 0.85, cx, cy + r * 0.14), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.ellipse((cx - r * 0.88, cy + r * 0.04, cx, cy + r * 0.86), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        # Decorative colorable circles on left wing
        draw.ellipse((cx - r * 0.85, cy - r * 0.52, cx - r * 0.35, cy - r * 0.04), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.ellipse((cx - r * 0.62, cy + r * 0.24, cx - r * 0.24, cy + r * 0.62), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        # Clear right half of ellipses so only left half is drawn solid
        draw.rectangle((cx + lw, int(H * 0.08), W - 20, int(H * 0.92)), fill=(255, 255, 255))
        # Subtle dotted guide points on the RIGHT half for child guidance
        for px, py in [
            (cx + r * 0.55, cy - r * 0.84),
            (cx + r * 1.16, cy - r * 0.36),
            (cx + r * 0.62, cy + r * 0.12),
            (cx + r * 0.84, cy + r * 0.52),
            (cx + r * 0.40, cy + r * 0.84),
        ]:
            draw.ellipse((px - 8, py - 8, px + 8, py + 8), fill=(0, 0, 0))
        # Center body + antennae
        draw.rounded_rectangle((cx - r * 0.13, cy - r * 0.58, cx + r * 0.13, cy + r * 0.72), radius=int(r * 0.13), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        draw.line((cx - r * 0.06, cy - r * 0.58, cx - r * 0.36, cy - r * 0.96), fill=(0, 0, 0), width=lw)

    def _render_match_objects(self, draw: ImageDraw.ImageDraw, W: int, H: int, lw: int, pairs: int):
        icons = [
            ("sun", lambda cx, cy, r: _draw_sun(draw, cx, cy, r * 0.62, lw)),
            ("star", lambda cx, cy, r: _draw_star(draw, cx, cy, r * 0.85, r * 0.40, lw)),
            ("apple", lambda cx, cy, r: _draw_apple(draw, cx, cy, r * 0.78, lw)),
            ("butterfly", lambda cx, cy, r: _draw_butterfly(draw, cx, cy, r * 0.72, lw)),
        ][:pairs]
        right_order = list(reversed(icons))
        if pairs >= 3:
            right_order = [icons[1], icons[pairs - 1], icons[0]] + icons[2 : pairs - 1]
        step_y = H / (pairs + 1)
        icon_r = min(W * 0.08, step_y * 0.36)
        left_x = W * 0.24
        right_x = W * 0.76
        dot_r = max(14, lw + 6)
        for i in range(pairs):
            cy = step_y * (i + 1)
            icons[i][1](left_x, cy, icon_r)
            right_order[i][1](right_x, cy, icon_r)
            draw.ellipse((W * 0.38 - dot_r, cy - dot_r, W * 0.38 + dot_r, cy + dot_r), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
            draw.ellipse((W * 0.62 - dot_r, cy - dot_r, W * 0.62 + dot_r, cy + dot_r), fill=(255, 255, 255), outline=(0, 0, 0), width=lw)

    def _render_count_animals(self, draw: ImageDraw.ImageDraw, W: int, H: int, lw: int, payload: Dict[str, Any]):
        bunnies = int(payload.get("bunnies", 4))
        birds = int(payload.get("birds", 3))
        cats = int(payload.get("cats", 2))
        items = (["bunny"] * bunnies) + (["bird"] * birds) + (["cat"] * cats)
        rng = random.Random(77)
        rng.shuffle(items)
        cols = 4
        rows = max(2, math.ceil(len(items) / cols))
        top_area_h = int(H * 0.70)
        cell_w = (W - 160) / cols
        cell_h = (top_area_h - 80) / rows
        r = min(cell_w, cell_h) * 0.30
        for idx, kind in enumerate(items):
            row, col = divmod(idx, cols)
            cx = 80 + col * cell_w + cell_w * 0.5
            cy = 50 + row * cell_h + cell_h * 0.5
            if kind == "bunny":
                _draw_simple_bunny_icon(draw, cx, cy, r, lw)
            elif kind == "bird":
                _draw_simple_bird_icon(draw, cx, cy, r, lw)
            else:
                _draw_simple_cat_icon(draw, cx, cy, r, lw)
        # Bottom counting answer boxes
        bar_y = int(H * 0.76)
        draw.line((80, bar_y - 24, W - 80, bar_y - 24), fill=(0, 0, 0), width=lw)
        legend = [
            ("bunny", lambda x, y, rad: _draw_simple_bunny_icon(draw, x, y, rad, lw)),
            ("bird", lambda x, y, rad: _draw_simple_bird_icon(draw, x, y, rad, lw)),
            ("cat", lambda x, y, rad: _draw_simple_cat_icon(draw, x, y, rad, lw)),
        ]
        slot_w = (W - 160) / 3
        for idx, (_, fn) in enumerate(legend):
            sx = 80 + idx * slot_w
            fn(sx + slot_w * 0.30, bar_y + H * 0.10, min(slot_w * 0.14, H * 0.065))
            bx0 = sx + slot_w * 0.54
            by0 = bar_y + H * 0.03
            bx1 = sx + slot_w * 0.84
            by1 = bar_y + H * 0.17
            draw.rounded_rectangle((bx0, by0, bx1, by1), radius=24, fill=(255, 255, 255), outline=(0, 0, 0), width=lw)

    def _render_hidden_objects(self, draw: ImageDraw.ImageDraw, W: int, H: int, lw: int, targets: List[str]):
        scene_h = int(H * 0.74)
        draw.rounded_rectangle((60, 40, W - 60, scene_h), radius=36, fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        # Scenic background: hills, house, sun, clouds, trees
        draw.arc((60, int(scene_h * 0.55), W - 60, int(scene_h * 1.15)), 195, 345, fill=(0, 0, 0), width=lw)
        _draw_sun(draw, W * 0.16, scene_h * 0.22, W * 0.045, lw)
        _draw_cloud(draw, W * 0.76, scene_h * 0.20, W * 0.075, lw)
        _draw_house(draw, W * 0.50, scene_h * 0.52, W * 0.12, lw)
        # Hide the target items cleanly across the scene
        spots = {
            "star": (W * 0.84, scene_h * 0.35),
            "apple": (W * 0.24, scene_h * 0.76),
            "butterfly": (W * 0.30, scene_h * 0.34),
            "flower": (W * 0.76, scene_h * 0.72),
        }
        r = W * 0.036
        for t in targets:
            cx, cy = spots.get(t, (W * 0.65, scene_h * 0.60))
            if t == "star":
                _draw_star(draw, cx, cy, r, r * 0.45, lw)
            elif t == "apple":
                _draw_apple(draw, cx, cy, r * 0.9, lw)
            elif t == "butterfly":
                _draw_butterfly(draw, cx, cy, r * 0.95, lw)
            else:
                _draw_flower(draw, cx, cy, r * 0.8, lw)
        # Legend bar at bottom
        ly = int(H * 0.86)
        slot_w = (W - 160) / max(1, len(targets))
        for i, t in enumerate(targets):
            cx = 80 + i * slot_w + slot_w * 0.5
            draw.rounded_rectangle((cx - 120, ly - 100, cx + 120, ly + 100), radius=24, fill=(255, 255, 255), outline=(0, 0, 0), width=max(3, lw - 2))
            if t == "star":
                _draw_star(draw, cx, ly, 58, 26, lw)
            elif t == "apple":
                _draw_apple(draw, cx, ly, 54, lw)
            elif t == "butterfly":
                _draw_butterfly(draw, cx, ly, 54, lw)
            else:
                _draw_flower(draw, cx, ly - 16, 42, lw)

    def _render_maze(self, draw: ImageDraw.ImageDraw, W: int, H: int, lw: int, cols: int, rows: int, seed: int):
        maze = _generate_solvable_maze(cols, rows, seed=seed)
        pad_x = int(W * 0.16)
        pad_y = int(H * 0.08)
        usable_w = W - pad_x * 2
        usable_h = H - pad_y * 2
        cell = min(usable_w / cols, usable_h / rows)
        ox = (W - cell * cols) / 2
        oy = (H - cell * rows) / 2
        walls = maze["walls"]
        wall_w = max(5, lw)
        for r in range(rows):
            for c in range(cols):
                x0 = ox + c * cell
                y0 = oy + r * cell
                x1 = x0 + cell
                y1 = y0 + cell
                w_n, w_e, w_s, w_w = walls[r][c]
                if w_n:
                    draw.line((x0, y0, x1, y0), fill=(0, 0, 0), width=wall_w)
                if w_e:
                    draw.line((x1, y0, x1, y1), fill=(0, 0, 0), width=wall_w)
                if w_s:
                    draw.line((x0, y1, x1, y1), fill=(0, 0, 0), width=wall_w)
                if w_w:
                    draw.line((x0, y0, x0, y1), fill=(0, 0, 0), width=wall_w)
        # Start character icon on left of entrance, goal star on right of exit
        _draw_simple_bunny_icon(draw, ox - cell * 0.65, oy + cell * 0.55, min(cell * 0.42, pad_x * 0.34), lw)
        _draw_star(draw, ox + cols * cell + cell * 0.65, oy + (rows - 0.5) * cell, min(cell * 0.46, pad_x * 0.36), min(cell * 0.22, pad_x * 0.17), lw)

    def _render_alphabet(self, draw: ImageDraw.ImageDraw, W: int, H: int, lw: int, letter: str, language: str):
        # Giant hollow outline letter on one side + cute bunny/apple illustration on the other.
        font_path = default_arabic_font_path(family="cairo", weight="black") if has_arabic(letter) else default_latin_font_path()
        font_size = int(min(W, H) * 0.56)
        font = load_truetype_font(font_path, font_size)
        rendered = shape_text(letter, rtl=True) if has_arabic(letter) else letter
        bbox = draw.textbbox((0, 0), rendered, font=font, stroke_width=lw + 4)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        lx = (W * 0.30) - tw / 2 - bbox[0]
        ly = (H * 0.50) - th / 2 - bbox[1]
        # Hollow coloring letter: black stroke + pure white fill!
        draw.text((lx, ly), rendered, font=font, fill=(255, 255, 255), stroke_width=lw + 4, stroke_fill=(0, 0, 0))
        # Accompanying colorable bunny illustration on right
        _draw_simple_bunny_icon(draw, W * 0.72, H * 0.54, min(W, H) * 0.24, lw)
        _draw_star(draw, W * 0.85, H * 0.22, 62, 28, lw)
        _draw_flower(draw, W * 0.56, H * 0.74, 52, lw)

    def _render_number(self, draw: ImageDraw.ImageDraw, W: int, H: int, lw: int, number: int):
        font_path = default_latin_font_path()
        font = load_truetype_font(font_path, int(min(W, H) * 0.58))
        text = str(number)
        bbox = draw.textbbox((0, 0), text, font=font, stroke_width=lw + 4)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        lx = W * 0.26 - tw / 2 - bbox[0]
        ly = H * 0.50 - th / 2 - bbox[1]
        draw.text((lx, ly), text, font=font, fill=(255, 255, 255), stroke_width=lw + 4, stroke_fill=(0, 0, 0))
        # Draw exact `number` colorable stars neatly arranged on the right
        cols = 2 if number <= 4 else 3
        rows = math.ceil(number / cols)
        area_x0, area_x1 = W * 0.48, W * 0.92
        area_y0, area_y1 = H * 0.16, H * 0.84
        cw = (area_x1 - area_x0) / cols
        ch = (area_y1 - area_y0) / rows
        r = min(cw, ch) * 0.36
        for i in range(number):
            row, col = divmod(i, cols)
            cx = area_x0 + col * cw + cw * 0.5
            cy = area_y0 + row * ch + ch * 0.5
            _draw_star(draw, cx, cy, r, r * 0.45, lw)

    def _render_draw_your_ending(self, draw: ImageDraw.ImageDraw, W: int, H: int, lw: int):
        # Clean open drawing frame with subtle corner stars and soft ground hill starter
        pad = 90
        draw.rounded_rectangle((pad, pad, W - pad, H - pad), radius=48, fill=(255, 255, 255), outline=(0, 0, 0), width=lw)
        for sx, sy in [(pad + 90, pad + 90), (W - pad - 90, pad + 90)]:
            _draw_star(draw, sx, sy, 48, 22, max(3, lw - 2))
        # Dashed starter horizon line near bottom so kids feel invited to draw
        y = int(H * 0.78)
        for x in range(pad + 80, W - pad - 80, 64):
            draw.line((x, y, min(W - pad - 80, x + 32), y), fill=(0, 0, 0), width=max(3, lw // 2))
