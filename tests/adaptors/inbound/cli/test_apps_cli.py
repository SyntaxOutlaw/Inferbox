from typer.testing import CliRunner

from inferbox.adaptors.inbound.cli import apps as apps_command
from inferbox.adaptors.inbound.cli.app import app
from inferbox.adaptors.outbound.manifests.filesystem_adaptor import (
    FilesystemManifestCatalog,
)
from inferbox.domain.models.application import (
    ApplicationRecord,
    LaunchRequest,
    LaunchResult,
)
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
from inferbox.ports.applications import ApplicationManager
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
            default_args=list(plan.default_args),
            created_at=now,
            updated_at=now,
            notes=list(plan.notes),
        )
        self._records[plan.application_id] = record
        return record

    def remove(self, application_id: str) -> None:
        self._records.pop(application_id, None)


class FakeApplicationManager(ApplicationManager):
    def __init__(self) -> None:
        self._records: dict[str, ApplicationRecord] = {}
        self.launches: list[LaunchRequest] = []

    def list(self) -> list[ApplicationRecord]:
        return list(self._records.values())

    def get(self, application_id: str) -> ApplicationRecord | None:
        return self._records.get(application_id)

    def save(self, record: ApplicationRecord) -> ApplicationRecord:
        self._records[record.application_id] = record
        return record

    def remove(self, application_id: str) -> None:
        self._records.pop(application_id, None)

    def launch(self, request: LaunchRequest) -> LaunchResult:
        self.launches.append(request)
        return LaunchResult(application_id=request.application_id, exit_code=0)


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


def test_execute_install_and_list(capsys) -> None:
    environments = FakeEnvironmentManager()
    applications = FakeApplicationManager()
    record = apps_command.execute_install(
        "whisperx",
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=FilesystemManifestCatalog(),
        environments=environments,
        applications=applications,
    )
    assert record.application_id == "whisperx"
    assert "WhisperX" in capsys.readouterr().out

    listed = apps_command.execute_list(applications=applications)
    assert len(listed) == 1
    assert "whisperx" in capsys.readouterr().out


def test_execute_run_passes_args() -> None:
    environments = FakeEnvironmentManager()
    applications = FakeApplicationManager()
    apps_command.execute_install(
        "whisperx",
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=FilesystemManifestCatalog(),
        environments=environments,
        applications=applications,
    )
    result = apps_command.execute_run(
        "whisperx",
        ["--help"],
        catalog=FilesystemManifestCatalog(),
        environments=environments,
        applications=applications,
    )
    assert result.exit_code == 0
    assert applications.launches[0].args == ["--compute_type", "int8", "--help"]


def test_execute_run_offers_install_when_missing() -> None:
    environments = FakeEnvironmentManager()
    applications = FakeApplicationManager()
    prompted: list[str] = []

    def confirm(application_id: str) -> bool:
        prompted.append(application_id)
        return True

    result = apps_command.execute_run(
        "whisperx",
        ["--help"],
        catalog=FilesystemManifestCatalog(),
        environments=environments,
        applications=applications,
        inspector=FakeHardwareInspector(_nvidia_profile()),
        confirm_install=confirm,
    )
    assert prompted == ["whisperx"]
    assert applications.get("whisperx") is not None
    assert result.exit_code == 0
    assert applications.launches[0].args == ["--compute_type", "int8", "--help"]


def test_execute_run_cancelled_install_reraises() -> None:
    from inferbox.domain.errors import ApplicationNotInstalled

    environments = FakeEnvironmentManager()
    applications = FakeApplicationManager()

    try:
        apps_command.execute_run(
            "whisperx",
            [],
            catalog=FilesystemManifestCatalog(),
            environments=environments,
            applications=applications,
            inspector=FakeHardwareInspector(_nvidia_profile()),
            confirm_install=lambda _app: False,
        )
        raise AssertionError("expected ApplicationNotInstalled")
    except ApplicationNotInstalled:
        assert applications.get("whisperx") is None


def test_help_lists_app_commands() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for command in ("install", "run", "list", "uninstall"):
        assert command in result.stdout
