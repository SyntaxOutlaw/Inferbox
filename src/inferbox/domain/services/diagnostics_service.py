from inferbox.domain.models.hardware import DoctorReport
from inferbox.ports.hardware import HardwareInspector


def run_doctor(inspector: HardwareInspector) -> DoctorReport:
    """Build a diagnostic report from a hardware inspection."""
    return DoctorReport(profile=inspector.inspect())
