"""Printable monitoring reports in a continuous table."""

from dataclasses import dataclass
from datetime import date
from functools import cache
import os
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, TableStyle


@dataclass(frozen=True)
class ReportSection:
    department: str
    name: str
    entered_on: date
    values: list[tuple[str, object]]


@cache
def pdf_fonts():
    windows_fonts = Path(os.environ.get("SystemRoot", "C:/Windows")) / "Fonts"
    for filename in (
        os.environ.get("REPORT_PDF_FONT"),
        windows_fonts / "Nirmala.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
    ):
        if filename and Path(filename).is_file():
            pdfmetrics.registerFont(TTFont("MonitoringReport", str(filename), shapable=True))
            return "MonitoringReport", True
    return "Helvetica", False


def write_pdf(output, sections):
    font, shaping = pdf_fonts()
    ink = colors.HexColor("#26332D")
    muted = colors.HexColor("#59665F")
    green = colors.HexColor("#2F6950")
    orange = colors.HexColor("#E87524")
    line = colors.HexColor("#E4EAE5")
    body = ParagraphStyle("ReportBody", fontName=font, fontSize=9.5, leading=13, textColor=ink, shaping=shaping)
    scheme = ParagraphStyle("SchemeName", parent=body, textColor=green)
    metadata = ParagraphStyle("ReportMetadata", parent=body, textColor=muted)
    column = ParagraphStyle("ColumnHeading", parent=body, fontName="Helvetica-Bold", textColor=colors.white, shaping=False)

    def cell(value, style=body):
        if value is None:
            return ""
        if isinstance(value, bool):
            value = "true" if value else "false"
        text = str(value).replace("\r\n", "\n").replace("\r", "\n")
        return Paragraph(escape(text).replace("\n", "<br/>"), style)

    document = SimpleDocTemplate(output, pagesize=landscape(A4), title="Scheme Monitoring Report",
                                 leftMargin=36, rightMargin=36, topMargin=101, bottomMargin=50)
    widths = [(document.width - 12) * fraction for fraction in (.17, .23, .28, .21, .11)]

    def draw_page(canvas, doc):
        canvas.saveState()
        page_width, page_height = doc.pagesize
        left = doc.leftMargin + 6
        right = page_width - doc.rightMargin - 6
        canvas.setFillColor(green)
        canvas.setFont("Helvetica-Bold", 9)
        canvas.drawString(left, page_height - 38, "SOUTH 24 PARGANAS")
        canvas.setFont("Helvetica-Bold", 23)
        canvas.setFillColor(ink)
        canvas.drawString(left, page_height - 67, "Scheme Monitoring Report")
        canvas.setStrokeColor(orange)
        canvas.setLineWidth(2)
        canvas.line(left, page_height - 81, left + 44, page_height - 81)
        canvas.setStrokeColor(line)
        canvas.setLineWidth(.6)
        canvas.line(left, 43, right, 43)
        canvas.setFillColor(muted)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(left, 28, "South 24 Parganas Scheme Monitoring Portal")
        canvas.drawRightString(right, 28, f"Page {doc.page}")
        canvas.restoreState()

    headings = ("Department", "Scheme / Project", "Input Parameter", "Reported Value", "Entered On")
    data = [[cell(heading, column) for heading in headings]]
    entry_rules = []
    for section in sections:
        first_row = len(data)
        department = cell(section.department, metadata)
        name = cell(section.name, scheme)
        entered_on = cell(section.entered_on, metadata)
        parameters = section.values or [("No configured parameters", None)]
        data.extend(
            [department, name, cell(label), cell(value), entered_on] for label, value in parameters
        )
        if first_row > 1:
            entry_rules.append(("LINEABOVE", (0, first_row), (-1, first_row), .8, colors.HexColor("#CBD9D0")))

    if len(data) == 1:
        contents = [cell("No reports match the selected filters.", metadata)]
    else:
        table = LongTable(data, colWidths=widths, repeatRows=1, splitInRow=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 9),
            ("RIGHTPADDING", (0, 0), (-1, -1), 9),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("BACKGROUND", (0, 0), (-1, 0), green),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F0F6F2")]),
            ("GRID", (0, 1), (-1, -1), .4, line),
            *entry_rules,
        ]))
        contents = [table]
    document.build(contents, onFirstPage=draw_page, onLaterPages=draw_page)
