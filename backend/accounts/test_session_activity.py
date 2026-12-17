from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.cache import caches
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient


class SessionActivityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username="idle_fixture", password="test-only-session-password",
            role="USER", must_change_password=True,
        )

    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        csrf = self.client.get("/api/auth/csrf/").json()["data"]["csrfToken"]
        response = self.client.post("/api/auth/login/", {
            "username": self.user.username, "password": "test-only-session-password",
        }, format="json", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 200)
        self.csrf = response.json()["data"]["csrfToken"]

    def test_activity_extends_expiry_and_allows_first_login_password_screen(self):
        key = self.client.session.session_key
        before = Session.objects.get(session_key=key).expire_date
        later = timezone.now() + timedelta(minutes=10)
        with patch("django.utils.timezone.now", return_value=later):
            response = self.client.post("/api/auth/keepalive/", {}, format="json", HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["session_idle_timeout_seconds"], 1800)
        self.assertGreater(Session.objects.get(session_key=key).expire_date, before + timedelta(minutes=9))
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_passive_reads_do_not_extend_session(self):
        key = self.client.session.session_key
        before = Session.objects.get(session_key=key).expire_date
        response = self.client.get("/api/auth/about/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["session_idle_timeout_seconds"], settings.SESSION_COOKIE_AGE)
        self.assertEqual(Session.objects.get(session_key=key).expire_date, before)

    def test_heartbeat_requires_csrf_and_authenticated_session(self):
        self.assertEqual(self.client.post("/api/auth/keepalive/", {}, format="json").status_code, 403)
        self.assertEqual(APIClient().post("/api/auth/keepalive/", {}, format="json").status_code, 403)
        self.assertEqual(self.client.get("/api/auth/keepalive/").status_code, 405)

    def test_heartbeat_cannot_revive_an_expired_server_session(self):
        key = self.client.session.session_key
        Session.objects.filter(session_key=key).update(expire_date=timezone.now() - timedelta(seconds=1))
        caches[settings.SESSION_CACHE_ALIAS].clear()
        response = self.client.post("/api/auth/keepalive/", {}, format="json", HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(response.status_code, 403)
