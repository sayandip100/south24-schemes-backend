import csv
import io

from django.test import TestCase
from config.test_id_client import EncryptedAPIClient as APIClient

from dynamic_forms.admin_services import save_field
from organizations.management.commands.apply_arm_field_review import coverage
from . import test_data_entry_api as fixtures
from .models import EntryValue


class RepeatableEntryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        fixtures.DataEntryAPITests.setUpTestData.__func__(cls)
        cls.version.status = "DRAFT"
        cls.version.save(update_fields=["status"])
        cls.table_id = save_field(cls.version.pk, coverage)
        cls.version.status = "ACTIVE"
        cls.version.save(update_fields=["status"])

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.officer)

    def submit(self, rows):
        payload = fixtures.DataEntryAPITests.payload(
            self, values=[{"field_id": self.count_field.pk, "value": 1},
                          {"field_id": self.table_id, "value": rows}],
        )
        return self.client.post("/api/my/entries/", payload, format="json")

    def test_valid_rows_are_saved_edited_and_exported(self):
        rows = [{"area": "Block: Falta", "digitization": "98"},
                {"area": "Municipality: Diamond Harbour", "digitization": "100"}]
        response = self.submit(rows)
        result = fixtures.DataEntryAPITests.body(self, response, 201)
        values = next(value for value in result["values"] if value["field_id"] == self.table_id)
        self.assertEqual(values["value"][0]["digitization"], "98.0000")

        changed = [{"area": "Block: Falta", "digitization": "99"}]
        response = self.client.patch(f"/api/my/entries/{result['id']}/", {
            "revision": 1, "values": [{"field_id": self.table_id, "value": changed}],
        }, format="json")
        fixtures.DataEntryAPITests.body(self, response)
        self.assertIn("99.0000", EntryValue.objects.get(field_id=self.table_id).text_value)

        self.client.force_authenticate(self.admin)
        response = self.client.get("/api/admin/reports/schemes/export/", {"file_type": "csv"})
        self.assertEqual(response.status_code, 200)
        content = b"".join(response.streaming_content).decode("utf-8-sig")
        response.close()
        records = list(csv.DictReader(io.StringIO(content)))
        self.assertEqual(len(records), 1)
        self.assertIn("Block: Falta / Digitization: 99.0000", records[0]["Block and municipality digitization"])

    def test_duplicate_invalid_and_out_of_range_rows_are_rejected(self):
        good = {"area": "Block: Falta", "digitization": "98"}
        for rows in ([good, good], [{"area": "Block: unknown", "digitization": "90"}],
                     [{"area": "Block: Falta", "digitization": "101"}],
                     [{"area": "Block: Falta", "unexpected": 30}]):
            with self.subTest(rows=rows):
                fixtures.DataEntryAPITests.body(self, self.submit(rows), 400)
        self.assertFalse(EntryValue.objects.exists())
