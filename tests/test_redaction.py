import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shelly_readonly_mcp.redaction import REDACTED, redact_sensitive


class RedactionTests(unittest.TestCase):
    def test_nested_secrets_are_redacted(self) -> None:
        source = {
            "wifi": {"ssid": "IoT", "password": "wifi-secret"},
            "mqtt": {"user": "shelly", "mqtt_pass": "mqtt-secret"},
            "items": [{"accessToken": "token-secret", "value": 42}],
        }
        result = redact_sensitive(source)
        self.assertEqual(result["wifi"]["ssid"], "IoT")
        self.assertEqual(result["wifi"]["password"], REDACTED)
        self.assertEqual(result["mqtt"]["mqtt_pass"], REDACTED)
        self.assertEqual(result["items"][0]["accessToken"], REDACTED)

    def test_source_is_not_modified(self) -> None:
        source = {"password": "original", "nested": [{"token": "original"}]}
        redact_sensitive(source)
        self.assertEqual(source["password"], "original")
        self.assertEqual(source["nested"][0]["token"], "original")

    def test_url_credentials_are_removed(self) -> None:
        result = redact_sensitive(
            {"server": "mqtt://device-user:device-pass@192.168.1.50:1883/rpc"}
        )
        self.assertEqual(
            result["server"],
            "mqtt://***REDACTED***@192.168.1.50:1883/rpc",
        )

    def test_non_secret_identifiers_are_preserved(self) -> None:
        source = {
            "device_id": "shellyplus1pm-aabbccddeeff",
            "mac": "AA:BB:CC:DD:EE:FF",
            "ssid": "IoT",
            "public_key_id": "identifier-only",
        }
        self.assertEqual(redact_sensitive(source), source)

