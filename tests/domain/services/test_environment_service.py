from pathlib import Path

import pytest

from inferbox.adaptors.outbound.manifests.filesystem_adaptor import (
    FilesystemManifestCatalog,
)
from inferbox.domain.errors import (
    CompatibilityBlocked,
    EnvironmentExists,
    EnvironmentNotFound,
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
from inferbox.domain.services import environment_service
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
        self.created_plans: list[EnvironmentPlan] = []

    def list(self) -> list[EnvironmentRecord]:
        return list(self._records.values())

    def get(self, application_id: str) -> EnvironmentRecord | None:
        return self._records.get(application_id)

    def create(self, plan: EnvironmentPlan) -> EnvironmentRecord:
        self.created_plans.append(plan)
        now = utc_now_iso()
        record = EnvironmentRecord(
            application_id=plan.application_id,
            application_name=plan.application_name,
            backend=plan.backend,
            confidence=plan.confidence,
            python_version=plan.python_version,
            path=f"/tmp/inferbox-test/{plan.application_id}",
            python_executable=f"/tmp/inferbox-test/{plan.application_id}/bin/python",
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


def _catalog() -> FilesystemManifestCatalog:
    return FilesystemManifestCatalog(
        roots=[
            Path(__file__).resolve().parents[3]
            / "src"
            / "inferbox"
            / "manifests"
            / "applications"
        ]
    )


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


def _amd_verified_profile() -> HardwareProfile:
    return HardwareProfile(
        os=OsInfo(
            status=ProbeStatus.OK,
            system="Linux",
            distribution="Arch Linux",
            distribution_id="arch",
            architecture="x86_64",
        ),
        cpu=CpuInfo(status=ProbeStatus.OK, model="Test CPU", architecture="x86_64"),
        gpus=[
            GpuInfo(
                status=ProbeStatus.OK,
                vendor="amd",
                model="AMD Radeon RX 6600 XT",
                architecture="gfx1032",
                vram_bytes=8 * 1024**3,
            )
        ],
        memory=MemoryInfo(status=ProbeStatus.OK, total_bytes=32 * 1024**3),
        compute_runtimes=[
            ComputeRuntime(
                name="rocm",
                status=ProbeStatus.OK,
                version="10.1.0",
                path="/opt/rocm",
            )
        ],
        python_installs=[
            PythonInstall(
                status=ProbeStatus.OK,
                version="3.12.8",
                executable="/usr/bin/python3.12",
            )
        ],
    )


def test_create_whisperx_cuda_plan() -> None:
    manager = FakeEnvironmentManager()
    record = environment_service.create_environment(
        "whisperx",
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=_catalog(),
        manager=manager,
    )
    assert record.status is EnvironmentStatus.READY
    assert record.backend == "cuda"
    assert record.confidence is Confidence.SUPPORTED
    assert record.python_version == "3.13"
    assert "whisperx" in record.packages_installed
    plan = manager.created_plans[0]
    assert plan.torch_index_url == "https://download.pytorch.org/whl/cu126"
    assert plan.default_args == ["--compute_type", "int8"]
    assert any(tool.id == "ffmpeg" for tool in plan.tools)


def test_create_whisperx_verified_rocm_plan() -> None:
    manager = FakeEnvironmentManager()
    record = environment_service.create_environment(
        "whisperx",
        inspector=FakeHardwareInspector(_amd_verified_profile()),
        catalog=_catalog(),
        manager=manager,
    )
    assert record.backend == "rocm"
    assert record.confidence is Confidence.VERIFIED
    assert record.verified_configuration_id == "arch-linux-gfx1032-rocm"
    assert record.required_env["HSA_OVERRIDE_GFX_VERSION"] == "10.3.0"
    plan = manager.created_plans[0]
    assert plan.torch_index_url == "https://download.pytorch.org/whl/rocm6.3"
    assert plan.packages["torch"] == "==2.8.0"
    assert plan.packages["torchvision"] == "==0.23.0"
    assert plan.packages["torchaudio"] == "==2.8.0"
    assert plan.packages["whisperx"] == ">=3.3.0"


def test_create_rejects_duplicate_without_force() -> None:
    manager = FakeEnvironmentManager()
    environment_service.create_environment(
        "whisperx",
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=_catalog(),
        manager=manager,
    )
    with pytest.raises(EnvironmentExists):
        environment_service.create_environment(
            "whisperx",
            inspector=FakeHardwareInspector(_nvidia_profile()),
            catalog=_catalog(),
            manager=manager,
        )


def test_create_force_replaces_existing() -> None:
    manager = FakeEnvironmentManager()
    environment_service.create_environment(
        "whisperx",
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=_catalog(),
        manager=manager,
    )
    record = environment_service.create_environment(
        "whisperx",
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=_catalog(),
        manager=manager,
        force=True,
    )
    assert record.application_id == "whisperx"
    assert len(manager.created_plans) == 2


def test_list_inspect_remove() -> None:
    manager = FakeEnvironmentManager()
    environment_service.create_environment(
        "whisperx",
        inspector=FakeHardwareInspector(_nvidia_profile()),
        catalog=_catalog(),
        manager=manager,
    )
    assert len(environment_service.list_environments(manager)) == 1
    record = environment_service.inspect_environment("whisperx", manager=manager)
    assert record.application_id == "whisperx"
    environment_service.remove_environment("whisperx", manager=manager)
    assert environment_service.list_environments(manager) == []
    with pytest.raises(EnvironmentNotFound):
        environment_service.inspect_environment("whisperx", manager=manager)


def test_repair_missing_raises() -> None:
    with pytest.raises(EnvironmentNotFound):
        environment_service.repair_environment(
            "whisperx",
            inspector=FakeHardwareInspector(_nvidia_profile()),
            catalog=_catalog(),
            manager=FakeEnvironmentManager(),
        )


def test_plan_from_blocked_report_raises() -> None:
    from inferbox.domain.models.compatibility import (
        CompatibilityReport,
        OverallStatus,
    )

    manifest = _catalog().get("whisperx")
    report = CompatibilityReport(
        application_id="whisperx",
        application_name="WhisperX",
        overall_status=OverallStatus.BLOCKED,
        recommended=None,
        alternatives=[],
        findings=[],
        python_versions_required=list(manifest.runtime.versions),
        python_versions_detected=[],
        packages=dict(manifest.packages),
        sources=dict(manifest.sources),
    )
    with pytest.raises(CompatibilityBlocked):
        environment_service.plan_from_compatibility(report, manifest)
