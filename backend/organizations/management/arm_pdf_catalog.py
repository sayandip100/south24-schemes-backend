"""Additional definitions identified in the filled South 24 Parganas ARM PDF."""


def field(key, label, kind="INTEGER", unit="count", help_text=""):
    rules = {"min": 0} if kind in {"INTEGER", "DECIMAL"} else {}
    if unit == "%":
        rules["max"] = 100
    return dict(key=key, label=label, data_type=kind, unit=unit, required=False,
                validation_rules=rules, help_text=help_text)


def money(key, label, help_text=""):
    return field(key, label, "DECIMAL", "INR", help_text)


def notes(key, label):
    return field(key, label, "TEXT", "")


NEW_REPORTS = (
    ("MSME_T", "ARM_PMEGP", "Prime Minister's Employment Generation Programme (PMEGP)", "CENTRAL",
     ("PMEGP", "Prime Minister Employment Generation Programme"),
     [field("sanctioned_count", "Number sanctioned"), money("sanctioned_amount", "Sanctioned amount")]),
    ("MSME_T", "ARM_MSME_CLEARANCES", "MSME Pollution Clearances (CTE/CTO)", "STATE",
     ("Pollution (CTE/CTO)", "Pollution clearances"),
     [field("cte_count", "Consent to Establish (CTE) count"), field("cto_count", "Consent to Operate (CTO) count")]),
    ("MSME_T", "ARM_ARTISAN_FINANCIAL", "Artisan Financial Benefit Scheme", "STATE",
     ("Artisan Financial Benefit",),
     [field("case_count", "Cases"), money("amount", "Amount")]),
    ("MSME_T", "ARM_ARTISAN_DEATH", "Artisan Death Benefit Scheme", "STATE",
     ("Artisan Death Benefit",),
     [field("case_count", "Cases"), money("amount", "Amount")]),
    ("MSME_T", "ARM_HANDICRAFTS_FAIR", "Handicrafts Fair Reporting", "STATE",
     ("Handicrafts Fair", "Handicrafts Fairs"),
     [field("fairs_count", "Fairs held"), field("participants", "Participants")]),
    ("ARM_UDMA", "ARM_PMA_Y_U_2", "Urban PMAY 2.0", "CENTRAL",
     ("PMAY-U 2.0", "Pradhan Mantri Awas Yojana - Urban 2.0"),
     [field("dpr_approved_beneficiaries", "Approved beneficiaries as per DPR"),
      field("grounded_houses", "Houses where construction has started (grounding)")]),
    ("ARM_SKILL", "ARM_KARMAYOGI_PB", "Karmayogi Paschim Banga", "STATE", (),
     [field("active_training_partners", "Active training partners in the district")]),
    ("ARM_SKILL", "ARM_DDUGKY_2", "DDU-GKY 2.0", "CENTRAL", ("DDUGKY 2.0",),
     [field("pias_issued_work_orders", "Project implementing agencies issued work orders"),
      notes("training_centre_preparation", "Training centre preparation status")]),
)


def area_counts(columns):
    return [
        field(f"{area_key}_{key}", f"{area_label}: {label}")
        for area_key, area_label in (("dhhd", "DHHD"), ("s24", "South 24 Parganas"))
        for key, label in columns
    ]


def solar_rows():
    fields = []
    for i in range(1, 41):
        prefix = f"subdivision_{i}"
        label = f"Subdivision {i}"
        fields.extend([
            notes(f"{prefix}_name", f"{label}: Name"),
            field(f"{prefix}_target", f"{label}: Target"),
            field(f"{prefix}_applications_in_portal", f"{label}: Applications in portal"),
            field(f"{prefix}_installations", f"{label}: Installations"),
            field(f"{prefix}_subsidies_disbursed_count", f"{label}: Subsidies disbursed (count)"),
        ])
    return fields


def irrigation_rows():
    # Reports are filed per assigned irrigation unit. These slots cover the largest
    # division table in the PDF as well as individual proposal rows.
    assets = [
        item for i in range(1, 65) for item in (
            notes(f"asset_{i}_river_or_asset", f"Asset {i}: River or asset"),
            notes(f"asset_{i}_embankment_or_sluice_details", f"Asset {i}: Embankment or sluice details"),
            field(f"asset_{i}_bank_length", f"Asset {i}: Bank length", "DECIMAL", "",
                  "Use the adjoining bank length unit field."),
            notes(f"asset_{i}_bank_length_unit", f"Asset {i}: Bank length unit"),
        )
    ]
    proposals = [
        item for i in range(1, 31) for item in (
            notes(f"proposal_{i}_proposal_or_location", f"Proposal {i}: Proposal or location"),
            notes(f"proposal_{i}_status_or_next_step", f"Proposal {i}: Status or next step"),
            money(f"proposal_{i}_estimated_cost", f"Proposal {i}: Estimated cost", "Enter the amount in rupees."),
        )
    ]
    return assets + proposals


def road_breakdown():
    fields = []
    for phase, title, agencies in (
        ("roadworks", "Pathashree and Rastashree", ("Block", "SRDA", "Zilla Parishad")),
        ("repairs", "Roads to be repaired", ("SRDA", "Zilla Parishad")),
    ):
        for agency in agencies:
            key = f"{phase}_{agency.lower().replace(' ', '_')}"
            label = f"{title}, {agency}"
            fields.extend([
                field(f"{key}_taken_up", f"{label}: Roads taken up"),
                field(f"{key}_completed", f"{label}: Roads completed"),
                field(f"{key}_length", f"{label}: Road length", "DECIMAL", "km"),
                money(f"{key}_amount", f"{label}: Amount involved",
                      "Enter rupees. Confirm the reported unit before transcribing amounts from the PDF."),
            ])
    return fields


DRAFT_ADDITIONS = {
    "ARM_ANNAPURNA": [field("payments_disbursed_count", "Total payments disbursed by department (count)")],
    "ARM_TB_MUKT": area_counts([
        ("presumptive_target", "Presumptive target"), ("xray_tests", "X-ray tests"),
        ("naat_tests", "NAAT tests"), ("microscopy_tests", "Microscopy tests"),
        ("notifications", "Notifications"),
    ]),
    "ARM_NIKSHAY": area_counts([("nikshay_mitras", "Nikshay Mitras"), ("patients_covered", "Patients covered")]),
    "ARM_SURYA": solar_rows(),
    "ARM_STT": [
        field("stt_target", "STT target"), field("stt_achievement", "STT achievement"),
        field("rpl_target", "RPL target"), field("rpl_achievement", "RPL achievement"),
        field("kaushal_mahotsav_conducted", "Kaushal Mahotsav conducted", "BOOLEAN", ""),
    ],
    "ARM_EJAGRITI": [
        field("review_application_filed", "Review application: Filed"),
        field("review_application_disposed", "Review application: Disposed"),
        field("review_application_disposal_rate", "Review application: Disposal rate", "DECIMAL", "%"),
    ],
    "ARM_TOURISM": [
        item for i in range(1, 6) for item in (
            notes(f"proposal_{i}_proposal_and_location", f"Proposal {i}: Proposal and location"),
            money(f"proposal_{i}_amount", f"Proposal {i}: Amount"),
            notes(f"proposal_{i}_status", f"Proposal {i}: Status"),
        )
    ],
    "ARM_ASSET_INDEX": irrigation_rows(),
    "ARM_ROADS": road_breakdown(),
}

# Replace only exact legacy definitions on the editable draft. If a field has
# been edited by an administrator, keep it for manual review.
OBSOLETE = {
    "ARM_ANNAPURNA": [
        ("total_payments_disbursed_by_department_state_whether_count_or_amount",
         "Total payments disbursed by department (state whether count or amount)", "TEXT", ""),
    ],
    "ARM_SURYA": [
        (f"subdivision_{i}_subsidy_disbursed", f"Subdivision {i}: Subsidy disbursed", "DECIMAL", "INR")
        for i in range(1, 4)
    ],
}
