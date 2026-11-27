from typer.testing import CliRunner

from inferbox.adaptors.inbound.cli.app import app
from inferbox.adaptors.inbound.cli.check import execute_check
from inferbox.adaptors.outbound.manifests.filesystem_adaptor import (
    FilesystemManifestCatalog,
)
from inferbox.domain.models.compatibility import OverallStatus
from inferbox.domain.models.hardware import (
    ComputeRuntime,
    CpuInfo,
    GpuInfo,
    HardwareProfile,
    MemoryInfo,
    OsInfo,
    ProbeStatus,
    PythonInstall,
)
from inferbox.ports.hardware import HardwareInspector


class FakeHardwareInspector(HardwareInspector):
    def __init__(self, profile: HardwareProfile) -> None:
        self._profile = profile

    def inspect(self) -> HardwareProfile:
        return self._profile


def _nvidia_profile() -> HardwareProfile:
    return HardwareProfile(
        os=OsInfo(
            status=ProbeStatus.OK,
            system="Linux",
            distribution="Arch Linux",
            architecture="x86_64",
        ),
        cpu=CpuInfo(status=ProbeStatus.OK, model="Test CPU", architecture="x86_64"),
        gpus=[
            GpuInfo(
                status=ProbeStatus.OK,
                vendor="nvidia",
                model="NVIDIA GeForce GTX 1060 6GB",
                architecture="sm_61",
                vram_bytes=6 * 1024**3,
            )
        ],
        memory=MemoryInfo(status=ProbeStatus.OK, total_bytes=32 * 1024**3),
        compute_runtimes=[
            ComputeRuntime(name="cuda", status=ProbeStatus.OK, version="driver 580")
        ],
        python_installs=[
            PythonInstall(
                status=ProbeStatus.OK,
                version="3.12.8",
                executable="/usr/bin/python3.12",
            )
        ],
    )


def test_execute_check_whisperx_json(capsys) -> None:
    catalog = FilesystemManifestCatalog()
    status = execute_check(
        "whisperx",
        as_json=True,
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=catalog,
    )
    assert status is OverallStatus.READY
    output = capsys.readouterr().out
    assert '"application_id": "whisperx"' in output
    assert '"backend": "cuda"' in output


def test_check_help_lists_command() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "check" in result.stdout


def test_check_unknown_application() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["check", "no-such-app"])
    assert result.exit_code == 2
    assert "application not found" in result.stdout + result.stderr
