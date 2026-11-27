from __future__ import annotations

from inferbox.domain.errors import ApplicationNotFound
from inferbox.domain.models.compatibility import (
    BackendPlan,
    CompatibilityReport,
    Confidence,
    Finding,
    FindingSeverity,
    OverallStatus,
)
from inferbox.domain.models.hardware import (
    ComputeRuntime,
    HardwareProfile,
    ProbeStatus,
)
from inferbox.domain.models.manifest import (
    ApplicationManifest,
    GpuBackendRequirement,
    VerifiedConfiguration,
)
from inferbox.domain.services import torch_index_service
from inferbox.ports.hardware import HardwareInspector
from inferbox.ports.manifests import ManifestCatalog, ManifestNotFound

_CONFIDENCE_RANK = {
    Confidence.VERIFIED: 0,
    Confidence.SUPPORTED: 1,
    Confidence.COMMUNITY: 2,
    Confidence.UNKNOWN: 3,
    Confidence.UNSUPPORTED: 4,
}


def check_application(
    application_id: str,
    *,
    inspector: HardwareInspector,
    catalog: ManifestCatalog,
) -> CompatibilityReport:
    """Inspect the machine and resolve compatibility for an application."""
    try:
        manifest = catalog.get(application_id)
    except ManifestNotFound as err:
        raise ApplicationNotFound(application_id) from err
    profile = inspector.inspect()
    return resolve_compatibility(profile, manifest)


def resolve_compatibility(
    profile: HardwareProfile, manifest: ApplicationManifest
) -> CompatibilityReport:
    """Pure resolver: hardware profile + manifest -> explainable report."""
    findings: list[Finding] = []

    _check_os(profile, manifest, findings)
    _check_architecture(profile, manifest, findings)
    detected_python = _python_versions(profile)
    required_python = list(manifest.runtime.versions)
    python_ok = _check_python(detected_python, required_python, findings)

    plans = [
        _evaluate_backend(profile, backend, python_ok=python_ok)
        for backend in manifest.requirements.gpu.backends
    ]
    plans = [
        _apply_verified_configuration(profile, plan, manifest.verified_configurations)
        for plan in plans
    ]
    plans = [_attach_torch_index(profile, plan, findings) for plan in plans]
    plans = [_attach_default_args(profile, plan, manifest) for plan in plans]
    selectable = [plan for plan in plans if plan.selectable]
    # Prefer a usable GPU backend over CPU, then stronger confidence.
    selectable.sort(
        key=lambda plan: (
            0 if plan.backend != "cpu" else 1,
            _CONFIDENCE_RANK[plan.confidence],
            plan.backend,
        )
    )
    recommended = selectable[0] if selectable else None
    alternatives = [plan for plan in plans if plan is not recommended]

    if (
        any(f.severity == FindingSeverity.ERROR for f in findings) and not selectable
    ) or recommended is None:
        overall = OverallStatus.BLOCKED
    elif recommended.backend == "cpu" and any(
        plan.backend != "cpu" and not plan.selectable for plan in plans
    ):
        overall = OverallStatus.FALLBACK
    elif recommended.confidence in {Confidence.VERIFIED, Confidence.SUPPORTED}:
        overall = OverallStatus.READY
    else:
        overall = OverallStatus.POSSIBLE

    if recommended is not None:
        findings.append(
            Finding(
                code="recommended_backend",
                severity=FindingSeverity.INFO,
                message=(
                    f"Recommended backend: {recommended.backend} "
                    f"({recommended.confidence.value}) — {recommended.reason}"
                ),
            )
        )
        if recommended.verified_configuration_id:
            findings.append(
                Finding(
                    code="verified_configuration",
                    severity=FindingSeverity.INFO,
                    message=(
                        "Matched verified configuration "
                        f"'{recommended.verified_configuration_id}'"
                    ),
                )
            )
        if recommended.torch_index_url:
            findings.append(
                Finding(
                    code="torch_index",
                    severity=FindingSeverity.INFO,
                    message=f"Torch wheel index: {recommended.torch_index_url}",
                )
            )
        if recommended.default_args:
            findings.append(
                Finding(
                    code="launch_defaults",
                    severity=FindingSeverity.INFO,
                    message=("Launch defaults: " + " ".join(recommended.default_args)),
                )
            )

    return CompatibilityReport(
        application_id=manifest.id,
        application_name=manifest.name,
        overall_status=overall,
        recommended=recommended,
        alternatives=alternatives,
        findings=findings,
        python_versions_required=required_python,
        python_versions_detected=detected_python,
        packages=dict(manifest.packages),
        sources=dict(manifest.sources),
        matched_verified_configuration_id=(
            recommended.verified_configuration_id if recommended else None
        ),
    )


def _check_os(
    profile: HardwareProfile,
    manifest: ApplicationManifest,
    findings: list[Finding],
) -> None:
    system = (profile.os.system or "").lower()
    allowed = {item.lower() for item in manifest.requirements.os}
    if system and system not in allowed:
        findings.append(
            Finding(
                code="os_unsupported",
                severity=FindingSeverity.ERROR,
                message=f"OS '{profile.os.system}' is not in {sorted(allowed)}",
            )
        )
    else:
        findings.append(
            Finding(
                code="os_ok",
                severity=FindingSeverity.INFO,
                message=f"OS {profile.os.distribution or profile.os.system} accepted",
            )
        )


def _check_architecture(
    profile: HardwareProfile,
    manifest: ApplicationManifest,
    findings: list[Finding],
) -> None:
    arch = profile.os.architecture or profile.cpu.architecture
    allowed = set(manifest.requirements.architectures)
    if arch and arch not in allowed:
        findings.append(
            Finding(
                code="arch_unsupported",
                severity=FindingSeverity.ERROR,
                message=f"Architecture '{arch}' is not in {sorted(allowed)}",
            )
        )
    else:
        findings.append(
            Finding(
                code="arch_ok",
                severity=FindingSeverity.INFO,
                message=f"Architecture {arch or 'unknown'} accepted",
            )
        )


def _python_versions(profile: HardwareProfile) -> list[str]:
    versions: list[str] = []
    for install in profile.python_installs:
        if install.status in {ProbeStatus.MISSING, ProbeStatus.ERROR}:
            continue
        if not install.version:
            continue
        major_minor = _major_minor(install.version)
        if major_minor and major_minor not in versions:
            versions.append(major_minor)
    return versions


def _check_python(
    detected: list[str],
    required: list[str],
    findings: list[Finding],
) -> bool:
    if not required:
        return True
    matches = [version for version in detected if version in required]
    if matches:
        findings.append(
            Finding(
                code="python_ok",
                severity=FindingSeverity.INFO,
                message=f"Compatible Python detected: {', '.join(matches)}",
            )
        )
        return True
    findings.append(
        Finding(
            code="python_missing",
            severity=FindingSeverity.WARNING,
            message=(
                "No compatible Python on PATH. Required "
                f"{', '.join(required)}; detected "
                f"{', '.join(detected) if detected else 'none'}. "
                "Inferbox can install a matching version during environment setup."
            ),
        )
    )
    return False


def _evaluate_backend(
    profile: HardwareProfile,
    requirement: GpuBackendRequirement,
    *,
    python_ok: bool,
) -> BackendPlan:
    notes = [requirement.notes] if requirement.notes else []

    if requirement.confidence is Confidence.UNSUPPORTED:
        return BackendPlan(
            backend=requirement.id,
            confidence=requirement.confidence,
            selectable=False,
            reason="Marked unsupported in the application manifest",
            notes=notes,
        )

    if requirement.id == "cpu":
        cpu_index = torch_index_service.resolve_torch_index("cpu", profile)
        return BackendPlan(
            backend="cpu",
            confidence=requirement.confidence,
            selectable=True,
            reason="CPU execution is available without a GPU",
            notes=notes,
            torch_index_url=cpu_index.index_url,
        )

    gpus = [
        gpu
        for gpu in profile.gpus
        if gpu.status not in {ProbeStatus.MISSING, ProbeStatus.ERROR}
        and (not requirement.vendors or gpu.vendor in requirement.vendors)
    ]
    if not gpus:
        return BackendPlan(
            backend=requirement.id,
            confidence=requirement.confidence,
            selectable=False,
            reason=f"No matching {requirement.id.upper()} GPU detected",
            notes=notes,
        )

    gpu = gpus[0]
    min_vram = requirement.min_vram_bytes
    if (
        min_vram is not None
        and gpu.vram_bytes is not None
        and gpu.vram_bytes < min_vram
    ):
        return BackendPlan(
            backend=requirement.id,
            confidence=requirement.confidence,
            selectable=False,
            reason=(
                f"{gpu.model or 'GPU'} has insufficient VRAM "
                f"({gpu.vram_bytes} < {min_vram} bytes)"
            ),
            notes=notes,
        )
    if min_vram is not None and gpu.vram_bytes is None:
        notes.append(
            "VRAM could not be measured; minimum VRAM requirement not verified"
        )

    if requirement.requires_runtime:
        runtime = _find_runtime(profile.compute_runtimes, requirement.requires_runtime)
        if runtime is None or runtime.status in {
            ProbeStatus.MISSING,
            ProbeStatus.ERROR,
        }:
            return BackendPlan(
                backend=requirement.id,
                confidence=requirement.confidence,
                selectable=False,
                reason=(
                    f"{gpu.model or 'GPU'} detected but required runtime "
                    f"'{requirement.requires_runtime}' was not found"
                ),
                notes=notes,
            )
        if runtime.version:
            notes.append(f"Detected {runtime.name} {runtime.version}")

    if not python_ok:
        notes.append("A compatible Python version still needs to be provisioned")

    reason = (
        f"{gpu.model or 'GPU'} looks usable for {requirement.id.upper()} "
        f"({requirement.confidence.value})"
    )
    if gpu.architecture:
        reason += f"; architecture {gpu.architecture}"

    return BackendPlan(
        backend=requirement.id,
        confidence=requirement.confidence,
        selectable=True,
        reason=reason,
        notes=[note for note in notes if note],
    )


def _apply_verified_configuration(
    profile: HardwareProfile,
    plan: BackendPlan,
    verified_configurations: list[VerifiedConfiguration],
) -> BackendPlan:
    if not plan.selectable:
        return plan
    for config in verified_configurations:
        if config.backend != plan.backend:
            continue
        if not _verified_configuration_matches(profile, config):
            continue
        notes = list(plan.notes)
        if config.notes:
            notes.append(config.notes)
        if config.env:
            rendered = ", ".join(f"{key}={value}" for key, value in config.env.items())
            notes.append(f"Required env: {rendered}")
        notes.append(f"Verified config source: {config.source}")
        updates: dict = {
            "confidence": Confidence.VERIFIED,
            "reason": (
                f"Matches verified configuration '{config.id}' for {config.backend}"
            ),
            "notes": notes,
            "verified_configuration_id": config.id,
            "required_env": dict(config.env),
        }
        if config.torch_index_url:
            notes.append(f"Torch index from verified config: {config.torch_index_url}")
            updates["notes"] = notes
            updates["torch_index_url"] = config.torch_index_url
        if config.default_args:
            updates["default_args"] = list(config.default_args)
        return plan.model_copy(update=updates)
    return plan


def _attach_default_args(
    profile: HardwareProfile,
    plan: BackendPlan,
    manifest: ApplicationManifest,
) -> BackendPlan:
    if not plan.selectable:
        return plan

    args = list(plan.default_args)
    launch = manifest.launch
    if (
        plan.backend == "cuda"
        and launch is not None
        and launch.cuda_pre_volta_args
        and torch_index_service.is_cuda_pre_volta(profile)
    ):
        # Verified/config args win when the same flag is already present.
        args = _merge_arg_lists(launch.cuda_pre_volta_args, args)
        notes = [
            *plan.notes,
            (
                "Pre-Volta CUDA GPU: applying launch compute defaults "
                f"({' '.join(launch.cuda_pre_volta_args)})"
            ),
        ]
        return plan.model_copy(update={"default_args": args, "notes": notes})
    return plan.model_copy(update={"default_args": args})


def _merge_arg_lists(base: list[str], override: list[str]) -> list[str]:
    """Like launch-arg merge: override flags replace base flags."""
    override_flags: set[str] = set()
    for token in override:
        if token.startswith("-"):
            override_flags.add(token.split("=", 1)[0])

    merged: list[str] = []
    index = 0
    while index < len(base):
        token = base[index]
        if token.startswith("-"):
            flag = token.split("=", 1)[0]
            takes_value = (
                "=" not in token
                and index + 1 < len(base)
                and not base[index + 1].startswith("-")
            )
            if flag in override_flags:
                index += 2 if takes_value else 1
                continue
            merged.append(token)
            if takes_value:
                merged.append(base[index + 1])
                index += 2
            else:
                index += 1
            continue
        merged.append(token)
        index += 1
    return [*merged, *override]


def _attach_torch_index(
    profile: HardwareProfile,
    plan: BackendPlan,
    findings: list[Finding],
) -> BackendPlan:
    if not plan.selectable:
        return plan
    if plan.torch_index_url:
        return plan

    resolution = torch_index_service.resolve_torch_index(plan.backend, profile)
    if resolution.index_url is None:
        if plan.backend == "cpu":
            return plan
        notes = [*plan.notes, resolution.reason]
        findings.append(
            Finding(
                code="torch_index_unavailable",
                severity=FindingSeverity.WARNING,
                message=(
                    f"{plan.backend} backend has no compatible torch index: "
                    f"{resolution.reason}"
                ),
            )
        )
        return plan.model_copy(
            update={
                "selectable": False,
                "reason": resolution.reason,
                "notes": notes,
                "torch_index_url": None,
            }
        )

    notes = [*plan.notes, resolution.reason]
    return plan.model_copy(
        update={
            "torch_index_url": resolution.index_url,
            "notes": notes,
        }
    )


def _verified_configuration_matches(
    profile: HardwareProfile, config: VerifiedConfiguration
) -> bool:
    match = config.match
    system = (profile.os.system or "").lower()
    if match.os_systems and system not in {item.lower() for item in match.os_systems}:
        return False

    if match.distribution_ids:
        distro = (profile.os.distribution_id or "").lower()
        if distro not in {item.lower() for item in match.distribution_ids}:
            return False

    gpus = [
        gpu
        for gpu in profile.gpus
        if gpu.status not in {ProbeStatus.MISSING, ProbeStatus.ERROR}
    ]
    if match.gpu_vendors and not any(gpu.vendor in match.gpu_vendors for gpu in gpus):
        return False
    if match.gpu_architectures:
        architectures = {gpu.architecture for gpu in gpus if gpu.architecture}
        if not architectures.intersection(match.gpu_architectures):
            return False

    if match.requires_runtime:
        runtime = _find_runtime(profile.compute_runtimes, match.requires_runtime)
        if runtime is None or runtime.status in {
            ProbeStatus.MISSING,
            ProbeStatus.ERROR,
        }:
            return False
    return True


def _find_runtime(runtimes: list[ComputeRuntime], name: str) -> ComputeRuntime | None:
    for runtime in runtimes:
        if runtime.name == name:
            return runtime
    return None


def _major_minor(version: str) -> str | None:
    parts = version.split(".")
    if len(parts) < 2:
        return None
    if not (parts[0].isdigit() and parts[1].isdigit()):
        return None
    return f"{parts[0]}.{parts[1]}"
