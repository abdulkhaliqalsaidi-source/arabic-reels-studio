"""Print-Ready Vector-Text PDF 1.4 & Multi-Format Export Engine.

Generates real, standards-compliant PDF 1.4 documents with:
  - Genuine embedded SIL OFL TrueType CIDFontType2 fonts (`Identity-H` +
    `CIDToGIDMap /Identity` + exact `hmtx` `/W` widths + `/ToUnicode` CMap).
  - Crisp native vector typography (NEVER rasterizes story text!).
  - Full Arabic RTL shaping (`arabic-reshaper` + `python-bidi`) and English LTR.
  - High-resolution lossless `/FlateDecode` image XObjects cleanly separated from text.
  - Exact PDF page dimensions (A4 Portrait/Landscape, US Letter, Square, Custom),
    consistent margins, vector borders, page numbering, and zero blank pages.

Also exports all 5 required publication formats:
  1. Print-ready PDF
  2. Individual high-res PNG pages
  3. High-resolution ZIP archive
  4. Editable sanitized project JSON
  5. Story text documents (.txt and .md)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import struct
from typing import Any, Dict, List, Optional, Sequence, Tuple
import zipfile
import zlib

from PIL import Image

from allskill_core.arabic import has_arabic, shape_text
from allskill_core.errors import ValidationError
from allskill_core.io import write_json_atomic

from .layout_engine import AssembledPageSpec, resolve_pdf_ttf_font, wrap_text_for_box_pt
from .models import BookProject


# ---------------------------------------------------------------------------
# Pure-Python TrueType SFNT Parser for CIDFontType2 Embedding
# ---------------------------------------------------------------------------

class TrueTypeFontData:
    """Extracts cmap, hmtx advance widths, and metrics from a static TrueType (.ttf) file."""

    def __init__(self, font_path: Path):
        self.path = Path(font_path)
        self.raw_bytes = self.path.read_bytes()
        self.ps_name = self.path.stem.replace(" ", "-")
        self.tables = self._parse_table_directory(self.raw_bytes)
        if "glyf" not in self.tables or "cmap" not in self.tables or "hmtx" not in self.tables:
            raise ValidationError(f"Font {self.path} is not a static TrueType (glyf) font")

        # head table: unitsPerEm & bbox
        head_off, _ = self.tables["head"]
        self.units_per_em = struct.unpack(">H", self.raw_bytes[head_off + 18 : head_off + 20])[0]
        x_min, y_min, x_max, y_max = struct.unpack(">hhhh", self.raw_bytes[head_off + 36 : head_off + 44])
        self.bbox = (
            self._to_1000(x_min),
            self._to_1000(y_min),
            self._to_1000(x_max),
            self._to_1000(y_max),
        )

        # hhea table: ascent, descent, numberOfHMetrics
        hhea_off, _ = self.tables["hhea"]
        asc, desc = struct.unpack(">hh", self.raw_bytes[hhea_off + 4 : hhea_off + 8])
        self.ascent = self._to_1000(asc)
        self.descent = self._to_1000(desc)
        self.num_h_metrics = struct.unpack(">H", self.raw_bytes[hhea_off + 34 : hhea_off + 36])[0]

        # maxp table: numGlyphs
        maxp_off, _ = self.tables["maxp"]
        self.num_glyphs = struct.unpack(">H", self.raw_bytes[maxp_off + 4 : maxp_off + 6])[0]

        # hmtx table: glyph advance widths
        hmtx_off, _ = self.tables["hmtx"]
        self.advance_widths: List[int] = []
        last_w = 500
        for gid in range(self.num_glyphs):
            if gid < self.num_h_metrics:
                pos = hmtx_off + gid * 4
                adv = struct.unpack(">H", self.raw_bytes[pos : pos + 2])[0]
                last_w = self._to_1000(adv)
            self.advance_widths.append(last_w)

        # cmap table: codepoint -> GID
        self.cmap: Dict[int, int] = self._parse_cmap()
        self.used_gid_to_unicode: Dict[int, int] = {}

    def _to_1000(self, value: int) -> int:
        return int(round(value * 1000.0 / max(1, self.units_per_em)))

    @staticmethod
    def _parse_table_directory(data: bytes) -> Dict[str, Tuple[int, int]]:
        num_tables = struct.unpack(">H", data[4:6])[0]
        tables: Dict[str, Tuple[int, int]] = {}
        for i in range(num_tables):
            off = 12 + i * 16
            tag = data[off : off + 4].decode("ascii", errors="ignore")
            toff, tlen = struct.unpack(">II", data[off + 8 : off + 16])
            tables[tag] = (toff, tlen)
        return tables

    def _parse_cmap(self) -> Dict[int, int]:
        cmap_off, _ = self.tables["cmap"]
        _, num_sub = struct.unpack(">HH", self.raw_bytes[cmap_off : cmap_off + 4])
        mapping: Dict[int, int] = {}
        for i in range(num_sub):
            pid, _eid, sub_off = struct.unpack(">HHI", self.raw_bytes[cmap_off + 4 + i * 8 : cmap_off + 12 + i * 8])
            st = cmap_off + sub_off
            fmt = struct.unpack(">H", self.raw_bytes[st : st + 2])[0]
            if fmt == 4 and pid in (0, 3):
                seg_count = struct.unpack(">H", self.raw_bytes[st + 6 : st + 8])[0] // 2
                end_codes = struct.unpack(f">{seg_count}H", self.raw_bytes[st + 14 : st + 14 + seg_count * 2])
                start_off = st + 16 + seg_count * 2
                start_codes = struct.unpack(f">{seg_count}H", self.raw_bytes[start_off : start_off + seg_count * 2])
                delta_off = start_off + seg_count * 2
                id_deltas = struct.unpack(f">{seg_count}h", self.raw_bytes[delta_off : delta_off + seg_count * 2])
                range_off = delta_off + seg_count * 2
                id_ranges = struct.unpack(f">{seg_count}H", self.raw_bytes[range_off : range_off + seg_count * 2])
                for s in range(seg_count):
                    sc, ec, delta, ro = start_codes[s], end_codes[s], id_deltas[s], id_ranges[s]
                    if sc == 0xFFFF:
                        break
                    for cp in range(sc, ec + 1):
                        if ro == 0:
                            gid = (cp + delta) & 0xFFFF
                        else:
                            idx_off = range_off + s * 2 + ro + (cp - sc) * 2
                            gid = struct.unpack(">H", self.raw_bytes[idx_off : idx_off + 2])[0]
                            if gid != 0:
                                gid = (gid + delta) & 0xFFFF
                        if gid != 0 and cp not in mapping:
                            mapping[cp] = gid
            elif fmt == 12 and pid in (0, 3):
                n_groups = struct.unpack(">I", self.raw_bytes[st + 12 : st + 16])[0]
                for g in range(n_groups):
                    g_off = st + 16 + g * 12
                    start_ch, end_ch, start_gid = struct.unpack(">III", self.raw_bytes[g_off : g_off + 12])
                    for cp in range(start_ch, min(end_ch + 1, 0x10FFFF)):
                        gid = start_gid + (cp - start_ch)
                        if gid < self.num_glyphs and cp not in mapping:
                            mapping[cp] = gid
        return mapping

    def encode_string(self, text: str) -> Tuple[str, float]:
        """Encode Unicode string into hex-encoded 16-bit GIDs and return width in em-thousands."""
        hex_parts: List[str] = []
        total_w = 0
        space_gid = self.cmap.get(0x20, 0)
        for ch in text:
            cp = ord(ch)
            gid = self.cmap.get(cp, space_gid)
            if gid < self.num_glyphs:
                self.used_gid_to_unicode[gid] = cp
                total_w += self.advance_widths[gid]
            hex_parts.append(f"{gid:04X}")
        return "<" + "".join(hex_parts) + ">", float(total_w)

    def build_w_array(self) -> str:
        """Build compact PDF /W width array covering used glyphs."""
        gids = sorted(set(self.used_gid_to_unicode.keys()) | {0, self.cmap.get(0x20, 0)})
        if not gids:
            return "[0 [500]]"
        parts: List[str] = []
        i = 0
        while i < len(gids):
            start = gids[i]
            widths = [self.advance_widths[start]]
            j = i + 1
            while j < len(gids) and gids[j] == gids[j - 1] + 1:
                widths.append(self.advance_widths[gids[j]])
                j += 1
            parts.append(f"{start} [" + " ".join(str(w) for w in widths) + "]")
            i = j
        return "[" + " ".join(parts) + "]"

    def build_tounicode_cmap(self) -> bytes:
        entries = sorted(self.used_gid_to_unicode.items())
        lines = [
            "/CIDInit /ProcSet findresource begin",
            "12 dict begin",
            "begincmap",
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
            "/CMapName /Adobe-Identity-UCS def",
            "/CMapType 2 def",
            "1 begincodespacerange",
            "<0000> <FFFF>",
            "endcodespacerange",
        ]
        # PDF spec limits beginbfchar chunks to 100 entries.
        for idx in range(0, len(entries), 100):
            chunk = entries[idx : idx + 100]
            lines.append(f"{len(chunk)} beginbfchar")
            for gid, cp in chunk:
                lines.append(f"<{gid:04X}> <{cp:04X}>")
            lines.append("endbfchar")
        lines.extend(["endcmap", "CMapName currentdict /CMap defineresource pop", "end", "end"])
        return ("\n".join(lines) + "\n").encode("ascii")


# ---------------------------------------------------------------------------
# Pure-Python PDF 1.4 Writer
# ---------------------------------------------------------------------------

class VectorPDFWriter:
    """Builds a print-ready PDF 1.4 with embedded TrueType vector text & lossless image XObjects."""

    def __init__(self):
        self._objects: List[bytes] = []
        self._fonts: Dict[str, Dict[str, Any]] = {}
        self._images: Dict[str, Dict[str, Any]] = {}
        self._page_refs: List[int] = []

    def _add_obj(self, body: bytes) -> int:
        self._objects.append(body)
        return len(self._objects)

    def _reserve_obj(self) -> int:
        self._objects.append(b"")
        return len(self._objects)

    def _set_obj(self, obj_id: int, body: bytes) -> None:
        self._objects[obj_id - 1] = body

    def register_font(self, font_path: Path) -> Tuple[str, TrueTypeFontData]:
        key = str(font_path.resolve())
        if key not in self._fonts:
            alias = f"F{len(self._fonts) + 1}"
            ttf = TrueTypeFontData(font_path)
            type0_id = self._reserve_obj()
            self._fonts[key] = {"alias": alias, "ttf": ttf, "type0_id": type0_id}
        entry = self._fonts[key]
        return entry["alias"], entry["ttf"]

    def register_image(self, image_path: str) -> Tuple[str, int]:
        key = str(Path(image_path).resolve())
        if key not in self._images:
            alias = f"Im{len(self._images) + 1}"
            with Image.open(key) as im:
                rgb = im.convert("RGB")
                w, h = rgb.size
                # Check if image is pure grayscale (coloring book line art) -> smaller, crisp DeviceGray!
                raw_rgb = rgb.tobytes()
                is_gray = im.mode == "L" or all(
                    raw_rgb[i] == raw_rgb[i + 1] == raw_rgb[i + 2]
                    for i in range(0, min(len(raw_rgb), 12000), 30)
                )
                if is_gray:
                    gray_im = rgb.convert("L")
                    compressed = zlib.compress(gray_im.tobytes(), level=6)
                    cs = "/DeviceGray"
                else:
                    compressed = zlib.compress(raw_rgb, level=6)
                    cs = "/DeviceRGB"
            header = (
                f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} "
                f"/ColorSpace {cs} /BitsPerComponent 8 /Filter /FlateDecode /Length {len(compressed)} >>\n"
                "stream\n"
            ).encode("ascii")
            obj_id = self._add_obj(header + compressed + b"\nendstream")
            self._images[key] = {"alias": alias, "obj_id": obj_id}
        entry = self._images[key]
        return entry["alias"], entry["obj_id"]

    @staticmethod
    def _hex_to_pdf_rgb(hex_color: str) -> str:
        s = (hex_color or "#000000").lstrip("#")
        if len(s) != 6:
            return "0 0 0"
        r = int(s[0:2], 16) / 255.0
        g = int(s[2:4], 16) / 255.0
        b = int(s[4:6], 16) / 255.0
        return f"{r:.3f} {g:.3f} {b:.3f}"

    @staticmethod
    def _rounded_rect_ops(x: float, y_bot: float, w: float, h: float, r: float) -> str:
        r = max(0.0, min(r, w / 2.0, h / 2.0))
        k = r * 0.55228475
        x0, y0, x1, y1 = x, y_bot, x + w, y_bot + h
        return (
            f"{x0 + r:.2f} {y0:.2f} m "
            f"{x1 - r:.2f} {y0:.2f} l "
            f"{x1 - r + k:.2f} {y0:.2f} {x1:.2f} {y0 + r - k:.2f} {x1:.2f} {y0 + r:.2f} c "
            f"{x1:.2f} {y1 - r:.2f} l "
            f"{x1:.2f} {y1 - r + k:.2f} {x1 - r + k:.2f} {y1:.2f} {x1 - r:.2f} {y1:.2f} c "
            f"{x0 + r:.2f} {y1:.2f} l "
            f"{x0 + r - k:.2f} {y1:.2f} {x0:.2f} {y1 - r + k:.2f} {x0:.2f} {y1 - r:.2f} c "
            f"{x0:.2f} {y0 + r:.2f} l "
            f"{x0:.2f} {y0 + r - k:.2f} {x0 + r - k:.2f} {y0:.2f} {x0 + r:.2f} {y0:.2f} c S"
        )

    def add_assembled_page(self, page: AssembledPageSpec, pages_root_id: int) -> None:
        w, h = page.width_pt, page.height_pt
        ops: List[str] = []
        used_fonts: Dict[str, int] = {}
        used_images: Dict[str, int] = {}

        # Optional non-white page background
        if (page.background or "#FFFFFF").upper() != "#FFFFFF":
            ops.append(f"q {self._hex_to_pdf_rgb(page.background)} rg 0 0 {w:.2f} {h:.2f} re f Q")

        # 1. Vector borders & frames
        for shape in page.shapes:
            y_bot = h - (shape.y_pt + shape.h_pt)
            col = self._hex_to_pdf_rgb(shape.stroke_color)
            ops.append(f"q {col} RG {shape.stroke_width_pt:.2f} w")
            if shape.kind == "rect":
                ops.append(f"{shape.x_pt:.2f} {y_bot:.2f} {shape.w_pt:.2f} {shape.h_pt:.2f} re S")
            elif shape.kind == "rounded_rect":
                ops.append(self._rounded_rect_ops(shape.x_pt, y_bot, shape.w_pt, shape.h_pt, shape.radius_pt))
            elif shape.kind == "double_rect":
                ops.append(self._rounded_rect_ops(shape.x_pt, y_bot, shape.w_pt, shape.h_pt, shape.radius_pt))
                ins = 4.5
                ops.append(f"{max(0.6, shape.stroke_width_pt * 0.7):.2f} w")
                ops.append(self._rounded_rect_ops(shape.x_pt + ins, y_bot + ins, shape.w_pt - ins * 2, shape.h_pt - ins * 2, max(2.0, shape.radius_pt - ins)))
            elif shape.kind == "line":
                y_pdf = h - shape.y_pt
                ops.append(f"{shape.x_pt:.2f} {y_pdf:.2f} m {shape.x_pt + shape.w_pt:.2f} {h - (shape.y_pt + shape.h_pt):.2f} l S")
            elif shape.kind == "star":
                cx = shape.x_pt + shape.w_pt / 2.0
                cy = y_bot + shape.h_pt / 2.0
                ro = min(shape.w_pt, shape.h_pt) / 2.0
                ri = ro * 0.45
                pts = [
                    (cx + (ro if i % 2 == 0 else ri) * math.cos(math.pi / 2 + i * math.pi / 5),
                     cy + (ro if i % 2 == 0 else ri) * math.sin(math.pi / 2 + i * math.pi / 5))
                    for i in range(10)
                ]
                ops.append("1 1 1 rg " + f"{pts[0][0]:.2f} {pts[0][1]:.2f} m " + " ".join(f"{px:.2f} {py:.2f} l" for px, py in pts[1:]) + " h B")
            ops.append("Q")

        # 2. High-res printable artwork XObjects (cleanly separated from vector text!)
        for ibox in page.image_boxes:
            if not Path(ibox.image_path).is_file():
                continue
            alias, obj_id = self.register_image(ibox.image_path)
            used_images[alias] = obj_id
            y_bot = h - (ibox.y_pt + ibox.h_pt)
            ops.append(f"q {ibox.w_pt:.2f} 0 0 {ibox.h_pt:.2f} {ibox.x_pt:.2f} {y_bot:.2f} cm /{alias} Do Q")
            if ibox.frame_border:
                ops.append("q 0 0 0 RG 1.1 w " + self._rounded_rect_ops(ibox.x_pt, y_bot, ibox.w_pt, ibox.h_pt, 6.0) + " Q")

        # 3. Crisp native vector text (NEVER rasterized!)
        for tbox in page.text_boxes:
            font_path = resolve_pdf_ttf_font(page.font_family, bold=tbox.bold)
            alias, ttf = self.register_font(font_path)
            used_fonts[alias] = self._fonts[str(font_path.resolve())]["type0_id"]
            fitted_pt, lines = wrap_text_for_box_pt(
                tbox.text, tbox.w_pt, tbox.h_pt, font_path, tbox.font_size_pt, tbox.rtl, tbox.line_spacing_ratio
            )
            line_h = fitted_pt * tbox.line_spacing_ratio
            total_h = len(lines) * line_h
            if tbox.valign == "center":
                start_y_top = tbox.y_pt + max(0.0, (tbox.h_pt - total_h) / 2.0)
            elif tbox.valign == "bottom":
                start_y_top = tbox.y_pt + max(0.0, tbox.h_pt - total_h)
            else:
                start_y_top = tbox.y_pt
            col = self._hex_to_pdf_rgb(tbox.color)
            ascent_pt = fitted_pt * (ttf.ascent / 1000.0)
            for idx, line in enumerate(lines):
                if not line.strip():
                    continue
                shaped = shape_text(line, rtl=tbox.rtl) if (tbox.rtl or has_arabic(line)) else line
                hex_gids, width_1000 = ttf.encode_string(shaped)
                line_w_pt = width_1000 * fitted_pt / 1000.0
                if tbox.align == "right":
                    tx = tbox.x_pt + tbox.w_pt - line_w_pt
                elif tbox.align == "center":
                    tx = tbox.x_pt + (tbox.w_pt - line_w_pt) / 2.0
                else:
                    tx = tbox.x_pt
                baseline_top = start_y_top + idx * line_h + ascent_pt
                ty_pdf = h - baseline_top
                ops.append(f"BT {col} rg /{alias} {fitted_pt:.2f} Tf 1 0 0 1 {tx:.2f} {ty_pdf:.2f} Tm {hex_gids} Tj ET")

        # 4. Page number footer (vector text)
        if page.display_page_number is not None:
            num_font_path = resolve_pdf_ttf_font(page.font_family, bold=True)
            alias, ttf = self.register_font(num_font_path)
            used_fonts[alias] = self._fonts[str(num_font_path.resolve())]["type0_id"]
            num_str = str(page.display_page_number)
            hex_gids, width_1000 = ttf.encode_string(num_str)
            num_pt = 11.0
            nw = width_1000 * num_pt / 1000.0
            tx = (w - nw) / 2.0
            ops.append(f"BT 0.16 0.16 0.16 rg /{alias} {num_pt:.2f} Tf 1 0 0 1 {tx:.2f} 11.00 Tm {hex_gids} Tj ET")

        stream_bytes = zlib.compress(("\n".join(ops) + "\n").encode("ascii"), level=6)
        content_id = self._add_obj(
            f"<< /Filter /FlateDecode /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        font_res = " ".join(f"/{a} {oid} 0 R" for a, oid in sorted(used_fonts.items()))
        xobj_res = " ".join(f"/{a} {oid} 0 R" for a, oid in sorted(used_images.items()))
        res_parts = []
        if font_res:
            res_parts.append(f"/Font << {font_res} >>")
        if xobj_res:
            res_parts.append(f"/XObject << {xobj_res} >>")
        page_dict = (
            f"<< /Type /Page /Parent {pages_root_id} 0 R "
            f"/MediaBox [0 0 {w:.2f} {h:.2f}] "
            f"/Resources << {' '.join(res_parts)} >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        page_id = self._add_obj(page_dict)
        self._page_refs.append(page_id)

    def _finalize_fonts(self) -> None:
        for entry in self._fonts.values():
            ttf: TrueTypeFontData = entry["ttf"]
            type0_id: int = entry["type0_id"]
            # 1. Embedded TTF stream
            comp_font = zlib.compress(ttf.raw_bytes, level=6)
            fontfile_id = self._add_obj(
                f"<< /Length {len(comp_font)} /Length1 {len(ttf.raw_bytes)} /Filter /FlateDecode >>\nstream\n".encode("ascii")
                + comp_font
                + b"\nendstream"
            )
            # 2. FontDescriptor
            bx0, by0, bx1, by1 = ttf.bbox
            desc_id = self._add_obj(
                (
                    f"<< /Type /FontDescriptor /FontName /{ttf.ps_name} /Flags 32 "
                    f"/FontBBox [{bx0} {by0} {bx1} {by1}] /ItalicAngle 0 "
                    f"/Ascent {ttf.ascent} /Descent {ttf.descent} /CapHeight {ttf.ascent} "
                    f"/StemV 80 /FontFile2 {fontfile_id} 0 R >>"
                ).encode("ascii")
            )
            # 3. ToUnicode CMap
            tounicode_raw = ttf.build_tounicode_cmap()
            tounicode_comp = zlib.compress(tounicode_raw, level=6)
            tounicode_id = self._add_obj(
                f"<< /Filter /FlateDecode /Length {len(tounicode_comp)} >>\nstream\n".encode("ascii")
                + tounicode_comp
                + b"\nendstream"
            )
            # 4. CIDFontType2
            w_arr = ttf.build_w_array()
            cid_id = self._add_obj(
                (
                    f"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /{ttf.ps_name} "
                    f"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
                    f"/FontDescriptor {desc_id} 0 R /CIDToGIDMap /Identity /DW 500 /W {w_arr} >>"
                ).encode("ascii")
            )
            # 5. Type0 Composite Font
            self._set_obj(
                type0_id,
                (
                    f"<< /Type /Font /Subtype /Type0 /BaseFont /{ttf.ps_name} "
                    f"/Encoding /Identity-H /DescendantFonts [{cid_id} 0 R] "
                    f"/ToUnicode {tounicode_id} 0 R >>"
                ).encode("ascii"),
            )

    def write(self, pages: Sequence[AssembledPageSpec], output_path: str | Path, title: str = "Coloring Storybook") -> Path:
        if not pages:
            raise ValidationError("Cannot export PDF with zero pages")
        catalog_id = self._reserve_obj()
        pages_root_id = self._reserve_obj()

        for page in pages:
            self.add_assembled_page(page, pages_root_id)

        self._finalize_fonts()

        kids = " ".join(f"{pid} 0 R" for pid in self._page_refs)
        self._set_obj(pages_root_id, f"<< /Type /Pages /Kids [{kids}] /Count {len(self._page_refs)} >>".encode("ascii"))
        self._set_obj(catalog_id, f"<< /Type /Catalog /Pages {pages_root_id} 0 R >>".encode("ascii"))

        safe_title = title.encode("utf-16-be").hex().upper()
        info_id = self._add_obj(
            f"<< /Title <FEFF{safe_title}> /Producer (allSkill Children's Coloring Storybook Studio) >>".encode("ascii")
        )

        # Assemble final PDF binary with exact xref byte offsets
        chunks: List[bytes] = [b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"]
        offsets: List[int] = [0]
        cur_offset = len(chunks[0])
        for idx, body in enumerate(self._objects, start=1):
            offsets.append(cur_offset)
            entry = f"{idx} 0 obj\n".encode("ascii") + body + b"\nendobj\n"
            chunks.append(entry)
            cur_offset += len(entry)

        xref_offset = cur_offset
        xref_lines = [f"xref\n0 {len(self._objects) + 1}\n0000000000 65535 f \n".encode("ascii")]
        for off in offsets[1:]:
            xref_lines.append(f"{off:010d} 00000 n \n".encode("ascii"))
        chunks.extend(xref_lines)
        trailer = (
            f"trailer\n<< /Size {len(self._objects) + 1} /Root {catalog_id} 0 R /Info {info_id} 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
        chunks.append(trailer)

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"".join(chunks))
        return out


# ---------------------------------------------------------------------------
# High-level Multi-Format Export Engine
# ---------------------------------------------------------------------------

def export_story_documents(project: BookProject, out_dir: Path) -> Tuple[Path, Path]:
    """Export clean plain-text (.txt) and Markdown (.md) story scripts."""
    if project.story is None:
        raise ValidationError("Cannot export story text before story is generated")
    out_dir.mkdir(parents=True, exist_ok=True)
    txt_path = out_dir / f"{project.slug}-story.txt"
    md_path = out_dir / f"{project.slug}-story.md"

    txt_lines = [
        project.story.title,
        project.story.subtitle,
        "=" * 60,
        "",
        project.story.introduction_text,
        "",
    ]
    md_lines = [
        f"# {project.story.title}",
        f"*{project.story.subtitle}*",
        "",
        project.story.introduction_text,
        "",
        "## Characters",
    ]
    for char in project.characters.values():
        md_lines.append(f"- **{char.name}** (`{char.species}`): {char.description or char.personality}")
    md_lines.append("")

    for page in project.story.pages:
        txt_lines.extend([f"--- Page {page.page_number}: {page.heading} ---", page.text, ""])
        md_lines.extend([f"## Page {page.page_number}: {page.heading}", "", page.text, ""])

    txt_lines.extend([
        "=" * 60,
        project.story.closing_text,
        "",
        f"Moral: {project.story.moral_takeaway}",
        f"Educational Message: {project.story.educational_takeaway}",
    ])
    md_lines.extend([
        "---",
        "",
        project.story.closing_text,
        "",
        f"> **Moral:** {project.story.moral_takeaway}",
        f"> **Educational Message:** {project.story.educational_takeaway}",
    ])

    txt_path.write_text("\n".join(txt_lines) + "\n", encoding="utf-8")
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return txt_path, md_path


def export_book_bundle(
    project: BookProject,
    assembled_pages: Sequence[AssembledPageSpec],
    export_dir: str | Path,
) -> Dict[str, Any]:
    """Export all 5 deliverables: print-ready PDF, PNG pages, high-res ZIP, project JSON, story docs."""
    out_dir = Path(export_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    png_dir = out_dir / "pages"
    png_dir.mkdir(parents=True, exist_ok=True)

    # 1. Print-ready vector-text PDF
    pdf_path = out_dir / f"{project.slug}.pdf"
    VectorPDFWriter().write(assembled_pages, pdf_path, title=project.story.title if project.story else project.slug)

    # 2. Individual high-res PNG pages (copied/ensured inside export_dir/pages)
    png_files: List[str] = []
    for page in assembled_pages:
        if page.rendered_png_path and Path(page.rendered_png_path).is_file():
            dst = png_dir / f"page-{page.book_page_index:03d}-{page.page_kind}.png"
            if Path(page.rendered_png_path).resolve() != dst.resolve():
                dst.write_bytes(Path(page.rendered_png_path).read_bytes())
            png_files.append(str(dst))

    # 3. Story text & markdown documents
    txt_path, md_path = export_story_documents(project, out_dir)

    # 4. Editable sanitized project JSON
    proj_json_path = out_dir / f"{project.slug}-project.json"
    write_json_atomic(str(proj_json_path), project.to_dict())

    # 5. High-resolution ZIP archive containing everything for print/distribution
    zip_path = out_dir / f"{project.slug}-print-pack.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.write(pdf_path, arcname=pdf_path.name)
        zf.write(txt_path, arcname=txt_path.name)
        zf.write(md_path, arcname=md_path.name)
        zf.write(proj_json_path, arcname=proj_json_path.name)
        for p_str in png_files:
            p = Path(p_str)
            zf.write(p, arcname=f"pages/{p.name}")

    # 6. Optional showcase thumbnail + post.txt for Studio UI discovery
    if png_files:
        cover_dst = out_dir / "thumbnail.png"
        with Image.open(png_files[0]) as cov:
            cov.thumbnail((900, 1200), Image.LANCZOS)
            cov.save(str(cover_dst), format="PNG")
    lang = project.story_config.language
    post_text = (
        f"كتاب قصة وتلوين للأطفال: {project.story.title}\n"
        f"{project.story.subtitle}\n"
        f"يضم {len(assembled_pages)} صفحة جاهزة للطباعة بصيغة PDF عالية الدقة!"
        if lang == "ar" and project.story
        else f"Children's Coloring Storybook: {project.story.title if project.story else project.slug}\n"
        f"{len(assembled_pages)} print-ready pages exported as crisp PDF & 300-DPI PNGs!"
    )
    (out_dir / "post.txt").write_text(post_text + "\n", encoding="utf-8")

    return {
        "pdf": str(pdf_path),
        "zip": str(zip_path),
        "project_json": str(proj_json_path),
        "story_txt": str(txt_path),
        "story_md": str(md_path),
        "png_pages": png_files,
        "page_count": len(assembled_pages),
        "export_dir": str(out_dir),
    }
