"""Provision the initial 37 assigned accounts and privately export credentials."""

import csv
import os
from pathlib import Path
import secrets
import string

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.hashers import get_hasher, identify_hasher
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import UserAssignment
from organizations.models import OrganizationalUnit


ACCOUNT_SPECS = [
    ("HFW_DISTRICT", "HFW100"),
    ("DMEEO_DISTRICT", "DMEEO100"),
    ("AGRI_DISTRICT", "AGRI100"),
    ("ARD_DISTRICT", "ARD100"),
    ("MSME_T_DISTRICT", "MSME100"),
    ("FISHERIES_DISTRICT", "FISH100"),
    ("VBGRAMG_DISTRICT", "VBGRAMG100"),
    ("BCW_DISTRICT", "BCW100"),
    ("MW_WBSRDA_SOUTH_24_PARGANAS_DISTRICT_UN_2DD62FEAD6", "WBSRDA_S24_100"),
    ("MW_WBSRDA_DIAMOND_HARBOUR_UNIT_9EE67665AA", "WBSRDA_DH_100"),
    ("MW_PHE_ALIPORE_DIVISION_42B31C10D6", "PHE_ALIPORE_100"),
    ("MW_PHE_MECHANICAL_DIVISION_1D1229EBDF", "PHE_MECH_100"),
    ("MW_PHE_WS_DIVISION_I_75E7D6962C", "PHE_WS1_100"),
    ("MW_PWD_ROADS_SOUTH_24_PARGANAS_DIVISION_8DC8360935", "PWD_ROADS_S24_100"),
    ("MW_PWD_ROADS_DIAMOND_HARBOUR_DIVISION_A269D8EA7D", "PWD_ROADS_DH_100"),
    ("MW_PWD_ROADS_NH_DIVISION_0F10604FEE", "PWD_ROADS_NH_100"),
    ("MW_PWD_SOUTH_24_PARGANAS_DIVISION_7DCC81B9C1", "PWD_S24_100"),
    ("MW_PWDDIAMOND_HARBOUR_DIVISION_752E5F21C7", "PWD_DH_100"),
    ("MW_PWD_SOCIAL_SECTOR_DIVISION_0504176643", "PWD_SOCIAL_100"),
    ("MW_PWDSOUTH_24_PARGANAS_ELECTRICAL_DIVI_264937D01A", "PWD_ELECT_S24_100"),
    ("MW_PWD_SOUTH_KOLKATA_ELECTRICAL_HEALTH__55CE825ECF", "PWD_ELECT_SKH_100"),
    ("MW_PWD_ALIPORE_I_DIVISION_E93FD4FF6C", "PWD_ALIPORE1_100"),
    ("MW_IW_CANALS_II_DIVISION_D9F87C4525", "IW_CANALS2_100"),
    ("MW_IW_SUBURBAN_DRAINAGE_DIVISION_57C3186EDA", "IW_SUBURBAN_100"),
    ("MW_IW_KAKDWIP_IRRIGATION_DIVISION_4A5EEA006F", "IW_KAKDWIP_100"),
    ("MW_IW_JOYNAGAR_I_IRRIGATION_DIVISION_1512330FFC", "IW_JOYNAGAR1_100"),
    ("MW_IW_JOYNAGAR_II_IRRIGATION_DIVISION_1AFF69D117", "IW_JOYNAGAR2_100"),
    ("MW_IW_METROPOLITAN_DRAINAGE_IRRIGATION__A9F3A89C92", "IW_METRO2_100"),
    ("MW_IW_MAGRAHAT_DRAINAGE_IRRIGATION_DIVI_A1A575085D", "IW_MAGRAHAT_100"),
    ("MW_IW_CALCUTTA_DRAINAGE_OUTFALL_IRRIGAT_7A8967AD2C", "IW_CDO_100"),
    ("MW_WRDD_AGRI_IRRIGATION_KOLKATA_AGRI_IR_F0364215D1", "WRDD_KOL_AI_100"),
    ("MW_WRDD_AGRI_MECHANICAL_HOWRAH_AGRI_MEC_BA478F5C70", "WRDD_HOW_AM_100"),
    ("MW_WBHDCL_46F16CB836", "WBHDCL100"),
    ("MW_SUNDARBAN_DEVELOPMENT_BOARD_74FE85B044", "SDB100"),
    ("MW_KMDA_BPPD_I_DIV_0ADBFC44E0", "KMDA_BPPD1_100"),
    ("MW_KMDAWS_SECTOR_C1D73A81CD", "KMDA_WS_100"),
    ("MW_SURFACE_WATER_INVESTIGATION_DIVISION_1F5BB08AE0", "SWID3_100"),
]


def random_password():
    alphabet = string.ascii_letters + string.digits + "!@#%*-_"
    while True:
        # A letter prefix also prevents a CSV cell from becoming a formula.
        value = secrets.choice(string.ascii_letters) + "".join(
            secrets.choice(alphabet) for _ in range(19)
        )
        if all((any(c.isupper() for c in value), any(c.islower() for c in value),
                any(c.isdigit() for c in value), any(c in "!@#%*-_" for c in value))):
            return value


class Command(BaseCommand):
    help = "Create the 8 scheme and 29 Major Works accounts. Refuses to reset or overwrite existing users or credential exports."

    def add_arguments(self, parser):
        parser.add_argument("--output", required=True, type=Path, help="Private CSV output path.")

    def handle(self, *args, **options):
        output = options["output"].resolve()
        if output.suffix.lower() != ".csv":
            raise CommandError("The credential export must use a .csv extension.")
        if output.exists():
            raise CommandError("The output file already exists; it will not be overwritten.")
        if not output.parent.is_dir():
            raise CommandError("Create the output directory first.")
        if get_hasher().algorithm in {"md5", "unsalted_md5", "sha1", "unsalted_sha1"}:
            raise CommandError("A production password hasher is required for provisioning.")

        User = get_user_model()
        owns_file = False
        try:
            with transaction.atomic():
                codes = [code for code, _ in ACCOUNT_SPECS]
                units = {
                    unit.code: unit
                    for unit in OrganizationalUnit.objects.select_for_update().select_related("department").filter(code__in=codes)
                }
                if len(units) != 37:
                    raise CommandError("Expected all 37 imported units; no accounts were created.")
                for code, username in ACCOUNT_SPECS:
                    if User.objects.filter(username__iexact=username).exists():
                        raise CommandError(f"Username {username} already exists; refusing to reset any credentials.")
                    if not units[code].is_active or not units[code].department.is_active:
                        raise CommandError(f"Unit for {username} is inactive.")
                    if UserAssignment.objects.filter(unit=units[code], module="MAJOR_WORKS" if code.startswith("MW_") else "SCHEMES").exists():
                        raise CommandError(f"Unit for {username} already has an account assignment; review before provisioning.")

                rows = []
                used_passwords = set()
                for code, username in ACCOUNT_SPECS:
                    unit = units[code]
                    module = "MAJOR_WORKS" if code.startswith("MW_") else "SCHEMES"
                    user = User(username=username, role="USER", is_active=True, is_staff=False, is_superuser=False, must_change_password=True)
                    password = random_password()
                    while password in used_passwords:
                        password = random_password()
                    used_passwords.add(password)
                    validate_password(password, user=user)
                    user.set_password(password)
                    user.full_clean()
                    user.save()
                    UserAssignment.objects.create(user=user, unit=unit, module=module)

                    stored = User.objects.get(pk=user.pk)
                    if stored.password == password or not stored.check_password(password):
                        raise CommandError("Password hashing verification failed; all changes will be rolled back.")
                    identify_hasher(stored.password)
                    authenticated = authenticate(username=username, password=password)
                    if authenticated is None or authenticated.pk != user.pk:
                        raise CommandError("Login verification failed; all changes will be rolled back.")
                    if stored.assignments.count() != 1:
                        raise CommandError("Account assignment verification failed.")
                    rows.append({
                        "module": module, "department": unit.department.name,
                        "unit": unit.name, "unit_code": unit.code,
                        "username": username, "temporary_password": password,
                    })

                descriptor = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                owns_file = True
                with os.fdopen(descriptor, "w", encoding="utf-8-sig", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
                    handle.flush()
                    os.fsync(handle.fileno())
                with output.open(encoding="utf-8-sig", newline="") as handle:
                    exported = list(csv.DictReader(handle))
                if exported != rows or len(exported) != 37:
                    raise CommandError("Credential export verification failed; all changes will be rolled back.")
        except BaseException:
            if owns_file:
                output.unlink(missing_ok=True)
            raise

        self.stdout.write(self.style.SUCCESS("Created and verified 37 accounts: 8 SCHEMES and 29 MAJOR_WORKS."))
        self.stdout.write("All accounts have role USER and exactly one assignment. Existing accounts were not modified.")
        self.stdout.write("Passwords are hashed in PostgreSQL. Plaintext temporary passwords appear only in the private CSV export.")
        self.stdout.write(f"Credential CSV: {output}")
        self.stdout.write("First-login password changes are required before normal API access.")
