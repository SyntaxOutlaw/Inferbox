from pathlib import Path

from inferbox.adaptors.outbound.manifests.filesystem_adaptor import (
    FilesystemManifestCatalog,
)
from inferbox.domain.models.compatibility import Confidence, OverallStatus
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
from inferbox.domain.services import compatibility_service


def _base_profile(**kwargs) -> HardwareProfile:
    profile = HardwareProfile(
        os=OsInfo(
            status=ProbeStatus.OK,
            system="Linux",
            distribution="Arch Linux",
            architecture="x86_64",
        ),
        cpu=CpuInfo(
            status=ProbeStatus.OK,
            model="Test CPU",
            cores_logical=8,
            architecture="x86_64",
        ),
        gpus=[],
        memory=MemoryInfo(status=ProbeStatus.OK, total_bytes=16 * 1024**3),
        compute_runtimes=[],
        python_installs=[
            PythonInstall(
                status=ProbeStatus.OK,
                version="3.12.8",
                executable="/usr/bin/python3.12",
            )
        ],
    )
    return profile.model_copy(update=kwargs)


def _whisperx_manifest():
    catalog = FilesystemManifestCatalog(
        roots=[
            Path(__file__).resolve().parents[3]
            / "src"
            / "inferbox"
            / "manifests"
            / "applications"
        ]
    )
    return catalog.get("whisperx")


def test_whisperx_on_amd_gfx1032_matches_verified_rocm() -> None:
    profile = _base_profile(
        os=OsInfo(
            status=ProbeStatus.OK,
            system="Linux",
            distribution="Arch Linux",
            distribution_id="arch",
            architecture="x86_64",
        ),
        gpus=[
            GpuInfo(
                status=ProbeStatus.OK,
                vendor="amd",
                model="AMD Radeon RX 6600 XT",
                architecture="gfx1032",
                vram_bytes=8 * 1024**3,
            )
        ],
        compute_runtimes=[
            ComputeRuntime(
                name="rocm",
                status=ProbeStatus.OK,
                version="10.1.0",
                path="/opt/rocm",
            )
        ],
    )
    report = compatibility_service.resolve_compatibility(profile, _whisperx_manifest())
    assert report.recommended is not None
    assert report.recommended.backend == "rocm"
    assert report.recommended.confidence is Confidence.VERIFIED
    assert report.recommended.verified_configuration_id == "arch-linux-gfx1032-rocm"
    assert report.recommended.required_env["HSA_OVERRIDE_GFX_VERSION"] == "10.3.0"
    assert report.recommended.torch_index_url == (
        "https://download.pytorch.org/whl/rocm6.3"
    )
    assert report.overall_status is OverallStatus.READY
    assert report.matched_verified_configuration_id == "arch-linux-gfx1032-rocm"


def test_whisperx_on_nvidia_cuda_is_ready() -> None:
    profile = _base_profile(
        gpus=[
            GpuInfo(
                status=ProbeStatus.OK,
                vendor="nvidia",
                model="NVIDIA GeForce GTX 1060 6GB",
                architecture="sm_61",
                vram_bytes=6 * 1024**3,
            )
        ],
        compute_runtimes=[
            ComputeRuntime(
                name="cuda",
                status=ProbeStatus.OK,
                version="driver 580.196.07",
            )
        ],
    )
    report = compatibility_service.resolve_compatibility(profile, _whisperx_manifest())
    assert report.recommended is not None
    assert report.recommended.backend == "cuda"
    assert report.recommended.confidence is Confidence.SUPPORTED
    assert report.overall_status is OverallStatus.READY
    assert (
        report.recommended.torch_index_url == "https://download.pytorch.org/whl/cu126"
    )
    assert report.recommended.default_args == ["--compute_type", "int8"]
    assert any(finding.code == "torch_index" for finding in report.findings)
    assert any(finding.code == "launch_defaults" for finding in report.findings)


def test_whisperx_old_nvidia_driver_falls_back_to_cpu() -> None:
    profile = _base_profile(
        gpus=[
            GpuInfo(
                status=ProbeStatus.OK,
                vendor="nvidia",
                model="NVIDIA GeForce GTX 1060 6GB",
                architecture="sm_61",
                driver="525.60.11",
                vram_bytes=6 * 1024**3,
            )
        ],
        compute_runtimes=[
            ComputeRuntime(
                name="cuda", status=ProbeStatus.OK, version="driver 525.60.11"
            )
        ],
    )
    report = compatibility_service.resolve_compatibility(profile, _whisperx_manifest())
    assert report.recommended is not None
    assert report.recommended.backend == "cpu"
    assert report.overall_status is OverallStatus.FALLBACK
    assert any(finding.code == "torch_index_unavailable" for finding in report.findings)
    cuda = next(plan for plan in report.alternatives if plan.backend == "cuda")
    assert cuda.selectable is False


def test_whisperx_cpu_only_is_fallback() -> None:
    profile = _base_profile()
    report = compatibility_service.resolve_compatibility(profile, _whisperx_manifest())
    assert report.recommended is not None
    assert report.recommended.backend == "cpu"
    assert report.overall_status is OverallStatus.FALLBACK


def test_whisperx_python_314_warns_but_still_plans() -> None:
    profile = _base_profile(
        python_installs=[
            PythonInstall(
                status=ProbeStatus.OK,
                version="3.14.10",
                executable="/usr/bin/python3",
            )
        ],
        gpus=[
            GpuInfo(
                status=ProbeStatus.OK,
                vendor="nvidia",
                model="NVIDIA GeForce GTX 1060 6GB",
                architecture="sm_61",
                vram_bytes=6 * 1024**3,
            )
        ],
        compute_runtimes=[
            ComputeRuntime(name="cuda", status=ProbeStatus.OK, version="driver 580")
        ],
    )
    report = compatibility_service.resolve_compatibility(profile, _whisperx_manifest())
    assert any(finding.code == "python_missing" for finding in report.findings)
    assert report.recommended is not None
    assert report.recommended.backend == "cuda"


def test_amd_without_rocm_falls_back_to_cpu() -> None:
    profile = _base_profile(
        gpus=[
            GpuInfo(
                status=ProbeStatus.OK,
                vendor="amd",
                model="AMD Radeon RX 6600 XT",
                architecture="gfx1032",
                vram_bytes=8 * 1024**3,
            )
        ],
        compute_runtimes=[],
    )
    report = compatibility_service.resolve_compatibility(profile, _whisperx_manifest())
    assert report.recommended is not None
    assert report.recommended.backend == "cpu"
    assert report.overall_status is OverallStatus.FALLBACK
