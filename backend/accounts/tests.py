from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient


class AuthenticationResponseTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username="response_test_admin",
            password="test-only-long-password-42",
            role="ADMIN",
        )

    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)

    def assert_envelope(self, response, expected_status):
        self.assertEqual(response.status_code, expected_status)
        self.assertTrue(response["Content-Type"].startswith("application/json"))
        body = response.json()
        self.assertEqual(set(body), {"status_code", "message", "data"})
        self.assertEqual(body["status_code"], expected_status)
        self.assertIsInstance(body["message"], str)
        return body

    def csrf_token(self):
        response = self.client.get("/api/auth/csrf/")
        body = self.assert_envelope(response, 200)
        self.assertIn("csrftoken", response.cookies)
        return body["data"]["csrfToken"]

    def login(self, **overrides):
        payload = {
            "username": self.user.username,
            "password": "test-only-long-password-42",
            **overrides,
        }
        return self.client.post(
            "/api/auth/login/", payload, format="json",
            HTTP_X_CSRFTOKEN=self.csrf_token(),
        )

    def test_csrf_response(self):
        self.assertTrue(self.csrf_token())

    def test_login_about_logout_and_session_revocation(self):
        result = self.assert_envelope(self.login(), 200)
        self.assertEqual(result["data"]["user"]["role"], "ADMIN")
        self.assertIn("sessionid", self.client.cookies)
        self.assertNotIn("password", result["data"]["user"])
        self.assertNotIn("password", result["data"])

        about = self.assert_envelope(self.client.get("/api/auth/about/"), 200)
        self.assertEqual(about["data"]["username"], self.user.username)
        self.assertEqual(about["data"]["assignments"], [])

        response = self.client.post(
            "/api/auth/logout/",
            HTTP_X_CSRFTOKEN=result["data"]["csrfToken"],
        )
        self.assertIsNone(self.assert_envelope(response, 200)["data"])
        self.assert_envelope(self.client.get("/api/auth/about/"), 403)

    def test_invalid_credentials(self):
        body = self.assert_envelope(self.login(password="wrong-password"), 401)
        self.assertEqual(body["message"], "Invalid username or password")
        self.assertIsNone(body["data"])

    def test_inactive_user_cannot_login(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        self.assert_envelope(self.login(), 401)

    def test_missing_fields(self):
        response = self.client.post(
            "/api/auth/login/", {}, format="json",
            HTTP_X_CSRFTOKEN=self.csrf_token(),
        )
        body = self.assert_envelope(response, 400)
        self.assertEqual(body["message"], "Validation failed")
        self.assertIn("username", body["data"]["errors"])
        self.assertIn("password", body["data"]["errors"])

    def test_missing_csrf_is_rejected(self):
        response = self.client.post("/api/auth/login/", {}, format="json")
        body = self.assert_envelope(response, 403)
        self.assertEqual(body["message"], "CSRF verification failed")

    def test_authenticated_logout_requires_csrf(self):
        self.assert_envelope(self.login(), 200)
        self.assert_envelope(self.client.post("/api/auth/logout/"), 403)

    def test_anonymous_about_is_denied(self):
        self.assert_envelope(self.client.get("/api/auth/about/"), 403)

    def test_wrong_method_preserves_allow_header(self):
        response = self.client.get("/api/auth/login/")
        self.assert_envelope(response, 405)
        self.assertIn("POST", response["Allow"])

    def test_malformed_json(self):
        response = self.client.post(
            "/api/auth/login/", data="{", content_type="application/json",
            HTTP_X_CSRFTOKEN=self.csrf_token(),
        )
        self.assert_envelope(response, 400)

    @override_settings(DEBUG=True)
    def test_unknown_api_url(self):
        self.assert_envelope(self.client.get("/api/missing-endpoint/"), 404)

    def test_unexpected_error_hides_internal_details(self):
        self.client.raise_request_exception = False
        with patch("accounts.views.get_token", side_effect=RuntimeError("private diagnostic")):
            response = self.client.get("/api/auth/csrf/")
        body = self.assert_envelope(response, 500)
        self.assertEqual(body["message"], "Internal Server Error")
        self.assertNotIn("private diagnostic", response.content.decode())
