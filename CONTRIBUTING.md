# Contributing

Thank you for helping make KH3 ultrawide patching safer.

## Ground rules

- Never upload, commit, request, or redistribute a game executable or game assets.
- New signatures must be independently reproducible and include provenance.
- Safety checks may become stricter, but must not be bypassed for convenience.
- Keep the runtime dependency-free unless a dependency has a compelling security or reliability
  benefit.
- Add tests for success, refusal, and rollback behavior.

## Workflow

1. Open an issue describing the behavior or supported build.
2. Fork the repository and create a focused branch.
3. Install the development environment with `python -m pip install -e ".[dev]"`.
4. Make the smallest coherent change.
5. Run `ruff format`, `ruff check`, `mypy src tests`, and the full pytest command from the README.
6. Open a pull request using the repository template.

All checks must pass, test coverage must remain at or above 90%, and commits should not contain
generated executables.

See [Adding signatures](docs/adding-signatures.md) for build-support changes.
