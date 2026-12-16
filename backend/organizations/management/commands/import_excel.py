"""Import configuration from the supplied Flagship Schemes workbook layout."""

from collections import Counter
import hashlib
from pathlib import Path
import re
from zipfile import BadZipFile

import openpyxl
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify

from dynamic_forms.models import FormField, FormTemplate, FormVersion
from organizations.models import Department, OrganizationalUnit
from schemes.models import Scheme


DEPARTMENT_SHEETS = {
    "HFW": "HFW", "DMEEO": "DMEEO", "Agri": "AGRI", "ARD": "ARD",
    "MSME&T Dept": "MSME_T", "Fisheries": "FISHERIES",
    "VBGRAMG": "VBGRAMG", "BCW": "BCW",
}

# Parent grouping is proposed from the department prefixes in the unit labels.
MAJOR_PARENTS = [
    ("WBSRDA", "WBSRDA"), ("PHE", "PHE"),
    ("PWD (Roads)", "PWD_ROADS"), ("PWD", "PWD"),
    ("I&W", "IW"), ("WRDD", "WRDD"), ("WBHDCL", "WBHDCL"),
    ("Sundarban Development Board", "SDB"), ("KMDA", "KMDA"),
    ("Surface Water Investigation Division", "SWID"),
]


def text(value, location):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise CommandError(f"{location}: expected a text label.")
    value = " ".join(value.split())
    if value.startswith("="):
        raise CommandError(f"{location}: formula labels are not supported.")
    return value


def label(value, location):
    value = text(value, location)
    return re.sub(r"^(?:\d+|[ivx]+)\)\s*", "", value, flags=re.I).strip()


def stable_code(prefix, value, limit):
    slug = slugify(value).replace("-", "_") or "item"
    digest = hashlib.sha256(value.casefold().encode("utf-8")).hexdigest()[:10]
    return f"{prefix}_{slug[:limit - len(prefix) - 12]}_{digest}".upper()


def field_spec(value, location, order):
    lower = value.lower()
    data_type, unit = "INTEGER", "count"
    if any(word in lower for word in ("amount", "expenditure", "charges paid")):
        data_type = "DECIMAL"
        unit = "INR" if re.search(r"\brs\.?\b", lower) else ""
    elif "production in mt" in lower:
        data_type, unit = "DECIMAL", "MT"
    elif "persondays" in lower or "persondays" in location.lower():
        unit = "person-days"
    basis = "CUMULATIVE" if re.search(r"(?:up\s*to|till)\s*date", lower) else "UNSPECIFIED"
    return {
        "key": stable_code("field", value, 100).lower(),
        "label": value,
        "data_type": data_type,
        "unit": unit,
        "required": False,
        "display_order": order,
        "options": [],
        "validation_rules": {"min": 0},
        "measurement_basis": basis,
        "help_text": f"Source: {location}. Type, unit, required rule, and reporting basis need review.",
    }


def read_plan(path):
    if not path.is_file() or path.suffix.lower() != ".xlsx":
        raise CommandError("Provide an existing .xlsx workbook path.")
    try:
        workbook = openpyxl.load_workbook(path, read_only=True, data_only=False)
    except (OSError, BadZipFile, ValueError) as exc:
        raise CommandError(f"Cannot read workbook: {exc}") from exc

    plan = {"departments": [], "schemes": [], "units": [], "major_fields": []}
    try:
        expected = set(DEPARTMENT_SHEETS) | {"Major Works"}
        if set(workbook.sheetnames) != expected:
            raise CommandError("Workbook sheets do not match the supplied Flagship Schemes template.")

        for sheet_name, code in DEPARTMENT_SHEETS.items():
            sheet = workbook[sheet_name]
            name = text(sheet["C3"].value, f"{sheet_name}!C3")
            if not name:
                raise CommandError(f"{sheet_name}!C3: missing department name.")
            if text(sheet["B6"].value, sheet_name) != "Central Schemes" or text(
                sheet["B12"].value, sheet_name
            ) != "State Schemes":
                raise CommandError(f"{sheet_name}: unexpected scheme section layout.")
            plan["departments"].append({"code": code, "name": name})
            plan["units"].append({
                "department_code": code, "code": f"{code}_DISTRICT",
                "name": f"{name} District Office", "major": False,
            })
            seen_schemes = set()
            for category, rows in (("CENTRAL", range(7, 12)), ("STATE", range(13, 18))):
                for row in rows:
                    location = f"{sheet_name}!B{row}"
                    scheme_name = label(sheet.cell(row, 2).value, location)
                    fields = []
                    seen_fields = set()
                    for col in range(3, 8):
                        cell = sheet.cell(row, col)
                        coordinate = f"{openpyxl.utils.get_column_letter(col)}{row}"
                        field_label = label(cell.value, f"{sheet_name}!{coordinate}")
                        if not field_label:
                            continue
                        if field_label.casefold() in seen_fields:
                            raise CommandError(f"{location}: duplicate parameter label.")
                        seen_fields.add(field_label.casefold())
                        fields.append(field_spec(field_label, f"{sheet_name}!{coordinate}", len(fields) + 1))
                    if not scheme_name:
                        if fields:
                            raise CommandError(f"{location}: populated parameters have no scheme name.")
                        continue
                    if not fields:
                        raise CommandError(f"{location}: scheme has no populated parameters.")
                    if scheme_name.casefold() in seen_schemes:
                        raise CommandError(f"{location}: duplicate scheme name.")
                    seen_schemes.add(scheme_name.casefold())
                    plan["schemes"].append({
                        "department_code": code, "code": stable_code("SCH", scheme_name, 50),
                        "name": scheme_name, "category": category, "fields": fields,
                        "source": location,
                    })

        major = workbook["Major Works"]
        if [text(major.cell(3, col).value, "Major Works!row 3") for col in (1, 2)] != [
            "Sl.No.", "Name of Department with Sub Division"
        ]:
            raise CommandError("Major Works: unexpected table headers.")
        known_departments = {item["code"] for item in plan["departments"]}
        seen_units = set()
        for row in range(4, major.max_row + 1):
            name = text(major.cell(row, 2).value, f"Major Works!B{row}")
            if not name:
                continue
            if name.casefold() in seen_units:
                raise CommandError(f"Major Works!B{row}: duplicate unit label.")
            seen_units.add(name.casefold())
            parent = next(((prefix, code) for prefix, code in MAJOR_PARENTS if name.casefold().startswith(prefix.casefold())), None)
            if parent is None:
                raise CommandError(f"Major Works!B{row}: unrecognized parent department; review its mapping first.")
            prefix, code = parent
            if code not in known_departments:
                plan["departments"].append({"code": code, "name": prefix})
                known_departments.add(code)
            plan["units"].append({
                "department_code": code, "code": stable_code("MW", name, 50),
                "name": name, "major": True,
            })

        definitions = [
            (3, "project_description", "TEXT"), (4, "sanctioned_date", "DATE"),
            (5, "estimated_amount", "DECIMAL"), (6, "physical_status", "SELECT"),
            (7, "dlp_period", "TEXT"), (8, "tentative_completion_date", "DATE"),
        ]
        for order, (column, key, data_type) in enumerate(definitions, 1):
            field_label = text(major.cell(3, column).value, f"Major Works!row 3 column {column}")
            if not field_label:
                raise CommandError("Major Works: a required header is missing.")
            plan["major_fields"].append({
                "key": key, "label": field_label, "data_type": data_type,
                "unit": "", "required": False, "display_order": order,
                "options": [
                    {"value": "UNDER_PROCESS", "label": "Under process"},
                    {"value": "ONGOING", "label": "Work going on"},
                    {"value": "COMPLETED", "label": "Completed"},
                    {"value": "OTHERS", "label": "Others"},
                ] if key == "physical_status" else [],
                "validation_rules": {"min": 0} if data_type == "DECIMAL" else {},
                "measurement_basis": "UNSPECIFIED",
                "help_text": f"Source: Major Works!{openpyxl.utils.get_column_letter(column)}3. Required rules and monetary units need review.",
            })
    finally:
        workbook.close()

    # Validate model field lengths/choices without querying or changing the DB.
    for item in plan["departments"]:
        Department(**item).clean_fields()
    for item in plan["units"]:
        OrganizationalUnit(code=item["code"], name=item["name"]).clean_fields(exclude=["department"])
    for item in plan["schemes"]:
        Scheme(code=item["code"], name=item["name"], category=item["category"]).clean_fields(exclude=["department"])
    for item in [field for scheme in plan["schemes"] for field in scheme["fields"]] + plan["major_fields"]:
        FormField(**item).clean_fields(exclude=["version"])
    return plan


class Command(BaseCommand):
    help = "Import initial departments, units, schemes, and DRAFT forms. Never creates accounts or monitoring entries."

    def add_arguments(self, parser):
        parser.add_argument("workbook", type=Path)
        parser.add_argument("--dry-run", action="store_true", help="Preview the workbook without database writes.")

    def handle(self, *args, **options):
        try:
            plan = read_plan(options["workbook"])
        except ValidationError as exc:
            raise CommandError(f"Workbook configuration failed validation: {exc}") from exc
        scheme_fields = sum(len(item["fields"]) for item in plan["schemes"])
        self.stdout.write(
            f"Workbook: {len(plan['departments'])} department records, {len(plan['units'])} units "
            f"({sum(item['major'] for item in plan['units'])} Major Works), "
            f"{len(plan['schemes'])} schemes, {scheme_fields} scheme fields, "
            f"{len(plan['major_fields'])} shared Major Works fields."
        )
        self.stdout.write("Review: Central/State follows the workbook, not an external classification check.")
        self.stdout.write("Review: field types are proposals; required=False until configured. Confirm units and reporting basis.")
        self.stdout.write("Review: combined indicators are kept intact. Department-sheet Major Works narrative is not imported as project data.")
        self.stdout.write("Review: Major Works parent departments are grouped by source-name prefixes.")

        if options["dry_run"]:
            for scheme in plan["schemes"]:
                self.stdout.write(f"{scheme['department_code']} / {scheme['category']} / {scheme['name']}")
                for field in scheme["fields"]:
                    self.stdout.write(f"  {field['label']} [{field['data_type']}; {field['unit'] or 'unit unspecified'}; {field['measurement_basis']}]")
            for unit in plan["units"]:
                if unit["major"]:
                    self.stdout.write(f"Major Works unit: {unit['department_code']} / {unit['name']}")
            for field in plan["major_fields"]:
                self.stdout.write(f"Shared Major Works field: {field['label']} [{field['data_type']}]")
            self.stdout.write(self.style.SUCCESS("DRY RUN: no database records were written. Existing-record conflicts are checked during import."))
            return

        counts = Counter()
        with transaction.atomic():
            departments = {}
            for item in plan["departments"]:
                obj, created = Department.objects.get_or_create(code=item["code"], defaults={"name": item["name"]})
                if obj.name.casefold() != item["name"].casefold():
                    raise CommandError(f"Department code {item['code']} has a different name. Resolve the mapping before importing.")
                departments[item["code"]] = obj
                counts["departments_created"] += created

            for item in plan["units"]:
                obj, created = OrganizationalUnit.objects.get_or_create(
                    code=item["code"], defaults={"department": departments[item["department_code"]], "name": item["name"]}
                )
                if obj.department_id != departments[item["department_code"]].pk:
                    raise CommandError(f"Unit {item['code']} belongs to a different department.")
                counts["units_created"] += created

            for item in plan["schemes"]:
                department = departments[item["department_code"]]
                matches = Scheme.objects.filter(department=department, name__iexact=item["name"])
                if matches.count() > 1:
                    raise CommandError(f"Ambiguous existing scheme: {item['name']}")
                scheme = matches.first()
                created = False
                if scheme is None:
                    scheme, created = Scheme.objects.get_or_create(
                        department=department, code=item["code"],
                        defaults={"name": item["name"], "category": item["category"], "description": f"Initial configuration source: {item['source']}."},
                    )
                if scheme.category != item["category"]:
                    raise CommandError(f"Existing scheme category differs for {item['name']}; no changes committed.")
                counts["schemes_created"] += created
                template, created = FormTemplate.objects.get_or_create(
                    scheme=scheme, defaults={"kind": "SCHEME", "name": f"{scheme.name[:245]} form"}
                )
                self.seed_form(template, item["fields"], created, counts)

            template, created = FormTemplate.objects.get_or_create(
                kind="MAJOR_WORKS", defaults={"name": "Shared Major Works form"}
            )
            self.seed_form(template, plan["major_fields"], created, counts)

        for key in ("departments_created", "units_created", "schemes_created", "templates_created", "versions_created", "fields_created", "existing_forms_preserved"):
            self.stdout.write(f"{key}: {counts[key]}")
        self.stdout.write(self.style.SUCCESS("Import committed. Forms remain DRAFT; no users, projects, reporting periods, or monitoring entries were created."))

    def seed_form(self, template, fields, created, counts):
        if not created:
            counts["existing_forms_preserved"] += 1
            return
        counts["templates_created"] += 1
        version = FormVersion.objects.create(template=template, version_number=1, status="DRAFT")
        counts["versions_created"] += 1
        FormField.objects.bulk_create([FormField(version=version, **field) for field in fields])
        counts["fields_created"] += len(fields)
