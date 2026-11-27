from typing import Literal

from pydantic import BaseModel, Field

from inferbox.domain.models.compatibility import Confidence


class RuntimeRequirement(BaseModel):
    type: Literal["python"] = "python"
    versions: list[str] = Field(
        description="Accepted Python major.minor versions, e.g. ['3.10', '3.12']"
    )


class GpuBackendRequirement(BaseModel):
    id: Literal["cuda", "rocm", "cpu"]
    confidence: Confidence
    vendors: list[Literal["nvidia", "amd", "intel"]] = Field(default_factory=list)
    requires_runtime: Literal["cuda", "rocm", "hip", "opencl", "level_zero"] | None = (
        None
    )
    min_vram_bytes: int | None = None
    notes: str | None = None


class GpuRequirement(BaseModel):
    optional: bool = True
    backends: list[GpuBackendRequirement]


class ApplicationRequirements(BaseModel):
    os: list[str] = Field(default_factory=lambda: ["linux"])
    architectures: list[str] = Field(default_factory=lambda: ["x86_64"])
    gpu: GpuRequirement


class ApplicationManifest(BaseModel):
    id: str
    name: str
    summary: str | None = None
    runtime: RuntimeRequirement
    requirements: ApplicationRequirements
    packages: dict[str, str] = Field(default_factory=dict)
    # Claim -> URL, or the literal "guesstimation" when Inferbox invented the value.
    sources: dict[str, str] = Field(default_factory=dict)
