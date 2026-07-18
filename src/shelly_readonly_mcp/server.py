"""Read-only Shelly MCP server using Streamable HTTP."""

from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP

from .service import ShellyReadOnlyService
from .ha_inventory import HomeAssistantInventoryClient


ha_host = os.getenv("HA_HOST")
ha_token_file = os.getenv("HA_TOKEN_FILE")
if not ha_host or not ha_token_file:
    raise RuntimeError("HA_HOST and HA_TOKEN_FILE are required")
inventory = HomeAssistantInventoryClient(ha_host, ha_token_file)
service = ShellyReadOnlyService(
    inventory=inventory,
    inventory_ttl_seconds=int(os.getenv("HA_INVENTORY_TTL", "600")),
    inventory_cache_file=os.getenv("HA_INVENTORY_CACHE", "/data/inventory.json"),
)
mcp = FastMCP(
    "Shelly Read Only",
    instructions=(
        "Lees lokale Shelly-status en configuratie. Deze server kan geen apparaten "
        "schakelen en kan geen configuraties wijzigen."
    ),
    host=os.getenv("MCP_HOST", "0.0.0.0"),
    port=int(os.getenv("MCP_PORT", "3001")),
    stateless_http=True,
    json_response=True,
)


@mcp.tool()
async def shelly_list_devices() -> list[dict]:
    """Toon uitsluitend de Shelly-apparaten die expliciet zijn goedgekeurd."""
    return await service.get_devices()


@mcp.tool()
async def shelly_refresh_inventory() -> dict:
    """Vernieuw de alleen-lezen Shelly-inventaris vanuit Home Assistant."""
    return await service.refresh_inventory()


@mcp.tool()
async def shelly_get_summary(device_id: str) -> dict:
    """Lees een compacte actuele status van één goedgekeurd Shelly-apparaat."""
    return await service.get_summary(device_id)


@mcp.tool()
async def shelly_get_snapshot(device_id: str) -> dict:
    """Lees de volledige geredigeerde status/configuratie zonder wijzigingen."""
    return await service.get_snapshot(device_id)


def main() -> None:
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
