"""Validated admin writes; never accept framework privilege flags or raw IDs."""

from contextlib import contextmanager
import secrets
import string

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError

from organizations.models import Department, OrganizationalUnit
from reporting.services import Conflict
from .models import User, UserAssignment


@contextmanager
def validated_write(message):
    try:
        with transaction.atomic():
            yield
    except DjangoValidationError as exc:
        raise ValidationError(getattr(exc, "message_dict", {"errors": exc.messages})) from exc
    except IntegrityError as exc:
        if getattr(exc.__cause__, "sqlstate", "") == "23505" or "UNIQUE constraint failed" in str(exc):
            raise Conflict(message) from exc
        raise


def ensure_unique(queryset, field, value, pk=None):
    matches = queryset.filter(**{f"{field}__iexact": value})
    if pk is not None:
        matches = matches.exclude(pk=pk)
    if matches.exists():
        raise Conflict(f"A record with this {field} already exists.")


def save_department(payload, department_id=None):
    with validated_write("A department with this code already exists."):
        obj = Department() if department_id is None else get_object_or_404(Department.objects.select_for_update(), pk=department_id)
        if "code" in payload:
            ensure_unique(Department.objects, "code", payload["code"], obj.pk)
        for key, value in payload.items():
            setattr(obj, key, value)
        obj.full_clean(validate_unique=False, validate_constraints=False)
        obj.save()
        return obj.pk


def save_unit(payload, unit_id=None):
    with validated_write("A unit with this code already exists."):
        obj = OrganizationalUnit() if unit_id is None else get_object_or_404(OrganizationalUnit.objects.select_for_update(), pk=unit_id)
        if "code" in payload:
            ensure_unique(OrganizationalUnit.objects, "code", payload["code"], obj.pk)
        new_department_id = payload.get("department_id", obj.department_id)
        department = get_object_or_404(Department.objects.select_for_update(), pk=new_department_id)
        moving = obj.pk is not None and obj.department_id != department.pk
        if moving and (obj.user_assignments.exists() or obj.data_entries.exists() or obj.major_work_projects.exists()):
            raise Conflict("A unit with assignments or saved records cannot move to another department. Create a new unit instead.")
        activating = payload.get("is_active") is True and (obj.pk is None or not obj.is_active)
        if not department.is_active and (obj.pk is None or moving or activating):
            raise ValidationError({"department_id": "Choose an active department."})
        obj.department = department
        for key, value in payload.items():
            if key != "department_id":
                setattr(obj, key, value)
        obj.full_clean(validate_unique=False, validate_constraints=False)
        obj.save()
        return obj.pk


def temporary_password():
    alphabet = string.ascii_letters + string.digits + "!@#%*-_"
    while True:
        value = secrets.choice(string.ascii_letters) + "".join(secrets.choice(alphabet) for _ in range(19))
        if any(c.isupper() for c in value) and any(c.islower() for c in value) and any(c.isdigit() for c in value) and any(c in "!@#%*-_" for c in value):
            return value


def validate_account_password(password, user, field="password"):
    try:
        validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise ValidationError({field: exc.messages}) from exc


def save_account(actor, payload, user_id=None):
    payload = dict(payload)
    generated = None
    with validated_write("This username already exists."):
        # Lock active administrators in a consistent order before account changes.
        active_admin_ids = list(User.objects.select_for_update().filter(role="ADMIN", is_active=True).order_by("pk").values_list("pk", flat=True))
        obj = User() if user_id is None else get_object_or_404(User.objects.select_for_update(), pk=user_id)
        if "username" in payload:
            ensure_unique(User.objects, "username", payload["username"], obj.pk)
        role = payload.get("role", obj.role)
        active = payload.get("is_active", obj.is_active)
        if obj.pk == actor.pk and (role != "ADMIN" or not active):
            raise Conflict("You cannot deactivate or demote your own admin account.")
        if obj.pk in active_admin_ids and (role != "ADMIN" or not active) and len(active_admin_ids) <= 1:
            raise Conflict("At least one active application admin must remain.")
        if obj.pk and obj.role != "ADMIN" and role == "ADMIN" and obj.assignments.exists():
            raise Conflict("Remove the account's data-entry assignments before promoting it to admin.")
        password = payload.pop("password", None)
        for key, value in payload.items():
            setattr(obj, key, value)
        if obj.pk is None:
            if password is None:
                password = generated = temporary_password()
            validate_account_password(password, obj)
            obj.set_password(password)
            obj.must_change_password = True
            obj.is_staff = False
            obj.is_superuser = False
        obj.full_clean(validate_unique=False, validate_constraints=False)
        obj.save()
        return obj.pk, generated


def reset_password(user_id, payload):
    with validated_write("Could not reset the password."):
        obj = get_object_or_404(User.objects.select_for_update(), pk=user_id)
        password = payload.get("new_password")
        generated = password is None
        if generated:
            password = temporary_password()
        validate_account_password(password, obj, field="new_password")
        obj.set_password(password)
        obj.must_change_password = True
        obj.save(update_fields=["password", "must_change_password"])
        return obj, password if generated else None


def save_assignment(payload, assignment_id=None):
    with validated_write("This user, unit, and module assignment already exists."):
        obj = UserAssignment() if assignment_id is None else get_object_or_404(UserAssignment.objects.select_for_update(), pk=assignment_id)
        user_id = payload.get("user_id", obj.user_id)
        unit_id = payload.get("unit_id", obj.unit_id)
        # Lock the user so simultaneous promotion/deactivation cannot race this check.
        user = get_object_or_404(User.objects.select_for_update(), pk=user_id)
        unit = get_object_or_404(OrganizationalUnit.objects.select_for_update(), pk=unit_id)
        department = get_object_or_404(Department.objects.select_for_update(), pk=unit.department_id)
        if user.role != "USER" or not user.is_active:
            raise ValidationError({"user_id": "Choose an active data-entry account."})
        if not unit.is_active or not department.is_active:
            raise ValidationError({"unit_id": "Choose an active unit in an active department."})
        module = payload.get("module", obj.module)
        if UserAssignment.objects.filter(user=user, unit=unit, module=module).exclude(pk=obj.pk).exists():
            raise Conflict("This user, unit, and module assignment already exists.")
        obj.user, obj.unit, obj.module = user, unit, module
        obj.full_clean(validate_unique=False, validate_constraints=False)
        obj.save()
        return obj.pk


def create_account_with_assignment(actor, payload):
    """Preserve standalone creation while supporting one atomic initial assignment."""
    payload = dict(payload)
    assignment = payload.pop("assignment", None)
    with transaction.atomic():
        user_id, generated = save_account(actor, payload)
        if assignment is not None:
            assignment = dict(assignment)
            try:
                department_id = assignment.pop("department_id", None)
                unit_id = assignment.get("unit_id")
                if department_id is not None:
                    department = get_object_or_404(Department, pk=department_id)
                    if not department.is_active:
                        raise ValidationError({"department_id": "Choose an active department."})
                    if unit_id is None:
                        units = list(OrganizationalUnit.objects.filter(department=department, is_active=True).order_by("pk")[:2])
                        if not units:
                            raise ValidationError({"unit_id": "Create an active reporting unit for this department first."})
                        if len(units) != 1:
                            raise ValidationError({"unit_id": "This department has multiple active units. Choose a unit explicitly."})
                        unit_id = units[0].pk
                    else:
                        unit = get_object_or_404(OrganizationalUnit, pk=unit_id)
                        if unit.department_id != department_id:
                            raise ValidationError({"unit_id": "The unit must belong to the selected department."})
                if unit_id is None:
                    raise ValidationError({"unit_id": "Choose a unit."})
                save_assignment({"user_id": user_id, "unit_id": unit_id, "module": assignment["module"]})
            except ValidationError as exc:
                raise ValidationError({"assignment": exc.detail}) from exc
        return user_id, generated
