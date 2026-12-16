from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError

from accounts.admin_services import validated_write
from dynamic_forms.admin_services import save_field
from dynamic_forms.models import FormTemplate, FormVersion
from organizations.models import Department
from reporting.services import Conflict
from .models import Scheme


def save_scheme(payload, scheme_id=None):
    payload = dict(payload)
    initial_fields = payload.pop("fields", [])
    with validated_write("A scheme with this code already exists in this department."):
        if scheme_id is None:
            scheme = Scheme()
        else:
            # Lock the template before the scheme, matching entry creation and
            # avoiding a cycle with PostgreSQL foreign-key row locks.
            template = FormTemplate.objects.select_for_update().filter(scheme_id=scheme_id).first()
            scheme = get_object_or_404(Scheme.objects.select_for_update(), pk=scheme_id)
            if template is None and FormTemplate.objects.filter(scheme=scheme).exists():
                raise Conflict("A form template was just created for this scheme. Reload and retry the change.")
        department_id = payload.get("department_id", scheme.department_id)
        department = get_object_or_404(Department.objects.select_for_update(), pk=department_id)
        moving = scheme.pk is not None and scheme.department_id != department.pk
        category_changed = scheme.pk is not None and payload.get("category", scheme.category) != scheme.category
        if (moving or category_changed) and scheme.data_entries.exists():
            raise Conflict("A scheme with saved entries cannot change department or category. Create a new scheme instead.")
        activating = payload.get("is_active") is True and (scheme.pk is None or not scheme.is_active)
        if not department.is_active and (scheme.pk is None or moving or activating):
            raise ValidationError({"department_id": "Choose an active department."})
        code = payload.get("code", scheme.code)
        if Scheme.objects.filter(department=department, code__iexact=code).exclude(pk=scheme.pk).exists():
            raise Conflict("A scheme with this code already exists in this department.")
        creating = scheme.pk is None
        scheme.department = department
        for key, value in payload.items():
            if key != "department_id":
                setattr(scheme, key, value)
        scheme.full_clean(validate_unique=False, validate_constraints=False)
        scheme.save()
        if creating:
            template = FormTemplate.objects.create(scheme=scheme, kind="SCHEME", name=f"{scheme.name[:245]} form")
            version = FormVersion.objects.create(template=template, version_number=1, status="DRAFT")
            for field in initial_fields:
                save_field(version.pk, field)
        return scheme.pk
