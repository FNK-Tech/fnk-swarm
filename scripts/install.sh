#!/bin/sh
# FNK Swarm installer for Linux and macOS.
#   curl -LsSf https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.sh | sh
# Installs uv (Astral's official installer) when missing, then `fnk-swarm` as a global uv tool.
set -eu

REPO="${FNK_SWARM_REPO:-git+https://github.com/FNK-Tech/fnk-swarm.git}"
path_changed=0

say() { printf '\033[38;2;255;153;0m◆\033[0m %s\n' "$1"; }

# uv downloads FNK Swarm with git, and each instance works in its own git worktree.
# `git --version`, not `command -v`: macOS has a placeholder git until the developer tools are installed.
if ! git --version >/dev/null 2>&1; then
    echo "fnk-swarm: git is required. Install it from https://git-scm.com/downloads and run this again" >&2
    exit 1
fi

if ! command -v uv >/dev/null 2>&1; then
    say "uv not found: installing it with the official Astral installer..."
    if command -v curl >/dev/null 2>&1; then
        curl -LsSf https://astral.sh/uv/install.sh | sh -s -- --quiet
    elif command -v wget >/dev/null 2>&1; then
        wget -qO- https://astral.sh/uv/install.sh | sh -s -- --quiet
    else
        echo "fnk-swarm: curl or wget is required to install uv" >&2
        exit 1
    fi
    # The uv installer puts binaries here; make them visible to the rest of this script.
    PATH="${XDG_BIN_HOME:-$HOME/.local/bin}:$HOME/.cargo/bin:$PATH"
    export PATH
    path_changed=1
fi

if ! command -v uv >/dev/null 2>&1; then
    echo "fnk-swarm: uv was installed but is not on PATH; open a new terminal and run this again" >&2
    exit 1
fi

say "Installing FNK Swarm..."
uv tool install --force "$REPO"

if ! command -v fnk-swarm >/dev/null 2>&1; then
    uv tool update-shell >/dev/null 2>&1 || true
    path_changed=1
fi

echo
say "FNK Swarm installed. Open any project and run:"
echo
echo "    cd your-project && fnk-swarm"
echo
if [ "$path_changed" -eq 1 ]; then
    say "Your PATH was updated: open a new terminal before running fnk-swarm."
fi
