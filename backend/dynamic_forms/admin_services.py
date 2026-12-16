"""Version-safe configuration writes for both scheme and Major Works forms."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Max, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from accounts.admin_services import validated_write
from reporting.services import Conflict, form_fields_cache_key, invalidate_form_fields, validate_configuration
from schemes.models import Scheme
from .models import FormField, FormTemplate, FormVersion


def locked_version(version_id):
    version = get_object_or_404(FormVersion, pk=version_id)
    template = FormTemplate.objects.select_for_update().get(pk=version.template_id)
    version.refresh_from_db()
    return version, template


def require_editable(version):
    if version.status != "DRAFT" or version.data_entries.exists() or version.fields.filter(entry_values__isnull=False).exists():
        raise Conflict("Only unused draft forms can be edited. Clone the version to make changes.")


def validate_field(field):
    try:
        field.full_clean(validate_unique=False, validate_constraints=False)
        if field.data_type != "SELECT" and field.options:
            raise ValidationError({"options": "Only SELECT fields may have dropdown options."})
        validate_configuration(field)
    except DjangoValidationError as exc:
        raise ValidationError(getattr(exc, "message_dict", {"configuration": exc.messages})) from exc
    except Conflict as exc:
        raise ValidationError({"configuration": exc.detail}) from exc


def validate_historical_key(field):
    historical = FormField.objects.filter(
        version__template_id=field.version.template_id, key=field.key,
    ).exclude(version_id=field.version_id).filter(
        Q(version__status__in=["ACTIVE", "RETIRED"]) | Q(version__data_entries__isnull=False)
    )
    if historical.exclude(data_type=field.data_type, unit=field.unit, measurement_basis=field.measurement_basis).exists():
        raise ValidationError({"key": "Use a new key when changing the type, unit, or measurement basis of a published indicator."})


def save_field(version_id, payload, field_id=None):
    with validated_write("A parameter with this key already exists in this form version."):
        version, _ = locked_version(version_id)
        require_editable(version)
        old_key = form_fields_cache_key(version)
        field = FormField(version=version) if field_id is None else get_object_or_404(FormField, pk=field_id, version=version)
        for key, value in payload.items():
            setattr(field, key, value)
        if field.pk is None and "display_order" not in payload:
            field.display_order = (version.fields.aggregate(last=Max("display_order"))["last"] or 0) + 1
        if version.fields.filter(key=field.key).exclude(pk=field.pk).exists():
            raise Conflict("A parameter with this key already exists in this form version.")
        validate_field(field)
        validate_historical_key(field)
        field.save()
        invalidate_form_fields(version, old_key)
        return field.pk


def delete_field(field_id):
    with transaction.atomic():
        field = get_object_or_404(FormField, pk=field_id)
        version, _ = locked_version(field.version_id)
        require_editable(version)
        old_key = form_fields_cache_key(version)
        field.delete()
        invalidate_form_fields(version, old_key)


def reorder_fields(version_id, field_ids):
    with transaction.atomic():
        version, _ = locked_version(version_id)
        require_editable(version)
        fields = list(version.fields.all())
        if len(field_ids) != len(set(field_ids)) or set(field_ids) != {field.pk for field in fields}:
            raise ValidationError({"field_ids": "Include every field in this version exactly once."})
        old_key = form_fields_cache_key(version)
        positions = {pk: order for order, pk in enumerate(field_ids, 1)}
        now = timezone.now()
        for field in fields:
            field.display_order = positions[field.pk]
            field.updated_at = now
        FormField.objects.bulk_update(fields, ["display_order", "updated_at"])
        invalidate_form_fields(version, old_key)
        return version.pk


def create_version(template_id, source_version_id=None):
    with validated_write("A version with this number already exists."):
        template = get_object_or_404(FormTemplate.objects.select_for_update(), pk=template_id)
        if template.versions.filter(status="DRAFT").exists():
            raise Conflict("This template already has a draft. Edit or delete that draft first.")
        source = None
        if source_version_id is not None:
            source = get_object_or_404(FormVersion, pk=source_version_id, template=template)
        number = (template.versions.aggregate(last=Max("version_number"))["last"] or 0) + 1
        version = FormVersion.objects.create(template=template, version_number=number, status="DRAFT")
        if source:
            attributes = ["key", "label", "data_type", "unit", "required", "display_order", "help_text", "options", "validation_rules", "measurement_basis"]
            FormField.objects.bulk_create([
                FormField(version=version, **{attribute: getattr(field, attribute) for attribute in attributes})
                for field in source.fields.all()
            ])
        return version.pk


def delete_version(version_id):
    with transaction.atomic():
        version, _ = locked_version(version_id)
        require_editable(version)
        old_key = form_fields_cache_key(version)
        version.fields.all().delete()
        version.delete()
        invalidate_form_fields(None, old_key)


def activate_version(version_id):
    with transaction.atomic():
        version, template = locked_version(version_id)
        if not template.is_active:
            raise Conflict("The template is inactive.")
        if version.status == "RETIRED":
            raise Conflict("Clone a retired version instead of reactivating it.")
        if template.scheme_id:
            scheme = template.scheme
            if not scheme.is_active or not scheme.department.is_active:
                raise Conflict("Activate the scheme and its department before activating its form.")
        fields = list(version.fields.all())
        if not fields:
            raise Conflict("Add parameters before activating this form.")
        for field in fields:
            validate_configuration(field)
        template.versions.filter(status="ACTIVE").exclude(pk=version.pk).update(status="RETIRED")
        version.status = "ACTIVE"
        version.save(update_fields=["status"])
        return version.pk


def create_template(payload):
    with validated_write("This scheme/shared Major Works template already exists."):
        if payload["kind"] == "SCHEME":
            scheme = get_object_or_404(Scheme.objects.select_for_update(), pk=payload["scheme_id"])
            if FormTemplate.objects.filter(scheme=scheme).exists():
                raise Conflict("This scheme already has a form template.")
        else:
            scheme = None
            if FormTemplate.objects.filter(kind="MAJOR_WORKS").exists():
                raise Conflict("The shared Major Works form already exists.")
        template = FormTemplate.objects.create(name=payload["name"], kind=payload["kind"], scheme=scheme)
        FormVersion.objects.create(template=template, version_number=1, status="DRAFT")
        return template.pk


def update_template(template_id, payload):
    with validated_write("Could not update the form template."):
        template = get_object_or_404(FormTemplate.objects.select_for_update(), pk=template_id)
        for key, value in payload.items():
            setattr(template, key, value)
        template.full_clean(validate_unique=False, validate_constraints=False)
        template.save()
        return template.pk
