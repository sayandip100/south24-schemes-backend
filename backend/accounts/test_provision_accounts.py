import csv
from io import StringIO
from pathlib import Path
import tempfile

from django.contrib.auth.hashers import PBKDF2PasswordHasher
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from accounts.models import User, UserAssignment
from accounts.management.commands.provision_initial_accounts import ACCOUNT_SPECS
from organizations.models import Department, OrganizationalUnit


class FastTestPBKDF2PasswordHasher(PBKDF2PasswordHasher):
    iterations = 1000


@override_settings(PASSWORD_HASHERS=["accounts.test_provision_accounts.FastTestPBKDF2PasswordHasher"])
class ProvisionAccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.department = Department.objects.create(code="TEST", name="Test Department")
        for code, _ in ACCOUNT_SPECS:
            OrganizationalUnit.objects.create(code=code, name=code, department=cls.department)

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.output = Path(self.directory.name) / "credentials.csv"

    def run_provision(self):
        output = StringIO()
        call_command("provision_initial_accounts", output=self.output, stdout=output)
        return output.getvalue()

    def test_creates_all_accounts_with_verified_hashes_and_assignments(self):
        admin = User.objects.create_user(username="app_admin", password="admin-test-password", role="ADMIN")
        original_hash = admin.password
        output = self.run_provision()
        with self.output.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 37)
        self.assertEqual(len({row["temporary_password"] for row in rows}), 37)
        self.assertEqual(sum(row["module"] == "SCHEMES" for row in rows), 8)
        self.assertEqual(sum(row["module"] == "MAJOR_WORKS" for row in rows), 29)
        self.assertEqual(UserAssignment.objects.count(), 37)
        for row in rows:
            user = User.objects.get(username=row["username"])
            self.assertEqual(user.role, "USER")
            self.assertFalse(user.is_staff)
            self.assertFalse(user.is_superuser)
            self.assertNotEqual(user.password, row["temporary_password"])
            self.assertTrue(user.check_password(row["temporary_password"]))
            self.assertEqual(len(row["temporary_password"]), 20)
            self.assertNotIn(row["temporary_password"], output)
            assignment = user.assignments.get()
            self.assertEqual(assignment.unit.code, row["unit_code"])
            self.assertEqual(assignment.module, row["module"])
        admin.refresh_from_db()
        self.assertEqual(admin.password, original_hash)

    def test_existing_username_aborts_without_file_or_partial_accounts(self):
        user = User.objects.create_user(username="dmeeo100", password="existing-test-password")
        with self.assertRaisesMessage(CommandError, "already exists"):
            self.run_provision()
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(User.objects.get().password, user.password)
        self.assertEqual(UserAssignment.objects.count(), 0)
        self.assertFalse(self.output.exists())

    def test_existing_csv_is_not_overwritten(self):
        self.output.write_text("existing private export", encoding="utf-8")
        with self.assertRaisesMessage(CommandError, "will not be overwritten"):
            self.run_provision()
        self.assertEqual(self.output.read_text(), "existing private export")
        self.assertEqual(User.objects.count(), 0)

    def test_missing_unit_aborts(self):
        OrganizationalUnit.objects.first().delete()
        with self.assertRaisesMessage(CommandError, "Expected all 37"):
            self.run_provision()
        self.assertFalse(self.output.exists())
        self.assertEqual(User.objects.count(), 0)
