import csv
from decimal import Decimal
import io
from types import SimpleNamespace

from django.test import SimpleTestCase, TestCase
from openpyxl import load_workbook
from rest_framework.test import APIClient

from .money import monetary_metadata, monetary_values
from . import test_report_api as fixtures


class MoneyConversionTests(SimpleTestCase):
    def field(self, **kwargs):
        return SimpleNamespace(data_type="DECIMAL", key="estimated_amount", label="Estimated Amount", unit=kwargs.get("unit", ""))

    def test_exact_rupee_values_and_zero_missing(self):
        for rupees, crore in [("15000000", "1.5"), ("1", "0.0000001"), ("0.01", "0.000000001"), ("0", "0"), ("1234567890123456.1234", "123456789.01234561234")]:
            self.assertEqual(monetary_values(self.field(), rupees)["value_crore"], crore)
        self.assertIsNone(monetary_values(self.field(), None)["value_crore"])

    def test_respects_explicit_historical_units(self):
        self.assertEqual(monetary_values(self.field(unit="INR crore"), "1.5")["value_rupees"], "15000000")
        self.assertEqual(monetary_values(self.field(unit="lakh"), "150")["value_crore"], "1.5")

    def test_counts_production_percentages_and_foreign_currencies_are_not_converted(self):
        for unit in ["count", "MT", "%", "USD"]:
            self.assertFalse(monetary_metadata(self.field(unit=unit))["is_monetary"])
        self.assertFalse(monetary_metadata({"key": "amount_percent", "label": "Amount percentage", "data_type": "DECIMAL", "unit": ""})["is_monetary"])
        self.assertTrue(monetary_metadata({"key": "growing_charges", "label": "Growing charges paid", "data_type": "DECIMAL", "unit": ""})["is_monetary"])


class MoneyReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        fixtures.ReportAPITests.setUpTestData.__func__(cls)

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def download(self, kind):
        response = self.client.get("/api/admin/reports/schemes/export/", {"file_type": kind})
        self.assertEqual(response.status_code, 200)
        content = b"".join(response.streaming_content)
        response.close()
        return content

    def test_reports_add_crore_values_without_modifying_saved_rupees(self):
        data = self.client.get("/api/admin/reports/schemes/").json()["data"]
        amount = next(field for field in data["results"][0]["parameters"] if field["key"] == "amount")
        self.assertEqual(Decimal(amount["value"]), Decimal("12.25"))
        self.assertEqual(amount["value_crore"], "0.000001225")
        self.assertEqual(amount["value_rupees"], "12.25")
        self.assertEqual(amount["display_unit"], "INR crore")
        answer = self.entry.values.get(field=self.amount_field)
        self.assertEqual(answer.decimal_value, Decimal("12.25"))

    def test_csv_and_xlsx_show_crores_and_original_rupees(self):
        expected = "0.000001225 crore (12.25 INR)"
        rows = list(csv.DictReader(io.StringIO(self.download("csv").decode("utf-8-sig"))))
        row = next(row for row in rows if row["Input Parameter"] == "Amount")
        self.assertEqual(row["Value"], expected)
        workbook = load_workbook(io.BytesIO(self.download("xlsx")))
        row = next(row for row in workbook["Report"].values if row[2] == "Amount")
        self.assertEqual(row[3], expected)
        workbook.close()

    def test_form_and_entry_metadata_enable_rupee_inputs_for_both_modules(self):
        from .services import form_definition, entry_data
        from dynamic_forms.models import FormField
        fields = form_definition(self.version)["fields"]
        amount = next(field for field in fields if field["key"] == "amount")
        self.assertTrue(amount["is_monetary"])
        self.assertEqual(amount["input_unit"], "INR")
        FormField.objects.create(version=self.work_version, key="estimated_amount", label="Estimated Amount", data_type="DECIMAL", unit="")
        works = form_definition(self.work_version)["fields"]
        self.assertTrue(next(field for field in works if field["key"] == "estimated_amount")["is_monetary"])
        answer = next(item for item in entry_data(self.entry)["values"] if item["key"] == "amount")
        self.assertEqual(answer["value_crore"], "0.000001225")
