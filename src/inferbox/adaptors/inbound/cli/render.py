from __future__ import annotations

from rich.console import Console
from rich.table import Table

from inferbox.domain.models.hardware import (
    CpuInfo,
    DoctorReport,
    GpuInfo,
    MemoryInfo,
    OsInfo,
    ProbeStatus,
)

console = Console()


def render_doctor(report: DoctorReport, *, as_json: bool) -> None:
    if as_json:
        console.print_json(report.model_dump_json(indent=2))
        return

    profile = report.profile
    console.print()
    console.print("[bold]Inferbox System Inspector[/bold]")
    console.print()

    _line("Host platform", _os_summary(profile.os), profile.os.status)
    _line("Processor", _cpu_summary(profile.cpu), profile.cpu.status)
    if not profile.gpus:
        _line("Graphics", "not detected", ProbeStatus.MISSING)
    else:
        for index, gpu in enumerate(profile.gpus):
            label = "Graphics" if index == 0 else f"Graphics ({index + 1})"
            _line(label, _gpu_summary(gpu), gpu.status)
    _line("Memory", _memory_summary(profile.memory), profile.memory.status)

    console.print()
    console.print("[bold]HARDWARE PROFILE[/bold]")
    table = Table(show_header=True, header_style="bold", box=None, pad_edge=False)
    table.add_column("Component")
    table.add_column("Value")
    table.add_column("Status")

    table.add_row(
        "OS",
        profile.os.distribution or profile.os.system or "—",
        profile.os.status.value,
    )
    table.add_row(
        "Architecture",
        profile.os.architecture or "—",
        profile.os.status.value,
    )
    table.add_row("CPU", profile.cpu.model or "—", profile.cpu.status.value)
    for gpu in profile.gpus:
        table.add_row("GPU", gpu.model or "—", gpu.status.value)
        table.add_row(
            "GPU architecture",
            gpu.architecture or "—",
            gpu.status.value if gpu.architecture else ProbeStatus.MISSING.value,
        )
        table.add_row(
            "VRAM",
            _format_bytes(gpu.vram_bytes),
            gpu.status.value
            if gpu.vram_bytes is not None
            else ProbeStatus.MISSING.value,
        )
        table.add_row(
            "GPU driver",
            gpu.driver or "—",
            gpu.status.value if gpu.driver else ProbeStatus.MISSING.value,
        )
    table.add_row(
        "System memory",
        _format_bytes(profile.memory.total_bytes),
        profile.memory.status.value,
    )
    for runtime in profile.compute_runtimes:
        value = runtime.version or runtime.path or runtime.detail or "—"
        table.add_row(runtime.name.upper(), value, runtime.status.value)
    for py in profile.python_installs:
        value = py.version or py.detail or "—"
        if py.executable:
            value = f"{value} ({py.executable})"
        table.add_row("Python", value, py.status.value)

    console.print(table)
    console.print()


def _line(label: str, value: str, status: ProbeStatus) -> None:
    marker = {
        ProbeStatus.OK: "[green]OK[/green]",
        ProbeStatus.PARTIAL: "[yellow]PARTIAL[/yellow]",
        ProbeStatus.MISSING: "[dim]--[/dim]",
        ProbeStatus.ERROR: "[red]ERROR[/red]",
    }[status]
    console.print(f"[ {marker} ] {label:<16} {value}")


def _os_summary(os_info: OsInfo) -> str:
    parts = [os_info.distribution or os_info.system or "unknown"]
    if os_info.architecture:
        parts.append(os_info.architecture)
    return " ".join(parts)


def _cpu_summary(cpu: CpuInfo) -> str:
    return cpu.model or cpu.detail or "unknown"


def _gpu_summary(gpu: GpuInfo) -> str:
    parts = [gpu.model or gpu.vendor or "unknown"]
    if gpu.architecture:
        parts.append(f"({gpu.architecture})")
    return " ".join(parts)


def _memory_summary(memory: MemoryInfo) -> str:
    if memory.total_bytes is None:
        return memory.detail or "unknown"
    return _format_bytes(memory.total_bytes)


def _format_bytes(value: int | None) -> str:
    if value is None:
        return "—"
    units = ["B", "KiB", "MiB", "GiB", "TiB"]
    amount = float(value)
    for unit in units:
        if amount < 1024 or unit == units[-1]:
            if unit == "B":
                return f"{int(amount)} {unit}"
            return f"{amount:.1f} {unit}"
        amount /= 1024
    return f"{value} B"
