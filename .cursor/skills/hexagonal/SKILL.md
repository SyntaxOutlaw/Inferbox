---
name: hexagonal
description: How to add ports, adaptors, services and CLI commands to Inferbox the hexagonal way. Use whenever writing or reviewing Python in src/inferbox, adding host/GPU/runtime inspection, environment provisioning, or a Typer command.
---

# Hexagonal Inferbox

Inferbox follows ports-and-adapters for a local CLI. Before writing code,
find the matching template in [templates.md](templates.md) and copy its
shape.

## The shape (never deviate)

```
domain/models/<area>.py                 pydantic DTOs
domain/services/<feature>_service.py    plain functions: (inputs, ports...) -> DTO
domain/errors.py                        domain errors
ports/<capability>/models.py            port DTOs (when not domain)
ports/<capability>/<capability>.py      ABC + port errors
adaptors/outbound/<capability>/<platform>_adaptor.py
                                        class <Platform><Capability>(<Port>)
adaptors/inbound/dependencies.py        get_<capability>() -> <Port>
adaptors/inbound/cli/                   Typer commands; thin; call services
tests/                                  fakes of PORTs; no patch("module.path")
```

Naming: the port is the capability (`HardwareInspector`); the adaptor is
platform/vendor plus capability (`LinuxHardwareInspector`).

## Rules

1. **Ports**: package per capability. `@abstractmethod` on every method,
   fully typed with pydantic/stdlib/domain types. No `Any`, no
   `*args/**kwargs`, no host/tool types on the boundary.
2. **Ports never import adaptors.**
3. **Adaptors** implement exactly one port. They translate host/tool
   output into port/domain DTOs. File name ends in `_adaptor.py`.
4. **`adaptors/inbound/dependencies.py`** is the only place adaptors are
   constructed. `get_*` is typed as the port. CLI and services never
   import `adaptors.outbound`.
5. **CLI**: under `adaptors/inbound/cli/`. Parse flags, get ports, call
   one service, render. No business rules in the command module.
6. **Services**: plain functions in `<feature>_service.py` taking the
   ports they use as arguments. No classes. Sync by default.
7. **DTOs never live in services.** Domain → `domain/models/`; port →
   `ports/<capability>/models.py`.
8. **Tests**: services get a fake subclassing the port. Never
   `unittest.mock.patch("inferbox...")` to swap a collaborator.
9. **Build only what the feature uses.** One adaptor per port until a
   second platform is real. No base classes "for later".
10. **Name locals for a human reader.** Ordinary English.

## Checklist for a new capability

```
- [ ] ports/<capability>/{models.py,<capability>.py}
- [ ] adaptors/outbound/<capability>/<platform>_adaptor.py
- [ ] adaptors/inbound/dependencies.py: get_<capability>() -> Port
- [ ] domain/services/<feature>_service.py takes the port
- [ ] CLI command under adaptors/inbound/cli/
- [ ] tests with a fake port
- [ ] make check passes (import-linter)
- [ ] docs/ARCHITECTURE.md updated if the layout grew
```

## Smells to reject in review

- A port method taking or returning `Any`, `dict`, or a subprocess type.
- `import subprocess` / Linux-only helpers in `domain/` or inbound CLI.
- CLI importing `adaptors.outbound`.
- `patch("...")` in a test, or a fake that doesn't implement the port.
- A new abstraction (registry, factory, base class) with one user.
- A flat `ports/<capability>.py` (use the package with `models.py`).
- An outbound module not named `*_adaptor.py`.
- A `BaseModel` defined in `domain/services/*`.
