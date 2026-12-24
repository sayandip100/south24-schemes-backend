from collections import Counter
import re

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify

from dynamic_forms.models import FormField, FormTemplate, FormVersion
from organizations.models import Department, OrganizationalUnit
from reporting.services import validate_configuration
from schemes.models import Scheme

from ..arm_december_catalog import DEPARTMENTS, REPORTS


def normalized(value):
    return re.sub(r"[^a-z0-9]", "", value.lower().replace("&", "and"))


def matches(record, names):
    return normalized(record.name) in names or normalized(record.code) in names


class Command(BaseCommand):
    help = "Preview or import December ARM reporting forms as drafts without replacing existing records."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Write the new configurations to the database.")

    @transaction.atomic
    def handle(self, *args, **options):
        apply = options["apply"]
        stats = Counter()
        departments = list(Department.objects.select_for_update().order_by("pk")) if apply else list(Department.objects.all())
        schemes = list(Scheme.objects.all())
        owners = {}
        for owner, (name, aliases) in DEPARTMENTS.items():
            code = f"ARM_{owner}"
            names = {normalized(text) for text in (name, code, *aliases)}
            found = [record for record in departments if matches(record, names)]
            if len(found) > 1:
                raise CommandError(f"Ambiguous department match for {name}")
            if found:
                owners[owner] = found[0]
                continue
            if owner in {"AGRI", "HEALTH", "BCW", "PHE", "IW"}:
                raise CommandError(f"Expected an existing department for {name}")
            stats["departments"] += 1
            self.stdout.write(f"New department: {name}")
            owners[owner] = Department(code=code, name=name)
            if apply:
                owners[owner].full_clean()
                owners[owner].save()

        for section, owner, code, name, category, definitions, aliases in REPORTS:
            department = owners[owner]
            names = {normalized(text) for text in (name, code, *aliases)}
            found = [record for record in schemes if matches(record, names)]
            if found:
                stats["skipped_existing"] += 1
                self.stdout.write(f"Existing scheme retained: {name} ({found[0].name})")
                continue
            stats["schemes"] += 1
            self.stdout.write(f"ARM {section}: {department.name} / {name} ({len(definitions)} fields)")
            if not apply:
                stats["fields"] += len(definitions)
                continue
            scheme = Scheme(
                department=department, code=code, name=name, category=category,
                description=f"December ARM district format, agenda item {section}. Review reporting ownership and category before activation.",
            )
            scheme.full_clean()
            scheme.save()
            schemes.append(scheme)
            if not OrganizationalUnit.objects.filter(department=department, is_active=True).exists():
                unit = OrganizationalUnit(department=department, code=f"ARM_{owner}_DISTRICT", name=f"{department.name} District Reporting")
                unit.full_clean()
                unit.save()
                stats["reporting_units"] += 1
            template = FormTemplate.objects.create(scheme=scheme, kind="SCHEME", name=f"{name} form")
            version = FormVersion.objects.create(template=template, version_number=1, status="DRAFT")
            fields = []
            used_keys = set()
            for index, (label, kind, unit) in enumerate(definitions, 1):
                key = slugify(label).replace("-", "_")[:90].strip("_")
                if not key or not key[0].isalpha():
                    key = f"field_{key}"
                if key in used_keys:
                    key = f"{key}_{index}"
                used_keys.add(key)
                rules = {"min": 0} if kind in {"INTEGER", "DECIMAL"} else {}
                if unit == "%":
                    rules["max"] = 100
                help_text = "Enter the calculated value from the ARM table." if "percentage" in label.lower() or "plus received" in label or "minus disposed" in label else ""
                field = FormField(
                    version=version, key=key, label=label, data_type=kind, unit=unit,
                    required=False, display_order=index, validation_rules=rules, help_text=help_text,
                )
                field.clean_fields()
                validate_configuration(field)
                fields.append(field)
            FormField.objects.bulk_create(fields)
            stats["fields"] += len(fields)
        self.stdout.write(self.style.SUCCESS(
            f"{'Applied' if apply else 'Preview'}: {stats['departments']} new departments, "
            f"{stats['schemes']} new schemes/reporting topics, {stats['fields']} fields, "
            f"{stats['reporting_units']} reporting units created, {stats['skipped_existing']} matching schemes skipped."
        ))
