# Architecture and safety model

## Components

- `profiles.py` validates resolutions, assigns a known FOV family, and encodes the exact aspect
  ratio as a little-endian IEEE-754 float.
- `signatures.py` declares length-preserving original and replacement byte sequences.
- `engine.py` owns analysis, backup creation, atomic writes, verification, metadata, and restore.
- `discovery.py` finds Epic and Steam installations without recursively scanning disks.
- `display.py` reads the DPI-aware Windows primary-display dimensions.
- `cli.py` contains user interaction and maps domain failures to stable exit codes.

The library layer never prompts and can be embedded independently from the CLI.

## Executable state machine

For a selected profile, every signature is counted before a write:

| State | Original signatures | Replacement signatures | Mutation allowed |
|---|---:|---:|---|
| `clean` | Exactly one each | None | Patch |
| `patched` | None | Exactly one each | No-op |
| `mixed` | One original or replacement per operation | Mixed | Refuse |
| `unsupported` | Missing, duplicate, or unknown | Any | Refuse |

This cardinality rule prevents an ambiguous global replacement and detects many game updates and
third-party modifications.

## Patch transaction

1. Read the executable once and validate its `MZ` header.
2. Analyze all signatures and compute the source SHA-256.
3. Check space for both the backup and same-directory temporary file.
4. Exclusively create the backup; an existing non-identical backup is never overwritten.
5. Apply replacements to an in-memory copy and analyze the planned result.
6. Write and flush a same-directory temporary file, then atomically replace the executable.
7. Read the executable back and validate its state and SHA-256.
8. Atomically write metadata containing both hashes, resolution, backup name, and tool version.

If executable or metadata verification fails, the engine atomically reinstates the in-memory clean
image. Same-directory replacement avoids cross-volume rename semantics.

## Restore transaction

Restore requires all of the following:

- valid schema-checked metadata;
- the expected executable and backup filenames;
- a current executable hash matching the recorded patched hash;
- a backup hash matching the recorded original hash;
- patched signatures in the current file and clean signatures in the backup.

The backup is copied atomically and verified before metadata is removed. The backup remains in
place so restoration is not destructive.

## Trust boundaries

The tool treats the game executable, adjacent metadata, backup, storefront manifests, environment
variables, and CLI paths as untrusted input. It does not download code or signatures at runtime,
invoke a shell, request administrator privileges, or follow an online update channel.

The primary residual risks are power loss during initial exclusive backup creation, filesystem or
hardware corruption, and a future game build that coincidentally contains all exact signatures.
Hash checks and post-write analysis reduce but cannot eliminate these risks.
