# Inferbox architecture

How Inferbox is built. Ports and adapters: the product in the middle, hosts
and tooling on the edge, one place that wires plugs. Keep it that plain.

Copy-ready shapes live in `.cursor/skills/hexagonal/templates.md`. The
Cursor rules in `.cursor/rules/` are the short version of this document.

**Build only what the current milestone uses.** No speculative ports,
base classes or abstractions. Pieces marked *later* get built when a
feature first needs them.

---

## 1. Layout

```
src/inferbox/
├── domain/
│   ├── models/             # Pydantic DTOs: hardware profile, later manifests…
│   ├── services/           # Product logic: <feature>_service.py (plain functions)
│   └── errors.py           # Domain errors
├── ports/                  # One package per capability
│   ├── hardware/{models.py,hardware.py}
│   ├── manifests/{models.py,manifests.py}
│   ├── environments/{models.py,environments.py}
│   └── applications/{models.py,applications.py}
├── manifests/applications/<id>/
│   ├── manifest.json
│   └── verified_configs/*.json
└── adaptors/
    ├── inbound/
    │   ├── dependencies.py # The one place inbound builds outbound adaptors
    │   └── cli/            # Typer commands (doctor, check, env, install/run)
    └── outbound/
        ├── hardware/
        │   └── linux_adaptor.py      # LinuxHardwareInspector(HardwareInspector)
        ├── manifests/
        │   └── filesystem_adaptor.py # FilesystemManifestCatalog(ManifestCatalog)
        ├── environments/
        │   └── uv_adaptor.py         # UvEnvironmentManager(EnvironmentManager)
        └── applications/
            └── local_adaptor.py      # LocalApplicationManager(ApplicationManager)
```

Import rules, checked by import-linter (`make imports`):

- `domain/` imports nothing from Typer, Rich, subprocess host details, or
  platform-specific tooling modules used only in outbound adaptors.
- `ports/` imports only domain models and the stdlib (plus pydantic).
- `adaptors.outbound/` implements ports; `adaptors.inbound/` calls
  services and sees only ports, never Linux/sysfs/subprocess helpers.
- Inbound and outbound don't import each other, except
  `adaptors.inbound.dependencies`, which builds the adaptors the CLI
  depends on. Swapping Linux for Windows means a new outbound adaptor and
  a change to that one file.

---

## 2. A command, end to end

```python
# adaptors/inbound/cli/doctor.py
@app.command("doctor")
def doctor(as_json: bool = typer.Option(False, "--json")) -> None:
    inspector = get_hardware_inspector()
    report = diagnostics_service.run_doctor(inspector)
    render(report, as_json=as_json)


# domain/services/diagnostics_service.py
def run_doctor(inspector: HardwareInspector) -> DoctorReport:
    return DoctorReport(profile=inspector.inspect())
```

The CLI gets ports from `dependencies.py` and passes them into the service.
Thin inbound, ports as arguments, no outbound imports in the command module.

- **Commands are thin**: parse flags, get ports from `dependencies.py`,
  call one service, render output.
- **Services** are plain functions in
  `domain/services/<feature>_service.py`. They take ports as arguments.
  No service classes. No reading host files. No `datetime.now()` without
  passing `now` in when time matters.
- **Sync by default.** Inferbox is a local CLI; most work is process and
  filesystem I/O. Use sync functions unless a feature genuinely needs
  concurrency (later downloads, parallel probes). Do not add async until a
  feature needs it.
- **Errors**: services and ports raise typed errors; the CLI maps them to
  exit codes and messages once.

---

## 3. Models

- Domain models are plain pydantic `BaseModel`s in `domain/models/`.
- Port DTOs that are specific to a capability live in
  `ports/<capability>/models.py`. Prefer domain models when the shape *is*
  the product (e.g. a hardware profile).
- Never define `BaseModel` inside `domain/services/*`.
- Partial or unavailable facts use `None` (or an explicit status field),
  never invented defaults that look like real data.

---

## 4. Ports and adaptors

- One package per capability under `ports/<capability>/` with `models.py`
  and `<capability>.py` (ABC + port errors).
- The port is the capability (`HardwareInspector`); the adaptor is
  platform plus capability (`LinuxHardwareInspector`).
- Outbound file names end in `_adaptor.py`.
- Adaptors translate host/tooling output into port/domain DTOs. Missing
  tools are best-effort: return `None` / empty with a reason, do not crash
  the whole inspection.
- Ports have only the methods a feature calls today.
- One adaptor per port until a second platform or vendor is real.

---

## 5. Inbound surfaces

| Surface | Role |
|---|---|
| CLI (now) | Primary product interface (`doctor` / `check` / `env` / `install` / `run`) |
| Desktop UI (later) | Calls the same domain services / ports; no install logic of its own |
| API (maybe later) | Same core; another inbound adaptor |

`adaptors/inbound/dependencies.py` is the only place outbound adaptors are
constructed.

---

## 6. Milestone map (what exists when)

| Milestone | Adds |
|---|---|
| 1 — Hardware discovery | `ports.hardware`, `LinuxHardwareInspector`, `diagnostics_service`, `inferbox doctor` |
| 2 — Compatibility | `ports.manifests`, WhisperX manifest, `compatibility_service`, `inferbox check` |
| 3 — Environments | `ports.environments`, `UvEnvironmentManager`, `environment_service`, `inferbox env` |
| 4 — Applications | `ports.applications`, `LocalApplicationManager`, `application_service`, `install` / `run` / `list` / `uninstall` |
| 5 — Public release | Packaging, install script, CI, docs |

---

## 7. Testing

- Services: pass a fake that subclasses the port (or a typed mock of the
  port). Never `unittest.mock.patch("inferbox.some.module.thing")`.
- Outbound adaptors: feed fixed filesystem / command fixtures where
  practical; keep probes small and testable.
- CLI: call the service with a fake port, or invoke Typer's runner with
  dependencies overridden at the composition root.

---

## 8. Smells to reject

- Domain importing Typer, Rich rendering details, or Linux-only helpers.
- A port method taking/returning `Any`, raw `dict`, or vendor/tool types.
- CLI modules importing `adaptors.outbound`.
- A new registry/factory/base class with one user.
- Hardcoded install scripts instead of manifests once Milestone 2+ lands.
- Pretending unverified hardware/backend combos are “supported”.
