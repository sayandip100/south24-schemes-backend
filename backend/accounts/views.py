from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.middleware.csrf import get_token, rotate_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect

from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from config.api import api_response
from .serializers import LoginSerializer, PasswordChangeSerializer
from .password_services import change_own_password


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def csrf_view(request):
    response = api_response(
        "CSRF token generated", {"csrfToken": get_token(request)}
    )
    response["Cache-Control"] = "no-store"
    return response


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = authenticate(
            request=request,
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )

        if user is None:
            return api_response(
                "Invalid username or password",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        login(request, user)
        response = api_response("Login successful", {
            "user": {
                "id": user.id,
                "username": user.username,
                "role": user.role,
            },
            "must_change_password": user.must_change_password,
            "csrfToken": get_token(request),
        })
        response["Cache-Control"] = "no-store"
        return response


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)
        return api_response("Logged out successfully")


class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        assignments = request.user.assignments.filter(
            unit__is_active=True,
            unit__department__is_active=True,
        ).select_related("unit__department")

        response = api_response("User details retrieved successfully", {
            "id": request.user.id,
            "username": request.user.username,
            "role": request.user.role,
            "must_change_password": request.user.must_change_password,
            "session_idle_timeout_seconds": settings.SESSION_COOKIE_AGE,
            "assignments": [
                {
                    "unit_id": assignment.unit_id,
                    "unit_name": assignment.unit.name,
                    "department_id": assignment.unit.department_id,
                    "department_name": assignment.unit.department.name,
                    "module": assignment.module,
                }
                for assignment in assignments
            ],
        })
        response["Cache-Control"] = "no-store"
        return response


class PasswordChangeView(APIView):
    # Explicitly exempt from the first-login gate, but not auth or CSRF checks.
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data
        user = change_own_password(request.user, payload["current_password"], payload["new_password"])
        update_session_auth_hash(request, user)
        rotate_token(request)
        response = api_response("Password changed successfully", {
            "must_change_password": False,
            "csrfToken": get_token(request),
        })
        response["Cache-Control"] = "no-store"
        return response


class KeepAliveView(APIView):
    # A CSRF-protected activity heartbeat; also available during password change.
    permission_classes = [IsAuthenticated]

    def post(self, request):
        request.session.modified = True
        response = api_response("Session renewed", {
            "session_idle_timeout_seconds": settings.SESSION_COOKIE_AGE,
        })
        response["Cache-Control"] = "no-store"
        return response
