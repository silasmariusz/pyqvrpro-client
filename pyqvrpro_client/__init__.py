"""QNAP QVR Pro/Elite async API client with Transparent Connection Manager.

Copyright (c) 2026 Silas Mariusz.
Permission to copy/modify is granted for non-commercial use only.
"""

from .client import QVRProClient
from .discovery import (
    discover_qnap_udp,
    get_interface_prefix,
    probe_discovery_endpoint,
    probe_qvrentry,
)
from .exceptions import ApiAuthError, ApiError

__all__ = [
    "QVRProClient",
    "ApiAuthError",
    "ApiError",
    "probe_discovery_endpoint",
    "probe_qvrentry",
    "discover_qnap_udp",
    "get_interface_prefix",
]
