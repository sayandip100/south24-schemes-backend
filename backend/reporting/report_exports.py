"""Temporary, permission-checked report downloads; no persistent export files."""
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import io
import re
from tempfile import SpooledTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

from django.db.models import Case, Value, When
from django.http import FileResponse
from django.utils import timezone
from django.utils.text import slugify
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.utils import get_column_letter
from openpyxl.workbook.child import INVALID_TITLE_REGEX
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from rest_framework.exceptions import ValidationError

from dynamic_forms.models import FormField
from .report_pdf import write_pdf
from .report_services import report_entries, report_parameters
from .scheme_areas import excluded_area_fields

HEADERS = ("Department", "Scheme / Project", "Entered On")
CONTENT_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
    "zip": "application/zip",
}
ILLEGAL_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
EXCEL_HEADER_FONT = Font(name="Arial", size=10, bold=True, color="FFFFFF")
EXCEL_HEADER_FILL = PatternFill("solid", fgColor="2F6950")
EXCEL_HEADER_BORDER = Border(bottom=Side(style="medium", color="E87524"))
EXCEL_HEADER_ALIGNMENT = Alignment(vertical="center", wrap_text=True, indent=1)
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
        title = unique_name(title, {name.casefold() for name in self.workbook.sheetnames}, 31)
        self.sheet = self.workbook.create_sheet(title)
        self.sheet.freeze_panes = "D2"
        self.sheet.sheet_view.showGridLines = False
        height = max(32, min(180, max((len(str(label)) for label in self.headers), default=0) // 28 * 14 + 22))
        self.sheet.row_dimensions[1].height = height
        for index, label in enumerate(self.headers, 1):
            width = (31, 42, 17)[index - 1] if index <= len(HEADERS) else min(48, max(22, len(label) + 2))
            self.sheet.column_dimensions[get_column_letter(index)].width = width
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
        self.sheet.auto_filter.ref = f"A1:{get_column_letter(len(self.headers))}{self.rows}"


@dataclass(frozen=True)
class ReportColumn:
    key: str
    label: str
    data_type: str
    unit: str
    measurement_basis: str

    @classmethod
    def from_parameter(cls, parameter):
        return cls(*(parameter[name] for name in ("key", "label", "data_type", "unit", "measurement_basis")))


def parameter_columns(entries):
    # Discover applicable historical fields without reading report values twice.
    layouts = entries.order_by().annotate(
        has_area=Case(When(area="", then=Value(False)), default=Value(True))
    ).values_list("form_version_id", "scheme__code", "has_area").distinct()
    allowed = defaultdict(list)
    for version_id, scheme_code, has_area in layouts:
        allowed[version_id].append(excluded_area_fields(scheme_code) if has_area else set())
    fields = FormField.objects.filter(version_id__in=allowed).order_by("version_id", "display_order", "id")
    return list(dict.fromkeys(
        ReportColumn(field.key, field.label, field.data_type, field.unit, field.measurement_basis)
        for field in fields if any(field.key not in excluded for excluded in allowed[field.version_id])
    ))


def column_headings(columns):
    counts = Counter(column.label for column in columns)
    used = set(HEADERS)
    headings = {}
    for column in columns:
        label = column.label
        if counts[label] > 1 or label in used:
            label = f"{label} [{column.key}]"
        base = label
        next_number = 2
        while label in used:
            label = f"{base} ({next_number})"
            next_number += 1
        used.add(label)
        headings[column] = label
    return headings


def report_records(entries):
    for entry in report_entries(entries).iterator(chunk_size=200):
        department = entry.unit.department.name
        name = entry.scheme.name if entry.scheme_id else entry.project.name or "Major Works"
        if entry.area:
            name = f"{name} ({entry.area})"
        entered_on = timezone.localdate(entry.created_at, timezone.get_default_timezone())
        values = {}
        for parameter in report_parameters(entry):
            value = typed_parameter(parameter)
            if parameter["value_crore"] is not None:
                value = f'{parameter["value_crore"]} crore ({parameter["value_rupees"]} INR)'
            elif parameter["value_label"] is not None:
                value = parameter["value_label"]
            values[ReportColumn.from_parameter(parameter)] = value
        yield (department, name, entered_on), values


def report_rows(records, columns):
    for metadata, values in records:
        yield (*metadata, *(values.get(column) for column in columns))


def pdf_tables(records, group_name=""):
    groups = defaultdict(list)
    for metadata, values in records:
        columns = tuple(values)
        groups[columns].append((metadata, values))
    for columns, group in groups.items():
        headings = column_headings(columns)
        for start in range(0, max(1, len(columns)), 6):
            band = columns[start:start + 6]
            band_title = f"Parameters {start + 1}–{start + len(band)} of {len(columns)}" if len(columns) > 6 else ""
            title = " · ".join(part for part in (group_name, band_title) if part)
            yield title, (*HEADERS, *(headings[column] for column in band)), report_rows(group, band)


def write_csv(output, headings, rows):
    wrapper = io.TextIOWrapper(output, encoding="utf-8-sig", newline="")
    try:
        writer = csv.writer(wrapper, quoting=csv.QUOTE_ALL)
        writer.writerow(headings)
        writer.writerows([csv_cell(value) for value in row] for row in rows)
        wrapper.flush()
    finally:
        wrapper.detach()


def unique_name(base, used, limit):
    name = base[:limit]
    index = 2
    while name.casefold() in used:
        suffix = f" ({index})"
        name = base[:limit - len(suffix)] + suffix
        index += 1
    used.add(name.casefold())
    return name


def grouped_entries(entries):
    groups = entries.order_by("scheme__name", "project__name", "scheme_id", "project_id").values_list(
        "scheme_id", "scheme__name", "project_id", "project__name",
    ).distinct()
    for scheme_id, scheme_name, project_id, project_name in groups.iterator(chunk_size=200):
        if scheme_id is not None:
            yield scheme_name, entries.filter(scheme_id=scheme_id)
        else:
            yield project_name or "Major Works", entries.filter(project_id=project_id)


def spreadsheet_table(name, entries):
    columns = parameter_columns(entries)
    headings = (*HEADERS, *column_headings(columns).values())
    return name, headings, report_rows(report_records(entries), columns)


def write_csv_archive(output, tables):
    used = set()
    with ZipFile(output, "w", compression=ZIP_DEFLATED, allowZip64=True) as archive:
        for name, headings, rows in tables:
            stem = unique_name(slugify(name, allow_unicode=True) or "report", used, 120)
            with archive.open(f"{stem}.csv", "w", force_zip64=True) as member:
                write_csv(member, headings, rows)


def write_excel(output, tables):
    workbook = Workbook(write_only=True)
    try:
        for title, headings, rows in tables:
            if len(headings) > 16384:
                raise ValidationError("Excel supports up to 16,384 columns. Filter the reports or download CSV.")
            title = INVALID_TITLE_REGEX.sub(" ", title).strip(" '\t") or "Report"
            writer = SheetWriter(workbook, title, headings)
            for row in rows:
                writer.append(row)
            writer.set_filter_range()
        workbook.save(output)
    finally:
        for sheet in workbook.worksheets:
            if not sheet.closed:
                sheet.close()
        workbook.close()


def grouped_tables(entries):
    groups = False
    for name, group in grouped_entries(entries):
        groups = True
        yield spreadsheet_table(name, group)
    if not groups:
        yield "No reports", HEADERS, ()


def grouped_pdf_tables(entries):
    for name, group in grouped_entries(entries):
        yield from pdf_tables(report_records(group), name)


def export_report(entries, filters):
    file_type = filters["file_type"]
    grouped = filters.get("group_by") == "scheme"
    extension = "zip" if grouped and file_type == "csv" else file_type
    output = SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b")
    try:
        if file_type == "pdf":
            tables = grouped_pdf_tables(entries) if grouped else pdf_tables(report_records(entries))
            write_pdf(output, tables)
        elif grouped:
            writer = write_csv_archive if file_type == "csv" else write_excel
            writer(output, grouped_tables(entries))
        else:
            table = spreadsheet_table("Report", entries)
            if file_type == "csv":
                write_csv(output, *table[1:])
            else:
                write_excel(output, [table])
        output.seek(0)
        suffix = "-scheme-wise" if grouped else ""
        filename = f"monitoring-report{suffix}-{timezone.localtime():%Y%m%d-%H%M%S}.{extension}"
        return FileResponse(output, as_attachment=True, filename=filename, content_type=CONTENT_TYPES[extension])
    except Exception:
        output.close()
        raise
