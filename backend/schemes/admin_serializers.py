from rest_framework import serializers

from config.id_fields import EncryptedIDField
from config.public_ids import encrypt_id
from dynamic_forms.admin_serializers import FieldWriteSerializer
from organizations.admin_serializers import DepartmentFilterSerializer
from reporting.serializers import StrictSerializer
from .models import Scheme


class SchemeWriteSerializer(StrictSerializer):
    department_id = EncryptedIDField("department")
    code = serializers.RegexField(r"^[A-Za-z][A-Za-z0-9_-]*$", max_length=50)
    name = serializers.CharField(max_length=255)
    category = serializers.ChoiceField(choices=Scheme.Category.choices)
    description = serializers.CharField(allow_blank=True, default="")
    is_active = serializers.BooleanField(default=True)
    fields = FieldWriteSerializer(many=True, default=list)

    def validate_code(self, value):
        return value.upper()


class SchemeUpdateSerializer(SchemeWriteSerializer):
    def get_fields(self):
        fields = super().get_fields()
        fields.pop("fields")
        return fields


class SchemeFilterSerializer(DepartmentFilterSerializer):
    department_id = EncryptedIDField("department", required=False)
    category = serializers.ChoiceField(choices=Scheme.Category.choices, required=False)


class SchemeReadSerializer(serializers.ModelSerializer):
    id = EncryptedIDField("scheme", read_only=True)
    department_id = EncryptedIDField("department", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    template_id = serializers.SerializerMethodField()
    active_form_version_id = serializers.SerializerMethodField()
    draft_form_version_id = serializers.SerializerMethodField()

    def get_template_id(self, obj):
        template = getattr(obj, "form_template", None)
        return encrypt_id(template.pk, "template") if template else None

    def version_id(self, obj, status):
        template = getattr(obj, "form_template", None)
        if template:
            version = next((item for item in template.versions.all() if item.status == status), None)
            if version:
                return encrypt_id(version.pk, "form_version")
        return None

    def get_active_form_version_id(self, obj):
        return self.version_id(obj, "ACTIVE")

    def get_draft_form_version_id(self, obj):
        return self.version_id(obj, "DRAFT")

    class Meta:
        model = Scheme
        fields = ["id", "department_id", "department_name", "code", "name", "category", "description", "is_active", "template_id", "active_form_version_id", "draft_form_version_id", "created_at", "updated_at"]
