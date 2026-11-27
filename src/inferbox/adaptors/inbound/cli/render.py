from __future__ import annotations

from rich.console import Console
from rich.table import Table

from inferbox.domain.models.application import ApplicationRecord
from inferbox.domain.models.compatibility import (
    CompatibilityReport,
    FindingSeverity,
    OverallStatus,
)
from inferbox.domain.models.environment import EnvironmentRecord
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
    table.add_row("CPU", _cpu_summary(profile.cpu), profile.cpu.status.value)
    if profile.cpu.virtualised:
        table.add_row(
            "Hypervisor",
            profile.cpu.hypervisor or "virtualised",
            profile.cpu.status.value,
        )
        table.add_row(
            "vCPUs",
            _vcpu_summary(profile.cpu),
            profile.cpu.status.value,
        )
        table.add_row(
            "Host CPU",
            profile.cpu.host_model
            or "not exposed to guest (use host-passthrough / host-model to reveal)",
            ProbeStatus.OK.value
            if profile.cpu.host_model
            else ProbeStatus.MISSING.value,
        )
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
        value = runtime.version or runtime.detail or runtime.path or "—"
        table.add_row(runtime.name.upper(), value, runtime.status.value)
    for py in profile.python_installs:
        value = py.version or py.detail or "—"
        if py.executable:
            value = f"{value} ({py.executable})"
        table.add_row("Python", value, py.status.value)

    console.print(table)
    console.print()


def render_check(report: CompatibilityReport, *, as_json: bool) -> None:
    if as_json:
        console.print_json(report.model_dump_json(indent=2))
        return

    console.print()
    console.print(
        f"[bold]Inferbox Compatibility Check[/bold] — {report.application_name}"
    )
    console.print()
    console.print(
        f"Status: {_overall_style(report.overall_status)}{report.overall_status.value}[/]"
    )

    if report.recommended is not None:
        plan = report.recommended
        console.print(
            f"Recommended: [bold]{plan.backend}[/bold] "
            f"({plan.confidence.value}) — {plan.reason}"
        )
        if plan.verified_configuration_id:
            console.print(f"  verified config: {plan.verified_configuration_id}")
        if plan.torch_index_url:
            console.print(f"  torch index: {plan.torch_index_url}")
        if plan.default_args:
            console.print(f"  launch defaults: {' '.join(plan.default_args)}")
        if plan.required_env:
            rendered = " ".join(
                f"{key}={value}" for key, value in plan.required_env.items()
            )
            console.print(f"  required env: {rendered}")
        for note in plan.notes:
            console.print(f"  note: {note}")
    else:
        console.print("Recommended: [red]none[/red]")

    console.print()
    console.print("[bold]FINDINGS[/bold]")
    for finding in report.findings:
        console.print(
            f"  {_finding_marker(finding.severity)} {finding.code}: {finding.message}"
        )

    if report.alternatives:
        console.print()
        console.print("[bold]OTHER BACKENDS[/bold]")
        table = Table(show_header=True, header_style="bold", box=None, pad_edge=False)
        table.add_column("Backend")
        table.add_column("Confidence")
        table.add_column("Selectable")
        table.add_column("Reason")
        for plan in report.alternatives:
            table.add_row(
                plan.backend,
                plan.confidence.value,
                "yes" if plan.selectable else "no",
                plan.reason,
            )
        console.print(table)

    console.print()
    console.print("[bold]PYTHON[/bold]")
    console.print(f"  required: {', '.join(report.python_versions_required) or '—'}")
    console.print(f"  detected: {', '.join(report.python_versions_detected) or 'none'}")

    if report.packages:
        console.print()
        console.print("[bold]PACKAGES (manifest)[/bold]")
        for name, constraint in report.packages.items():
            console.print(f"  {name}: {constraint}")

    if report.sources:
        console.print()
        console.print("[bold]SOURCES[/bold]")
        for claim, source in report.sources.items():
            console.print(f"  {claim}: {source}")

    console.print()


def render_environment_list(records: list[EnvironmentRecord]) -> None:
    console.print()
    console.print("[bold]Inferbox Environments[/bold]")
    console.print()
    if not records:
        console.print("No environments provisioned yet.")
        console.print("Create one with: inferbox env create <app>")
        console.print()
        return

    table = Table(show_header=True, header_style="bold", box=None, pad_edge=False)
    table.add_column("Application")
    table.add_column("Backend")
    table.add_column("Python")
    table.add_column("Status")
    table.add_column("Path")
    for record in records:
        table.add_row(
            record.application_id,
            record.backend,
            record.python_version,
            record.status.value,
            record.path,
        )
    console.print(table)
    console.print()


def render_environment(record: EnvironmentRecord) -> None:
    console.print()
    console.print(f"[bold]Inferbox Environment[/bold] — {record.application_name}")
    console.print()
    table = Table(show_header=False, box=None, pad_edge=False)
    table.add_column("Field")
    table.add_column("Value")
    table.add_row("Application", record.application_id)
    table.add_row("Backend", f"{record.backend} ({record.confidence.value})")
    table.add_row("Python", record.python_version)
    table.add_row("Status", record.status.value)
    table.add_row("Path", record.path)
    table.add_row("Executable", record.python_executable)
    if record.verified_configuration_id:
        table.add_row("Verified config", record.verified_configuration_id)
    if record.required_env:
        rendered = " ".join(
            f"{key}={value}" for key, value in record.required_env.items()
        )
        table.add_row("Required env", rendered)
    table.add_row("Created", record.created_at)
    table.add_row("Updated", record.updated_at)
    console.print(table)

    if record.packages_installed:
        console.print()
        console.print("[bold]PACKAGES[/bold]")
        for name, constraint in record.packages_installed.items():
            console.print(f"  {name}: {constraint}")

    if record.notes:
        console.print()
        console.print("[bold]NOTES[/bold]")
        for note in record.notes:
            console.print(f"  - {note}")
    console.print()


def render_application_list(records: list[ApplicationRecord]) -> None:
    console.print()
    console.print("[bold]Inferbox Applications[/bold]")
    console.print()
    if not records:
        console.print("No applications installed yet.")
        console.print("Install one with: inferbox install <app>")
        console.print()
        return

    table = Table(show_header=True, header_style="bold", box=None, pad_edge=False)
    table.add_column("Application")
    table.add_column("Backend")
    table.add_column("Status")
    table.add_column("Environment")
    for record in records:
        table.add_row(
            record.application_id,
            f"{record.backend} ({record.confidence.value})",
            record.status.value,
            record.environment_path,
        )
    console.print(table)
    console.print()


def render_application(record: ApplicationRecord) -> None:
    console.print()
    console.print(f"[bold]Inferbox Application[/bold] — {record.application_name}")
    console.print()
    table = Table(show_header=False, box=None, pad_edge=False)
    table.add_column("Field")
    table.add_column("Value")
    table.add_row("Application", record.application_id)
    table.add_row("Backend", f"{record.backend} ({record.confidence.value})")
    table.add_row("Status", record.status.value)
    table.add_row("Environment", record.environment_path)
    table.add_row("Executable", record.python_executable)
    if record.verified_configuration_id:
        table.add_row("Verified config", record.verified_configuration_id)
    if record.required_env:
        rendered = " ".join(
            f"{key}={value}" for key, value in record.required_env.items()
        )
        table.add_row("Required env", rendered)
    table.add_row("Installed", record.installed_at)
    table.add_row("Updated", record.updated_at)
    console.print(table)
    console.print()


def _overall_style(status: OverallStatus) -> str:
    return {
        OverallStatus.READY: "[green]",
        OverallStatus.POSSIBLE: "[yellow]",
        OverallStatus.FALLBACK: "[yellow]",
        OverallStatus.BLOCKED: "[red]",
    }[status]


def _finding_marker(severity: FindingSeverity) -> str:
    return {
        FindingSeverity.INFO: "[green]OK[/green]",
        FindingSeverity.WARNING: "[yellow]WARN[/yellow]",
        FindingSeverity.ERROR: "[red]ERR[/red]",
    }[severity]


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
    if cpu.virtualised:
        parts: list[str] = []
        if cpu.host_model:
            parts.append(cpu.host_model)
            parts.append(f"via {cpu.hypervisor or 'VM'}")
        else:
            parts.append(cpu.model or "virtual CPU")
        if cpu.cores_logical:
            parts.append(f"{cpu.cores_logical} vCPUs")
        if cpu.frequency_mhz:
            parts.append(_format_mhz(cpu.frequency_mhz))
        return " · ".join(parts)
    parts = [cpu.model or cpu.detail or "unknown"]
    if cpu.cores_logical and cpu.cores_physical:
        if cpu.cores_logical != cpu.cores_physical:
            parts.append(f"({cpu.cores_physical}C/{cpu.cores_logical}T)")
        else:
            parts.append(f"({cpu.cores_logical} cores)")
    elif cpu.cores_logical:
        parts.append(f"({cpu.cores_logical} cores)")
    if cpu.frequency_mhz:
        parts.append(_format_mhz(cpu.frequency_mhz))
    return " ".join(parts)


def _vcpu_summary(cpu: CpuInfo) -> str:
    parts: list[str] = []
    if cpu.cores_logical:
        parts.append(str(cpu.cores_logical))
    if cpu.frequency_mhz:
        parts.append(_format_mhz(cpu.frequency_mhz))
    return " · ".join(parts) if parts else "—"


def _format_mhz(value: float) -> str:
    if value >= 1000:
        return f"{value / 1000:.2f} GHz"
    return f"{value:.0f} MHz"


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
