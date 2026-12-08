"""PDF and Excel export helpers for InventraAI reports (v2.8).

v2.8 layout engine
------------------
* Every table cell is a wrapped Paragraph (long names and long unbroken codes wrap instead of overlapping).
* Column widths always add up to the printable frame width, so tables never run off the page.
* LongTable with repeated header rows; documents flow over as many pages as needed.
* "Page X of Y", document reference and generation time in the footer of every page; running header
  on continuation pages.
* Numbers are right-aligned; totals are kept together with their table end.
* A Unicode TTF font is registered when available so the rupee sign renders; otherwise amounts are
  printed with an "INR" prefix instead of a missing-glyph box.
"""
from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
import os
import pandas as pd

from .tax_rules import rate_summary, split_tax, amount_in_words_inr, gst_mode

BRAND = "#174A73"
GRID = "#CBD5E1"
ZEBRA = "#F3F6FA"
LABEL_BG = "#EEF3F8"
MUTED = "#5B6B7C"


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------
def dataframe_to_excel(df: pd.DataFrame, sheet_name: str = "Report") -> bytes:
    """Create a formatted XLSX workbook in memory."""
    output = BytesIO()
    safe = (sheet_name or "Report")[:31]
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=safe)
        ws = writer.sheets[safe]
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for column_cells in ws.columns:
            values = [len(str(c.value)) for c in column_cells if c.value is not None]
            width = min(max(max(values, default=10) + 2, 12), 42)
            ws.column_dimensions[column_cells[0].column_letter].width = width
        from copy import copy
        from openpyxl.styles import PatternFill
        for cell in ws[1]:
            font = copy(cell.font)
            font.bold = True
            font.color = "FFFFFF"
            cell.font = font
            cell.fill = PatternFill("solid", fgColor="174A73")
    return output.getvalue()


# ---------------------------------------------------------------------------
# Shared PDF helpers
# ---------------------------------------------------------------------------
_FONT_CACHE: tuple[str, str, bool] | None = None

_FONT_CANDIDATES = [
    # (regular, bold) - first pair found is used. InventraAI variables take priority; legacy names remain supported.
    (os.getenv("INVENTRAAI_PDF_FONT", os.getenv("STOCKWISE_PDF_FONT", "")), os.getenv("INVENTRAAI_PDF_FONT_BOLD", os.getenv("STOCKWISE_PDF_FONT_BOLD", ""))),
    ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("/usr/share/fonts/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"),
    ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
]


def _fonts() -> tuple[str, str, bool]:
    """Return (regular, bold, rupee_supported). Falls back to Helvetica if no Unicode TTF is available."""
    global _FONT_CACHE
    if _FONT_CACHE is not None:
        return _FONT_CACHE
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.fonts import addMapping
    for regular, bold in _FONT_CANDIDATES:
        if not regular or not Path(regular).exists():
            continue
        try:
            pdfmetrics.registerFont(TTFont("SW-Regular", regular))
            pdfmetrics.registerFont(TTFont("SW-Bold", bold if bold and Path(bold).exists() else regular))
            addMapping("SW-Regular", 0, 0, "SW-Regular"); addMapping("SW-Regular", 1, 0, "SW-Bold")
            addMapping("SW-Regular", 0, 1, "SW-Regular"); addMapping("SW-Regular", 1, 1, "SW-Bold")
            face = pdfmetrics.getFont("SW-Regular").face
            has_rupee = 0x20B9 in getattr(face, "charToGlyph", {})
            _FONT_CACHE = ("SW-Regular", "SW-Bold", bool(has_rupee))
            return _FONT_CACHE
        except Exception:
            continue
    _FONT_CACHE = ("Helvetica", "Helvetica-Bold", False)
    return _FONT_CACHE


def _num(value, default: float = 0.0) -> float:
    try:
        if value is None or pd.isna(value):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _money(value) -> str:
    symbol = "₹" if _fonts()[2] else "INR "
    return f"{symbol}{_num(value):,.2f}"


def _qty(value) -> str:
    v = _num(value)
    return f"{v:,.0f}" if abs(v - round(v)) < 1e-9 else f"{v:,.2f}"


def _txt(value) -> str:
    """Escape for Paragraph markup; blanks/NaN become empty strings; newlines become line breaks."""
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return escape(str(value)).replace("\n", "<br/>")


def _styles(base_size: float = 8.5):
    from reportlab.lib.enums import TA_LEFT, TA_RIGHT, TA_CENTER
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib import colors
    regular, bold, _ = _fonts()
    ss = getSampleStyleSheet()
    lead = base_size * 1.25
    common = dict(fontName=regular, fontSize=base_size, leading=lead, spaceAfter=0, spaceBefore=0,
                  splitLongWords=1, wordWrap=None)
    return {
        "cell": ParagraphStyle("SWCell", parent=ss["BodyText"], alignment=TA_LEFT, **common),
        "cell_r": ParagraphStyle("SWCellR", parent=ss["BodyText"], alignment=TA_RIGHT, **common),
        "cell_c": ParagraphStyle("SWCellC", parent=ss["BodyText"], alignment=TA_CENTER, **common),
        "small": ParagraphStyle("SWSmall", parent=ss["BodyText"], fontName=regular, fontSize=base_size - 1.3,
                                leading=(base_size - 1.3) * 1.25, textColor=colors.HexColor(MUTED), splitLongWords=1),
        "head": ParagraphStyle("SWHead", parent=ss["BodyText"], fontName=bold, fontSize=base_size,
                               leading=lead, textColor=colors.white, splitLongWords=1),
        "head_r": ParagraphStyle("SWHeadR", parent=ss["BodyText"], fontName=bold, fontSize=base_size,
                                 leading=lead, textColor=colors.white, alignment=TA_RIGHT, splitLongWords=1),
        "label": ParagraphStyle("SWLabel", parent=ss["BodyText"], fontName=bold, fontSize=base_size,
                                leading=lead, splitLongWords=1),
        "title": ParagraphStyle("SWTitle", parent=ss["Title"], fontName=bold, fontSize=17, leading=21,
                                alignment=TA_LEFT, textColor=colors.HexColor(BRAND), spaceAfter=2),
        "subtitle": ParagraphStyle("SWSub", parent=ss["Normal"], fontName=regular, fontSize=9, leading=12,
                                   textColor=colors.HexColor(MUTED)),
        "h2": ParagraphStyle("SWH2", parent=ss["Heading2"], fontName=bold, fontSize=11, leading=14,
                             textColor=colors.HexColor(BRAND), spaceBefore=6, spaceAfter=4),
        "box_title": ParagraphStyle("SWBoxTitle", parent=ss["BodyText"], fontName=bold, fontSize=8,
                                    leading=10, textColor=colors.HexColor(BRAND)),
        "note": ParagraphStyle("SWNote", parent=ss["Italic"], fontName=regular, fontSize=7.5, leading=9.5,
                               textColor=colors.HexColor(MUTED)),
        "total_label": ParagraphStyle("SWTotL", parent=ss["BodyText"], fontName=bold, fontSize=9.5, leading=12,
                                      alignment=TA_RIGHT),
        "total_value": ParagraphStyle("SWTotV", parent=ss["BodyText"], fontName=bold, fontSize=9.5, leading=12,
                                      alignment=TA_RIGHT),
    }


def _numbered_canvas_class(doc_label: str, reference: str):
    """Canvas that knows the total page count so the footer can print 'Page X of Y'."""
    from reportlab.pdfgen import canvas
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    regular, bold, _ = _fonts()
    generated = datetime.now().strftime("%d %b %Y %H:%M")

    class NumberedCanvas(canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._saved_pages = []

        def showPage(self):
            self._saved_pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._saved_pages)
            for state in self._saved_pages:
                self.__dict__.update(state)
                self._decorate(total)
                super().showPage()
            super().save()

        def _decorate(self, total: int):
            w, h = self._pagesize
            page = self._pageNumber
            self.saveState()
            self.setStrokeColor(colors.HexColor(GRID)); self.setLineWidth(0.5)
            self.line(12 * mm, 11 * mm, w - 12 * mm, 11 * mm)
            self.setFont(regular, 7); self.setFillColor(colors.HexColor(MUTED))
            self.drawString(12 * mm, 7.5 * mm, f"InventraAI · {doc_label} {reference}".strip())
            self.drawCentredString(w / 2, 7.5 * mm, f"Generated {generated}")
            self.drawRightString(w - 12 * mm, 7.5 * mm, f"Page {page} of {total}")
            if page > 1:  # running header on continuation pages
                self.setFont(bold, 8); self.setFillColor(colors.HexColor(BRAND))
                self.drawString(12 * mm, h - 8 * mm, f"{doc_label} {reference} (continued)".strip())
                self.line(12 * mm, h - 9.5 * mm, w - 12 * mm, h - 9.5 * mm)
            self.restoreState()

    return NumberedCanvas


def _items_table_style(n_rows: int, right_cols: list[int]):
    from reportlab.lib import colors
    from reportlab.platypus import TableStyle
    cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(BRAND)),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor(GRID)),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(ZEBRA)]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for c in right_cols:
        cmds.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
    return TableStyle(cmds)


def _items_table(headers: list[str], rows: list[list], widths_mm: list[float], right_cols: list[int], st):
    """Build a wrapped, repeating-header LongTable. `rows` contain strings or ready-made flowables."""
    from reportlab.lib.units import mm
    from reportlab.platypus import LongTable, Paragraph
    head = [Paragraph(_txt(h), st["head_r"] if i in right_cols else st["head"]) for i, h in enumerate(headers)]
    body = []
    for row in rows:
        cells = []
        for i, v in enumerate(row):
            if hasattr(v, "wrap"):
                cells.append(v)
            else:
                cells.append(Paragraph(str(v), st["cell_r"] if i in right_cols else st["cell"]))
        body.append(cells)
    table = LongTable([head] + body, colWidths=[w * mm for w in widths_mm], repeatRows=1, hAlign="LEFT",
                      splitByRow=1)
    table.setStyle(_items_table_style(len(body), right_cols))
    return table


def _kv_grid(pairs: list[tuple[str, object]], st, total_width_mm: float, columns: int = 2):
    """Label/value grid (e.g. 2 pairs per row) with wrapped values."""
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import Table, TableStyle, Paragraph
    label_w = 38.0
    value_w = total_width_mm / columns - label_w
    data, row = [], []
    for k, v in pairs:
        row.extend([Paragraph(_txt(k), st["label"]), Paragraph(_txt(v) or "—", st["cell"])])
        if len(row) == columns * 2:
            data.append(row); row = []
    if row:
        row.extend([Paragraph("", st["cell"])] * (columns * 2 - len(row)))
        data.append(row)
    t = Table(data, colWidths=[label_w * mm, value_w * mm] * columns, hAlign="LEFT")
    cmds = [("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor(GRID)), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    for c in range(0, columns * 2, 2):
        cmds.append(("BACKGROUND", (c, 0), (c, -1), colors.HexColor(LABEL_BG)))
    t.setStyle(TableStyle(cmds))
    return t


def _party_boxes(left_title: str, left_lines: list[str], right_title: str, right_lines: list[str], st, width_mm: float):
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import Table, TableStyle, Paragraph

    def block(title, lines):
        out = [Paragraph(_txt(title).upper(), st["box_title"])]
        clean = [l for l in lines if l and str(l).strip(" ,·—")]
        if not clean:
            clean = ["Not recorded"]
        first, *rest = clean
        out.append(Paragraph(f"<b>{_txt(first)}</b>", st["cell"]))
        out.extend(Paragraph(_txt(l), st["cell"]) for l in rest)
        return out

    gap = 4.0
    half = (width_mm - gap) / 2
    t = Table([[block(left_title, left_lines), "", block(right_title, right_lines)]],
              colWidths=[half * mm, gap * mm, half * mm], hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BOX", (0, 0), (0, 0), 0.6, colors.HexColor(GRID)), ("BOX", (2, 0), (2, 0), 0.6, colors.HexColor(GRID)),
        ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#FAFCFE")), ("BACKGROUND", (2, 0), (2, 0), colors.HexColor("#FAFCFE")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def _totals_block(pairs: list[tuple[str, str]], st, width_mm: float, emphasise_last: bool = True):
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import Table, TableStyle, Paragraph
    label_w, value_w = 58.0, 35.0
    data = [["", Paragraph(_txt(k), st["total_label"] if (emphasise_last and i == len(pairs) - 1) else st["cell_r"]),
             Paragraph(_txt(v), st["total_value"] if (emphasise_last and i == len(pairs) - 1) else st["cell_r"])]
            for i, (k, v) in enumerate(pairs)]
    t = Table(data, colWidths=[(width_mm - label_w - value_w) * mm, label_w * mm, value_w * mm], hAlign="LEFT")
    cmds = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if emphasise_last:
        cmds += [("LINEABOVE", (1, -1), (-1, -1), 0.8, colors.HexColor(BRAND)),
                 ("BACKGROUND", (1, -1), (-1, -1), colors.HexColor(LABEL_BG))]
    t.setStyle(TableStyle(cmds))
    return t


def _desc_cell(name, sub_parts: list[str], st):
    """Product name (bold, wrapped) with a muted second line of identifiers."""
    from reportlab.platypus import Paragraph
    sub = " · ".join(_txt(p) for p in sub_parts if _txt(p))
    html = f"<b>{_txt(name) or '—'}</b>"
    if sub:
        html += f"<br/><font size='{st['small'].fontSize}' color='{MUTED}'>{sub}</font>"
    return Paragraph(html, st["cell"])


def _address(header: dict) -> str:
    return ", ".join(str(header.get(k)).strip() for k in ["address", "city", "state", "postal_code", "country"]
                     if header.get(k) is not None and str(header.get(k)).strip() and str(header.get(k)) != "nan")


def _contact(*values) -> str:
    return " · ".join(str(v).strip() for v in values if v is not None and str(v).strip() and str(v) != "nan")



def _fit_column_widths(data: pd.DataFrame, frame_w_mm: float, st) -> list[float]:
    """Measure natural column widths (mm) and fit them to the frame.

    Each column gets at least the width of its longest header word, so headers never break mid-word.
    Extra room is shared in proportion to content; when space is short, only long-text columns shrink.
    """
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.lib.units import mm
    regular, bold, _ = _fonts()
    size = st["cell"].fontSize
    pad = 8 / mm + 1.8  # left + right cell padding plus wrap tolerance, in mm
    sample = data.head(300).astype(object)
    minimum, natural = [], []
    for i, c in enumerate(data.columns):
        words = str(c).replace("_", " ").split() or [str(c)]
        head_min = max(stringWidth(w, bold, size) for w in words) / mm + pad
        values = [str(v) for v in sample.iloc[:, i] if v is not None and not (isinstance(v, float) and pd.isna(v))]
        lens = sorted(stringWidth(v, regular, size) / mm for v in values) or [0.0]
        p90 = lens[int(0.9 * (len(lens) - 1))] + pad
        word_max = max((stringWidth(w, regular, size) / mm for v in values[:300] for w in v.split()), default=0) + pad
        mn = max(head_min, min(word_max, 30.0), 8.0)
        minimum.append(mn)
        natural.append(max(mn, min(p90, 70.0)))
    total = sum(natural)
    if total <= frame_w_mm:
        extra = frame_w_mm - total
        return [n + extra * n / total for n in natural]
    min_total = sum(minimum)
    if min_total >= frame_w_mm:
        return [m * frame_w_mm / min_total for m in minimum]
    flex = [n - m for n, m in zip(natural, minimum)]
    shrink = (total - frame_w_mm) / sum(flex)
    return [n - f * shrink for n, f in zip(natural, flex)]


# ---------------------------------------------------------------------------
# Generic tabular report
# ---------------------------------------------------------------------------
def dataframe_to_pdf(df: pd.DataFrame, title: str, subtitle: str = "") -> bytes:
    """Landscape report: content-proportional column widths that fit the page, wrapped cells,
    repeated headers, right-aligned numeric columns and 'Page X of Y'."""
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

    output = BytesIO()
    pagesize = landscape(A4)
    margin = 10
    frame_w = pagesize[0] / mm - 2 * margin
    doc = SimpleDocTemplate(output, pagesize=pagesize, rightMargin=margin * mm, leftMargin=margin * mm,
                            topMargin=13 * mm, bottomMargin=15 * mm, title=title)
    ncols = 0 if df is None else len(df.columns)
    base = 7.5 if ncols <= 8 else 6.8 if ncols <= 12 else 6.2
    st = _styles(base)
    story = [Paragraph(_txt(title), st["title"])]
    story.append(Paragraph(_txt(subtitle) if subtitle else f"{0 if df is None else len(df):,} record(s)", st["subtitle"]))
    story.append(Spacer(1, 4 * mm))
    if df is None or df.empty:
        story.append(Paragraph("No records found for this report.", st["cell"]))
    else:
        from reportlab.platypus import PageBreak
        data = df.reset_index(drop=True)
        # Very wide reports are split into column sections (the first column repeats as the row key) so that
        # no cell becomes narrower than its content can wrap into, and no row can exceed a page.
        max_cols = 14
        cols = list(data.columns)
        key = cols[:1]
        rest = cols[1:]
        chunk = max_cols - len(key)
        sections = [key + rest[i:i + chunk] for i in range(0, len(rest), chunk)] if len(cols) > max_cols else [cols]
        for n, section_cols in enumerate(sections, start=1):
            part = data[section_cols]
            if len(sections) > 1:
                if n > 1:
                    story.append(PageBreak())
                story.append(Paragraph(f"Column section {n} of {len(sections)}: {_txt(', '.join(map(str, section_cols[1:4])))}"
                                       f"{' ...' if len(section_cols) > 4 else ''}", st["h2"]))
            numeric = [i for i, c in enumerate(part.columns) if pd.api.types.is_numeric_dtype(part[c]) and not pd.api.types.is_bool_dtype(part[c])]
            widths = _fit_column_widths(part, frame_w, st)
            rows = []
            for rec in part.astype(object).itertuples(index=False, name=None):
                out = []
                for i, v in enumerate(rec):
                    if i in numeric and v is not None and not (isinstance(v, float) and pd.isna(v)):
                        fv = _num(v)
                        out.append(_qty(fv) if abs(fv - round(fv)) < 1e-9 else f"{fv:,.2f}")
                    else:
                        text = "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)
                        out.append(_txt(text if len(text) <= 600 else text[:600] + " ..."))
                rows.append(out)
            story.append(_items_table([str(c) for c in part.columns], rows, widths, numeric, st))
    doc.build(story, canvasmaker=_numbered_canvas_class(title, ""))
    return output.getvalue()


# ---------------------------------------------------------------------------
# GST helpers shared by the purchase order and repair invoice
# ---------------------------------------------------------------------------
_MODE_TEXT = {"INTRA": "Intra-state supply: CGST + SGST", "INTER": "Inter-state supply: IGST",
              "GST": "GST (state not recorded - split not determined)",
              "MIXED": "Mixed supplier states: total GST only; per-vendor split must be confirmed", "NONE": "GST not applied"}


def _multi_desc(name, sub_lines: list[str], st):
    """Bold wrapped product name followed by muted detail lines (already plain text)."""
    from reportlab.platypus import Paragraph
    html = f"<b>{_txt(name) or '-'}</b>"
    for line in sub_lines:
        if line and str(line).strip():
            html += f"<br/><font size='{st['small'].fontSize}' color='{MUTED}'>{_txt(line)}</font>"
    return Paragraph(html, st["cell"])


def _join(*parts, sep=" · ") -> str:
    return sep.join(str(p).strip() for p in parts if p is not None and str(p).strip() and str(p).strip().lower() != "nan")


def _tax_summary_table(summary: list[dict], mode: str, st, frame_w: float):
    """Rate-wise GST summary (formal-document requirement)."""
    if mode == "INTRA":
        headers = ["GST rate", "Taxable value", "CGST", "SGST", "Total GST"]
        rows = [[f"{r['rate']:g}%", _money(r["taxable"]), _money(r["cgst"]), _money(r["sgst"]), _money(r["tax"])] for r in summary]
    elif mode == "INTER":
        headers = ["GST rate", "Taxable value", "IGST", "Total GST"]
        rows = [[f"{r['rate']:g}%", _money(r["taxable"]), _money(r["igst"]), _money(r["tax"])] for r in summary]
    else:
        headers = ["GST rate", "Taxable value", "GST", "Total GST"]
        rows = [[f"{r['rate']:g}%", _money(r["taxable"]), _money(r["gst"]), _money(r["tax"])] for r in summary]
    n = len(headers)
    width = min(frame_w, 30 + 30 * (n - 1))
    widths = [width / n] * n
    return _items_table(headers, rows, widths, list(range(1, n)), st)


def _tax_total_pairs(taxable: float, tax: float, mode: str, summary: list[dict] | None = None) -> list[tuple[str, str]]:
    # Use the sum of the rate-wise split so the totals block and the GST summary always agree to the paisa.
    if summary:
        split = {k: round(sum(r[k] for r in summary), 2) for k in ("cgst", "sgst", "igst", "gst")}
    else:
        split = split_tax(tax, mode)
    pairs = [("Taxable value", _money(taxable))]
    if mode == "INTRA":
        pairs += [("CGST", _money(split["cgst"])), ("SGST", _money(split["sgst"]))]
    elif mode == "INTER":
        pairs += [("IGST", _money(split["igst"]))]
    elif mode != "NONE":
        pairs += [("GST", _money(split["gst"]))]
    return pairs


def _taxed_lines(records: list[dict], qty_key: str, price_key: str, taxable_key: str | None, tax_key: str | None):
    """Normalise line amounts: prefer stored values, otherwise compute from qty x price x rate."""
    out = []
    for r in records:
        qty = _num(r.get(qty_key)); price = _num(r.get(price_key)); rate = _num(r.get("tax_rate"))
        taxable = _num(r.get(taxable_key), round(qty * price, 2)) if taxable_key else round(qty * price, 2)
        tax = _num(r.get(tax_key), round(taxable * rate / 100, 2)) if tax_key else round(taxable * rate / 100, 2)
        out.append({**r, "_qty": qty, "_price": price, "tax_rate": rate, "taxable": taxable, "tax": tax})
    return out


def _title_block(left_title: str, right_html: str, st, frame_w: float):
    from reportlab.lib.units import mm
    from reportlab.platypus import Table, TableStyle, Paragraph
    t = Table([[Paragraph(left_title, st["title"]), Paragraph(right_html, st["cell_r"])]],
              colWidths=[frame_w * 0.55 * mm, frame_w * 0.45 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    return t


def _closing_totals(story, lines_count, units_label, units, taxable, tax, mode, st, frame_w, grand_label, extra=None, summary=None):
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Spacer, KeepTogether
    pairs = [("Product lines", f"{lines_count:,}"), (units_label, _qty(units))] + (extra or [])
    pairs += _tax_total_pairs(taxable, tax, mode, summary)
    grand = round(taxable + tax, 2)
    pairs.append((grand_label, _money(grand)))
    block = [Spacer(1, 3 * mm), _totals_block(pairs, st, frame_w),
             Spacer(1, 1.5 * mm), Paragraph(f"<b>Amount in words:</b> {_txt(amount_in_words_inr(grand))}", st["cell_r"])]
    story.append(KeepTogether(block))
    return grand


# ---------------------------------------------------------------------------
# Purchase order
# ---------------------------------------------------------------------------
def purchase_order_to_pdf(header: dict, lines: pd.DataFrame) -> bytes:
    """Supplier-facing purchase order with GST: parties (with GSTIN), approval trail, wrapped multi-page
    item table (HSN, pack size/MOQ), rate-wise GST summary, totals and amount in words."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, KeepTogether

    header = dict(header or {})
    po_number = str(header.get("order_number") or "")
    output = BytesIO()
    margin = 14
    frame_w = A4[0] / mm - 2 * margin
    doc = SimpleDocTemplate(output, pagesize=A4, rightMargin=margin * mm, leftMargin=margin * mm,
                            topMargin=14 * mm, bottomMargin=16 * mm, title=f"Purchase Order {po_number}")
    st = _styles(8.3)
    mode = header.get("tax_mode") or gst_mode(header.get("supplier_state"), header.get("state"))

    story = [_title_block("PURCHASE ORDER", f"<b>{_txt(po_number)}</b><br/><font color='{MUTED}'>Status: {_txt(header.get('status'))}</font>",
                          st, frame_w), Spacer(1, 4 * mm)]
    supplier_lines = [header.get("supplier_name") or "Supplier not assigned",
                      f"Attn: {header.get('supplier_contact')}" if _contact(header.get("supplier_contact")) else "",
                      _join(header.get("supplier_address"), header.get("supplier_city"), header.get("supplier_state"),
                            header.get("supplier_postal_code"), sep=", "),
                      f"GSTIN: {header.get('supplier_gstin')}" if _contact(header.get("supplier_gstin")) else "",
                      _contact(header.get("supplier_email"), header.get("supplier_phone"))]
    customer_lines = [header.get("customer_name"), _contact(header.get("brand")), _address(header),
                      f"GSTIN: {header.get('customer_gstin')}" if _contact(header.get("customer_gstin")) else "",
                      _contact(header.get("customer_email"), header.get("customer_phone"))]
    story += [_party_boxes("Supplier / Vendor", supplier_lines, "Deliver to / Bill to (Body shop)", customer_lines, st, frame_w),
              Spacer(1, 4 * mm)]
    if header.get("multiple_suppliers"):
        story += [Paragraph("<b>Consolidated multi-supplier PO:</b> supplier is listed on each item line. This is an internal planning / approval document; confirm dispatch and delivery with each supplier separately.", st["note"]), Spacer(1, 3 * mm)]
    lead = header.get("supplier_lead_time")
    approval = _join(header.get("approved_by"), (str(header.get("approved_at") or "")[:16]).replace("T", " "), sep=" on ")
    submitted = _join(header.get("submitted_by"), (str(header.get("submitted_at") or "")[:16]).replace("T", " "), sep=" on ")
    story.append(_kv_grid([
        ("Order date", header.get("order_date")), ("Expected delivery", header.get("expected_delivery_date") or "To be confirmed"),
        ("Created by", header.get("created_by")), ("Supplier lead time", f"{_qty(lead)} day(s)" if lead is not None and _num(lead, -1) >= 0 else ""),
        ("Submitted", submitted or "-"), ("Approved", approval or "Not yet approved"),
        ("Place of supply", header.get("state") or "Not recorded"), ("GST treatment", _MODE_TEXT.get(mode, mode)),
    ], st, frame_w, columns=2))
    story += [Spacer(1, 5 * mm), Paragraph("Order items", st["h2"])]

    lines = lines if lines is not None else pd.DataFrame()
    recs = _taxed_lines(lines.to_dict("records"), "quantity_ordered", "unit_cost", "taxable_value", "tax_amount")
    received_any = any(_num(r.get("quantity_received")) > 0 for r in recs)
    rows, units, received = [], 0.0, 0.0
    for i, r in enumerate(recs, start=1):
        units += r["_qty"]; received += _num(r.get("quantity_received"))
        rules = _join(f"Pack {_qty(r.get('pack_size'))}" if _num(r.get("pack_size")) > 0 else "",
                      f"MOQ {_qty(r.get('min_order_qty'))}" if _num(r.get("min_order_qty")) > 0 else "",
                      f"requested {_qty(r.get('requested_qty'))}" if _num(r.get("requested_qty"), r["_qty"]) not in (r["_qty"], 0) else "")
        desc = _multi_desc(r.get("product_name"), [
            _join(f"HSN {r.get('hsn_code')}" if _contact(r.get("hsn_code")) else "",
                  f"OEM {r.get('oem_number')}" if _contact(r.get("oem_number")) else "", r.get("category")),
            rules], st)
        row = [str(i), _txt(r.get("sku"))]
        if header.get("multiple_suppliers"):
            row.append(_txt(r.get("supplier_name") or "Supplier not assigned"))
        row += [desc, f"{_qty(r['_qty'])} {_txt(r.get('unit') or '')}".strip()]
        if received_any:
            row.append(_qty(r.get("quantity_received")))
        row += [_money(r["_price"]), _money(r["taxable"]), f"{r['tax_rate']:g}%", _money(r["tax"])]
        rows.append(row)
    if received_any:
        headers = ["#", "Part No.", "Supplier", "Description", "Qty", "Recv'd", "Unit Cost", "Taxable", "GST%", "GST"] if header.get("multiple_suppliers") else ["#", "Part No.", "Description", "Qty", "Recv'd", "Unit Cost", "Taxable", "GST%", "GST"]
        widths = [7, 18, 25, 0, 12, 11, 16, 18, 10, 15] if header.get("multiple_suppliers") else [7, 23, 0, 15, 13, 20, 22, 13, 19]
        right = list(range(len(headers))) if header.get("multiple_suppliers") else [0, 3, 4, 5, 6, 7, 8]
    else:
        headers = ["#", "Part No.", "Supplier", "Description", "Qty", "Unit Cost", "Taxable", "GST%", "GST"] if header.get("multiple_suppliers") else ["#", "Part No.", "Description", "Qty", "Unit Cost", "Taxable", "GST%", "GST"]
        widths = [7, 19, 27, 0, 14, 17, 19, 10, 15] if header.get("multiple_suppliers") else [7, 24, 0, 16, 21, 23, 13, 19]
        right = list(range(len(headers))) if header.get("multiple_suppliers") else [0, 3, 4, 5, 6, 7]
    desc_idx = 3 if header.get("multiple_suppliers") else 2
    widths[desc_idx] = frame_w - sum(widths)
    story.append(_items_table(headers, rows, widths, right, st) if rows else
                 Paragraph("This purchase order has no product lines.", st["cell"]))

    taxable = round(sum(r["taxable"] for r in recs), 2)
    tax = round(sum(r["tax"] for r in recs), 2)
    eff_mode = mode if tax > 0 else "NONE"
    extra = [("Units received to date", _qty(received))] if received_any else None
    _closing_totals(story, len(rows), "Total units ordered", units, taxable, tax, eff_mode, st, frame_w,
                    "Order total (incl. GST)" if tax > 0 else "Order total", extra, rate_summary(recs, mode) if tax > 0 else None)
    if tax > 0:
        story += [Spacer(1, 4 * mm), KeepTogether([Paragraph("GST summary by rate", st["h2"]),
                                                    _tax_summary_table(rate_summary(recs, mode), mode, st, frame_w)])]
    if _txt(header.get("notes")):
        story += [Spacer(1, 4 * mm), Paragraph("<b>Notes</b>", st["cell"]), Paragraph(_txt(header.get("notes")), st["cell"])]
    sig = Table([[Paragraph("Prepared by<br/><br/>______________________", st["cell"]),
                  Paragraph("Approved by<br/><br/>______________________", st["cell"]),
                  Paragraph("Supplier acknowledgement<br/><br/>______________________", st["cell"])]],
                colWidths=[frame_w / 3 * mm] * 3)
    tax_note = ("GST is calculated per line at the product's GST rate captured when the line was created. "
                if tax > 0 else "No GST was applied to these lines (legacy order or exempt items). ")
    story += [Spacer(1, 8 * mm), sig, Spacer(1, 5 * mm),
              Paragraph("Unit costs are the standard costs from the product master at the time of ordering. " + tax_note +
                        "Freight and supplier discounts are not included. Please quote the PO number on all delivery notes and invoices.",
                        st["note"])]
    doc.build(story, canvasmaker=_numbered_canvas_class("Purchase Order", po_number))
    return output.getvalue()


# ---------------------------------------------------------------------------
# Repair invoice
# ---------------------------------------------------------------------------
def repair_invoice_to_pdf(header: dict, lines: pd.DataFrame) -> bytes:
    """Repair invoice with GST (titled TAX INVOICE when GST is charged and the body shop GSTIN is recorded).
    Wrapped multi-page item table with repeated headers, rate-wise GST summary and amount in words."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, KeepTogether

    header = dict(header or {})
    inv_no = str(header.get("invoice_number") or "")
    output = BytesIO()
    margin = 14
    frame_w = A4[0] / mm - 2 * margin
    doc = SimpleDocTemplate(output, pagesize=A4, rightMargin=margin * mm, leftMargin=margin * mm,
                            topMargin=14 * mm, bottomMargin=16 * mm, title=f"Repair Invoice {inv_no}")
    st = _styles(8.2)

    recs = _taxed_lines((lines.to_dict("records") if lines is not None else []), "quantity_used", "selling_price",
                        "total_value", "tax_amount")
    taxable = round(sum(r["taxable"] for r in recs), 2)
    tax = round(sum(r["tax"] for r in recs), 2)
    if not recs:
        taxable = _num(header.get("taxable_value"), _num(header.get("total_value")))
        tax = _num(header.get("tax_total"))
    mode = header.get("tax_mode") or gst_mode(header.get("state"), header.get("place_of_supply") or header.get("state"))
    if tax <= 0:
        mode = "NONE"
    is_tax_invoice = tax > 0 and bool(_contact(header.get("customer_gstin")))
    title = "TAX INVOICE" if is_tax_invoice else "REPAIR INVOICE"

    story = [_title_block(title, f"<b>{_txt(inv_no)}</b><br/><font color='{MUTED}'>Repair invoice · {_txt(header.get('invoice_date'))}</font>",
                          st, frame_w), Spacer(1, 4 * mm)]
    seller = [header.get("customer_name"), _contact(header.get("brand")), _address(header),
              f"GSTIN: {header.get('customer_gstin')}" if _contact(header.get("customer_gstin")) else "GSTIN: not recorded",
              _contact(header.get("customer_email"), header.get("customer_phone"))]
    buyer = [header.get("bill_to_name") or "Vehicle owner / insurer (as per job card)",
             f"GSTIN: {header.get('bill_to_gstin')}" if _contact(header.get("bill_to_gstin")) else "",
             f"Vehicle: {header.get('vehicle_ref') or '-'}",
             f"Place of supply: {header.get('place_of_supply') or header.get('state') or 'Not recorded'}"]
    story += [_party_boxes("Body shop (supplier of service)", seller, "Bill to", buyer, st, frame_w), Spacer(1, 4 * mm)]
    story.append(_kv_grid([
        ("Repair order / job card", header.get("repair_order")), ("Technician", header.get("technician")),
        ("Insurance claim ref.", header.get("insurance_claim_ref")), ("Claim status", header.get("claim_status")),
        ("Created by", header.get("created_by")), ("GST treatment", _MODE_TEXT.get(mode, mode)),
    ], st, frame_w, columns=2))
    story += [Spacer(1, 5 * mm), Paragraph("Products used in this repair", st["h2"])]

    rows, units = [], 0.0
    for i, r in enumerate(recs, start=1):
        units += r["_qty"]
        supplier = _join(f"Supplier: {r.get('supplier_name')}" if _contact(r.get("supplier_name")) else "Supplier: not assigned",
                         r.get("supplier_contact"), r.get("supplier_email"), r.get("supplier_phone"))
        desc = _multi_desc(r.get("product_name"), [
            _join(f"HSN {r.get('hsn_code')}" if _contact(r.get("hsn_code")) else "",
                  f"OEM {r.get('oem_number')}" if _contact(r.get("oem_number")) else ""), supplier], st)
        rows.append([str(i), _txt(r.get("sku")), desc, _qty(r["_qty"]), _money(r["_price"]), _money(r["taxable"]),
                     f"{r['tax_rate']:g}%", _money(r["tax"])])
    widths = [7, 26, 0, 12, 21, 22, 13, 19]
    widths[2] = frame_w - sum(widths)
    story.append(_items_table(["#", "Product Code", "Product", "Qty", "Unit Price", "Taxable", "GST%", "GST"],
                              rows, widths, [0, 3, 4, 5, 6, 7], st) if rows else
                 Paragraph("No product lines were recorded for this invoice.", st["cell"]))
    _closing_totals(story, len(rows), "Total quantity used", units, taxable, tax, mode, st, frame_w,
                    "Invoice total (incl. GST)" if tax > 0 else "Total invoice value", None,
                    rate_summary(recs, mode) if tax > 0 and recs else None)
    if tax > 0:
        story += [Spacer(1, 4 * mm), KeepTogether([Paragraph("GST summary by rate", st["h2"]),
                                                    _tax_summary_table(rate_summary(recs, mode), mode, st, frame_w)])]
    if _txt(header.get("notes")):
        story += [Spacer(1, 4 * mm), Paragraph("<b>Notes</b>", st["cell"]), Paragraph(_txt(header.get("notes")), st["cell"])]
    if is_tax_invoice:
        note = ("Computer-generated tax invoice from InventraAI. GST is calculated per line at the product GST rate. "
                "E-invoicing (IRN / signed QR code) is not generated by this prototype; register the invoice on the IRP if your turnover requires it.")
    elif tax > 0:
        note = ("GST is shown, but the body shop GSTIN is not recorded, so this document is not titled a tax invoice. "
                "Add the GSTIN under Customers / Body Shops.")
    else:
        note = ("No GST was applied. This document is an application usage record and is not a tax invoice.")
    story += [Spacer(1, 6 * mm), Paragraph("Supplier shown is each product's default supplier. " + note, st["note"])]
    doc.build(story, canvasmaker=_numbered_canvas_class("Invoice", inv_no))
    return output.getvalue()
