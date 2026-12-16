import os
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User
from config.cors_config import origin_list

# Only the isolated test client uses this synthetic frontend allowlist.
DEVELOPMENT_ORIGINS = [
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1", "192.168.0.165")
    for port in (3000, 5173)
]


ORIGIN = "http://192.168.0.165:5173"


class CORSConfigTests(SimpleTestCase):
    def test_allowlist_defaults_and_overrides(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(origin_list("CORS_ALLOWED_ORIGINS", DEVELOPMENT_ORIGINS), DEVELOPMENT_ORIGINS)
            self.assertEqual(origin_list("CORS_ALLOWED_ORIGINS"), [])
        with patch.dict(os.environ, {"CORS_ALLOWED_ORIGINS": " https://portal.example/ ,https://portal.example,http://localhost:3000 "}):
            self.assertEqual(origin_list("CORS_ALLOWED_ORIGINS"), ["https://portal.example", "http://localhost:3000"])

    def test_reject_invalid_or_wildcard_origins(self):
        for value in ("*", "null", "http://*.example", "https://portal.example/app", "http://host:bad", "http://u:p@host", "http://host?x=1", "file://host", "http://host name"):
            with self.subTest(value=value), patch.dict(os.environ, {"CORS_ALLOWED_ORIGINS": value}):
                with self.assertRaises(ImproperlyConfigured):
                    origin_list("CORS_ALLOWED_ORIGINS")

    def test_middleware_wraps_envelope_and_common_middleware(self):
        cors = settings.MIDDLEWARE.index("corsheaders.middleware.CorsMiddleware")
        self.assertLess(cors, settings.MIDDLEWARE.index("config.api.APIErrorEnvelopeMiddleware"))
        self.assertLess(cors, settings.MIDDLEWARE.index("django.middleware.common.CommonMiddleware"))
        self.assertFalse(settings.CORS_ALLOW_ALL_ORIGINS)
        self.assertTrue(settings.CORS_ALLOW_CREDENTIALS)


@override_settings(CORS_ALLOWED_ORIGINS=DEVELOPMENT_ORIGINS, CSRF_TRUSTED_ORIGINS=DEVELOPMENT_ORIGINS)
class CORSResponseTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)

    def assert_cors(self, response, origin=ORIGIN):
        self.assertEqual(response["Access-Control-Allow-Origin"], origin)
        self.assertEqual(response["Access-Control-Allow-Credentials"], "true")
        self.assertIn("origin", response.get("Vary", "").lower())

    def test_allowed_development_origins_receive_credentialed_headers(self):
        for origin in DEVELOPMENT_ORIGINS:
            response = self.client.get("/api/auth/csrf/", HTTP_ORIGIN=origin)
            self.assertEqual(response.status_code, 200)
            self.assert_cors(response, origin)
            self.assertIn("csrfToken", response.json()["data"])

    def test_preflight_all_write_methods_and_csrf_header(self):
        for method in ("POST", "PATCH", "DELETE"):
            response = self.client.options("/api/admin/accounts/", HTTP_ORIGIN=ORIGIN,
                HTTP_ACCESS_CONTROL_REQUEST_METHOD=method,
                HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type,x-csrftoken")
            self.assertEqual(response.status_code, 200)
            self.assert_cors(response)
            self.assertIn(method, response["Access-Control-Allow-Methods"])
            self.assertIn("x-csrftoken", response["Access-Control-Allow-Headers"])

    def test_disallowed_origins_have_no_permission_headers(self):
        for origin in ("https://untrusted.example", "null", "http://192.168.0.165:51730"):
            response = self.client.get("/api/auth/csrf/", HTTP_ORIGIN=origin)
            self.assertNotIn("Access-Control-Allow-Origin", response)

    def test_api_errors_keep_cors_headers(self):
        for path, status in (("/api/auth/about/", 403), ("/api/not-an-endpoint/", 404)):
            response = self.client.get(path, HTTP_ORIGIN=ORIGIN)
            self.assertEqual(response.status_code, status)
            self.assert_cors(response)
            self.assertEqual(response.json()["status_code"], status)

    def test_validation_errors_and_csrf_rejection_keep_cors(self):
        csrf = self.client.get("/api/auth/csrf/", HTTP_ORIGIN=ORIGIN).json()["data"]["csrfToken"]
        response = self.client.post("/api/auth/login/", {}, format="json", HTTP_ORIGIN=ORIGIN, HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 400)
        self.assert_cors(response)
        response = self.client.post("/api/auth/login/", {}, format="json", HTTP_ORIGIN=ORIGIN)
        self.assertEqual(response.status_code, 403)
        self.assert_cors(response)

    def test_unexpected_server_errors_remain_readable(self):
        csrf = self.client.get("/api/auth/csrf/", HTTP_ORIGIN=ORIGIN).json()["data"]["csrfToken"]
        self.client.raise_request_exception = False
        with patch("accounts.views.authenticate", side_effect=RuntimeError("simulated backend failure")):
            response = self.client.post("/api/auth/login/", {"username": "example", "password": "example-only"}, format="json", HTTP_ORIGIN=ORIGIN, HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 500)
        self.assert_cors(response)
        self.assertEqual(response.json()["status_code"], 500)

    def test_download_filename_header_is_exposed(self):
        response = self.client.get("/api/auth/csrf/", HTTP_ORIGIN=ORIGIN)
        self.assertIn("content-disposition", response["Access-Control-Expose-Headers"].lower())

    def test_non_api_paths_do_not_get_cors_headers(self):
        response = self.client.get("/unrelated/", HTTP_ORIGIN=ORIGIN)
        self.assertNotIn("Access-Control-Allow-Origin", response)


@override_settings(CORS_ALLOWED_ORIGINS=DEVELOPMENT_ORIGINS, CSRF_TRUSTED_ORIGINS=DEVELOPMENT_ORIGINS)
class CORSSessionTests(TestCase):
    def test_cross_origin_login_session_and_logout_with_csrf(self):
        User.objects.create_user(username="cors-test", password="TestOnly_753!", role="ADMIN")
        client = APIClient(enforce_csrf_checks=True)
        csrf = client.get("/api/auth/csrf/", HTTP_ORIGIN=ORIGIN).json()["data"]["csrfToken"]
        login = client.post("/api/auth/login/", {"username": "cors-test", "password": "TestOnly_753!"}, format="json", HTTP_ORIGIN=ORIGIN, HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login["Access-Control-Allow-Origin"], ORIGIN)
        about = client.get("/api/auth/about/", HTTP_ORIGIN=ORIGIN)
        self.assertEqual(about.status_code, 200)
        self.assertEqual(about.json()["data"]["username"], "cors-test")
        logout = client.post("/api/auth/logout/", {}, format="json", HTTP_ORIGIN=ORIGIN, HTTP_X_CSRFTOKEN=login.json()["data"]["csrfToken"])
        self.assertEqual(logout.status_code, 200)

    def test_untrusted_origin_cannot_login_even_with_csrf_token(self):
        User.objects.create_user(username="cors-test", password="TestOnly_753!", role="ADMIN")
        client = APIClient(enforce_csrf_checks=True)
        csrf = client.get("/api/auth/csrf/", HTTP_ORIGIN=ORIGIN).json()["data"]["csrfToken"]
        login = client.post("/api/auth/login/", {"username": "cors-test", "password": "TestOnly_753!"}, format="json", HTTP_ORIGIN="https://untrusted.example", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(login.status_code, 403)
        self.assertNotIn("Access-Control-Allow-Origin", login)
