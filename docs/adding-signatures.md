# Adding or updating signatures

Signature changes affect user executables and require a deliberately high evidence bar.

## Required evidence

An issue or pull request must identify:

- storefront and public game version;
- SHA-256 of the clean executable (a hash is safe; the executable is not);
- source and rationale for every replacement;
- occurrence counts for every original and replacement sequence;
- successful patch, game-launch, cutscene, gameplay, and restore testing;
- at least one independent confirmation when supporting a new storefront build.

Never upload the executable or include copyrighted game content beyond the minimal byte context
required to identify a patch location.

## Implementation checklist

1. Prefer stable surrounding instruction bytes over short floating-point literals.
2. Keep replacements length-preserving.
3. Require each signature exactly once.
4. Add synthetic fixtures for clean, patched, mixed, missing, and duplicate states.
5. Test rollback and restoration.
6. Document compatibility without claiming unverified storefront support.
7. Update the changelog.

If one build needs different instruction context, introduce an explicit signature-set abstraction.
Do not weaken matching for every build or add a force flag.
