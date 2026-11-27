from __future__ import annotations

from inferbox.domain.errors import (
    ApplicationNotFound,
    CompatibilityBlocked,
    EnvironmentExists,
    EnvironmentNotFound,
)
from inferbox.domain.errors import (
    EnvironmentProvisionError as DomainProvisionError,
)
from inferbox.domain.models.compatibility import CompatibilityReport, OverallStatus
from inferbox.domain.models.environment import EnvironmentPlan, EnvironmentRecord
from inferbox.domain.models.manifest import ApplicationManifest
from inferbox.domain.services import compatibility_service
from inferbox.ports.environments import EnvironmentManager
from inferbox.ports.environments import (
    EnvironmentProvisionError as PortProvisionError,
)
from inferbox.ports.hardware import HardwareInspector
from inferbox.ports.manifests import ManifestCatalog, ManifestNotFound

_TORCH_INDEX = {
    # cu126 has torch 2.8 and still includes Pascal (e.g. GTX 1060).
    "cuda": "https://download.pytorch.org/whl/cu126",
    "rocm": "https://download.pytorch.org/whl/rocm6.3",
    "cpu": "https://download.pytorch.org/whl/cpu",
}


def list_environments(manager: EnvironmentManager) -> list[EnvironmentRecord]:
    return manager.list()


def inspect_environment(
    application_id: str, *, manager: EnvironmentManager
) -> EnvironmentRecord:
    record = manager.get(application_id)
    if record is None:
        raise EnvironmentNotFound(application_id)
    return record


def create_environment(
    application_id: str,
    *,
    inspector: HardwareInspector,
    catalog: ManifestCatalog,
    manager: EnvironmentManager,
    force: bool = False,
) -> EnvironmentRecord:
    if manager.get(application_id) is not None:
        if not force:
            raise EnvironmentExists(application_id)
        manager.remove(application_id)

    try:
        manifest = catalog.get(application_id)
    except ManifestNotFound as err:
        raise ApplicationNotFound(application_id) from err

    report = compatibility_service.check_application(
        application_id,
        inspector=inspector,
        catalog=catalog,
    )
    plan = plan_from_compatibility(report, manifest)
    try:
        return manager.create(plan)
    except PortProvisionError as err:
        raise DomainProvisionError(str(err)) from err


def remove_environment(application_id: str, *, manager: EnvironmentManager) -> None:
    if manager.get(application_id) is None:
        raise EnvironmentNotFound(application_id)
    manager.remove(application_id)


def repair_environment(
    application_id: str,
    *,
    inspector: HardwareInspector,
    catalog: ManifestCatalog,
    manager: EnvironmentManager,
) -> EnvironmentRecord:
    if manager.get(application_id) is None:
        raise EnvironmentNotFound(application_id)
    return create_environment(
        application_id,
        inspector=inspector,
        catalog=catalog,
        manager=manager,
        force=True,
    )


def plan_from_compatibility(
    report: CompatibilityReport, manifest: ApplicationManifest
) -> EnvironmentPlan:
    if report.overall_status is OverallStatus.BLOCKED or report.recommended is None:
        raise CompatibilityBlocked(
            report.application_id,
            f"no workable plan for {report.application_id}",
        )

    recommended = report.recommended
    python_version = _select_python_version(report, manifest)
    packages = dict(manifest.packages)
    torch_index_url = _TORCH_INDEX.get(recommended.backend)
    notes = list(recommended.notes)

    if recommended.verified_configuration_id:
        for config in manifest.verified_configurations:
            if config.id != recommended.verified_configuration_id:
                continue
            if config.python:
                python_version = config.python
            if config.packages:
                packages.update(config.packages)
            if config.torch_index_url:
                torch_index_url = config.torch_index_url
            break

    return EnvironmentPlan(
        application_id=manifest.id,
        application_name=manifest.name,
        backend=recommended.backend,
        confidence=recommended.confidence,
        python_version=python_version,
        packages=packages,
        required_env=dict(recommended.required_env),
        verified_configuration_id=recommended.verified_configuration_id,
        torch_index_url=torch_index_url,
        notes=notes,
    )


def _select_python_version(
    report: CompatibilityReport, manifest: ApplicationManifest
) -> str:
    required = list(manifest.runtime.versions)
    if not required:
        return "3.12"
    if report.matched_verified_configuration_id:
        for config in manifest.verified_configurations:
            if (
                config.id == report.matched_verified_configuration_id
                and config.python
                and config.python in required
            ):
                return config.python
    # Prefer the newest declared version.
    return sorted(required, key=_version_key)[-1]


def _version_key(version: str) -> tuple[int, ...]:
    parts: list[int] = []
    for piece in version.split("."):
        if piece.isdigit():
            parts.append(int(piece))
        else:
            break
    return tuple(parts)
