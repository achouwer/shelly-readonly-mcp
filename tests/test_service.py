import asyncio
import tempfile
import unittest
from pathlib import Path

from shelly_readonly_mcp.models import ShellyDevice, ShellyGeneration
from shelly_readonly_mcp.service import ShellyReadOnlyService, UnknownShellyDevice


TEST_DEVICE = ShellyDevice(
    "switch.test_plug", "Test plug", "192.168.50.20",
    ShellyGeneration.GEN2_PLUS, "Shelly Plug S Gen3",
)


class FakeTransport:
    async def post_json(self, device, path, payload, timeout_seconds):
        method = payload["method"]
        results = {
            "Shelly.GetDeviceInfo": {"ver": "1.7.5"},
            "Shelly.GetStatus": {
                "switch:0": {"output": True, "apower": 12.3, "voltage": 230.1, "current": 0.05, "temperature": {"tC": 38.2}},
                "wifi": {"rssi": -44}, "cloud": {"connected": True},
                "sys": {"uptime": 123, "restart_required": False},
            },
            "Shelly.GetConfig": {"wifi": {"password": "secret"}},
            "Schedule.List": {"jobs": []},
            "Webhook.List": {"hooks": []},
            "Script.List": {"scripts": []},
        }
        return {"id": payload["id"], "result": results[method]}


class FakeInventory:
    def __init__(self, devices, fail=False):
        self.devices = devices
        self.fail = fail
        self.calls = 0

    async def discover(self):
        self.calls += 1
        if self.fail:
            raise ConnectionError("offline")
        return self.devices, []


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.service = ShellyReadOnlyService([TEST_DEVICE], FakeTransport())

    def test_only_approved_device_is_listed(self):
        devices = self.service.list_devices()
        self.assertEqual([d["device_id"] for d in devices], ["switch.test_plug"])

    def test_unknown_device_is_rejected_before_network(self):
        with self.assertRaises(UnknownShellyDevice):
            asyncio.run(self.service.get_summary("switch.not_allowed"))

    def test_summary_contains_selected_read_only_values(self):
        result = asyncio.run(self.service.get_summary(TEST_DEVICE.device_id))
        self.assertEqual(result["power_w"], 12.3)
        self.assertEqual(result["wifi_rssi"], -44)

    def test_snapshot_is_redacted(self):
        result = asyncio.run(self.service.get_snapshot(TEST_DEVICE.device_id))
        self.assertEqual(result["config"]["wifi"]["password"], "***REDACTED***")

    def test_inventory_is_reused_within_ttl(self):
        inventory = FakeInventory([TEST_DEVICE])
        service = ShellyReadOnlyService([], FakeTransport(), inventory, inventory_ttl_seconds=600)
        asyncio.run(service.get_devices())
        asyncio.run(service.get_devices())
        self.assertEqual(inventory.calls, 1)

    def test_last_valid_inventory_survives_refresh_failure(self):
        inventory = FakeInventory([TEST_DEVICE])
        service = ShellyReadOnlyService([], FakeTransport(), inventory)
        asyncio.run(service.refresh_inventory())
        inventory.fail = True
        result = asyncio.run(service.refresh_inventory())
        self.assertTrue(result["stale"])
        self.assertEqual(result["devices"][0]["device_id"], TEST_DEVICE.device_id)

    def test_inventory_cache_survives_new_service_instance(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = str(Path(directory) / "inventory.json")
            inventory = FakeInventory([TEST_DEVICE])
            first = ShellyReadOnlyService([], FakeTransport(), inventory, inventory_cache_file=cache)
            asyncio.run(first.refresh_inventory())
            offline = FakeInventory([], fail=True)
            second = ShellyReadOnlyService([], FakeTransport(), offline, inventory_cache_file=cache)
            result = asyncio.run(second.refresh_inventory())
            self.assertTrue(result["stale"])
            self.assertEqual(result["devices"][0]["host"], "192.168.50.20")


if __name__ == "__main__":
    unittest.main()
