import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shelly_readonly_mcp.models import (
    ShellyDevice,
    ShellyGeneration,
    ShellySnapshot,
    normalize_mac,
)
from shelly_readonly_mcp.redaction import REDACTED


class DeviceModelTests(unittest.TestCase):
    def test_device_is_normalized(self) -> None:
        device = ShellyDevice(
            device_id=" shellyplus1pm-aabbccddeeff ",
            name=" Boiler ",
            host="192.168.1.50",
            generation=ShellyGeneration.GEN2_PLUS,
            mac="aa-bb-cc-dd-ee-ff",
        )
        self.assertEqual(device.device_id, "shellyplus1pm-aabbccddeeff")
        self.assertEqual(device.name, "Boiler")
        self.assertEqual(device.mac, "AA:BB:CC:DD:EE:FF")

    def test_hostname_is_normalized(self) -> None:
        device = ShellyDevice("id", "name", "Shelly-Device.LOCAL")
        self.assertEqual(device.host, "shelly-device.local")

    def test_invalid_hosts_are_rejected(self) -> None:
        for host in ["", "http://192.168.1.2", "192.168.1.2/status", "bad host"]:
            with self.subTest(host=host), self.assertRaises(ValueError):
                ShellyDevice("id", "name", host)

    def test_invalid_mac_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            normalize_mac("AA:BB:CC")

    def test_snapshot_serialization_redacts_secrets(self) -> None:
        snapshot = ShellySnapshot(
            device=ShellyDevice("id", "name", "192.168.1.50"),
            config={"wifi": {"ssid": "IoT", "password": "secret"}},
        )
        result = snapshot.as_dict()
        self.assertEqual(result["config"]["wifi"]["ssid"], "IoT")
        self.assertEqual(result["config"]["wifi"]["password"], REDACTED)


if __name__ == "__main__":
    unittest.main()

