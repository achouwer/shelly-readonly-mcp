"""Read Shelly inventory from Home Assistant using fixed WebSocket commands."""

from __future__ import annotations

import ipaddress
import json
from pathlib import Path
from typing import Any

from .models import ShellyDevice, ShellyGeneration


class HomeAssistantInventoryError(RuntimeError):
    pass


class HomeAssistantInventoryClient:
    ALLOWED_COMMANDS = (
        "config/device_registry/list",
        "config/entity_registry/list_for_display",
        "get_states",
    )

    def __init__(self, host: str, token_file: str, *, timeout_seconds: float = 10) -> None:
        address = ipaddress.ip_address(host)
        if not isinstance(address, ipaddress.IPv4Address) or not address.is_private:
            raise ValueError("Home Assistant must use a private IPv4 address")
        self.host = str(address)
        self.token_file = Path(token_file)
        self.timeout_seconds = timeout_seconds

    def _token(self) -> str:
        token = self.token_file.read_text(encoding="utf-8").strip()
        if not token or "\n" in token:
            raise HomeAssistantInventoryError("Invalid Home Assistant token file")
        return token

    async def discover(self) -> tuple[list[ShellyDevice], list[str]]:
        from websockets.asyncio.client import connect

        url = f"ws://{self.host}:8123/api/websocket"
        async with connect(
            url,
            open_timeout=self.timeout_seconds,
            close_timeout=2,
            max_size=8 * 1024 * 1024,
        ) as ws:
            hello = json.loads(await ws.recv())
            if hello.get("type") != "auth_required":
                raise HomeAssistantInventoryError("Unexpected Home Assistant handshake")
            await ws.send(json.dumps({"type": "auth", "access_token": self._token()}))
            auth = json.loads(await ws.recv())
            if auth.get("type") != "auth_ok":
                raise HomeAssistantInventoryError("Home Assistant authentication failed")
            results = []
            for request_id, command in enumerate(self.ALLOWED_COMMANDS, 1):
                await ws.send(json.dumps({"id": request_id, "type": command}))
                response = json.loads(await ws.recv())
                if not response.get("success"):
                    raise HomeAssistantInventoryError(
                        f"Home Assistant denied read command {command}"
                    )
                results.append(response.get("result"))
        return parse_inventory(*results)


def parse_inventory(
    devices: list[dict[str, Any]],
    entity_display: dict[str, Any],
    states: list[dict[str, Any]],
) -> tuple[list[ShellyDevice], list[str]]:
    entities = entity_display.get("entities", [])
    entities_by_device: dict[str, list[dict[str, Any]]] = {}
    for entity in entities:
        if entity.get("di"):
            entities_by_device.setdefault(entity["di"], []).append(entity)
    states_by_id = {state.get("entity_id"): state for state in states}
    found: list[ShellyDevice] = []
    warnings: list[str] = []
    for device in devices:
        identifiers = device.get("identifiers") or []
        if not any(len(item) >= 1 and item[0] == "shelly" for item in identifiers):
            continue
        model = str(device.get("model") or "Unknown Shelly")
        if "BLU" in model.upper():
            continue
        linked = entities_by_device.get(device.get("id"), [])
        ip = _find_ip(linked, states_by_id)
        if ip is None:
            warnings.append(f"Geen lokaal IP gevonden voor {device.get('name_by_user') or device.get('name') or model}")
            continue
        device_id = _preferred_entity(linked) or f"ha_device.{device.get('id')}"
        found.append(
            ShellyDevice(
                device_id=device_id,
                name=str(device.get("name_by_user") or device.get("name") or device_id),
                host=ip,
                generation=_generation(model),
                model=model,
            )
        )
    return found, warnings


def _find_ip(entities: list[dict[str, Any]], states: dict[str, dict[str, Any]]) -> str | None:
    for entity in entities:
        state = states.get(entity.get("ei"), {})
        attrs = state.get("attributes") or {}
        for key in ("ip", "ip_address", "ip_addr"):
            value = attrs.get(key)
            try:
                address = ipaddress.ip_address(value)
                if isinstance(address, ipaddress.IPv4Address) and address.is_private:
                    return str(address)
            except (ValueError, TypeError):
                pass
    return None


def _preferred_entity(entities: list[dict[str, Any]]) -> str | None:
    for domain in ("switch", "light", "cover", "climate", "sensor", "binary_sensor"):
        for entity in entities:
            entity_id = entity.get("ei", "")
            if entity.get("pl") == "shelly" and entity_id.startswith(domain + "."):
                return entity_id
    return None


def _generation(model: str) -> ShellyGeneration:
    modern = (" Plus", " Pro", " Mini", " Gen3", " Gen4", "Wall Display")
    return ShellyGeneration.GEN2_PLUS if any(marker in model for marker in modern) else ShellyGeneration.GEN1
