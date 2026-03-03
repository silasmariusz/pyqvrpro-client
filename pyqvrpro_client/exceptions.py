"""Exceptions for pyqvrpro-client.

Copyright (c) 2026 Silas Mariusz.
Permission to copy/modify is granted for non-commercial use only.
"""


class ApiError(Exception):
    """Base API error."""

    def __init__(self, message: str, error_code: int | None = None):
        super().__init__(message)
        self.error_code = error_code


class ApiAuthError(ApiError):
    """Authentication failed - requires reauth (errorValue -3, -4)."""

    pass
