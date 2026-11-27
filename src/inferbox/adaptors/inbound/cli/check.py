from __future__ import annotations

import typer

from inferbox.adaptors.inbound.cli.render import render_check
from inferbox.adaptors.inbound.dependencies import (
    get_hardware_inspector,
    get_manifest_catalog,
)
from inferbox.domain.errors import ApplicationNotFound, UnsupportedPlatform
from inferbox.domain.models.compatibility import OverallStatus
from inferbox.domain.services import compatibility_service
from inferbox.ports.hardware import HardwareInspector
from inferbox.ports.manifests import ManifestCatalog


def execute_check(
    application_id: str,
    *,
    as_json: bool,
    inspector: HardwareInspector,
    catalog: ManifestCatalog,
) -> OverallStatus:
    report = compatibility_service.check_application(
        application_id,
        inspector=inspector,
        catalog=catalog,
    )
    render_check(report, as_json=as_json)
    return report.overall_status


def register(app: typer.Typer) -> None:
    @app.command("check")
    def check(
        application: str = typer.Argument(
            help="Application id to check, e.g. whisperx"
        ),
        as_json: bool = typer.Option(
            False,
            "--json",
            help="Emit the compatibility report as JSON.",
        ),
    ) -> None:
        """Resolve whether an application can run on this machine."""
        try:
            inspector = get_hardware_inspector()
            catalog = get_manifest_catalog()
        except UnsupportedPlatform as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2) from err

        try:
            status = execute_check(
                application,
                as_json=as_json,
                inspector=inspector,
                catalog=catalog,
            )
        except ApplicationNotFound as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            known = ", ".join(catalog.list_ids()) or "(none)"
            typer.secho(f"known applications: {known}", err=True)
            raise typer.Exit(code=2) from err

        if status is OverallStatus.BLOCKED:
            raise typer.Exit(code=1)
