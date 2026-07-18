import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shelly_readonly_mcp.policy import ReadOnlyPolicy, ReadOnlyPolicyError


class Gen2PolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = ReadOnlyPolicy()

    def test_all_documented_read_methods_are_allowed(self) -> None:
        for method in sorted(self.policy.GEN2_RPC_METHODS):
            with self.subTest(method=method):
                self.assertEqual(self.policy.require_gen2_rpc(method), method)

    def test_surrounding_whitespace_is_normalized(self) -> None:
        self.assertEqual(
            self.policy.require_gen2_rpc("  Shelly.GetStatus  "),
            "Shelly.GetStatus",
        )

    def test_mutating_methods_are_denied(self) -> None:
        denied = [
            "Switch.Set",
            "Switch.Toggle",
            "Schedule.Create",
            "Schedule.Delete",
            "Webhook.Create",
            "Script.Start",
            "Shelly.FactoryReset",
            "Shelly.Update",
        ]
        for method in denied:
            with self.subTest(method=method):
                with self.assertRaises(ReadOnlyPolicyError):
                    self.policy.require_gen2_rpc(method)

    def test_unknown_and_empty_methods_are_denied(self) -> None:
        for method in ["", "Unknown.GetStatus", "Shelly.GetConfig.extra"]:
            with self.subTest(method=method):
                with self.assertRaises(ReadOnlyPolicyError):
                    self.policy.require_gen2_rpc(method)


class Gen1PolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = ReadOnlyPolicy()

    def test_exact_read_paths_are_allowed(self) -> None:
        for path in sorted(self.policy.GEN1_PATHS):
            with self.subTest(path=path):
                self.assertEqual(self.policy.require_gen1_request("GET", path), path)

    def test_non_get_requests_are_denied(self) -> None:
        for method in ["POST", "PUT", "PATCH", "DELETE"]:
            with self.subTest(method=method):
                with self.assertRaises(ReadOnlyPolicyError):
                    self.policy.require_gen1_request(method, "/status")

    def test_query_parameters_are_denied(self) -> None:
        targets = [
            "/settings?mqtt_enable=true",
            "/status?turn=on",
            "/settings/relay/0?turn=on",
        ]
        for target in targets:
            with self.subTest(target=target):
                with self.assertRaises(ReadOnlyPolicyError):
                    self.policy.require_gen1_request("GET", target)

    def test_absolute_urls_are_denied(self) -> None:
        with self.assertRaises(ReadOnlyPolicyError):
            self.policy.require_gen1_request("GET", "http://192.168.1.2/status")

    def test_unknown_paths_are_denied(self) -> None:
        for path in ["/relay/0", "/light/0", "/reboot", "/ota", "/"]:
            with self.subTest(path=path):
                with self.assertRaises(ReadOnlyPolicyError):
                    self.policy.require_gen1_request("GET", path)


if __name__ == "__main__":
    unittest.main()
