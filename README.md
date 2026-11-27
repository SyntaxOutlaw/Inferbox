# Inferbox

Hardware-aware environment manager for local AI.

> Local AI. Without the setup headache.

Inferbox discovers your machine, resolves what can run on it, and
provisions isolated environments for local AI applications.

**Status:** Milestone 4 in progress — application management (`inferbox install` / `run`).

## Install (any Linux x86_64 machine)

```bash
curl -fsSL https://raw.githubusercontent.com/SyntaxOutlaw/Inferbox/master/install.sh | sh
```

That installs [`uv`](https://github.com/astral-sh/uv) if needed, then installs
`inferbox` onto your PATH (`~/.local/bin`).

```bash
inferbox doctor
inferbox check whisperx
inferbox install whisperx    # reuses a ready env, or creates one
inferbox list
inferbox run whisperx -- --help
inferbox uninstall whisperx
```

Update / reinstall from the latest `master`:

```bash
INFERBOX_FORCE=1 curl -fsSL https://raw.githubusercontent.com/SyntaxOutlaw/Inferbox/master/install.sh | sh
```

Pin a branch, tag, or commit with `INFERBOX_REF`:

```bash
INFERBOX_REF=master INFERBOX_FORCE=1 curl -fsSL https://raw.githubusercontent.com/SyntaxOutlaw/Inferbox/master/install.sh | sh
```

Once `https://inferbox.dev/install.sh` is deployed, the short form works too:

```bash
curl -fsSL https://inferbox.dev/install.sh | sh
```

## Local development

```bash
uv sync
uv run inferbox doctor
# or: uv tool install --editable .
make check      # ruff + import-linter + pytest
```

## Docs

- [Vision & roadmap](docs/VISION.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Philosophy](docs/PHILOSOPHY.md)

Website: [inferbox.dev](https://inferbox.dev)
