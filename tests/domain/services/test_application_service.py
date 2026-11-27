import pytest

from inferbox.adaptors.outbound.manifests.filesystem_adaptor import (
    FilesystemManifestCatalog,
)
from inferbox.domain.errors import ApplicationNotInstalled
from inferbox.domain.models.application import (
    ApplicationRecord,
    ApplicationStatus,
    LaunchRequest,
    LaunchResult,
)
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
from inferbox.domain.services import application_service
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
        self.create_calls = 0

    def list(self) -> list[EnvironmentRecord]:
        return list(self._records.values())

    def get(self, application_id: str) -> EnvironmentRecord | None:
        return self._records.get(application_id)

    def create(self, plan: EnvironmentPlan) -> EnvironmentRecord:
        self.create_calls += 1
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

    def seed(self, record: EnvironmentRecord) -> None:
        self._records[record.application_id] = record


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


def _catalog() -> FilesystemManifestCatalog:
    return FilesystemManifestCatalog()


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


def _ready_env() -> EnvironmentRecord:
    now = utc_now_iso()
    return EnvironmentRecord(
        application_id="whisperx",
        application_name="WhisperX",
        backend="cuda",
        confidence=Confidence.SUPPORTED,
        python_version="3.12",
        path="/tmp/whisperx",
        python_executable="/tmp/whisperx/bin/python",
        status=EnvironmentStatus.READY,
        required_env={},
        packages_installed={"whisperx": ">=3.3.0"},
        created_at=now,
        updated_at=now,
    )


def test_install_creates_env_when_missing() -> None:
    environments = FakeEnvironmentManager()
    applications = FakeApplicationManager()
    record = application_service.install_application(
        "whisperx",
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=_catalog(),
        environments=environments,
        applications=applications,
    )
    assert record.status is ApplicationStatus.INSTALLED
    assert environments.create_calls == 1
    assert applications.get("whisperx") is not None


def test_install_reuses_ready_env() -> None:
    environments = FakeEnvironmentManager()
    environments.seed(_ready_env())
    applications = FakeApplicationManager()
    record = application_service.install_application(
        "whisperx",
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=_catalog(),
        environments=environments,
        applications=applications,
    )
    assert record.environment_path == "/tmp/whisperx"
    assert environments.create_calls == 0


def test_install_force_recreates_env() -> None:
    environments = FakeEnvironmentManager()
    environments.seed(_ready_env())
    applications = FakeApplicationManager()
    application_service.install_application(
        "whisperx",
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=_catalog(),
        environments=environments,
        applications=applications,
        force=True,
    )
    assert environments.create_calls == 1


def test_run_uses_console_script_and_args() -> None:
    environments = FakeEnvironmentManager()
    environments.seed(_ready_env())
    applications = FakeApplicationManager()
    result = application_service.run_application(
        "whisperx",
        ["audio.wav", "--language", "en"],
        catalog=_catalog(),
        environments=environments,
        applications=applications,
    )
    assert result.exit_code == 0
    launch = applications.launches[0]
    assert launch.executable == "/tmp/whisperx/bin/whisperx"
    assert launch.args == ["audio.wav", "--language", "en"]
    assert launch.path_prepend == ["/tmp/whisperx/bin"]
    assert launch.cwd is None
    assert applications.get("whisperx") is not None


def test_run_applies_pre_volta_compute_type_from_live_hardware() -> None:
    environments = FakeEnvironmentManager()
    environments.seed(_ready_env())
    applications = FakeApplicationManager()
    application_service.run_application(
        "whisperx",
        ["audio.wav"],
        catalog=_catalog(),
        environments=environments,
        applications=applications,
        inspector=FakeHardwareInspector(_nvidia_profile()),
    )
    assert applications.launches[0].args == [
        "--compute_type",
        "int8",
        "audio.wav",
    ]


def test_run_applies_verified_default_args_for_rocm() -> None:
    environments = FakeEnvironmentManager()
    now = utc_now_iso()
    environments.seed(
        EnvironmentRecord(
            application_id="whisperx",
            application_name="WhisperX",
            backend="rocm",
            confidence=Confidence.VERIFIED,
            python_version="3.12",
            path="/tmp/whisperx",
            python_executable="/tmp/whisperx/bin/python",
            status=EnvironmentStatus.READY,
            required_env={"HSA_OVERRIDE_GFX_VERSION": "10.3.0"},
            packages_installed={},
            verified_configuration_id="arch-linux-gfx1032-rocm",
            created_at=now,
            updated_at=now,
        )
    )
    applications = FakeApplicationManager()
    application_service.run_application(
        "whisperx",
        ["audio.mp3"],
        catalog=_catalog(),
        environments=environments,
        applications=applications,
    )
    assert applications.launches[0].args == ["--device", "cpu", "audio.mp3"]


def test_run_user_device_flag_overrides_verified_default() -> None:
    environments = FakeEnvironmentManager()
    now = utc_now_iso()
    environments.seed(
        EnvironmentRecord(
            application_id="whisperx",
            application_name="WhisperX",
            backend="rocm",
            confidence=Confidence.VERIFIED,
            python_version="3.12",
            path="/tmp/whisperx",
            python_executable="/tmp/whisperx/bin/python",
            status=EnvironmentStatus.READY,
            required_env={"HSA_OVERRIDE_GFX_VERSION": "10.3.0"},
            packages_installed={},
            verified_configuration_id="arch-linux-gfx1032-rocm",
            created_at=now,
            updated_at=now,
        )
    )
    applications = FakeApplicationManager()
    application_service.run_application(
        "whisperx",
        ["audio.mp3", "--device", "cuda"],
        catalog=_catalog(),
        environments=environments,
        applications=applications,
    )
    assert applications.launches[0].args == ["audio.mp3", "--device", "cuda"]


def test_uninstall_removes_app_and_env() -> None:
    environments = FakeEnvironmentManager()
    environments.seed(_ready_env())
    applications = FakeApplicationManager()
    application_service.install_application(
        "whisperx",
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=_catalog(),
        environments=environments,
        applications=applications,
    )
    application_service.uninstall_application(
        "whisperx",
        environments=environments,
        applications=applications,
    )
    assert applications.get("whisperx") is None
    assert environments.get("whisperx") is None


def test_uninstall_missing_raises() -> None:
    with pytest.raises(ApplicationNotInstalled):
        application_service.uninstall_application(
            "whisperx",
            environments=FakeEnvironmentManager(),
            applications=FakeApplicationManager(),
        )


def test_run_without_env_raises() -> None:
    with pytest.raises(ApplicationNotInstalled):
        application_service.run_application(
            "whisperx",
            [],
            catalog=_catalog(),
            environments=FakeEnvironmentManager(),
            applications=FakeApplicationManager(),
        )
