#!/usr/bin/env sh
# Inferbox installer — Linux x86_64 for now.
#
#   curl -fsSL https://inferbox.dev/install.sh | sh
#   curl -fsSL https://raw.githubusercontent.com/SyntaxOutlaw/Inferbox/master/install.sh | sh
#
# Optional env:
#   INFERBOX_REF=master   git ref (branch, tag, or commit); default master
#   INFERBOX_FORCE=1      reinstall even if already present

set -eu

REPO_HTTPS="https://github.com/SyntaxOutlaw/Inferbox.git"
REF="${INFERBOX_REF:-master}"
FORCE="${INFERBOX_FORCE:-0}"

info() { printf '==> %s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "missing required command: $1"
}

ensure_path_hint() {
  case ":${PATH}:" in
    *:"$HOME/.local/bin":*) ;;
    *)
      warn "add \$HOME/.local/bin to your PATH, then re-open the shell"
      warn "  echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.bashrc"
      ;;
  esac
}

detect_platform() {
  os="$(uname -s | tr '[:upper:]' '[:lower:]')"
  arch="$(uname -m)"

  case "$os" in
    linux) ;;
    *) die "unsupported OS '$os' (Linux only for now)" ;;
  esac

  case "$arch" in
    x86_64 | amd64) ;;
    *) die "unsupported architecture '$arch' (x86_64 only for now)" ;;
  esac
}

install_uv() {
  if command -v uv >/dev/null 2>&1; then
    info "uv already installed ($(uv --version))"
    return
  fi

  need_cmd curl
  info "installing uv"
  curl -LsSf https://astral.sh/uv/install.sh | sh

  # Fresh installs put uv in ~/.local/bin; make it available in this shell.
  if [ -x "$HOME/.local/bin/uv" ]; then
    PATH="$HOME/.local/bin:$PATH"
    export PATH
  fi

  command -v uv >/dev/null 2>&1 || die "uv installed but not on PATH"
}

install_inferbox() {
  spec="git+${REPO_HTTPS}@${REF}"
  info "installing inferbox from ${spec}"

  if [ "$FORCE" = "1" ]; then
    uv tool install --force --python ">=3.12" "$spec"
  else
    uv tool install --python ">=3.12" "$spec"
  fi
}

main() {
  detect_platform
  need_cmd uname
  install_uv
  install_inferbox
  ensure_path_hint

  if command -v inferbox >/dev/null 2>&1; then
    info "installed $(inferbox version 2>/dev/null || echo inferbox)"
  else
    info "installed; open a new shell if 'inferbox' is not found yet"
  fi

  printf '\nNext:\n  inferbox doctor\n  inferbox doctor --json\n\n'
}

main "$@"
