from django.test import TestCase
from rest_framework.test import APIClient

from config.public_ids import decrypt_id, encrypt_id
from organizations.models import Department, OrganizationalUnit
from schemes.models import Scheme
from .models import User, UserAssignment


class AdminManagementAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(username="app_admin", password="test-only-admin-password", role="ADMIN")
        cls.user = User.objects.create_user(username="AGRI100", password="test-only-officer-password", role="USER")
        cls.department = Department.objects.create(code="AGRI", name="Agriculture")
        cls.unit = OrganizationalUnit.objects.create(department=cls.department, code="AGRI_DISTRICT", name="Agriculture District Office")
        cls.scheme = Scheme.objects.create(department=cls.department, code="MKSN", name="MKSN", category="STATE")
        cls.assignment = UserAssignment.objects.create(user=cls.user, unit=cls.unit, module="SCHEMES")

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def body(self, response, expected=200):
        self.assertEqual(response.status_code, expected, response.content)
        result = response.json()
        self.assertEqual(set(result), {"status_code", "message", "data"})
        self.assertEqual(result["status_code"], expected)
        self.assertEqual(response["Cache-Control"], "no-store")
        return result["data"]

    def url(self, kind, pk, resource):
        return f"/api/admin/{kind}/{encrypt_id(pk, resource)}/"

    def test_department_create_list_get_update_and_soft_deactivate(self):
        item = self.body(self.client.post("/api/admin/departments/", {"code": "hfw", "name": "Health"}, format="json"), 201)
        pk = decrypt_id(item["id"], "department")
        self.assertEqual(item["code"], "HFW")
        self.assertEqual(item["unit_count"], 0)
        url = self.url("departments", pk, "department")
        self.assertEqual(self.body(self.client.get(url))["name"], "Health")
        self.body(self.client.patch(url, {"name": "Health and Family Welfare"}, format="json"))
        self.body(self.client.delete(url))
        self.assertFalse(Department.objects.get(pk=pk).is_active)
        filtered = self.body(self.client.get("/api/admin/departments/", {"is_active": "false", "q": "health"}))
        self.assertEqual(filtered["count"], 1)

    def test_department_counts_and_duplicate_code(self):
        item = self.body(self.client.get(self.url("departments", self.department.pk, "department")))
        self.assertEqual(item["unit_count"], 1)
        self.assertEqual(item["scheme_count"], 1)
        self.body(self.client.post("/api/admin/departments/", {"code": "agri", "name": "Duplicate"}, format="json"), 409)
        self.body(self.client.post("/api/admin/departments/", {"code": "bad code", "name": "Invalid"}, format="json"), 400)

    def test_units_use_encrypted_department_and_unit_ids(self):
        item = self.body(self.client.post("/api/admin/units/", {"department_id": encrypt_id(self.department.pk, "department"), "code": "AGRI_BLOCK", "name": "Block office"}, format="json"), 201)
        pk = decrypt_id(item["id"], "unit")
        self.assertEqual(decrypt_id(item["department_id"], "department"), self.department.pk)
        listed = self.body(self.client.get("/api/admin/units/", {"department_id": item["department_id"], "q": "block"}))
        self.assertEqual(listed["count"], 1)
        url = self.url("units", pk, "unit")
        self.body(self.client.patch(url, {"name": "Updated block office"}, format="json"))
        self.body(self.client.delete(url))
        self.assertFalse(OrganizationalUnit.objects.get(pk=pk).is_active)

    def test_used_unit_cannot_move_departments(self):
        other = Department.objects.create(code="HFW", name="Health")
        self.body(self.client.patch(self.url("units", self.unit.pk, "unit"), {"department_id": encrypt_id(other.pk, "department")}, format="json"), 409)
        self.unit.refresh_from_db()
        self.assertEqual(self.unit.department_id, self.department.pk)

    def test_unused_unit_can_move_to_active_department(self):
        other = Department.objects.create(code="HFW", name="Health")
        unit = OrganizationalUnit.objects.create(department=self.department, code="NEW", name="Unused unit")
        self.body(self.client.patch(self.url("units", unit.pk, "unit"), {"department_id": encrypt_id(other.pk, "department")}, format="json"))
        unit.refresh_from_db()
        self.assertEqual(unit.department_id, other.pk)

    def test_create_unit_in_inactive_department_rejected(self):
        self.department.is_active = False
        self.department.save(update_fields=["is_active"])
        self.body(self.client.post("/api/admin/units/", {"department_id": encrypt_id(self.department.pk, "department"), "code": "NEW", "name": "New"}, format="json"), 400)

    def test_account_creation_generates_password_and_stores_hash(self):
        data = self.body(self.client.post("/api/admin/accounts/", {"username": "DMEEO100"}, format="json"), 201)
        password = data["temporary_password"]
        account = data["account"]
        user = User.objects.get(pk=decrypt_id(account["id"], "user"))
        self.assertEqual(len(password), 20)
        self.assertTrue(user.check_password(password))
        self.assertNotEqual(user.password, password)
        self.assertEqual(user.role, "USER")
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertNotIn("password", account)
        listed = self.body(self.client.get("/api/admin/accounts/", {"q": "DMEEO"}))
        self.assertEqual(listed["count"], 1)
        self.assertNotIn(password, str(listed))
        self.assertNotIn(user.password, str(listed))

    def test_custom_password_is_validated_and_never_echoed(self):
        payload = {"username": "NEW100", "password": "Long-test-only-password!728"}
        data = self.body(self.client.post("/api/admin/accounts/", payload, format="json"), 201)
        self.assertNotIn("temporary_password", data)
        self.assertNotIn(payload["password"], str(data))
        self.assertTrue(User.objects.get(username="NEW100").check_password(payload["password"]))
        self.body(self.client.post("/api/admin/accounts/", {"username": "WEAK100", "password": "123"}, format="json"), 400)
        self.assertFalse(User.objects.filter(username="WEAK100").exists())

    def test_case_insensitive_duplicate_username_and_forbidden_flags(self):
        self.body(self.client.post("/api/admin/accounts/", {"username": "agri100"}, format="json"), 409)
        self.body(self.client.post("/api/admin/accounts/", {"username": "BAD100", "is_superuser": True}, format="json"), 400)
        self.body(self.client.post("/api/admin/accounts/", {"username": "BAD100", "is_staff": True}, format="json"), 400)
        self.assertFalse(User.objects.filter(username="BAD100").exists())

    def test_account_profile_update_and_deactivation(self):
        url = self.url("accounts", self.user.pk, "user")
        data = self.body(self.client.patch(url, {"first_name": "Officer", "email": "officer@example.test"}, format="json"))
        self.assertEqual(data["first_name"], "Officer")
        self.assertEqual(decrypt_id(data["assignments"][0]["id"], "assignment"), self.assignment.pk)
        self.body(self.client.delete(url))
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        self.assertTrue(UserAssignment.objects.filter(pk=self.assignment.pk).exists())
        self.body(self.client.patch(url, {"is_active": True}, format="json"))

    def test_password_reset_uses_new_hash_and_invalidates_existing_session(self):
        officer_client = APIClient()
        officer_client.force_login(self.user)
        old_hash = self.user.password
        url = self.url("accounts", self.user.pk, "user") + "reset-password/"
        data = self.body(self.client.post(url, {}, format="json"))
        self.user.refresh_from_db()
        self.assertNotEqual(self.user.password, old_hash)
        self.assertTrue(self.user.check_password(data["temporary_password"]))
        self.assertEqual(officer_client.get("/api/auth/about/").status_code, 403)

    def test_custom_password_reset_does_not_echo_password(self):
        url = self.url("accounts", self.user.pk, "user") + "reset-password/"
        password = "New-test-only-password!482"
        data = self.body(self.client.post(url, {"new_password": password}, format="json"))
        self.assertNotIn("temporary_password", data)
        self.assertNotIn(password, str(data))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(password))
        old_hash = self.user.password
        self.body(self.client.post(url, {"new_password": "123"}, format="json"), 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.password, old_hash)

    def test_account_deactivation_denies_an_existing_session(self):
        officer_client = APIClient()
        officer_client.force_login(self.user)
        self.assertEqual(officer_client.get("/api/auth/about/").status_code, 200)
        self.body(self.client.delete(self.url("accounts", self.user.pk, "user")))
        self.assertEqual(officer_client.get("/api/auth/about/").status_code, 403)

    def test_admin_self_reset_rotates_but_preserves_current_session(self):
        client = APIClient()
        client.force_login(self.admin)
        old_session = client.cookies["sessionid"].value
        url = self.url("accounts", self.admin.pk, "user") + "reset-password/"
        response = client.post(url, {"new_password": "Updated-admin-test-password!742"}, format="json")
        self.body(response)
        self.assertNotEqual(client.cookies["sessionid"].value, old_session)
        self.assertEqual(client.get("/api/admin/accounts/").status_code, 403)
        self.assertTrue(client.get("/api/auth/about/").json()["data"]["must_change_password"])

    def test_account_patch_cannot_change_password(self):
        self.body(self.client.patch(self.url("accounts", self.user.pk, "user"), {"password": "Other-test-password!92"}, format="json"), 400)

    def test_admin_cannot_deactivate_or_demote_self(self):
        url = self.url("accounts", self.admin.pk, "user")
        self.body(self.client.patch(url, {"role": "USER"}, format="json"), 409)
        self.body(self.client.delete(url), 409)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertEqual(self.admin.role, "ADMIN")

    def test_promotion_requires_removing_data_entry_assignments(self):
        url = self.url("accounts", self.user.pk, "user")
        self.body(self.client.patch(url, {"role": "ADMIN"}, format="json"), 409)
        self.assignment.delete()
        self.body(self.client.patch(url, {"role": "ADMIN"}, format="json"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, "ADMIN")
        self.assertFalse(self.user.is_superuser)

    def test_assignments_create_read_update_and_revoke(self):
        user = User.objects.create_user(username="DMEEO100", role="USER")
        unit = OrganizationalUnit.objects.create(department=self.department, code="SECOND", name="Second unit")
        payload = {"user_id": encrypt_id(user.pk, "user"), "unit_id": encrypt_id(unit.pk, "unit"), "module": "SCHEMES"}
        item = self.body(self.client.post("/api/admin/assignments/", payload, format="json"), 201)
        pk = decrypt_id(item["id"], "assignment")
        self.assertEqual(decrypt_id(item["user_id"], "user"), user.pk)
        self.assertTrue(item["is_effective"])
        url = self.url("assignments", pk, "assignment")
        self.assertEqual(self.body(self.client.get(url))["module"], "SCHEMES")
        self.body(self.client.patch(url, {"module": "MAJOR_WORKS"}, format="json"))
        filtered = self.body(self.client.get("/api/admin/assignments/", {"user_id": item["user_id"], "module": "MAJOR_WORKS"}))
        self.assertEqual(filtered["count"], 1)
        self.body(self.client.delete(url))
        self.assertFalse(UserAssignment.objects.filter(pk=pk).exists())

    def test_duplicate_assignment_is_conflict(self):
        self.body(self.client.post("/api/admin/assignments/", {"user_id": encrypt_id(self.user.pk, "user"), "unit_id": encrypt_id(self.unit.pk, "unit"), "module": "SCHEMES"}, format="json"), 409)
        self.assertEqual(UserAssignment.objects.count(), 1)

    def test_admin_or_inactive_accounts_cannot_receive_assignments(self):
        payload = {"user_id": encrypt_id(self.admin.pk, "user"), "unit_id": encrypt_id(self.unit.pk, "unit"), "module": "SCHEMES"}
        self.body(self.client.post("/api/admin/assignments/", payload, format="json"), 400)
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        payload["user_id"] = encrypt_id(self.user.pk, "user")
        self.body(self.client.post("/api/admin/assignments/", payload, format="json"), 400)

    def test_assignment_revocation_removes_user_scheme_access(self):
        officer_client = APIClient()
        officer_client.force_authenticate(self.user)
        self.assertEqual(officer_client.get("/api/my/schemes/").status_code, 200)
        self.body(self.client.delete(self.url("assignments", self.assignment.pk, "assignment")))
        self.assertEqual(officer_client.get("/api/my/schemes/").status_code, 403)

    def test_department_and_unit_deactivation_remove_effective_access(self):
        officer_client = APIClient()
        officer_client.force_authenticate(self.user)
        self.body(self.client.delete(self.url("departments", self.department.pk, "department")))
        self.assertEqual(officer_client.get("/api/my/schemes/").status_code, 403)
        assignment = self.body(self.client.get(self.url("assignments", self.assignment.pk, "assignment")))
        self.assertFalse(assignment["is_effective"])
        self.assertTrue(Scheme.objects.filter(pk=self.scheme.pk).exists())

    def test_non_admin_and_anonymous_cannot_manage_any_resource(self):
        for user in (self.user, None):
            self.client.force_authenticate(user)
            for resource in ("departments", "units", "accounts", "assignments"):
                self.assertEqual(self.client.get(f"/api/admin/{resource}/").status_code, 403)
                self.assertEqual(self.client.post(f"/api/admin/{resource}/", {}, format="json").status_code, 403)

    def test_raw_ids_wrong_resource_and_tampered_tokens_rejected(self):
        self.body(self.client.get(f"/api/admin/departments/{self.department.pk}/"), 404)
        self.body(self.client.get(self.url("departments", self.unit.pk, "unit")), 404)
        self.body(self.client.post("/api/admin/units/", {"department_id": self.department.pk, "code": "NEW", "name": "New"}, format="json"), 400)
        self.body(self.client.get("/api/admin/assignments/", {"user_id": self.user.pk}), 400)
        token = encrypt_id(self.department.pk, "department")
        token = token[:10] + ("A" if token[10] != "A" else "B") + token[11:]
        self.body(self.client.get(f"/api/admin/departments/{token}/"), 404)

    def test_real_admin_session_requires_csrf_on_writes(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(client.post("/api/admin/departments/", {"code": "HFW", "name": "Health"}, format="json").status_code, 403)
        token = client.get("/api/auth/csrf/").json()["data"]["csrfToken"]
        response = client.post("/api/admin/departments/", {"code": "HFW", "name": "Health"}, format="json", HTTP_X_CSRFTOKEN=token)
        self.body(response, 201)

    def test_paginated_lists_and_invalid_filters(self):
        for resource in ("departments", "units", "accounts", "assignments"):
            result = self.body(self.client.get(f"/api/admin/{resource}/?page=1&q="))
            self.assertIn("count", result)
            self.assertIn("results", result)
            self.assertGreaterEqual(result["count"], 1)
        self.body(self.client.get("/api/admin/accounts/?role=SUPERUSER"), 400)
        self.body(self.client.get("/api/admin/assignments/?module=OTHER"), 400)
