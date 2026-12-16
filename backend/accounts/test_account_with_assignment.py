from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from config.public_ids import decrypt_id, encrypt_id
from organizations.models import Department, OrganizationalUnit
from schemes.models import Scheme
from .models import User, UserAssignment


class AccountWithAssignmentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(username="admin", password="test-admin-password", role="ADMIN")
        cls.department = Department.objects.create(code="DMEEO", name="Mass Education")
        cls.unit = OrganizationalUnit.objects.create(department=cls.department, code="DMEEO_DISTRICT", name="DMEEO district")
        cls.scheme = Scheme.objects.create(department=cls.department, code="SCH", name="Scholarship", category="CENTRAL")

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def payload(self, **changes):
        return {
            "username": "DMEEO101", "password": "Long-test-account-password!728",
            "role": "USER", "assignment": {
                "department_id": encrypt_id(self.department.pk, "department"), "module": "SCHEMES",
            }, **changes,
        }

    def test_department_account_and_assignment_created_together(self):
        response = self.client.post("/api/admin/accounts/", self.payload(), format="json")
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(set(body), {"status_code", "message", "data"})
        account = body["data"]["account"]
        user = User.objects.get(pk=decrypt_id(account["id"], "user"))
        self.assertTrue(user.check_password(self.payload()["password"]))
        self.assertNotEqual(user.password, self.payload()["password"])
        assignment = user.assignments.get()
        self.assertEqual(assignment.unit_id, self.unit.pk)
        self.assertEqual(assignment.module, "SCHEMES")
        self.assertEqual(decrypt_id(account["assignments"][0]["unit_id"], "unit"), self.unit.pk)
        self.assertNotIn("temporary_password", body["data"])
        self.assertTrue(user.must_change_password)
        self.client.force_authenticate(user)
        self.assertEqual(self.client.get("/api/my/schemes/").status_code, 403)
        changed = self.client.post("/api/auth/change-password/", {
            "current_password": self.payload()["password"],
            "new_password": "Personal-test-password!753",
            "confirm_password": "Personal-test-password!753",
        }, format="json")
        self.assertEqual(changed.status_code, 200, changed.content)
        user.refresh_from_db()
        self.client.force_authenticate(user)
        response = self.client.get("/api/my/schemes/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(decrypt_id(response.json()["data"][0]["id"], "scheme"), self.scheme.pk)

    def test_major_works_account_uses_explicit_unit_and_generated_password(self):
        payload = self.payload(assignment={"unit_id": encrypt_id(self.unit.pk, "unit"), "module": "MAJOR_WORKS"})
        payload.pop("password")
        response = self.client.post("/api/admin/accounts/", payload, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()["data"]
        user = User.objects.get(username="DMEEO101")
        self.assertTrue(user.check_password(data["temporary_password"]))
        self.assertEqual(user.assignments.get().module, "MAJOR_WORKS")

    def test_department_with_multiple_units_requires_explicit_choice(self):
        second = OrganizationalUnit.objects.create(department=self.department, code="DMEEO2", name="Second unit")
        response = self.client.post("/api/admin/accounts/", self.payload(), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(username="DMEEO101").exists())
        payload = self.payload(assignment={"department_id": encrypt_id(self.department.pk, "department"), "unit_id": encrypt_id(second.pk, "unit"), "module": "SCHEMES"})
        response = self.client.post("/api/admin/accounts/", payload, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(User.objects.get(username="DMEEO101").assignments.get().unit_id, second.pk)

    def test_unit_must_match_selected_department(self):
        other = Department.objects.create(code="OTHER", name="Other")
        payload = self.payload(assignment={"department_id": encrypt_id(other.pk, "department"), "unit_id": encrypt_id(self.unit.pk, "unit"), "module": "SCHEMES"})
        response = self.client.post("/api/admin/accounts/", payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(username="DMEEO101").exists())

    def test_inactive_unit_failure_rolls_back_account(self):
        self.unit.is_active = False
        self.unit.save(update_fields=["is_active"])
        payload = self.payload(assignment={"unit_id": encrypt_id(self.unit.pk, "unit"), "module": "SCHEMES"})
        response = self.client.post("/api/admin/accounts/", payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(username="DMEEO101").exists())
        self.assertEqual(UserAssignment.objects.count(), 0)

    def test_inactive_department_or_missing_unit_rejected(self):
        self.department.is_active = False
        self.department.save(update_fields=["is_active"])
        response = self.client.post("/api/admin/accounts/", self.payload(), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(username="DMEEO101").exists())
        response = self.client.post("/api/admin/accounts/", self.payload(assignment={"unit_id": encrypt_id(999999, "unit"), "module": "MAJOR_WORKS"}), format="json")
        self.assertEqual(response.status_code, 404)
        self.assertFalse(User.objects.filter(username="DMEEO101").exists())

    def test_major_works_requires_unit_not_department_only(self):
        response = self.client.post("/api/admin/accounts/", self.payload(assignment={"department_id": encrypt_id(self.department.pk, "department"), "module": "MAJOR_WORKS"}), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(username="DMEEO101").exists())

    def test_assignment_rejects_raw_and_wrong_resource_ids(self):
        for value in [self.department.pk, encrypt_id(self.department.pk, "unit")]:
            payload = self.payload(assignment={"department_id": value, "module": "SCHEMES"})
            response = self.client.post("/api/admin/accounts/", payload, format="json")
            self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(username="DMEEO101").exists())

    def test_admin_or_inactive_creation_cannot_include_assignment(self):
        for changes in [{"role": "ADMIN"}, {"is_active": False}]:
            response = self.client.post("/api/admin/accounts/", self.payload(**changes), format="json")
            self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(username="DMEEO101").exists())

    def test_assignment_storage_failure_rolls_back_account(self):
        self.client.raise_request_exception = False
        with patch("accounts.admin_services.save_assignment", side_effect=RuntimeError("simulated assignment failure")):
            response = self.client.post("/api/admin/accounts/", self.payload(), format="json")
        self.assertEqual(response.status_code, 500)
        self.assertFalse(User.objects.filter(username="DMEEO101").exists())
        self.assertEqual(UserAssignment.objects.count(), 0)

    def test_combined_creation_does_not_open_assignment_changes_on_patch(self):
        response = self.client.patch(f"/api/admin/accounts/{encrypt_id(self.admin.pk, 'user')}/", {"assignment": {"unit_id": encrypt_id(self.unit.pk, "unit"), "module": "SCHEMES"}}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_non_admin_cannot_use_combined_creation(self):
        user = User.objects.create_user(username="officer", role="USER")
        self.client.force_authenticate(user)
        response = self.client.post("/api/admin/accounts/", self.payload(), format="json")
        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(username="DMEEO101").exists())
