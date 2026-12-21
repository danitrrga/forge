#!/bin/sh
# install.sh: forge on Linux, for the agent a person already has (Claude Code) to run.
#
#   sh install.sh [--from STACK_REPO]
#
# It checks git and Python (and says the package manager's command when one is missing: it never installs them and never runs
# sudo), fetches mise at the pinned version from its release archive and checks the archive's SHA-256 before it unpacks anything,
# clones the engine's default branch into ~/.forge/engine, makes `forge` resolve from ~/.local/bin (a link), puts that folder on
# PATH, runs `forge --help` once as proof and `forge init`, which makes the stack at ~/stack (`--from` clones your own stack
# repository there). It does not install Claude Code. A second run changes nothing and says so.
#
# The mise version and its SHA-256 below are the pin of .github/workflows/checks.yml: tests/test_install_scripts.py fails when
# the three readers (this file, install.ps1, checks.yml) differ. FORGE_INSTALL_REPO names another repository to clone the
# engine from (a fork, a mirror, a test's toy remote).
MISE_VERSION="v2026.12.6"
MISE_SHA256="073b574ef96a105ce36b0a7cfd714f5f2030b4da6639a5189e08cf95d32377a8"
REPO="${FORGE_INSTALL_REPO:-https://github.com/danitrrga/forge}"

stop() {
    printf 'install.sh: %s\n' "$*" >&2
    exit 1
}

from=
while [ $# -gt 0 ]; do
    case "$1" in
        --from) [ $# -ge 2 ] || stop "--from needs the address of your stack repository"; from=$2; shift 2 ;;
        *) stop "unknown argument '$1'; the only one is --from STACK_REPO" ;;
    esac
done
[ -n "${HOME:-}" ] || stop "HOME is not set"

# The package manager's command for a missing tool: apt-get and friends, else a general line.
install_line() { # $1 the tool, $2 its package on apt, dnf, zypper and apk, $3 its package on pacman
    if command -v apt-get >/dev/null 2>&1 || command -v apt >/dev/null 2>&1; then echo "run \`apt install $2\`"
    elif command -v dnf >/dev/null 2>&1; then echo "run \`dnf install $2\`"
    elif command -v pacman >/dev/null 2>&1; then echo "run \`pacman -S $3\`"
    elif command -v zypper >/dev/null 2>&1; then echo "run \`zypper install $2\`"
    elif command -v apk >/dev/null 2>&1; then echo "run \`apk add $2\`"
    else echo "install $1 with your distribution's package manager"
    fi
}

[ "$(uname -s)" = "Linux" ] || stop "this script is for Linux; on Windows run install.ps1 (macOS is not supported yet)"
[ "$(uname -m)" = "x86_64" ] || stop "forge installs on x64 only; this machine is $(uname -m)"
command -v git >/dev/null 2>&1 || stop "git is missing: $(install_line git git git), then run install.sh again"
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import sys, tarfile; tarfile.data_filter; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1; then
    # tarfile.data_filter (3.11.4 and newer): forge unpacks a plugin's archive with it
    stop "Python 3.11.4 or newer is missing: $(install_line python3 python3 python), then run install.sh again"
fi
command -v curl >/dev/null 2>&1 || stop "curl is missing: $(install_line curl curl curl), then run install.sh again"
command -v tar >/dev/null 2>&1 || stop "tar is missing: $(install_line tar tar tar), then run install.sh again"
command -v sha256sum >/dev/null 2>&1 || stop "sha256sum is missing: $(install_line coreutils coreutils coreutils), then run install.sh again"

engine="$HOME/.forge/engine"
bin="$HOME/.local/bin"
changed=0
say() { printf 'install.sh: %s\n' "$*"; }

# mise, at the pinned version: the archive is checked before anything is unpacked, and nothing is run from the download.
if mise_bin=$(command -v mise) || { mise_bin="$bin/mise"; [ -x "$mise_bin" ]; }; then
    # the first line only (an update banner may follow), and the binary that is kept is the one asked
    have=$("$mise_bin" --version 2>/dev/null | head -n 1)
    say "mise is already installed ($mise_bin), kept"
    case " $have " in
        *" ${MISE_VERSION#v} "*) ;;
        *) say "note: the version of $mise_bin (${have:-unknown}) is not the pin $MISE_VERSION: the pinned version and SHA-256 were not used" ;;
    esac
else
    work=$(mktemp -d) || stop "could not make a temporary folder"
    trap 'rm -rf "$work"' EXIT
    url="https://github.com/jdx/mise/releases/download/$MISE_VERSION/mise-$MISE_VERSION-linux-x64.tar.gz"
    curl -fsSL -o "$work/mise.tar.gz" "$url" || stop "could not download $url"
    got=$(sha256sum "$work/mise.tar.gz" | cut -d ' ' -f 1)
    [ "$got" = "$MISE_SHA256" ] || stop "mise archive: SHA-256 is $got, want $MISE_SHA256 (the pin of this script): nothing installed"
    tar xzf "$work/mise.tar.gz" -C "$work" || stop "could not unpack the mise archive"
    [ -f "$work/mise/bin/mise" ] || stop "the mise archive holds no mise/bin/mise: nothing installed"
    mkdir -p "$bin"
    cp "$work/mise/bin/mise" "$bin/mise.new" && chmod 755 "$bin/mise.new" && mv -f "$bin/mise.new" "$bin/mise" || stop "could not write $bin/mise"
    say "installed mise $MISE_VERSION into $bin"
    changed=1
fi

# The engine: its default branch. `forge update` moves it from here on.
if [ -d "$engine/.git" ]; then
    say "the engine is already at $engine, kept (forge update moves it)"
else
    [ ! -e "$engine" ] || stop "$engine exists and is not a git checkout: move it away and run install.sh again"
    mkdir -p "$HOME/.forge"
    git clone -q -- "$REPO" "$engine" || stop "git clone $REPO failed"
    say "cloned the engine into $engine"
    changed=1
fi

# `forge` resolves from ~/.local/bin, the folder `forge plugin add` puts plugin commands in.
mkdir -p "$bin"
want="$engine/bin/forge"
if [ -L "$bin/forge" ] && [ "$(readlink "$bin/forge")" = "$want" ]; then
    say "$bin/forge already links to the engine, kept"
elif [ -e "$bin/forge" ] || [ -L "$bin/forge" ]; then
    stop "$bin/forge exists and is not the engine's: move it away and run install.sh again"
else
    ln -s "$want" "$bin/forge" || stop "could not link $bin/forge"
    say "linked $bin/forge to $want"
    changed=1
fi

# ~/.local/bin on PATH: in ~/.profile for every later login shell and in ~/.bashrc (when there is one) for every later interactive bash,
# which reads no ~/.profile; and in this run.
session_had=1
case ":$PATH:" in
    *":$bin:"*) ;;
    *)
        session_had=0
        for rc in "$HOME/.profile" "$HOME/.bashrc"; do
            [ "$rc" = "$HOME/.profile" ] || [ -f "$rc" ] || continue
            if grep -qs 'forge: ~/.local/bin on PATH' "$rc" 2>/dev/null; then
                say "$rc already puts ~/.local/bin on PATH, kept"
            else
                printf '\n# forge: ~/.local/bin on PATH (install.sh)\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$rc" || stop "could not write $rc"
                say "put ~/.local/bin on PATH in $rc (a new shell reads it)"
                changed=1
            fi
        done
        PATH="$bin:$PATH"
        export PATH
        ;;
esac

# The proof, in the shell an agent types in.
[ "$(command -v forge)" = "$bin/forge" ] || stop "forge does not resolve in sh: $(command -v forge || echo nothing) is not $bin/forge"
forge --help >/dev/null 2>&1 || stop "forge --help fails in sh: run $bin/forge --help to see why"
say "forge --help runs in sh"

# The stack: forge init makes ~/stack (or clones your own).
if [ -f "$HOME/stack/config/forge.json" ]; then
    say "the stack is already at $HOME/stack, kept"
    # A stack from a run whose forge init failed partway is not a finished setup: the answer is forge doctor's, not the folder's.
    forge doctor
    code=$?
    [ "$code" -eq 0 ] || stop "forge doctor fails (exit $code): the setup is not finished, its FAIL lines are above; fix them, then run install.sh again"
else
    if [ -n "$from" ]; then forge init --yes --from "$from"; else forge init --yes; fi
    code=$?
    [ "$code" -eq 0 ] || stop "forge init failed (exit $code): its output is above; run forge doctor"
    say "forge init made the stack at $HOME/stack"
    changed=1
fi

[ "$changed" -ne 0 ] || say "nothing changed: forge is already installed"
[ "$session_had" -eq 1 ] || say "this session started before $bin was on PATH, so its shells do not find forge yet: a new terminal does, and so does the agent once restarted. Until then run it by its path: ~/.local/bin/forge"
cat <<'EOF'
install.sh: next steps for the agent, each a run of forge (none writes into ~/stack or ~/.forge by the shell):
  forge plugin add danitrrga/fwx
  forge project add <dir>
  forge doctor
A session profile comes from `forge new @NAME`; `forge start @NAME` needs one, so it is not a step here.
Any other change in ~/stack or ~/.forge is made with your file tools from a session of the forge project (~/.forge/engine): the guard refuses shell writes there.
EOF
