"""Add the filled ARM report's new topics and update the existing form drafts."""

from collections import Counter

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from dynamic_forms.admin_services import create_version, require_editable, validate_field
from dynamic_forms.models import FormField, FormTemplate, FormVersion
from organizations.models import Department
from reporting.services import form_fields_cache_key, invalidate_form_fields
from schemes.admin_services import save_scheme
from schemes.models import Scheme

from ..arm_pdf_catalog import DRAFT_ADDITIONS, NEW_REPORTS, OBSOLETE
from .import_arm_december import matches, normalized


class Command(BaseCommand):
    help = "Preview or apply the filled ARM PDF's additional reporting fields as drafts."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Save the reviewed additions.")

    @transaction.atomic
    def handle(self, *args, **options):
        apply = options["apply"]
        stats = Counter()
        departments = Department.objects.all()
        if apply:
            departments = departments.select_for_update()
        owners = {row.code: row for row in departments.order_by("pk")}
        schemes = list(Scheme.objects.all())
        for owner, code, name, category, aliases, fields in NEW_REPORTS:
            if owner not in owners:
                raise CommandError(f"Expected existing department {owner}")
            names = {normalized(value) for value in (code, name, *aliases)}
            existing = [scheme for scheme in schemes if matches(scheme, names)]
            if len(existing) > 1:
                raise CommandError(f"Ambiguous scheme match for {name}")
            if existing:
                self.update_draft(existing[0].code, fields, apply, stats, existing[0].pk)
                continue
            self.stdout.write(f"New reporting form: {name} ({len(fields)} fields)")
            stats["new"] += 1
            stats["fields"] += len(fields)
            if apply:
                save_scheme({
                    "department_id": owners[owner].pk, "code": code, "name": name,
                    "category": category, "is_active": True, "fields": fields,
                    "description": "Filled December ARM report. Review reporting ownership and category before activation.",
                })

        for code, fields in DRAFT_ADDITIONS.items():
            self.update_draft(code, fields, apply, stats)
        action = "Applied" if apply else "Preview"
        self.stdout.write(self.style.SUCCESS(
            f"{action}: {stats['new']} new reporting forms, {stats['updated']} updated drafts, "
            f"{stats['fields']} fields added, {stats['replaced']} obsolete draft fields replaced, "
            f"{stats['clarified']} labels clarified."
        ))

    def update_draft(self, code, definitions, apply, stats, scheme_id=None):
        templates = FormTemplate.objects.all()
        if apply:
            templates = templates.select_for_update()
        lookup = {"scheme_id": scheme_id} if scheme_id else {"scheme__code": code}
        try:
            template = templates.get(**lookup)
        except (FormTemplate.DoesNotExist, FormTemplate.MultipleObjectsReturned) as exc:
            raise CommandError(f"Expected one existing form template for {code}") from exc
        draft = template.versions.filter(status="DRAFT").first()
        source = draft or template.versions.filter(status="ACTIVE").first()
        if not source:
            raise CommandError(f"Expected an active or draft form for {code}")
        fields = list(source.fields.all())
        if code in DRAFT_ADDITIONS and any(field.data_type == "ROWS" for field in fields):
            return  # Keep the reviewed layout when rerunning the legacy import.
        by_key = {item.key: item for item in fields}
        by_label = {normalized(item.label): item for item in fields}
        missing = []
        for definition in definitions:
            match = by_key.get(definition["key"]) or by_label.get(normalized(definition["label"]))
            if not match:
                missing.append(definition)
            elif (match.data_type, match.unit) != (definition["data_type"], definition["unit"]):
                raise CommandError(f"{code}: review the type or unit of {match.label} before importing.")
        obsolete_keys = {
            key for key, label, kind, unit in OBSOLETE.get(code, ())
            if key in by_key and (by_key[key].label, by_key[key].data_type, by_key[key].unit) == (label, kind, unit)
        }
        clarified = {
            item.key: item.label.replace("(ARM export unit: lakh)", "(total)")
            for item in fields if code == "ARM_ROADS" and item.key.endswith("_amount_involved_arm_export_unit_lakh")
            and item.label.endswith("(ARM export unit: lakh)")
        }
        if not (missing or obsolete_keys or clarified):
            return
        if draft:
            require_editable(draft)
        self.stdout.write(f"{code}: {len(missing)} additions, {len(obsolete_keys)} obsolete fields, {len(clarified)} label changes")
        stats["updated"] += 1
        stats["fields"] += len(missing)
        stats["replaced"] += len(obsolete_keys)
        stats["clarified"] += len(clarified)
        if not apply:
            return
        if not draft:
            draft = FormVersion.objects.get(pk=create_version(template.pk, source.pk))

        old_cache_key = form_fields_cache_key(draft)
        historical = FormField.objects.filter(
            version__template=template, key__in=[item["key"] for item in missing],
        ).exclude(version=draft).filter(
            Q(version__status__in=["ACTIVE", "RETIRED"]) | Q(version__data_entries__isnull=False)
        ).values_list("key", "data_type", "unit", "measurement_basis")
        meanings = {item["key"]: (item["data_type"], item["unit"], "UNSPECIFIED") for item in missing}
        for key, kind, unit, basis in historical:
            if meanings[key] != (kind, unit, basis):
                raise CommandError(f"{code}: {key} conflicts with a historical indicator.")

        draft.fields.filter(key__in=obsolete_keys).delete()
        for key, label in clarified.items():
            draft.fields.filter(key=key).update(
                label=label, help_text="Enter rupees. Verify the source unit before transcribing from the ARM PDF.",
                updated_at=timezone.now(),
            )
        last = max((item.display_order for item in fields), default=0)
        additions = [
            FormField(version=draft, display_order=last + index, **definition)
            for index, definition in enumerate(missing, 1)
        ]
        for item in additions:
            validate_field(item)
        FormField.objects.bulk_create(additions)
        if code in {"ARM_SURYA", "ARM_TOURISM", "ARM_ASSET_INDEX"}:
            # Keep each row's typed inputs together after extending its slot range.
            order = {item["key"]: index for index, item in enumerate(definitions)}
            rows = sorted(draft.fields.all(), key=lambda item: order.get(item.key, len(order) + item.display_order))
            now = timezone.now()
            for position, item in enumerate(rows, 1):
                item.display_order = position
                item.updated_at = now
            FormField.objects.bulk_update(rows, ["display_order", "updated_at"])
        invalidate_form_fields(draft, old_cache_key)
