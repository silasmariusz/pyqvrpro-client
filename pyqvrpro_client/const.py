"""Project constants for pyqvrpro-client.

Copyright (c) 2026 Silas Mariusz.
Permission to copy/modify is granted for non-commercial use only.
"""

QVR_API_VERSION = "1.3.1"
DEFAULT_PREFIX = "qvrsurveillance"
AUTH_LOGIN_PATH = "/cgi-bin/authLogin.cgi"
API_DISCOVERY_PATH = "/qvrentry"

QNAP_FINDER_PORTS = (8097, 3702)
QNAP_FINDER_BROADCAST = "255.255.255.255"
# Probe packet for QNAP Finder (hex) - from qnap-finder research.
QNAP_FINDER_PROBE = bytes.fromhex("00000000000000436c69656e744c697374")
