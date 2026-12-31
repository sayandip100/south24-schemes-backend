"""Live, filtered reports from saved entries and their historical form versions."""

from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
import json

from django.db import connection, transaction
from django.db.models import Count, Exists, F, Max, Min, OuterRef, Prefetch, Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from config.public_ids import encode_api_ids, encrypt_id
from dynamic_forms.models import FormField
from .models import DataEntry, EntryValue
from .services import Conflict
from .money import monetary_values
from .row_fields import format_rows
from .scheme_areas import excluded_area_fields

VALUE_COLUMNS = {
    "INTEGER": "integer_value", "DECIMAL": "decimal_value", "TEXT": "text_value",
    "SELECT": "text_value", "DATE": "date_value", "BOOLEAN": "boolean_value", "ROWS": "text_value",
}


@contextmanager
def report_snapshot():
    nested = connection.in_atomic_block
    with transaction.atomic():
        if connection.vendor == "postgresql" and not nested:
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        yield


def filtered_entries(filters, module=None):
    filters = dict(filters)
    filters.pop("page", None)
    filters.pop("file_type", None)
    filters.pop("group_by", None)
    requested_module = filters.pop("module", None)
    if module and requested_module and module != requested_module:
        raise ValidationError({"module": "Module does not match this report endpoint."})
    module = module or requested_module
    has_scheme_filter = "scheme_id" in filters or "category" in filters
    has_work_filter = "project_id" in filters or "physical_status" in filters
    if (module == "SCHEMES" and has_work_filter) or (module == "MAJOR_WORKS" and has_scheme_filter) or (has_scheme_filter and has_work_filter):
        raise ValidationError("Scheme and Major Works filters cannot be combined.")
    entries = DataEntry.objects.all()
    if module == "SCHEMES":
        entries = entries.filter(scheme__isnull=False)
    elif module == "MAJOR_WORKS":
        entries = entries.filter(project__isnull=False)
    mapping = {"department_id": "unit__department_id", "category": "scheme__category", "date_from": "as_of_date__gte", "date_to": "as_of_date__lte"}
    status = filters.pop("physical_status", None)
    status_key = filters.pop("status_field_key", "physical_status")
    for key, value in filters.items():
        entries = entries.filter(**{mapping.get(key, key): value})
    if status is not None:
        statuses = EntryValue.objects.filter(
            entry_id=OuterRef("pk"), field__key=status_key, field__data_type="SELECT",
            field__version_id=F("entry__form_version_id"), text_value=status,
        )
        entries = entries.filter(project__isnull=False).filter(Exists(statuses))
    return entries


def report_entries(entries):
    return entries.select_related(
        "unit__department", "scheme", "project", "period", "form_version__template",
        "created_by", "updated_by",
    ).prefetch_related(
        Prefetch("form_version__fields", queryset=FormField.objects.order_by("display_order", "id")),
        "values",
    ).order_by("unit__department__name", "unit__name", "period__start_date", "id")


def scalar_value(value):
    if isinstance(value, (date, datetime, Decimal)):
        return str(value)
    return value


def report_parameters(entry):
    fields = list(entry.form_version.fields.all())
    answers = {answer.field_id: answer for answer in entry.values.all()}
    if set(answers) - {field.pk for field in fields}:
        raise Conflict("Saved answers do not match their historical form version. Resolve the data inconsistency before reporting.")
    parameters = []
    excluded = excluded_area_fields(entry.scheme.code) if entry.area else set()
    for field in fields:
        if field.key in excluded:
            continue
        answer = answers.get(field.pk)
        value = getattr(answer, VALUE_COLUMNS[field.data_type]) if answer else None
        if answer is not None and value is None:
            raise Conflict("A saved answer has an incompatible value type.")
        label = None
        if field.data_type == "ROWS" and answer:
            value = json.loads(value)
            label = format_rows(field, value)
        if field.data_type == "SELECT" and answer:
            label = next((item.get("label") for item in field.options if item.get("value") == value), None)
        parameters.append({
            "field_id": field.pk, "key": field.key, "label": field.label,
            "data_type": field.data_type, "unit": field.unit, "required": field.required,
            "measurement_basis": field.measurement_basis, "display_order": field.display_order,
            "value": scalar_value(value), "value_label": label,
            "value_status": "REPORTED" if answer is not None else "NOT_REPORTED",
            **({"row_rules": field.validation_rules} if field.data_type == "ROWS" else {}),
            **monetary_values(field, value),
        })
    return parameters


def entry_report(entry):
    parameters = report_parameters(entry)
    return {
        "id": encrypt_id(entry.pk, "entry"), "module": "SCHEMES" if entry.scheme_id else "MAJOR_WORKS",
        "department_id": entry.unit.department_id, "department_name": entry.unit.department.name,
        "unit_id": entry.unit_id, "unit_name": entry.unit.name,
        "scheme_id": entry.scheme_id, "scheme_name": entry.scheme.name if entry.scheme_id else None,
        "category": entry.scheme.category if entry.scheme_id else None,
        "project_id": entry.project_id, "project_reference": str(entry.project.reference_code) if entry.project_id else None,
        "period_id": entry.period_id, "period_name": entry.period.name,
        "period_start": entry.period.start_date, "period_end": entry.period.end_date,
        "as_of_date": entry.as_of_date, "area": entry.area, "form_version_id": entry.form_version_id,
        "version_number": entry.form_version.version_number, "revision": entry.revision,
        "created_by": entry.created_by_id, "created_by_username": entry.created_by.username,
        "updated_by": entry.updated_by_id, "updated_by_username": entry.updated_by.username,
        "created_at": entry.created_at, "updated_at": entry.updated_at,
        "parameter_count": len(parameters), "reported_parameter_count": sum(p["value_status"] == "REPORTED" for p in parameters),
        "parameters": parameters,
    }


def physical_status_breakdown(entries, filters):
    """Count one saved status per Major Works report using its historical form."""
    works = entries.filter(project__isnull=False)
    keys = [filters["status_field_key"]] if filters.get("status_field_key") else ["physical_status", "status"]
    fields = FormField.objects.filter(
        version_id__in=works.values("form_version_id"), key__in=keys, data_type="SELECT",
    ).values("id", "version_id", "key", "options")
    # Prefer the canonical field if an older form also contains a generic status.
    by_version = {}
    for field in sorted(fields, key=lambda field: (keys.index(field["key"]), field["id"])):
        by_version.setdefault(field["version_id"], field)
    definitions = {field["id"]: field for field in by_version.values()}
    answers = EntryValue.objects.filter(
        entry__in=works, field_id__in=definitions,
        field__version_id=F("entry__form_version_id"),
    ).exclude(text_value__isnull=True).exclude(text_value="").order_by().values(
        "field_id", "text_value",
    ).annotate(report_count=Count("entry_id", distinct=True))
    buckets = {}
    reported = 0
    for answer in answers:
        value = answer["text_value"]
        options = definitions[answer["field_id"]]["options"]
        label = next((option.get("label") for option in options if option.get("value") == value), None) or value
        # Retain historical labels when the same stored value was renamed.
        bucket = buckets.setdefault((value, label), {"status": value, "label": label, "report_count": 0})
        bucket["report_count"] += answer["report_count"]
        reported += answer["report_count"]
    missing = works.count() - reported
    rows = sorted(buckets.values(), key=lambda row: (row["label"], row["status"]))
    if missing:
        rows.append({"status": "NOT_REPORTED", "label": "Not reported", "report_count": missing})
    return rows


def summary(entries, filters):
    totals = entries.aggregate(
        entry_count=Count("pk"), department_count=Count("unit__department_id", distinct=True),
        unit_count=Count("unit_id", distinct=True), scheme_count=Count("scheme_id", distinct=True),
        projects_with_reports=Count("project_id", distinct=True), period_count=Count("period_id", distinct=True),
        first_as_of_date=Min("as_of_date"), last_as_of_date=Max("as_of_date"),
    )
    totals["scheme_report_count"] = entries.filter(scheme__isnull=False).count()
    totals["major_works_report_count"] = entries.filter(project__isnull=False).count()
    expected = entries.annotate(parameter_total=Count("form_version__fields")).aggregate(total=Sum("parameter_total"))["total"] or 0
    matching = EntryValue.objects.filter(entry__in=entries, field__version_id=F("entry__form_version_id"))
    totals["expected_parameter_values"] = expected
    totals["reported_parameter_values"] = matching.count()
    totals["not_reported_parameter_values"] = expected - totals["reported_parameter_values"]
    totals["unmatched_answer_count"] = EntryValue.objects.filter(entry__in=entries).exclude(field__version_id=F("entry__form_version_id")).count()
    grouped = entries.order_by().values("unit__department_id", "unit__department__name").annotate(
        report_count=Count("pk"), unit_count=Count("unit_id", distinct=True),
        scheme_count=Count("scheme_id", distinct=True), projects_with_reports=Count("project_id", distinct=True),
    ).order_by("unit__department__name")
    return {
        "generated_at": timezone.now(), "filters": filters,
        "totals": totals,
        "by_department": [{
            "department_id": row["unit__department_id"], "department_name": row["unit__department__name"],
            **{key: row[key] for key in ("report_count", "unit_count", "scheme_count", "projects_with_reports")},
        } for row in grouped],
        "by_scheme": [{
            "scheme_id": row["scheme_id"], "scheme_name": row["scheme__name"],
            "scheme_code": row["scheme__code"], "report_count": row["report_count"],
        } for row in entries.filter(scheme__isnull=False).order_by().values(
            "scheme_id", "scheme__name", "scheme__code",
        ).annotate(report_count=Count("pk")).order_by("-report_count", "scheme__name", "scheme_id")],
        "by_period": [{
            "period_id": row["period_id"], "period_name": row["period__name"],
            "report_count": row["report_count"],
        } for row in entries.order_by().values(
            "period_id", "period__name", "period__start_date",
        ).annotate(report_count=Count("pk")).order_by("period__start_date", "period_id")],
        "by_physical_status": physical_status_breakdown(entries, filters),
        "aggregation_note": "Counts refer to saved reports. Indicator values are not summed across periods or schemes.",
    }


def public_filters(filters):
    return encode_api_ids({key: scalar_value(value) for key, value in filters.items() if key not in {"page", "file_type"}})
