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


def test_fooocus_manifest_loads() -> None:
    manifest = _catalog().get("fooocus")
    assert manifest.id == "fooocus"
    assert manifest.name == "Fooocus"
    assert "3.10" in manifest.runtime.versions


def test_fooocus_on_nvidia_6gb_selects_cuda() -> None:
    profile = HardwareProfile(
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
                version="3.10.14",
                executable="/usr/bin/python3.10",
            )
        ],
    )
    report = compatibility_service.resolve_compatibility(
        profile, _catalog().get("fooocus")
    )
    assert report.recommended is not None
    assert report.recommended.backend == "cuda"
    assert report.recommended.confidence is Confidence.SUPPORTED
    assert report.overall_status is OverallStatus.READY


def test_fooocus_on_amd_8gb_rocm_is_community() -> None:
    profile = HardwareProfile(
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
                vendor="amd",
                model="AMD Radeon RX 6600 XT",
                architecture="gfx1032",
                vram_bytes=8 * 1024**3,
            )
        ],
        memory=MemoryInfo(status=ProbeStatus.OK, total_bytes=32 * 1024**3),
        compute_runtimes=[
            ComputeRuntime(name="rocm", status=ProbeStatus.OK, version="10.1.0")
        ],
        python_installs=[
            PythonInstall(
                status=ProbeStatus.OK,
                version="3.10.14",
                executable="/usr/bin/python3.10",
            )
        ],
    )
    report = compatibility_service.resolve_compatibility(
        profile, _catalog().get("fooocus")
    )
    assert report.recommended is not None
    assert report.recommended.backend == "rocm"
    assert report.recommended.confidence is Confidence.COMMUNITY
    assert report.overall_status is OverallStatus.POSSIBLE
