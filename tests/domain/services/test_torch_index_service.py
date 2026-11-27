from inferbox.domain.models.hardware import (
    ComputeRuntime,
    CpuInfo,
    GpuInfo,
    HardwareProfile,
    MemoryInfo,
    OsInfo,
    ProbeStatus,
)
from inferbox.domain.services import torch_index_service


def _profile(*, gpu: GpuInfo, runtime: ComputeRuntime | None = None) -> HardwareProfile:
    runtimes = [runtime] if runtime is not None else []
    return HardwareProfile(
        os=OsInfo(
            status=ProbeStatus.OK,
            system="Linux",
            distribution="Arch Linux",
            architecture="x86_64",
        ),
        cpu=CpuInfo(status=ProbeStatus.OK, model="Test CPU", architecture="x86_64"),
        gpus=[gpu],
        memory=MemoryInfo(status=ProbeStatus.OK, total_bytes=16 * 1024**3),
        compute_runtimes=runtimes,
        python_installs=[],
    )


def test_pascal_gtx_1060_selects_cu126() -> None:
    profile = _profile(
        gpu=GpuInfo(
            status=ProbeStatus.OK,
            vendor="nvidia",
            model="NVIDIA GeForce GTX 1060 6GB",
            architecture="sm_61",
            driver="580.82.07",
            vram_bytes=6 * 1024**3,
        ),
        runtime=ComputeRuntime(
            name="cuda", status=ProbeStatus.OK, version="driver 580.82.07"
        ),
    )
    result = torch_index_service.resolve_torch_index("cuda", profile)
    assert result.index_url == "https://download.pytorch.org/whl/cu126"
    assert "sm_61" in result.reason


def test_ampere_with_new_driver_prefers_newest_cuda_index() -> None:
    profile = _profile(
        gpu=GpuInfo(
            status=ProbeStatus.OK,
            vendor="nvidia",
            model="NVIDIA GeForce RTX 3090",
            architecture="sm_86",
            driver="580.82.07",
            vram_bytes=24 * 1024**3,
        )
    )
    result = torch_index_service.resolve_torch_index("cuda", profile)
    assert result.index_url == "https://download.pytorch.org/whl/cu129"


def test_old_driver_blocks_cuda_index() -> None:
    profile = _profile(
        gpu=GpuInfo(
            status=ProbeStatus.OK,
            vendor="nvidia",
            model="NVIDIA GeForce GTX 1060 6GB",
            architecture="sm_61",
            driver="525.60.11",
            vram_bytes=6 * 1024**3,
        )
    )
    result = torch_index_service.resolve_torch_index("cuda", profile)
    assert result.index_url is None
    assert "driver 525" in result.reason


def test_unknown_cuda_arch_blocks() -> None:
    profile = _profile(
        gpu=GpuInfo(
            status=ProbeStatus.OK,
            vendor="nvidia",
            model="Mystery GPU",
            architecture=None,
            driver="580.82.07",
        )
    )
    result = torch_index_service.resolve_torch_index("cuda", profile)
    assert result.index_url is None
    assert "unknown" in result.reason.lower()


def test_known_rocm_arch_selects_rocm63() -> None:
    profile = _profile(
        gpu=GpuInfo(
            status=ProbeStatus.OK,
            vendor="amd",
            model="AMD Radeon RX 6600 XT",
            architecture="gfx1032",
            vram_bytes=8 * 1024**3,
        ),
        runtime=ComputeRuntime(name="rocm", status=ProbeStatus.OK, version="6.3.0"),
    )
    result = torch_index_service.resolve_torch_index("rocm", profile)
    assert result.index_url == "https://download.pytorch.org/whl/rocm6.3"


def test_unknown_rocm_arch_blocks_generic_index() -> None:
    profile = _profile(
        gpu=GpuInfo(
            status=ProbeStatus.OK,
            vendor="amd",
            model="Future AMD GPU",
            architecture="gfx9999",
        )
    )
    result = torch_index_service.resolve_torch_index("rocm", profile)
    assert result.index_url is None
    assert "verified configuration" in result.reason


def test_cpu_index() -> None:
    profile = _profile(
        gpu=GpuInfo(status=ProbeStatus.MISSING, vendor=None, model=None),
    )
    result = torch_index_service.resolve_torch_index("cpu", profile)
    assert result.index_url == "https://download.pytorch.org/whl/cpu"
