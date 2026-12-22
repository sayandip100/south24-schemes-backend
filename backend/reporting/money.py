"""Exact INR display conversions; stored answers and historical units stay intact."""
from decimal import Decimal, InvalidOperation, localcontext
import re


def monetary_metadata(field):
    get = field.get if isinstance(field, dict) else lambda key, default="": getattr(field, key, default)
    if get("data_type") not in {"INTEGER", "DECIMAL"}:
        return {"is_monetary": False}
    unit = str(get("unit", "")).strip().lower()
    normalized = re.sub(r"[^a-z₹]", "", unit)
    scales = {
        "inr": 0, "rs": 0, "rupee": 0, "rupees": 0, "₹": 0,
        "crore": 7, "crores": 7, "inrcrore": 7, "inrcrores": 7,
        "rscrore": 7, "rscrores": 7, "₹crore": 7, "₹crores": 7,
        "lakh": 5, "lakhs": 5, "inrlakh": 5, "inrlakhs": 5,
        "rslakh": 5, "rslakhs": 5, "₹lakh": 5, "₹lakhs": 5,
    }
    text = f"{get('key')} {get('label')}".lower().replace("_", " ")
    if normalized in scales:
        scale = scales[normalized]
    elif not unit and not re.search(r"%|\bpercent(?:age)?\b", text) and re.search(
        r"\b(?:amount|expenditure|cost|budget|allocation|funds?|payment|charges)\b", text
    ):
        scale = 0
    else:
        return {"is_monetary": False}
    return {"is_monetary": True, "input_unit": "INR", "display_unit": "INR crore", "rupee_scale": scale}


def fixed_decimal(value):
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text


def monetary_values(field, value):
    metadata = monetary_metadata(field)
    result = {**metadata, "value_rupees": None, "value_crore": None}
    if not metadata["is_monetary"] or value is None:
        return result
    with localcontext() as context:
        context.prec = 60
        try:
            number = Decimal(str(value))
            if not number.is_finite():
                raise InvalidOperation
            rupees = number * (Decimal(10) ** metadata["rupee_scale"])
            result["value_rupees"] = fixed_decimal(rupees)
            result["value_crore"] = fixed_decimal(rupees / Decimal("10000000"))
        except (InvalidOperation, ValueError, TypeError):
            return result
    return result
