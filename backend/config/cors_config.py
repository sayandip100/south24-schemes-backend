"""Explicit frontend-origin configuration for credentialed browser API requests."""
import os
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured


def origin_list(name, defaults=()):
    value = os.getenv(name)
    candidates = list(defaults) if value is None else value.split(",")
    origins = []
    for candidate in candidates:
        origin = candidate.strip().rstrip("/")
        if not origin:
            continue
        try:
            parsed = urlsplit(origin)
            valid = (
                parsed.scheme in {"http", "https"} and parsed.hostname
                and not parsed.username and not parsed.password
                and not parsed.path and not parsed.query and not parsed.fragment
                and "*" not in origin and not any(character.isspace() for character in origin)
            )
            parsed.port  # Validate port syntax and range.
        except ValueError:
            valid = False
        if not valid:
            raise ImproperlyConfigured(f"{name} must contain comma-separated http(s) origins with optional ports and no paths or wildcards.")
        if origin not in origins:
            origins.append(origin)
    return origins
