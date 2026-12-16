"""Test-only transport adapter retaining the existing business-rule tests."""

import re
from urllib.parse import parse_qsl, urlencode

from rest_framework.test import APIClient

from .public_ids import RELATION_RESOURCES, decrypt_id, encrypt_id, record_resource


def encode_request(value):
    if isinstance(value, list):
        return [encode_request(item) for item in value]
    if not isinstance(value, dict):
        return value
    return {
        key: encrypt_id(item, RELATION_RESOURCES[key])
        if key in RELATION_RESOURCES and type(item) is int else encode_request(item)
        for key, item in value.items()
    }


def decode_response(value):
    if isinstance(value, list):
        return [decode_response(item) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        resource = record_resource(value) if key == "id" else RELATION_RESOURCES.get(key)
        if resource and isinstance(item, str) and item.startswith("eid_"):
            result[key] = decrypt_id(item, resource)
        elif key == "unit_ids":
            result[key] = [decrypt_id(pk, "unit") for pk in item]
        else:
            result[key] = decode_response(item)
    return result


class EncryptedAPIClient(APIClient):
    def generic(self, method, path, data="", content_type="application/octet-stream", secure=False, **extra):
        if "QUERY_STRING" in extra:
            extra["QUERY_STRING"] = urlencode([
                (key, encrypt_id(int(value), RELATION_RESOURCES[key])
                 if key in RELATION_RESOURCES and value.isdecimal() else value)
                for key, value in parse_qsl(extra["QUERY_STRING"], keep_blank_values=True)
            ])
        for segment, resource in [("schemes", "scheme"), ("projects", "project"), ("entries", "entry"), ("form-versions", "form_version"), ("reporting-periods", "period")]:
            path = re.sub(rf"(/{segment}/)([0-9]+)(/)", lambda match: match[1] + encrypt_id(int(match[2]), resource) + match[3], path)
        for key, resource in RELATION_RESOURCES.items():
            path = re.sub(rf"([?&]{key}=)([0-9]+)(?=&|$)", lambda match: match[1] + encrypt_id(int(match[2]), resource), path)
        if content_type == "application/json" and isinstance(data, (str, bytes)) and data:
            import json
            try:
                parsed = json.loads(data)
            except ValueError:
                pass
            else:
                data = json.dumps(encode_request(parsed))
        return super().generic(method, path, data=data, content_type=content_type, secure=secure, **extra)
