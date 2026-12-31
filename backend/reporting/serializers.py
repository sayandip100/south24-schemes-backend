from config.id_fields import EncryptedIDField
from rest_framework import serializers
from organizations.reporting_areas import AREA_CHOICES

from .models import ReportingPeriod


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if hasattr(data, "keys"):
            unknown = set(data.keys()) - set(self.fields)
            if unknown:
                raise serializers.ValidationError({key: "Unknown field." for key in sorted(unknown)})
        return super().to_internal_value(data)


class AnswerInputSerializer(StrictSerializer):
    field_id = EncryptedIDField("field")
    value = serializers.JSONField(allow_null=True)


class EntryCreateSerializer(StrictSerializer):
    unit_id = EncryptedIDField("unit", required=False)
    scheme_id = EncryptedIDField("scheme", required=False)
    project_id = EncryptedIDField("project", required=False)
    form_version_id = EncryptedIDField("form_version")
    period_id = EncryptedIDField("period")
    as_of_date = serializers.DateField()
    area = serializers.ChoiceField(choices=AREA_CHOICES, required=False)
    values = AnswerInputSerializer(many=True, allow_empty=True)

    def validate(self, attrs):
        if ("scheme_id" in attrs) == ("project_id" in attrs):
            raise serializers.ValidationError("Provide exactly one of scheme_id or project_id.")
        return attrs


class EntryUpdateSerializer(StrictSerializer):
    revision = serializers.IntegerField(min_value=1)
    as_of_date = serializers.DateField(required=False)
    values = AnswerInputSerializer(many=True, required=False, allow_empty=True)


class ProjectCreateSerializer(StrictSerializer):
    name = serializers.CharField(max_length=255, allow_blank=False, trim_whitespace=True)
    unit_id = EncryptedIDField("unit", required=False)


class SchemeFilterSerializer(StrictSerializer):
    category = serializers.ChoiceField(choices=["CENTRAL", "STATE"], required=False)
    unit_id = EncryptedIDField("unit", required=False)


class EntryFilterSerializer(StrictSerializer):
    page = serializers.IntegerField(min_value=1, required=False)
    scheme_id = EncryptedIDField("scheme", required=False)
    project_id = EncryptedIDField("project", required=False)
    period_id = EncryptedIDField("period", required=False)
    unit_id = EncryptedIDField("unit", required=False)
    area = serializers.ChoiceField(choices=AREA_CHOICES, required=False)


class PeriodCreateSerializer(StrictSerializer):
    name = serializers.CharField(max_length=100)
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    is_open = serializers.BooleanField(default=True)

    def validate(self, attrs):
        if attrs["end_date"] < attrs["start_date"]:
            raise serializers.ValidationError({"end_date": "Must be on or after start_date."})
        return attrs


class PeriodUpdateSerializer(StrictSerializer):
    is_open = serializers.BooleanField()


class PeriodSerializer(serializers.ModelSerializer):
    id = EncryptedIDField("period", read_only=True)

    class Meta:
        model = ReportingPeriod
        fields = ["id", "name", "start_date", "end_date", "is_open"]
