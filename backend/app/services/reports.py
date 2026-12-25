"""PDF case report (FR-REP-01) with the AI notice on every page and image (FR-REP-02)."""

import io
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from PIL import Image as PilImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate, CondPageBreak, Frame, Image, KeepTogether, PageTemplate, Paragraph, Spacer,
    Table, TableStyle,
)

from ..config import AI_NOTICE
from ..nlp.schema import FEATURES, describe_value, not_expected
from .labels import label_image

INK = colors.HexColor("#16191d")
MUTED = colors.HexColor("#5c6670")
RULE = colors.HexColor("#c9d0d6")
PANEL = colors.HexColor("#f1f4f6")
MARGIN = 18 * mm
WIDTH = A4[0] - 2 * MARGIN


def _style(name: str, **kw: Any) -> ParagraphStyle:
    base = {"fontName": "Helvetica", "fontSize": 9.5, "leading": 13.5, "textColor": INK,
            "alignment": TA_LEFT}
    return ParagraphStyle(name, **{**base, **kw})


BODY = _style("body")
SMALL = _style("small", fontSize=8, leading=11, textColor=MUTED)
LABEL = _style("label", fontSize=8.5, leading=12, textColor=MUTED)
VALUE = _style("value", fontName="Helvetica-Bold", fontSize=9.5, leading=13)
EMPTY = _style("empty", fontSize=9.5, leading=13, textColor=MUTED)
TITLE = _style("title", fontName="Helvetica-Bold", fontSize=20, leading=24)
HEADING = _style("heading", fontName="Helvetica-Bold", fontSize=12, leading=16, spaceBefore=12,
                 spaceAfter=5)
QUOTE = _style("quote", fontSize=10.5, leading=15.5)


@dataclass
class ReportSketch:
    version_no: int
    image_file: Path
    created_at: datetime
    seed: int
    method: str
    change: str = ""  # what was changed compared with the version it came from


@dataclass
class ReportData:
    report_id: int
    case_no: str
    case_title: str
    case_date: str
    case_status: str
    case_notes: str
    investigator: str
    prepared_by: str
    prepared_at: datetime
    description_text: str
    description_source: str
    description_at: datetime
    attributes: dict[str, Any]
    final: ReportSketch
    final_prompt: str
    final_settings: str
    reviewer_notes: str
    finalised_at: datetime | None
    earlier: list[ReportSketch]


def _when(value: datetime | None) -> str:
    return value.astimezone().strftime("%d %b %Y, %H:%M") if value else "Not recorded"


def _text(value: str, style: ParagraphStyle = BODY) -> Paragraph:
    # User text is escaped: ReportLab would otherwise read "<b>" in a note as formatting
    return Paragraph(escape(value).replace("\n", "<br/>"), style)


def _sketch_image(sketch: ReportSketch, case_no: str, width: float) -> Image:
    with PilImage.open(sketch.image_file) as image:
        labelled = label_image(image, f"Case {case_no}, version {sketch.version_no}")
    buffer = io.BytesIO()
    labelled.save(buffer, "PNG")
    buffer.seek(0)
    return Image(buffer, width=width, height=width * labelled.height / labelled.width)


def _facts(rows: list[tuple[str, str]], width: float, label_width: float = 33 * mm) -> Table:
    table = Table([[_text(k, LABEL), _text(v)] for k, v in rows],
                  colWidths=[label_width, width - label_width])
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -2), 0.4, RULE),
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return table


def _attribute_table(attributes: dict[str, Any]) -> Table:
    skip = not_expected(attributes)
    cells = []
    for f in FEATURES:
        if f.key in skip:
            continue
        text = describe_value(f.key, attributes.get(f.key))
        if f.key == "age_range" and attributes.get("age"):
            text += f" (about {attributes['age']})"
        empty = text == "Not described"
        cells.append([_text(f.label, LABEL), _text(text[:1].upper() + text[1:], EMPTY if empty else VALUE)])
    half = (len(cells) + 1) // 2
    blank = [_text(""), _text("")]
    rows = [cells[i] + (cells[i + half] if i + half < len(cells) else blank) for i in range(half)]
    table = Table(rows, colWidths=[28 * mm, WIDTH / 2 - 28 * mm] * 2)
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]))
    return table


def _earlier_versions(data: ReportData) -> list[Table]:
    per_row, gap = 3, 5 * mm
    width = (WIDTH - gap * (per_row - 1)) / per_row
    out: list[Table] = []
    for start in range(0, len(data.earlier), per_row):
        row = data.earlier[start:start + per_row]
        cells = []
        for s in row:
            caption = f"<b>Version {s.version_no}</b><br/>{_when(s.created_at)}"
            if s.change:
                caption += f"<br/>{escape(s.change)}"
            cells.append([_sketch_image(s, data.case_no, width), Spacer(1, 1.5 * mm),
                          Paragraph(caption, SMALL)])
        cells += [""] * (per_row - len(cells))
        table = Table([cells], colWidths=[width + gap] * (per_row - 1) + [width])
        table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        out.append(table)
    return out


class _NumberedCanvas(Canvas):
    """Adds "Page 1 of 3", which is only known when the last page is finished."""

    def __init__(self, *args: Any, **kw: Any):
        super().__init__(*args, **kw)
        self._finished: list[dict[str, Any]] = []

    def showPage(self) -> None:
        self._finished.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        for page in self._finished:
            self.__dict__.update(page)
            self.setFillColor(colors.white)
            self.setFont("Helvetica", 8.5)
            self.drawRightString(A4[0] - MARGIN, 4.8 * mm, f"Page {self._pageNumber} of {len(self._finished)}")
            super().showPage()
        super().save()


def build_pdf(target: Path, data: ReportData) -> None:
    def page(canvas, doc) -> None:
        canvas.saveState()
        top = A4[1] - 13 * mm
        canvas.setFont("Helvetica-Bold", 9)
        canvas.setFillColor(INK)
        canvas.drawString(MARGIN, top, "Forensic AI")
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(MUTED)
        canvas.drawRightString(A4[0] - MARGIN, top, f"Case {data.case_no}, report {data.report_id}")
        # FR-REP-02: the notice is on every page, not only the first
        canvas.setFillColor(INK)
        canvas.rect(0, 0, A4[0], 12 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 8.5)
        canvas.drawString(MARGIN, 4.8 * mm, AI_NOTICE)
        canvas.restoreState()

    document = BaseDocTemplate(
        str(target), pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=20 * mm,
        bottomMargin=18 * mm, title=f"Case report {data.case_no}", author=data.prepared_by,
        subject=AI_NOTICE, creator="Forensic AI")
    frame = Frame(MARGIN, 18 * mm, WIDTH, A4[1] - 38 * mm, id="main", leftPadding=0, rightPadding=0,
                  topPadding=0, bottomPadding=0)
    document.addPageTemplates([PageTemplate(id="page", frames=[frame], onPage=page)])

    sketch_width = 82 * mm
    side = WIDTH - sketch_width - 7 * mm
    final_facts = _facts([
        ("Version", f"{data.final.version_no}"),
        ("Drawn", _when(data.final.created_at)),
        ("Marked final", _when(data.finalised_at)),
        ("Seed", str(data.final.seed)),
        ("Method", data.final.method),
        ("Settings", data.final_settings),
        ("Reviewer notes", data.reviewer_notes or "None"),
    ], side, 25 * mm)
    final_block = Table([[_sketch_image(data.final, data.case_no, sketch_width), final_facts]],
                        colWidths=[sketch_width + 7 * mm, side])
    final_block.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))

    source = "typed by the investigator" if data.description_source == "free_text" else "guided form"
    quote = Table([[_text(data.description_text, QUOTE)]], colWidths=[WIDTH])
    quote.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PANEL),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ]))

    story: list = [
        _text("Case report", TITLE),
        Spacer(1, 3 * mm),
        _facts([
            ("Case number", data.case_no),
            ("Title", data.case_title),
            ("Case date", data.case_date),
            ("Status", data.case_status),
            ("Investigator", data.investigator),
            ("Prepared by", f"{data.prepared_by}, {_when(data.prepared_at)}"),
            *([("Case notes", data.case_notes)] if data.case_notes else []),
        ], WIDTH),
        KeepTogether([_text("Final sketch", HEADING), final_block]),
        CondPageBreak(45 * mm),
        _text("Witness description", HEADING),
        quote,
        Spacer(1, 1.5 * mm),
        _text(f"Recorded {_when(data.description_at)}, {source}.", SMALL),
        KeepTogether([_text("Facial attributes used for the final sketch", HEADING),
                      _attribute_table(data.attributes)]),
    ]
    if data.earlier:
        rows = _earlier_versions(data)
        story += [KeepTogether([_text("Earlier versions", HEADING), rows[0]]), *rows[1:]]
    story.append(KeepTogether([
        _text("Prompt sent to the image model", HEADING),
        _text(data.final_prompt, SMALL),
    ]))
    document.build(story, canvasmaker=_NumberedCanvas)
