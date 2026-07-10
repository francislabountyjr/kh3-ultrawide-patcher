from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from kh3patch.discovery import (
    EXECUTABLE_RELATIVE,
    _steam_libraries,
    _steam_roots,
    _windows_drive_roots,
    discover_executable,
)
from kh3patch.errors import DiscoveryError


def _create_executable(install_root: Path) -> Path:
    executable = install_root / EXECUTABLE_RELATIVE
    executable.parent.mkdir(parents=True)
    executable.write_bytes(b"MZfixture")
    return executable.resolve()


def test_explicit_path_takes_precedence(tmp_path: Path) -> None:
    executable = tmp_path / "game.exe"
    executable.write_bytes(b"MZ")
    assert discover_executable(executable) == executable.resolve()


def test_environment_variable_discovery(tmp_path: Path) -> None:
    executable = tmp_path / "game.exe"
    executable.write_bytes(b"MZ")
    assert (
        discover_executable(
            environment={"KH3_EXE": str(executable)},
            cwd=tmp_path / "none",
            include_common_locations=False,
        )
        == executable.resolve()
    )


def test_epic_manifest_discovery(tmp_path: Path) -> None:
    program_data = tmp_path / "ProgramData"
    install = tmp_path / "Epic" / "KH_3"
    executable = _create_executable(install)
    manifests = program_data / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
    manifests.mkdir(parents=True)
    (manifests / "kh3.item").write_text(
        json.dumps(
            {"DisplayName": "KINGDOM HEARTS III + Re Mind", "InstallLocation": str(install)}
        ),
        encoding="utf-8",
    )

    found = discover_executable(
        environment={"PROGRAMDATA": str(program_data)},
        cwd=tmp_path / "none",
        include_common_locations=False,
    )
    assert found == executable


def test_steam_manifest_discovery(tmp_path: Path) -> None:
    steam = tmp_path / "Steam"
    library = tmp_path / "Games"
    executable = _create_executable(library / "steamapps" / "common" / "KH3")
    (steam / "steamapps").mkdir(parents=True)
    (steam / "steamapps" / "libraryfolders.vdf").write_text(
        f'"libraryfolders" {{ "0" {{ "path" "{library}" }} }}', encoding="utf-8"
    )
    manifest = library / "steamapps" / "appmanifest_2552450.acf"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text('"AppState" { "installdir" "KH3" }', encoding="utf-8")

    found = discover_executable(
        environment={"STEAM_PATH": str(steam)},
        cwd=tmp_path / "none",
        include_common_locations=False,
    )
    assert found == executable


def test_no_installation_has_actionable_error(tmp_path: Path) -> None:
    with pytest.raises(DiscoveryError, match="--exe PATH"):
        discover_executable(environment={}, cwd=tmp_path, include_common_locations=False)


def test_missing_explicit_path_is_actionable(tmp_path: Path) -> None:
    with pytest.raises(DiscoveryError, match="Executable not found"):
        discover_executable(tmp_path / "missing.exe")


def test_discovers_executable_near_working_directory(tmp_path: Path) -> None:
    executable = _create_executable(tmp_path)
    found = discover_executable(
        environment={},
        cwd=executable.parent,
        include_common_locations=False,
    )
    assert found == executable


def test_multiple_installations_require_explicit_selection(tmp_path: Path) -> None:
    first = tmp_path / "first.exe"
    first.write_bytes(b"MZ")
    environment = {"KH3_EXE": str(first)}
    game = _create_executable(tmp_path / "install")

    with pytest.raises(DiscoveryError, match="Multiple installations"):
        discover_executable(
            environment=environment,
            cwd=game.parent,
            include_common_locations=False,
        )


def test_malformed_epic_manifests_are_ignored(tmp_path: Path) -> None:
    program_data = tmp_path / "ProgramData"
    manifests = program_data / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
    manifests.mkdir(parents=True)
    (manifests / "broken.item").write_text("not json", encoding="utf-8")
    (manifests / "array.item").write_text("[]", encoding="utf-8")
    (manifests / "other.item").write_text(
        json.dumps({"DisplayName": "Another Game", "InstallLocation": str(tmp_path)}),
        encoding="utf-8",
    )

    with pytest.raises(DiscoveryError, match="was not found"):
        discover_executable(
            environment={"PROGRAMDATA": str(program_data)},
            cwd=tmp_path / "none",
            include_common_locations=False,
        )


def test_steam_helpers_handle_environment_and_missing_library_file(tmp_path: Path) -> None:
    roots = _steam_roots(
        {
            "STEAM_PATH": str(tmp_path / "SteamA"),
            "STEAM_INSTALL_PATH": str(tmp_path / "SteamB"),
            "PROGRAMFILES": str(tmp_path / "Programs"),
        }
    )
    assert tmp_path / "SteamA" in roots
    assert tmp_path / "SteamB" in roots
    assert _steam_libraries(tmp_path / "missing") == (tmp_path / "missing",)


def test_windows_drive_enumerator_returns_existing_drives() -> None:
    if os.name != "nt":
        pytest.skip("Windows drive enumeration is platform-specific")
    assert any(root.exists() for root in _windows_drive_roots())
