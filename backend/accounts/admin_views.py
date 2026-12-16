from django.contrib.auth import update_session_auth_hash
from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404

from config.api import api_response
from organizations.admin_views import common_filters, validated
from reporting.views import AdminAPIView, paginated
from .admin_serializers import (
    AccountFilterSerializer, AccountReadSerializer, AccountUpdateSerializer,
    AccountWriteSerializer, AssignmentFilterSerializer, AssignmentReadSerializer,
    AssignmentWriteSerializer, ResetPasswordSerializer,
)
from .admin_services import create_account_with_assignment, reset_password, save_account, save_assignment
from .models import User, UserAssignment


def assignments():
    return UserAssignment.objects.select_related("user", "unit__department").order_by("user__username", "id")


def accounts():
    return User.objects.prefetch_related(Prefetch("assignments", queryset=assignments())).order_by("username", "id")


class AccountListCreateView(AdminAPIView):
    def get(self, request):
        filters = validated(AccountFilterSerializer, request.query_params)
        queryset = common_filters(accounts(), filters, ["username", "email", "first_name", "last_name"])
        return paginated(request, queryset, lambda obj: AccountReadSerializer(obj).data, "Accounts retrieved successfully")

    def post(self, request):
        pk, generated = create_account_with_assignment(request.user, validated(AccountWriteSerializer, request.data))
        data = {"account": AccountReadSerializer(accounts().get(pk=pk)).data}
        if generated is not None:
            data["temporary_password"] = generated
        return api_response("Account created successfully", data, status_code=201)


class AccountDetailView(AdminAPIView):
    def get(self, request, user_id):
        return api_response("Account retrieved successfully", AccountReadSerializer(get_object_or_404(accounts(), pk=user_id)).data)

    def patch(self, request, user_id):
        pk, _ = save_account(request.user, validated(AccountUpdateSerializer, request.data, partial=True), user_id)
        return api_response("Account updated successfully", AccountReadSerializer(accounts().get(pk=pk)).data)

    def delete(self, request, user_id):
        pk, _ = save_account(request.user, {"is_active": False}, user_id)
        return api_response("Account deactivated successfully", AccountReadSerializer(accounts().get(pk=pk)).data)


class ResetAccountPasswordView(AdminAPIView):
    def post(self, request, user_id):
        user, generated = reset_password(user_id, validated(ResetPasswordSerializer, request.data))
        if request.user.pk == user.pk:
            update_session_auth_hash(request, user)
        data = {"account": AccountReadSerializer(accounts().get(pk=user.pk)).data}
        if generated is not None:
            data["temporary_password"] = generated
        return api_response("Password reset successfully", data)


class AssignmentListCreateView(AdminAPIView):
    def get(self, request):
        filters = validated(AssignmentFilterSerializer, request.query_params)
        queryset = common_filters(assignments(), filters, ["user__username", "unit__name", "unit__department__name"])
        return paginated(request, queryset, lambda obj: AssignmentReadSerializer(obj).data, "Assignments retrieved successfully")

    def post(self, request):
        pk = save_assignment(validated(AssignmentWriteSerializer, request.data))
        return api_response("Assignment created successfully", AssignmentReadSerializer(assignments().get(pk=pk)).data, status_code=201)


class AssignmentDetailView(AdminAPIView):
    def get(self, request, assignment_id):
        return api_response("Assignment retrieved successfully", AssignmentReadSerializer(get_object_or_404(assignments(), pk=assignment_id)).data)

    def patch(self, request, assignment_id):
        pk = save_assignment(validated(AssignmentWriteSerializer, request.data, partial=True), assignment_id)
        return api_response("Assignment updated successfully", AssignmentReadSerializer(assignments().get(pk=pk)).data)

    def delete(self, request, assignment_id):
        with transaction.atomic():
            obj = get_object_or_404(UserAssignment.objects.select_for_update(), pk=assignment_id)
            obj.delete()
        return api_response("Assignment revoked successfully")
