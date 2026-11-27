from __future__ import annotations

import typer

from inferbox.adaptors.inbound.cli.render import (
    render_application,
    render_application_list,
)
from inferbox.adaptors.inbound.dependencies import (
    get_application_manager,
    get_environment_manager,
    get_hardware_inspector,
    get_manifest_catalog,
)
from inferbox.domain.errors import (
    ApplicationLaunchError,
    ApplicationNotFound,
    ApplicationNotInstalled,
    CompatibilityBlocked,
    EnvironmentProvisionError,
    UnsupportedPlatform,
)
from inferbox.domain.models.application import ApplicationRecord, LaunchResult
from inferbox.domain.services import application_service
from inferbox.ports.applications import ApplicationManager
from inferbox.ports.environments import EnvironmentManager
from inferbox.ports.hardware import HardwareInspector
from inferbox.ports.manifests import ManifestCatalog


def execute_list(*, applications: ApplicationManager) -> list[ApplicationRecord]:
    records = application_service.list_applications(applications)
    render_application_list(records)
    return records


def execute_install(
    application_id: str,
    *,
    inspector: HardwareInspector,
    catalog: ManifestCatalog,
    environments: EnvironmentManager,
    applications: ApplicationManager,
    force: bool = False,
) -> ApplicationRecord:
    record = application_service.install_application(
        application_id,
        inspector=inspector,
        catalog=catalog,
        environments=environments,
        applications=applications,
        force=force,
    )
    render_application(record)
    return record


def execute_uninstall(
    application_id: str,
    *,
    environments: EnvironmentManager,
    applications: ApplicationManager,
) -> None:
    application_service.uninstall_application(
        application_id,
        environments=environments,
        applications=applications,
    )


def execute_run(
    application_id: str,
    args: list[str],
    *,
    catalog: ManifestCatalog,
    environments: EnvironmentManager,
    applications: ApplicationManager,
) -> LaunchResult:
    return application_service.run_application(
        application_id,
        args,
        catalog=catalog,
        environments=environments,
        applications=applications,
    )


def register(app: typer.Typer) -> None:
    @app.command("list")
    def list_applications() -> None:
        """List installed applications."""
        execute_list(applications=_applications())

    @app.command("install")
    def install(
        application: str = typer.Argument(help="Application id, e.g. whisperx"),
        force: bool = typer.Option(
            False,
            "--force",
            help="Recreate the environment even if one already exists.",
        ),
    ) -> None:
        """Install an application, creating its environment if needed."""
        inspector, catalog, environments, applications = _ports()
        try:
            execute_install(
                application,
                inspector=inspector,
                catalog=catalog,
                environments=environments,
                applications=applications,
                force=force,
            )
        except ApplicationNotFound as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2) from err
        except (CompatibilityBlocked, EnvironmentProvisionError) as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1) from err

    @app.command("uninstall")
    def uninstall(
        application: str = typer.Argument(help="Application id, e.g. whisperx"),
    ) -> None:
        """Remove an application and its environment."""
        environments, applications = _env_and_apps()
        try:
            execute_uninstall(
                application,
                environments=environments,
                applications=applications,
            )
        except ApplicationNotInstalled as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2) from err
        typer.echo(f"uninstalled: {application}")

    @app.command(
        "run",
        context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
    )
    def run(
        ctx: typer.Context,
        application: str = typer.Argument(help="Application id, e.g. whisperx"),
    ) -> None:
        """Run an installed application. Pass app args after the name."""
        catalog = get_manifest_catalog()
        environments, applications = _env_and_apps()
        try:
            result = execute_run(
                application,
                list(ctx.args),
                catalog=catalog,
                environments=environments,
                applications=applications,
            )
        except ApplicationNotFound as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2) from err
        except ApplicationNotInstalled as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            typer.secho(
                f"Install first: inferbox install {application}",
                err=True,
            )
            raise typer.Exit(code=2) from err
        except ApplicationLaunchError as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1) from err

        if result.exit_code != 0:
            raise typer.Exit(code=result.exit_code)


def _applications() -> ApplicationManager:
    try:
        return get_application_manager()
    except UnsupportedPlatform as err:
        typer.secho(str(err), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from err


def _env_and_apps() -> tuple[EnvironmentManager, ApplicationManager]:
    try:
        return get_environment_manager(), get_application_manager()
    except UnsupportedPlatform as err:
        typer.secho(str(err), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from err


def _ports() -> tuple[
    HardwareInspector, ManifestCatalog, EnvironmentManager, ApplicationManager
]:
    try:
        return (
            get_hardware_inspector(),
            get_manifest_catalog(),
            get_environment_manager(),
            get_application_manager(),
        )
    except UnsupportedPlatform as err:
        typer.secho(str(err), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from err
