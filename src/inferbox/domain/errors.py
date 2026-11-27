class InferboxError(Exception):
    """Base domain error."""


class UnsupportedPlatform(InferboxError):
    """Raised when Inferbox cannot run on this operating system yet."""


class ApplicationNotFound(InferboxError):
    """Raised when an application manifest cannot be found."""

    def __init__(self, application_id: str) -> None:
        self.application_id = application_id
        super().__init__(f"application not found: {application_id}")


class CompatibilityBlocked(InferboxError):
    """Raised when compatibility resolution finds no workable plan."""

    def __init__(self, application_id: str, message: str) -> None:
        self.application_id = application_id
        super().__init__(message)


class EnvironmentExists(InferboxError):
    def __init__(self, application_id: str) -> None:
        self.application_id = application_id
        super().__init__(f"environment already exists: {application_id}")


class EnvironmentNotFound(InferboxError):
    def __init__(self, application_id: str) -> None:
        self.application_id = application_id
        super().__init__(f"environment not found: {application_id}")


class EnvironmentProvisionError(InferboxError):
    """Raised when provisioning or repairing an environment fails."""


class ApplicationNotInstalled(InferboxError):
    def __init__(self, application_id: str) -> None:
        self.application_id = application_id
        super().__init__(f"application not installed: {application_id}")


class ApplicationLaunchError(InferboxError):
    """Raised when an application cannot be launched."""

    def __init__(self, application_id: str, message: str) -> None:
        self.application_id = application_id
        super().__init__(message)
