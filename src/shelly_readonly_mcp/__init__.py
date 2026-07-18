"""Read-only MCP adapter for local Shelly devices."""

from .gen1 import ShellyGen1Client, ShellyGen1ProtocolError
from .http_transport import LocalShellyHttpTransport, ShellyTransportError
from .gen2 import ShellyGen2Client, ShellyRpcError, ShellyRpcProtocolError
from .models import ShellyDevice, ShellyGeneration, ShellySnapshot
from .policy import ReadOnlyPolicy, ReadOnlyPolicyError
from .redaction import REDACTED, redact_sensitive

__all__ = [
    "REDACTED",
    "ReadOnlyPolicy",
    "ReadOnlyPolicyError",
    "ShellyDevice",
    "ShellyGen1Client",
    "ShellyGen1ProtocolError",
    "LocalShellyHttpTransport",
    "ShellyTransportError",
    "ShellyGen2Client",
    "ShellyGeneration",
    "ShellyRpcError",
    "ShellyRpcProtocolError",
    "ShellySnapshot",
    "redact_sensitive",
]
