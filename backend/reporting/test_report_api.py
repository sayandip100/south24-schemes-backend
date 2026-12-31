import csv
from datetime import date, datetime, timezone
from decimal import Decimal
import io
from zipfile import ZipFile
from unittest.mock import patch

from django.test import TestCase
from openpyxl import load_workbook
from rest_framework.test import APIClient

from config.public_ids import decrypt_id, encrypt_id
from dynamic_forms.models import FormField, FormVersion
from .models import DataEntry, EntryValue, MajorWorkProject, ReportingPeriod
from . import test_data_entry_api as fixtures


class ReportAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        fixtures.DataEntryAPITests.setUpTestData.__func__(cls)
        cls.entry = DataEntry.objects.create(unit=cls.unit, scheme=cls.scheme, form_version=cls.version,
            period=cls.period, as_of_date=date(2026, 12, 15), created_by=cls.officer, updated_by=cls.officer)
        EntryValue.objects.create(entry=cls.entry, field=cls.count_field, integer_value=0)
        EntryValue.objects.create(entry=cls.entry, field=cls.bool_field, boolean_value=False)
        EntryValue.objects.create(entry=cls.entry, field=cls.amount_field, decimal_value=Decimal("12.2500"))
        EntryValue.objects.create(entry=cls.entry, field=cls.text_field, text_value='=HYPERLINK("bad")\nBengali বাংলা, text')
        cls.project = MajorWorkProject.objects.create(name="Canal repairs", unit=cls.work_unit, created_by=cls.work_officer)
        cls.work_entry = DataEntry.objects.create(unit=cls.work_unit, project=cls.project, form_version=cls.work_version,
            period=cls.period, as_of_date=date(2026, 12, 16), created_by=cls.work_officer, updated_by=cls.work_officer)
        EntryValue.objects.create(entry=cls.work_entry, field=cls.status_field, text_value="ONGOING")
        DataEntry.objects.filter(pk=cls.entry.pk).update(created_at=datetime(2026, 12, 18, 20, tzinfo=timezone.utc))
        DataEntry.objects.filter(pk=cls.work_entry.pk).update(created_at=datetime(2026, 12, 19, 20, tzinfo=timezone.utc))

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def get(self, path="entries/", params=None, status=200):
        response = self.client.get("/api/admin/reports/" + path, params or {})
        self.assertEqual(response.status_code, status, response.content)
        body = response.json()
        self.assertEqual(set(body), {"status_code", "message", "data"})
        self.assertEqual(body["status_code"], status)
        return body["data"]

    def download(self, file_type, path="export/", params=None, accept=None):
        response = self.client.get("/api/admin/reports/" + path, {"file_type": file_type, **(params or {})},
            HTTP_ACCEPT=accept or "*/*")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertIn("attachment", response["Content-Disposition"])
        data = b"".join(response.streaming_content)
        response.close()
        return data

    def test_summary_counts_without_join_inflation(self):
        totals = self.get("summary/")["totals"]
        self.assertEqual(totals["entry_count"], 2)
        self.assertEqual(totals["expected_parameter_values"], 7)
        self.assertEqual(totals["reported_parameter_values"], 5)
        self.assertEqual(totals["not_reported_parameter_values"], 2)
        self.assertEqual(totals["scheme_report_count"], 1)
        self.assertEqual(totals["major_works_report_count"], 1)

    def test_report_has_encrypted_ids_and_preserves_zero_false_missing(self):
        row = self.get("schemes/")["results"][0]
        self.assertEqual(decrypt_id(row["id"], "entry"), self.entry.pk)
        self.assertEqual(decrypt_id(row["scheme_id"], "scheme"), self.scheme.pk)
        fields = {p["key"]: p for p in row["parameters"]}
        self.assertEqual(fields["farmers"]["value"], 0)
        self.assertIs(fields["completed"]["value"], False)
        self.assertEqual(fields["event_date"]["value_status"], "NOT_REPORTED")
        self.assertIsNone(fields["event_date"]["value"])

    def test_filters(self):
        for name, resource, pk in [("department_id", "department", self.agri.pk), ("unit_id", "unit", self.unit.pk),
                                    ("scheme_id", "scheme", self.scheme.pk), ("project_id", "project", self.project.pk)]:
            self.assertEqual(self.get(params={name: encrypt_id(pk, resource)})["count"], 1)
        self.assertEqual(self.get(params={"period_id": encrypt_id(self.period.pk, "period")})["count"], 2)
        self.assertEqual(self.get(params={"date_from": "2026-12-16", "date_to": "2026-12-16"})["count"], 1)
        self.assertEqual(self.get(params={"category": "STATE"})["count"], 1)
        self.assertEqual(self.get("major-works/", {"physical_status": "ONGOING", "status_field_key": "status"})["count"], 1)
        self.assertEqual(self.get("major-works/")["results"][0]["parameters"][1]["value_label"], "Work going on")

    def test_dashboard_recent_entries_filters_and_order(self):
        params = {
            "module": "SCHEMES",
            "department_id": encrypt_id(self.agri.pk, "department"),
            "unit_id": encrypt_id(self.unit.pk, "unit"),
            "period_id": encrypt_id(self.period.pk, "period"),
        }
        response = self.client.get("/api/admin/entries/", params)
        self.assertEqual(response.status_code, 200, response.content)
        rows = response.json()["data"]["results"]
        self.assertEqual([decrypt_id(row["id"], "entry") for row in rows], [self.entry.pk])
        params["module"] = "MAJOR_WORKS"
        response = self.client.get("/api/admin/entries/", params)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["count"], 0)
        response = self.client.get("/api/admin/entries/")
        self.assertEqual(response.status_code, 200)
        rows = response.json()["data"]["results"]
        self.assertEqual([decrypt_id(row["id"], "entry") for row in rows], [self.work_entry.pk, self.entry.pk])

    def test_dashboard_summary_breakdowns_follow_filters(self):
        data = self.get("summary/")
        self.assertEqual(data["by_scheme"][0]["scheme_name"], self.scheme.name)
        self.assertEqual(data["by_scheme"][0]["report_count"], 1)
        self.assertEqual(decrypt_id(data["by_scheme"][0]["scheme_id"], "scheme"), self.scheme.pk)
        self.assertEqual(data["by_period"][0]["report_count"], 2)
        self.assertEqual(decrypt_id(data["by_period"][0]["period_id"], "period"), self.period.pk)
        self.assertEqual(data["by_physical_status"], [{"status": "ONGOING", "label": "Work going on", "report_count": 1}])
        schemes = self.get("summary/", {"module": "SCHEMES"})
        self.assertEqual(schemes["by_physical_status"], [])
        self.assertEqual(schemes["by_period"][0]["report_count"], 1)
        works = self.get("summary/", {"module": "MAJOR_WORKS"})
        self.assertEqual(works["by_scheme"], [])
        self.assertEqual(works["by_physical_status"], data["by_physical_status"])
        empty = self.get("summary/", {"module": "MAJOR_WORKS", "department_id": encrypt_id(self.agri.pk, "department")})
        for key in ("by_scheme", "by_period", "by_physical_status"):
            self.assertEqual(empty[key], [])

    def test_dashboard_period_order_and_saved_report_counts(self):
        later = ReportingPeriod.objects.create(name="January 2027", start_date=date(2027, 1, 1), end_date=date(2027, 1, 31))
        DataEntry.objects.create(unit=self.unit, scheme=self.scheme, form_version=self.version,
            period=later, as_of_date=date(2027, 1, 10), created_by=self.officer, updated_by=self.officer)
        data = self.get("summary/")
        self.assertEqual([row["period_name"] for row in data["by_period"]], [self.period.name, later.name])
        self.assertEqual([row["report_count"] for row in data["by_period"]], [2, 1])
        self.assertEqual(data["by_scheme"][0]["report_count"], 2)
        filtered = self.get("summary/", {"period_id": encrypt_id(later.pk, "period")})
        self.assertEqual(len(filtered["by_period"]), 1)
        self.assertEqual(filtered["by_scheme"][0]["report_count"], 1)
        self.assertEqual(filtered["by_physical_status"], [])

    def test_dashboard_status_uses_historical_field_and_counts_missing(self):
        canonical = FormField.objects.create(version=self.work_version, key="physical_status", label="Physical status",
            data_type="SELECT", options=[{"value": "COMPLETED", "label": "Completed"}])
        EntryValue.objects.create(entry=self.work_entry, field=canonical, text_value="COMPLETED")
        data = self.get("summary/")
        self.assertEqual(data["by_physical_status"], [{"status": "COMPLETED", "label": "Completed", "report_count": 1}])
        self.work_version.status = "RETIRED"
        self.work_version.save()
        current = FormVersion.objects.create(template=self.work_template, version_number=2, status="ACTIVE")
        current_field = FormField.objects.create(version=current, key="physical_status", label="New status",
            data_type="SELECT", options=[{"value": "COMPLETED", "label": "Changed label"}])
        EntryValue.objects.create(entry=self.work_entry, field=current_field, text_value="COMPLETED")
        self.assertEqual(self.get("summary/")["by_physical_status"], data["by_physical_status"])
        EntryValue.objects.filter(entry=self.work_entry, field=canonical).delete()
        self.assertEqual(self.get("summary/")["by_physical_status"], [{"status": "NOT_REPORTED", "label": "Not reported", "report_count": 1}])

    def test_invalid_filters(self):
        for params in [{"unit_id": "1"}, {"date_from": "2026-12-20", "date_to": "2026-12-10"},
                       {"scheme_id": encrypt_id(self.scheme.pk, "unit")}, {"unknown": "x"}]:
            self.get(params=params, status=400)
        self.get("schemes/", {"module": "MAJOR_WORKS"}, status=400)
        self.get("major-works/", {"category": "STATE"}, status=400)
        self.get("export/", {"file_type": "txt"}, status=400)
        self.get("export/", {"file_type": "csv", "page": 2}, status=400)

    def test_permissions_and_password_change_gate(self):
        for user in (self.officer, None):
            self.client.force_authenticate(user)
            self.get(status=403)
            self.get("export/", {"file_type": "csv"}, status=403)
        self.admin.must_change_password = True
        self.admin.save(update_fields=["must_change_password"])
        self.client.force_authenticate(self.admin)
        self.get("summary/", status=403)
        self.get("export/", {"file_type": "xlsx"}, status=403)

    def test_csv_download_only_requested_fields_and_preserves_utf8(self):
        data = self.download("csv", accept="text/csv")
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
        self.assertEqual(len(rows), 2)
        schemes = {row["Scheme / Project"]: row for row in rows}
        self.assertEqual(schemes[self.scheme.name]["Entered On"], "2026-12-19")
        self.assertEqual(schemes[self.project.name]["Entered On"], "2026-12-20")
        self.assertEqual(list(rows[0])[:3], ["Department", "Scheme / Project", "Entered On"])
        self.assertTrue(schemes[self.scheme.name]["Remarks"].startswith("'="))
        self.assertIn("Bengali", schemes[self.scheme.name]["Remarks"])
        self.assertEqual(schemes[self.scheme.name]["Amount"], "0.000001225 crore (12.25 INR)")
        self.assertEqual(schemes[self.project.name]["Physical status"], "Work going on")
        self.assertEqual(schemes[self.project.name]["Farmers enrolled"], "")

    def test_duplicate_parameter_labels_keep_distinct_columns(self):
        FormField.objects.create(version=self.version, key="other_amount", label="Amount", data_type="INTEGER")
        rows = list(csv.DictReader(io.StringIO(self.download("csv", "schemes/export/").decode("utf-8-sig"))))
        self.assertEqual(rows[0]["Amount [amount]"], "0.000001225 crore (12.25 INR)")
        self.assertIn("Amount [other_amount]", rows[0])

    def test_scheme_wise_exports_separate_schemes_and_projects(self):
        DataEntry.objects.create(unit=self.other_unit, scheme=self.other_scheme, form_version=self.other_version,
            period=self.period, as_of_date=date(2026, 12, 15), created_by=self.admin, updated_by=self.admin)
        params = {"group_by": "scheme"}
        with ZipFile(io.BytesIO(self.download("csv", params=params))) as archive:
            self.assertEqual(len(archive.namelist()), 3)
            rows = {}
            for filename in archive.namelist():
                report = list(csv.DictReader(io.StringIO(archive.read(filename).decode("utf-8-sig"))))
                self.assertEqual(len(report), 1)
                rows[report[0]["Scheme / Project"]] = report[0]
            self.assertEqual(set(rows), {self.scheme.name, self.other_scheme.name, self.project.name})
            self.assertIn("Farmers enrolled", rows[self.scheme.name])
            self.assertNotIn("Farmers enrolled", rows[self.other_scheme.name])
            self.assertIn("Physical status", rows[self.project.name])

        workbook = load_workbook(io.BytesIO(self.download("xlsx", params=params)))
        self.assertEqual(set(workbook.sheetnames), {self.scheme.name, self.other_scheme.name, self.project.name})
        self.assertEqual(workbook[self.scheme.name].max_row, 2)
        self.assertEqual(workbook[self.other_scheme.name].max_row, 2)
        workbook.close()

        with patch("reportlab.rl_config.pageCompression", 0), patch(
            "reporting.report_pdf.pdf_fonts", return_value=("Helvetica", False)
        ):
            pdf = self.download("pdf", params=params)
        self.assertIn(self.scheme.name.encode("ascii"), pdf)
        self.assertIn(self.other_scheme.name.encode("ascii"), pdf)
        self.assertIn(self.project.name.encode("ascii"), pdf)

        with ZipFile(io.BytesIO(self.download("csv", "schemes/export/", {
            **params, "scheme_id": encrypt_id(self.scheme.pk, "scheme"),
        }))) as archive:
            self.assertEqual(len(archive.namelist()), 1)

    def test_pdf_download_respects_scope_and_filters(self):
        data = self.download("pdf", "schemes/export/", {"date_from": "2026-12-15"}, accept="application/pdf")
        self.assertTrue(data.startswith(b"%PDF-"))
        self.assertTrue(data.rstrip().endswith(b"%%EOF"))
        empty = self.download("pdf", "schemes/export/", {"date_from": "2027-01-01"})
        self.assertTrue(empty.startswith(b"%PDF-"))
        self.assertGreater(len(data), len(empty))

    def test_pdf_displays_first_saved_date_in_india_standard_time(self):
        with patch("reportlab.rl_config.pageCompression", 0), patch(
            "reporting.report_pdf.pdf_fonts", return_value=("Helvetica", False)
        ):
            data = self.download("pdf", "schemes/export/")
        self.assertIn(b"Scheme Monitoring Report", data)
        self.assertIn(b"Farmers enrolled", data)
        self.assertIn(b"Remarks", data)
        self.assertNotIn(b"Reported Value", data)
        self.assertIn(self.scheme.name.encode("ascii"), data)
        self.assertIn(b"Entered On", data)
        self.assertIn(b"2026-12-19", data)
        self.assertNotIn(b"2026-12-15", data)

    def test_xlsx_download_types_and_precision(self):
        data = self.download("xlsx", accept="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        workbook = load_workbook(io.BytesIO(data))
        self.assertEqual(workbook.sheetnames, ["Report"])
        sheet = workbook["Report"]
        headers = [cell.value for cell in sheet[1]]
        self.assertEqual(headers[:3], ["Department", "Scheme / Project", "Entered On"])
        rows = [dict(zip(headers, row)) for row in list(sheet.rows)[1:]]
        self.assertEqual(len(rows), 2)
        by_scheme = {row["Scheme / Project"].value: row for row in rows}
        cells = by_scheme[self.scheme.name]
        self.assertEqual(cells["Entered On"].value.date(), date(2026, 12, 19))
        self.assertEqual(by_scheme[self.project.name]["Entered On"].value.date(), date(2026, 12, 20))
        self.assertEqual(cells["Amount"].value, "0.000001225 crore (12.25 INR)")
        self.assertEqual(cells["Remarks"].data_type, "s")
        self.assertTrue(cells["Remarks"].value.startswith("="))
        self.assertIs(cells["Completed"].value, False)
        self.assertEqual(cells["Farmers enrolled"].value, 0)
        workbook.close()

    def test_writer_preserves_large_decimal_and_integer_exactly(self):
        from openpyxl import Workbook
        from .report_exports import csv_cell, excel_cell
        workbook = Workbook()
        sheet = workbook.active
        for value in (Decimal("1234567890123456.1234"), 9007199254740993):
            cell = excel_cell(sheet, value)
            self.assertEqual(cell.value, str(value))
            self.assertEqual(cell.data_type, "s")
            self.assertEqual(csv_cell(value), str(value))
        workbook.close()

    def test_date_value_remains_excel_date(self):
        EntryValue.objects.create(entry=self.entry, field=self.date_field, date_value=date(2026, 12, 10))
        workbook = load_workbook(io.BytesIO(self.download("xlsx", "schemes/export/")))
        sheet = workbook["Report"]
        headers = [cell.value for cell in sheet[1]]
        self.assertEqual(sheet.cell(2, headers.index("Event date") + 1).value.date(), date(2026, 12, 10))
        workbook.close()

    def test_json_pagination_and_full_export(self):
        # A zero-field historical form makes a compact fixture for > one page.
        from .models import ReportingPeriod
        version = FormVersion.objects.create(template=self.template, version_number=3, status="DRAFT")
        periods = [ReportingPeriod.objects.create(name=f"Period {i}", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31)) for i in range(50)]
        DataEntry.objects.bulk_create([DataEntry(unit=self.unit, scheme=self.scheme, form_version=version,
            period=period, as_of_date=date(2026, 12, 15), created_by=self.officer, updated_by=self.officer) for period in periods])
        first = self.get("schemes/")
        self.assertEqual(first["count"], 51)
        self.assertEqual(len(first["results"]), 50)
        self.assertEqual(len(self.get("schemes/", {"page": 2})["results"]), 1)
        rows = list(csv.DictReader(io.StringIO(self.download("csv", "schemes/export/").decode("utf-8-sig"))))
        self.assertEqual(len(rows), 51)

    def test_export_module_filter_matches_json(self):
        data = self.download("csv", "major-works/export/")
        rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
        self.assertEqual(len(rows), 1)
        self.assertEqual({row["Scheme / Project"] for row in rows}, {"Canal repairs"})

    def test_empty_reports(self):
        params = {"date_from": "2027-01-01"}
        self.assertEqual(self.get(params=params)["count"], 0)
        self.assertEqual(self.get("summary/", params)["totals"]["expected_parameter_values"], 0)
        self.assertEqual(len(list(csv.reader(io.StringIO(self.download("csv", params=params).decode("utf-8-sig"))))), 1)
        workbook = load_workbook(io.BytesIO(self.download("xlsx", params=params)))
        self.assertEqual(workbook["Report"].max_row, 1)
        workbook.close()

    def test_historical_fields_survive_new_version_and_inactive_scheme(self):
        self.version.status = "RETIRED"
        self.version.save(update_fields=["status"])
        version = FormVersion.objects.create(template=self.template, version_number=2, status="ACTIVE")
        FormField.objects.create(version=version, key="new_field", label="New label", data_type="TEXT")
        self.scheme.is_active = False
        self.scheme.save(update_fields=["is_active"])
        row = self.get("schemes/")["results"][0]
        self.assertEqual(row["version_number"], 1)
        self.assertEqual(row["parameter_count"], 5)
        self.assertNotIn("new_field", {p["key"] for p in row["parameters"]})

    def test_foreign_version_answers_do_not_silently_disappear(self):
        EntryValue.objects.create(entry=self.entry, field=self.other_field, integer_value=2)
        self.get("schemes/", status=409)
        self.get("export/", {"file_type": "csv"}, status=409)
        self.assertEqual(self.get("summary/")["totals"]["unmatched_answer_count"], 1)

    def test_excel_long_text_rejected_csv_preserves_it(self):
        EntryValue.objects.filter(entry=self.entry, field=self.text_field).update(text_value="x" * 33000)
        self.get("schemes/export/", {"file_type": "xlsx"}, status=400)
        rows = list(csv.DictReader(io.StringIO(self.download("csv", "schemes/export/").decode("utf-8-sig"))))
        self.assertEqual(len(rows[0]["Remarks"]), 33000)

    def test_csv_negative_amount_display_is_formula_safe(self):
        EntryValue.objects.filter(entry=self.entry, field=self.amount_field).update(decimal_value=Decimal("-12.2500"))
        rows = list(csv.DictReader(io.StringIO(self.download("csv", "schemes/export/").decode("utf-8-sig"))))
        self.assertEqual(rows[0]["Amount"], "'-0.000001225 crore (-12.25 INR)")
