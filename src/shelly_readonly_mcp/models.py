"""Normalized data structures shared by Gen1 and Gen2+ clients."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

from .redaction import redact_sensitive


class ShellyGeneration(StrEnum):
    GEN1 = "gen1"
    GEN2_PLUS = "gen2_plus"
    UNKNOWN = "unknown"


def normalize_mac(value: str | None) -> str | None:
    if value is None:
        return None
    compact = re.sub(r"[^0-9a-fA-F]", "", value)
    if len(compact) != 12:
        raise ValueError(f"Invalid MAC address: {value!r}")
    return ":".join(compact[index : index + 2] for index in range(0, 12, 2)).upper()


def validate_host(value: str) -> str:
    host = value.strip()
    if not host or "/" in host or "://" in host:
        raise ValueError("Host must be an IP address or plain hostname")
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        if len(host) > 253 or not re.fullmatch(r"[A-Za-z0-9.-]+", host):
            raise ValueError(f"Invalid hostname: {value!r}") from None
        return host.lower()


@dataclass(frozen=True, slots=True)
class ShellyDevice:
    device_id: str
    name: str
    host: str
    generation: ShellyGeneration = ShellyGeneration.UNKNOWN
    model: str | None = None
    mac: str | None = None

    def __post_init__(self) -> None:
        if not self.device_id.strip():
            raise ValueError("device_id is required")
        if not self.name.strip():
            raise ValueError("name is required")
        object.__setattr__(self, "device_id", self.device_id.strip())
        object.__setattr__(self, "name", self.name.strip())
        object.__setattr__(self, "host", validate_host(self.host))
        object.__setattr__(self, "mac", normalize_mac(self.mac))

    def as_dict(self) -> dict[str, Any]:
        return redact_sensitive(asdict(self))


@dataclass(slots=True)
class ShellySnapshot:
    device: ShellyDevice
    info: dict[str, Any] = field(default_factory=dict)
    status: dict[str, Any] = field(default_factory=dict)
    config: dict[str, Any] = field(default_factory=dict)
    schedules: list[dict[str, Any]] = field(default_factory=list)
    webhooks: list[dict[str, Any]] = field(default_factory=list)
    scripts: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return redact_sensitive(asdict(self))

