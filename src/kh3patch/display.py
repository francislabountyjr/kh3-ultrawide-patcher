"""Primary-display resolution detection."""

from __future__ import annotations

import os
from contextlib import suppress
from typing import Protocol

from kh3patch.errors import DiscoveryError
from kh3patch.profiles import Resolution


class _User32(Protocol):
    def GetSystemMetrics(self, index: int) -> int: ...

    def SetProcessDpiAwarenessContext(self, value: int) -> int: ...


def detect_primary_resolution(
    *, user32: _User32 | None = None, platform: str | None = None
) -> Resolution:
    """Detect the physical primary-display resolution on Windows."""
    active_platform = os.name if platform is None else platform
    if active_platform != "nt":
        raise DiscoveryError("Automatic display detection is only available on Windows.")

    if user32 is None:
        import ctypes  # Imported lazily so the package remains testable cross-platform.

        user32 = vars(ctypes)["windll"].user32
    with suppress(AttributeError, OSError):
        # PER_MONITOR_AWARE_V2 prevents DPI virtualization of GetSystemMetrics.
        user32.SetProcessDpiAwarenessContext(-4)

    width = int(user32.GetSystemMetrics(0))
    height = int(user32.GetSystemMetrics(1))
    if width <= 0 or height <= 0:
        raise DiscoveryError("Windows did not report a valid primary-display resolution.")
    try:
        return Resolution(width, height)
    except (ValueError, DiscoveryError) as error:
        raise DiscoveryError(str(error)) from error
