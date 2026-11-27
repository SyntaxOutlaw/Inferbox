import pytest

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


@pytest.fixture
def sample_profile() -> HardwareProfile:
    return HardwareProfile(
        os=OsInfo(
            status=ProbeStatus.OK,
            system="Linux",
            distribution="Arch Linux",
            distribution_id="arch",
            architecture="x86_64",
            kernel="6.x",
        ),
        cpu=CpuInfo(
            status=ProbeStatus.OK,
            model="AMD Ryzen 5 3600XT 6-Core Processor",
            vendor="AuthenticAMD",
            cores_physical=6,
            cores_logical=12,
            architecture="x86_64",
        ),
        gpus=[
            GpuInfo(
                status=ProbeStatus.OK,
                vendor="amd",
                model="AMD Radeon RX 6600 XT",
                architecture="gfx1032",
                vram_bytes=8 * 1024**3,
                driver="amdgpu",
            )
        ],
        memory=MemoryInfo(
            status=ProbeStatus.OK,
            total_bytes=32 * 1024**3,
            available_bytes=24 * 1024**3,
        ),
        compute_runtimes=[
            ComputeRuntime(
                name="rocm",
                status=ProbeStatus.OK,
                version="6.x",
                path="/opt/rocm",
            )
        ],
        python_installs=[
            PythonInstall(
                status=ProbeStatus.OK,
                version="3.12.0",
                executable="/usr/bin/python3",
            )
        ],
    )
