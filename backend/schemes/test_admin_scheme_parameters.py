from datetime import date
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User, UserAssignment
from config.public_ids import decrypt_id, encrypt_id
from dynamic_forms.models import FormField, FormTemplate, FormVersion
from organizations.models import Department, OrganizationalUnit
from reporting.models import DataEntry, ReportingPeriod
from reporting.services import form_fields_cache_key
from .models import Scheme


class SchemeParameterAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(username="admin", role="ADMIN")
        cls.officer = User.objects.create_user(username="officer", role="USER")
        cls.department = Department.objects.create(code="AGRI", name="Agriculture")
        cls.unit = OrganizationalUnit.objects.create(department=cls.department, code="AGRI", name="Agriculture office")
        UserAssignment.objects.create(user=cls.officer, unit=cls.unit, module="SCHEMES")
        cls.scheme = Scheme.objects.create(department=cls.department, code="MKSN", name="MKSN", category="STATE")
        cls.template = FormTemplate.objects.create(scheme=cls.scheme, kind="SCHEME", name="MKSN form")
        cls.version = FormVersion.objects.create(template=cls.template, version_number=1, status="ACTIVE")
        cls.field = FormField.objects.create(version=cls.version, key="farmers", label="Farmers", data_type="INTEGER", unit="farmers", measurement_basis="CUMULATIVE", validation_rules={"min": 0})
        cls.major_template = FormTemplate.objects.create(kind="MAJOR_WORKS", name="Shared Major Works")
        cls.major_version = FormVersion.objects.create(template=cls.major_template, version_number=1, status="DRAFT")
        cls.period = ReportingPeriod.objects.create(name="December 2026", start_date=date(2026, 12, 1), end_date=date(2026, 12, 31))

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        cache.clear()

    def body(self, response, expected=200):
        self.assertEqual(response.status_code, expected, response.content)
        result = response.json()
        self.assertEqual(set(result), {"status_code", "message", "data"})
        self.assertEqual(result["status_code"], expected)
        return result["data"]

    def url(self, resource, pk, kind):
        return f"/api/admin/{resource}/{encrypt_id(pk, kind)}/"

    def version_url(self, pk):
        return self.url("form-versions", pk, "form_version")

    def new_scheme_payload(self, **changes):
        return {"department_id": encrypt_id(self.department.pk, "department"), "code": "NEW", "name": "New scheme", "category": "CENTRAL", **changes}

    def clone(self):
        return self.body(self.client.post(self.version_url(self.version.pk) + "clone/", {}, format="json"), 201)

    def field_url(self, field_id):
        return f"/api/admin/form-fields/{field_id}/"

    def test_create_scheme_with_initial_parameters_atomically(self):
        payload = self.new_scheme_payload(fields=[{"key": "enrolled", "label": "Farmers enrolled", "data_type": "INTEGER", "validation_rules": {"min": 0}}])
        scheme = self.body(self.client.post("/api/admin/schemes/", payload, format="json"), 201)
        pk = decrypt_id(scheme["id"], "scheme")
        self.assertEqual(Scheme.objects.get(pk=pk).department_id, self.department.pk)
        draft = self.body(self.client.get(f"/api/admin/form-versions/{scheme['draft_form_version_id']}/"))
        self.assertEqual(draft["status"], "DRAFT")
        self.assertEqual(draft["fields"][0]["key"], "enrolled")
        self.assertIsNone(scheme["active_form_version_id"])
        self.client.force_authenticate(self.officer)
        listed = self.body(self.client.get("/api/my/schemes/"))
        self.assertIn(scheme["id"], [item["id"] for item in listed])

    def test_create_without_fields_makes_empty_draft(self):
        scheme = self.body(self.client.post("/api/admin/schemes/", self.new_scheme_payload(), format="json"), 201)
        self.assertIsNotNone(scheme["template_id"])
        self.body(self.client.post(f"/api/admin/form-versions/{scheme['draft_form_version_id']}/activate/", {}, format="json"), 409)

    def test_invalid_initial_field_rolls_back_scheme_and_template(self):
        payload = self.new_scheme_payload(fields=[{"key": "amount", "label": "Amount", "data_type": "DECIMAL", "validation_rules": {"decimal_places": 8}}])
        self.body(self.client.post("/api/admin/schemes/", payload, format="json"), 400)
        self.assertFalse(Scheme.objects.filter(code="NEW").exists())
        self.assertEqual(FormTemplate.objects.count(), 2)

    def test_duplicate_initial_field_rolls_back_entire_create(self):
        field = {"key": "count", "label": "Count", "data_type": "INTEGER"}
        self.body(self.client.post("/api/admin/schemes/", self.new_scheme_payload(fields=[field, field]), format="json"), 409)
        self.assertFalse(Scheme.objects.filter(code="NEW").exists())

    def test_scheme_list_filter_edit_duplicate_and_deactivate(self):
        listed = self.body(self.client.get("/api/admin/schemes/", {"department_id": encrypt_id(self.department.pk, "department"), "category": "STATE", "q": "mksn"}))
        self.assertEqual(listed["count"], 1)
        url = self.url("schemes", self.scheme.pk, "scheme")
        self.body(self.client.patch(url, {"name": "Updated name"}, format="json"))
        self.body(self.client.post("/api/admin/schemes/", self.new_scheme_payload(code="mksn"), format="json"), 409)
        self.body(self.client.delete(url))
        self.scheme.refresh_from_db()
        self.assertFalse(self.scheme.is_active)
        self.assertTrue(FormField.objects.filter(pk=self.field.pk).exists())

    def test_cannot_create_scheme_in_inactive_department(self):
        self.department.is_active = False
        self.department.save(update_fields=["is_active"])
        self.body(self.client.post("/api/admin/schemes/", self.new_scheme_payload(), format="json"), 400)

    def test_field_create_edit_remove_and_duplicate_key(self):
        draft = self.clone()
        version_path = f"/api/admin/form-versions/{draft['form_version_id']}/"
        field = self.body(self.client.post(version_path + "fields/", {"key": "remarks", "label": "Remarks", "data_type": "TEXT", "required": False}, format="json"), 201)
        self.assertEqual(field["display_order"], 2)
        self.body(self.client.patch(self.field_url(field["id"]), {"label": "Officer remarks", "validation_rules": {"max_length": 200}}, format="json"))
        self.body(self.client.post(version_path + "fields/", {"key": "remarks", "label": "Duplicate", "data_type": "TEXT"}, format="json"), 409)
        self.body(self.client.delete(self.field_url(field["id"])))
        self.assertFalse(FormField.objects.filter(pk=decrypt_id(field["id"], "field")).exists())
        self.assertEqual(len(self.body(self.client.get(version_path + "fields/"))), 1)

    def test_all_supported_field_types_and_dropdown_options(self):
        draft = self.clone()
        path = f"/api/admin/form-versions/{draft['form_version_id']}/fields/"
        definitions = [
            {"key": "amount", "label": "Amount", "data_type": "DECIMAL", "validation_rules": {"decimal_places": 2, "min": 0}},
            {"key": "remarks", "label": "Remarks", "data_type": "TEXT", "validation_rules": {"min_length": 1, "max_length": 200}},
            {"key": "sanctioned", "label": "Sanctioned date", "data_type": "DATE", "validation_rules": {"min_date": "2020-01-01"}},
            {"key": "done", "label": "Completed", "data_type": "BOOLEAN"},
            {"key": "status", "label": "Status", "data_type": "SELECT", "options": [{"value": "ONGOING", "label": "Work going on"}]},
        ]
        for payload in definitions:
            self.body(self.client.post(path, payload, format="json"), 201)

    def test_invalid_rules_and_options_are_validation_errors(self):
        draft = self.clone()
        path = f"/api/admin/form-versions/{draft['form_version_id']}/fields/"
        invalid = [
            {"data_type": "SELECT", "options": []},
            {"data_type": "SELECT", "options": [{"value": "X", "label": "X"}] * 2},
            {"data_type": "SELECT", "options": [{"value": "X"}]},
            {"data_type": "INTEGER", "options": [{"value": "X", "label": "X"}]},
            {"data_type": "INTEGER", "validation_rules": {"min": True}},
            {"data_type": "INTEGER", "validation_rules": {"min": 100, "max": 1}},
            {"data_type": "INTEGER", "validation_rules": {"unsupported": 1}},
            {"data_type": "DATE", "validation_rules": {"min_date": "bad-date"}},
            {"data_type": "DECIMAL", "validation_rules": {"decimal_places": 8}},
        ]
        for options in invalid:
            with self.subTest(options=options):
                self.body(self.client.post(path, {"key": "bad", "label": "Bad field", **options}, format="json"), 400)

    def test_active_parameters_cannot_be_mutated(self):
        path = self.version_url(self.version.pk)
        field_path = self.field_url(encrypt_id(self.field.pk, "field"))
        self.body(self.client.post(path + "fields/", {"key": "new", "label": "New", "data_type": "INTEGER"}, format="json"), 409)
        self.body(self.client.patch(field_path, {"label": "Changed"}, format="json"), 409)
        self.body(self.client.delete(field_path), 409)
        self.body(self.client.post(path + "reorder-fields/", {"field_ids": [encrypt_id(self.field.pk, "field")]}, format="json"), 409)
        self.body(self.client.delete(path), 409)
        self.field.refresh_from_db()
        self.assertEqual(self.field.label, "Farmers")

    def test_clone_copies_fields_with_new_ids_and_preserves_original(self):
        draft = self.clone()
        self.assertEqual(draft["version_number"], 2)
        self.assertNotEqual(draft["fields"][0]["id"], encrypt_id(self.field.pk, "field"))
        self.body(self.client.patch(self.field_url(draft["fields"][0]["id"]), {"label": "Farmers enrolled"}, format="json"))
        self.field.refresh_from_db()
        self.assertEqual(self.field.label, "Farmers")
        self.body(self.client.post(self.version_url(self.version.pk) + "clone/", {}, format="json"), 409)

    def test_published_key_cannot_change_measurement_definition(self):
        draft = self.clone()
        path = self.field_url(draft["fields"][0]["id"])
        self.body(self.client.patch(path, {"unit": "households"}, format="json"), 400)
        self.body(self.client.patch(path, {"key": "households", "unit": "households"}, format="json"))

    def test_reorder_requires_complete_matching_field_list(self):
        draft = self.clone()
        path = f"/api/admin/form-versions/{draft['form_version_id']}/"
        field = self.body(self.client.post(path + "fields/", {"key": "remarks", "label": "Remarks", "data_type": "TEXT"}, format="json"), 201)
        self.body(self.client.post(path + "reorder-fields/", {"field_ids": [field["id"]]}, format="json"), 400)
        self.body(self.client.post(path + "reorder-fields/", {"field_ids": [field["id"], field["id"]]}, format="json"), 400)
        result = self.body(self.client.post(path + "reorder-fields/", {"field_ids": [field["id"], draft["fields"][0]["id"]]}, format="json"))
        self.assertEqual([item["key"] for item in result["fields"]], ["remarks", "farmers"])

    def test_cache_is_invalidated_even_if_timestamp_is_unchanged(self):
        draft = self.clone()
        pk = decrypt_id(draft["form_version_id"], "form_version")
        version = FormVersion.objects.get(pk=pk)
        field = version.fields.get()
        path = f"/api/admin/form-versions/{draft['form_version_id']}/"
        self.body(self.client.get(path))
        self.assertIsNotNone(cache.get(form_fields_cache_key(version)))
        with self.captureOnCommitCallbacks(execute=True), patch("dynamic_forms.admin_services.timezone.now", return_value=field.updated_at):
            self.body(self.client.patch(self.field_url(draft["fields"][0]["id"]), {"label": "Updated label"}, format="json"))
        self.assertEqual(self.body(self.client.get(path))["fields"][0]["label"], "Updated label")

    def test_saved_entries_keep_their_original_fields_after_activation(self):
        self.client.force_authenticate(self.officer)
        entry = self.body(self.client.post("/api/my/entries/", {
            "scheme_id": encrypt_id(self.scheme.pk, "scheme"), "form_version_id": encrypt_id(self.version.pk, "form_version"),
            "period_id": encrypt_id(self.period.pk, "period"), "as_of_date": "2026-12-16",
            "values": [{"field_id": encrypt_id(self.field.pk, "field"), "value": 50}],
        }, format="json"), 201)
        self.client.force_authenticate(self.admin)
        draft = self.clone()
        self.body(self.client.patch(self.field_url(draft["fields"][0]["id"]), {"label": "New label"}, format="json"))
        self.body(self.client.post(f"/api/admin/form-versions/{draft['form_version_id']}/activate/", {}, format="json"))
        self.client.force_authenticate(self.officer)
        historical = self.body(self.client.get(f"/api/my/entries/{entry['id']}/"))
        self.assertEqual(historical["form"]["fields"][0]["label"], "Farmers")
        self.assertEqual(historical["values"][0]["value"], 50)
        self.assertEqual(self.body(self.client.get(f"/api/my/schemes/{encrypt_id(self.scheme.pk, 'scheme')}/form/"))["fields"][0]["label"], "New label")

    def test_saved_scheme_cannot_change_department_or_category(self):
        DataEntry.objects.create(unit=self.unit, scheme=self.scheme, form_version=self.version, period=self.period, as_of_date=date(2026, 12, 16), created_by=self.officer, updated_by=self.officer)
        other = Department.objects.create(code="OTHER", name="Other")
        path = self.url("schemes", self.scheme.pk, "scheme")
        self.body(self.client.patch(path, {"department_id": encrypt_id(other.pk, "department")}, format="json"), 409)
        self.body(self.client.patch(path, {"category": "CENTRAL"}, format="json"), 409)

    def test_shared_major_works_fields_use_the_same_management_api(self):
        path = self.version_url(self.major_version.pk) + "fields/"
        self.body(self.client.post(path, {"key": "description", "label": "Project description", "data_type": "TEXT"}, format="json"), 201)
        self.body(self.client.post(self.version_url(self.major_version.pk) + "activate/", {}, format="json"))
        UserAssignment.objects.create(user=self.officer, unit=self.unit, module="MAJOR_WORKS")
        self.client.force_authenticate(self.officer)
        shared = self.body(self.client.get("/api/my/major-works/form/"))
        self.assertEqual(shared["fields"][0]["key"], "description")

    def test_template_create_singleton_and_soft_deactivation(self):
        template = self.body(self.client.get(self.url("form-templates", self.template.pk, "template")))
        self.assertEqual(template["kind"], "SCHEME")
        self.assertEqual(decrypt_id(template["id"], "template"), self.template.pk)
        self.body(self.client.post("/api/admin/form-templates/", {"kind": "MAJOR_WORKS", "name": "Duplicate shared form"}, format="json"), 409)
        self.body(self.client.delete(self.url("form-templates", self.template.pk, "template")))
        self.assertTrue(FormVersion.objects.filter(pk=self.version.pk).exists())
        self.body(self.client.post(self.version_url(self.version.pk) + "activate/", {}, format="json"), 409)

    def test_create_template_for_existing_scheme_without_one(self):
        scheme = Scheme.objects.create(department=self.department, code="BARE", name="Bare scheme", category="CENTRAL")
        item = self.body(self.client.post("/api/admin/form-templates/", {"kind": "SCHEME", "name": "Bare form", "scheme_id": encrypt_id(scheme.pk, "scheme")}, format="json"), 201)
        self.assertEqual(item["versions"][0]["status"], "DRAFT")

    def test_delete_unused_draft_and_create_blank_version(self):
        draft = self.clone()
        self.body(self.client.delete(f"/api/admin/form-versions/{draft['form_version_id']}/"))
        result = self.body(self.client.post(self.url("form-templates", self.template.pk, "template") + "versions/", {}, format="json"), 201)
        self.assertEqual(result["fields"], [])

    def test_source_version_must_belong_to_template(self):
        self.body(self.client.post(self.url("form-templates", self.template.pk, "template") + "versions/", {"source_version_id": encrypt_id(self.major_version.pk, "form_version")}, format="json"), 404)

    def test_parameter_and_template_lists_filter_with_encrypted_ids(self):
        templates = self.body(self.client.get("/api/admin/form-templates/?kind=MAJOR_WORKS"))
        self.assertEqual(templates["count"], 1)
        versions = self.body(self.client.get("/api/admin/form-versions/", {"template_id": encrypt_id(self.template.pk, "template"), "status": "ACTIVE"}))
        self.assertEqual(versions["count"], 1)

    def test_raw_ids_wrong_resource_and_non_admin_are_denied(self):
        self.body(self.client.get(f"/api/admin/schemes/{self.scheme.pk}/"), 404)
        self.body(self.client.post("/api/admin/schemes/", self.new_scheme_payload(department_id=self.department.pk), format="json"), 400)
        self.body(self.client.get(self.url("form-fields", self.field.pk, "scheme")), 404)
        self.client.force_authenticate(self.officer)
        for path in ["/api/admin/schemes/", "/api/admin/form-templates/", "/api/admin/form-versions/", self.version_url(self.version.pk) + "fields/"]:
            self.assertEqual(self.client.get(path).status_code, 403)
            self.assertEqual(self.client.post(path, {}, format="json").status_code, 403)

    def test_config_writes_require_csrf_with_real_sessions(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(client.post("/api/admin/schemes/", self.new_scheme_payload(), format="json").status_code, 403)
        token = client.get("/api/auth/csrf/").json()["data"]["csrfToken"]
        self.body(client.post("/api/admin/schemes/", self.new_scheme_payload(), format="json", HTTP_X_CSRFTOKEN=token), 201)

    def test_entry_revalidates_scheme_after_configuration_lock(self):
        other = Department.objects.create(code="OTHER", name="Other")
        original_refresh = Scheme.refresh_from_db

        def moved_during_request(obj, *args, **kwargs):
            Scheme.objects.filter(pk=obj.pk).update(department=other)
            return original_refresh(obj, *args, **kwargs)

        self.client.force_authenticate(self.officer)
        with patch.object(Scheme, "refresh_from_db", new=moved_during_request):
            response = self.client.post("/api/my/entries/", {
                "scheme_id": encrypt_id(self.scheme.pk, "scheme"),
                "form_version_id": encrypt_id(self.version.pk, "form_version"),
                "period_id": encrypt_id(self.period.pk, "period"),
                "as_of_date": "2026-12-16",
                "values": [{"field_id": encrypt_id(self.field.pk, "field"), "value": 50}],
            }, format="json")
        self.body(response, 409)
        self.assertEqual(DataEntry.objects.count(), 0)
