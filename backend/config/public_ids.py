"""Stable, resource-bound authenticated encryption for public database IDs."""

import base64
from functools import lru_cache
import re

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESSIV
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

TOKEN_PATTERN = r"eid_[A-Za-z0-9_-]{23,80}"
RELATION_RESOURCES = {
    "source_version_id": "form_version", "active_form_version_id": "form_version", "draft_form_version_id": "form_version",
    "user_id": "user", "assignment_id": "assignment",
    "unit_id": "unit", "department_id": "department", "scheme_id": "scheme",
    "template_id": "template", "form_version_id": "form_version",
    "field_id": "field", "period_id": "period", "project_id": "project",
    "created_by": "user", "updated_by": "user",
}


@lru_cache(maxsize=4)
def cipher(encoded_key):
    try:
        key = base64.b64decode(encoded_key, altchars=b"-_", validate=True)
        if len(key) != 64:
            raise ValueError
        return AESSIV(key)
    except (ValueError, TypeError):
        raise ImproperlyConfigured("API_ID_ENCRYPTION_KEY must encode a 64-byte AES-SIV key.")


def associated_data(resource):
    return [f"south24-public-id-v1:{resource}".encode("ascii")]


def encrypt_id(value, resource):
    if type(value) is not int or not 0 < value < 2**63:
        raise ValueError("Expected a positive database ID.")
    encrypted = cipher(settings.API_ID_ENCRYPTION_KEY).encrypt(
        str(value).encode("ascii"), associated_data(resource)
    )
    return "eid_" + base64.urlsafe_b64encode(encrypted).decode("ascii").rstrip("=")


def decrypt_id(token, resource):
    if not isinstance(token, str) or re.fullmatch(TOKEN_PATTERN, token) is None:
        raise ValueError("Invalid encrypted identifier.")
    try:
        encoded = token[4:]
        encrypted = base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
        if base64.urlsafe_b64encode(encrypted).decode("ascii").rstrip("=") != encoded:
            raise ValueError
        plaintext = cipher(settings.API_ID_ENCRYPTION_KEY).decrypt(encrypted, associated_data(resource))
        if re.fullmatch(rb"[1-9][0-9]{0,18}", plaintext) is None:
            raise ValueError
        value = int(plaintext)
        if value >= 2**63:
            raise ValueError
        return value
    except (InvalidTag, ValueError, UnicodeError):
        raise ValueError("Invalid encrypted identifier.") from None


def record_resource(value):
    if "username" in value:
        return "user"
    if "data_type" in value and "key" in value:
        return "field"
    if "category" in value and "department_id" in value:
        return "scheme"
    if "start_date" in value and "end_date" in value:
        return "period"
    if "revision" in value and "form_version_id" in value:
        return "entry"
    if "reference_code" in value:
        return "project"
    return "record"


def encode_api_ids(value):
    """Normalize identifier fields only; metric values and counts remain numbers."""
    if isinstance(value, list):
        return [encode_api_ids(item) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        resource = record_resource(value) if key == "id" else RELATION_RESOURCES.get(key)
        if resource and type(item) is int:
            result[key] = encrypt_id(item, resource)
        elif key == "unit_ids" and isinstance(item, list):
            result[key] = [encrypt_id(pk, "unit") if type(pk) is int else pk for pk in item]
        elif key == "values" and isinstance(item, dict):
            # Dynamic-field validation errors are keyed by field ID.
            result[key] = {
                encrypt_id(int(field_id), "field")
                if str(field_id).isdecimal() and 0 < int(field_id) < 2**63 and not isinstance(errors, dict)
                else field_id: encode_api_ids(errors)
                for field_id, errors in item.items()
            }
        else:
            result[key] = encode_api_ids(item)
    return result
