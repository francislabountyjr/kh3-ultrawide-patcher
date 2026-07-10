from __future__ import annotations

import pytest

from kh3patch.errors import UnsupportedResolutionError
from kh3patch.profiles import AspectFamily, Resolution


@pytest.mark.parametrize(
    ("text", "width", "height", "family", "encoded"),
    [
        ("2560x1080", 2560, 1080, AspectFamily.ULTRAWIDE, "26 B4 17 40"),
        ("3440X1440", 3440, 1440, AspectFamily.ULTRAWIDE, "8E E3 18 40"),
        ("3840\N{MULTIPLICATION SIGN}1600", 3840, 1600, AspectFamily.ULTRAWIDE, "9A 99 19 40"),
        ("5120x1440", 5120, 1440, AspectFamily.SUPER_ULTRAWIDE, "39 8E 63 40"),
        ("7680x1440", 7680, 1440, AspectFamily.TRIPLE_WIDE, "AB AA AA 40"),
    ],
)
def test_parse_supported_resolutions(
    text: str,
    width: int,
    height: int,
    family: AspectFamily,
    encoded: str,
) -> None:
    resolution = Resolution.parse(text)
    assert (resolution.width, resolution.height) == (width, height)
    assert resolution.family is family
    assert resolution.aspect_bytes == bytes.fromhex(encoded)


@pytest.mark.parametrize("value", ["", "3440", "wide", "3440x", "-1x1440"])
def test_rejects_malformed_resolution(value: str) -> None:
    with pytest.raises(ValueError, match="expected WIDTHxHEIGHT"):
        Resolution.parse(value)


def test_rejects_unsupported_aspect_ratio() -> None:
    with pytest.raises(UnsupportedResolutionError, match="unsupported"):
        Resolution(1920, 1080)
