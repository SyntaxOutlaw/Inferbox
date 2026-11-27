# Inferbox — vision and roadmap

Inferbox is an open-source, hardware-aware environment manager for local AI.

> Make running local AI applications as straightforward as installing and
> running ordinary desktop software, regardless of the hardware or Linux
> configuration you're working with.

It is not primarily a model, an inference engine or another chat interface.
It is the layer underneath local AI applications that makes hardware,
runtimes, dependencies and applications work together.

## Workflow

**Discover → Configure → Install → Run**

1. **Discover** — inspect CPU, GPU, VRAM, RAM, drivers, OS, runtimes.
2. **Configure** — resolve compatible backends, versions and plans.
3. **Install** — provision isolated environments without polluting the host.
4. **Run** — launch, diagnose, repair, update and manage applications.

## Milestones

| # | Focus | First commands |
|---|---|---|
| 0 | Concept & foundation | Website, identity, architecture |
| 1 | Hardware discovery | `inferbox doctor` / `--json` |
| 2 | Compatibility engine | `inferbox check whisperx` |
| 3 | Environment management | `inferbox env …` |
| 4 | Application management | `install` / `run` / `list` / `uninstall` |
| 5 | Public release | Standalone binaries, install script, CI |
| 6 | Desktop + broader OS | GUI over the same core; Windows/macOS |
| 7 | Full local AI platform | Longer-term direction; leave architecture open |

## Differentiator

Compatibility intelligence: distinguish **detected**, **theoretically
supported** and **actually verified** configurations. Build a structured
compatibility knowledge base over time.

## Stack (initial)

Python 3.12+ · Typer · Rich · Pydantic · uv · Pytest · Ruff · import-linter

Architecture details: `ARCHITECTURE.md`. Philosophy: `PHILOSOPHY.md`.
