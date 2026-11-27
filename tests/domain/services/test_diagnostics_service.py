from inferbox.domain.models.hardware import HardwareProfile
from inferbox.domain.services import diagnostics_service
from inferbox.ports.hardware import HardwareInspector


class FakeHardwareInspector(HardwareInspector):
    def __init__(self, profile: HardwareProfile) -> None:
        self._profile = profile

    def inspect(self) -> HardwareProfile:
        return self._profile


def test_run_doctor_returns_inspected_profile(sample_profile: HardwareProfile) -> None:
    report = diagnostics_service.run_doctor(FakeHardwareInspector(sample_profile))
    assert report.profile.cpu.model == "AMD Ryzen 5 3600XT 6-Core Processor"
    assert report.profile.gpus[0].architecture == "gfx1032"
    assert report.profile.gpus[0].vendor == "amd"
