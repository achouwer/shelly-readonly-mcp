import sys
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shelly_readonly_mcp.gen2 import (
    ShellyGen2Client,
    ShellyRpcError,
    ShellyRpcProtocolError,
)
from shelly_readonly_mcp.models import ShellyDevice, ShellyGeneration
from shelly_readonly_mcp.policy import ReadOnlyPolicyError
from shelly_readonly_mcp.redaction import REDACTED


class FakeGen2Transport:
    def __init__(self, results: dict[str, Any] | None = None) -> None:
        self.results = results or {}
        self.calls: list[dict[str, Any]] = []

    async def post_json(self, device, path, payload, timeout_seconds):
        self.calls.append(
            {
                "device": device,
                "path": path,
                "payload": dict(payload),
                "timeout_seconds": timeout_seconds,
            }
        )
        method = payload["method"]
        result = self.results.get(method, {})
        if isinstance(result, ExceptionResponse):
            return {"id": payload["id"], "error": result.error}
        return {"id": payload["id"], "result": result}


class ExceptionResponse:
    def __init__(self, code: int, message: str) -> None:
        self.error = {"code": code, "message": message}


def make_device() -> ShellyDevice:
    return ShellyDevice(
        "shellyplus1pm-aabbccddeeff",
        "Boiler",
        "192.168.1.50",
        ShellyGeneration.GEN2_PLUS,
        model="Shelly Plus 1PM",
        mac="AA:BB:CC:DD:EE:FF",
    )


class Gen2ClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_approved_call_uses_fixed_rpc_path_and_empty_params(self) -> None:
        transport = FakeGen2Transport({"Shelly.GetStatus": {"sys": {"uptime": 5}}})
        client = ShellyGen2Client(make_device(), transport)
        result = await client.get_status()
        self.assertEqual(result["sys"]["uptime"], 5)
        self.assertEqual(transport.calls[0]["path"], "/rpc")
        self.assertEqual(
            transport.calls[0]["payload"],
            {"id": 1, "method": "Shelly.GetStatus", "params": {}},
        )

    async def test_denied_method_never_reaches_transport(self) -> None:
        transport = FakeGen2Transport()
        client = ShellyGen2Client(make_device(), transport)
        with self.assertRaises(ReadOnlyPolicyError):
            await client._call("Switch.Set")
        self.assertEqual(transport.calls, [])

    async def test_snapshot_collects_and_redacts_all_sections(self) -> None:
        transport = FakeGen2Transport(
            {
                "Shelly.GetDeviceInfo": {"model": "SNSW-001P16EU"},
                "Shelly.GetStatus": {"switch:0": {"output": True}},
                "Shelly.GetConfig": {
                    "wifi": {"ssid": "IoT", "password": "do-not-return"}
                },
                "Schedule.List": {"jobs": [{"id": 1, "enable": True}]},
                "Webhook.List": {"hooks": [{"id": 1, "name": "notify"}]},
                "Script.List": {"scripts": [{"id": 1, "name": "logic"}]},
            }
        )
        snapshot = await ShellyGen2Client(make_device(), transport).collect_snapshot()
        result = snapshot.as_dict()
        self.assertEqual(result["config"]["wifi"]["ssid"], "IoT")
        self.assertEqual(result["config"]["wifi"]["password"], REDACTED)
        self.assertEqual(len(result["schedules"]), 1)
        self.assertEqual(len(result["webhooks"]), 1)
        self.assertEqual(len(result["scripts"]), 1)

    async def test_unsupported_optional_component_becomes_warning(self) -> None:
        transport = FakeGen2Transport(
            {
                "Shelly.GetDeviceInfo": {},
                "Shelly.GetStatus": {},
                "Shelly.GetConfig": {},
                "Schedule.List": ExceptionResponse(-32601, "No handler"),
                "Webhook.List": {"hooks": []},
                "Script.List": {"scripts": []},
            }
        )
        snapshot = await ShellyGen2Client(make_device(), transport).collect_snapshot()
        self.assertEqual(snapshot.schedules, [])
        self.assertIn("Schedule.List is not supported", snapshot.warnings[0])

    async def test_non_optional_rpc_error_is_raised(self) -> None:
        transport = FakeGen2Transport(
            {"Shelly.GetStatus": ExceptionResponse(401, "Unauthorized")}
        )
        with self.assertRaises(ShellyRpcError) as context:
            await ShellyGen2Client(make_device(), transport).get_status()
        self.assertEqual(context.exception.code, 401)

    async def test_mismatched_response_id_is_rejected(self) -> None:
        class WrongIdTransport(FakeGen2Transport):
            async def post_json(self, device, path, payload, timeout_seconds):
                return {"id": 999, "result": {}}

        with self.assertRaises(ShellyRpcProtocolError):
            await ShellyGen2Client(make_device(), WrongIdTransport()).get_status()

    async def test_wrong_generation_is_rejected(self) -> None:
        device = ShellyDevice(
            "legacy", "Legacy", "192.168.1.51", ShellyGeneration.GEN1
        )
        with self.assertRaises(ValueError):
            ShellyGen2Client(device, FakeGen2Transport())


if __name__ == "__main__":
    unittest.main()

