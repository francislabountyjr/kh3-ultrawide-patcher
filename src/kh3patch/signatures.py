"""Declarative binary signatures for supported KH3 builds."""

from __future__ import annotations

from dataclasses import dataclass

from kh3patch.profiles import Resolution


def _hex(value: str) -> bytes:
    return bytes.fromhex(value)


@dataclass(frozen=True, slots=True)
class PatchSpec:
    """One exact, length-preserving binary replacement."""

    name: str
    original: bytes
    replacement: bytes

    def __post_init__(self) -> None:
        if not self.original or len(self.original) != len(self.replacement):
            raise ValueError("Patch signatures must be non-empty and length-preserving.")


def patch_specs(resolution: Resolution) -> tuple[PatchSpec, ...]:
    """Build all required replacements for a target resolution."""
    aspect = resolution.aspect_bytes
    return (
        PatchSpec(
            "custom pillarbox",
            _hex("AC 8B E3 3F 39"),
            aspect + _hex("39"),
        ),
        PatchSpec(
            "engine pillarbox (C7 80 / +0x428)",
            _hex("C7 80 28 04 00 00 3B 8E E3 3F"),
            _hex("C7 80 28 04 00 00") + aspect,
        ),
        PatchSpec(
            "engine pillarbox (C7 83 / +0x408)",
            _hex("C7 83 08 04 00 00 3B 8E E3 3F"),
            _hex("C7 83 08 04 00 00") + aspect,
        ),
        PatchSpec(
            "engine pillarbox (C7 83 / +0x428)",
            _hex("C7 83 28 04 00 00 3B 8E E3 3F"),
            _hex("C7 83 28 04 00 00") + aspect,
        ),
        PatchSpec(
            "UI and FMV stretching",
            _hex("F3 0F 5E C8 F3 0F 10 35 EE 58 13 04"),
            _hex("F3 0F 5E C8 F3 0F 10 35 F2 58 13 04"),
        ),
        PatchSpec(
            f"{resolution.family.label} field of view",
            _hex("35 FA 0E 3C BC 74"),
            resolution.family.fov_replacement,
        ),
    )
