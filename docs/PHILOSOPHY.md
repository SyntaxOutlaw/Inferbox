# Philosophy

Why Inferbox is built this way.

---

## TL;DR

Inferbox is a hardware-aware environment manager for local AI. It sits
under applications like WhisperX, Ollama and ComfyUI and makes hardware,
runtimes and dependencies work together.

| | |
|---|---|
| **Philosophy** | Discover the machine honestly. Resolve compatibility explicitly. Provision isolated environments. Never pretend an unverified combo is supported. |
| **Architecture** | Hexagonal: the product in the middle, OS/GPU tooling and package managers on the edge. CLI now; desktop later; same core. |
| **Stack** | Python · Typer · Rich · Pydantic · uv · Pytest · Ruff |
| **Order of work** | `doctor` → compatibility → environments → applications → packaging → desktop |

---

## What we’re building

Not another model launcher. The layer underneath local AI apps:

1. **Discover** — inspect CPU, GPU, memory, drivers, runtimes.
2. **Configure** — resolve what can run, with clear confidence levels.
3. **Install** — provision isolated environments without polluting the host.
4. **Run** — launch, diagnose, repair and update.

The differentiator is compatibility intelligence: not just “you have a
GPU”, but which backends and versions are detected, theoretically
supported, or actually verified.

---

## Architecture

Vendors and hosts are not the product. Linux sysfs, `rocminfo`, CUDA
tooling, `uv` and package indexes are **plugs**. Our rules talk to
**ports** we own.

```
middle    hardware profiles, compatibility, environments, applications
sockets   inspect hardware, resolve a plan, provision an env, launch an app
inward    CLI now; desktop / API later
plugs     Linux (then Windows/macOS), uv, downloaders, app adapters
```

Same product rules from every door. Swapping Linux inspection for Windows
means a new outbound adaptor — not a rewrite of `doctor`.

Full layout and import rules: `ARCHITECTURE.md`.

---

## Order of work

Prove discovery first. If `inferbox doctor` is trustworthy, compatibility
and installation become achievable. Do not start with a desktop UI,
marketplace or OS image.
