from abc import ABC, abstractmethod

from inferbox.domain.models.application import (
    ApplicationRecord,
    LaunchRequest,
    LaunchResult,
)


class ApplicationLaunchError(Exception):
    """Raised by the application manager when a launch fails to start."""


class ApplicationManager(ABC):
    """Tracks installed applications and launches them."""

    @abstractmethod
    def list(self) -> list[ApplicationRecord]:
        """Return all installed applications."""

    @abstractmethod
    def get(self, application_id: str) -> ApplicationRecord | None:
        """Return one installed application, or None."""

    @abstractmethod
    def save(self, record: ApplicationRecord) -> ApplicationRecord:
        """Persist an installed-application record."""

    @abstractmethod
    def remove(self, application_id: str) -> None:
        """Forget an installed application. No-op if missing."""

    @abstractmethod
    def launch(self, request: LaunchRequest) -> LaunchResult:
        """Run the application process. Raises ApplicationLaunchError on start failure."""
