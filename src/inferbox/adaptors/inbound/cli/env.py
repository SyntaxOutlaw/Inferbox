from __future__ import annotations

import typer

from inferbox.adaptors.inbound.cli.render import (
    render_environment,
    render_environment_list,
)
from inferbox.adaptors.inbound.dependencies import (
    get_environment_manager,
    get_hardware_inspector,
    get_manifest_catalog,
)
from inferbox.domain.errors import (
    ApplicationNotFound,
    CompatibilityBlocked,
    EnvironmentExists,
    EnvironmentNotFound,
    EnvironmentProvisionError,
    UnsupportedPlatform,
)
from inferbox.domain.models.environment import EnvironmentRecord
from inferbox.domain.services import environment_service
from inferbox.ports.environments import EnvironmentManager
from inferbox.ports.hardware import HardwareInspector
from inferbox.ports.manifests import ManifestCatalog


def execute_list(*, manager: EnvironmentManager) -> list[EnvironmentRecord]:
    records = environment_service.list_environments(manager)
    render_environment_list(records)
    return records


def execute_inspect(
    application_id: str, *, manager: EnvironmentManager
) -> EnvironmentRecord:
    record = environment_service.inspect_environment(application_id, manager=manager)
    render_environment(record)
    return record


def execute_create(
    application_id: str,
    *,
    inspector: HardwareInspector,
    catalog: ManifestCatalog,
    manager: EnvironmentManager,
    force: bool = False,
) -> EnvironmentRecord:
    record = environment_service.create_environment(
        application_id,
        inspector=inspector,
        catalog=catalog,
        manager=manager,
        force=force,
    )
    render_environment(record)
    return record


def execute_remove(application_id: str, *, manager: EnvironmentManager) -> None:
    environment_service.remove_environment(application_id, manager=manager)


def execute_repair(
    application_id: str,
    *,
    inspector: HardwareInspector,
    catalog: ManifestCatalog,
    manager: EnvironmentManager,
) -> EnvironmentRecord:
    record = environment_service.repair_environment(
        application_id,
        inspector=inspector,
        catalog=catalog,
        manager=manager,
    )
    render_environment(record)
    return record


def register(app: typer.Typer) -> None:
    env_app = typer.Typer(
        name="env",
        help="Manage isolated application environments.",
        no_args_is_help=True,
    )
    app.add_typer(env_app)

    @env_app.command("list")
    def list_environments() -> None:
        """List provisioned environments."""
        execute_list(manager=_manager())

    @env_app.command("inspect")
    def inspect(application: str = typer.Argument(help="Application id")) -> None:
        """Show details for one environment."""
        try:
            execute_inspect(application, manager=_manager())
        except EnvironmentNotFound as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2) from err

    @env_app.command("create")
    def create(
        application: str = typer.Argument(help="Application id"),
        force: bool = typer.Option(
            False,
            "--force",
            help="Recreate if the environment already exists.",
        ),
    ) -> None:
        """Create an isolated environment from a compatibility plan."""
        inspector, catalog, manager = _ports()
        try:
            execute_create(
                application,
                inspector=inspector,
                catalog=catalog,
                manager=manager,
                force=force,
            )
        except ApplicationNotFound as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2) from err
        except EnvironmentExists as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            typer.secho("Use --force to recreate.", err=True)
            raise typer.Exit(code=1) from err
        except CompatibilityBlocked as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1) from err
        except EnvironmentProvisionError as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1) from err

    @env_app.command("remove")
    def remove(application: str = typer.Argument(help="Application id")) -> None:
        """Remove an environment and its files."""
        try:
            execute_remove(application, manager=_manager())
        except EnvironmentNotFound as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2) from err
        typer.echo(f"removed environment: {application}")

    @env_app.command("repair")
    def repair(application: str = typer.Argument(help="Application id")) -> None:
        """Recreate an environment from a fresh compatibility plan."""
        inspector, catalog, manager = _ports()
        try:
            execute_repair(
                application,
                inspector=inspector,
                catalog=catalog,
                manager=manager,
            )
        except EnvironmentNotFound as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2) from err
        except (
            ApplicationNotFound,
            CompatibilityBlocked,
            EnvironmentProvisionError,
        ) as err:
            typer.secho(str(err), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1) from err


def _manager() -> EnvironmentManager:
    try:
        return get_environment_manager()
    except UnsupportedPlatform as err:
        typer.secho(str(err), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from err


def _ports() -> tuple[HardwareInspector, ManifestCatalog, EnvironmentManager]:
    try:
        return (
            get_hardware_inspector(),
            get_manifest_catalog(),
            get_environment_manager(),
        )
    except UnsupportedPlatform as err:
        typer.secho(str(err), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from err
