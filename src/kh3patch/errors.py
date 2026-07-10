"""Domain errors surfaced by the command-line interface."""


class PatcherError(Exception):
    """Base class for expected, user-actionable failures."""


class DiscoveryError(PatcherError):
    """Raised when a unique game executable cannot be discovered."""


class UnsupportedResolutionError(PatcherError):
    """Raised when a resolution is outside the supported aspect-ratio families."""


class UnsupportedExecutableError(PatcherError):
    """Raised when byte signatures do not identify a supported executable."""


class BackupError(PatcherError):
    """Raised when a trustworthy backup cannot be created or used."""


class VerificationError(PatcherError):
    """Raised when post-write verification fails."""
