"""The delivery note PDF: the client's own template page, with the note's
details printed into its boxes.

The template (logo, labels, table lines) is the client's file and is not in
the repository; its path comes from the settings. This module only draws the
filled-in text, on a transparent page of the same size, and lays that page
on top of the template's page.

WeasyPrint draws the text because it shapes Arabic properly (joined letters,
right to left). The fonts are bundled, so every server prints the same.
"""

import io
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from html import escape
from pathlib import Path

from fontTools.ttLib import TTFont
from pypdf import PdfReader, PdfWriter
from weasyprint import HTML
from weasyprint.text.fonts import FontConfiguration

from app.models import MAX_LINES, DeliveryNote, DeliveryNoteStatus

FONTS = Path(__file__).parent / "fonts"

# US Letter, in points (1/72 inch), the template's page size.
PAGE_WIDTH, PAGE_HEIGHT = 612, 792


class TemplateError(Exception):
    """The template file is missing or isn't the page this layout was measured on."""


@dataclass(frozen=True)
class Box:
    """A box on the page, in points, measured from the top-left corner."""

    left: float
    top: float
    right: float
    bottom: float

    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def height(self) -> float:
        return self.bottom - self.top


# Measured from the template's table lines. If the client changes the
# template's layout, these are what needs updating.
DATE_BOX = Box(44.8, 152.6, 166.3, 190.6)
NUMBER_BOX = Box(267.8, 152.6, 463.3, 190.6)
PO_BOX = Box(44.8, 190.6, 166.3, 226.2)
CLIENT_BOX = Box(267.8, 190.6, 463.3, 226.2)
LOCATION_BOX = Box(44.8, 226.2, 463.3, 260.4)
# Columns of the item table, left to right, and the lines between its 8 rows.
UNIT_COLUMN = (44.8, 112.3)
QTY_COLUMN = (112.3, 166.3)
ITEM_COLUMN = (166.3, 526.3)
SR_NO_COLUMN = (526.3, 580.3)
ROW_LINES = (295.1, 318.5, 345.5, 371.2, 398.2, 423.0, 447.8, 472.7, 497.5)
# Where the "cancelled" stamp goes: over the item table.
TABLE_BOX = Box(44.8, 260.4, 580.3, 497.5)

PADDING = 4  # points between the text and a box's lines
MAX_SIZE, MIN_SIZE = 11, 6.5  # font sizes, in points
LINE_HEIGHT = 1.25  # times the font size

assert len(ROW_LINES) == MAX_LINES + 1


def row_box(row: int, column: tuple[float, float]) -> Box:
    """The cell of the item table in this row (0-based) and column."""
    return Box(column[0], ROW_LINES[row], column[1], ROW_LINES[row + 1])


# --- Fitting text into a box ---


@cache
def _font(name: str) -> TTFont:
    return TTFont(FONTS / name)


def _is_arabic(char: str) -> bool:
    return unicodedata.bidirectional(char) in ("R", "AL", "AN")


def text_width(text: str, size: float) -> float:
    """The width of the text at this font size, in points.

    Adds up each letter's width in the bundled fonts. Arabic letters are
    measured in their stand-alone form, which is about as wide as or wider
    than their joined forms, so the estimate errs on the wide side.
    """
    latin, arabic = _font("NotoSans-Regular.ttf"), _font("NotoSansArabic-Regular.ttf")
    total = 0.0
    for char in text:
        font = arabic if _is_arabic(char) else latin
        glyph = font.getBestCmap().get(ord(char))
        if glyph is None:  # not in the font: assume a wide letter
            total += 0.6
            continue
        total += font["hmtx"][glyph][0] / font["head"].unitsPerEm
    return total * size


def fit_size(text: str, box: Box, max_lines: int = 1) -> float:
    """The largest font size (MIN_SIZE to MAX_SIZE, in half points) at which
    the text fits in the box, on at most max_lines lines.

    Wrapped lines rarely fill the whole width, so with more than one line
    only 85% of each line's width is counted on. Text that doesn't fit even
    at MIN_SIZE is printed at MIN_SIZE and cut off at the box's edge.
    """
    width = box.width - 2 * PADDING
    size = MAX_SIZE
    while size > MIN_SIZE:
        lines = min(max_lines, int((box.height - 2) // (size * LINE_HEIGHT)))
        usable = width if lines == 1 else width * lines * 0.85
        if lines >= 1 and text_width(text, size) <= usable:
            return size
        size -= 0.5
    return MIN_SIZE


def direction(text: str) -> str:
    """Returns "rtl" if the first letter with a direction is Arabic (the usual rule
    for text whose direction isn't given), else "ltr"."""
    for char in text:
        kind = unicodedata.bidirectional(char)
        if kind in ("R", "AL"):
            return "rtl"
        if kind == "L":
            return "ltr"
    return "ltr"


# --- What gets printed ---


def format_quantity(quantity: Decimal) -> str:
    """30.000 → "30", 12.500 → "12.5", 1500 → "1,500"."""
    return f"{quantity.normalize():,f}"


def format_date(note: DeliveryNote) -> str:
    return note.delivery_date.strftime("%d/%m/%Y")


def _field(text: str, box: Box, max_lines: int = 1) -> str:
    size = fit_size(text, box, max_lines)
    return (
        f'<div class="field" style="{_position(box)}; font-size: {size}pt"'
        f' dir="{direction(text)}"><span>{escape(text)}</span></div>'
    )


def _position(box: Box) -> str:
    return f"left: {box.left}pt; top: {box.top}pt; width: {box.width}pt; height: {box.height}pt"


def _item_cell(name_ar: str, name_en: str, box: Box) -> str:
    """Both names: Arabic on the right, English on the left. On one line if
    they fit, else Arabic above English."""
    side_by_side = name_ar + "    " + name_en
    if text_width(side_by_side, MIN_SIZE) <= box.width - 2 * PADDING:
        size = fit_size(side_by_side, box)
        return (
            f'<div class="field item" style="{_position(box)}; font-size: {size}pt">'
            f'<span dir="ltr">{escape(name_en)}</span>'
            f'<span dir="rtl">{escape(name_ar)}</span></div>'
        )
    half = Box(box.left, box.top, box.right, box.top + box.height / 2)
    size = min(fit_size(name_ar, half), fit_size(name_en, half))
    return (
        f'<div class="field item stacked" style="{_position(box)}; font-size: {size}pt">'
        f'<span dir="rtl">{escape(name_ar)}</span>'
        f'<span dir="ltr">{escape(name_en)}</span></div>'
    )


def overlay_html(note: DeliveryNote) -> str:
    """The filled-in text, positioned over the template's boxes."""
    parts = [
        _field(format_date(note), DATE_BOX),
        _field(str(note.number), NUMBER_BOX),
        _field(note.po_number, PO_BOX),
        _field(note.customer_name or note.customer.name, CLIENT_BOX, max_lines=2),
    ]
    if note.delivery_location:
        location = " ".join(note.delivery_location.split())  # newlines as spaces
        parts.append(_field(location, LOCATION_BOX, max_lines=2))
    for row, line in enumerate(note.lines):
        parts += [
            _field(str(line.item.code), row_box(row, SR_NO_COLUMN)),
            _item_cell(line.item.name_ar, line.item.name_en, row_box(row, ITEM_COLUMN)),
            _field(format_quantity(line.quantity), row_box(row, QTY_COLUMN)),
            _field(line.item.unit.code, row_box(row, UNIT_COLUMN)),
        ]
    if note.status == DeliveryNoteStatus.CANCELLED:
        parts.append(
            f'<div class="stamp" style="{_position(TABLE_BOX)}"><span>ملغى · CANCELLED</span></div>'
        )
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><style>{_CSS}</style></head>
<body>{"".join(parts)}</body></html>"""


_CSS = f"""
@font-face {{ font-family: "Print Latin"; src: url("NotoSans-Regular.ttf"); }}
@font-face {{ font-family: "Print Latin"; src: url("NotoSans-Bold.ttf"); font-weight: bold; }}
@font-face {{ font-family: "Print Arabic"; src: url("NotoSansArabic-Regular.ttf"); }}
@font-face {{
  font-family: "Print Arabic"; src: url("NotoSansArabic-Bold.ttf"); font-weight: bold;
}}
@page {{ size: {PAGE_WIDTH}pt {PAGE_HEIGHT}pt; margin: 0; }}
html, body {{ margin: 0; background: transparent; }}
body {{ font-family: "Print Latin", "Print Arabic"; color: #111; }}
.field {{
  position: absolute; box-sizing: border-box; padding: 0 {PADDING}pt;
  display: flex; align-items: center; justify-content: center; overflow: hidden;
  line-height: {LINE_HEIGHT}; text-align: center;
}}
.field > span {{ max-height: 100%; overflow: hidden; overflow-wrap: anywhere; }}
.item {{ justify-content: space-between; gap: 12pt; }}
.item > span {{ white-space: nowrap; text-overflow: ellipsis; }}
.stacked {{ flex-direction: column; align-items: stretch; justify-content: center; gap: 0; }}
.stacked > span[dir="rtl"] {{ text-align: right; }}
.stacked > span[dir="ltr"] {{ text-align: left; }}
.stamp {{
  position: absolute; display: flex; align-items: center; justify-content: center;
  font-size: 36pt; font-weight: bold; color: rgba(200, 30, 30, 0.35);
}}
.stamp > span {{
  transform: rotate(-20deg); border: 4pt solid rgba(200, 30, 30, 0.35);
  padding: 2pt 18pt; border-radius: 8pt;
}}
"""


# --- Putting it on the template ---


def _template_page(template: Path):
    try:
        reader = PdfReader(template)
    except FileNotFoundError as error:
        raise TemplateError(f"No delivery note template at {template}") from error
    page = reader.pages[0]
    size = (round(float(page.mediabox.width)), round(float(page.mediabox.height)))
    if size != (PAGE_WIDTH, PAGE_HEIGHT):
        # The boxes above were measured on a Letter page; on another size
        # everything would land in the wrong place.
        raise TemplateError(f"The template's page is {size[0]}x{size[1]} points, not Letter")
    return page


def render(note: DeliveryNote, template: Path) -> bytes:
    """The printed delivery note, as PDF bytes. The note must be confirmed or cancelled."""
    assert note.number is not None, "drafts have no number and aren't printed"
    overlay_pdf = HTML(string=overlay_html(note), base_url=str(FONTS) + "/").write_pdf(
        font_config=FontConfiguration()
    )
    writer = PdfWriter()
    page = writer.add_page(_template_page(template))
    page.merge_page(PdfReader(io.BytesIO(overlay_pdf)).pages[0])
    writer.add_metadata({"/Title": f"Delivery Note {note.number}"})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
