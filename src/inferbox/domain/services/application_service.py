from __future__ import annotations

from pathlib import Path

from inferbox.domain.errors import (
    ApplicationLaunchError as DomainLaunchError,
)
from inferbox.domain.errors import (
    ApplicationNotFound,
    ApplicationNotInstalled,
)
from inferbox.domain.models.application import (
    ApplicationRecord,
    ApplicationStatus,
    LaunchRequest,
    LaunchResult,
    new_timestamps,
)
from inferbox.domain.models.environment import EnvironmentRecord, EnvironmentStatus
from inferbox.domain.models.manifest import ApplicationManifest
from inferbox.domain.services import environment_service, torch_index_service
from inferbox.ports.applications import (
    ApplicationLaunchError as PortLaunchError,
)
from inferbox.ports.applications import ApplicationManager
from inferbox.ports.environments import EnvironmentManager
from inferbox.ports.hardware import HardwareInspector
from inferbox.ports.manifests import ManifestCatalog, ManifestNotFound


def list_applications(manager: ApplicationManager) -> list[ApplicationRecord]:
    return manager.list()


def install_application(
    application_id: str,
    *,
    inspector: HardwareInspector,
    catalog: ManifestCatalog,
    environments: EnvironmentManager,
    applications: ApplicationManager,
    force: bool = False,
) -> ApplicationRecord:
    try:
        manifest = catalog.get(application_id)
    except ManifestNotFound as err:
        raise ApplicationNotFound(application_id) from err

    environment = _ensure_environment(
        application_id,
        inspector=inspector,
        catalog=catalog,
        environments=environments,
        force=force,
    )
    installed_at, updated_at = new_timestamps()
    existing = applications.get(application_id)
    if existing is not None:
        installed_at = existing.installed_at

    record = ApplicationRecord(
        application_id=manifest.id,
        application_name=manifest.name,
        backend=environment.backend,
        confidence=environment.confidence,
        status=ApplicationStatus.INSTALLED,
        environment_path=environment.path,
        python_executable=environment.python_executable,
        required_env=dict(environment.required_env),
        verified_configuration_id=environment.verified_configuration_id,
        installed_at=installed_at,
        updated_at=updated_at,
    )
    return applications.save(record)


def uninstall_application(
    application_id: str,
    *,
    environments: EnvironmentManager,
    applications: ApplicationManager,
) -> None:
    record = applications.get(application_id)
    environment = environments.get(application_id)
    if record is None and environment is None:
        raise ApplicationNotInstalled(application_id)

    applications.remove(application_id)
    if environment is not None:
        environments.remove(application_id)


def run_application(
    application_id: str,
    args: list[str],
    *,
    catalog: ManifestCatalog,
    environments: EnvironmentManager,
    applications: ApplicationManager,
    inspector: HardwareInspector | None = None,
) -> LaunchResult:
    try:
        manifest = catalog.get(application_id)
    except ManifestNotFound as err:
        raise ApplicationNotFound(application_id) from err

    if manifest.launch is None:
        raise DomainLaunchError(
            application_id,
            f"application '{application_id}' has no launch configuration yet",
        )

    environment = environments.get(application_id)
    if environment is None or environment.status is not EnvironmentStatus.READY:
        raise ApplicationNotInstalled(application_id)

    installed = applications.get(application_id)
    if installed is None:
        # Env exists from `env create`; treat as runnable and record install lightly.
        installed_at, updated_at = new_timestamps()
        applications.save(
            ApplicationRecord(
                application_id=manifest.id,
                application_name=manifest.name,
                backend=environment.backend,
                confidence=environment.confidence,
                status=ApplicationStatus.INSTALLED,
                environment_path=environment.path,
                python_executable=environment.python_executable,
                required_env=dict(environment.required_env),
                verified_configuration_id=environment.verified_configuration_id,
                installed_at=installed_at,
                updated_at=updated_at,
            )
        )

    request = _launch_request(manifest, environment, args, inspector=inspector)
    try:
        return applications.launch(request)
    except PortLaunchError as err:
        raise DomainLaunchError(application_id, str(err)) from err


def _ensure_environment(
    application_id: str,
    *,
    inspector: HardwareInspector,
    catalog: ManifestCatalog,
    environments: EnvironmentManager,
    force: bool,
) -> EnvironmentRecord:
    existing = environments.get(application_id)
    if (
        existing is not None
        and existing.status is EnvironmentStatus.READY
        and not force
    ):
        return existing

    return environment_service.create_environment(
        application_id,
        inspector=inspector,
        catalog=catalog,
        manager=environments,
        force=existing is not None or force,
    )


def _launch_request(
    manifest: ApplicationManifest,
    environment: EnvironmentRecord,
    args: list[str],
    *,
    inspector: HardwareInspector | None = None,
) -> LaunchRequest:
    launch = manifest.launch
    if launch is None:
        raise DomainLaunchError(
            manifest.id,
            f"application '{manifest.id}' has no launch configuration yet",
        )
    launch_args = _merge_launch_args(
        _default_args_for(manifest, environment, inspector=inspector),
        args,
    )
    path_prepend = [str(Path(environment.path) / "bin")]
    # Keep the caller's working directory so relative audio/input paths resolve.
    if launch.kind == "module":
        return LaunchRequest(
            application_id=manifest.id,
            executable=environment.python_executable,
            args=["-m", launch.target, *launch_args],
            extra_env=dict(environment.required_env),
            path_prepend=path_prepend,
            cwd=None,
        )

    script = Path(environment.path) / "bin" / launch.target
    return LaunchRequest(
        application_id=manifest.id,
        executable=str(script),
        args=launch_args,
        extra_env=dict(environment.required_env),
        path_prepend=path_prepend,
        cwd=None,
    )


def _default_args_for(
    manifest: ApplicationManifest,
    environment: EnvironmentRecord,
    *,
    inspector: HardwareInspector | None = None,
) -> list[str]:
    # Recipe frozen at install/create time (includes pre-Volta CUDA compute type,
    # verified ROCm --device cpu, etc). Fall back to live hardware / verified
    # config for older environment records that predate default_args persistence.
    if environment.default_args:
        return list(environment.default_args)

    args: list[str] = []
    if (
        environment.backend == "cuda"
        and manifest.launch is not None
        and manifest.launch.cuda_pre_volta_args
        and inspector is not None
        and torch_index_service.is_cuda_pre_volta(inspector.inspect())
    ):
        args = list(manifest.launch.cuda_pre_volta_args)

    if environment.verified_configuration_id:
        for config in manifest.verified_configurations:
            if config.id == environment.verified_configuration_id:
                args = _merge_launch_args(args, list(config.default_args))
                break
    return args


def _merge_launch_args(default_args: list[str], user_args: list[str]) -> list[str]:
    """Apply verified defaults without overriding flags the user already set."""
    if not default_args:
        return list(user_args)

    user_flags = _option_flags(user_args)
    merged: list[str] = []
    index = 0
    while index < len(default_args):
        token = default_args[index]
        if token.startswith("-"):
            flag = token.split("=", 1)[0]
            takes_value = "=" not in token and _next_is_value(default_args, index)
            if flag in user_flags:
                index += 2 if takes_value else 1
                continue
            merged.append(token)
            if takes_value:
                merged.append(default_args[index + 1])
                index += 2
            else:
                index += 1
            continue
        merged.append(token)
        index += 1
    return [*merged, *user_args]


def _option_flags(args: list[str]) -> set[str]:
    flags: set[str] = set()
    for token in args:
        if token.startswith("-"):
            flags.add(token.split("=", 1)[0])
    return flags


def _next_is_value(args: list[str], index: int) -> bool:
    if index + 1 >= len(args):
        return False
    return not args[index + 1].startswith("-")
