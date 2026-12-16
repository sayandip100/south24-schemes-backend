from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission


class PasswordChangeRequired(PermissionDenied):
    default_detail = "Change your temporary password before continuing."
    default_code = "password_change_required"


def require_password_changed(user):
    if user.is_authenticated and user.must_change_password:
        raise PasswordChangeRequired()


class HasChangedTemporaryPassword(BasePermission):
    def has_permission(self, request, view):
        require_password_changed(request.user)
        return True
