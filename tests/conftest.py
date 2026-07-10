from __future__ import annotations

from pathlib import Path

import pytest

from kh3patch.profiles import Resolution
from kh3patch.signatures import patch_specs


@pytest.fixture
def resolution() -> Resolution:
    return Resolution(3440, 1440)


@pytest.fixture
def clean_executable(tmp_path: Path, resolution: Resolution) -> Path:
    executable = tmp_path / "KINGDOM HEARTS III.exe"
    payload = bytearray(b"MZ" + (b"\x00" * 257))
    for index, spec in enumerate(patch_specs(resolution)):
        payload.extend(bytes([0x90 + index]) * 31)
        payload.extend(spec.original)
        payload.extend(bytes([0x70 + index]) * 29)
    payload.extend(b"synthetic-test-fixture")
    executable.write_bytes(payload)
    return executable
