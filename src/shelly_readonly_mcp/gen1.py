"""Read-only client for legacy Shelly Gen1 HTTP devices."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

from .models import ShellyDevice, ShellyGeneration, ShellySnapshot
from .policy import ReadOnlyPolicy


class Gen1Transport(Protocol):
    """Minimal transport boundary implemented by HTTP code in a later step."""

    async def get_json(
        self,
        device: ShellyDevice,
        path: str,
        timeout_seconds: float,
    ) -> Mapping[str, Any]: ...


class ShellyGen1ProtocolError(RuntimeError):
    """Raised when a Gen1 device returns an invalid response."""


class ShellyGen1Client:
    """Typed facade over the three approved legacy read endpoints."""

    def __init__(
        self,
        device: ShellyDevice,
        transport: Gen1Transport,
        *,
        policy: ReadOnlyPolicy | None = None,
        timeout_seconds: float = 5.0,
    ) -> None:
        if device.generation is not ShellyGeneration.GEN1:
            raise ValueError("ShellyGen1Client requires a gen1 device")
        if timeout_seconds <= 0 or timeout_seconds > 30:
            raise ValueError("timeout_seconds must be greater than 0 and at most 30")
        self.device = device
        self._transport = transport
        self._policy = policy or ReadOnlyPolicy()
        self._timeout_seconds = timeout_seconds

    async def _get(self, path: str) -> dict[str, Any]:
        approved_path = self._policy.require_gen1_request("GET", path)
        response = await self._transport.get_json(
            self.device,
            approved_path,
            self._timeout_seconds,
        )
        if not isinstance(response, Mapping):
            raise ShellyGen1ProtocolError(
                f"Shelly Gen1 endpoint {approved_path!r} returned a non-object response"
            )
        return dict(response)

    async def get_device_info(self) -> dict[str, Any]:
        return await self._get("/shelly")

    async def get_status(self) -> dict[str, Any]:
        return await self._get("/status")

    async def get_settings(self) -> dict[str, Any]:
        return await self._get("/settings")

    async def collect_snapshot(self) -> ShellySnapshot:
        """Collect the complete approved Gen1 read surface."""
        return ShellySnapshot(
            device=self.device,
            info=await self.get_device_info(),
            status=await self.get_status(),
            config=await self.get_settings(),
        )

