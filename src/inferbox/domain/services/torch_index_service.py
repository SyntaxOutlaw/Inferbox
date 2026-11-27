"""Resolve a PyTorch wheel index from hardware facts.

Latest CUDA/ROCm indexes do not cover every GPU. This matrix is conservative
and intentionally small; verified configs override it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from inferbox.domain.models.hardware import GpuInfo, HardwareProfile, ProbeStatus

_PYTORCH = "https://download.pytorch.org/whl"
_CPU_INDEX = f"{_PYTORCH}/cpu"

# Newest-first. min_sm is the oldest GPU arch the wheel still builds for.
# min_driver is a conservative NVIDIA driver major for that CUDA runtime.
_CUDA_INDEXES: tuple[tuple[str, str, tuple[int, int], int], ...] = (
    ("cu129", f"{_PYTORCH}/cu129", (7, 0), 575),
    ("cu128", f"{_PYTORCH}/cu128", (7, 0), 570),
    ("cu126", f"{_PYTORCH}/cu126", (5, 0), 560),
)

# Arches we will provision against the stock rocm6.3 wheel index without a
# verified config. Unknown arches must match a verified config instead.
_ROCM_63_ARCHES = frozenset(
    {
        "gfx1030",
        "gfx1031",
        "gfx1032",
        "gfx1100",
        "gfx1101",
        "gfx1102",
        "gfx90a",
        "gfx942",
    }
)
_ROCM_63_INDEX = f"{_PYTORCH}/rocm6.3"


@dataclass(frozen=True)
class TorchIndexResolution:
    index_url: str | None
    reason: str


def is_cuda_pre_volta(profile: HardwareProfile) -> bool:
    """True for NVIDIA GPUs with compute capability major < 7 (e.g. GTX 1060)."""
    gpu = _first_gpu(profile, vendor="nvidia")
    if gpu is None:
        return False
    sm = _parse_sm(gpu.architecture)
    return sm is not None and sm[0] < 7


def resolve_torch_index(
    backend: Literal["cuda", "rocm", "cpu"],
    profile: HardwareProfile,
) -> TorchIndexResolution:
    if backend == "cpu":
        return TorchIndexResolution(
            index_url=_CPU_INDEX,
            reason="CPU backend uses the PyTorch CPU wheel index",
        )
    if backend == "cuda":
        return _resolve_cuda(profile)
    return _resolve_rocm(profile)


def _resolve_cuda(profile: HardwareProfile) -> TorchIndexResolution:
    gpu = _first_gpu(profile, vendor="nvidia")
    if gpu is None:
        return TorchIndexResolution(
            index_url=None,
            reason="No NVIDIA GPU available for CUDA wheel selection",
        )

    sm = _parse_sm(gpu.architecture)
    if sm is None:
        return TorchIndexResolution(
            index_url=None,
            reason=(
                f"CUDA GPU architecture unknown for {gpu.model or 'NVIDIA GPU'}; "
                "cannot choose a safe torch index"
            ),
        )

    driver_major = _nvidia_driver_major(profile, gpu)
    candidates: list[tuple[str, str, tuple[int, int], int]] = []
    for entry in _CUDA_INDEXES:
        _tag, _url, min_sm, min_driver = entry
        if sm < min_sm:
            continue
        if driver_major is not None and driver_major < min_driver:
            continue
        candidates.append(entry)

    if not candidates:
        if driver_major is not None:
            return TorchIndexResolution(
                index_url=None,
                reason=(
                    f"No CUDA torch index supports {gpu.architecture} "
                    f"with NVIDIA driver {driver_major}"
                ),
            )
        return TorchIndexResolution(
            index_url=None,
            reason=(
                f"No CUDA torch index supports GPU architecture {gpu.architecture}"
            ),
        )

    tag, url, _min_sm, min_driver = candidates[0]
    if driver_major is None:
        reason = (
            f"Selected {tag} for {gpu.architecture} "
            f"(driver version unknown; using arch-compatible index)"
        )
    else:
        reason = (
            f"Selected {tag} for {gpu.architecture} "
            f"with NVIDIA driver {driver_major} (requires >={min_driver})"
        )
    return TorchIndexResolution(index_url=url, reason=reason)


def _resolve_rocm(profile: HardwareProfile) -> TorchIndexResolution:
    gpu = _first_gpu(profile, vendor="amd")
    if gpu is None:
        return TorchIndexResolution(
            index_url=None,
            reason="No AMD GPU available for ROCm wheel selection",
        )
    arch = (gpu.architecture or "").lower()
    if not arch:
        return TorchIndexResolution(
            index_url=None,
            reason=(
                f"ROCm GPU architecture unknown for {gpu.model or 'AMD GPU'}; "
                "use a verified configuration"
            ),
        )
    if arch not in _ROCM_63_ARCHES:
        return TorchIndexResolution(
            index_url=None,
            reason=(
                f"No generic ROCm torch index for {arch}; "
                "needs a verified configuration"
            ),
        )
    return TorchIndexResolution(
        index_url=_ROCM_63_INDEX,
        reason=f"Selected rocm6.3 for {arch}",
    )


def _first_gpu(profile: HardwareProfile, *, vendor: str) -> GpuInfo | None:
    for gpu in profile.gpus:
        if gpu.status in {ProbeStatus.MISSING, ProbeStatus.ERROR}:
            continue
        if gpu.vendor == vendor:
            return gpu
    return None


def _parse_sm(architecture: str | None) -> tuple[int, int] | None:
    if not architecture:
        return None
    text = architecture.strip().lower()
    if text.startswith("sm_"):
        text = text[3:]
    if not text.isdigit() or len(text) < 2:
        return None
    major = int(text[:-1])
    minor = int(text[-1])
    return major, minor


def _nvidia_driver_major(profile: HardwareProfile, gpu: GpuInfo) -> int | None:
    for candidate in (gpu.driver, _cuda_runtime_version(profile)):
        major = _parse_driver_major(candidate)
        if major is not None:
            return major
    return None


def _cuda_runtime_version(profile: HardwareProfile) -> str | None:
    for runtime in profile.compute_runtimes:
        if runtime.name != "cuda":
            continue
        if runtime.status in {ProbeStatus.MISSING, ProbeStatus.ERROR}:
            continue
        return runtime.version
    return None


def _parse_driver_major(value: str | None) -> int | None:
    if not value:
        return None
    text = value.strip().lower().removeprefix("driver").strip()
    # "580.82.07" or "580"
    digits: list[str] = []
    for char in text:
        if char.isdigit():
            digits.append(char)
        elif digits:
            break
    if not digits:
        return None
    return int("".join(digits))
