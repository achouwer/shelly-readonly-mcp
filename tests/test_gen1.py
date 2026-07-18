import sys
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shelly_readonly_mcp.gen1 import ShellyGen1Client, ShellyGen1ProtocolError
from shelly_readonly_mcp.models import ShellyDevice, ShellyGeneration
from shelly_readonly_mcp.policy import ReadOnlyPolicyError
from shelly_readonly_mcp.redaction import REDACTED


class FakeGen1Transport:
    def __init__(self, responses: dict[str, Any] | None = None) -> None:
        self.responses = responses or {}
        self.calls: list[dict[str, Any]] = []

    async def get_json(self, device, path, timeout_seconds):
        self.calls.append(
            {
                "device": device,
                "path": path,
                "timeout_seconds": timeout_seconds,
            }
        )
        return self.responses.get(path, {})


def make_device() -> ShellyDevice:
    return ShellyDevice(
        "shellyswitch25-aabbccddeeff",
        "Tuinkamer verlichting",
        "192.168.1.51",
        ShellyGeneration.GEN1,
        model="Shelly 2.5",
        mac="AA:BB:CC:DD:EE:FF",
    )


class Gen1ClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_snapshot_uses_only_three_exact_read_paths(self) -> None:
        transport = FakeGen1Transport(
            {
                "/shelly": {"type": "SHSW-25", "mac": "AABBCCDDEEFF"},
                "/status": {"relays": [{"ison": True}]},
                "/settings": {"name": "Tuinkamer verlichting"},
            }
        )
        snapshot = await ShellyGen1Client(make_device(), transport).collect_snapshot()
        self.assertEqual(
            [call["path"] for call in transport.calls],
            ["/shelly", "/status", "/settings"],
        )
        self.assertTrue(snapshot.status["relays"][0]["ison"])

    async def test_mutating_query_never_reaches_transport(self) -> None:
        transport = FakeGen1Transport()
        client = ShellyGen1Client(make_device(), transport)
        with self.assertRaises(ReadOnlyPolicyError):
            await client._get("/settings/relay/0?turn=on")
        self.assertEqual(transport.calls, [])

    async def test_query_on_allowed_path_is_also_denied(self) -> None:
        transport = FakeGen1Transport()
        client = ShellyGen1Client(make_device(), transport)
        with self.assertRaises(ReadOnlyPolicyError):
            await client._get("/settings?mqtt_enable=true")
        self.assertEqual(transport.calls, [])

    async def test_snapshot_redacts_gen1_credentials(self) -> None:
        transport = FakeGen1Transport(
            {
                "/shelly": {},
                "/status": {},
                "/settings": {
                    "wifi_ap": {"ssid": "IoT", "password": "wifi-secret"},
                    "mqtt": {"user": "device", "mqtt_pass": "mqtt-secret"},
                },
            }
        )
        result = (await ShellyGen1Client(make_device(), transport).collect_snapshot()).as_dict()
        self.assertEqual(result["config"]["wifi_ap"]["ssid"], "IoT")
        self.assertEqual(result["config"]["wifi_ap"]["password"], REDACTED)
        self.assertEqual(result["config"]["mqtt"]["mqtt_pass"], REDACTED)

    async def test_non_object_response_is_rejected(self) -> None:
        transport = FakeGen1Transport({"/status": ["invalid"]})
        with self.assertRaises(ShellyGen1ProtocolError):
            await ShellyGen1Client(make_device(), transport).get_status()

    async def test_wrong_generation_is_rejected(self) -> None:
        device = ShellyDevice(
            "modern", "Modern", "192.168.1.52", ShellyGeneration.GEN2_PLUS
        )
        with self.assertRaises(ValueError):
            ShellyGen1Client(device, FakeGen1Transport())


if __name__ == "__main__":
    unittest.main()

