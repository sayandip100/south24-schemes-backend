from datetime import date
from unittest.mock import patch
import os
import subprocess
import sys

from django.core.cache import cache
from django.test import TestCase
from config.test_id_client import EncryptedAPIClient as APIClient, decode_response

from accounts.models import User, UserAssignment
from dynamic_forms.models import FormField, FormTemplate, FormVersion
from organizations.models import Department, OrganizationalUnit
from schemes.models import Scheme
from .models import DataEntry, EntryValue, MajorWorkProject, ReportingPeriod


class DataEntryAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.agri = Department.objects.create(code="AGRI", name="Agriculture")
        cls.health = Department.objects.create(code="HFW", name="Health")
        cls.works = Department.objects.create(code="PWD", name="Public Works")
        cls.unit = OrganizationalUnit.objects.create(department=cls.agri, code="AGRI", name="Agriculture unit")
        cls.other_unit = OrganizationalUnit.objects.create(department=cls.health, code="HFW", name="Health unit")
        cls.work_unit = OrganizationalUnit.objects.create(department=cls.works, code="PWD1", name="Works unit 1")
        cls.other_work_unit = OrganizationalUnit.objects.create(department=cls.works, code="PWD2", name="Works unit 2")
        cls.officer = User.objects.create_user(username="agri", password="test-only-password", role="USER")
        cls.other_officer = User.objects.create_user(username="health", password="test-only-password", role="USER")
        cls.work_officer = User.objects.create_user(username="works", password="test-only-password", role="USER")
        cls.other_work_officer = User.objects.create_user(username="works2", password="test-only-password", role="USER")
        cls.unassigned = User.objects.create_user(username="unassigned", role="USER")
        cls.admin = User.objects.create_user(username="admin", password="test-only-password", role="ADMIN")
        for user, unit, module in [
            (cls.officer, cls.unit, "SCHEMES"), (cls.other_officer, cls.other_unit, "SCHEMES"),
            (cls.work_officer, cls.work_unit, "MAJOR_WORKS"), (cls.other_work_officer, cls.other_work_unit, "MAJOR_WORKS"),
        ]:
            UserAssignment.objects.create(user=user, unit=unit, module=module)
        cls.scheme = Scheme.objects.create(department=cls.agri, code="MKSN", name="MKSN", category="STATE")
        cls.other_scheme = Scheme.objects.create(department=cls.health, code="HEALTH", name="Health scheme", category="CENTRAL")
        cls.template = FormTemplate.objects.create(scheme=cls.scheme, kind="SCHEME", name="MKSN form")
        cls.version = FormVersion.objects.create(template=cls.template, version_number=1, status="ACTIVE")
        cls.count_field = FormField.objects.create(version=cls.version, key="farmers", label="Farmers enrolled", data_type="INTEGER", required=True, validation_rules={"min": 0})
        cls.amount_field = FormField.objects.create(version=cls.version, key="amount", label="Amount", data_type="DECIMAL", required=False, validation_rules={"min": 0, "decimal_places": 2})
        cls.bool_field = FormField.objects.create(version=cls.version, key="completed", label="Completed", data_type="BOOLEAN", required=False)
        cls.date_field = FormField.objects.create(version=cls.version, key="event_date", label="Event date", data_type="DATE", required=False)
        cls.text_field = FormField.objects.create(version=cls.version, key="remarks", label="Remarks", data_type="TEXT", required=False, validation_rules={"max_length": 100})
        cls.other_template = FormTemplate.objects.create(scheme=cls.other_scheme, kind="SCHEME", name="Health form")
        cls.other_version = FormVersion.objects.create(template=cls.other_template, version_number=1, status="ACTIVE")
        cls.other_field = FormField.objects.create(version=cls.other_version, key="other", label="Other", data_type="INTEGER")
        cls.work_template = FormTemplate.objects.create(kind="MAJOR_WORKS", name="Shared Major Works")
        cls.work_version = FormVersion.objects.create(template=cls.work_template, version_number=1, status="ACTIVE")
        cls.description_field = FormField.objects.create(version=cls.work_version, key="description", label="Project description", data_type="TEXT", required=True)
        cls.status_field = FormField.objects.create(version=cls.work_version, key="status", label="Physical status", data_type="SELECT", options=[{"value": "ONGOING", "label": "Work going on"}, {"value": "COMPLETED", "label": "Completed"}])
        cls.period = ReportingPeriod.objects.create(name="December 2026", start_date=date(2026, 12, 1), end_date=date(2026, 12, 31))

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.client.force_authenticate(self.officer)

    def body(self, response, status=200):
        self.assertEqual(response.status_code, status, response.content)
        body = response.json()
        self.assertEqual(set(body), {"status_code", "message", "data"})
        self.assertEqual(body["status_code"], status)
        return decode_response(body["data"])

    def payload(self, **changes):
        return {
            "scheme_id": self.scheme.pk, "form_version_id": self.version.pk,
            "period_id": self.period.pk, "as_of_date": "2026-12-15",
            "values": [{"field_id": self.count_field.pk, "value": 0}], **changes,
        }

    def create_entry(self, **changes):
        return self.body(self.client.post("/api/my/entries/", self.payload(**changes), format="json"), 201)

    def test_lists_only_assigned_schemes_and_category_filter(self):
        data = self.body(self.client.get("/api/my/schemes/"))
        self.assertEqual([item["id"] for item in data], [self.scheme.pk])
        self.assertEqual(self.body(self.client.get("/api/my/schemes/?category=CENTRAL")), [])
        self.body(self.client.get("/api/my/schemes/?category=INVALID"), 400)

    def test_other_department_form_and_unit_are_hidden(self):
        self.body(self.client.get(f"/api/my/schemes/{self.other_scheme.pk}/form/"), 404)
        self.body(self.client.get(f"/api/my/schemes/?unit_id={self.other_unit.pk}"), 404)
        self.body(self.client.post("/api/my/entries/", self.payload(unit_id=self.other_unit.pk), format="json"), 404)

    def test_shared_form_is_identical_but_module_scoped(self):
        self.body(self.client.get("/api/my/major-works/form/"), 403)
        self.client.force_authenticate(self.work_officer)
        first = self.body(self.client.get("/api/my/major-works/form/"))
        self.client.force_authenticate(self.other_work_officer)
        second = self.body(self.client.get("/api/my/major-works/form/"))
        self.assertEqual(first, second)
        self.body(self.client.get("/api/my/schemes/"), 403)

    def test_form_field_metadata_and_draft_preview(self):
        self.version.status = "DRAFT"
        self.version.save(update_fields=["status"])
        form = self.body(self.client.get(f"/api/my/schemes/{self.scheme.pk}/form/"))
        self.assertFalse(form["can_create_entries"])
        self.assertEqual(form["fields"][0]["id"], self.count_field.pk)
        self.body(self.client.post("/api/my/entries/", self.payload(), format="json"), 409)

    def test_create_entry_zero_value_and_immediate_admin_visibility(self):
        entry = self.create_entry()
        self.assertEqual(entry["unit_id"], self.unit.pk)
        self.assertEqual(entry["values"][0]["value"], 0)
        self.assertEqual(EntryValue.objects.get().integer_value, 0)
        self.client.force_authenticate(self.admin)
        report = self.body(self.client.get("/api/admin/entries/"))
        self.assertEqual(report["count"], 1)
        self.assertEqual(report["results"][0]["id"], entry["id"])

    def test_area_reports_are_independent_and_preserve_historical_entries(self):
        from organizations.management.commands.apply_arm_field_review import coverage
        from .scheme_areas import AYUSHMAN_BHARAT

        self.body(self.client.post("/api/my/entries/", self.payload(area="Block: Baruipur"), format="json"), 400)
        legacy_field = FormField.objects.create(version=self.version, **coverage)
        historical = self.create_entry()
        self.scheme.code = AYUSHMAN_BHARAT
        self.scheme.save(update_fields=["code"])

        form = self.body(self.client.get(f"/api/my/schemes/{self.scheme.pk}/form/"))
        self.assertIn("Baruipur", form["area_groups"]["Block"])
        self.assertIn("Baruipur", form["area_groups"]["Municipality"])
        self.assertNotIn(legacy_field.pk, {field["id"] for field in form["fields"]})
        self.body(self.client.post("/api/my/entries/", self.payload(), format="json"), 400)
        self.body(self.client.post("/api/my/entries/", self.payload(area="Municipality: Gosaba"), format="json"), 400)

        block = self.create_entry(area="Block: Baruipur")
        municipality = self.create_entry(area="Municipality: Baruipur")
        self.body(self.client.post("/api/my/entries/", self.payload(area=block["area"]), format="json"), 409)
        filtered = self.body(self.client.get("/api/my/entries/", {"area": block["area"]}))
        self.assertEqual([entry["id"] for entry in filtered["results"]], [block["id"]])
        updated = self.body(self.client.patch(f"/api/my/entries/{municipality['id']}/", {"revision": 1}, format="json"))
        self.assertEqual(updated["area"], "Municipality: Baruipur")
        old_detail = self.body(self.client.get(f"/api/my/entries/{historical['id']}/"))
        self.assertEqual(old_detail["area"], "")
        self.assertIn(legacy_field.pk, {field["id"] for field in old_detail["form"]["fields"]})

        self.client.force_authenticate(self.admin)
        response = self.client.get("/api/admin/reports/entries/")
        self.assertEqual(response.status_code, 200, response.content)
        reports = response.json()["data"]["results"]
        self.assertEqual({entry["area"] for entry in reports}, {"", block["area"], municipality["area"]})

    def test_wrong_scheme_or_version_is_rejected(self):
        self.body(self.client.post("/api/my/entries/", self.payload(scheme_id=self.other_scheme.pk), format="json"), 404)
        self.body(self.client.post("/api/my/entries/", self.payload(form_version_id=self.other_version.pk), format="json"), 400)

    def test_required_foreign_duplicate_and_wrong_type_answers(self):
        invalid = [[], [{"field_id": self.other_field.pk, "value": 1}],
                   [{"field_id": self.count_field.pk, "value": 1}] * 2,
                   [{"field_id": self.count_field.pk, "value": True}],
                   [{"field_id": self.count_field.pk, "value": 1.5}],
                   [{"field_id": self.count_field.pk, "value": -1}]]
        for answers in invalid:
            with self.subTest(answers=answers):
                self.body(self.client.post("/api/my/entries/", self.payload(values=answers), format="json"), 400)
        self.assertEqual(DataEntry.objects.count(), 0)

    def test_decimal_date_text_boolean_values_and_precision(self):
        answers = [
            {"field_id": self.count_field.pk, "value": 10},
            {"field_id": self.amount_field.pk, "value": "1250.50"},
            {"field_id": self.bool_field.pk, "value": False},
            {"field_id": self.date_field.pk, "value": "2026-12-12"},
            {"field_id": self.text_field.pk, "value": ""},
        ]
        entry = self.create_entry(values=answers)
        self.assertEqual(EntryValue.objects.get(field=self.bool_field).boolean_value, False)
        updated = self.body(self.client.patch(f"/api/my/entries/{entry['id']}/", {"revision": 1, "values": [{"field_id": self.count_field.pk, "value": 11}]}, format="json"))
        self.assertEqual(updated["revision"], 2)
        self.assertEqual(EntryValue.objects.get(field=self.amount_field).decimal_value, 1250.5)
        self.body(self.client.patch(f"/api/my/entries/{entry['id']}/", {"revision": 2, "values": [{"field_id": self.amount_field.pk, "value": "1.123"}]}, format="json"), 400)
        self.body(self.client.patch(f"/api/my/entries/{entry['id']}/", {"revision": 2, "values": [{"field_id": self.amount_field.pk, "value": "1e99999"}]}, format="json"), 400)

    def test_duplicate_reports_are_conflicts_even_across_versions(self):
        self.create_entry()
        self.body(self.client.post("/api/my/entries/", self.payload(), format="json"), 409)
        self.version.status = "RETIRED"
        self.version.save(update_fields=["status"])
        version = FormVersion.objects.create(template=self.template, version_number=2, status="ACTIVE")
        field = FormField.objects.create(version=version, key="farmers", label="Farmers", data_type="INTEGER")
        self.body(self.client.post("/api/my/entries/", self.payload(form_version_id=version.pk, values=[{"field_id": field.pk, "value": 5}]), format="json"), 409)
        self.assertEqual(DataEntry.objects.count(), 1)

    def test_closed_period_and_outside_as_of_date(self):
        self.period.is_open = False
        self.period.save(update_fields=["is_open"])
        self.body(self.client.post("/api/my/entries/", self.payload(), format="json"), 400)
        self.period.is_open = True
        self.period.save(update_fields=["is_open"])
        self.body(self.client.post("/api/my/entries/", self.payload(as_of_date="2027-01-01"), format="json"), 400)

    def test_patch_revision_null_removal_and_required_validation(self):
        entry = self.create_entry(values=[{"field_id": self.count_field.pk, "value": 10}, {"field_id": self.amount_field.pk, "value": "1.25"}])
        url = f"/api/my/entries/{entry['id']}/"
        self.body(self.client.patch(url, {"revision": 99}, format="json"), 409)
        self.body(self.client.patch(url, {"values": []}, format="json"), 400)
        self.body(self.client.patch(url, {"revision": 1, "values": [{"field_id": self.count_field.pk, "value": None}]}, format="json"), 400)
        updated = self.body(self.client.patch(url, {"revision": 1, "values": [{"field_id": self.amount_field.pk, "value": None}]}, format="json"))
        self.assertEqual(len(updated["values"]), 1)
        self.assertEqual(updated["revision"], 2)

    def test_other_department_cannot_list_read_or_edit_entries(self):
        entry = self.create_entry()
        self.client.force_authenticate(self.other_officer)
        self.assertEqual(self.body(self.client.get("/api/my/entries/"))["count"], 0)
        self.body(self.client.get(f"/api/my/entries/{entry['id']}/"), 404)
        self.body(self.client.patch(f"/api/my/entries/{entry['id']}/", {"revision": 1}, format="json"), 404)

    def test_user_cannot_override_ownership_or_created_by(self):
        for extra in ({"created_by": self.admin.pk}, {"role": "ADMIN"}, {"status": "APPROVED"}):
            self.body(self.client.post("/api/my/entries/", self.payload(**extra), format="json"), 400)

    def test_major_works_project_and_entry_with_unit_isolation(self):
        self.client.force_authenticate(self.work_officer)
        project = self.body(self.client.post("/api/my/major-works/projects/", {"name": "Road renovation"}, format="json"), 201)
        self.assertEqual(project["unit_id"], self.work_unit.pk)
        payload = {
            "project_id": project["id"], "form_version_id": self.work_version.pk,
            "period_id": self.period.pk, "as_of_date": "2026-12-15",
            "values": [{"field_id": self.description_field.pk, "value": "Road repair"}, {"field_id": self.status_field.pk, "value": "ONGOING"}],
        }
        entry = self.body(self.client.post("/api/my/entries/", payload, format="json"), 201)
        self.assertIsNone(entry["scheme_id"])
        self.client.force_authenticate(self.other_work_officer)
        self.assertEqual(self.body(self.client.get("/api/my/major-works/projects/"))["count"], 0)
        self.body(self.client.get(f"/api/my/major-works/projects/{project['id']}/"), 404)
        self.body(self.client.post("/api/my/entries/", payload, format="json"), 404)

    def test_dropdown_rejects_unknown_options(self):
        self.client.force_authenticate(self.work_officer)
        project = self.body(self.client.post("/api/my/major-works/projects/", {"name": "Road renovation"}, format="json"), 201)
        payload = {"project_id": project["id"], "form_version_id": self.work_version.pk, "period_id": self.period.pk, "as_of_date": "2026-12-15", "values": [{"field_id": self.description_field.pk, "value": "A project"}, {"field_id": self.status_field.pk, "value": "INVALID"}]}
        self.body(self.client.post("/api/my/entries/", payload, format="json"), 400)
        self.assertEqual(DataEntry.objects.count(), 0)

    def test_multiple_assignments_require_explicit_unit(self):
        unit = OrganizationalUnit.objects.create(department=self.agri, code="AGRI2", name="Second agriculture unit")
        UserAssignment.objects.create(user=self.officer, unit=unit, module="SCHEMES")
        self.body(self.client.post("/api/my/entries/", self.payload(), format="json"), 400)
        entry = self.create_entry(unit_id=unit.pk)
        self.assertEqual(entry["unit_id"], unit.pk)

    def test_deactivated_assignment_unit_or_department_removes_access(self):
        entry = self.create_entry()
        self.unit.is_active = False
        self.unit.save(update_fields=["is_active"])
        self.body(self.client.get("/api/my/schemes/"), 403)
        self.body(self.client.get(f"/api/my/entries/{entry['id']}/"), 404)

    def test_admin_activation_and_period_management(self):
        self.body(self.client.post(f"/api/admin/form-versions/{self.version.pk}/activate/", {}, format="json"), 403)
        self.client.force_authenticate(self.admin)
        draft = FormVersion.objects.create(template=self.template, version_number=2)
        FormField.objects.create(version=draft, key="new", label="New field", data_type="INTEGER")
        self.body(self.client.post(f"/api/admin/form-versions/{draft.pk}/activate/", {}, format="json"))
        self.version.refresh_from_db()
        self.assertEqual(self.version.status, "RETIRED")
        period = self.body(self.client.post("/api/admin/reporting-periods/", {"name": "January 2027", "start_date": "2027-01-01", "end_date": "2027-01-31"}, format="json"), 201)
        self.body(self.client.patch(f"/api/admin/reporting-periods/{period['id']}/", {"is_open": False}, format="json"))
        self.assertFalse(ReportingPeriod.objects.get(pk=period["id"]).is_open)

    def test_existing_entries_keep_and_can_update_historical_form(self):
        entry = self.create_entry()
        self.client.force_authenticate(self.admin)
        draft = FormVersion.objects.create(template=self.template, version_number=2)
        FormField.objects.create(version=draft, key="new", label="New field", data_type="INTEGER")
        self.body(self.client.post(f"/api/admin/form-versions/{draft.pk}/activate/", {}, format="json"))
        self.client.force_authenticate(self.officer)
        old = self.body(self.client.get(f"/api/my/entries/{entry['id']}/"))
        self.assertEqual(old["form"]["form_version_id"], self.version.pk)
        self.body(self.client.patch(f"/api/my/entries/{entry['id']}/", {"revision": 1, "values": [{"field_id": self.count_field.pk, "value": 20}]}, format="json"))

    def test_cache_outage_does_not_bypass_permissions_or_hide_forms(self):
        with patch("reporting.services.cache.get", side_effect=ConnectionError), patch("reporting.services.cache.set", side_effect=ConnectionError):
            form = self.body(self.client.get(f"/api/my/schemes/{self.scheme.pk}/form/"))
        self.assertEqual(form["form_version_id"], self.version.pk)
        self.client.force_authenticate(self.other_officer)
        self.body(self.client.get(f"/api/my/schemes/{self.scheme.pk}/form/"), 404)

    def test_pagination_and_anonymous_access(self):
        self.create_entry()
        self.assertEqual(self.body(self.client.get("/api/my/entries/?page=1"))["count"], 1)
        self.client.force_authenticate(None)
        self.body(self.client.get("/api/my/schemes/"), 403)

    def test_real_session_writes_require_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.officer)
        self.body(client.post("/api/my/entries/", self.payload(), format="json"), 403)
        token = self.body(client.get("/api/auth/csrf/"))["csrfToken"]
        self.body(client.post("/api/my/entries/", self.payload(), format="json", HTTP_X_CSRFTOKEN=token), 201)

    def test_failure_while_writing_answers_rolls_back_entry(self):
        self.client.raise_request_exception = False
        with patch("reporting.services.replace_answers", side_effect=RuntimeError("simulated storage failure")):
            self.body(self.client.post("/api/my/entries/", self.payload(), format="json"), 500)
        self.assertEqual(DataEntry.objects.count(), 0)
        self.assertEqual(EntryValue.objects.count(), 0)

    def test_invalid_field_configuration_cannot_be_activated(self):
        draft = FormVersion.objects.create(template=self.template, version_number=2)
        FormField.objects.create(version=draft, key="bad", label="Bad", data_type="DECIMAL", validation_rules={"decimal_places": 8})
        self.client.force_authenticate(self.admin)
        self.body(self.client.post(f"/api/admin/form-versions/{draft.pk}/activate/", {}, format="json"), 409)
        self.version.refresh_from_db()
        self.assertEqual(self.version.status, "ACTIVE")

    def test_first_request_in_fresh_process_loads_middleware_and_renderer(self):
        environment = {**os.environ, "DJANGO_SETTINGS_MODULE": "config.test_settings", "PYTHONDONTWRITEBYTECODE": "1"}
        code = (
            "import django; django.setup(); "
            "from django.test import Client; "
            "response = Client().get('/api/auth/csrf/'); "
            "assert response.status_code == 200; "
            "assert response.json()['status_code'] == 200"
        )
        result = subprocess.run([sys.executable, "-c", code], env=environment, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
