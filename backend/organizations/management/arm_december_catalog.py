"""Reporting definitions transcribed from the December ARM district format."""

DEPARTMENTS = {
    "DISTRICT": ("District Administration (ARM)", ("District Administration",)),
    "AGRI": ("Agriculture", ()),
    "HEALTH": ("Health and Family Welfare", ()),
    "BCW": ("Backward Class Welfare", ("Backward Classes & Tribal Department",)),
    "PHE": ("PHE", ("Public Health Engineering",)),
    "IW": ("I&W", ("Irrigation & Waterways",)),
    "EDU": ("School Education", ("Education Department", "School Education Department", "Education")),
    "POWER": ("Power Department", ("Power",)),
    "WCD": ("Women and Child Development and Social Welfare", ("Women & Child Development", "WCD & SW", "ICDS")),
    "PRD": ("Panchayats and Rural Development", ("Panchayats & Rural Development", "Panchayat and Rural Development")),
    "CONSUMER": ("Consumer Affairs", ("Consumer Affairs Department",)),
    "FOREST": ("Forest Department", ("Forest",)),
    "ICA": ("Information and Cultural Affairs", ("Information & Cultural Affairs",)),
    "LAND": ("Land and Land Reforms & Refugee Relief and Rehabilitation", ("Land and Land Reforms",)),
    "LABOUR": ("Labour Commissionerate", ("Labour Department",)),
    "POLICE": ("Police", ("Police Department",)),
    "SKILL": ("Skill Development", ("Skill Development (STT)", "Technical Education, Training and Skill Development")),
    "TRANSPORT": ("Transport Department", ("Transport",)),
    "TOURISM": ("Tourism Department", ("Tourism",)),
    "UDMA": ("Urban Development and Municipal Affairs", ("Urban Development & Municipal Affairs", "UDMA")),
    "YOUTH": ("Youth Services and Sports", ("Youth Dept.", "Youth Department")),
    "ZP": ("Zilla Parishad", ("South 24 Parganas Zilla Parishad",)),
}


def counts(*labels):
    return [(label, "INTEGER", "count") for label in labels]


def notes(*labels):
    return [(label, "TEXT", "") for label in labels]


def decimals(unit, *labels):
    return [(label, "DECIMAL", unit) for label in labels]


def money(*labels):
    return decimals("INR", *labels)


def pct(*labels):
    return decimals("%", *labels)


def rows(prefixes, columns):
    """Use the template's fixed rows in the existing single-record form."""
    return [(f"{prefix}: {label}", kind, unit) for prefix in prefixes for label, kind, unit in columns]


progress = counts("Target", "Completed", "Pending") + pct("Completion percentage")
benefits = counts("Registrations", "Benefits disbursed") + money("Amount disbursed")
pension = counts("Registrations", "Pensioners") + money("Amount paid")
road = counts("Roads taken up", "Roads completed") + decimals("km", "Road length") + money("Amount involved (ARM export unit: lakh)")

# Section, department, code, display name, category, fields, aliases.
# Departmental headings here are reporting topics stored using the existing scheme model.
REPORTS = [
    (1, "DISTRICT", "ARM_DISTRICT_PROFILE", "District Demographic and Socio-Economic Profile", "STATE",
     decimals("sq km", "District area") + counts("Population (2011 Census)", "Gender ratio (females per thousand males)", "Subdivisions", "Municipalities", "Blocks", "Total mouzas", "Populated mouzas", "Non-populated mouzas", "Blocks with international boundaries") +
     pct("Literacy rate") + notes("Main rivers") + decimals("km", "International border length", "Interstate border length"), ()),
    (2, "EDU", "ARM_EDU_INFRA", "Education Infrastructure", "STATE",
     counts("Primary schools", "Junior high schools", "SSK", "MSK", "Madrasah", "Junior or high madrasah", "High schools", "Higher secondary schools", "Universities", "Degree colleges", "B.Ed. colleges", "D.Ed. colleges", "Law colleges", "Polytechnics or ITIs"), ()),
    (3, "HEALTH", "ARM_HEALTH_INFRA", "Health Infrastructure", "STATE",
     counts("Super specialty hospitals", "District hospitals", "Subdivisional hospitals", "Rural hospitals", "BPHCs", "PHCs", "Health sub centres", "Homeopathy dispensaries", "State Ayurvedic dispensaries", "State Unani dispensaries") + notes("Facility details"), ()),
    (4, "WCD", "ARM_ANNAPURNA", "Annapurna Yojana", "STATE",
     counts("Applications received", "Approved", "Under process", "Rejected", "Verification pending", "Successfully credited payments", "Unsuccessful payment transactions") + notes("Total payments disbursed by department (state whether count or amount)"), ("Annapurna Scheme",)),
    (5, "HEALTH", "ARM_TB_MUKT", "TB Mukt Bharat Abhiyan", "CENTRAL",
     counts("Presumptive target", "X-ray tests", "NAAT tests", "Microscopy tests", "Notifications"), ()),
    (5, "HEALTH", "ARM_NIKSHAY", "Nikshay Mitra", "CENTRAL",
     counts("Nikshay Mitras", "Patients covered"), ("Nishchay Mitra",)),
    (6, "POWER", "ARM_SURYA", "PM Surya Ghar", "CENTRAL",
     rows(("Subdivision 1", "Subdivision 2", "Subdivision 3"), notes("Name") + counts("Target", "Applications in portal", "Installations") + money("Subsidy disbursed")), ("PM Surya Ghar Muft Bijli Yojana",)),
    (6, "POWER", "ARM_SMART_METERS", "Smart Meter Status", "STATE",
     counts("Meters installed", "Government meters converted to prepaid in August 2026", "Meters proposed or undergoing prepaid conversion"), ()),
    (7, "PRD", "ARM_PMAY", "Pradhan Mantri Awas Yojana (PMAY)", "CENTRAL",
     rows([f"Block {i}" for i in range(1, 9)], notes("Name") + counts("Survey target", "Surveys completed")) + counts("Total survey target", "Total surveys completed") + notes("Additional blocks, if applicable"), ("PMAY", "PMAY-G", "Pradhan Mantri Awas Yojana Gramin")),
    (7, "PRD", "ARM_PBAY", "PBAY Construction Progress", "STATE",
     rows(("First instalment", "Second instalment"), progress), ("PBAY",)),
    (9, "WCD", "ARM_KANYA", "Kanya Ratna Scheme", "STATE",
     rows(("K1", "K2"), counts("Target", "Sanctioned", "Beneficiaries paid", "Pending")), ("Kanya Ratna", "Kanyashree Prakalpa", "Kanyashree")),
    (9, "WCD", "ARM_ICDS", "Integrated Child Development Services (ICDS)", "CENTRAL",
     counts("Sanctioned and operational Anganwadi centres", "Dedicated buildings", "Centres in open space", "LPG connections", "Running drinking water", "Enclosed toilets", "Functional kitchens", "Electricity connections", "Mapped children", "Moderate acute malnutrition", "Severe acute malnutrition", "Severely underweight"), ("ICDS",)),
    (9, "WCD", "ARM_TEEN_CASES", "Teenage Marriage and Pregnancy", "STATE",
     counts("Teenage marriage cases identified since 09/05/2026", "Teenage pregnancy cases identified since 09/05/2026") + notes("Teenage marriage remedial actions (maximum 200 words)", "Teenage pregnancy remedial actions (maximum 200 words)"), ()),
    (10, "PHE", "ARM_JJM", "Jal Jeevan Mission 2.0", "CENTRAL",
     counts("Commissioned schemes", "Ongoing schemes") + notes("Commissioned distribution breakdown", "Ongoing distribution breakdown") +
     rows(("Schools", "Anganwadis", "Mouzas", "Population"), counts("Target", "Covered")) +
     counts("Planned FHTCs", "FHTCs provided to date", "Har Ghar Jal certified villages", "ASHA FTK completed"), ("Jal Jeevan Mission", "JJM")),
    (11, "AGRI", "ARM_PADDY", "Paddy Procurement", "STATE",
     decimals("", "Procurement target", "Procurement achievement") + notes("Procurement quantity unit") + counts("Farmers from whom paddy was purchased") + money("Total purchase amount"), ()),
    (11, "AGRI", "ARM_PMKISAN", "PM-KISAN", "CENTRAL",
     counts("Beneficiaries enrolled", "Beneficiaries for whom funds were released") + money("Total amount disbursed"), ("PM Kisan Samman Nidhi", "Pradhan Mantri Kisan Samman Nidhi")),
    (12, "DISTRICT", "ARM_APAS", "Apnar Sarkar Apnar Pase", "STATE",
     counts("Grievances received from CMO", "Grievances received from other HODs", "Total grievances received", "ATRs sent to CMO", "ATRs sent to other HODs", "Total ATRs sent") +
     pct("Total disposal percentage") + notes("Additional grievance reporting breakdown"), ("APAS",)),
    (13, "BCW", "ARM_SARATHI", "SARATHI Scheme", "STATE",
     counts("Coverage target", "Achievement") + notes("Assets or coverage details", "Remarks or next action"), ("SARATHI",)),
    (13, "BCW", "ARM_DAJ", "Tribal Development DAJ GUA Scheme", "CENTRAL",
     counts("Applicable villages", "Adi Seva Kendras registered") + notes("Remarks or achievements"), ("DAJ GUA", "Dharti Aaba Janjatiya Gram Utkarsh Abhiyan")),
    (13, "BCW", "ARM_CERTIFICATES", "SC ST OBC Certificates and Hostels", "STATE",
     rows(("SC", "ST", "OBC"), counts("Certificates issued since 09/05/2026", "Fake certificates identified since 09/05/2026", "Fake certificates cancelled since 09/05/2026") + notes("Legal steps taken")) +
     counts("School attached hostels", "Students in school attached hostels", "Ashram hostels", "Students in ashram hostels"), ()),
    (15, "CONSUMER", "ARM_EJAGRITI", "Consumer Disputes e-Jagriti", "CENTRAL",
     rows(("Consumer complaint", "First appeal", "Execution application", "Interlocutory application", "Miscellaneous application", "Total"), counts("Filed", "Disposed") + pct("Disposal rate")), ("e-Jagriti",)),
    (18, "EDU", "ARM_PMSHRI", "PM SHRI", "CENTRAL",
     counts("Benchmark schools", "Schools passed", "Schools forwarded"), ("PMSHRI", "PM Schools for Rising India")),
    (18, "EDU", "ARM_DIKSHA", "DIKSHA NISHTHA Courses", "CENTRAL",
     counts("Teachers", "Teachers who completed the 50 hour course"), ("DIKSHA", "NISHTHA")),
    (18, "EDU", "ARM_VIDYANJALI", "Vidyanjali", "CENTRAL",
     counts("Schools onboarded", "Volunteers", "Students impacted", "Students impacted by assets or materials"), ()),
    (18, "EDU", "ARM_SWH", "Swachh Evam Harit Vidyalaya Rating 2026", "CENTRAL",
     counts("Schools registered", "Schools completed", "Schools rated at least three stars to be evaluated", "Schools evaluated"), ()),
    (18, "EDU", "ARM_POSHAN", "PM POSHAN", "CENTRAL",
     counts("Schools", "Students") + notes("FTO generation status in SNA Sparsh"), ("PM POSHAN Scheme",)),
    (19, "FOREST", "ARM_FOREST", "Forest Cover and Human Animal Conflict", "STATE",
     decimals("", "Forest cover in 2011", "Forest cover to date") + notes("Forest cover unit") +
     counts("Deaths identified", "Compensations disbursed") + money("Amount of compensation disbursed"), ()),
    (20, "ICA", "ARM_LOKPRASAR", "Lokprasar Prakalpa", "STATE",
     counts("Beneficiaries", "Applications pending") + money("Total amount disbursed"), ("Lok Prasar Prakalpa",)),
    (21, "IW", "ARM_ASSET_INDEX", "Irrigation Asset Index and Protection Works", "STATE",
     rows([f"Asset {i}" for i in range(1, 9)], notes("River or asset", "Embankment or sluice details") + decimals("", "Bank length") + notes("Bank length unit")) +
     rows([f"Proposal {i}" for i in range(1, 4)], notes("Proposal or location", "Status or next step")), ()),
    (22, "LAND", "ARM_LAND_REVENUE", "Land Revenue and Case Disposal", "STATE",
     money("Revenue collection last financial year", "Revenue collection this financial year") +
     rows(("Mutation", "Classification change"), counts("Pending from last financial year", "Received this financial year", "Total for disposal (opening pending plus received)", "Disposed this financial year", "Total pending (total for disposal minus disposed)")), ()),
    (23, "LABOUR", "ARM_BMSSY", "Bina Mulya Samajik Suraksha (BM-SSY)", "STATE", benefits, ("BM-SSY",)),
    (23, "LABOUR", "ARM_BOCW", "Construction Workers Welfare (B&OCW)", "STATE", pension, ("B&OCW",)),
    (23, "LABOUR", "ARM_MIGRANT", "West Bengal Migrant Workers Welfare", "STATE", benefits, ()),
    (23, "LABOUR", "ARM_TWSS", "Transport Workers Security Scheme", "STATE", pension, ()),
    (23, "LABOUR", "ARM_CHA", "Cha-Sundori Housing and Extension Schemes", "STATE",
     rows(("First instalment", "Second instalment"), money("Instalment amount", "Fund utilised") + counts("Beneficiaries") + notes("Remarks")) +
     counts("Housing sanctioned", "Housing completed", "Handed over to districts", "Allocated"), ("Cha-Sundori", "Cha-Sundori Housing Scheme")),
    (25, "PRD", "ARM_NRLM", "NRLM Aajeevika", "CENTRAL",
     rows(("Credit linkage", "Yearly SHG formation"), counts("Target", "Achievement") + pct("Achievement percentage")), ("NRLM", "DAY-NRLM", "Aajeevika")),
    (25, "PRD", "ARM_UNIFORMS", "School Uniform Production AY 2026", "STATE",
     counts("Primary schools", "High schools", "Total schools") +
     rows(("Students", "First set delivered", "Second set delivered"), counts("Boys", "Girls", "Total")) +
     pct("First set delivered percentage", "Second set delivered percentage"), ()),
    (26, "POLICE", "ARM_POLICE", "Police ARM Update", "STATE", notes("Issues and achievements"), ()),
    (28, "SKILL", "ARM_STT", "Skill Development STT", "STATE",
     rows(("Training infrastructure", "STT milestones", "Kaushal Mahotsav", "Institutional assets"), notes("Coverage or target", "Status or achievement")), ("Short Term Training",)),
    (29, "TRANSPORT", "ARM_TRANSPORT", "Transport and Road Accident Reporting", "STATE",
     money("Total district revenue collection", "Enforcement revenue", "Total compensation paid") +
     counts("Driving licences issued", "New vehicle registrations", "Road accident deaths since 01/04/2026") + notes("Road accident camp details"), ()),
    (30, "TOURISM", "ARM_TOURISM", "Proposed Tourism Infrastructure Projects", "STATE",
     rows(("Proposal 1", "Proposal 2", "Proposal 3"), notes("Proposal and location") + money("Amount") + notes("Status")), ()),
    (31, "UDMA", "ARM_UDMA", "Urban Development and Municipal Affairs ARM Update", "STATE", notes("Issues, progress and achievements"), ()),
    (32, "YOUTH", "ARM_STADIUM", "Mini Indoor Stadium", "STATE", notes("Status and details"), ()),
    (32, "YOUTH", "ARM_BHARASA", "Bharasa Scheme", "STATE",
     counts("Tentative beneficiaries identified through Yuvasathi", "Beneficiaries verified", "New applications received through APAS"), ("Bharasa",)),
    (33, "ZP", "ARM_ROADS", "Pathashree and Rastashree", "STATE",
     counts("Zilla Parishad members") + rows(("Pathashree and Rastashree", "Roads to be repaired"), road), ("PATHASHREE & RASTASHREE",)),
]
