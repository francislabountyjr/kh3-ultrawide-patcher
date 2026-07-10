from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from kh3patch.engine import ExecutableState, PatchEngine, analyze, sha256_bytes
from kh3patch.errors import BackupError, UnsupportedExecutableError
from kh3patch.profiles import Resolution
from kh3patch.signatures import patch_specs


def test_apply_and_restore_are_verified_and_reversible(
    clean_executable: Path, resolution: Resolution
) -> None:
    original = clean_executable.read_bytes()
    engine = PatchEngine(clean_executable)

    result = engine.apply(resolution)

    assert result.changed
    assert result.before_sha256 == sha256_bytes(original)
    assert result.after_sha256 == sha256_bytes(clean_executable.read_bytes())
    assert result.changed_bytes > 0
    assert engine.backup_path.read_bytes() == original
    assert engine.status().state is ExecutableState.PATCHED
    metadata = json.loads(engine.metadata_path.read_text(encoding="utf-8"))
    assert metadata["resolution_width"] == 3440
    assert metadata["original_sha256"] == result.before_sha256

    restored = engine.restore()

    assert restored.changed
    assert clean_executable.read_bytes() == original
    assert engine.status().state is ExecutableState.CLEAN
    assert engine.backup_path.exists()
    assert not engine.metadata_path.exists()


def test_apply_is_idempotent(clean_executable: Path, resolution: Resolution) -> None:
    engine = PatchEngine(clean_executable)
    first = engine.apply(resolution)
    second = engine.apply(resolution)

    assert first.changed
    assert not second.changed
    assert second.before_sha256 == second.after_sha256


def test_restore_clean_file_removes_stale_metadata(
    clean_executable: Path, resolution: Resolution
) -> None:
    engine = PatchEngine(clean_executable)
    engine.apply(resolution)
    backup = engine.backup_path.read_bytes()
    clean_executable.write_bytes(backup)

    result = engine.restore()

    assert not result.changed
    assert not engine.metadata_path.exists()


def test_refuses_duplicate_signature(clean_executable: Path, resolution: Resolution) -> None:
    duplicate = patch_specs(resolution)[0].original
    with clean_executable.open("ab") as stream:
        stream.write(duplicate)

    with pytest.raises(UnsupportedExecutableError, match="do not match"):
        PatchEngine(clean_executable).apply(resolution)


def test_refuses_partially_patched_executable(
    clean_executable: Path, resolution: Resolution
) -> None:
    data = clean_executable.read_bytes()
    spec = patch_specs(resolution)[0]
    clean_executable.write_bytes(data.replace(spec.original, spec.replacement, 1))

    with pytest.raises(UnsupportedExecutableError, match="partially patched"):
        PatchEngine(clean_executable).apply(resolution)


def test_refuses_backup_from_different_build(
    clean_executable: Path, resolution: Resolution
) -> None:
    engine = PatchEngine(clean_executable)
    engine.backup_path.write_bytes(b"MZwrong build")

    with pytest.raises(BackupError, match="different executable"):
        engine.apply(resolution)
    assert analyze(clean_executable.read_bytes(), resolution)[0] is ExecutableState.CLEAN


def test_refuses_restore_after_external_modification(
    clean_executable: Path, resolution: Resolution
) -> None:
    engine = PatchEngine(clean_executable)
    engine.apply(resolution)
    with clean_executable.open("ab") as stream:
        stream.write(b"external change")

    with pytest.raises(BackupError, match="changed after patching"):
        engine.restore()


def test_rejects_non_pe_file(tmp_path: Path, resolution: Resolution) -> None:
    path = tmp_path / "KINGDOM HEARTS III.exe"
    path.write_bytes(b"not a PE")

    with pytest.raises(UnsupportedExecutableError, match="not a Windows PE"):
        PatchEngine(path).apply(resolution)


def test_switching_profiles_requires_a_clean_executable(
    clean_executable: Path, resolution: Resolution
) -> None:
    engine = PatchEngine(clean_executable)
    engine.apply(resolution)

    with pytest.raises(UnsupportedExecutableError, match="do not match"):
        engine.apply(Resolution(2560, 1080))


def test_status_reports_unsupported_signature_set(
    clean_executable: Path, resolution: Resolution
) -> None:
    data = clean_executable.read_bytes()
    clean_executable.write_bytes(data.replace(patch_specs(resolution)[0].original, b"X" * 5, 1))

    report = PatchEngine(clean_executable).status(resolution)

    assert report.state is ExecutableState.UNSUPPORTED


def test_missing_executable_is_actionable(tmp_path: Path, resolution: Resolution) -> None:
    with pytest.raises(UnsupportedExecutableError, match="not found"):
        PatchEngine(tmp_path / "missing.exe").apply(resolution)


def test_restore_requires_metadata(clean_executable: Path) -> None:
    with pytest.raises(BackupError, match="metadata not found"):
        PatchEngine(clean_executable).restore()


def test_corrupt_metadata_is_rejected(clean_executable: Path, resolution: Resolution) -> None:
    engine = PatchEngine(clean_executable)
    engine.apply(resolution)
    engine.metadata_path.write_text("not json", encoding="utf-8")

    with pytest.raises(BackupError, match="Cannot read patch metadata"):
        engine.status()


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("schema_version", 99, "Unsupported metadata schema"),
        ("executable_size", "large", "wrong type"),
        ("original_sha256", "invalid", "invalid SHA-256"),
        ("executable_name", "other.exe", "differently named"),
        ("backup_name", "other.bak", "unexpected backup"),
    ],
)
def test_invalid_metadata_is_rejected(
    clean_executable: Path,
    resolution: Resolution,
    field: str,
    value: object,
    message: str,
) -> None:
    engine = PatchEngine(clean_executable)
    engine.apply(resolution)
    metadata = json.loads(engine.metadata_path.read_text(encoding="utf-8"))
    metadata[field] = value
    engine.metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(BackupError, match=message):
        engine.status()


def test_restore_refuses_corrupt_backup(clean_executable: Path, resolution: Resolution) -> None:
    engine = PatchEngine(clean_executable)
    engine.apply(resolution)
    engine.backup_path.write_bytes(b"MZcorrupt")

    with pytest.raises(BackupError, match="Backup hash"):
        engine.restore()


def test_metadata_write_failure_rolls_back_executable(
    clean_executable: Path, resolution: Resolution, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = clean_executable.read_bytes()
    engine = PatchEngine(clean_executable)
    atomic_write = engine._atomic_write

    def fail_metadata(path: Path, data: bytes) -> None:
        if path == engine.metadata_path:
            raise OSError("simulated metadata failure")
        atomic_write(path, data)

    monkeypatch.setattr(engine, "_atomic_write", fail_metadata)
    with pytest.raises(OSError, match="simulated"):
        engine.apply(resolution)

    assert clean_executable.read_bytes() == original
    assert not engine.metadata_path.exists()


def test_insufficient_disk_space_is_rejected(
    clean_executable: Path, resolution: Resolution, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "kh3patch.engine.shutil.disk_usage",
        lambda _path: SimpleNamespace(free=0),
    )

    with pytest.raises(BackupError, match="Insufficient free space"):
        PatchEngine(clean_executable).apply(resolution)


def test_existing_verified_backup_is_reused(clean_executable: Path, resolution: Resolution) -> None:
    engine = PatchEngine(clean_executable)
    original_backup = engine.apply(resolution).backup_path.read_bytes()
    engine.restore()

    result = engine.apply(resolution)

    assert result.changed
    assert engine.backup_path.read_bytes() == original_backup


def test_missing_backup_is_rejected_on_restore(
    clean_executable: Path, resolution: Resolution
) -> None:
    engine = PatchEngine(clean_executable)
    engine.apply(resolution)
    engine.backup_path.unlink()

    with pytest.raises(BackupError, match="Backup not found"):
        engine.restore()


def test_metadata_json_must_be_an_object(clean_executable: Path, resolution: Resolution) -> None:
    engine = PatchEngine(clean_executable)
    engine.apply(resolution)
    engine.metadata_path.write_text("[]", encoding="utf-8")

    with pytest.raises(BackupError, match="JSON object"):
        engine.status()


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("executable_size", 0, "invalid executable size"),
        ("resolution_width", 1920, "invalid resolution"),
        ("resolution_height", 1080, "invalid resolution"),
    ],
)
def test_metadata_value_ranges_are_validated(
    clean_executable: Path,
    resolution: Resolution,
    field: str,
    value: object,
    message: str,
) -> None:
    engine = PatchEngine(clean_executable)
    engine.apply(resolution)
    metadata = json.loads(engine.metadata_path.read_text(encoding="utf-8"))
    metadata[field] = value
    engine.metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(BackupError, match=message):
        engine.status()


def test_disk_capacity_check_tolerates_unavailable_metric(
    clean_executable: Path, resolution: Resolution, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unavailable(_path: Path) -> None:
        raise OSError("unavailable")

    monkeypatch.setattr("kh3patch.engine.shutil.disk_usage", unavailable)
    assert PatchEngine(clean_executable).apply(resolution).changed


def test_restore_rejects_backup_with_matching_forged_hash_but_bad_signatures(
    clean_executable: Path, resolution: Resolution
) -> None:
    engine = PatchEngine(clean_executable)
    engine.apply(resolution)
    corrupt = b"MZ" + (b"bad" * 100)
    engine.backup_path.write_bytes(corrupt)
    metadata = json.loads(engine.metadata_path.read_text(encoding="utf-8"))
    metadata["original_sha256"] = sha256_bytes(corrupt)
    engine.metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(BackupError, match="signatures failed"):
        engine.restore()
