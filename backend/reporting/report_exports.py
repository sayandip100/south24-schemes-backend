"""Temporary, permission-checked report downloads; no persistent export files."""
import csv
from datetime import date, datetime
from decimal import Decimal
import io
import re
from tempfile import SpooledTemporaryFile

from django.http import FileResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from rest_framework.exceptions import ValidationError

from .report_pdf import ReportSection, write_pdf
from .report_services import report_entries, report_parameters
from .row_fields import export_cells

HEADERS = ("Department", "Scheme Name", "Input Parameter", "Value", "Entered On")
CONTENT_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}
ILLEGAL_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
EXCEL_HEADER_FONT = Font(name="Arial", size=10, bold=True, color="FFFFFF")
EXCEL_HEADER_FILL = PatternFill("solid", fgColor="2F6950")
EXCEL_HEADER_BORDER = Border(bottom=Side(style="medium", color="E87524"))
EXCEL_HEADER_ALIGNMENT = Alignment(vertical="center", indent=1)
EXCEL_BODY_FONT = Font(name="Arial", size=10, color="26332D")
EXCEL_BODY_ALIGNMENT = Alignment(vertical="top", wrap_text=True)
EXCEL_BANDED_FILL = PatternFill("solid", fgColor="F0F6F2")


def csv_cell(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return str(value)


def typed_parameter(parameter):
    value = parameter["value"]
    if value is None:
        return None
    if parameter["data_type"] == "DECIMAL":
        return Decimal(value)
    if parameter["data_type"] == "DATE":
        return date.fromisoformat(value)
    return value


def excel_cell(sheet, value, header=False):
    # Excel cannot represent more than 15 significant numeric digits exactly.
    if isinstance(value, (int, Decimal)) and not isinstance(value, bool):
        digits = len(str(abs(value)).replace(".", "").lstrip("0"))
        if digits > 15:
            value = str(value)
    if isinstance(value, datetime):
        value = value.isoformat()
    if isinstance(value, str):
        if ILLEGAL_XML.search(value) or len(value.encode("utf-16-le")) // 2 > 32767:
            raise ValidationError("A text value exceeds Excel's cell limits or contains unsupported characters. Export CSV to preserve this text.")
    cell = WriteOnlyCell(sheet, value=value)
    if isinstance(value, str):
        cell.data_type = "s"  # Never interpret user text as an Excel formula.
    if header:
        cell.font = EXCEL_HEADER_FONT
        cell.fill = EXCEL_HEADER_FILL
        cell.border = EXCEL_HEADER_BORDER
        cell.alignment = EXCEL_HEADER_ALIGNMENT
    else:
        cell.font = EXCEL_BODY_FONT
        cell.alignment = EXCEL_BODY_ALIGNMENT
        if isinstance(value, date):
            cell.number_format = "yyyy-mm-dd"
    return cell


class SheetWriter:
    def __init__(self, workbook, title, headers):
        self.workbook, self.title, self.headers = workbook, title, headers
        self.part = 0
        self.new_sheet()

    def new_sheet(self):
        self.part += 1
        title = self.title if self.part == 1 else f"{self.title} {self.part}"
        self.sheet = self.workbook.create_sheet(title)
        self.sheet.freeze_panes = "A2"
        self.sheet.sheet_view.showGridLines = False
        self.sheet.row_dimensions[1].height = 25
        for column, width in zip("ABCDE", (31, 42, 55, 48, 17)):
            self.sheet.column_dimensions[column].width = width
        self.sheet.append([excel_cell(self.sheet, label, True) for label in self.headers])
        self.rows = 1

    def append(self, values):
        if self.rows >= 1048576:
            self.set_filter_range()
            self.new_sheet()
        cells = [excel_cell(self.sheet, value) for value in values]
        if self.rows % 2:
            for cell in cells:
                cell.fill = EXCEL_BANDED_FILL
        self.sheet.append(cells)
        self.rows += 1

    def set_filter_range(self):
        self.sheet.auto_filter.ref = f"A1:E{self.rows}"


def report_sections(entries):
    for entry in report_entries(entries).iterator(chunk_size=200):
        department = entry.unit.department.name
        name = entry.scheme.name if entry.scheme_id else entry.project.name or "Major Works"
        if entry.area:
            name = f"{name} ({entry.area})"
        entered_on = timezone.localdate(entry.created_at, timezone.get_default_timezone())
        values = []
        for parameter in report_parameters(entry):
            if parameter["data_type"] == "ROWS" and parameter["value"]:
                values.extend(export_cells(parameter["label"], parameter["row_rules"], parameter["value"]))
                continue
            value = typed_parameter(parameter)
            if parameter["value_crore"] is not None:
                value = f'{parameter["value_crore"]} crore ({parameter["value_rupees"]} INR)'
            elif parameter["value_label"] is not None:
                value = parameter["value_label"]
            values.append((parameter["label"], value))
        yield ReportSection(department, name, entered_on, values)


def report_rows(sections):
    for section in sections:
        for label, value in section.values or [(None, None)]:
            yield section.department, section.name, label, value, section.entered_on


def write_csv(output, rows):
    wrapper = io.TextIOWrapper(output, encoding="utf-8-sig", newline="")
    try:
        writer = csv.writer(wrapper, quoting=csv.QUOTE_ALL)
        writer.writerow(HEADERS)
        writer.writerows([csv_cell(value) for value in row] for row in rows)
        wrapper.flush()
    finally:
        wrapper.detach()


def write_excel(output, rows):
    workbook = Workbook(write_only=True)
    writer = SheetWriter(workbook, "Report", HEADERS)
    try:
        for row in rows:
            writer.append(row)
        writer.set_filter_range()
        workbook.save(output)
    finally:
        for sheet in workbook.worksheets:
            if not sheet.closed:
                sheet.close()
        workbook.close()


def export_report(entries, filters):
    file_type = filters["file_type"]
    output = SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b")
    try:
        sections = report_sections(entries)
        if file_type == "csv":
            write_csv(output, report_rows(sections))
        elif file_type == "xlsx":
            write_excel(output, report_rows(sections))
        else:
            write_pdf(output, sections)
        output.seek(0)
        filename = f"monitoring-report-{timezone.localtime():%Y%m%d-%H%M%S}.{file_type}"
        return FileResponse(output, as_attachment=True, filename=filename, content_type=CONTENT_TYPES[file_type])
    except Exception:
        output.close()
        raise
