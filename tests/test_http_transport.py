import asyncio
import json
import unittest

from shelly_readonly_mcp.http_transport import LocalShellyHttpTransport, ShellyTransportError
from shelly_readonly_mcp.models import ShellyDevice, ShellyGeneration


class FakeResponse:
    def __init__(self, body, status=200, headers=None):
        self.body = body
        self.status = status
        self.headers = headers or {}

    def getheader(self, name):
        return self.headers.get(name)

    def read(self, size):
        return self.body[:size]


class FakeConnection:
    def __init__(self, host, port, timeout, response):
        self.host, self.port, self.timeout = host, port, timeout
        self.response = response
        self.request_args = None
        self.closed = False

    def request(self, *args, **kwargs):
        self.request_args = (args, kwargs)

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


class HttpTransportTests(unittest.TestCase):
    def setUp(self):
        self.device = ShellyDevice("plug", "Test", "192.168.50.20", ShellyGeneration.GEN2_PLUS)

    def make_transport(self, response):
        created = []
        def factory(host, port, timeout):
            connection = FakeConnection(host, port, timeout, response)
            created.append(connection)
            return connection
        return LocalShellyHttpTransport(connection_factory=factory), created

    def test_posts_only_to_fixed_rpc_endpoint(self):
        response = FakeResponse(json.dumps({"id": 1, "result": {"ok": True}}).encode())
        transport, created = self.make_transport(response)
        result = asyncio.run(transport.post_json(self.device, "/rpc", {"id": 1}, 3))
        self.assertTrue(result["result"]["ok"])
        self.assertEqual(created[0].host, "192.168.50.20")
        self.assertEqual(created[0].request_args[0][0:2], ("POST", "/rpc"))
        self.assertTrue(created[0].closed)

    def test_other_path_is_blocked_before_connection(self):
        transport, created = self.make_transport(FakeResponse(b"{}"))
        with self.assertRaises(ShellyTransportError):
            asyncio.run(transport.post_json(self.device, "/settings", {}, 3))
        self.assertEqual(created, [])

    def test_public_and_hostname_targets_are_blocked(self):
        transport, created = self.make_transport(FakeResponse(b"{}"))
        for host in ("8.8.8.8", "example.com"):
            device = ShellyDevice("x", "X", host, ShellyGeneration.GEN2_PLUS)
            with self.assertRaises(ShellyTransportError):
                asyncio.run(transport.post_json(device, "/rpc", {}, 3))
        self.assertEqual(created, [])

    def test_oversized_response_is_rejected(self):
        transport, _ = self.make_transport(FakeResponse(b"x" * 101))
        transport._max_response_bytes = 100
        with self.assertRaisesRegex(ShellyTransportError, "too large"):
            asyncio.run(transport.post_json(self.device, "/rpc", {}, 3))

    def test_invalid_json_and_http_errors_are_rejected(self):
        for response in (FakeResponse(b"not-json"), FakeResponse(b"{}", status=500)):
            transport, _ = self.make_transport(response)
            with self.assertRaises(ShellyTransportError):
                asyncio.run(transport.post_json(self.device, "/rpc", {}, 3))


if __name__ == "__main__":
    unittest.main()
