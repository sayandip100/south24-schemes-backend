"""Printable version of the compact monitoring export."""

from functools import cache
import os
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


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


def write_pdf(output, headers, rows):
    font, shaping = pdf_fonts()
    body = ParagraphStyle("ReportBody", fontName=font, fontSize=9, leading=14, shaping=shaping)
    header = ParagraphStyle("ReportHeader", parent=body, fontName="Helvetica-Bold",
                            textColor=colors.white, shaping=False)

    def cell(value, style=body):
        if value is None:
            return ""
        if isinstance(value, bool):
            value = "true" if value else "false"
        text = str(value).replace("\r\n", "\n").replace("\r", "\n")
        return Paragraph(escape(text).replace("\n", "<br/>"), style)

    document = SimpleDocTemplate(output, pagesize=landscape(A4),
                                 leftMargin=30, rightMargin=30, topMargin=58, bottomMargin=32)
    widths = [(document.width - 12) * fraction for fraction in (.17, .20, .24, .28, .11)]
    padding = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
    ]
    heading = Table([[cell(title, header) for title in headers]], colWidths=widths)
    heading.setStyle(TableStyle([*padding, ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17365D"))]))

    def draw_heading(canvas, doc):
        heading.wrap(doc.width, doc.height)
        heading.drawOn(canvas, doc.leftMargin + 6, doc.pagesize[1] - doc.topMargin - 6)

    data = [[cell(value) for value in row] for row in rows]
    if data:
        table = LongTable(data, colWidths=widths, splitInRow=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            *padding,
            ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, colors.HexColor("#EFF6FA")]),
        ]))
        contents = [table]
    else:
        contents = [Spacer(1, 1)]
    document.build(contents, onFirstPage=draw_heading, onLaterPages=draw_heading)
