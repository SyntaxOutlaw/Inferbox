class InferboxError(Exception):
    """Base domain error."""


class UnsupportedPlatform(InferboxError):
    """Raised when Inferbox cannot run on this operating system yet."""


class ApplicationNotFound(InferboxError):
    """Raised when an application manifest cannot be found."""

    def __init__(self, application_id: str) -> None:
        self.application_id = application_id
        super().__init__(f"application not found: {application_id}")
