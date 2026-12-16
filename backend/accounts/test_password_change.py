from unittest.mock import patch

from django.contrib.auth.hashers import identify_hasher
from django.test import TestCase
from rest_framework.test import APIClient

from config.public_ids import encrypt_id
from organizations.models import Department, OrganizationalUnit
from .models import User, UserAssignment


class PasswordChangeFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.old_password = "Temporary-test-password!742"
        cls.new_password = "Personal-new-test-password!957"
        cls.admin = User.objects.create_user(username="admin", password="Owner-test-password!713", role="ADMIN")
        cls.user = User.objects.create_user(username="officer", password=cls.old_password, role="USER", must_change_password=True)
        cls.department = Department.objects.create(code="AGRI", name="Agriculture")
        cls.unit = OrganizationalUnit.objects.create(department=cls.department, code="AGRI_DISTRICT", name="Agriculture unit")
        UserAssignment.objects.create(user=cls.user, unit=cls.unit, module="SCHEMES")

    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)

    def login(self, client=None, username="officer", password=None):
        client = client or self.client
        token = client.get("/api/auth/csrf/").json()["data"]["csrfToken"]
        response = client.post("/api/auth/login/", {"username": username, "password": password or self.old_password}, format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["data"]

    def change(self, token, **changes):
        payload = {"current_password": self.old_password, "new_password": self.new_password, "confirm_password": self.new_password, **changes}
        return self.client.post("/api/auth/change-password/", payload, format="json", HTTP_X_CSRFTOKEN=token)

    def test_login_flags_pending_and_about_remains_available(self):
        data = self.login()
        self.assertTrue(data["must_change_password"])
        about = self.client.get("/api/auth/about/")
        self.assertEqual(about.status_code, 200)
        self.assertTrue(about.json()["data"]["must_change_password"])
        self.assertEqual(about.json()["data"]["assignments"][0]["module"], "SCHEMES")

    def test_pending_user_is_blocked_from_data_and_admin_apis(self):
        self.login()
        for url in ["/api/my/schemes/", "/api/my/entries/", "/api/my/reporting-periods/"]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 403)
            self.assertTrue(response.json()["data"]["must_change_password"])
            self.assertEqual(response.json()["data"]["code"], "password_change_required")
        pending_admin = User.objects.create_user(username="newadmin", password=self.old_password, role="ADMIN", must_change_password=True)
        self.client.force_login(pending_admin)
        response = self.client.get("/api/admin/accounts/")
        self.assertEqual(response.status_code, 403)
        self.assertTrue(response.json()["data"]["must_change_password"])

    def test_success_rotates_session_clears_flag_and_unblocks_access(self):
        login = self.login()
        session_before = self.client.cookies["sessionid"].value
        response = self.change(login["csrfToken"])
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(set(body), {"status_code", "message", "data"})
        self.assertFalse(body["data"]["must_change_password"])
        self.assertIn("csrfToken", body["data"])
        self.assertNotEqual(self.client.cookies["sessionid"].value, session_before)
        self.user.refresh_from_db()
        self.assertFalse(self.user.must_change_password)
        self.assertTrue(self.user.check_password(self.new_password))
        self.assertFalse(self.user.check_password(self.old_password))
        self.assertNotEqual(self.user.password, self.new_password)
        identify_hasher(self.user.password)
        self.assertEqual(self.client.get("/api/my/schemes/").status_code, 200)
        self.assertFalse(self.client.get("/api/auth/about/").json()["data"]["must_change_password"])

    def test_wrong_current_weak_mismatch_and_same_password_do_not_clear_flag(self):
        token = self.login()["csrfToken"]
        invalid = [
            {"current_password": "wrong-password"},
            {"new_password": "123", "confirm_password": "123"},
            {"confirm_password": "does-not-match"},
            {"new_password": self.old_password, "confirm_password": self.old_password},
        ]
        old_hash = self.user.password
        for changes in invalid:
            response = self.change(token, **changes)
            self.assertEqual(response.status_code, 400, response.content)
            self.user.refresh_from_db()
            self.assertTrue(self.user.must_change_password)
            self.assertEqual(self.user.password, old_hash)

    def test_change_requires_authentication_and_csrf(self):
        self.assertEqual(self.client.post("/api/auth/change-password/", {}, format="json").status_code, 403)
        self.login()
        self.assertEqual(self.client.post("/api/auth/change-password/", {}, format="json").status_code, 403)

    def test_old_sessions_are_invalidated_but_current_session_survives(self):
        other_client = APIClient(enforce_csrf_checks=True)
        self.login(client=other_client)
        token = self.login()["csrfToken"]
        self.assertEqual(self.change(token).status_code, 200)
        self.assertEqual(self.client.get("/api/auth/about/").status_code, 200)
        self.assertEqual(other_client.get("/api/auth/about/").status_code, 403)

    def test_pending_user_can_logout(self):
        token = self.login()["csrfToken"]
        response = self.client.post("/api/auth/logout/", format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)

    def test_regular_user_can_change_password_again(self):
        self.user.must_change_password = False
        self.user.save(update_fields=["must_change_password"])
        token = self.login()["csrfToken"]
        self.assertEqual(self.change(token).status_code, 200)

    def test_admin_create_and_reset_force_password_change(self):
        client = APIClient()
        client.force_authenticate(self.admin)
        response = client.post("/api/admin/accounts/", {"username": "NEW100", "password": self.old_password}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()["data"]["account"]["must_change_password"])
        self.user.must_change_password = False
        self.user.save(update_fields=["must_change_password"])
        response = client.post(f"/api/admin/accounts/{encrypt_id(self.user.pk, 'user')}/reset-password/", {}, format="json")
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.must_change_password)
        self.assertTrue(self.user.check_password(response.json()["data"]["temporary_password"]))

    def test_admin_cannot_clear_flag_with_account_patch(self):
        client = APIClient()
        client.force_authenticate(self.admin)
        response = client.patch(f"/api/admin/accounts/{encrypt_id(self.user.pk, 'user')}/", {"must_change_password": False}, format="json")
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.must_change_password)

    def test_failed_password_save_does_not_clear_flag(self):
        token = self.login()["csrfToken"]
        old_hash = self.user.password
        original_save = User.save

        def failed_save(obj, *args, **kwargs):
            if "must_change_password" in kwargs.get("update_fields", []):
                raise RuntimeError("simulated storage failure")
            return original_save(obj, *args, **kwargs)

        self.client.raise_request_exception = False
        with patch.object(User, "save", new=failed_save):
            response = self.change(token)
        self.assertEqual(response.status_code, 500)
        self.user.refresh_from_db()
        self.assertTrue(self.user.must_change_password)
        self.assertEqual(self.user.password, old_hash)
