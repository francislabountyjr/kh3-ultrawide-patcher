## Summary

Describe the user-visible change and why it is needed.

## Safety impact

- [ ] No game executables or assets are included.
- [ ] Signature cardinality and backup guarantees remain at least as strict.
- [ ] Success, refusal, rollback, and restore paths are tested where relevant.
- [ ] Compatibility claims are backed by evidence.

## Validation

- [ ] `ruff format --check .`
- [ ] `ruff check .`
- [ ] `mypy src tests`
- [ ] `pytest --cov=kh3patch --cov-report=term-missing`
- [ ] Documentation and changelog updated where needed.
