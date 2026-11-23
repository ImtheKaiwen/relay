"""Relay runtime sidecar package."""

from typing import Final

__version__: Final[str] = "0.1.0.dev0"
PROTOCOL_VERSION: Final[str] = "1.0"
CONTROL_PROTOCOL: Final[str] = "relay-control/1"

__all__ = ["CONTROL_PROTOCOL", "PROTOCOL_VERSION", "__version__"]
