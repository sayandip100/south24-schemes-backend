from rest_framework import serializers

from config.id_fields import EncryptedIDField
from reporting.serializers import StrictSerializer
from .models import Department, OrganizationalUnit


class DepartmentWriteSerializer(StrictSerializer):
    code = serializers.RegexField(r"^[A-Za-z][A-Za-z0-9_-]*$", max_length=30)
    name = serializers.CharField(max_length=255)
    is_active = serializers.BooleanField(default=True)

    def validate_code(self, value):
        return value.upper()


class UnitWriteSerializer(DepartmentWriteSerializer):
    code = serializers.RegexField(r"^[A-Za-z][A-Za-z0-9_-]*$", max_length=50)
    department_id = EncryptedIDField("department")


class DepartmentReadSerializer(serializers.ModelSerializer):
    id = EncryptedIDField("department", read_only=True)
    unit_count = serializers.IntegerField(read_only=True)
    scheme_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Department
        fields = ["id", "code", "name", "is_active", "unit_count", "scheme_count", "created_at", "updated_at"]


class UnitReadSerializer(serializers.ModelSerializer):
    id = EncryptedIDField("unit", read_only=True)
    department_id = EncryptedIDField("department", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    department_is_active = serializers.BooleanField(source="department.is_active", read_only=True)

    class Meta:
        model = OrganizationalUnit
        fields = ["id", "code", "name", "department_id", "department_name", "is_active", "department_is_active", "created_at", "updated_at"]


class OptionalBooleanFilter(serializers.BooleanField):
    # Omitted query parameters must not become False as HTML checkboxes do.
    default_empty_html = serializers.empty


class DepartmentFilterSerializer(StrictSerializer):
    page = serializers.IntegerField(min_value=1, required=False)
    q = serializers.CharField(max_length=100, required=False, allow_blank=True)
    is_active = OptionalBooleanFilter(required=False)


class UnitFilterSerializer(DepartmentFilterSerializer):
    department_id = EncryptedIDField("department", required=False)
