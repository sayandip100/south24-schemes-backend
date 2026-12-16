from accounts.permissions import require_password_changed
from rest_framework.permissions import BasePermission


class IsDataEntryUser(BasePermission):
    message = "This endpoint is for data-entry accounts."

    def has_permission(self, request, view):
        eligible = bool(request.user.is_authenticated and request.user.is_active and request.user.role == "USER")
        if eligible:
            require_password_changed(request.user)
        return eligible


class IsApplicationAdmin(BasePermission):
    message = "Application admin access is required."

    def has_permission(self, request, view):
        eligible = bool(request.user.is_authenticated and request.user.is_active and request.user.role == "ADMIN")
        if eligible:
            require_password_changed(request.user)
        return eligible
