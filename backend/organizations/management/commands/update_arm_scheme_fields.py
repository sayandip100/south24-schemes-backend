"""Stage additional December ARM indicators on the existing scheme forms."""
import re

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from dynamic_forms.admin_services import create_version, require_editable, save_field
from dynamic_forms.models import FormTemplate, FormVersion


def indicator(key, label, kind="INTEGER", unit="count", help_text=""):
    rules = {"min": 0} if kind in {"INTEGER", "DECIMAL"} else {}
    if unit == "%":
        rules["max"] = 100
    return {
        "key": f"arm_{key}", "label": label, "data_type": kind, "unit": unit,
        "required": False, "validation_rules": rules, "help_text": help_text,
    }


def coverage_ranks():
    fields = []
    for group, title in (("highest", "Highest coverage"), ("lagging", "Lagging")):
        for rank in range(1, 4):
            fields.extend([
                indicator(f"{group}_area_{rank}", f"{title} {rank}: block or municipality", "TEXT", ""),
                indicator(f"{group}_digitization_{rank}", f"{title} {rank}: digitization percentage", "DECIMAL", "%"),
            ])
    return fields


HEALTH_COVERAGE = [
    indicator("beneficiary_count", "Total beneficiaries"),
    indicator("asha_field_verification", "ASHA field verifications completed"),
    *coverage_ranks(),
]

ADDITIONS = {
    "SCH_AYUSHMAN_BHARAT_A1B5A0F8DA": [
        *HEALTH_COVERAGE,
        indicator("beneficiaries_treated", "Total beneficiaries treated"),
        indicator("treated_within_state", "Beneficiaries treated within the state"),
        indicator("treated_outside_state", "Beneficiaries treated outside the state"),
        indicator("funds_disbursed_to_date", "Total funds disbursed to date", "DECIMAL", "INR"),
    ],
    "SCH_MMSBY_69BC84293E": HEALTH_COVERAGE,
    "SCH_ADARSH_GRAM_COMPONENT_UNDER_PM_AJAY_DF9776E182": [
        indicator("identified_villages", "Identified villages"),
        indicator("households", "Households"),
        indicator("village_profiles_mapped", "Village profiles mapped"),
        indicator("household_survey_completion", "Household survey completion percentage", "DECIMAL", "%"),
        indicator("progress_remarks", "Progress remarks", "TEXT", ""),
    ],
    "SCH_P_M_VISWAKARMA_SCHEME_52D829484A": [
        indicator("applications_received", "Applications received"),
        indicator("applications_verified", "Applications verified"),
    ],
    "SCH_HOUSEHOLD_AND_WORKER_COVERAGE_582C0F3978": [
        indicator("gram_panchayat_coverage", "Gram Panchayats covered"),
        indicator("emrs_generated", "eMRs generated"),
        indicator("ongoing_works", "Ongoing works"),
        indicator("ekyc_completion", "e-KYC completion percentage", "DECIMAL", "%"),
        indicator("plantation_works", "Plantation works"),
    ],
    "SCH_PERSONDAYS_GENERATION_0A4C3A9389": [
        indicator("average_persondays_per_job_card", "Average person-days per job card", "DECIMAL", "person-days"),
    ],
    "SCH_EXPENDITURE_E7D78E39E8": [
        indicator("material_verified_amount", "Amount of material verification completed", "DECIMAL", "INR"),
        indicator("payments_completed_amount", "Amount of payments completed", "DECIMAL", "INR"),
        indicator("payments_in_process_amount", "Amount of payments under process", "DECIMAL", "INR",
                  "Enter the amount under process after generation of the wage list."),
        indicator("fund_verification_status", "Fund verification status", "TEXT", ""),
        indicator("blocks_with_pending_verification", "Blocks with pending verification", "TEXT", "",
                  "List up to three blocks highlighted in the ARM report."),
        indicator("leading_cleared_blocks", "Leading blocks with verification cleared", "TEXT", "",
                  "List up to three blocks highlighted in the ARM report."),
    ],
}

AYUSHMAN = "SCH_AYUSHMAN_BHARAT_A1B5A0F8DA"
AYUSHMAN_ORIGINAL_KEYS = {
    "field_digitization_numbers_1beab19b24",
    "field_verification_numbers_a4da3e300d",
    "field_ekyc_numbers_c8a65e3a79",
    "field_card_generated_by_nha_numbers_432daccfdb",
}


def normalize(label):
    return re.sub(r"[^a-z0-9]", "", label.lower())


class Command(BaseCommand):
    help = "Preview or stage extra ARM indicators on the existing scheme forms."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Save the changes as draft forms.")

    @transaction.atomic
    def handle(self, *args, **options):
        apply = options["apply"]
        total = 0
        changed = 0
        for scheme_code, desired in ADDITIONS.items():
            queryset = FormTemplate.objects.filter(scheme__code=scheme_code)
            if apply:
                queryset = queryset.select_for_update()
            try:
                template = queryset.get()
            except FormTemplate.DoesNotExist as exc:
                raise CommandError(f"Existing scheme form not found: {scheme_code}") from exc
            draft = template.versions.filter(status="DRAFT").first()
            active = template.versions.filter(status="ACTIVE").first()
            source = draft or active
            if source is None:
                raise CommandError(f"No active or draft version for {scheme_code}")
            if source.fields.filter(data_type="ROWS").exists():
                continue  # The reviewed form supersedes the legacy ARM field layout.
            keys = set(source.fields.values_list("key", flat=True))
            if scheme_code == AYUSHMAN and not AYUSHMAN_ORIGINAL_KEYS <= keys:
                if draft:
                    raise CommandError("Ayushman Bharat already has a draft that needs review before updating.")
                # The published test form stays intact. Start with the original indicator version.
                source = template.versions.filter(status="RETIRED", version_number=1).first()
                if not source or not AYUSHMAN_ORIGINAL_KEYS <= set(source.fields.values_list("key", flat=True)):
                    raise CommandError("Original Ayushman Bharat indicators could not be located.")
                keys = set(source.fields.values_list("key", flat=True))
            labels = {normalize(label) for label in source.fields.values_list("label", flat=True)}
            additions = [field for field in desired if field["key"] not in keys and normalize(field["label"]) not in labels]
            if not additions:
                continue
            if draft:
                require_editable(draft)
            self.stdout.write(f"{template.scheme.name}: {len(additions)} new fields in {'existing' if draft else 'new'} draft")
            if apply:
                version_id = draft.pk if draft else create_version(template.pk, source.pk)
                for field in additions:
                    save_field(version_id, field)
                version = FormVersion.objects.get(pk=version_id)
                self.stdout.write(f"  Saved draft version {version.version_number}")
            total += len(additions)
            changed += 1
        self.stdout.write(self.style.SUCCESS(f"{'Applied' if apply else 'Preview'}: {changed} forms, {total} additional fields."))
