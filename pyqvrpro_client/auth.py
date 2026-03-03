"""Authentication helpers for QNAP QTS/QVR.

Copyright (c) 2026 Silas Mariusz.
Permission to copy/modify is granted for non-commercial use only.
"""

import base64
import xml.etree.ElementTree as ET

from .exceptions import ApiAuthError


def encode_password(password: str) -> str:
    """Base64 encode password (UTF-8). QTS expects this format."""
    return base64.b64encode(password.encode("utf-8")).decode("ascii")


def parse_auth_response(text: str) -> dict:
    """Parse authLogin.cgi XML response."""
    root = ET.fromstring(text)
    result = {}
    for child in root.iter():
        # Flatten XML values to a plain dict for easier checks in the client.
        if child.text and child.text.strip():
            result[child.tag] = child.text.strip()
    return result


def check_auth_error(data: dict) -> None:
    """Raise ApiAuthError if errorValue indicates unrecoverable auth failure."""
    err = data.get("errorValue")
    if err is None:
        return
    try:
        code = int(err)
        if code in (-3, -4):
            raise ApiAuthError(
                f"Authentication failed: errorValue={code} (reauth required)",
                error_code=code,
            )
    except (ValueError, TypeError):
        pass
