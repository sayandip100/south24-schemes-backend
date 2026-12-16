from django.contrib.auth.validators import UnicodeUsernameValidator
from rest_framework import serializers

from config.id_fields import EncryptedIDField
from organizations.admin_serializers import DepartmentFilterSerializer
from reporting.serializers import StrictSerializer
from .models import User, UserAssignment


class InitialAssignmentSerializer(StrictSerializer):
    module = serializers.ChoiceField(choices=UserAssignment.Module.choices)
    department_id = EncryptedIDField("department", required=False)
    unit_id = EncryptedIDField("unit", required=False)

    def validate(self, attrs):
        if attrs["module"] == "MAJOR_WORKS" and "unit_id" not in attrs:
            raise serializers.ValidationError({"unit_id": "Choose the Major Works unit."})
        if "unit_id" not in attrs and "department_id" not in attrs:
            raise serializers.ValidationError("Provide department_id or unit_id.")
        return attrs


class AccountWriteSerializer(StrictSerializer):
    assignment = InitialAssignmentSerializer(required=False, write_only=True)
    username = serializers.CharField(max_length=150, validators=[UnicodeUsernameValidator()])
    password = serializers.CharField(max_length=256, trim_whitespace=False, write_only=True, required=False)
    email = serializers.EmailField(allow_blank=True, required=False)
    first_name = serializers.CharField(max_length=150, allow_blank=True, required=False)
    last_name = serializers.CharField(max_length=150, allow_blank=True, required=False)
    role = serializers.ChoiceField(choices=User.Role.choices, default=User.Role.USER)
    is_active = serializers.BooleanField(default=True)


    def validate(self, attrs):
        if "assignment" in attrs:
            if attrs.get("role", "USER") != "USER":
                raise serializers.ValidationError({"assignment": "Only data-entry accounts receive assignments."})
            if not attrs.get("is_active", True):
                raise serializers.ValidationError({"assignment": "The account must be active to receive an assignment."})
        return attrs


class AccountUpdateSerializer(AccountWriteSerializer):
    def get_fields(self):
        fields = super().get_fields()
        fields.pop("password")
        fields.pop("assignment")
        return fields


class ResetPasswordSerializer(StrictSerializer):
    new_password = serializers.CharField(max_length=256, trim_whitespace=False, write_only=True, required=False)


class AssignmentWriteSerializer(StrictSerializer):
    user_id = EncryptedIDField("user")
    unit_id = EncryptedIDField("unit")
    module = serializers.ChoiceField(choices=UserAssignment.Module.choices)


class AssignmentReadSerializer(serializers.ModelSerializer):
    id = EncryptedIDField("assignment", read_only=True)
    user_id = EncryptedIDField("user", read_only=True)
    unit_id = EncryptedIDField("unit", read_only=True)
    department_id = EncryptedIDField("department", source="unit.department_id", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)
    unit_name = serializers.CharField(source="unit.name", read_only=True)
    department_name = serializers.CharField(source="unit.department.name", read_only=True)
    is_effective = serializers.SerializerMethodField()

    def get_is_effective(self, obj):
        return obj.user.is_active and obj.user.role == "USER" and obj.unit.is_active and obj.unit.department.is_active

    class Meta:
        model = UserAssignment
        fields = ["id", "user_id", "username", "unit_id", "unit_name", "department_id", "department_name", "module", "is_effective"]


class AccountReadSerializer(serializers.ModelSerializer):
    id = EncryptedIDField("user", read_only=True)
    assignments = AssignmentReadSerializer(many=True, read_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "role", "is_active", "must_change_password", "last_login", "date_joined", "assignments"]


class AccountFilterSerializer(DepartmentFilterSerializer):
    role = serializers.ChoiceField(choices=User.Role.choices, required=False)


class AssignmentFilterSerializer(StrictSerializer):
    page = serializers.IntegerField(min_value=1, required=False)
    q = serializers.CharField(max_length=100, required=False, allow_blank=True)
    user_id = EncryptedIDField("user", required=False)
    unit_id = EncryptedIDField("unit", required=False)
    module = serializers.ChoiceField(choices=UserAssignment.Module.choices, required=False)
