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
from openpyxl.styles import Font, PatternFill
from rest_framework.exceptions import ValidationError

from config.public_ids import encode_api_ids
from .report_services import entry_report, public_filters, report_entries, summary

ENTRY_COLUMNS = [
    "id", "module", "department_id", "department_name", "unit_id", "unit_name",
    "scheme_id", "scheme_name", "category", "project_id", "project_reference",
    "period_id", "period_name", "period_start", "period_end", "as_of_date",
    "form_version_id", "version_number", "revision", "created_by", "created_by_username",
    "updated_by", "updated_by_username", "created_at", "updated_at",
    "parameter_count", "reported_parameter_count",
]
PARAMETER_COLUMNS = ["field_id", "key", "label", "data_type", "unit", "required", "measurement_basis", "value", "value_label", "value_status", "value_rupees", "value_crore", "display_unit"]
ILLEGAL_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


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
        cell.font = Font(name="Arial", bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="17365D")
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
        self.sheet.append([excel_cell(self.sheet, label, True) for label in self.headers])
        self.rows = 1

    def append(self, values):
        if self.rows >= 1048576:
            self.new_sheet()
        self.sheet.append([excel_cell(self.sheet, value) for value in values])
        self.rows += 1


def export_report(entries, filters):
    file_type = filters["file_type"]
    output = SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b")
    workbook = None
    try:
        if file_type == "csv":
            wrapper = io.TextIOWrapper(output, encoding="utf-8-sig", newline="")
            writer = csv.writer(wrapper)
            writer.writerow(ENTRY_COLUMNS + PARAMETER_COLUMNS)
        else:
            workbook = Workbook(write_only=True)
            overview = SheetWriter(workbook, "Overview", ["Metric / filter", "Value"])
            overview.append(["Generated at", timezone.now().isoformat()])
            for key, value in summary(entries, {})["totals"].items():
                overview.append([key, value])
            for key, value in public_filters(filters).items():
                overview.append(["Filter: " + key, value])
            overview.append(["Note", "Counts refer to saved reports. Indicator values are not summed across periods or schemes."])
            entry_sheet = SheetWriter(workbook, "Entries", ENTRY_COLUMNS)
            value_sheet = SheetWriter(workbook, "Parameter values", ENTRY_COLUMNS + PARAMETER_COLUMNS)
        for entry in report_entries(entries).iterator(chunk_size=200):
            report = encode_api_ids(entry_report(entry))
            metadata = [report[key] for key in ENTRY_COLUMNS]
            if file_type == "xlsx":
                entry_sheet.append(metadata)
            for parameter in report["parameters"] or [None]:
                values = [parameter.get(key) for key in PARAMETER_COLUMNS] if parameter else [None] * len(PARAMETER_COLUMNS)
                if parameter:
                    values[PARAMETER_COLUMNS.index("value")] = typed_parameter(parameter)
                    for column in ("value_rupees", "value_crore"):
                        if parameter.get(column) is not None:
                            values[PARAMETER_COLUMNS.index(column)] = Decimal(parameter[column])
                if file_type == "csv":
                    writer.writerow([csv_cell(value) for value in metadata + values])
                else:
                    value_sheet.append(metadata + values)
        if file_type == "csv":
            wrapper.flush()
            wrapper.detach()
        else:
            workbook.save(output)
        output.seek(0)
        content_type = "text/csv; charset=utf-8" if file_type == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = f"monitoring-report-{timezone.localtime():%Y%m%d-%H%M%S}.{file_type}"
        return FileResponse(output, as_attachment=True, filename=filename, content_type=content_type)
    except Exception:
        if file_type == "csv" and 'wrapper' in locals() and not wrapper.closed:
            try:
                wrapper.detach()
            except ValueError:
                pass
        if workbook:
            for sheet in workbook.worksheets:
                if not sheet.closed:
                    sheet.close()
            workbook.close()
        output.close()
        raise
