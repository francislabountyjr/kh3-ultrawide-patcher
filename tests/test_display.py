from __future__ import annotations

import pytest

from kh3patch.display import detect_primary_resolution
from kh3patch.errors import DiscoveryError, UnsupportedResolutionError


class FakeUser32:
    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.awareness = 0

    def SetProcessDpiAwarenessContext(self, value: int) -> int:
        self.awareness = value
        return 1

    def GetSystemMetrics(self, index: int) -> int:
        return self.width if index == 0 else self.height


def test_detects_supported_windows_resolution() -> None:
    user32 = FakeUser32(3440, 1440)
    resolution = detect_primary_resolution(user32=user32, platform="nt")
    assert str(resolution) == "3440x1440"
    assert user32.awareness == -4


def test_rejects_non_windows_platform() -> None:
    with pytest.raises(DiscoveryError, match="only available on Windows"):
        detect_primary_resolution(platform="posix")


def test_rejects_invalid_windows_metrics() -> None:
    with pytest.raises(DiscoveryError, match="valid primary-display"):
        detect_primary_resolution(user32=FakeUser32(0, 0), platform="nt")


def test_rejects_non_ultrawide_primary_display() -> None:
    with pytest.raises(UnsupportedResolutionError, match="unsupported"):
        detect_primary_resolution(user32=FakeUser32(1920, 1080), platform="nt")
