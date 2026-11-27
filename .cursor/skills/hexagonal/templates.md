# Inferbox hexagonal templates

Copy these shapes. Swap the names; keep the structure.

---

## A. Port (`ports/hardware/{models.py,hardware.py}`)

```python
from abc import ABC, abstractmethod

from inferbox.domain.models.hardware import HardwareProfile


class HardwareInspectionError(Exception):
    """Raised when inspection cannot proceed at all."""


class HardwareInspector(ABC):
    """Probes the local machine for hardware and runtime facts."""

    @abstractmethod
    def inspect(self) -> HardwareProfile:
        """Return the best-effort hardware profile for this host."""
```

- Errors live with the port so services can catch them without knowing the platform.
- Prefer domain models when the DTO *is* the product.

## B. Outbound adaptor (`adaptors/outbound/hardware/linux_adaptor.py`)

```python
from inferbox.domain.models.hardware import HardwareProfile
from inferbox.ports.hardware import HardwareInspector


class LinuxHardwareInspector(HardwareInspector):
    def inspect(self) -> HardwareProfile:
        return HardwareProfile(
            # read /proc, sysfs, optional tools — map into DTOs
        )
```

- Missing tools → `None` / partial fields, not a hard failure of the whole profile.
- Keep helpers private on the adaptor or module-local; do not leak them to domain.

## C. Dependencies (`adaptors/inbound/dependencies.py`)

```python
import sys

from inferbox.adaptors.outbound.hardware.linux_adaptor import LinuxHardwareInspector
from inferbox.ports.hardware import HardwareInspector


def get_hardware_inspector() -> HardwareInspector:
    if sys.platform.startswith("linux"):
        return LinuxHardwareInspector()
    raise RuntimeError(f"unsupported platform: {sys.platform}")
```

- Typed as the port. Swapping a platform is this one return.

## D. Service (`domain/services/diagnostics_service.py`)

```python
from inferbox.domain.models.hardware import DoctorReport
from inferbox.ports.hardware import HardwareInspector


def run_doctor(inspector: HardwareInspector) -> DoctorReport:
    return DoctorReport(profile=inspector.inspect())
```

- Plain function. Ports as arguments. No host I/O.

## E. CLI (`adaptors/inbound/cli/doctor.py`)

```python
import typer

from inferbox.adaptors.inbound.dependencies import get_hardware_inspector
from inferbox.domain.services import diagnostics_service


def register(app: typer.Typer) -> None:
    @app.command("doctor")
    def doctor(as_json: bool = typer.Option(False, "--json")) -> None:
        report = diagnostics_service.run_doctor(get_hardware_inspector())
        # render with Rich or JSON
```

## F. Service test with a fake port

```python
from inferbox.domain.models.hardware import HardwareProfile
from inferbox.domain.services import diagnostics_service
from inferbox.ports.hardware import HardwareInspector


class FakeHardwareInspector(HardwareInspector):
    def __init__(self, profile: HardwareProfile) -> None:
        self._profile = profile

    def inspect(self) -> HardwareProfile:
        return self._profile


def test_run_doctor_returns_profile() -> None:
    profile = HardwareProfile(...)
    report = diagnostics_service.run_doctor(FakeHardwareInspector(profile))
    assert report.profile == profile
```
