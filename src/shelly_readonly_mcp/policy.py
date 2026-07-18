"""Central read-only policy for every request sent to a Shelly device.

The network clients must call this policy immediately before performing a
request. Keeping the policy separate makes it straightforward to test and
prevents MCP tool code from deciding for itself what is safe.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit


class ReadOnlyPolicyError(PermissionError):
    """Raised when a requested Shelly operation is not explicitly allowed."""


@dataclass(frozen=True, slots=True)
class ReadOnlyPolicy:
    """Fail-closed allowlist for Shelly Gen1 and Gen2+ operations."""

    GEN2_RPC_METHODS = frozenset(
        {
            "Shelly.GetDeviceInfo",
            "Shelly.GetStatus",
            "Shelly.GetConfig",
            "Schedule.List",
            "Webhook.List",
            "Script.List",
        }
    )

    GEN1_PATHS = frozenset({"/shelly", "/status", "/settings"})

    def require_gen2_rpc(self, method: str) -> str:
        """Return a normalized allowed RPC method or raise."""
        normalized = method.strip()
        if normalized not in self.GEN2_RPC_METHODS:
            raise ReadOnlyPolicyError(
                f"Shelly RPC method is not in the read-only allowlist: {method!r}"
            )
        return normalized

    def require_gen1_request(self, http_method: str, target: str) -> str:
        """Validate an exact, query-free Gen1 read endpoint.

        Shelly Gen1 uses some GET endpoints for mutations through query
        parameters. For that reason all query strings are rejected, even on an
        otherwise allowed path.
        """
        if http_method.upper() != "GET":
            raise ReadOnlyPolicyError("Only HTTP GET is allowed for Shelly Gen1")

        parsed = urlsplit(target)
        if parsed.scheme or parsed.netloc:
            raise ReadOnlyPolicyError("Gen1 target must be a relative path")
        if parsed.query or parsed.fragment:
            raise ReadOnlyPolicyError("Query strings and fragments are not allowed")
        if parsed.path not in self.GEN1_PATHS:
            raise ReadOnlyPolicyError(
                f"Shelly Gen1 path is not in the read-only allowlist: {parsed.path!r}"
            )
        return parsed.path

