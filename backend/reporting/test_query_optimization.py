from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from accounts.models import UserAssignment
from config.public_ids import decrypt_id
from dynamic_forms.models import FormField, FormTemplate, FormVersion
from schemes.models import Scheme
from . import test_data_entry_api as fixtures
from .models import DataEntry, MajorWorkProject


class QueryOptimizationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        fixtures.DataEntryAPITests.setUpTestData.__func__(cls)

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.officer)

    def fetch_schemes(self):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get("/api/my/schemes/")
            body = response.json()
        self.assertEqual(response.status_code, 200)
        return body["data"], len(queries)

    def test_assigned_scheme_queries_do_not_grow_per_scheme(self):
        before, baseline = self.fetch_schemes()
        self.assertEqual(len(before), 1)
        for number in range(12):
            scheme = Scheme.objects.create(department=self.agri, code=f"S{number}", name=f"Scheme {number}", category="STATE")
            template = FormTemplate.objects.create(kind="SCHEME", scheme=scheme, name=f"Form {number}")
            FormVersion.objects.create(template=template, version_number=1, status="ACTIVE")
            FormVersion.objects.create(template=template, version_number=2, status="DRAFT")
        result, expanded = self.fetch_schemes()
        self.assertEqual(len(result), 13)
        self.assertEqual(baseline, expanded)
        self.assertLessEqual(expanded, 4)
        self.assertTrue(all(item["form_status"] == "ACTIVE" for item in result))
        self.assertTrue(all(item["can_create_entries"] for item in result))

    def test_missing_inactive_and_draft_templates_keep_existing_behavior(self):
        for code, active in [("NO_FORM", None), ("INACTIVE", False), ("DRAFT", True)]:
            scheme = Scheme.objects.create(department=self.agri, code=code, name=code, category="STATE")
            if active is not None:
                template = FormTemplate.objects.create(kind="SCHEME", scheme=scheme, name=code, is_active=active)
                FormVersion.objects.create(template=template, version_number=1, status="DRAFT")
        data, _ = self.fetch_schemes()
        rows = {row["code"]: row for row in data}
        self.assertIsNone(rows["NO_FORM"]["form_version_id"])
        self.assertIsNone(rows["INACTIVE"]["form_version_id"])
        self.assertEqual(rows["DRAFT"]["form_status"], "DRAFT")
        self.assertFalse(rows["DRAFT"]["can_create_entries"])

    def test_indexes_exist_with_expected_columns(self):
        for model in (DataEntry, MajorWorkProject, UserAssignment, FormField):
            with connection.cursor() as cursor:
                indexes = connection.introspection.get_constraints(cursor, model._meta.db_table)
            for index in model._meta.indexes:
                self.assertIn(index.name, indexes)
                self.assertTrue(indexes[index.name]["index"])
                columns = [model._meta.get_field(field.lstrip("-")).column for field in index.fields]
                self.assertEqual(indexes[index.name]["columns"], columns)

    def test_entry_pagination_has_deterministic_tie_breaker(self):
        self.assertEqual(DataEntry._meta.ordering, ["-updated_at", "-id"])
