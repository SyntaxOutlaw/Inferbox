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
USER_BIN_DIR="${HOME}/.local/bin"
SYSTEM_BIN_DIR="/usr/local/bin"
PATH_LINE='export PATH="$HOME/.local/bin:$PATH"'
PATH_MARKER="# inferbox installer: ensure ~/.local/bin is on PATH"

# Chosen during install_inferbox.
BIN_DIR=""
INFERBOX_BIN=""

info() { printf '==> %s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "missing required command: $1"
}

can_write_dir() {
  dir="$1"
  if [ -d "$dir" ] && [ -w "$dir" ]; then
    return 0
  fi
  # Directory may not exist yet (common for ~/.local/bin).
  if mkdir -p "$dir" 2>/dev/null && [ -w "$dir" ]; then
    return 0
  fi
  return 1
}

choose_bin_dir() {
  # Prefer a directory already on a normal login PATH so `inferbox` works
  # in the same shell after `curl | sh` without a manual export.
  if can_write_dir "$SYSTEM_BIN_DIR"; then
    BIN_DIR="$SYSTEM_BIN_DIR"
  elif can_write_dir "$USER_BIN_DIR"; then
    BIN_DIR="$USER_BIN_DIR"
  else
    die "cannot write to ${SYSTEM_BIN_DIR} or ${USER_BIN_DIR}"
  fi
  INFERBOX_BIN="${BIN_DIR}/inferbox"
}

path_has_dir() {
  case ":${PATH}:" in
    *:"$1":*) return 0 ;;
    *) return 1 ;;
  esac
}

ensure_dir_on_path() {
  dir="$1"
  if ! path_has_dir "$dir"; then
    PATH="${dir}:${PATH}"
    export PATH
  fi
}

persist_user_path() {
  # Only needed when we installed to ~/.local/bin.
  [ "$BIN_DIR" = "$USER_BIN_DIR" ] || return 0

  for rc in "${HOME}/.bashrc" "${HOME}/.profile" "${HOME}/.zshrc"; do
    if [ "$rc" = "${HOME}/.bashrc" ] || [ -f "$rc" ]; then
      :
    else
      continue
    fi

    if [ -f "$rc" ] && grep -Fq "$PATH_MARKER" "$rc" 2>/dev/null; then
      continue
    fi

    printf '\n%s\n%s\n' "$PATH_MARKER" "$PATH_LINE" >>"$rc"
    info "added ~/.local/bin to PATH in ${rc}"
  done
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
  ensure_dir_on_path "$USER_BIN_DIR"
  if command -v uv >/dev/null 2>&1; then
    info "uv already installed ($(uv --version))"
    return
  fi

  need_cmd curl
  info "installing uv"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ensure_dir_on_path "$USER_BIN_DIR"
  command -v uv >/dev/null 2>&1 || die "uv installed but not on PATH"
}

install_inferbox() {
  choose_bin_dir
  ensure_dir_on_path "$BIN_DIR"
  ensure_dir_on_path "$USER_BIN_DIR"

  spec="git+${REPO_HTTPS}@${REF}"
  info "installing inferbox to ${BIN_DIR} from ${spec}"

  # uv tool shims go to UV_TOOL_BIN_DIR. Prefer /usr/local/bin when writable
  # so the parent shell finds `inferbox` immediately after curl|sh.
  if [ "$FORCE" = "1" ]; then
    UV_TOOL_BIN_DIR="$BIN_DIR" uv tool install --force --python ">=3.12" "$spec"
  else
    UV_TOOL_BIN_DIR="$BIN_DIR" uv tool install --python ">=3.12" "$spec"
  fi

  [ -x "$INFERBOX_BIN" ] || die "expected executable at ${INFERBOX_BIN}"
}

print_next_steps() {
  version="$("$INFERBOX_BIN" version 2>/dev/null || echo inferbox)"
  info "installed ${version}"

  printf '\nNext (same shell is fine):\n'
  if command -v inferbox >/dev/null 2>&1; then
    printf '  inferbox doctor\n  inferbox doctor --json\n\n'
  elif path_has_dir "$BIN_DIR"; then
    # Installer PATH has it; parent shell may already have /usr/local/bin.
    printf '  inferbox doctor\n  inferbox doctor --json\n\n'
  else
    printf '  %s doctor\n\n' "$INFERBOX_BIN"
  fi

  if [ "$BIN_DIR" = "$USER_BIN_DIR" ] && ! path_has_dir "$USER_BIN_DIR"; then
    warn "installed to ~/.local/bin; new login shells will see it via your shell profile"
  fi
}

main() {
  detect_platform
  need_cmd uname
  install_uv
  install_inferbox
  persist_user_path
  print_next_steps
}

main "$@"
