from abc import ABC, abstractmethod

from inferbox.domain.models.environment import EnvironmentPlan, EnvironmentRecord


class EnvironmentProvisionError(Exception):
    """Raised by the environment manager when provisioning fails."""


class EnvironmentManager(ABC):
    """Creates and tracks isolated application environments."""

    @abstractmethod
    def list(self) -> list[EnvironmentRecord]:
        """Return all known environments."""

    @abstractmethod
    def get(self, application_id: str) -> EnvironmentRecord | None:
        """Return one environment, or None."""

    @abstractmethod
    def create(self, plan: EnvironmentPlan) -> EnvironmentRecord:
        """Provision a new environment from a plan. Raises EnvironmentProvisionError."""

    @abstractmethod
    def remove(self, application_id: str) -> None:
        """Delete an environment and its files. No-op if missing."""
