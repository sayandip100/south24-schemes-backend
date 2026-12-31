"""District reporting areas shared by form configuration and entry validation."""

BLOCKS = (
    "Baruipur", "Basanti", "Bhangar-I", "Bhangar-II", "Bishnupur-I", "Bishnupur-II",
    "Budge Budge-I", "Budge Budge-II", "Canning-I", "Canning-II", "Diamond Harbour-I",
    "Diamond Harbour-II", "Falta", "Gosaba", "Jaynagar-I", "Jaynagar-II", "Kakdwip",
    "Kulpi", "Kultali", "Magrahat-I", "Magrahat-II", "Mandirbazar", "Mathurapur-I",
    "Mathurapur-II", "Namkhana", "Patharpratima", "Sagar", "Sonarpur", "Thakurpukur Maheshtala",
)
MUNICIPALITIES = (
    "Baruipur", "Diamond Harbour", "Pujali", "Rajpur-Sonarpur",
    "Jaynagar-Majilpur", "Budge Budge", "Maheshtala",
)

AREA_GROUPS = {"Block": BLOCKS, "Municipality": MUNICIPALITIES}
AREA_CHOICES = tuple(f"{kind}: {name}" for kind, names in AREA_GROUPS.items() for name in names)
