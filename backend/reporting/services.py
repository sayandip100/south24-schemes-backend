from config.public_ids import encrypt_id
"""Assignment-scoped reads and atomic, validated entry writes."""

from datetime import date
from decimal import Decimal, InvalidOperation
import json
import logging

from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError

from dynamic_forms.models import FormField, FormTemplate, FormVersion
from organizations.models import OrganizationalUnit
from organizations.reporting_areas import AREA_CHOICES
from schemes.models import Scheme
from .models import DataEntry, EntryValue, MajorWorkProject, ReportingPeriod

from .money import monetary_metadata, monetary_values
from .row_fields import format_rows, row_columns, validate_row_schema, validate_rows
from .scheme_areas import AREA_SCHEME_CODES, excluded_area_fields

logger = logging.getLogger(__name__)


class Conflict(APIException):
    status_code = 409
    default_detail = "The request conflicts with the current record."


def assigned_units(user, module):
    return OrganizationalUnit.objects.filter(
        is_active=True, department__is_active=True,
        user_assignments__user=user, user_assignments__module=module,
    ).distinct()


def require_module(user, module):
    if not assigned_units(user, module).exists():
        raise PermissionDenied("You do not have an active assignment for this module.")


def resolve_unit(user, module, unit_id=None, department_id=None):
    units = assigned_units(user, module)
    if department_id is not None:
        units = units.filter(department_id=department_id)
    if unit_id is not None:
        return get_object_or_404(units, pk=unit_id)
    available = list(units[:2])
    if not available:
        raise PermissionDenied("No matching unit assignment.")
    if len(available) != 1:
        raise ValidationError({"unit_id": "Specify a unit when multiple assignments are available."})
    return available[0]


def assigned_schemes(user):
    return Scheme.objects.filter(
        is_active=True, department__is_active=True,
        department_id__in=assigned_units(user, "SCHEMES").values("department_id"),
    ).select_related("department")


def user_entries(user):
    return DataEntry.objects.filter(
        Q(scheme__isnull=False, unit_id__in=assigned_units(user, "SCHEMES").values("pk"))
        | Q(project__isnull=False, unit_id__in=assigned_units(user, "MAJOR_WORKS").values("pk"))
    ).select_related("period", "form_version__template").prefetch_related("values__field")


def form_version_for(template):
    if not template.is_active:
        raise NotFound("This form is unavailable.")
    version = template.versions.filter(status="ACTIVE").first()
    if version is None:
        version = template.versions.filter(status="DRAFT").first()
    if version is None:
        raise Conflict("No active or draft form version is available.")
    return version


def form_fields_cache_key(version):
    signature = version.fields.aggregate(count=Count("id"), latest=Max("updated_at"))
    latest = signature["latest"].isoformat() if signature["latest"] else "empty"
    return f"form-fields:v1:{version.pk}:{signature['count']}:{latest}"


def invalidate_form_fields(version, previous_key):
    keys = {previous_key}
    if version is not None:
        keys.add(form_fields_cache_key(version))

    def evict():
        try:
            cache.delete_many(list(keys))
        except Exception:
            logger.warning("Form metadata cache unavailable during invalidation.")

    transaction.on_commit(evict)


def form_definition(version, *, area_scoped=False):
    # Check access before calling. Cache only shared field metadata, never answers.
    key = form_fields_cache_key(version)
    fields = None
    try:
        fields = cache.get(key)
    except Exception:
        logger.warning("Form metadata cache unavailable; reading database.")
    if fields is None:
        fields = list(version.fields.values(
            "id", "key", "label", "data_type", "unit", "required", "display_order",
            "help_text", "options", "validation_rules", "measurement_basis",
        ))
        try:
            cache.set(key, fields, timeout=300)
        except Exception:
            logger.warning("Form metadata cache unavailable; skipping cache write.")
    can_create = version.status == "ACTIVE" and version.template.is_active
    if can_create and version.template.scheme_id:
        can_create = version.template.scheme.is_active and version.template.scheme.department.is_active
    excluded = excluded_area_fields(version.template.scheme.code) if area_scoped else set()
    return {
        "template_id": version.template_id, "name": version.template.name,
        "kind": version.template.kind, "scheme_id": version.template.scheme_id,
        "form_version_id": version.pk, "version_number": version.version_number,
        "status": version.status,
        "can_create_entries": can_create,
        "fields": [{**field, **monetary_metadata(field)} for field in fields if field["key"] not in excluded],
    }


def entry_data(entry):
    columns = {
        "INTEGER": "integer_value", "DECIMAL": "decimal_value", "TEXT": "text_value",
        "SELECT": "text_value", "DATE": "date_value", "BOOLEAN": "boolean_value", "ROWS": "text_value",
    }
    answers = []
    for answer in entry.values.all():
        value = getattr(answer, columns[answer.field.data_type])
        if answer.field.data_type == "ROWS":
            value = json.loads(value)
            answers.append({
                "field_id": answer.field_id, "key": answer.field.key, "value": value,
                "value_label": format_rows(answer.field, value),
            })
            continue
        if isinstance(value, (date, Decimal)):
            value = str(value)
        answers.append({"field_id": answer.field_id, "key": answer.field.key, "value": value, **monetary_values(answer.field, value)})
    return {
        "id": entry.pk, "unit_id": entry.unit_id, "scheme_id": entry.scheme_id,
        "project_id": entry.project_id, "form_version_id": entry.form_version_id,
        "period_id": entry.period_id, "as_of_date": entry.as_of_date, "area": entry.area,
        "revision": entry.revision, "created_by": entry.created_by_id,
        "updated_by": entry.updated_by_id, "created_at": entry.created_at,
        "updated_at": entry.updated_at, "values": sorted(answers, key=lambda item: item["field_id"]),
    }


def project_data(project):
    return {
        "id": project.pk, "name": project.name, "reference_code": str(project.reference_code),
        "unit_id": project.unit_id, "is_active": project.is_active,
        "created_at": project.created_at,
    }


def validate_configuration(field):
    identifier = f"Field {encrypt_id(field.pk, 'field')}" if field.pk else "New field"
    rules = field.validation_rules
    if not isinstance(rules, dict):
        raise Conflict(f"{identifier} has invalid validation configuration.")
    allowed = {
        "INTEGER": {"min", "max"},
        "DECIMAL": {"min", "max", "decimal_places"},
        "TEXT": {"min_length", "max_length"},
        "DATE": {"min_date", "max_date"},
        "SELECT": set(), "BOOLEAN": set(), "ROWS": {"columns", "identity", "max_rows", "rank_by"},
    }
    if field.data_type != "SELECT" and field.options:
        raise Conflict(f"{identifier} has dropdown options for a non-SELECT field.")
    if field.data_type not in allowed or set(rules) - allowed[field.data_type]:
        raise Conflict(f"{identifier} has unsupported validation rules.")
    try:
        if field.data_type == "ROWS":
            validate_row_schema(rules, validate_configuration, FormField)
            return
        for key in ("min", "max"):
            if key in rules and (isinstance(rules[key], bool) or not Decimal(str(rules[key])).is_finite()):
                raise ValueError
        if "min" in rules and "max" in rules and Decimal(str(rules["min"])) > Decimal(str(rules["max"])):
            raise ValueError
        for key in ("min_length", "max_length", "decimal_places"):
            if key in rules and (type(rules[key]) is not int or rules[key] < 0):
                raise ValueError
        if rules.get("decimal_places", 0) > 4:
            raise ValueError
        if rules.get("min_length", 0) > rules.get("max_length", 50000):
            raise ValueError
        for key in ("min_date", "max_date"):
            if key in rules:
                date.fromisoformat(rules[key])
        if "min_date" in rules and "max_date" in rules and rules["min_date"] > rules["max_date"]:
            raise ValueError
        if field.data_type == "SELECT":
            if not isinstance(field.options, list) or not field.options:
                raise ValueError
            if any(not isinstance(item, dict) or set(item) != {"value", "label"} or not isinstance(item["label"], str) or not item["label"].strip() for item in field.options):
                raise ValueError
            codes = [item["value"] for item in field.options]
            if any(not isinstance(value, str) or not value for value in codes) or len(set(codes)) != len(codes):
                raise ValueError
    except (ValueError, TypeError, KeyError, InvalidOperation):
        raise Conflict(f"{identifier} has invalid validation configuration.")


def typed_value(field, value):
    validate_configuration(field)
    rules = field.validation_rules
    kind = field.data_type
    if kind == "ROWS":
        columns = row_columns(field.validation_rules, FormField)
        rows = validate_rows(field, value, columns, typed_value)
        return {"text_value": json.dumps(rows, ensure_ascii=True, separators=(",", ":"))}
    if kind == "INTEGER":
        if type(value) is not int or not -(2**63) <= value < 2**63:
            raise ValidationError("Enter a whole number within the supported range.")
        column = "integer_value"
    elif kind == "DECIMAL":
        if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
            raise ValidationError("Enter a decimal number.")
        try:
            number = Decimal(str(value))
            if not number.is_finite():
                raise InvalidOperation
            value = number.normalize()
        except (InvalidOperation, ValueError):
            raise ValidationError("Enter a finite decimal number.")
        value = serializers.DecimalField(
            max_digits=20, decimal_places=rules.get("decimal_places", 4)
        ).run_validation(value)
        # Validate again against the actual database column's capacity.
        serializers.DecimalField(max_digits=20, decimal_places=4).run_validation(value)
        column = "decimal_value"
    elif kind == "TEXT":
        if not isinstance(value, str):
            raise ValidationError("Enter text.")
        if len(value) < rules.get("min_length", 0) or len(value) > rules.get("max_length", 50000):
            raise ValidationError("Text length does not match the configured limits.")
        if field.required and not value.strip():
            raise ValidationError("This field is required.")
        column = "text_value"
    elif kind == "SELECT":
        if not isinstance(value, str) or value not in [item["value"] for item in field.options]:
            raise ValidationError("Choose a configured option value.")
        column = "text_value"
    elif kind == "DATE":
        if not isinstance(value, str):
            raise ValidationError("Enter a date as YYYY-MM-DD.")
        value = serializers.DateField(input_formats=["%Y-%m-%d"]).run_validation(value)
        if "min_date" in rules and value < date.fromisoformat(rules["min_date"]):
            raise ValidationError("Date is before the configured minimum.")
        if "max_date" in rules and value > date.fromisoformat(rules["max_date"]):
            raise ValidationError("Date is after the configured maximum.")
        column = "date_value"
    elif kind == "BOOLEAN":
        if type(value) is not bool:
            raise ValidationError("Enter true or false.")
        column = "boolean_value"
    if kind in {"INTEGER", "DECIMAL"}:
        if "min" in rules and Decimal(value) < Decimal(str(rules["min"])):
            raise ValidationError("Value is below the configured minimum.")
        if "max" in rules and Decimal(value) > Decimal(str(rules["max"])):
            raise ValidationError("Value exceeds the configured maximum.")
    return {column: value}


def validated_answers(version, incoming, existing=None, *, excluded_fields=()):
    fields = {field.pk: field for field in version.fields.all() if field.key not in excluded_fields}
    if not fields:
        raise Conflict("The form has no configured fields.")
    merged = dict(existing or {})
    errors, seen = {}, set()
    for answer in incoming:
        field_id = answer["field_id"]
        if field_id in seen:
            errors[str(field_id)] = "Duplicate field_id."
        elif field_id not in fields:
            errors[str(field_id)] = "Field does not belong to this form version."
        else:
            merged[field_id] = answer["value"]
        seen.add(field_id)
    validated = []
    for field_id, field in fields.items():
        value = merged.get(field_id)
        if value is None:
            if field.required:
                errors[str(field_id)] = "This field is required."
            continue
        try:
            validated.append((field, typed_value(field, value)))
        except ValidationError as exc:
            errors[str(field_id)] = exc.detail
    if errors:
        raise ValidationError({"values": errors})
    return validated


def check_period(period, as_of_date):
    if not period.is_open:
        raise ValidationError({"period_id": "This reporting period is closed."})
    if not period.start_date <= as_of_date <= period.end_date:
        raise ValidationError({"as_of_date": "Date must fall within the reporting period."})


def replace_answers(entry, answers):
    objects = []
    for field, value in answers:
        obj = EntryValue(entry=entry, field=field, **value)
        obj.full_clean(validate_unique=False, validate_constraints=False)
        objects.append(obj)
    entry.values.all().delete()
    EntryValue.objects.bulk_create(objects)


def save_entry(user, payload, entry_id=None):
    try:
        with transaction.atomic():
            if entry_id is None:
                entry = prepare_new_entry(user, payload)
                incoming = payload["values"]
                existing = None
            else:
                entry = get_object_or_404(user_entries(user).select_for_update(of=("self",)), pk=entry_id)
                if payload["revision"] != entry.revision:
                    raise Conflict("This entry changed. Reload it and use the latest revision.")
                entry.as_of_date = payload.get("as_of_date", entry.as_of_date)
                entry.revision += 1
                if not entry.form_version.template.is_active:
                    raise Conflict("This form is inactive.")
                if entry.scheme_id and not entry.scheme.is_active:
                    raise Conflict("This scheme is inactive.")
                if entry.project_id and not entry.project.is_active:
                    raise Conflict("This project is inactive.")
                existing = {item["field_id"]: item["value"] for item in entry_data(entry)["values"]}
                incoming = payload.get("values", [])
            answers = validated_answers(
                entry.form_version, incoming, existing,
                excluded_fields=excluded_area_fields(entry.scheme.code) if entry.area else (),
            )
            # Serialize saves against period closing.
            period = ReportingPeriod.objects.select_for_update().get(pk=entry.period_id)
            check_period(period, entry.as_of_date)
            entry.updated_by = user
            entry.full_clean(validate_unique=False, validate_constraints=False)
            entry.save()
            replace_answers(entry, answers)
            return entry.pk
    except DjangoValidationError as exc:
        raise ValidationError(getattr(exc, "message_dict", {"values": exc.messages})) from exc
    except IntegrityError as exc:
        name = getattr(getattr(exc.__cause__, "diag", None), "constraint_name", "")
        if name in {"unique_scheme_entry_per_period", "unique_project_entry_per_period"} or "UNIQUE constraint failed: reporting_dataentry." in str(exc):
            raise Conflict("An entry already exists for this reporting scope and period. Update that entry instead.") from exc
        raise


def prepare_new_entry(user, payload):
    scheme = project = None
    if "scheme_id" in payload:
        require_module(user, "SCHEMES")
        scheme = get_object_or_404(assigned_schemes(user), pk=payload["scheme_id"])
        unit = resolve_unit(user, "SCHEMES", payload.get("unit_id"), scheme.department_id)
    else:
        require_module(user, "MAJOR_WORKS")
        project = get_object_or_404(
            MajorWorkProject.objects.filter(unit__in=assigned_units(user, "MAJOR_WORKS"), is_active=True),
            pk=payload["project_id"],
        )
        if "unit_id" in payload and payload["unit_id"] != project.unit_id:
            raise ValidationError({"unit_id": "Must match the project's assigned unit."})
        unit = project.unit
    version = get_object_or_404(FormVersion.objects.select_related("template"), pk=payload["form_version_id"])
    template = version.template
    if scheme and (template.kind != "SCHEME" or template.scheme_id != scheme.pk):
        raise ValidationError({"form_version_id": "Form does not belong to this scheme."})
    if project and template.kind != "MAJOR_WORKS":
        raise ValidationError({"form_version_id": "Use the shared Major Works form."})
    # Lock the template so activation cannot retire this form halfway through a save.
    template = FormTemplate.objects.select_for_update().get(pk=template.pk)
    version.refresh_from_db()
    if scheme is not None:
        scheme.refresh_from_db()
        if not scheme.is_active or scheme.department_id != unit.department_id or not scheme.department.is_active:
            raise Conflict("The scheme configuration changed. Reload your assigned schemes before saving.")
    if not template.is_active or version.status != "ACTIVE":
        raise Conflict("Activate this form configuration before creating entries.")
    area = payload.get("area", "")
    if scheme and scheme.code in AREA_SCHEME_CODES:
        if area not in AREA_CHOICES:
            raise ValidationError({"area": "Select a block or municipality for this scheme."})
    elif area:
        raise ValidationError({"area": "This report does not accept a block or municipality."})
    period = get_object_or_404(ReportingPeriod, pk=payload["period_id"])
    return DataEntry(
        unit=unit, scheme=scheme, project=project, form_version=version,
        period=period, as_of_date=payload["as_of_date"], area=area, created_by=user, updated_by=user,
    )
