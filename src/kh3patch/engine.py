"""Transactional patch, verification, and restoration engine."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from kh3patch.errors import BackupError, PatcherError, UnsupportedExecutableError, VerificationError
from kh3patch.profiles import COMMON_RESOLUTIONS, Resolution
from kh3patch.signatures import PatchSpec, patch_specs
from kh3patch.version import __version__


class ExecutableState(str, Enum):
    CLEAN = "clean"
    PATCHED = "patched"
    MIXED = "mixed"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True, slots=True)
class SignatureMatch:
    name: str
    original_offsets: tuple[int, ...]
    replacement_offsets: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class StatusReport:
    path: Path
    state: ExecutableState
    sha256: str
    resolution: Resolution | None
    matches: tuple[SignatureMatch, ...]


@dataclass(frozen=True, slots=True)
class OperationResult:
    path: Path
    resolution: Resolution
    before_sha256: str
    after_sha256: str
    changed_bytes: int
    backup_path: Path
    changed: bool


@dataclass(frozen=True, slots=True)
class PatchMetadata:
    schema_version: int
    tool_version: str
    patched_at: str
    executable_name: str
    executable_size: int
    resolution_width: int
    resolution_height: int
    original_sha256: str
    patched_sha256: str
    backup_name: str

    @property
    def resolution(self) -> Resolution:
        return Resolution(self.resolution_width, self.resolution_height)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> PatchMetadata:
        try:
            metadata = cls(**value)
        except (TypeError, ValueError) as error:
            raise BackupError(f"Patch metadata is invalid: {error}") from error
        if metadata.schema_version != 1:
            raise BackupError(
                f"Unsupported metadata schema {metadata.schema_version}; expected schema 1."
            )
        integer_fields = (
            metadata.schema_version,
            metadata.executable_size,
            metadata.resolution_width,
            metadata.resolution_height,
        )
        string_fields = (
            metadata.tool_version,
            metadata.patched_at,
            metadata.executable_name,
            metadata.original_sha256,
            metadata.patched_sha256,
            metadata.backup_name,
        )
        if any(type(item) is not int for item in integer_fields) or any(
            not isinstance(item, str) for item in string_fields
        ):
            raise BackupError("Patch metadata contains values of the wrong type.")
        if metadata.executable_size <= 0:
            raise BackupError("Patch metadata contains an invalid executable size.")
        if not all(
            re.fullmatch(r"[0-9A-F]{64}", digest)
            for digest in (metadata.original_sha256, metadata.patched_sha256)
        ):
            raise BackupError("Patch metadata contains an invalid SHA-256 digest.")
        try:
            _ = metadata.resolution
        except (ValueError, PatcherError) as error:
            raise BackupError(f"Patch metadata contains an invalid resolution: {error}") from error
        return metadata


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def find_offsets(data: bytes, needle: bytes) -> tuple[int, ...]:
    offsets: list[int] = []
    start = 0
    while True:
        offset = data.find(needle, start)
        if offset < 0:
            return tuple(offsets)
        offsets.append(offset)
        start = offset + 1


def analyze(
    data: bytes, resolution: Resolution
) -> tuple[ExecutableState, tuple[SignatureMatch, ...]]:
    matches = tuple(
        SignatureMatch(
            spec.name,
            find_offsets(data, spec.original),
            find_offsets(data, spec.replacement),
        )
        for spec in patch_specs(resolution)
    )

    if all(len(match.original_offsets) == 1 and not match.replacement_offsets for match in matches):
        state = ExecutableState.CLEAN
    elif all(
        not match.original_offsets and len(match.replacement_offsets) == 1 for match in matches
    ):
        state = ExecutableState.PATCHED
    elif all(
        len(match.original_offsets) + len(match.replacement_offsets) == 1 for match in matches
    ):
        state = ExecutableState.MIXED
    else:
        state = ExecutableState.UNSUPPORTED
    return state, matches


class PatchEngine:
    """Safely mutate one KH3 executable with verified, reversible writes."""

    def __init__(self, executable: Path) -> None:
        self.executable = executable.expanduser().resolve()
        self.backup_path = self.executable.with_name(self.executable.name + ".kh3patch.bak")
        self.metadata_path = self.executable.with_name(self.executable.name + ".kh3patch.json")

    def status(self, resolution: Resolution | None = None) -> StatusReport:
        data = self._read_executable()
        digest = sha256_bytes(data)

        metadata = self._load_metadata(required=False)
        if metadata is not None:
            resolution = metadata.resolution

        candidates = (resolution,) if resolution is not None else COMMON_RESOLUTIONS
        clean_report: StatusReport | None = None
        for candidate in candidates:
            state, matches = analyze(data, candidate)
            report = StatusReport(self.executable, state, digest, candidate, matches)
            if state is ExecutableState.PATCHED:
                return report
            if state is ExecutableState.CLEAN:
                clean_report = report
                break

        if clean_report is not None:
            return StatusReport(
                clean_report.path,
                clean_report.state,
                clean_report.sha256,
                None,
                clean_report.matches,
            )

        fallback = resolution or COMMON_RESOLUTIONS[0]
        state, matches = analyze(data, fallback)
        return StatusReport(self.executable, state, digest, resolution, matches)

    def apply(self, resolution: Resolution) -> OperationResult:
        original = self._read_executable()
        before_hash = sha256_bytes(original)
        state, matches = analyze(original, resolution)

        if state is ExecutableState.PATCHED:
            return OperationResult(
                self.executable,
                resolution,
                before_hash,
                before_hash,
                0,
                self.backup_path,
                False,
            )
        if state is not ExecutableState.CLEAN:
            self._raise_unsupported(state, matches)

        self._ensure_disk_capacity(len(original))
        self._ensure_backup(original, before_hash)
        updated = self._apply_specs(original, patch_specs(resolution), matches)
        after_hash = sha256_bytes(updated)
        changed_bytes = sum(left != right for left, right in zip(original, updated, strict=True))

        patched_state, _ = analyze(updated, resolution)
        if patched_state is not ExecutableState.PATCHED:
            raise VerificationError(
                "In-memory verification failed; the executable was not modified."
            )

        metadata = PatchMetadata(
            schema_version=1,
            tool_version=__version__,
            patched_at=datetime.now(timezone.utc).isoformat(),
            executable_name=self.executable.name,
            executable_size=len(original),
            resolution_width=resolution.width,
            resolution_height=resolution.height,
            original_sha256=before_hash,
            patched_sha256=after_hash,
            backup_name=self.backup_path.name,
        )

        try:
            self._atomic_write(self.executable, updated)
            written = self._read_executable()
            written_state, _ = analyze(written, resolution)
            if sha256_bytes(written) != after_hash or written_state is not ExecutableState.PATCHED:
                raise VerificationError("Post-write verification did not match the planned patch.")
            self._atomic_write(
                self.metadata_path,
                (json.dumps(asdict(metadata), indent=2, sort_keys=True) + "\n").encode("utf-8"),
            )
        except Exception:
            self._atomic_write(self.executable, original)
            self.metadata_path.unlink(missing_ok=True)
            raise

        return OperationResult(
            self.executable,
            resolution,
            before_hash,
            after_hash,
            changed_bytes,
            self.backup_path,
            True,
        )

    def restore(self) -> OperationResult:
        metadata = self._load_metadata(required=True)
        assert metadata is not None
        current = self._read_executable()
        current_hash = sha256_bytes(current)

        if not self.backup_path.is_file():
            raise BackupError(f"Backup not found: {self.backup_path}")
        backup = self.backup_path.read_bytes()
        backup_hash = sha256_bytes(backup)
        if backup_hash != metadata.original_sha256:
            raise BackupError(
                "Backup hash does not match the recorded clean executable; refusing restore."
            )
        if current_hash == backup_hash:
            self.metadata_path.unlink(missing_ok=True)
            return OperationResult(
                self.executable,
                metadata.resolution,
                current_hash,
                current_hash,
                0,
                self.backup_path,
                False,
            )
        if current_hash != metadata.patched_sha256:
            raise BackupError(
                "The executable changed after patching. Refusing to replace it with a potentially "
                "stale backup."
            )

        backup_state, _ = analyze(backup, metadata.resolution)
        current_state, _ = analyze(current, metadata.resolution)
        if (
            backup_state is not ExecutableState.CLEAN
            or current_state is not ExecutableState.PATCHED
        ):
            raise BackupError("Backup or patched executable signatures failed validation.")

        self._atomic_write(self.executable, backup)
        restored = self._read_executable()
        if sha256_bytes(restored) != backup_hash:
            self._atomic_write(self.executable, current)
            raise VerificationError(
                "Restore verification failed; the patched executable was reinstated."
            )
        self.metadata_path.unlink(missing_ok=True)

        changed_bytes = sum(left != right for left, right in zip(current, backup, strict=True))
        return OperationResult(
            self.executable,
            metadata.resolution,
            current_hash,
            backup_hash,
            changed_bytes,
            self.backup_path,
            True,
        )

    def _read_executable(self) -> bytes:
        if not self.executable.is_file():
            raise UnsupportedExecutableError(f"Executable not found: {self.executable}")
        try:
            data = self.executable.read_bytes()
        except OSError as error:
            raise UnsupportedExecutableError(f"Cannot read {self.executable}: {error}") from error
        if not data.startswith(b"MZ"):
            raise UnsupportedExecutableError(
                f"File is not a Windows PE executable: {self.executable}"
            )
        return data

    def _ensure_backup(self, original: bytes, expected_hash: str) -> None:
        if self.backup_path.exists():
            try:
                backup = self.backup_path.read_bytes()
            except OSError as error:
                raise BackupError(f"Cannot read existing backup: {error}") from error
            if sha256_bytes(backup) != expected_hash:
                raise BackupError(
                    f"Existing backup belongs to a different executable: {self.backup_path}"
                )
            return

        try:
            with self.backup_path.open("xb") as stream:
                stream.write(original)
                stream.flush()
                os.fsync(stream.fileno())
            shutil.copystat(self.executable, self.backup_path)
        except FileExistsError:
            raise BackupError(f"Backup appeared concurrently: {self.backup_path}") from None
        except OSError as error:
            self.backup_path.unlink(missing_ok=True)
            raise BackupError(f"Could not create backup: {error}") from error

        if sha256_bytes(self.backup_path.read_bytes()) != expected_hash:
            self.backup_path.unlink(missing_ok=True)
            raise BackupError("Backup verification failed; the executable was not modified.")

    def _ensure_disk_capacity(self, file_size: int) -> None:
        backup_size = 0 if self.backup_path.exists() else file_size
        required = file_size + backup_size + (16 * 1024 * 1024)
        try:
            free = shutil.disk_usage(self.executable.parent).free
        except OSError:
            return
        if free < required:
            raise BackupError(
                f"Insufficient free space. Need approximately {required / (1024**2):.0f} MiB."
            )

    def _load_metadata(self, *, required: bool) -> PatchMetadata | None:
        if not self.metadata_path.exists():
            if required:
                raise BackupError(f"Patch metadata not found: {self.metadata_path}")
            return None
        try:
            raw = json.loads(self.metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise BackupError(f"Cannot read patch metadata: {error}") from error
        if not isinstance(raw, dict):
            raise BackupError("Patch metadata must contain a JSON object.")
        metadata = PatchMetadata.from_dict(raw)
        if metadata.executable_name != self.executable.name:
            raise BackupError("Patch metadata belongs to a differently named executable.")
        if metadata.backup_name != self.backup_path.name:
            raise BackupError("Patch metadata references an unexpected backup path.")
        return metadata

    @staticmethod
    def _apply_specs(
        original: bytes,
        specs: tuple[PatchSpec, ...],
        matches: tuple[SignatureMatch, ...],
    ) -> bytes:
        updated = bytearray(original)
        for spec, match in zip(specs, matches, strict=True):
            offset = match.original_offsets[0]
            if original[offset : offset + len(spec.original)] != spec.original:
                raise VerificationError(f"Signature moved before patching: {spec.name}")
            updated[offset : offset + len(spec.original)] = spec.replacement
        return bytes(updated)

    @staticmethod
    def _raise_unsupported(
        state: ExecutableState,
        matches: tuple[SignatureMatch, ...],
    ) -> None:
        details = "; ".join(
            f"{match.name}: original={len(match.original_offsets)}, "
            f"replacement={len(match.replacement_offsets)}"
            for match in matches
        )
        if state is ExecutableState.MIXED:
            message = (
                "Executable is partially patched; refusing to make its state less predictable."
            )
        else:
            message = "Executable signatures do not match the supported Epic/Steam patterns."
        raise UnsupportedExecutableError(f"{message} {details}")

    @staticmethod
    def _atomic_write(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        mode = path.stat().st_mode if path.exists() else 0o600
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temporary, mode)
            os.replace(temporary, path)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
