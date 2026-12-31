"""Scheme configuration for block- and municipality-level reporting."""

AYUSHMAN_BHARAT = "SCH_AYUSHMAN_BHARAT_A1B5A0F8DA"
AREA_SCHEME_CODES = {
    "ARM_ANNAPURNA", AYUSHMAN_BHARAT, "ARM_PMAY", "ARM_SURYA", "ARM_BHARASA",
    "SCH_HOUSEHOLD_AND_WORKER_COVERAGE_582C0F3978",
    "SCH_PERSONDAYS_GENERATION_0A4C3A9389",
    "SCH_EXPENDITURE_E7D78E39E8",
}


def excluded_area_fields(scheme_code):
    # Existing district reports retain the old multi-area digitization table.
    return {"arm_area_digitization"} if scheme_code == AYUSHMAN_BHARAT else set()
