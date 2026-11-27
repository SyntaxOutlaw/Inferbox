from abc import ABC, abstractmethod

from inferbox.domain.models.hardware import HardwareProfile


class HardwareInspectionError(Exception):
    """Raised when inspection cannot proceed at all."""


class HardwareInspector(ABC):
    """Probes the local machine for hardware and runtime facts."""

    @abstractmethod
    def inspect(self) -> HardwareProfile:
        """Return the best-effort hardware profile for this host.

        Individual probes may be partial or missing; only raise
        HardwareInspectionError when the inspection cannot run at all.
        """
