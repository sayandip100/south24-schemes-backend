"""Validate and display repeatable cells using versioned form field definitions."""

from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import ValidationError

from .money import monetary_values

SCALAR_TYPES = {"TEXT", "INTEGER", "DECIMAL", "SELECT"}


def row_columns(rules, model):
    return {column["key"]: model(**column) for column in rules["columns"]}


def validate_row_schema(rules, validate_configuration, model):
    columns = rules.get("columns")
    identity = rules.get("identity")
    limit = rules.get("max_rows", 100)
    if not isinstance(columns, list) or not 1 <= len(columns) <= 20 or not isinstance(identity, list):
        raise ValueError
    if type(limit) is not int or not 1 <= limit <= 250 or (not identity and limit != 1):
        raise ValueError
    fields = row_columns(rules, model)
    if len(fields) != len(columns) or len(set(identity)) != len(identity):
        raise ValueError
    for field in fields.values():
        if field.data_type not in SCALAR_TYPES or type(field.required) is not bool:
            raise ValueError
        try:
            field.clean_fields(exclude=["version"])
        except DjangoValidationError as exc:
            raise ValueError from exc
        validate_configuration(field)
    for key in identity:
        if key not in fields or not fields[key].required or fields[key].data_type not in {"TEXT", "SELECT"}:
            raise ValueError
    rank = rules.get("rank_by")
    if rank and (rank not in fields or fields[rank].data_type not in {"INTEGER", "DECIMAL"}):
        raise ValueError


def validate_rows(field, value, columns, typed_value):
    if not isinstance(value, list) or not 1 <= len(value) <= field.validation_rules.get("max_rows", 100):
        raise ValidationError("Provide at least one row and stay within the table row limit.")
    cleaned, seen = [], set()
    for number, row in enumerate(value, 1):
        if not isinstance(row, dict) or row.keys() - columns.keys():
            raise ValidationError(f"Row {number} has an unknown column.")
        result = {}
        for key, column in columns.items():
            cell = row.get(key)
            if cell is None or (isinstance(cell, str) and not cell.strip()):
                if column.required:
                    raise ValidationError(f"Row {number}: {column.label} is required.")
                continue
            try:
                cell = next(iter(typed_value(column, cell).values()))
            except ValidationError as exc:
                raise ValidationError(f"Row {number}: {column.label}. {exc.detail[0]}") from exc
            result[key] = str(cell) if isinstance(cell, Decimal) else cell
        identity = tuple(str(result[key]).strip().casefold() for key in field.validation_rules["identity"])
        if identity in seen:
            raise ValidationError(f"Row {number} repeats an existing row.")
        seen.add(identity)
        if not result:
            raise ValidationError(f"Row {number} has no values.")
        cleaned.append(result)
    return cleaned


def cell_label(column, value):
    if column["data_type"] == "SELECT":
        return next((item["label"] for item in column["options"] if item["value"] == value), value)
    return value


def export_cells(section, rules, rows):
    columns = {column["key"]: column for column in rules["columns"]}
    identity = rules["identity"]
    for number, row in enumerate(rows, 1):
        tag = " / ".join(str(cell_label(columns[key], row[key])) for key in identity)
        if not tag and len(rows) > 1:
            tag = str(number)
        for key, column in columns.items():
            if key in identity:
                continue
            value = row.get(key)
            if value is not None:
                money = monetary_values(column, value)
                if money["value_crore"] is not None:
                    value = f'{money["value_crore"]} crore ({money["value_rupees"]} INR)'
                elif column["data_type"] == "DECIMAL":
                    value = Decimal(value)
                else:
                    value = cell_label(column, value)
            yield " / ".join(part for part in (section, tag, column["label"]) if part), value


def format_rows(field, rows):
    return "\n".join(
        f"{label}: {value}" for label, value in export_cells("", field.validation_rules, rows)
        if value is not None
    )
