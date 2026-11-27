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
BIN_DIR="${HOME}/.local/bin"
INFERBOX_BIN="${BIN_DIR}/inferbox"
PATH_LINE='export PATH="$HOME/.local/bin:$PATH"'
PATH_MARKER="# inferbox installer: ensure ~/.local/bin is on PATH"

info() { printf '==> %s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "missing required command: $1"
}

path_has_bin_dir() {
  case ":${PATH}:" in
    *:"${BIN_DIR}":*) return 0 ;;
    *) return 1 ;;
  esac
}

ensure_bin_dir_on_path() {
  # Make binaries usable inside this installer process.
  if ! path_has_bin_dir; then
    PATH="${BIN_DIR}:${PATH}"
    export PATH
  fi
}

persist_path() {
  # curl|sh cannot change the parent shell's PATH. Persist for future logins.
  updated=0
  for rc in "${HOME}/.bashrc" "${HOME}/.profile" "${HOME}/.zshrc"; do
    # Only touch existing files, plus create .bashrc for interactive bash users.
    if [ "$rc" = "${HOME}/.bashrc" ] || [ -f "$rc" ]; then
      :
    else
      continue
    fi

    if [ -f "$rc" ] && grep -Fq "$PATH_MARKER" "$rc" 2>/dev/null; then
      continue
    fi

    {
      printf '\n%s\n%s\n' "$PATH_MARKER" "$PATH_LINE"
    } >>"$rc"
    info "added ~/.local/bin to PATH in ${rc}"
    updated=1
  done

  if [ "$updated" -eq 0 ] && path_has_bin_dir; then
    return
  fi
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
  ensure_bin_dir_on_path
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

  [ -x "$INFERBOX_BIN" ] || die "expected executable at ${INFERBOX_BIN}"
}

print_next_steps() {
  version="$("$INFERBOX_BIN" version 2>/dev/null || echo inferbox)"
  info "installed ${version}"

  printf '\n'
  if command -v inferbox >/dev/null 2>&1; then
    printf 'Next:\n  inferbox doctor\n  inferbox doctor --json\n\n'
  else
    printf 'This shell does not have ~/.local/bin on PATH yet.\n'
    printf 'Run now:\n\n'
    printf '  export PATH="$HOME/.local/bin:$PATH"\n'
    printf '  inferbox doctor\n\n'
    printf 'Or call it directly:\n\n'
    printf '  %s doctor\n\n' "$INFERBOX_BIN"
    printf 'New shells will pick up PATH automatically after the profile update.\n\n'
  fi
}

main() {
  detect_platform
  need_cmd uname
  ensure_bin_dir_on_path
  install_uv
  ensure_bin_dir_on_path
  install_inferbox
  persist_path
  ensure_bin_dir_on_path
  print_next_steps
}

main "$@"
