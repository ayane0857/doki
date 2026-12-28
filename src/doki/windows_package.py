"""Query the process identity, including sideloaded MSIX installations."""

from __future__ import annotations

import ctypes
import logging
import os
from functools import cache

ERROR_INSUFFICIENT_BUFFER = 122
APPMODEL_ERROR_NO_PACKAGE = 15700


def _query_package() -> int:
    if os.name != "nt":
        return APPMODEL_ERROR_NO_PACKAGE
    loader_name = "WinDLL"  # ctypes only exports this loader on Windows.
    api = getattr(ctypes, loader_name)("kernel32").GetCurrentPackageFullName
    api.argtypes = [ctypes.POINTER(ctypes.c_uint32), ctypes.c_wchar_p]
    api.restype = ctypes.c_long
    # Only the size probe is needed. A package name always needs a nonempty buffer.
    return int(api(ctypes.byref(ctypes.c_uint32()), None))


@cache
def has_package_identity() -> bool | None:
    """Return None on unexpected Windows errors so self-updates can fail closed."""
    try:
        result = _query_package()
    except (AttributeError, OSError):
        logging.getLogger(__name__).exception("GetCurrentPackageFullName unavailable")
        return None
    if result == APPMODEL_ERROR_NO_PACKAGE:
        return False
    if result in (0, ERROR_INSUFFICIENT_BUFFER):
        return True
    logging.getLogger(__name__).error("GetCurrentPackageFullName returned %d", result)
    return None


def self_updates_allowed() -> bool:
    return has_package_identity() is False
