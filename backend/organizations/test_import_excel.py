from io import StringIO
from pathlib import Path
import tempfile

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from openpyxl import Workbook

from accounts.models import User
from dynamic_forms.models import FormField, FormTemplate, FormVersion
from organizations.models import Department, OrganizationalUnit
from organizations.management.commands.import_excel import DEPARTMENT_SHEETS
from reporting.models import DataEntry, MajorWorkProject
from schemes.models import Scheme


class ExcelImportTests(TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "configuration.xlsx"
        self.workbook = Workbook()
        self.workbook.remove(self.workbook.active)
        for name in DEPARTMENT_SHEETS:
            sheet = self.workbook.create_sheet(name)
            sheet["C3"] = "Agriculture" if name == "Agri" else f"Fixture {name}"
            sheet["B6"] = "Central Schemes"
            sheet["B12"] = "State Schemes"
            sheet["B8"] = "2)"
            sheet["C8"] = "i)"
        sheet = self.workbook["Agri"]
        sheet["B7"] = "1)AGRISTACK"
        sheet["C7"] = "i)Farmers registered upto date"
        major = self.workbook.create_sheet("Major Works")
        headers = [
            "Sl.No.", "Name of Department with Sub Division", "Project description",
            "Sanctioned Date", "Estimated Amount", "Physical Status of Work",
            "DLP Period, if any", "Tentative date of Completion",
        ]
        for column, value in enumerate(headers, 1):
            major.cell(3, column, value)
        major["B4"] = "WBSRDA, South 24-Parganas District Unit"
        self.workbook.save(self.path)

    def run_import(self, **options):
        output = StringIO()
        call_command("import_excel", str(self.path), stdout=output, **options)
        return output.getvalue()

    def test_dry_run_writes_nothing(self):
        with self.assertNumQueries(0):
            output = self.run_import(dry_run=True)
        self.assertIn("DRY RUN", output)
        self.assertEqual(Department.objects.count(), 0)
        self.assertEqual(FormField.objects.count(), 0)

    def test_imports_configuration_not_accounts_or_project_data(self):
        self.run_import()
        self.assertEqual(Department.objects.count(), 9)
        self.assertEqual(OrganizationalUnit.objects.count(), 9)
        self.assertEqual(Scheme.objects.count(), 1)
        self.assertEqual(FormTemplate.objects.count(), 2)
        self.assertEqual(FormVersion.objects.filter(status="DRAFT").count(), 2)
        self.assertEqual(FormField.objects.count(), 7)
        field = FormField.objects.get(version__template__kind="SCHEME")
        self.assertEqual(field.data_type, "INTEGER")
        self.assertEqual(field.measurement_basis, "CUMULATIVE")
        self.assertFalse(field.required)
        status = FormField.objects.get(key="physical_status")
        self.assertEqual(len(status.options), 4)
        self.assertEqual(User.objects.count(), 0)
        self.assertEqual(DataEntry.objects.count(), 0)
        self.assertEqual(MajorWorkProject.objects.count(), 0)

    def test_rerun_preserves_existing_active_forms_and_manual_edits(self):
        self.run_import()
        version = FormVersion.objects.get(template__kind="SCHEME")
        version.status = "ACTIVE"
        version.save(update_fields=["status"])
        field = version.fields.get()
        field.label = "Admin edited label"
        field.save(update_fields=["label"])
        output = self.run_import()
        self.assertIn("fields_created: 0", output)
        self.assertEqual(Scheme.objects.count(), 1)
        self.assertEqual(FormVersion.objects.count(), 2)
        self.assertEqual(FormField.objects.count(), 7)
        field.refresh_from_db()
        self.assertEqual(field.label, "Admin edited label")

    def test_invalid_workbook_does_not_write_partial_data(self):
        self.workbook["Major Works"]["B4"] = "Unrecognized Department"
        self.workbook.save(self.path)
        with self.assertRaisesMessage(CommandError, "unrecognized parent"):
            self.run_import()
        self.assertEqual(Department.objects.count(), 0)

    def test_existing_category_conflict_rolls_back_import(self):
        department = Department.objects.create(code="AGRI", name="Agriculture")
        Scheme.objects.create(department=department, code="EXISTING", name="AGRISTACK", category="STATE")
        with self.assertRaisesMessage(CommandError, "category differs"):
            self.run_import()
        self.assertEqual(Department.objects.count(), 1)
        self.assertEqual(OrganizationalUnit.objects.count(), 0)
        self.assertEqual(FormTemplate.objects.count(), 0)

    def test_duplicate_scheme_rows_are_rejected(self):
        self.workbook["Agri"]["B8"] = "2) AGRISTACK"
        self.workbook["Agri"]["C8"] = "i) Another indicator"
        self.workbook.save(self.path)
        with self.assertRaisesMessage(CommandError, "duplicate scheme"):
            self.run_import()

    def test_parameter_without_scheme_is_rejected(self):
        self.workbook["Agri"]["C8"] = "i) Count without a named scheme"
        self.workbook.save(self.path)
        with self.assertRaisesMessage(CommandError, "no scheme name"):
            self.run_import()

    def test_excel_formula_labels_are_rejected(self):
        self.workbook["Agri"]["C7"] = "=1+1"
        self.workbook.save(self.path)
        with self.assertRaisesMessage(CommandError, "formula labels"):
            self.run_import()
