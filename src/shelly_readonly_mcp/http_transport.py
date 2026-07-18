"""Small, deliberately constrained HTTP transport for local Shelly devices."""

from __future__ import annotations

import asyncio
import http.client
import ipaddress
import json
from collections.abc import Callable, Mapping
from typing import Any

from .models import ShellyDevice


class ShellyTransportError(RuntimeError):
    """Raised when a device cannot safely return a valid JSON response."""


class LocalShellyHttpTransport:
    """HTTP-only transport pinned to private IP addresses and fixed paths."""

    def __init__(
        self,
        *,
        max_response_bytes: int = 1_048_576,
        connection_factory: Callable[..., http.client.HTTPConnection] = http.client.HTTPConnection,
    ) -> None:
        if max_response_bytes <= 0 or max_response_bytes > 4_194_304:
            raise ValueError("max_response_bytes must be between 1 and 4194304")
        self._max_response_bytes = max_response_bytes
        self._connection_factory = connection_factory

    async def post_json(
        self,
        device: ShellyDevice,
        path: str,
        payload: Mapping[str, Any],
        timeout_seconds: float,
    ) -> Mapping[str, Any]:
        if path != "/rpc":
            raise ShellyTransportError("Only the fixed /rpc endpoint is allowed")
        address = _require_private_ip(device.host)
        return await asyncio.to_thread(
            self._post_json_sync,
            str(address),
            path,
            payload,
            timeout_seconds,
        )

    async def get_json(
        self, device: ShellyDevice, path: str, timeout_seconds: float
    ) -> Mapping[str, Any]:
        if path not in {"/shelly", "/status", "/settings"}:
            raise ShellyTransportError("Only fixed Gen1 read endpoints are allowed")
        address = _require_private_ip(device.host)
        return await asyncio.to_thread(
            self._get_json_sync, str(address), path, timeout_seconds
        )

    def _get_json_sync(self, host: str, path: str, timeout_seconds: float) -> Mapping[str, Any]:
        connection = self._connection_factory(host, 80, timeout=timeout_seconds)
        try:
            connection.request("GET", path, headers={"Accept": "application/json"})
            response = connection.getresponse()
            raw = self._read_response(response)
        except (OSError, http.client.HTTPException) as exc:
            raise ShellyTransportError(f"Unable to contact Shelly at {host}") from exc
        finally:
            connection.close()
        return self._decode(raw)

    def _post_json_sync(
        self,
        host: str,
        path: str,
        payload: Mapping[str, Any],
        timeout_seconds: float,
    ) -> Mapping[str, Any]:
        body = json.dumps(dict(payload), separators=(",", ":")).encode("utf-8")
        connection = self._connection_factory(host, 80, timeout=timeout_seconds)
        try:
            connection.request(
                "POST",
                path,
                body=body,
                headers={"Content-Type": "application/json", "Accept": "application/json"},
            )
            response = connection.getresponse()
            raw = self._read_response(response)
        except (OSError, http.client.HTTPException) as exc:
            raise ShellyTransportError(f"Unable to contact Shelly at {host}") from exc
        finally:
            connection.close()
        return self._decode(raw)

    def _read_response(self, response: http.client.HTTPResponse) -> bytes:
        if response.status != 200:
            raise ShellyTransportError(f"Shelly returned HTTP {response.status}")
        declared_length = response.getheader("Content-Length")
        if declared_length is not None:
            try:
                if int(declared_length) > self._max_response_bytes:
                    raise ShellyTransportError("Shelly response is too large")
            except ValueError as exc:
                raise ShellyTransportError("Invalid Content-Length header") from exc
        raw = response.read(self._max_response_bytes + 1)
        if len(raw) > self._max_response_bytes:
            raise ShellyTransportError("Shelly response is too large")
        return raw

    @staticmethod
    def _decode(raw: bytes) -> Mapping[str, Any]:
        try:
            decoded = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ShellyTransportError("Shelly returned invalid JSON") from exc
        if not isinstance(decoded, Mapping):
            raise ShellyTransportError("Shelly returned a non-object JSON response")
        return decoded


def _require_private_ip(host: str) -> ipaddress.IPv4Address:
    try:
        address = ipaddress.ip_address(host)
    except ValueError as exc:
        raise ShellyTransportError("Device host must be a literal private IPv4 address") from exc
    if not isinstance(address, ipaddress.IPv4Address) or not address.is_private:
        raise ShellyTransportError("Device host must be a private IPv4 address")
    return address
