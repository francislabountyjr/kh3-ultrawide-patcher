from __future__ import annotations

from pathlib import Path

import pytest

from kh3patch.cli import main
from kh3patch.profiles import Resolution


def test_status_command_reports_clean(
    clean_executable: Path, resolution: Resolution, capsys: object
) -> None:
    exit_code = main(["status", "--exe", str(clean_executable), "--resolution", str(resolution)])
    assert exit_code == 0
    # capsys is intentionally typed generically to avoid depending on pytest's private capture type.
    output = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "State:      clean" in output


def test_patch_and_restore_noninteractive(clean_executable: Path, capsys: object) -> None:
    patch_code = main(
        ["patch", "--exe", str(clean_executable), "--resolution", "3440x1440", "--yes"]
    )
    restore_code = main(["restore", "--exe", str(clean_executable), "--yes"])
    output = capsys.readouterr().out  # type: ignore[attr-defined]

    assert patch_code == 0
    assert restore_code == 0
    assert "Patched and verified" in output
    assert "Restored and verified" in output


def test_profiles_command(capsys: object) -> None:
    assert main(["profiles"]) == 0
    output = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "3440x1440" in output
    assert "8E E3 18 40" in output


def test_missing_executable_returns_domain_error(tmp_path: Path, capsys: object) -> None:
    assert main(["status", "--exe", str(tmp_path / "missing.exe")]) == 2
    error = capsys.readouterr().err  # type: ignore[attr-defined]
    assert "Executable not found" in error


def test_noninteractive_patch_requires_yes(
    clean_executable: Path, monkeypatch: pytest.MonkeyPatch, capsys: object
) -> None:
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    code = main(["patch", "--exe", str(clean_executable), "--resolution", "3440x1440"])
    error = capsys.readouterr().err  # type: ignore[attr-defined]
    assert code == 2
    assert "pass --yes" in error


def test_user_can_cancel_patch(
    clean_executable: Path, monkeypatch: pytest.MonkeyPatch, capsys: object
) -> None:
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _prompt: "n")
    code = main(["patch", "--exe", str(clean_executable), "--resolution", "3440x1440"])
    output = capsys.readouterr().out  # type: ignore[attr-defined]
    assert code == 0
    assert "Cancelled" in output


def test_unsupported_status_returns_two(
    clean_executable: Path, resolution: Resolution, capsys: object
) -> None:
    clean_executable.write_bytes(b"MZunsupported")
    code = main(["status", "--exe", str(clean_executable), "--resolution", str(resolution)])
    output = capsys.readouterr().out  # type: ignore[attr-defined]
    assert code == 2
    assert "State:      unsupported" in output
    assert "Signatures:" in output


def test_repeated_patch_reports_no_change(clean_executable: Path, capsys: object) -> None:
    arguments = [
        "patch",
        "--exe",
        str(clean_executable),
        "--resolution",
        "3440x1440",
        "--yes",
    ]
    assert main(arguments) == 0
    assert main(arguments) == 0
    output = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "Already patched" in output


def test_restore_reports_already_clean(clean_executable: Path, capsys: object) -> None:
    assert (
        main(
            [
                "patch",
                "--exe",
                str(clean_executable),
                "--resolution",
                "3440x1440",
                "--yes",
            ]
        )
        == 0
    )
    backup = clean_executable.with_name(clean_executable.name + ".kh3patch.bak")
    clean_executable.write_bytes(backup.read_bytes())
    assert main(["restore", "--exe", str(clean_executable), "--yes"]) == 0
    output = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "already clean" in output


def test_permission_error_has_windows_guidance(
    monkeypatch: pytest.MonkeyPatch, capsys: object
) -> None:
    def deny(_path: Path | None) -> Path:
        raise PermissionError("locked")

    monkeypatch.setattr("kh3patch.cli.discover_executable", deny)
    assert main(["status"]) == 3
    error = capsys.readouterr().err  # type: ignore[attr-defined]
    assert "Close the game" in error


def test_os_error_is_reported(monkeypatch: pytest.MonkeyPatch, capsys: object) -> None:
    def fail(_path: Path | None) -> Path:
        raise OSError("disk failure")

    monkeypatch.setattr("kh3patch.cli.discover_executable", fail)
    assert main(["status"]) == 3
    error = capsys.readouterr().err  # type: ignore[attr-defined]
    assert "operating-system failure" in error


def test_invalid_resolution_is_an_argument_error(capsys: object) -> None:
    with pytest.raises(SystemExit) as raised:
        main(["patch", "--resolution", "1920x1080"])
    assert raised.value.code == 2
    assert "unsupported" in capsys.readouterr().err  # type: ignore[attr-defined]
