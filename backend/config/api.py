"""Shared JSON response contract for the API."""

from http import HTTPStatus

from django.http import JsonResponse
from rest_framework.exceptions import ValidationError
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response


def envelope(status_code, message, data=None):
    return {"status_code": status_code, "message": message, "data": data}


def api_response(message, data=None, status_code=200):
    return Response(envelope(status_code, message, data), status=status_code)


class EnvelopeJSONRenderer(JSONRenderer):
    """Also normalize future DRF endpoints that return an ordinary Response."""

    def render(self, data, accepted_media_type=None, renderer_context=None):
        response = (renderer_context or {}).get("response")
        if response is not None and response.status_code not in (204, 304):
            if not (
                isinstance(data, dict)
                and set(data) == {"status_code", "message", "data"}
            ):
                data = envelope(
                    response.status_code,
                    HTTPStatus(response.status_code).phrase,
                    data,
                )
            else:
                data = {**data, "status_code": response.status_code}
        from .public_ids import encode_api_ids

        data = encode_api_ids(data)
        return super().render(data, accepted_media_type, renderer_context)


def api_exception_handler(exc, context):
    # Import lazily: this module is also loaded as middleware and a renderer.
    from rest_framework.views import exception_handler

    response = exception_handler(exc, context)
    if response is None:
        # Preserve Django's exception logging and 500 handling.
        return None

    from accounts.permissions import PasswordChangeRequired

    if isinstance(exc, PasswordChangeRequired):
        message = str(exc.detail)
        data = {"must_change_password": True, "code": "password_change_required"}
    elif isinstance(exc, ValidationError):
        message = "Validation failed"
        data = {"errors": response.data}
    elif isinstance(response.data, dict) and "detail" in response.data:
        message = str(response.data["detail"])
        data = None
    else:
        message = HTTPStatus(response.status_code).phrase
        data = {"errors": response.data}

    response.data = envelope(response.status_code, message, data)
    return response


def csrf_failure(request, reason=""):
    # Do not include request contents or internal CSRF diagnostics.
    return JsonResponse(envelope(403, "CSRF verification failed"), status=403)


class APIErrorEnvelopeMiddleware:
    """Normalize errors raised outside DRF, including unknown API URLs."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not request.path_info.startswith("/api/") or response.status_code < 400:
            return response

        data = None
        if not response.streaming and response.get("Content-Type", "").startswith(
            "application/json"
        ):
            import json

            try:
                data = json.loads(response.content)
            except (ValueError, UnicodeDecodeError):
                pass

        if (
            isinstance(data, dict)
            and set(data) == {"status_code", "message", "data"}
            and data["status_code"] == response.status_code
        ):
            return response

        try:
            message = HTTPStatus(response.status_code).phrase
        except ValueError:
            message = "Request failed"

        normalized = JsonResponse(
            envelope(response.status_code, message), status=response.status_code
        )
        # Retain cookies and protocol headers such as Allow, Retry-After, and Vary.
        for key, value in response.items():
            if key.lower() not in {
                "content-type", "content-length", "content-encoding", "etag"
            }:
                normalized[key] = value
        normalized.cookies.update(response.cookies)
        normalized["Cache-Control"] = "no-store"
        return normalized
