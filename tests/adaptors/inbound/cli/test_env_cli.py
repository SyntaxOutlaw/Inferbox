import pytest
from typer.testing import CliRunner

from inferbox.adaptors.inbound.cli import env as env_command
from inferbox.adaptors.inbound.cli.app import app
from inferbox.adaptors.outbound.manifests.filesystem_adaptor import (
    FilesystemManifestCatalog,
)
from inferbox.domain.errors import EnvironmentExists, EnvironmentNotFound
from inferbox.domain.models.compatibility import Confidence
from inferbox.domain.models.environment import (
    EnvironmentPlan,
    EnvironmentRecord,
    EnvironmentStatus,
    utc_now_iso,
)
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
from inferbox.ports.environments import EnvironmentManager
from inferbox.ports.hardware import HardwareInspector


class FakeHardwareInspector(HardwareInspector):
    def __init__(self, profile: HardwareProfile) -> None:
        self._profile = profile

    def inspect(self) -> HardwareProfile:
        return self._profile


class FakeEnvironmentManager(EnvironmentManager):
    def __init__(self) -> None:
        self._records: dict[str, EnvironmentRecord] = {}

    def list(self) -> list[EnvironmentRecord]:
        return list(self._records.values())

    def get(self, application_id: str) -> EnvironmentRecord | None:
        return self._records.get(application_id)

    def create(self, plan: EnvironmentPlan) -> EnvironmentRecord:
        now = utc_now_iso()
        record = EnvironmentRecord(
            application_id=plan.application_id,
            application_name=plan.application_name,
            backend=plan.backend,
            confidence=plan.confidence,
            python_version=plan.python_version,
            path=f"/tmp/{plan.application_id}",
            python_executable=f"/tmp/{plan.application_id}/bin/python",
            status=EnvironmentStatus.READY,
            required_env=dict(plan.required_env),
            packages_installed=dict(plan.packages),
            verified_configuration_id=plan.verified_configuration_id,
            created_at=now,
            updated_at=now,
            notes=list(plan.notes),
        )
        self._records[plan.application_id] = record
        return record

    def remove(self, application_id: str) -> None:
        self._records.pop(application_id, None)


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


def test_execute_list_empty(capsys) -> None:
    records = env_command.execute_list(manager=FakeEnvironmentManager())
    assert records == []
    assert "No environments" in capsys.readouterr().out


def test_execute_create_and_inspect(capsys) -> None:
    manager = FakeEnvironmentManager()
    record = env_command.execute_create(
        "whisperx",
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=FilesystemManifestCatalog(),
        manager=manager,
    )
    assert record.backend == "cuda"
    assert record.confidence is Confidence.SUPPORTED
    output = capsys.readouterr().out
    assert "WhisperX" in output
    assert "cuda" in output

    inspected = env_command.execute_inspect("whisperx", manager=manager)
    assert inspected.application_id == "whisperx"


def test_execute_create_duplicate_raises() -> None:
    manager = FakeEnvironmentManager()
    env_command.execute_create(
        "whisperx",
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=FilesystemManifestCatalog(),
        manager=manager,
    )
    with pytest.raises(EnvironmentExists):
        env_command.execute_create(
            "whisperx",
            inspector=FakeHardwareInspector(_nvidia_profile()),
            catalog=FilesystemManifestCatalog(),
            manager=manager,
        )


def test_execute_remove_and_missing_inspect() -> None:
    manager = FakeEnvironmentManager()
    env_command.execute_create(
        "whisperx",
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=FilesystemManifestCatalog(),
        manager=manager,
    )
    env_command.execute_remove("whisperx", manager=manager)
    with pytest.raises(EnvironmentNotFound):
        env_command.execute_inspect("whisperx", manager=manager)


def test_env_help_lists_subcommands() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "env" in result.stdout

    result = runner.invoke(app, ["env", "--help"])
    assert result.exit_code == 0
    for command in ("list", "create", "inspect", "remove", "repair"):
        assert command in result.stdout
