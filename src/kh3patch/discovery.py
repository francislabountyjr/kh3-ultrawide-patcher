"""Conservative Epic Games Store and Steam installation discovery."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable, Mapping
from pathlib import Path

from kh3patch.errors import DiscoveryError

EXECUTABLE_NAME = "KINGDOM HEARTS III.exe"
EXECUTABLE_RELATIVE = Path("KINGDOM HEARTS III") / "Binaries" / "Win64" / EXECUTABLE_NAME
STEAM_APP_ID = "2552450"


def discover_executable(
    explicit: Path | None = None,
    *,
    environment: Mapping[str, str] | None = None,
    cwd: Path | None = None,
    include_common_locations: bool = True,
) -> Path:
    """Return one unambiguous KH3 executable or raise an actionable error."""
    if explicit is not None:
        candidate = explicit.expanduser().resolve()
        if not candidate.is_file():
            raise DiscoveryError(f"Executable not found: {candidate}")
        return candidate

    env = os.environ if environment is None else environment
    start = Path.cwd() if cwd is None else cwd
    candidates: set[Path] = set()

    configured = env.get("KH3_EXE")
    if configured:
        _add_file(candidates, Path(configured).expanduser())

    _discover_near_working_directory(candidates, start)
    _discover_epic(candidates, env)
    _discover_steam(candidates, env)
    if include_common_locations:
        _discover_common_locations(candidates)

    ordered = sorted(candidates, key=lambda path: str(path).casefold())
    if len(ordered) == 1:
        return ordered[0]
    if not ordered:
        raise DiscoveryError(
            "KINGDOM HEARTS III.exe was not found. Pass --exe PATH or set the KH3_EXE "
            "environment variable."
        )
    rendered = "\n  - ".join(str(path) for path in ordered)
    raise DiscoveryError(
        f"Multiple installations were found; choose one with --exe:\n  - {rendered}"
    )


def _add_file(candidates: set[Path], path: Path) -> None:
    try:
        if path.is_file():
            candidates.add(path.resolve())
    except OSError:
        return


def _add_install_root(candidates: set[Path], root: Path) -> None:
    _add_file(candidates, root / EXECUTABLE_RELATIVE)


def _discover_near_working_directory(candidates: set[Path], cwd: Path) -> None:
    for directory in (cwd, *cwd.parents):
        _add_file(candidates, directory / EXECUTABLE_NAME)
        _add_install_root(candidates, directory)


def _discover_epic(candidates: set[Path], env: Mapping[str, str]) -> None:
    program_data = env.get("PROGRAMDATA")
    if not program_data:
        return
    manifests = Path(program_data) / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
    try:
        files = tuple(manifests.glob("*.item"))
    except OSError:
        return
    for manifest in files:
        try:
            payload = json.loads(manifest.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        install_location = payload.get("InstallLocation")
        display_name = str(payload.get("DisplayName", ""))
        if isinstance(install_location, str) and "kingdom hearts iii" in display_name.casefold():
            _add_install_root(candidates, Path(install_location))


def _discover_steam(candidates: set[Path], env: Mapping[str, str]) -> None:
    for steam_root in _steam_roots(env):
        for library in _steam_libraries(steam_root):
            manifest = library / "steamapps" / f"appmanifest_{STEAM_APP_ID}.acf"
            try:
                text = manifest.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            match = re.search(r'"installdir"\s+"([^"]+)"', text, re.IGNORECASE)
            if match is None:
                continue
            install = library / "steamapps" / "common" / match.group(1).replace("\\\\", "\\")
            _add_install_root(candidates, install)


def _steam_roots(env: Mapping[str, str]) -> tuple[Path, ...]:
    roots: set[Path] = set()
    for key in ("STEAM_PATH", "STEAM_INSTALL_PATH"):
        if env.get(key):
            roots.add(Path(env[key]))
    for key in ("PROGRAMFILES(X86)", "PROGRAMFILES"):
        if env.get(key):
            roots.add(Path(env[key]) / "Steam")

    if os.name == "nt":
        try:
            import winreg

            registry_api = vars(winreg)
            current_user = registry_api["HKEY_CURRENT_USER"]
            local_machine = registry_api["HKEY_LOCAL_MACHINE"]
            open_key = registry_api["OpenKey"]
            query_value = registry_api["QueryValueEx"]
            for hive, subkey, value_name in (
                (current_user, r"Software\Valve\Steam", "SteamPath"),
                (local_machine, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            ):
                try:
                    with open_key(hive, subkey) as registry_key:
                        value, _ = query_value(registry_key, value_name)
                    roots.add(Path(value))
                except OSError:
                    continue
        except ImportError:
            pass
    return tuple(roots)


def _steam_libraries(steam_root: Path) -> tuple[Path, ...]:
    libraries = {steam_root}
    library_file = steam_root / "steamapps" / "libraryfolders.vdf"
    try:
        text = library_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return tuple(libraries)
    for raw_path in re.findall(r'"path"\s+"([^"]+)"', text, re.IGNORECASE):
        libraries.add(Path(raw_path.replace("\\\\", "\\")))
    return tuple(libraries)


def _discover_common_locations(candidates: set[Path]) -> None:
    if os.name != "nt":
        return
    for root in _windows_drive_roots():
        for install in (
            root / "Epic Games" / "KH_3",
            root / "Program Files" / "Epic Games" / "KH_3",
        ):
            _add_install_root(candidates, install)


def _windows_drive_roots() -> Iterable[Path]:
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        root = Path(f"{letter}:\\")
        try:
            if root.exists():
                yield root
        except OSError:
            continue
