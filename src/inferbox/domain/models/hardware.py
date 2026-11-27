from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class ProbeStatus(StrEnum):
    OK = "ok"
    MISSING = "missing"
    PARTIAL = "partial"
    ERROR = "error"


class OsInfo(BaseModel):
    status: ProbeStatus
    system: str | None = None
    distribution: str | None = None
    distribution_id: str | None = None
    version: str | None = None
    kernel: str | None = None
    architecture: str | None = None
    detail: str | None = None


class CpuInfo(BaseModel):
    status: ProbeStatus
    model: str | None = None
    vendor: str | None = None
    cores_physical: int | None = None
    cores_logical: int | None = None
    frequency_mhz: float | None = None
    architecture: str | None = None
    virtualised: bool = False
    hypervisor: str | None = None
    # Populated only when the hypervisor exposes a real host/passthrough model.
    host_model: str | None = None
    detail: str | None = None


class GpuInfo(BaseModel):
    status: ProbeStatus
    vendor: str | None = None
    model: str | None = None
    architecture: str | None = None
    vram_bytes: int | None = None
    pci_id: str | None = None
    driver: str | None = None
    detail: str | None = None


class MemoryInfo(BaseModel):
    status: ProbeStatus
    total_bytes: int | None = None
    available_bytes: int | None = None
    detail: str | None = None


class ComputeRuntime(BaseModel):
    name: Literal["rocm", "cuda", "hip", "opencl", "level_zero", "other"]
    status: ProbeStatus
    version: str | None = None
    path: str | None = None
    detail: str | None = None


class PythonInstall(BaseModel):
    status: ProbeStatus
    version: str | None = None
    executable: str | None = None
    detail: str | None = None


class HardwareProfile(BaseModel):
    os: OsInfo
    cpu: CpuInfo
    gpus: list[GpuInfo] = Field(default_factory=list)
    memory: MemoryInfo
    compute_runtimes: list[ComputeRuntime] = Field(default_factory=list)
    python_installs: list[PythonInstall] = Field(default_factory=list)


class DoctorReport(BaseModel):
    """Result of `inferbox doctor`."""

    profile: HardwareProfile
