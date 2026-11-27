from __future__ import annotations

import typer

from inferbox.adaptors.inbound.cli.render import render_doctor
from inferbox.adaptors.inbound.dependencies import get_hardware_inspector
from inferbox.domain.errors import UnsupportedPlatform
from inferbox.domain.services import diagnostics_service
from inferbox.ports.hardware import HardwareInspector


def execute_doctor(*, as_json: bool, inspector: HardwareInspector) -> None:
    report = diagnostics_service.run_doctor(inspector)
    render_doctor(report, as_json=as_json)


def register(app: typer.Typer) -> None:
    @app.command("doctor")
    def doctor(
        as_json: bool = typer.Option(
            False,
            "--json",
            help="Emit the diagnostic report as JSON.",
        ),
    ) -> None:
        """Inspect this machine and print a hardware diagnostic report."""
        try:
            inspector = get_hardware_inspector()
        except UnsupportedPlatform as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2) from err

        execute_doctor(as_json=as_json, inspector=inspector)
