import unittest

from shelly_readonly_mcp.ha_inventory import parse_inventory
from shelly_readonly_mcp.models import ShellyGeneration


class HomeAssistantInventoryTests(unittest.TestCase):
    def test_only_shelly_with_private_ip_is_added(self):
        devices = [
            {"id": "d1", "identifiers": [["shelly", "abc"]], "name": "Plug", "model": "Shelly Plug S Gen3"},
            {"id": "d2", "identifiers": [["hue", "def"]], "name": "Hue", "model": "Lamp"},
        ]
        entities = {"entities": [
            {"ei": "switch.test_plug", "pl": "shelly", "di": "d1"},
            {"ei": "device_tracker.plug", "pl": "unifi", "di": "d1"},
        ]}
        states = [{"entity_id": "device_tracker.plug", "attributes": {"ip": "192.168.50.20"}}]
        found, warnings = parse_inventory(devices, entities, states)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].device_id, "switch.test_plug")
        self.assertEqual(found[0].generation, ShellyGeneration.GEN2_PLUS)
        self.assertEqual(warnings, [])

    def test_blu_and_missing_ip_are_not_direct_targets(self):
        devices = [
            {"id": "blu", "identifiers": [["shelly", "blu"]], "name": "TRV", "model": "Shelly BLU TRV"},
            {"id": "old", "identifiers": [["shelly", "old"]], "name": "Dimmer", "model": "Shelly Dimmer 2"},
        ]
        found, warnings = parse_inventory(devices, {"entities": []}, [])
        self.assertEqual(found, [])
        self.assertEqual(len(warnings), 1)

    def test_public_ip_is_rejected(self):
        devices = [{"id": "d", "identifiers": [["shelly", "x"]], "name": "X", "model": "Shelly Plus 1"}]
        entities = {"entities": [{"ei": "switch.x", "pl": "shelly", "di": "d"}]}
        states = [{"entity_id": "switch.x", "attributes": {"ip_address": "8.8.8.8"}}]
        found, warnings = parse_inventory(devices, entities, states)
        self.assertEqual(found, [])
        self.assertEqual(len(warnings), 1)


if __name__ == "__main__":
    unittest.main()
