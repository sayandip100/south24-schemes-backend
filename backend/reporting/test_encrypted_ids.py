import base64

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from config.public_ids import decrypt_id, encrypt_id
from . import test_data_entry_api as fixtures
from .models import DataEntry


class EncryptedIDAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        fixtures.DataEntryAPITests.setUpTestData.__func__(cls)

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.officer)

    def payload(self):
        return {
            "scheme_id": encrypt_id(self.scheme.pk, "scheme"),
            "form_version_id": encrypt_id(self.version.pk, "form_version"),
            "period_id": encrypt_id(self.period.pk, "period"),
            "as_of_date": "2026-12-15",
            "values": [{"field_id": encrypt_id(self.count_field.pk, "field"), "value": 250}],
        }

    def test_scheme_tokens_are_stable_and_work_in_path_and_filter(self):
        first = self.client.get("/api/my/schemes/").json()["data"][0]
        second = self.client.get("/api/my/schemes/").json()["data"][0]
        self.assertEqual(first["id"], second["id"])
        self.assertTrue(first["id"].startswith("eid_"))
        self.assertEqual(decrypt_id(first["id"], "scheme"), self.scheme.pk)
        self.assertEqual(decrypt_id(first["department_id"], "department"), self.agri.pk)
        self.assertEqual(decrypt_id(first["unit_ids"][0], "unit"), self.unit.pk)
        response = self.client.get(f"/api/my/schemes/{first['id']}/form/")
        self.assertEqual(response.status_code, 200)
        field = response.json()["data"]["fields"][0]
        self.assertEqual(decrypt_id(field["id"], "field"), self.count_field.pk)
        response = self.client.get("/api/my/schemes/", {"unit_id": first["unit_ids"][0]})
        self.assertEqual(response.status_code, 200)

    def test_create_and_patch_entry_using_only_api_returned_ids(self):
        scheme = self.client.get("/api/my/schemes/").json()["data"][0]
        form = self.client.get(f"/api/my/schemes/{scheme['id']}/form/").json()["data"]
        period = self.client.get("/api/my/reporting-periods/").json()["data"][0]
        count_field = next(field for field in form["fields"] if field["key"] == "farmers")
        payload = {
            "scheme_id": scheme["id"], "form_version_id": form["form_version_id"],
            "period_id": period["id"], "as_of_date": "2026-12-15",
            "values": [{"field_id": count_field["id"], "value": 250}],
        }
        response = self.client.post("/api/my/entries/", payload, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        entry = response.json()["data"]
        self.assertEqual(entry["revision"], 1)
        self.assertEqual(entry["values"][0]["value"], 250)
        self.assertEqual(decrypt_id(entry["id"], "entry"), DataEntry.objects.get().pk)
        self.assertEqual(entry["scheme_id"], scheme["id"])
        self.assertEqual(entry["values"][0]["field_id"], count_field["id"])
        self.assertEqual(decrypt_id(entry["created_by"], "user"), self.officer.pk)
        response = self.client.patch(f"/api/my/entries/{entry['id']}/", {"revision": 1, "values": [{"field_id": count_field["id"], "value": 251}]}, format="json")
        self.assertEqual(response.status_code, 200, response.content)

    def test_login_and_about_hide_user_unit_department_ids(self):
        response = self.client.get("/api/auth/about/")
        user = response.json()["data"]
        self.assertEqual(decrypt_id(user["id"], "user"), self.officer.pk)
        self.assertEqual(decrypt_id(user["assignments"][0]["unit_id"], "unit"), self.unit.pk)
        self.client.force_authenticate(None)
        csrf = self.client.get("/api/auth/csrf/").json()["data"]["csrfToken"]
        response = self.client.post("/api/auth/login/", {"username": self.officer.username, "password": "test-only-password"}, format="json", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(decrypt_id(response.json()["data"]["user"]["id"], "user"), self.officer.pk)

    def test_raw_numeric_path_body_and_query_ids_are_rejected(self):
        self.assertEqual(self.client.get(f"/api/my/schemes/{self.scheme.pk}/form/").status_code, 404)
        payload = self.payload()
        payload["scheme_id"] = self.scheme.pk
        self.assertEqual(self.client.post("/api/my/entries/", payload, format="json").status_code, 400)
        self.assertEqual(self.client.get("/api/my/schemes/", {"unit_id": self.unit.pk}).status_code, 400)

    def test_tampered_and_cross_resource_tokens_are_rejected(self):
        token = encrypt_id(self.scheme.pk, "scheme")
        position = len(token) // 2
        altered = token[:position] + ("A" if token[position] != "A" else "B") + token[position + 1:]
        self.assertEqual(self.client.get(f"/api/my/schemes/{altered}/form/").status_code, 404)
        payload = self.payload()
        payload["values"][0]["field_id"] = token
        self.assertEqual(self.client.post("/api/my/entries/", payload, format="json").status_code, 400)
        wrong_resource = encrypt_id(self.scheme.pk, "unit")
        self.assertEqual(self.client.get(f"/api/my/schemes/{wrong_resource}/form/").status_code, 404)

    def test_encrypted_other_department_id_still_denies_access(self):
        token = encrypt_id(self.other_scheme.pk, "scheme")
        self.assertEqual(self.client.get(f"/api/my/schemes/{token}/form/").status_code, 404)

    def test_validation_errors_use_the_same_encrypted_field_id(self):
        payload = self.payload()
        token = payload["values"][0]["field_id"]
        payload["values"][0]["value"] = -1
        response = self.client.post("/api/my/entries/", payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn(token, response.json()["data"]["errors"]["values"])

    def test_key_change_invalidates_old_tokens(self):
        token = encrypt_id(self.scheme.pk, "scheme")
        other_key = base64.urlsafe_b64encode(bytes(reversed(range(64)))).decode("ascii")
        with override_settings(API_ID_ENCRYPTION_KEY=other_key):
            with self.assertRaises(ValueError):
                decrypt_id(token, "scheme")

    def test_major_works_project_ids_round_trip(self):
        self.client.force_authenticate(self.work_officer)
        project_response = self.client.post("/api/my/major-works/projects/", {"name": "Road renovation"}, format="json")
        self.assertEqual(project_response.status_code, 201)
        project = project_response.json()["data"]
        self.assertIsInstance(project["id"], str)
        self.assertEqual(self.client.get(f"/api/my/major-works/projects/{project['id']}/").status_code, 200)
        form = self.client.get("/api/my/major-works/form/").json()["data"]
        period = self.client.get("/api/my/reporting-periods/").json()["data"][0]
        response = self.client.post("/api/my/entries/", {
            "project_id": project["id"], "form_version_id": form["form_version_id"],
            "period_id": period["id"], "as_of_date": "2026-12-15",
            "values": [
                {"field_id": next(field["id"] for field in form["fields"] if field["key"] == "description"), "value": "Road repair"},
                {"field_id": next(field["id"] for field in form["fields"] if field["key"] == "status"), "value": "ONGOING"},
            ],
        }, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["data"]["project_id"], project["id"])

    def test_admin_activation_and_period_ids_are_encrypted(self):
        self.client.force_authenticate(self.admin)
        version = self.client.get("/api/admin/form-versions/").json()["data"]["results"][0]
        response = self.client.post(f"/api/admin/form-versions/{version['form_version_id']}/activate/", {}, format="json")
        self.assertEqual(response.status_code, 200)
        period = self.client.get("/api/admin/reporting-periods/").json()["data"][0]
        response = self.client.patch(f"/api/admin/reporting-periods/{period['id']}/", {"is_open": False}, format="json")
        self.assertEqual(response.status_code, 200)
