from __future__ import annotations

from typing import Annotated

import typer

from inferbox import __version__
from inferbox.adaptors.inbound.cli import apps as apps_command
from inferbox.adaptors.inbound.cli import check as check_command
from inferbox.adaptors.inbound.cli import doctor as doctor_command
from inferbox.adaptors.inbound.cli import env as env_command

app = typer.Typer(
    name="inferbox",
    help="Hardware-aware environment manager for local AI.",
    epilog=f"inferbox version: {__version__}",
    no_args_is_help=True,
    add_completion=False,
)


def _print_version() -> None:
    typer.echo(f"inferbox {__version__}")


def _version_option(value: bool) -> bool:
    if value:
        _print_version()
        raise typer.Exit(0)
    return value


@app.callback()
def main_callback(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            help="Show version and exit.",
            callback=_version_option,
            is_eager=True,
        ),
    ] = False,
) -> None:
    """Hardware-aware environment manager for local AI."""


@app.command("version")
def version_command() -> None:
    """Show the Inferbox version."""
    _print_version()


doctor_command.register(app)
check_command.register(app)
env_command.register(app)
apps_command.register(app)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
