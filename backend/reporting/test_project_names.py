from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import UserAssignment
from organizations.models import Department, OrganizationalUnit
from .models import MajorWorkProject


class ProjectNameTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        department = Department.objects.create(code="NAME_TEST", name="Project name tests")
        cls.unit = OrganizationalUnit.objects.create(department=department, code="NAME_UNIT", name="Name unit")
        cls.user = get_user_model().objects.create_user(username="named_work_user", password="test-only-password", role="USER")
        UserAssignment.objects.create(user=cls.user, unit=cls.unit, module="MAJOR_WORKS")

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_name_is_saved_trimmed_and_returned_with_encrypted_id(self):
        response = self.client.post("/api/my/major-works/projects/", {"name": "  Canal renovation  "}, format="json")
        self.assertEqual(response.status_code, 201)
        data = response.json()["data"]
        self.assertEqual(data["name"], "Canal renovation")
        self.assertTrue(data["id"].startswith("eid_"))
        self.assertEqual(MajorWorkProject.objects.get().name, "Canal renovation")
        self.assertEqual(self.client.get("/api/my/major-works/projects/").json()["data"]["results"][0]["name"], "Canal renovation")
        self.assertEqual(self.client.get(f"/api/my/major-works/projects/{data['id']}/").json()["data"]["name"], "Canal renovation")

    def test_missing_blank_and_oversized_names_create_no_project(self):
        for payload in [{}, {"name": ""}, {"name": "   "}, {"name": "x" * 256}]:
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post("/api/my/major-works/projects/", payload, format="json").status_code, 400)
        self.assertFalse(MajorWorkProject.objects.exists())

    def test_legacy_unnamed_project_is_still_accessible(self):
        project = MajorWorkProject.objects.create(unit=self.unit, created_by=self.user)
        response = self.client.get("/api/my/major-works/projects/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["results"][0]["name"], "")
        self.assertEqual(project.name, "")

    def test_names_cannot_assign_another_unit_or_creator(self):
        other = OrganizationalUnit.objects.create(department=self.unit.department, code="OTHER_NAME", name="Other unit")
        from config.public_ids import encrypt_id
        response = self.client.post("/api/my/major-works/projects/", {"name": "Unauthorized", "unit_id": encrypt_id(other.pk, "unit")}, format="json")
        self.assertEqual(response.status_code, 404)
        self.assertFalse(MajorWorkProject.objects.exists())
