class InferboxError(Exception):
    """Base domain error."""


class UnsupportedPlatform(InferboxError):
    """Raised when Inferbox cannot run on this operating system yet."""
