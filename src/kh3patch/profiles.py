"""Resolution parsing and patch-profile generation."""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from enum import Enum

from kh3patch.errors import UnsupportedResolutionError

_RESOLUTION_PATTERN = re.compile(
    "^\\s*(?P<width>\\d{3,5})\\s*[xX\\N{MULTIPLICATION SIGN}]\\s*(?P<height>\\d{3,5})\\s*$"
)


class AspectFamily(Enum):
    """Aspect-ratio families with known KH3 field-of-view patches."""

    ULTRAWIDE = ("21:9", 2.25, 2.50, bytes.fromhex("35 FA 38 3C BC 74"))
    SUPER_ULTRAWIDE = ("32:9", 3.40, 3.70, bytes.fromhex("EF F4 38 3C BC 74"))
    TRIPLE_WIDE = ("48:9", 5.15, 5.50, bytes.fromhex("EF D4 83 3C BC 74"))

    def __init__(
        self,
        label: str,
        minimum: float,
        maximum: float,
        fov_replacement: bytes,
    ) -> None:
        self.label = label
        self.minimum = minimum
        self.maximum = maximum
        self.fov_replacement = fov_replacement

    @classmethod
    def for_ratio(cls, ratio: float) -> AspectFamily:
        for family in cls:
            if family.minimum <= ratio <= family.maximum:
                return family
        supported = ", ".join(family.label for family in cls)
        raise UnsupportedResolutionError(
            f"Aspect ratio {ratio:.4f}:1 is unsupported. Supported families: {supported}."
        )


@dataclass(frozen=True, slots=True)
class Resolution:
    """A validated output resolution and its derived binary values."""

    width: int
    height: int

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("Resolution dimensions must be positive integers.")
        if self.width > 65_535 or self.height > 65_535:
            raise ValueError("Resolution dimensions must not exceed 65535.")
        AspectFamily.for_ratio(self.ratio)

    @classmethod
    def parse(cls, value: str) -> Resolution:
        match = _RESOLUTION_PATTERN.fullmatch(value)
        if match is None:
            raise ValueError(
                f"Invalid resolution {value!r}; expected WIDTHxHEIGHT, e.g. 3440x1440."
            )
        return cls(int(match.group("width")), int(match.group("height")))

    @property
    def ratio(self) -> float:
        return self.width / self.height

    @property
    def family(self) -> AspectFamily:
        return AspectFamily.for_ratio(self.ratio)

    @property
    def aspect_bytes(self) -> bytes:
        """Return the little-endian IEEE-754 single-precision aspect ratio."""
        return struct.pack("<f", self.ratio)

    def __str__(self) -> str:
        return f"{self.width}x{self.height}"


COMMON_RESOLUTIONS = (
    Resolution(2560, 1080),
    Resolution(3440, 1440),
    Resolution(3840, 1600),
    Resolution(3840, 1080),
    Resolution(5120, 1440),
    Resolution(5760, 1080),
    Resolution(7680, 1440),
)
