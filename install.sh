#!/usr/bin/env sh
# Inferbox installer — Linux x86_64 for now.
#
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
BASH_PROFILE_MARKER="# inferbox installer: source bashrc for login shells"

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
  if mkdir -p "$dir" 2>/dev/null && [ -w "$dir" ]; then
    return 0
  fi
  return 1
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
  if [ -x "${USER_BIN_DIR}/uv" ]; then
    PATH="${USER_BIN_DIR}:${PATH}"
    export PATH
  fi

  if command -v uv >/dev/null 2>&1; then
    info "uv already installed ($(uv --version))"
    return
  fi

  need_cmd curl
  info "installing uv"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  PATH="${USER_BIN_DIR}:${PATH}"
  export PATH
  command -v uv >/dev/null 2>&1 || die "uv installed but not on PATH"
}

install_inferbox_package() {
  spec="git+${REPO_HTTPS}@${REF}"
  info "installing inferbox package from ${spec}"

  # Keep uv's default tool bin (~/.local/bin). We publish a stable public
  # path afterwards so the parent shell does not need a PATH export.
  if [ "$FORCE" = "1" ]; then
    uv tool install --force --python ">=3.12" "$spec"
  else
    uv tool install --python ">=3.12" "$spec"
  fi
}

resolve_tool_shim() {
  tool_bin_dir="$(uv tool dir --bin 2>/dev/null || true)"
  if [ -z "$tool_bin_dir" ]; then
    tool_bin_dir="$USER_BIN_DIR"
  fi

  shim="${tool_bin_dir}/inferbox"
  if [ ! -x "$shim" ]; then
    die "uv did not place an executable at ${shim}"
  fi

  # Prefer the real tool entrypoint when the bin dir entry is a symlink.
  if command -v readlink >/dev/null 2>&1; then
    resolved="$(readlink -f "$shim" 2>/dev/null || true)"
    if [ -n "$resolved" ] && [ -x "$resolved" ]; then
      shim="$resolved"
    fi
  fi

  printf '%s\n' "$shim"
}

publish_inferbox() {
  shim="$1"

  if can_write_dir "$SYSTEM_BIN_DIR"; then
    INFERBOX_BIN="${SYSTEM_BIN_DIR}/inferbox"
    # Copy a tiny launcher so /usr/local/bin does not depend on PATH and
    # survives as a stable command for root and normal users.
    cat >"$INFERBOX_BIN" <<EOF
#!/usr/bin/env sh
exec "$(printf '%s' "$shim" | sed 's/'"'"'/'"'"'"'"'"'"'"'"'/g')" "\$@"
EOF
    chmod 755 "$INFERBOX_BIN"
    info "published ${INFERBOX_BIN}"
  elif can_write_dir "$USER_BIN_DIR"; then
    INFERBOX_BIN="${USER_BIN_DIR}/inferbox"
    if [ "$(readlink -f "$INFERBOX_BIN" 2>/dev/null || true)" != "$(readlink -f "$shim" 2>/dev/null || true)" ]; then
      ln -sfn "$shim" "$INFERBOX_BIN"
    fi
    info "published ${INFERBOX_BIN}"
  else
    die "cannot write to ${SYSTEM_BIN_DIR} or ${USER_BIN_DIR}"
  fi

  [ -x "$INFERBOX_BIN" ] || die "failed to publish executable at ${INFERBOX_BIN}"
}

persist_login_path() {
  # SSH login shells read .bash_profile/.profile, not .bashrc.
  for rc in "${HOME}/.bashrc" "${HOME}/.profile" "${HOME}/.bash_profile" "${HOME}/.zshrc"; do
    if [ "$rc" = "${HOME}/.bashrc" ] || [ "$rc" = "${HOME}/.profile" ] || [ "$rc" = "${HOME}/.bash_profile" ] || [ -f "$rc" ]; then
      :
    else
      continue
    fi

    if [ ! -f "$rc" ] || ! grep -Fq "$PATH_MARKER" "$rc" 2>/dev/null; then
      printf '\n%s\n%s\n' "$PATH_MARKER" "$PATH_LINE" >>"$rc"
      info "added ~/.local/bin to PATH in ${rc}"
    fi
  done

  # Make bash login shells load .bashrc (common missing piece on minimal root accounts).
  bash_profile="${HOME}/.bash_profile"
  if [ ! -f "$bash_profile" ] || ! grep -Fq "$BASH_PROFILE_MARKER" "$bash_profile" 2>/dev/null; then
    printf '\n%s\nif [ -f "$HOME/.bashrc" ]; then\n  . "$HOME/.bashrc"\nfi\n' "$BASH_PROFILE_MARKER" >>"$bash_profile"
    info "ensured login shells source ~/.bashrc via ${bash_profile}"
  fi
}

verify_install() {
  if ! "$INFERBOX_BIN" version >/dev/null 2>&1; then
    die "published binary failed to run: ${INFERBOX_BIN}"
  fi

  # Simulate a typical root login PATH (includes /usr/local/bin, may omit ~/.local/bin).
  found="$(
    PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" \
      command -v inferbox 2>/dev/null || true
  )"
  if [ -z "$found" ]; then
    found="$(
      PATH="${USER_BIN_DIR}:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" \
        command -v inferbox 2>/dev/null || true
    )"
  fi

  if [ -z "$found" ]; then
    die "inferbox is installed at ${INFERBOX_BIN} but not visible on a standard PATH"
  fi

  info "verified $( "$INFERBOX_BIN" version ) at ${found}"
}

print_next_steps() {
  printf '\nNext:\n  inferbox doctor\n  inferbox doctor --json\n\n'
}

main() {
  detect_platform
  need_cmd uname
  install_uv
  install_inferbox_package
  shim="$(resolve_tool_shim)"
  publish_inferbox "$shim"
  persist_login_path
  verify_install
  print_next_steps
}

main "$@"
