from rest_framework import serializers

from config.id_fields import EncryptedIDField
from .serializers import StrictSerializer


class ReportFilterSerializer(StrictSerializer):
    page = serializers.IntegerField(min_value=1, required=False)
    module = serializers.ChoiceField(choices=["SCHEMES", "MAJOR_WORKS"], required=False)
    department_id = EncryptedIDField("department", required=False)
    unit_id = EncryptedIDField("unit", required=False)
    scheme_id = EncryptedIDField("scheme", required=False)
    project_id = EncryptedIDField("project", required=False)
    period_id = EncryptedIDField("period", required=False)
    category = serializers.ChoiceField(choices=["CENTRAL", "STATE"], required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    physical_status = serializers.CharField(max_length=100, required=False)
    status_field_key = serializers.RegexField(r"^[a-z][a-z0-9_-]*$", max_length=100, required=False)

    def validate(self, attrs):
        if attrs.get("date_from") and attrs.get("date_to") and attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError({"date_to": "Must be on or after date_from."})
        if "scheme_id" in attrs and "project_id" in attrs:
            raise serializers.ValidationError("Choose a scheme or project filter, not both.")
        if "status_field_key" in attrs and "physical_status" not in attrs:
            raise serializers.ValidationError({"physical_status": "Required when status_field_key is supplied."})
        return attrs


class ReportExportSerializer(ReportFilterSerializer):
    file_type = serializers.ChoiceField(choices=["pdf", "csv", "xlsx"], default="xlsx")
    group_by = serializers.ChoiceField(choices=["scheme"], required=False)

    def get_fields(self):
        fields = super().get_fields()
        fields.pop("page")
        return fields
