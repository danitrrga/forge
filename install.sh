#!/bin/sh
# install.sh: plasma on Linux, for the agent a person already has (Claude Code) to run.
#
#   sh install.sh [--from STACK_REPO]
#
# It checks git and Python (and says the package manager's command when one is missing: it never installs them and never runs
# sudo), fetches mise at the pinned version from its release archive and checks the archive's SHA-256 before it unpacks anything,
# clones the engine's default branch into ~/.plasma/engine, makes `plasma` resolve from ~/.local/bin (a link), puts that folder on
# PATH, runs `plasma --help` once as proof and `plasma init`, which makes the stack at ~/stack (`--from` clones your own stack
# repository there). It does not install Claude Code. A second run changes nothing and says so.
#
# The mise version and its SHA-256 below are the pin of .github/workflows/checks.yml: tests/test_install_scripts.py fails when
# the three readers (this file, install.ps1, checks.yml) differ. PLASMA_INSTALL_REPO names another repository to clone the
# engine from (a fork, a mirror, a test's toy remote).
MISE_VERSION="v2026.12.6"
MISE_SHA256="073b574ef96a105ce36b0a7cfd714f5f2030b4da6639a5189e08cf95d32377a8"
REPO="${PLASMA_INSTALL_REPO:-https://github.com/danitrrga/plasma}"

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
[ "$(uname -m)" = "x86_64" ] || stop "plasma installs on x64 only; this machine is $(uname -m)"
command -v git >/dev/null 2>&1 || stop "git is missing: $(install_line git git git), then run install.sh again"
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import sys, tarfile; tarfile.data_filter; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1; then
    # tarfile.data_filter (3.11.4 and newer): plasma unpacks a plugin's archive with it
    stop "Python 3.11.4 or newer is missing: $(install_line python3 python3 python), then run install.sh again"
fi
command -v curl >/dev/null 2>&1 || stop "curl is missing: $(install_line curl curl curl), then run install.sh again"
command -v tar >/dev/null 2>&1 || stop "tar is missing: $(install_line tar tar tar), then run install.sh again"
command -v sha256sum >/dev/null 2>&1 || stop "sha256sum is missing: $(install_line coreutils coreutils coreutils), then run install.sh again"

engine="$HOME/.plasma/engine"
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

# The engine: its default branch. `plasma update` moves it from here on.
if [ -d "$engine/.git" ]; then
    say "the engine is already at $engine, kept (plasma update moves it)"
else
    [ ! -e "$engine" ] || stop "$engine exists and is not a git checkout: move it away and run install.sh again"
    mkdir -p "$HOME/.plasma"
    git clone -q -- "$REPO" "$engine" || stop "git clone $REPO failed"
    say "cloned the engine into $engine"
    changed=1
fi

# `plasma` resolves from ~/.local/bin, the folder `plasma plugin add` puts plugin commands in.
mkdir -p "$bin"
want="$engine/bin/plasma"
if [ -L "$bin/plasma" ] && [ "$(readlink "$bin/plasma")" = "$want" ]; then
    say "$bin/plasma already links to the engine, kept"
elif [ -e "$bin/plasma" ] || [ -L "$bin/plasma" ]; then
    stop "$bin/plasma exists and is not the engine's: move it away and run install.sh again"
else
    ln -s "$want" "$bin/plasma" || stop "could not link $bin/plasma"
    say "linked $bin/plasma to $want"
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
            if grep -qs 'plasma: ~/.local/bin on PATH' "$rc" 2>/dev/null; then
                say "$rc already puts ~/.local/bin on PATH, kept"
            else
                printf '\n# plasma: ~/.local/bin on PATH (install.sh)\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$rc" || stop "could not write $rc"
                say "put ~/.local/bin on PATH in $rc (a new shell reads it)"
                changed=1
            fi
        done
        PATH="$bin:$PATH"
        export PATH
        ;;
esac

# The proof, in the shell an agent types in.
[ "$(command -v plasma)" = "$bin/plasma" ] || stop "plasma does not resolve in sh: $(command -v plasma || echo nothing) is not $bin/plasma"
plasma --help >/dev/null 2>&1 || stop "plasma --help fails in sh: run $bin/plasma --help to see why"
say "plasma --help runs in sh"

# The stack: plasma init makes ~/stack (or clones your own).
if [ -f "$HOME/stack/config/plasma.json" ]; then
    say "the stack is already at $HOME/stack, kept"
    # A stack from a run whose plasma init failed partway is not a finished setup: the answer is plasma doctor's, not the folder's.
    plasma doctor
    code=$?
    [ "$code" -eq 0 ] || stop "plasma doctor fails (exit $code): the setup is not finished, its FAIL lines are above; fix them, then run install.sh again"
else
    if [ -n "$from" ]; then plasma init --yes --from "$from"; else plasma init --yes; fi
    code=$?
    [ "$code" -eq 0 ] || stop "plasma init failed (exit $code): its output is above; run plasma doctor"
    say "plasma init made the stack at $HOME/stack"
    changed=1
fi

[ "$changed" -ne 0 ] || say "nothing changed: plasma is already installed"
[ "$session_had" -eq 1 ] || say "this session started before $bin was on PATH, so its shells do not find plasma yet: a new terminal does, and so does the agent once restarted. Until then run it by its path: ~/.local/bin/plasma"
cat <<'EOF'
install.sh: next steps for the agent, each a run of plasma (none writes into ~/stack or ~/.plasma by the shell):
  plasma plugin add danitrrga/apex
  plasma project add <dir>
  plasma doctor
A session profile comes from `plasma new @NAME`; `plasma start @NAME` needs one, so it is not a step here.
Any other change in ~/stack or ~/.plasma is made with your file tools from a session of the plasma project (~/.plasma/engine): the guard refuses shell writes there.
EOF
