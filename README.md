# KH3 Ultrawide Patcher

[![CI](https://github.com/francislabountyjr/kh3-ultrawide-patcher/actions/workflows/ci.yml/badge.svg)](https://github.com/francislabountyjr/kh3-ultrawide-patcher/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

A safe, reversible command-line patcher for ultrawide, super-ultrawide, and triple-monitor
support in **KINGDOM HEARTS III on PC**.

No hex editor is required. The patcher discovers the game, calculates the exact aspect-ratio
value for the requested resolution, verifies every byte signature, creates a clean backup, and
checks the final executable before reporting success.

> [!IMPORTANT]
> Close the game before patching. Game updates and storefront file verification can replace the
> patched executable. Run `kh3patch status` after an update before applying the patch again.

## Quick start

### Portable Windows executable

Download `kh3patch.exe` from the [latest release](https://github.com/francislabountyjr/kh3-ultrawide-patcher/releases/latest),
open PowerShell in the download directory, and run:

```powershell
.\kh3patch.exe status
.\kh3patch.exe patch --resolution 3440x1440
```

The `--resolution` option may be omitted to use the Windows primary display. Add `--yes` for
unattended use.

### Python installation

Python 3.10 or newer is required:

```powershell
py -m pip install kh3-ultrawide-patcher
kh3patch status
kh3patch patch --resolution 3440x1440
```

Until a package is published, install directly from the repository:

```powershell
py -m pip install "git+https://github.com/francislabountyjr/kh3-ultrawide-patcher.git"
```

## Commands

```text
kh3patch status  [--exe PATH] [--resolution WIDTHxHEIGHT]
kh3patch patch   [--exe PATH] [--resolution WIDTHxHEIGHT] [--yes]
kh3patch restore [--exe PATH] [--yes]
kh3patch profiles
```

- `status` is read-only and reports `clean`, `patched`, `mixed`, or `unsupported`.
- `patch` creates a verified `.kh3patch.bak` before changing the executable.
- `restore` only uses a backup whose SHA-256 hash matches the patch metadata.
- `profiles` displays common resolutions and their encoded aspect-ratio values.

If auto-discovery does not find the right installation, provide the executable explicitly:

```powershell
kh3patch patch `
  --exe "D:\Epic Games\KH_3\KINGDOM HEARTS III\Binaries\Win64\KINGDOM HEARTS III.exe" `
  --resolution 3440x1440
```

You can also set `KH3_EXE` to the full executable path.

## Supported resolutions

Any resolution within one of the validated aspect-ratio families is accepted. The aspect value is
calculated from the exact width and height.

| Family | Common resolutions | FOV profile |
|---|---|---|
| 21:9 | 2560×1080, 3440×1440, 3840×1600 | Ultrawide |
| 32:9 | 3840×1080, 5120×1440 | Super-ultrawide |
| 48:9 | 5760×1080, 7680×1440 | Triple-monitor |

The patch includes the pillarbox, engine pillarbox, UI/FMV stretching, and family-specific FOV
changes documented by the PC gaming community. Aspect encodings follow the
[WSGF common hex values](https://www.wsgf.org/article/common-hex-values).

## Safety model

Patching a game executable deserves stronger guarantees than blind search-and-replace:

1. The target must be a Windows PE file.
2. Every original signature must occur exactly once.
3. No target replacement may already be present.
4. A byte-identical backup is created and verified before modification.
5. The patched image is built and validated in memory.
6. The executable is replaced atomically, then read back and verified.
7. Metadata binds the clean and patched files by SHA-256 for safe restoration.
8. Any failed post-write check triggers an automatic rollback.

Unknown, updated, duplicated, or partially modified signature sets are rejected. There is no
`--force` escape hatch by design.

See [Architecture](docs/architecture.md) for the implementation details and threat model.

## Storefront and build compatibility

The patcher can discover Epic Games Store and Steam installations. Compatibility is determined by
the executable's complete signature set.

The current signatures are verified against the Epic Games Store executable. Steam builds are
accepted only if all six exact signatures match; otherwise the tool exits without modifying the
file. Please attach the read-only `status` output when requesting support for another build. Never
upload or share the game executable.

## Recovery

Normal restoration is:

```powershell
kh3patch restore
```

The clean backup is intentionally retained after restoration. If metadata is lost, inspect the
`.kh3patch.bak` file before manually copying it; the automated restore command will refuse an
unbound backup. Storefront “verify files” functionality can also restore the official executable.

## Development

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
ruff format --check .
ruff check .
mypy src tests
pytest --cov=kh3patch --cov-report=term-missing
```

The test suite uses synthetic byte fixtures. No copyrighted game files are included or required.
See [CONTRIBUTING.md](CONTRIBUTING.md) before submitting a change.

## Disclaimer

This is an unofficial community project. It is not affiliated with or endorsed by Square Enix,
Disney, Epic Games, Valve, PCGamingWiki, or WSGF. KINGDOM HEARTS and related names are trademarks
of their respective owners. This repository distributes patching logic only, never game assets or
executables. Use it at your own risk.
