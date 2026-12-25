---
title: Install
description: Install Plasma on Linux, macOS, or Windows 11, create your stack, and check that it works.
---

Plasma installs from `install.sh` on Linux and macOS, and `install.ps1` on Windows 11. Download the script to read before running, rather than piping into a shell. It needs no `sudo` or admin rights and does not install git, Python, or Claude Code.

## Before you start

Your computer needs:

- **System**: Linux x64, macOS on Apple silicon or Intel, or Windows 11 x64.
- **Git**: `git` on Linux and macOS; Git for Windows on Windows 11.
- **Python**: 3.11.4 or newer.
- **OS extras**: `curl`, `tar`, and `sha256sum` on Linux; Developer Mode on Windows 11.
- **Node.js**, optional: Plasma installs without it and skips the read scanner described [below](#what-the-installer-changes).

Claude Code is needed to use Plasma, not to install it; without it, the script warns and continues.

Or ask a coding agent to download `install.sh` or `install.ps1` from `github.com/danitrrga/plasma`, read it, explain it, and run it, then restart the agent so its shells find `plasma`.

## Install on Linux

Download and read:

```sh
curl -fsSLO https://raw.githubusercontent.com/danitrrga/plasma/master/install.sh
```

Run it:

```sh
sh install.sh
```

```text
install.sh: installed mise v2026.12.6 into ~/.local/bin
install.sh: cloned the engine into ~/.plasma/engine
install.sh: linked ~/.local/bin/plasma to ~/.plasma/engine/bin/plasma
install.sh: put ~/.local/bin on PATH in ~/.profile (a new shell reads it)
install.sh: put ~/.local/bin on PATH in ~/.bashrc (a new shell reads it)
install.sh: plasma --help runs in sh
[...]
install.sh: plasma init made the stack at ~/stack
install.sh: this session started before ~/.local/bin was on PATH, so its shells do not find plasma yet: a new terminal does, and so does the agent once restarted. Until then run it by its path: ~/.local/bin/plasma
install.sh: next steps for the agent, each a run of plasma (none writes into ~/stack or ~/.plasma by the shell):
  plasma plugin add danitrrga/apex
  plasma project add <dir>
  plasma doctor
[...]
```

`cloned the engine` puts Plasma (the *engine*) in `~/.plasma/engine`, and `made the stack` creates your *stack* in `~/stack`; the script prints full paths where `~` is shown. It also checks and installs *mise*, used only for tools pinned in `config/toolchain.json`.

The printed next steps start with `danitrrga/apex`. *Apex* is an optional plugin that plans, builds, and reviews larger pieces of work with agents. Plasma works without it; see [Apex](/docs/apex/).

If `~/.local/bin` is not already on `PATH`, the script appends it to `~/.profile`, and to `~/.bashrc` when it exists. In zsh or fish, add `~/.local/bin` yourself.

Open a new terminal, restart any agent that ran it, and check:

```sh
plasma --version
```

It prints `plasma` and the commit, such as `plasma 74558560`.

Check the setup:

```sh
plasma doctor
```

```text
[...]
SUMMARY: 18 passed, 0 warnings, 0 failures
```

`0 failures` confirms it worked; `SKIP` lines are normal before you add a project.

## Install on macOS

Install git with `xcode-select --install` from Apple's Command Line Tools, and Python 3.11.4 or newer with `brew install python3` or from `python.org`, because Apple's Python is too old. Open a new terminal after installing Python.

Run the same `install.sh`, `plasma --version`, and `plasma doctor` commands as on Linux. If `~/.local/bin` is not on `PATH`, the script appends it to `~/.zshrc`; in bash add `export PATH="$HOME/.local/bin:$PATH"` to `~/.bash_profile`, and in fish add `fish_add_path ~/.local/bin` to `~/.config/fish/config.fish`.

Start `claude` from a terminal rather than from the Dock. Apps launched from the Dock do not inherit your terminal's `PATH`, so Plasma's hooks pick up Apple's Python and fail, and the command guard then refuses every command. If that happens, close Claude Code and launch `claude` from a terminal where `python3 --version` prints 3.11.4 or newer, including setups using `pyenv` or `nvm`.

## Install on Windows 11

Turn on *Developer Mode* in Settings > System > For developers > Developer Mode; without it, the script stops before cloning.

In PowerShell, download and read:

```powershell
Invoke-WebRequest https://raw.githubusercontent.com/danitrrga/plasma/master/install.ps1 -OutFile install.ps1
```

Run it:

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

```text
install.ps1: installed mise v2026.12.6 into C:\Users\you\.local\bin
install.ps1: cloned the engine into C:\Users\you\.plasma\engine
install.ps1: wrote C:\Users\you\.local\bin\plasma.cmd and C:\Users\you\.local\bin\plasma
install.ps1: put C:\Users\you\.local\bin on the user PATH (a new shell reads it)
install.ps1: plasma --help runs in Git Bash
install.ps1: plasma --help runs in PowerShell
[...]
install.ps1: plasma init made the stack at C:\Users\you\stack
install.ps1: this session started before C:\Users\you\.local\bin was on PATH, so its shells do not find plasma yet: a new terminal does, and so does the agent once restarted. Until then run it by its path: ~/.local/bin/plasma in Git Bash, C:\Users\you\.local\bin\plasma.cmd in PowerShell.
install.ps1: next steps for the agent, each a run of plasma (none writes into ~/stack or ~/.plasma by the shell):
[...]
```

The script clones the *engine* into `~/.plasma/engine`, creates `~/stack`, writes `plasma.cmd` for PowerShell and `plasma` for Git Bash in `~/.local/bin`, updates your user `PATH`, and installs *mise*.

With Smart App Control on, `mise` is skipped; Plasma and its plugins do not need it, and Windows cannot turn Smart App Control back on without a reset.

Open a new terminal, restart any agent, and run the same two checks:

```powershell
plasma --version
plasma doctor
```

## What the installer changes

No service or scheduled task is created. The installer writes:

- `~/.plasma/engine`: Plasma's program, a ~28 MB git clone.
- `~/stack/`: your settings in `config/` and an empty `skills/` folder.
- `~/.plasma/`: local *machine folder* for credentials, data, logs, state, and plugins; never in git.
- `~/.claude/settings.json`: appends two hooks and rules that block agents from reading secret files (25 on Windows, 23 on Linux and macOS). Your existing settings stay untouched.

A *hook* is a program Claude Code runs at specific moments. The first hook checks a project's settings when you start a session there; see [Projects and sync](/docs/projects-and-sync/). The second is the *read scanner*, which warns your agent about files that try to give it instructions; see [The guard](/docs/the-guard/#the-read-scanner). Because it runs on Node.js, only the first hook is written when `node` is not on your `PATH`. After you install Node.js, `plasma sync --all --apply` adds the second.

Tool servers you added for all projects with `claude mcp add -s user` are moved out of Claude Code's list; see [Connect a tool server](/docs/connect-a-tool-server/#servers-you-added-with-claude-mcp-add).

Codex or Antigravity on `PATH` turns on automatically; set it to `false` under `integrations` in `~/stack/config/plasma.json` and run `plasma sync --all --apply`.

Re-running changes nothing once installed and ends with `plasma doctor` on every system. See [Update](/docs/update/) or [Uninstall](/docs/uninstall/).

## On a second computer

To clone an existing stack during install, pass its repository address. Because this also installs the tools and libraries pinned in that stack, name only a stack you trust:

```sh
sh install.sh --from STACK_REPO
```

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1 -From STACK_REPO
```

See [Move to another computer](/docs/move-to-another-computer/).

## If something goes wrong

### `plasma: command not found`

This shell predates the `PATH` change. Open a new terminal, restart the agent, or run `~/.local/bin/plasma` (`C:\Users\you\.local\bin\plasma.cmd` in PowerShell).

### Missing git, Python, or Developer Mode

When git or Python is missing, the script exits 1 before writing anything and prints an install command or download page. If your Linux distribution ships Python older than 3.11.4, install a newer one elsewhere. On Windows without Developer Mode:

```text
install.ps1: Windows refused to make a symbolic link: plasma needs Developer Mode. Turn it on in Settings > System > For developers > Developer Mode, then run install.ps1 again.
```

Enable Developer Mode and run `install.ps1` again.

### Checksum mismatch on the `mise` archive

```text
install.sh: mise archive: SHA-256 is [...], want [...] (the pin of this script): nothing installed
```

The download failed its checksum, so nothing was unpacked (on Windows the line starts with `install.ps1:`). Stop and try again later.

### An existing file blocks the install

For `~/.local/bin/plasma`:

```text
install.sh: ~/.local/bin/plasma exists and is not the engine's: move it away and run install.sh again
```

For `~/.plasma/engine`:

```text
install.sh: ~/.plasma/engine exists and is not a git checkout: move it away and run install.sh again
```

Move the file or folder aside and run the script again; an existing git checkout at `~/.plasma/engine` is kept. A `FAIL` from `plasma doctor` prints its fix and points to `~/.plasma/engine/docs/agent-guide.md`.

## Next step

Continue to [Your first project](/docs/your-first-project/) to register a repository.
