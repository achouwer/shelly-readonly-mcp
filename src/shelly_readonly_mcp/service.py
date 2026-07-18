"""Application service exposed by MCP without any mutation surface."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

from .gen1 import ShellyGen1Client
from .gen2 import ShellyGen2Client
from .ha_inventory import HomeAssistantInventoryClient
from .http_transport import LocalShellyHttpTransport
from .models import ShellyDevice, ShellyGeneration


class UnknownShellyDevice(ValueError):
    pass


class ShellyReadOnlyService:
    def __init__(
        self,
        devices: list[ShellyDevice] | None = None,
        transport=None,
        inventory=None,
        *,
        inventory_ttl_seconds: int = 600,
        inventory_cache_file: str | None = None,
    ) -> None:
        configured = devices if devices is not None else []
        self._devices = {device.device_id: device for device in configured}
        self._transport = transport or LocalShellyHttpTransport()
        self._inventory = inventory
        self.inventory_warnings: list[str] = []
        self._inventory_ttl_seconds = inventory_ttl_seconds
        self._inventory_cache_file = Path(inventory_cache_file) if inventory_cache_file else None
        self._inventory_refreshed_at = 0.0
        self._inventory_lock = asyncio.Lock()
        if self._inventory is not None:
            self._load_inventory_cache()

    async def refresh_inventory(self, *, force: bool = True) -> dict[str, Any]:
        if self._inventory is None:
            return {"devices": self.list_devices(), "warnings": [], "stale": False}
        async with self._inventory_lock:
            age = time.time() - self._inventory_refreshed_at
            if not force and self._inventory_refreshed_at and age < self._inventory_ttl_seconds:
                return self._inventory_result(stale=False)
            try:
                devices, warnings = await self._inventory.discover()
                if not devices:
                    raise RuntimeError("Home Assistant returned an empty Shelly inventory")
                self._devices = {device.device_id: device for device in devices}
                self.inventory_warnings = warnings
                self._inventory_refreshed_at = time.time()
                self._save_inventory_cache()
                return self._inventory_result(stale=False)
            except Exception as exc:
                if not self._devices:
                    raise
                self.inventory_warnings = [
                    f"Inventarisvernieuwing mislukt; laatst geldige lijst gebruikt: {type(exc).__name__}"
                ]
                return self._inventory_result(stale=True)

    async def get_devices(self) -> list[dict[str, Any]]:
        await self.refresh_inventory(force=False)
        return self.list_devices()

    def list_devices(self) -> list[dict[str, Any]]:
        return [device.as_dict() for device in self._devices.values()]

    def _device(self, device_id: str) -> ShellyDevice:
        try:
            return self._devices[device_id]
        except KeyError as exc:
            raise UnknownShellyDevice(f"Onbekend Shelly-apparaat: {device_id}") from exc

    async def get_summary(self, device_id: str) -> dict[str, Any]:
        await self.refresh_inventory(force=False)
        device = self._device(device_id)
        client = self._client(device)
        info = await client.get_device_info()
        status = await client.get_status()
        if device.generation is ShellyGeneration.GEN1:
            relay = (status.get("relays") or [{}])[0]
            meter = (status.get("meters") or [{}])[0]
            return {
                "device": device.as_dict(), "firmware": info.get("fw"),
                "output": relay.get("ison"), "power_w": meter.get("power"),
                "temperature_c": status.get("temperature"),
                "wifi_rssi": (status.get("wifi_sta") or {}).get("rssi"),
                "cloud_connected": (status.get("cloud") or {}).get("connected"),
                "uptime_seconds": status.get("uptime"),
            }
        switch = status.get("switch:0", {})
        wifi = status.get("wifi", {})
        system = status.get("sys", {})
        return {
            "device": device.as_dict(),
            "firmware": info.get("ver"),
            "output": switch.get("output"),
            "power_w": switch.get("apower"),
            "voltage_v": switch.get("voltage"),
            "current_a": switch.get("current"),
            "temperature_c": (switch.get("temperature") or {}).get("tC"),
            "wifi_rssi": wifi.get("rssi"),
            "cloud_connected": (status.get("cloud") or {}).get("connected"),
            "uptime_seconds": system.get("uptime"),
            "restart_required": system.get("restart_required"),
        }

    async def get_snapshot(self, device_id: str) -> dict[str, Any]:
        await self.refresh_inventory(force=False)
        device = self._device(device_id)
        client = self._client(device)
        return (await client.collect_snapshot()).as_dict()

    def _client(self, device: ShellyDevice):
        if device.generation is ShellyGeneration.GEN1:
            return ShellyGen1Client(device, self._transport)
        return ShellyGen2Client(device, self._transport)

    def _inventory_result(self, *, stale: bool) -> dict[str, Any]:
        return {
            "devices": self.list_devices(),
            "warnings": self.inventory_warnings,
            "stale": stale,
            "refreshed_at": self._inventory_refreshed_at or None,
            "refresh_interval_seconds": self._inventory_ttl_seconds,
        }

    def _save_inventory_cache(self) -> None:
        if self._inventory_cache_file is None:
            return
        self._inventory_cache_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "refreshed_at": self._inventory_refreshed_at,
            "warnings": self.inventory_warnings,
            "devices": self.list_devices(),
        }
        temporary = self._inventory_cache_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload), encoding="utf-8")
        temporary.replace(self._inventory_cache_file)

    def _load_inventory_cache(self) -> None:
        if self._inventory_cache_file is None or not self._inventory_cache_file.exists():
            return
        try:
            payload = json.loads(self._inventory_cache_file.read_text(encoding="utf-8"))
            devices = [
                ShellyDevice(
                    device_id=item["device_id"], name=item["name"], host=item["host"],
                    generation=ShellyGeneration(item["generation"]),
                    model=item.get("model"), mac=item.get("mac"),
                )
                for item in payload.get("devices", [])
            ]
            if devices:
                self._devices = {device.device_id: device for device in devices}
                self.inventory_warnings = list(payload.get("warnings", []))
                self._inventory_refreshed_at = float(payload.get("refreshed_at", 0))
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
            self.inventory_warnings = ["Opgeslagen inventariscache was ongeldig en is genegeerd"]
