"""A report as files (v1.9): a workbook that sorts and sums, a PDF that prints as the screen does.

Both are produced from the same sections as the page and carry the same heading — port, moment, author, scope —
and the same fingerprint.
"""
from __future__ import annotations

import io
import re
from xml.sax.saxutils import escape

from django.utils.translation import gettext as _

WIDE_COLUMNS = 7          # beyond this a table is laid out on a landscape page
_REPLACE = {"\u2212": "-", "\u2192": "->", "\u2190": "<-", "\u2265": ">=", "\u2264": "<=", "\u2032": "'", "\u2033": '"',
            "\u202f": " ", "\u2009": " ", "\u2713": "x", "\u2011": "-", "\u00a0": " "}


def heading(report: dict) -> list[tuple[str, str]]:
    """The lines printed at the head of every output."""
    lines = [(_("Port"), f'{report["port"]["name"]} ({report["port"]["code"]}) — {report["port"]["timezone"]}'),
             (_("Computed on"), report["generated_local"]), (_("By"), report["author"])]
    if report.get("reference"):
        lines.append((_("Kept under"), report["reference"]))
    lines += [(f["label"], f["value"]) for f in report["filters"]]
    lines.append((_("Scope"), report["scope"]))
    lines.append((_("Fingerprint (SHA-256)"), report["sha256"]))
    return lines


def filename(report: dict, extension: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9]+", "-", report.get("reference") or f'{report["code"]}-{report["port"]["code"]}-{report["generated_at"][:10]}')
    return f"fluxaa-{stem.strip('-').lower()}.{extension}"


# ================================================================================================ workbook
def to_xlsx(report: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    bold, title_font = Font(bold=True), Font(bold=True, size=14)
    head_fill = PatternFill("solid", fgColor="E8E4DA")
    wb = Workbook()
    ws = wb.active
    ws.title = _("Summary")[:31]

    def put(sheet, row, column, value, *, font=None, number=False):
        cell = sheet.cell(row=row, column=column)
        cell.value = value
        # what a person typed (a vessel name, a title) is text, never a formula
        if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
            cell.data_type = "s"
        if font is not None:
            cell.font = font
        if number:
            cell.alignment = Alignment(horizontal="right")
        return cell

    put(ws, 1, 1, report["title"], font=title_font)
    put(ws, 2, 1, report["subtitle"])
    row = 4
    for label, value in heading(report):
        put(ws, row, 1, label, font=bold)
        put(ws, row, 2, value)
        row += 1
    row += 1
    used = {ws.title}
    for index, section in enumerate(report["sections"], start=1):
        if section["kind"] == "kpis":
            put(ws, row, 1, section["title"], font=bold)
            row += 1
            for item in section["kpis"]:
                put(ws, row, 1, item["label"])
                put(ws, row, 2, item["value"], number=isinstance(item["value"], (int, float)))
                put(ws, row, 3, item["hint"])
                row += 1
            row += 1
        elif section["kind"] == "text":
            put(ws, row, 1, section["title"], font=bold)
            row += 1
            for paragraph in section["paragraphs"]:
                put(ws, row, 1, paragraph)
                row += 1
            row += 1
        else:
            name = re.sub(r"[\[\]\*\?/\\:]", " ", section["title"])[:28].strip() or f"T{index}"
            while name in used:
                name = f"{name[:26]} {index}"
            used.add(name)
            sheet = wb.create_sheet(name)
            put(sheet, 1, 1, section["title"], font=bold)
            for c, column in enumerate(section["columns"], start=1):
                cell = put(sheet, 3, c, column["label"], font=bold, number=column["num"])
                cell.fill = head_fill
                cell.alignment = Alignment(horizontal="right" if column["num"] else "left", vertical="top", wrap_text=True)
            r = 4
            for line in section["rows"]:
                for c, value in enumerate(line, start=1):
                    put(sheet, r, c, value if value != "" else None, number=section["columns"][c - 1]["num"])
                r += 1
            if section["total"]:
                for c, value in enumerate(section["total"], start=1):
                    put(sheet, r, c, value if value != "" else None, font=bold, number=section["columns"][c - 1]["num"])
                r += 1
            if not section["rows"]:
                put(sheet, r, 1, section["empty"])
                r += 1
            if section["note"]:
                put(sheet, r + 1, 1, section["note"])
            if section["rows"]:
                sheet.auto_filter.ref = f"A3:{get_column_letter(len(section['columns']))}{3 + len(section['rows'])}"
            sheet.freeze_panes = "A4"
            for c, column in enumerate(section["columns"], start=1):
                longest = max([len(str(column["label"]))] + [len(str(line[c - 1])) for line in section["rows"][:300]])
                sheet.column_dimensions[get_column_letter(c)].width = min(max(longest + 2, 9), 48)
    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["B"].width = 60
    ws.column_dimensions["C"].width = 40
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ================================================================================================ PDF
def _latin(value) -> str:
    """The standard PDF fonts hold Western characters: anything else is written with its nearest plain form."""
    text = "" if value is None else str(value)
    for a, b in _REPLACE.items():
        text = text.replace(a, b)
    return text.encode("cp1252", "replace").decode("cp1252")


def _figure(value) -> str:
    if isinstance(value, float):
        text = f"{value:,.3f}".rstrip("0").rstrip(".") if abs(value) < 1000 else f"{value:,.1f}".rstrip("0").rstrip(".")
        return text.replace(",", " ")
    if isinstance(value, int) and not isinstance(value, bool):
        return f"{value:,}".replace(",", " ")
    return _latin(value)


def to_pdf(report: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    wide = any(s["kind"] == "table" and len(s["columns"]) > WIDE_COLUMNS for s in report["sections"])
    page = landscape(A4) if wide else A4
    margin = 14 * mm
    width = page[0] - 2 * margin
    ink, line, soft = colors.HexColor("#1F2A30"), colors.HexColor("#C9C3B6"), colors.HexColor("#F1EEE7")
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=8.2, leading=10.2, textColor=ink)
    right = ParagraphStyle("right", parent=base, alignment=TA_RIGHT)
    head = ParagraphStyle("head", parent=base, fontName="Helvetica-Bold")
    head_right = ParagraphStyle("headr", parent=head, alignment=TA_RIGHT)
    h1 = ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=15, leading=18, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=10.5, leading=13, spaceBefore=9, spaceAfter=4)
    small = ParagraphStyle("small", parent=base, fontSize=7.2, leading=9, textColor=colors.HexColor("#5B666C"))
    kpi_value = ParagraphStyle("kv", parent=base, fontName="Helvetica-Bold", fontSize=13, leading=15)

    def para(value, style=base):
        return Paragraph(escape(_latin(value)), style)

    story = [para(report["title"], h1), para(report["subtitle"], base), Spacer(1, 5)]
    meta = [[para(label, head), para(value, base)] for label, value in heading(report)]
    table = Table(meta, colWidths=[42 * mm, width - 42 * mm])
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5), ("LINEBELOW", (0, -1), (-1, -1), 0.6, line)]))
    story += [table, Spacer(1, 4)]

    for section in report["sections"]:
        block = [para(section["title"], h2)]
        if section["kind"] == "kpis":
            per_row = 4 if not wide else 5
            cells = [[para(_figure(k["value"]), kpi_value), para(k["label"], base), para(k["hint"], small)] for k in section["kpis"]]
            rows = [cells[i:i + per_row] for i in range(0, len(cells), per_row)]
            for cells_row in rows:
                cells_row += [""] * (per_row - len(cells_row))
            grid = Table(rows, colWidths=[width / per_row] * per_row)
            grid.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOX", (0, 0), (-1, -1), 0.5, line),
                                      ("INNERGRID", (0, 0), (-1, -1), 0.5, line), ("LEFTPADDING", (0, 0), (-1, -1), 5),
                                      ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
            block.append(grid)
            story.append(KeepTogether(block))
        elif section["kind"] == "text":
            block += [para(p, base) for p in section["paragraphs"]]
            story.append(KeepTogether(block))
        else:
            columns = section["columns"]
            if not section["rows"]:
                block.append(para(section["empty"], small))
                story.append(KeepTogether(block))
                continue
            data = [[para(c["label"], head_right if c["num"] else head) for c in columns]]
            for row in section["rows"]:
                data.append([para(_figure(v), right if columns[i]["num"] else base) for i, v in enumerate(row)])
            if section["total"]:
                data.append([para(_figure(v), head_right if columns[i]["num"] else head) for i, v in enumerate(section["total"])])
            weights = []
            for i, column in enumerate(columns):
                longest = max([len(str(column["label"])) * 0.7] + [len(_figure(r[i])) for r in section["rows"][:200]])
                weights.append(min(max(longest, 5), 34))
            col_widths = [width * w / sum(weights) for w in weights]
            grid = Table(data, colWidths=col_widths, repeatRows=1)
            style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, 0), soft),
                     ("LINEBELOW", (0, 0), (-1, 0), 0.7, ink), ("LINEBELOW", (0, 1), (-1, -1), 0.3, line),
                     ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                     ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
            if section["total"]:
                style.append(("LINEABOVE", (0, -1), (-1, -1), 0.7, ink))
            grid.setStyle(TableStyle(style))
            story += [block[0], grid]
        if section.get("note"):
            story.append(Spacer(1, 2))
            story.append(para(section["note"], small))

    footer = _latin(f'FLUXAA Port — {report["port"]["name"]} — {report["title"]} — {report["generated_local"]} — '
                    f'{report.get("reference") or ""} — SHA-256 {report["sha256"][:16]}…')

    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#5B666C"))
        canvas.drawString(margin, 8 * mm, footer[:170])
        canvas.drawRightString(page[0] - margin, 8 * mm, _latin(_("Page %(n)s") % {"n": doc.page}))
        canvas.restoreState()

    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=page, leftMargin=margin, rightMargin=margin, topMargin=13 * mm, bottomMargin=15 * mm,
                            title=_latin(report["title"]), author="FLUXAA Port", subject=_latin(report["subtitle"]))
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return out.getvalue()
