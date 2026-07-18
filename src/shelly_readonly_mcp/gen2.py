"""Read-only client for Shelly Gen2, Gen3, and Gen4 RPC devices."""

from __future__ import annotations

from collections.abc import Mapping
from itertools import count
from typing import Any, Protocol

from .models import ShellyDevice, ShellyGeneration, ShellySnapshot
from .policy import ReadOnlyPolicy


class Gen2Transport(Protocol):
    """Minimal transport boundary implemented by HTTP code in a later step."""

    async def post_json(
        self,
        device: ShellyDevice,
        path: str,
        payload: Mapping[str, Any],
        timeout_seconds: float,
    ) -> Mapping[str, Any]: ...


class ShellyRpcError(RuntimeError):
    def __init__(self, method: str, code: int | None, message: str) -> None:
        super().__init__(f"{method} failed ({code}): {message}")
        self.method = method
        self.code = code
        self.message = message


class ShellyRpcProtocolError(RuntimeError):
    """Raised for malformed or mismatched JSON-RPC responses."""


class ShellyGen2Client:
    """Typed read-only facade over the small approved Shelly RPC surface."""

    def __init__(
        self,
        device: ShellyDevice,
        transport: Gen2Transport,
        *,
        policy: ReadOnlyPolicy | None = None,
        timeout_seconds: float = 5.0,
    ) -> None:
        if device.generation is not ShellyGeneration.GEN2_PLUS:
            raise ValueError("ShellyGen2Client requires a gen2_plus device")
        if timeout_seconds <= 0 or timeout_seconds > 30:
            raise ValueError("timeout_seconds must be greater than 0 and at most 30")
        self.device = device
        self._transport = transport
        self._policy = policy or ReadOnlyPolicy()
        self._timeout_seconds = timeout_seconds
        self._request_ids = count(1)

    async def _call(self, method: str) -> Any:
        approved_method = self._policy.require_gen2_rpc(method)
        request_id = next(self._request_ids)
        payload = {"id": request_id, "method": approved_method, "params": {}}
        response = await self._transport.post_json(
            self.device,
            "/rpc",
            payload,
            self._timeout_seconds,
        )

        if response.get("id") != request_id:
            raise ShellyRpcProtocolError(
                f"Mismatched response id for {approved_method}: {response.get('id')!r}"
            )
        if "error" in response:
            error = response.get("error")
            if not isinstance(error, Mapping):
                raise ShellyRpcProtocolError(
                    f"Malformed error response for {approved_method}"
                )
            code = error.get("code")
            raise ShellyRpcError(
                approved_method,
                code if isinstance(code, int) else None,
                str(error.get("message", "Unknown RPC error")),
            )
        if "result" not in response:
            raise ShellyRpcProtocolError(
                f"Missing result in response for {approved_method}"
            )
        return response["result"]

    async def get_device_info(self) -> dict[str, Any]:
        return _require_mapping("Shelly.GetDeviceInfo", await self._call("Shelly.GetDeviceInfo"))

    async def get_status(self) -> dict[str, Any]:
        return _require_mapping("Shelly.GetStatus", await self._call("Shelly.GetStatus"))

    async def get_config(self) -> dict[str, Any]:
        return _require_mapping("Shelly.GetConfig", await self._call("Shelly.GetConfig"))

    async def list_schedules(self) -> list[dict[str, Any]]:
        return _extract_collection("Schedule.List", await self._call("Schedule.List"), "jobs")

    async def list_webhooks(self) -> list[dict[str, Any]]:
        return _extract_collection("Webhook.List", await self._call("Webhook.List"), "hooks")

    async def list_scripts(self) -> list[dict[str, Any]]:
        return _extract_collection("Script.List", await self._call("Script.List"), "scripts")

    async def collect_snapshot(self) -> ShellySnapshot:
        """Collect all approved data, tolerating unsupported optional components."""
        snapshot = ShellySnapshot(
            device=self.device,
            info=await self.get_device_info(),
            status=await self.get_status(),
            config=await self.get_config(),
        )
        optional_calls = (
            ("schedules", self.list_schedules),
            ("webhooks", self.list_webhooks),
            ("scripts", self.list_scripts),
        )
        for field_name, operation in optional_calls:
            try:
                setattr(snapshot, field_name, await operation())
            except ShellyRpcError as exc:
                if exc.code not in {-32601, 404}:
                    raise
                snapshot.warnings.append(
                    f"{exc.method} is not supported by this device"
                )
        return snapshot


def _require_mapping(method: str, value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ShellyRpcProtocolError(f"{method} returned a non-object result")
    return dict(value)


def _extract_collection(method: str, value: Any, key: str) -> list[dict[str, Any]]:
    if isinstance(value, list):
        items = value
    elif isinstance(value, Mapping) and isinstance(value.get(key), list):
        items = value[key]
    else:
        raise ShellyRpcProtocolError(f"{method} returned no {key!r} list")
    if not all(isinstance(item, Mapping) for item in items):
        raise ShellyRpcProtocolError(f"{method} returned an invalid item")
    return [dict(item) for item in items]

