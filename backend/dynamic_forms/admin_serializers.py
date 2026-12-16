from rest_framework import serializers

from config.id_fields import EncryptedIDField
from organizations.admin_serializers import DepartmentFilterSerializer
from reporting.serializers import StrictSerializer
from .models import FormField


class OptionSerializer(StrictSerializer):
    value = serializers.CharField(max_length=100)
    label = serializers.CharField(max_length=255)


class FieldWriteSerializer(StrictSerializer):
    key = serializers.RegexField(r"^[a-z][a-z0-9_]*$", max_length=100)
    label = serializers.CharField(max_length=500)
    data_type = serializers.ChoiceField(choices=FormField.DataType.choices)
    unit = serializers.CharField(max_length=50, allow_blank=True, default="")
    required = serializers.BooleanField(default=True)
    display_order = serializers.IntegerField(min_value=1, required=False)
    help_text = serializers.CharField(allow_blank=True, default="")
    options = OptionSerializer(many=True, default=list)
    validation_rules = serializers.DictField(default=dict)
    measurement_basis = serializers.ChoiceField(choices=FormField.MeasurementBasis.choices, default="UNSPECIFIED")


class ReorderFieldsSerializer(StrictSerializer):
    field_ids = serializers.ListField(child=EncryptedIDField("field"), allow_empty=True)


class TemplateCreateSerializer(StrictSerializer):
    name = serializers.CharField(max_length=255)
    kind = serializers.ChoiceField(choices=["SCHEME", "MAJOR_WORKS"])
    scheme_id = EncryptedIDField("scheme", required=False)

    def validate(self, attrs):
        if (attrs["kind"] == "SCHEME") != ("scheme_id" in attrs):
            raise serializers.ValidationError({"scheme_id": "Provide scheme_id only for a SCHEME template."})
        return attrs


class TemplateUpdateSerializer(StrictSerializer):
    name = serializers.CharField(max_length=255, required=False)
    is_active = serializers.BooleanField(required=False)


class TemplateFilterSerializer(DepartmentFilterSerializer):
    kind = serializers.ChoiceField(choices=["SCHEME", "MAJOR_WORKS"], required=False)
    scheme_id = EncryptedIDField("scheme", required=False)


class VersionFilterSerializer(StrictSerializer):
    page = serializers.IntegerField(min_value=1, required=False)
    template_id = EncryptedIDField("template", required=False)
    scheme_id = EncryptedIDField("scheme", required=False)
    kind = serializers.ChoiceField(choices=["SCHEME", "MAJOR_WORKS"], required=False)
    status = serializers.ChoiceField(choices=["DRAFT", "ACTIVE", "RETIRED"], required=False)


class VersionCreateSerializer(StrictSerializer):
    source_version_id = EncryptedIDField("form_version", required=False)


class EmptySerializer(StrictSerializer):
    pass
