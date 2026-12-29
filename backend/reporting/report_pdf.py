"""Printable monitoring reports grouped by saved entry."""

from dataclasses import dataclass
from datetime import date
from functools import cache
import os
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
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
    body = ParagraphStyle("ReportBody", fontName=font, fontSize=10, leading=15, textColor=ink, shaping=shaping)
    title = ParagraphStyle("SectionTitle", parent=body, fontSize=13, leading=19, textColor=green)
    metadata = ParagraphStyle("SectionMetadata", parent=body, fontSize=9, leading=13, textColor=muted)
    column = ParagraphStyle("ColumnHeading", parent=metadata, fontName="Helvetica-Bold", textColor=green, shaping=False)

    def cell(value, style=body):
        if value is None:
            return ""
        if isinstance(value, bool):
            value = "true" if value else "false"
        text = str(value).replace("\r\n", "\n").replace("\r", "\n")
        return Paragraph(escape(text).replace("\n", "<br/>"), style)

    document = SimpleDocTemplate(output, pagesize=A4, title="Scheme Monitoring Report",
                                 leftMargin=36, rightMargin=36, topMargin=101, bottomMargin=50)
    widths = [(document.width - 12) * fraction for fraction in (.58, .42)]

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

    contents = []
    for section in sections:
        data = [
            [cell(section.name, title), ""],
            [cell(f"Department: {section.department}", metadata), cell(f"Entered On: {section.entered_on}", metadata)],
            [cell("Input Parameter", column), cell("Reported Value", column)],
        ]
        data.extend([cell(label), cell(value)] for label, value in section.values)
        if not section.values:
            data.append([cell("No configured parameters", metadata), ""])
        table = LongTable(data, colWidths=widths, repeatRows=3, splitInRow=1, hAlign="LEFT", spaceAfter=17)
        table.setStyle(TableStyle([
            ("SPAN", (0, 0), (-1, 0)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("BACKGROUND", (0, 0), (-1, 1), colors.HexColor("#F0F6F2")),
            ("BACKGROUND", (0, 2), (-1, 2), colors.HexColor("#F8FAF8")),
            ("LINEABOVE", (0, 0), (-1, 0), 1.2, green),
            ("LINEBELOW", (0, 2), (-1, 2), .7, line),
            ("ROWBACKGROUNDS", (0, 3), (-1, -1), [colors.white, colors.HexColor("#F8FAF8")]),
            ("LINEBELOW", (0, 3), (-1, -1), .4, line),
        ]))
        contents.append(table)
    if not contents:
        contents.append(cell("No reports match the selected filters.", metadata))
    document.build(contents, onFirstPage=draw_page, onLaterPages=draw_page)
