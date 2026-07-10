"""Command-line interface for kh3patch."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from kh3patch.discovery import discover_executable
from kh3patch.display import detect_primary_resolution
from kh3patch.engine import ExecutableState, PatchEngine, StatusReport
from kh3patch.errors import PatcherError
from kh3patch.profiles import COMMON_RESOLUTIONS, Resolution
from kh3patch.version import __version__


def _resolution(value: str) -> Resolution:
    try:
        return Resolution.parse(value)
    except (ValueError, PatcherError) as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kh3patch",
        description="Safely apply and restore KINGDOM HEARTS III ultrawide fixes.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    status = subparsers.add_parser("status", help="Inspect the executable without changing it.")
    _add_executable_argument(status)
    status.add_argument("--resolution", type=_resolution, help="Expected WIDTHxHEIGHT profile.")

    patch = subparsers.add_parser("patch", help="Back up, patch, and verify the executable.")
    _add_executable_argument(patch)
    patch.add_argument(
        "--resolution",
        type=_resolution,
        help="Target WIDTHxHEIGHT; defaults to the Windows primary display.",
    )
    patch.add_argument("--yes", action="store_true", help="Skip the interactive confirmation.")

    restore = subparsers.add_parser("restore", help="Restore the verified clean backup.")
    _add_executable_argument(restore)
    restore.add_argument("--yes", action="store_true", help="Skip the interactive confirmation.")

    subparsers.add_parser("profiles", help="List common tested resolution profiles.")
    return parser


def _add_executable_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--exe",
        type=Path,
        help="Path to KINGDOM HEARTS III.exe; auto-discovered when omitted.",
    )


def _confirm(message: str, *, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        raise PatcherError("Confirmation requires an interactive terminal; pass --yes to continue.")
    answer = input(f"{message} [y/N] ").strip().casefold()
    return answer in {"y", "yes"}


def _print_status(report: StatusReport) -> None:
    print(f"Executable: {report.path}")
    print(f"State:      {report.state.value}")
    if report.resolution is not None:
        print(f"Resolution: {report.resolution} ({report.resolution.family.label})")
    print(f"SHA-256:    {report.sha256}")
    if report.state in {ExecutableState.MIXED, ExecutableState.UNSUPPORTED}:
        print("Signatures:")
        for match in report.matches:
            print(
                f"  {match.name}: original={len(match.original_offsets)}, "
                f"replacement={len(match.replacement_offsets)}"
            )


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "profiles":
            print("Common profiles (other resolutions in these aspect families are also accepted):")
            for resolution in COMMON_RESOLUTIONS:
                encoded = resolution.aspect_bytes.hex(" ").upper()
                print(f"  {resolution!s:>10}  {resolution.family.label:>4}  {encoded}")
            return 0

        executable = discover_executable(args.exe)
        engine = PatchEngine(executable)

        if args.command == "status":
            report = engine.status(args.resolution)
            _print_status(report)
            return 0 if report.state in {ExecutableState.CLEAN, ExecutableState.PATCHED} else 2

        if args.command == "patch":
            resolution = args.resolution or detect_primary_resolution()
            if not _confirm(
                f"Patch {executable} for {resolution} ({resolution.family.label})?",
                assume_yes=args.yes,
            ):
                print("Cancelled; no files were changed.")
                return 0
            result = engine.apply(resolution)
            if not result.changed:
                print(f"Already patched for {resolution}; no files were changed.")
                return 0
            print(f"Patched and verified: {result.path}")
            print(f"Resolution:           {result.resolution} ({result.resolution.family.label})")
            print(f"Changed bytes:        {result.changed_bytes}")
            print(f"Backup:               {result.backup_path}")
            print(f"SHA-256 before:       {result.before_sha256}")
            print(f"SHA-256 after:        {result.after_sha256}")
            return 0

        if args.command == "restore":
            if not _confirm(f"Restore the verified backup for {executable}?", assume_yes=args.yes):
                print("Cancelled; no files were changed.")
                return 0
            result = engine.restore()
            if result.changed:
                print(f"Restored and verified: {result.path}")
                print(f"Changed bytes:         {result.changed_bytes}")
            else:
                print("Executable was already clean; patch metadata was removed.")
            print(f"Clean SHA-256:         {result.after_sha256}")
            return 0

        parser.error(f"Unknown command: {args.command}")
    except PatcherError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except PermissionError as error:
        print(
            f"error: permission denied: {error}. Close the game and rerun from an "
            "elevated terminal.",
            file=sys.stderr,
        )
        return 3
    except OSError as error:
        print(f"error: operating-system failure: {error}", file=sys.stderr)
        return 3
    return 2
