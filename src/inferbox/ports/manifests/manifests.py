from abc import ABC, abstractmethod

from inferbox.domain.models.manifest import ApplicationManifest


class ManifestNotFound(Exception):
    def __init__(self, application_id: str) -> None:
        self.application_id = application_id
        super().__init__(f"manifest not found: {application_id}")


class ManifestCatalog(ABC):
    """Loads declarative application manifests."""

    @abstractmethod
    def get(self, application_id: str) -> ApplicationManifest:
        """Return a manifest by id. Raises ManifestNotFound."""

    @abstractmethod
    def list_ids(self) -> list[str]:
        """Return known application ids."""
