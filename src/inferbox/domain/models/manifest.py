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


class VerifiedMatch(BaseModel):
    """Hardware fingerprint a verified config applies to."""

    os_systems: list[str] = Field(default_factory=lambda: ["linux"])
    distribution_ids: list[str] = Field(default_factory=list)
    gpu_vendors: list[Literal["nvidia", "amd", "intel"]] = Field(default_factory=list)
    gpu_architectures: list[str] = Field(default_factory=list)
    requires_runtime: Literal["cuda", "rocm", "hip", "opencl", "level_zero"] | None = (
        None
    )


class VerifiedConfiguration(BaseModel):
    id: str
    backend: Literal["cuda", "rocm", "cpu"]
    match: VerifiedMatch
    python: str | None = None
    env: dict[str, str] = Field(default_factory=dict)
    packages: dict[str, str] = Field(default_factory=dict)
    torch_index_url: str | None = None
    # Prepended on `inferbox run` when the user did not already pass the same flags.
    default_args: list[str] = Field(default_factory=list)
    notes: str | None = None
    source: str = "local"


class LaunchSpec(BaseModel):
    """How to start the application inside its environment."""

    kind: Literal["module", "console_script"]
    target: str
    # Applied on CUDA GPUs with compute capability < 7.0 (pre-Volta), e.g. GTX 1060.
    # CTranslate2/WhisperX default to float16, which those cards reject.
    cuda_pre_volta_args: list[str] = Field(default_factory=list)


class BundledTool(BaseModel):
    """A host binary provisioned into the application environment (not the OS)."""

    id: str
    # How Inferbox installs the binary into the env. Prefer pip-vendored tools.
    provision: Literal["imageio-ffmpeg"]
    package: str
    constraint: str = ""


class ApplicationManifest(BaseModel):
    id: str
    name: str
    summary: str | None = None
    runtime: RuntimeRequirement
    requirements: ApplicationRequirements
    packages: dict[str, str] = Field(default_factory=dict)
    tools: list[BundledTool] = Field(default_factory=list)
    launch: LaunchSpec | None = None
    # Claim -> URL, or the literal "guesstimation" when Inferbox invented the value.
    sources: dict[str, str] = Field(default_factory=dict)
    verified_configurations: list[VerifiedConfiguration] = Field(default_factory=list)
