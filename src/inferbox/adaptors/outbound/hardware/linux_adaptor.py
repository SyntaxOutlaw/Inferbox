from __future__ import annotations

import logging
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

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
from inferbox.ports.hardware import HardwareInspector

logger = logging.getLogger(__name__)

_OS_RELEASE = Path("/etc/os-release")
_CPUINFO = Path("/proc/cpuinfo")
_MEMINFO = Path("/proc/meminfo")
_DRM = Path("/sys/class/drm")
_ROCM_ROOTS = (Path("/opt/rocm"),)


class LinuxHardwareInspector(HardwareInspector):
    """Inspect a Linux host via procfs, sysfs and optional tooling."""

    def inspect(self) -> HardwareProfile:
        return HardwareProfile(
            os=self._probe_os(),
            cpu=self._probe_cpu(),
            gpus=self._probe_gpus(),
            memory=self._probe_memory(),
            compute_runtimes=self._probe_compute_runtimes(),
            python_installs=self._probe_python(),
        )

    def _probe_os(self) -> OsInfo:
        fields = _read_os_release(_OS_RELEASE)
        return OsInfo(
            status=ProbeStatus.OK,
            system="Linux",
            distribution=fields.get("PRETTY_NAME") or fields.get("NAME"),
            distribution_id=fields.get("ID"),
            version=fields.get("VERSION_ID") or fields.get("BUILD_ID"),
            kernel=platform.release(),
            architecture=platform.machine() or None,
        )

    def _probe_cpu(self) -> CpuInfo:
        try:
            text = _CPUINFO.read_text(encoding="utf-8", errors="replace")
        except OSError as err:
            logger.debug("cpuinfo unavailable: %s", err)
            return CpuInfo(
                status=ProbeStatus.ERROR,
                architecture=platform.machine() or None,
                detail=str(err),
            )

        return _cpu_info_from_cpuinfo(
            text,
            logical_cores=os.cpu_count(),
            architecture=platform.machine() or None,
            hypervisor=_detect_hypervisor(),
            frequency_mhz=_cpu_frequency_mhz(text),
        )

    def _probe_memory(self) -> MemoryInfo:
        try:
            text = _MEMINFO.read_text(encoding="utf-8", errors="replace")
        except OSError as err:
            logger.debug("meminfo unavailable: %s", err)
            return MemoryInfo(status=ProbeStatus.ERROR, detail=str(err))

        total_kb = _meminfo_kb(text, "MemTotal")
        available_kb = _meminfo_kb(text, "MemAvailable")
        if total_kb is None:
            return MemoryInfo(status=ProbeStatus.PARTIAL, detail="MemTotal missing")

        return MemoryInfo(
            status=ProbeStatus.OK,
            total_bytes=total_kb * 1024,
            available_bytes=available_kb * 1024 if available_kb is not None else None,
        )

    def _probe_gpus(self) -> list[GpuInfo]:
        # Prefer specialist tools (they know VRAM / architecture). lspci is a
        # fallback and often also sees QEMU/virtio display devices.
        gpus: list[GpuInfo] = []

        for candidate in self._gpus_from_rocminfo():
            if not _is_virtual_gpu(candidate) and not _gpu_already_listed(
                gpus, candidate
            ):
                gpus.append(candidate)

        for candidate in self._gpus_from_nvidia_smi():
            if not _is_virtual_gpu(candidate) and not _gpu_already_listed(
                gpus, candidate
            ):
                gpus.append(candidate)

        for candidate in self._gpus_from_clinfo():
            if not _is_virtual_gpu(candidate) and not _gpu_already_listed(
                gpus, candidate
            ):
                gpus.append(candidate)

        for candidate in self._gpus_from_lspci():
            if _is_virtual_gpu(candidate):
                continue
            if _gpu_already_listed(gpus, candidate):
                continue
            gpus.append(candidate)

        if not gpus:
            return [
                GpuInfo(
                    status=ProbeStatus.MISSING,
                    detail="No GPU detected via rocminfo, nvidia-smi, clinfo or lspci",
                )
            ]

        amd_vram = _vram_from_sysfs()
        amd_driver = _amd_driver_version()
        intel_driver = _intel_driver_version()
        enriched: list[GpuInfo] = []
        for gpu in gpus:
            updates: dict[str, object] = {}
            if gpu.vendor == "amd":
                if gpu.vram_bytes is None and amd_vram is not None:
                    updates["vram_bytes"] = amd_vram
                if gpu.driver is None and amd_driver is not None:
                    updates["driver"] = amd_driver
            elif gpu.vendor == "intel":
                if gpu.driver is None and intel_driver is not None:
                    updates["driver"] = intel_driver
                if gpu.architecture is None:
                    device_id = _intel_device_id_from_gpu(gpu)
                    arch = _intel_architecture_from_device_id(
                        device_id
                    ) or _intel_architecture_from_model(gpu.model)
                    if arch is not None:
                        updates["architecture"] = arch
            enriched.append(gpu.model_copy(update=updates) if updates else gpu)
        return enriched

    def _gpus_from_rocminfo(self) -> list[GpuInfo]:
        output = _run_optional(["rocminfo"])
        if output is None:
            return []

        gpus: list[GpuInfo] = []
        blocks = re.split(r"\n\s*Agent\s+\d+\s*\n", output)
        for block in blocks[1:]:
            if not re.search(r"Device Type:\s*GPU", block):
                continue
            marketing = _first_match(block, r"Marketing Name:\s*(.+)$")
            arch = _first_match(block, r"^\s*Name:\s*(gfx\w+)\s*$")
            vendor = _first_match(block, r"Vendor Name:\s*(.+)$")
            gpus.append(
                GpuInfo(
                    status=ProbeStatus.OK,
                    vendor=_normalise_gpu_vendor(vendor or marketing),
                    model=marketing,
                    architecture=arch,
                    detail="detected via rocminfo",
                )
            )
        return gpus

    def _gpus_from_lspci(self) -> list[GpuInfo]:
        output = _run_optional(["lspci", "-nn"])
        if output is None:
            return []

        gpus: list[GpuInfo] = []
        for line in output.splitlines():
            if not re.search(
                r"\b(VGA compatible controller|3D controller|Display controller)\b",
                line,
            ):
                continue
            pci_id = line.split()[0] if line.split() else None
            vendor = _vendor_from_lspci_line(line)
            model = _model_from_lspci_line(line)
            pci_vendor, pci_device = _pci_ids_from_lspci_line(line)
            architecture = None
            if vendor == "intel" and pci_device is not None:
                architecture = _intel_architecture_from_device_id(pci_device)
            gpus.append(
                GpuInfo(
                    status=ProbeStatus.OK if model else ProbeStatus.PARTIAL,
                    vendor=vendor,
                    model=model,
                    architecture=architecture,
                    pci_id=pci_id,
                    detail=(
                        f"detected via lspci ({pci_vendor}:{pci_device})"
                        if pci_vendor and pci_device
                        else "detected via lspci"
                    ),
                )
            )
        return gpus

    def _gpus_from_clinfo(self) -> list[GpuInfo]:
        output = _run_optional(["clinfo"])
        if output is None or not output.strip():
            return []
        # Specialist AMD/NVIDIA tools are preferred; clinfo is for Intel (and
        # as a last-resort OpenCL view of other vendors only when unmatched).
        return [gpu for gpu in _parse_clinfo_gpus(output) if gpu.vendor == "intel"]

    def _gpus_from_nvidia_smi(self) -> list[GpuInfo]:
        output = _run_optional(
            [
                "nvidia-smi",
                "--query-gpu=name,driver_version,memory.total,compute_cap",
                "--format=csv,noheader,nounits",
            ]
        )
        if output is None or not output.strip():
            return []

        gpus: list[GpuInfo] = []
        for line in output.strip().splitlines():
            parts = [part.strip() for part in line.split(",")]
            if not parts or not parts[0]:
                continue
            name = parts[0]
            driver = parts[1] if len(parts) > 1 and parts[1] else None
            memory_mib = parts[2] if len(parts) > 2 else None
            compute_cap = parts[3] if len(parts) > 3 and parts[3] else None
            try:
                vram_bytes = (
                    int(float(memory_mib) * 1024 * 1024) if memory_mib else None
                )
            except ValueError:
                vram_bytes = None
            gpus.append(
                GpuInfo(
                    status=ProbeStatus.OK
                    if vram_bytes is not None
                    else ProbeStatus.PARTIAL,
                    vendor="nvidia",
                    model=name,
                    architecture=_sm_architecture(compute_cap),
                    driver=driver,
                    vram_bytes=vram_bytes,
                    detail="detected via nvidia-smi",
                )
            )
        return gpus

    def _probe_compute_runtimes(self) -> list[ComputeRuntime]:
        runtimes: list[ComputeRuntime] = []

        rocm = self._probe_rocm()
        if rocm is not None:
            runtimes.append(rocm)

        hip = self._probe_hip()
        if hip is not None:
            runtimes.append(hip)

        cuda = self._probe_cuda()
        if cuda is not None:
            runtimes.append(cuda)

        opencl = self._probe_opencl()
        if opencl is not None:
            runtimes.append(opencl)

        level_zero = self._probe_level_zero()
        if level_zero is not None:
            runtimes.append(level_zero)

        if not runtimes:
            runtimes.append(
                ComputeRuntime(
                    name="other",
                    status=ProbeStatus.MISSING,
                    detail="No ROCm, HIP, CUDA, OpenCL or Level Zero runtime detected",
                )
            )
        return runtimes

    def _probe_rocm(self) -> ComputeRuntime | None:
        version = None
        path = None
        for root in _ROCM_ROOTS:
            version_file = root / ".info" / "version"
            if version_file.is_file():
                path = str(root)
                version = (
                    version_file.read_text(encoding="utf-8", errors="replace").strip()
                    or None
                )
                break
            if root.is_dir():
                path = str(root)

        rocminfo = shutil.which("rocminfo")
        if rocminfo is None and path is None:
            return None

        status = ProbeStatus.OK if version or rocminfo else ProbeStatus.PARTIAL
        detail_parts = []
        if rocminfo:
            detail_parts.append(f"rocminfo={rocminfo}")
        return ComputeRuntime(
            name="rocm",
            status=status,
            version=version,
            path=path,
            detail="; ".join(detail_parts) or None,
        )

    def _probe_hip(self) -> ComputeRuntime | None:
        hipconfig = shutil.which("hipconfig")
        if hipconfig is None and not Path("/opt/rocm/bin/hipcc").exists():
            return None
        version = None
        if hipconfig:
            version = (_run_optional([hipconfig, "--version"]) or "").strip() or None
        return ComputeRuntime(
            name="hip",
            status=ProbeStatus.OK if version else ProbeStatus.PARTIAL,
            version=version,
            path=hipconfig,
        )

    def _probe_cuda(self) -> ComputeRuntime | None:
        nvcc = shutil.which("nvcc")
        smi = shutil.which("nvidia-smi")
        if nvcc is None and smi is None:
            return None

        version = None
        if nvcc:
            nvcc_out = _run_optional([nvcc, "--version"])
            if nvcc_out:
                version = _first_match(nvcc_out, r"release\s+([0-9.]+)")
        if version is None and smi:
            smi_out = _run_optional(
                ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"]
            )
            if smi_out:
                version = f"driver {smi_out.strip().splitlines()[0].strip()}"

        return ComputeRuntime(
            name="cuda",
            status=ProbeStatus.OK if version else ProbeStatus.PARTIAL,
            version=version,
            path=nvcc or smi,
        )

    def _probe_opencl(self) -> ComputeRuntime | None:
        clinfo = shutil.which("clinfo")
        if clinfo is None:
            return None
        output = _run_optional([clinfo])
        if output is None:
            return ComputeRuntime(
                name="opencl",
                status=ProbeStatus.PARTIAL,
                path=clinfo,
                detail="clinfo present but returned no output",
            )
        intel_gpus = [
            gpu for gpu in _parse_clinfo_gpus(output) if gpu.vendor == "intel"
        ]
        if not intel_gpus and "Number of platforms" not in output:
            return None
        if not intel_gpus:
            # OpenCL exists but no Intel GPU platform — still useful signal.
            platforms = _first_match(output, r"Number of platforms\s+(\d+)")
            if platforms == "0":
                return None
            return ComputeRuntime(
                name="opencl",
                status=ProbeStatus.OK,
                path=clinfo,
                detail="clinfo detected non-Intel OpenCL platform(s)",
            )
        driver = intel_gpus[0].driver
        return ComputeRuntime(
            name="opencl",
            status=ProbeStatus.OK,
            version=driver,
            path=clinfo,
            detail=intel_gpus[0].model,
        )

    def _probe_level_zero(self) -> ComputeRuntime | None:
        sycl_ls = shutil.which("sycl-ls")
        if sycl_ls is None:
            return None
        output = _run_optional([sycl_ls])
        if output is None or not output.strip():
            return ComputeRuntime(
                name="level_zero",
                status=ProbeStatus.PARTIAL,
                path=sycl_ls,
                detail="sycl-ls present but returned no devices",
            )
        if "level_zero" not in output.lower() and "level-zero" not in output.lower():
            return None
        device = None
        for line in output.splitlines():
            if "level_zero" in line.lower() or "level-zero" in line.lower():
                device = line.strip()
                break
        return ComputeRuntime(
            name="level_zero",
            status=ProbeStatus.OK,
            path=sycl_ls,
            detail=device,
        )

    def _probe_python(self) -> list[PythonInstall]:
        installs: list[PythonInstall] = []
        seen: set[str] = set()
        for name in ("python3", "python"):
            executable = shutil.which(name)
            if executable is None:
                continue
            try:
                resolved = str(Path(executable).resolve())
            except OSError:
                resolved = executable
            if resolved in seen:
                continue
            seen.add(resolved)
            version_out = _run_optional([executable, "--version"])
            version = None
            if version_out:
                version = version_out.strip().removeprefix("Python ").strip() or None
            installs.append(
                PythonInstall(
                    status=ProbeStatus.OK if version else ProbeStatus.PARTIAL,
                    version=version,
                    executable=executable,
                )
            )
        if not installs:
            installs.append(
                PythonInstall(
                    status=ProbeStatus.MISSING,
                    detail="No python3/python executable found on PATH",
                )
            )
        return installs


def _cpu_info_from_cpuinfo(
    text: str,
    *,
    logical_cores: int | None,
    architecture: str | None,
    hypervisor: str | None,
    frequency_mhz: float | None,
) -> CpuInfo:
    model = _first_match(text, r"^model name\s*:\s*(.+)$")
    vendor = _first_match(text, r"^vendor_id\s*:\s*(.+)$")
    pairs = set(
        re.findall(
            r"physical id\s*:\s*(\d+)[\s\S]*?core id\s*:\s*(\d+)",
            text,
        )
    )
    physical_ids = set(re.findall(r"^physical id\s*:\s*(\d+)$", text, re.M))
    core_ids = set(re.findall(r"^core id\s*:\s*(\d+)$", text, re.M))
    physical = len(pairs) if pairs else (len(core_ids) or len(physical_ids) or None)

    virtualised = hypervisor is not None or _is_generic_virtual_cpu_model(model)
    host_model = None
    detail = None
    display_model = model

    if virtualised:
        if model and not _is_generic_virtual_cpu_model(model):
            # host-passthrough / host-model: guest sees the real CPU name.
            host_model = model
            display_model = model
            detail = f"virtualised guest ({hypervisor or 'vm'}); host CPU exposed"
        else:
            display_model = model or "QEMU Virtual CPU"
            detail = (
                f"virtualised guest ({hypervisor or 'vm'}); "
                "host CPU model not exposed to this guest"
            )
        # In VMs, "physical" topology is often synthetic; prefer reporting vCPUs.
        if logical_cores and (physical is None or physical == logical_cores):
            physical = logical_cores

    return CpuInfo(
        status=ProbeStatus.OK if display_model else ProbeStatus.PARTIAL,
        model=display_model,
        vendor=vendor,
        cores_physical=physical,
        cores_logical=logical_cores,
        frequency_mhz=frequency_mhz,
        architecture=architecture,
        virtualised=virtualised,
        hypervisor=hypervisor,
        host_model=host_model,
        detail=detail,
    )


def _is_generic_virtual_cpu_model(model: str | None) -> bool:
    if not model:
        return False
    lower = model.lower()
    markers = (
        "qemu virtual cpu",
        "common kvm processor",
        "kvm virtual",
        "virtual cpu",
        "cpu @ 0.0ghz",  # some blanked/virtual presentations
    )
    return any(marker in lower for marker in markers)


def _detect_hypervisor() -> str | None:
    virt = _run_optional(["systemd-detect-virt"])
    if virt is not None:
        name = virt.strip().lower()
        if name and name != "none":
            return name

    lscpu = _run_optional(["lscpu"])
    if lscpu:
        vendor = _first_match(lscpu, r"^Hypervisor vendor:\s*(.+)$")
        if vendor:
            return vendor.strip().lower()
        if re.search(r"^Hypervisor vendor:", lscpu, re.M):
            return "virtualised"

    dmi_product = _read_text(Path("/sys/devices/virtual/dmi/id/product_name"))
    dmi_vendor = _read_text(Path("/sys/devices/virtual/dmi/id/sys_vendor"))
    dmi = f"{dmi_product or ''} {dmi_vendor or ''}".lower()
    if "kvm" in dmi or "qemu" in dmi:
        return "kvm" if "kvm" in dmi else "qemu"
    if "vmware" in dmi:
        return "vmware"
    if "virtualbox" in dmi or "vbox" in dmi:
        return "oracle"
    if "microsoft corporation" in dmi and "virtual" in dmi:
        return "microsoft"
    if "xen" in dmi:
        return "xen"
    return None


def _cpu_frequency_mhz(cpuinfo_text: str) -> float | None:
    mhz = _first_match(cpuinfo_text, r"^cpu MHz\s*:\s*([0-9.]+)$")
    if mhz:
        try:
            return float(mhz)
        except ValueError:
            pass

    lscpu = _run_optional(["lscpu"])
    if lscpu:
        for pattern in (
            r"^CPU max MHz:\s*([0-9.]+)$",
            r"^CPU MHz:\s*([0-9.]+)$",
            r"^CPU\(s\) scaling MHz:\s*([0-9.]+)%$",  # not absolute; skip
        ):
            if "scaling" in pattern:
                continue
            value = _first_match(lscpu, pattern)
            if value:
                try:
                    return float(value)
                except ValueError:
                    continue
    return None


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip() or None
    except OSError:
        return None


def _read_os_release(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    fields: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        fields[key] = value.strip().strip('"')
    return fields


def _first_match(text: str, pattern: str) -> str | None:
    match = re.search(pattern, text, re.M)
    if match is None:
        return None
    return match.group(1).strip()


def _meminfo_kb(text: str, key: str) -> int | None:
    match = re.search(rf"^{key}:\s*(\d+)\s*kB$", text, re.M)
    if match is None:
        return None
    return int(match.group(1))


def _run_optional(command: list[str]) -> str | None:
    executable = shutil.which(command[0]) if command else None
    if executable is None and command and not Path(command[0]).exists():
        return None
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        logger.debug("command failed %s: %s", command, err)
        return None
    if completed.returncode != 0:
        logger.debug(
            "command non-zero %s: rc=%s stderr=%s",
            command,
            completed.returncode,
            completed.stderr.strip(),
        )
        # Some tools still print useful stdout on non-zero; prefer stdout when present.
        if not completed.stdout.strip():
            return None
    return completed.stdout


def _vram_from_sysfs() -> int | None:
    if not _DRM.is_dir():
        return None
    for card in sorted(_DRM.glob("card*")):
        if "-" in card.name:
            continue
        vram_path = card / "device" / "mem_info_vram_total"
        if not vram_path.is_file():
            continue
        try:
            return int(vram_path.read_text(encoding="utf-8").strip())
        except (OSError, ValueError) as err:
            logger.debug("vram read failed %s: %s", vram_path, err)
    return None


# Best-effort Intel PCI device-id → architecture family. Incomplete on purpose;
# unknown ids still report model/VRAM from clinfo/lspci.
_INTEL_DEVICE_ARCHITECTURES: dict[str, str] = {
    # Alchemist (DG2 / Xe-HPG) — Arc A-series
    "56a0": "xe-hpg (dg2)",
    "56a1": "xe-hpg (dg2)",
    "56a2": "xe-hpg (dg2)",
    "56a5": "xe-hpg (dg2)",
    "56a6": "xe-hpg (dg2)",
    "56b0": "xe-hpg (dg2)",
    "56b1": "xe-hpg (dg2)",
    "5690": "xe-hpg (dg2)",
    "5691": "xe-hpg (dg2)",
    "5692": "xe-hpg (dg2)",
    # Battlemage (Xe2-HPG) — Arc B-series
    "e20b": "xe2-hpg (bmgl)",
    "e20c": "xe2-hpg (bmgl)",
    "e20d": "xe2-hpg (bmgl)",
    # Meteor Lake / Arrow Lake style iGPU (Xe-LPG)
    "7d40": "xe-lpg",
    "7d45": "xe-lpg",
    "7d55": "xe-lpg",
    "7d60": "xe-lpg",
    "7d67": "xe-lpg",
    "a7a0": "xe-lpg",
    "a7a1": "xe-lpg",
    # Tiger Lake / Xe-LP
    "9a40": "xe-lp",
    "9a49": "xe-lp",
    "9a59": "xe-lp",
    "9a60": "xe-lp",
    "9a68": "xe-lp",
    "9a70": "xe-lp",
    "9a78": "xe-lp",
}


def _amd_driver_version() -> str | None:
    output = _run_optional(["modinfo", "-F", "version", "amdgpu"])
    if output and output.strip():
        return f"amdgpu {output.strip().splitlines()[0].strip()}"
    version_path = Path("/sys/module/amdgpu/version")
    if version_path.is_file():
        try:
            version = version_path.read_text(encoding="utf-8").strip()
        except OSError:
            version = ""
        if version:
            return f"amdgpu {version}"
    # On many distros amdgpu is in-tree; module presence is still useful.
    if Path("/sys/module/amdgpu").is_dir():
        return f"amdgpu (kernel {platform.release()})"
    if Path("/sys/bus/pci/drivers/amdgpu").exists():
        return "amdgpu"
    return None


def _nvidia_driver_version() -> str | None:
    output = _run_optional(
        ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"]
    )
    if output and output.strip():
        return output.strip().splitlines()[0].strip()
    return None


def _intel_driver_version() -> str | None:
    for module_name in ("xe", "i915"):
        if not Path(f"/sys/module/{module_name}").is_dir():
            continue
        output = _run_optional(["modinfo", "-F", "version", module_name])
        if output and output.strip():
            return f"{module_name} {output.strip().splitlines()[0].strip()}"
        return f"{module_name} (kernel {platform.release()})"
    return None


def _pci_ids_from_lspci_line(line: str) -> tuple[str | None, str | None]:
    match = re.search(r"\[([0-9a-f]{4}):([0-9a-f]{4})\]", line, re.I)
    if match is None:
        return None, None
    return match.group(1).lower(), match.group(2).lower()


def _intel_architecture_from_device_id(device_id: str | None) -> str | None:
    if not device_id:
        return None
    normalised = device_id.lower().removeprefix("0x")
    return _INTEL_DEVICE_ARCHITECTURES.get(normalised)


def _intel_architecture_from_model(model: str | None) -> str | None:
    if not model:
        return None
    lower = model.lower()
    if any(token in lower for token in ("a770", "a750", "a580", "a380", "a310")):
        return "xe-hpg (dg2)"
    if any(token in lower for token in ("b580", "b570", "b50")):
        return "xe2-hpg (bmgl)"
    return None


def _intel_device_id_from_gpu(gpu: GpuInfo) -> str | None:
    if gpu.model:
        match = re.search(r"\[0x([0-9a-f]{4})\]", gpu.model, re.I)
        if match:
            return match.group(1).lower()
    if gpu.detail:
        match = re.search(r"\b8086:([0-9a-f]{4})\b", gpu.detail, re.I)
        if match:
            return match.group(1).lower()
    return None


def _parse_clinfo_gpus(text: str) -> list[GpuInfo]:
    """Parse GPU devices from clinfo output (fixture-friendly)."""
    gpus: list[GpuInfo] = []
    blocks = re.split(r"(?=^\s*Device Name\s+)", text, flags=re.M)
    for block in blocks:
        name = _first_match(block, r"^\s*Device Name\s+(.+)$")
        if name is None:
            continue
        device_type = _first_match(block, r"^\s*Device Type\s+(.+)$")
        if device_type and "gpu" not in device_type.lower():
            continue
        vendor_id = _first_match(block, r"^\s*Device Vendor ID\s+(.+)$")
        vendor_name = _first_match(block, r"^\s*Device Vendor\s+(.+)$")
        driver = _first_match(block, r"^\s*Driver Version\s+(.+)$")
        memory = _first_match(block, r"^\s*Global memory size\s+(\d+)")
        vendor = _normalise_gpu_vendor(vendor_name or "")
        if vendor_id and "8086" in vendor_id.lower():
            vendor = "intel"
        if vendor is None:
            continue

        vram_bytes = int(memory) if memory else None
        device_id = None
        id_match = re.search(r"\[0x([0-9a-f]{4})\]", name, re.I)
        if id_match:
            device_id = id_match.group(1).lower()
        elif vendor_id:
            # Vendor ID line is often "0x8086"; device id may only be in the name.
            pass

        architecture = (
            _intel_architecture_from_device_id(device_id) if vendor == "intel" else None
        )
        gpus.append(
            GpuInfo(
                status=ProbeStatus.OK
                if vram_bytes is not None
                else ProbeStatus.PARTIAL,
                vendor=vendor,
                model=name.strip(),
                architecture=architecture,
                driver=driver.strip() if driver else None,
                vram_bytes=vram_bytes,
                detail="detected via clinfo",
            )
        )
    return gpus


def _normalise_gpu_vendor(value: str | None) -> str | None:
    if value is None:
        return None
    lower = value.lower()
    if "nvidia" in lower:
        return "nvidia"
    if "intel" in lower:
        return "intel"
    if re.search(r"\b(amd|ati)\b", lower) or "radeon" in lower:
        return "amd"
    return value.strip()


def _vendor_from_lspci_line(line: str) -> str | None:
    lower = line.lower()
    if "nvidia" in lower:
        return "nvidia"
    if "intel" in lower:
        return "intel"
    if re.search(r"\b(amd|ati)\b", lower) or "radeon" in lower or "amd/ati" in lower:
        return "amd"
    return None


def _model_from_lspci_line(line: str) -> str | None:
    # lspci -nn examples:
    #   ... [AMD/ATI] Navi 23 [Radeon RX 6600/6600 XT/6600M] [1002:73ff] (rev c1)
    #   ... NVIDIA Corporation GP106 [GeForce GTX 1060 6GB] [10de:1c03] (rev a1)
    # Prefer marketing-name brackets; skip class codes and vendor:device ids.
    for candidate in re.findall(r"\[([^\]]+)\]", line):
        text = candidate.strip()
        if re.fullmatch(r"[0-9a-f]{4}", text, re.I):
            continue
        if re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{4}", text, re.I):
            continue
        if text.upper() in {"AMD/ATI", "AMD", "ATI"}:
            continue
        return text
    if ":" not in line:
        return None
    return line.split(":", 2)[-1].strip() or None


def _sm_architecture(compute_cap: str | None) -> str | None:
    if not compute_cap:
        return None
    match = re.fullmatch(r"(\d+)\.(\d+)", compute_cap.strip())
    if match is None:
        return compute_cap.strip()
    return f"sm_{match.group(1)}{match.group(2)}"


def _is_virtual_gpu(gpu: GpuInfo) -> bool:
    haystack = " ".join(
        part
        for part in (gpu.model, gpu.vendor, gpu.detail, gpu.pci_id, gpu.driver)
        if part
    ).lower()
    markers = (
        "qemu",
        "virtio",
        "bochs",
        "cirrus",
        "vmware",
        "virtualbox",
        "device 1234:1111",
        "1234:1111",
        "std vga",
        "aspeed",
    )
    return any(marker in haystack for marker in markers)


def _gpu_tokens(model: str) -> set[str]:
    return {token for token in re.split(r"[^a-z0-9]+", model.lower()) if token}


def _gpu_already_listed(existing: list[GpuInfo], candidate: GpuInfo) -> bool:
    for gpu in existing:
        if (
            gpu.architecture
            and candidate.architecture
            and gpu.architecture == candidate.architecture
            and gpu.vendor == candidate.vendor
        ):
            return True
        if gpu.model and candidate.model:
            left = _gpu_tokens(gpu.model)
            right = _gpu_tokens(candidate.model)
            # Same card often appears as "AMD Radeon RX 6600 XT" and
            # "Radeon RX 6600/6600 XT/6600M" from different tools.
            if {"radeon", "6600"} <= left and {"radeon", "6600"} <= right:
                return True
            # Intel: "Arc A770" vs "Intel(R) Arc(TM) A770 Graphics"
            if {"arc", "a770"} <= left and {"arc", "a770"} <= right:
                return True
            if {"arc", "a750"} <= left and {"arc", "a750"} <= right:
                return True
            if {"arc", "b580"} <= left and {"arc", "b580"} <= right:
                return True
            if left and right and (left <= right or right <= left):
                return True
        # Match Intel lspci + clinfo via PCI device id when names differ.
        if gpu.vendor == "intel" and candidate.vendor == "intel":
            left_id = _intel_device_id_from_gpu(gpu)
            right_id = _intel_device_id_from_gpu(candidate)
            if left_id and right_id and left_id == right_id:
                return True
    return False
