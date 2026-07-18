"""Recursive removal of secrets from data returned by Shelly devices."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import urlsplit, urlunsplit

REDACTED = "***REDACTED***"

_SENSITIVE_KEY_PARTS = (
    "password",
    "passwd",
    "passphrase",
    "auth_key",
    "api_key",
    "access_token",
    "refresh_token",
    "private_key",
    "client_secret",
    "mqtt_pass",
    "wifi_pass",
)

_EXACT_SENSITIVE_KEYS = frozenset({"token", "secret", "pwd", "pass"})


def _normalize_key(key: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(key).strip().lower()).strip("_")


def is_sensitive_key(key: object) -> bool:
    normalized = _normalize_key(key)
    compact = normalized.replace("_", "")
    return normalized in _EXACT_SENSITIVE_KEYS or any(
        part in normalized or part.replace("_", "") in compact
        for part in _SENSITIVE_KEY_PARTS
    )


def _redact_url_credentials(value: str) -> str:
    """Remove user-info from absolute URLs while preserving useful routing data."""
    try:
        parsed = urlsplit(value)
    except ValueError:
        return value
    if parsed.scheme not in {"http", "https", "ws", "wss", "mqtt", "mqtts"}:
        return value
    if parsed.username is None and parsed.password is None:
        return value

    hostname = parsed.hostname or ""
    if ":" in hostname and not hostname.startswith("["):
        hostname = f"[{hostname}]"
    port = f":{parsed.port}" if parsed.port is not None else ""
    safe_netloc = f"{REDACTED}@{hostname}{port}"
    return urlunsplit(
        (parsed.scheme, safe_netloc, parsed.path, parsed.query, parsed.fragment)
    )


def redact_sensitive(value: Any) -> Any:
    """Return a recursively redacted copy without modifying the input value."""
    if isinstance(value, Mapping):
        return {
            key: REDACTED if is_sensitive_key(key) else redact_sensitive(item)
            for key, item in value.items()
        }
    if isinstance(value, str):
        return _redact_url_credentials(value)
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        redacted = [redact_sensitive(item) for item in value]
        return tuple(redacted) if isinstance(value, tuple) else redacted
    return value
