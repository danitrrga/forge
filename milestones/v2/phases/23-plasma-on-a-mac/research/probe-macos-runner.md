# Probe: install.sh and `plasma toolchain --fix` on hosted macOS runners

Branch `probe/mac-install` (throwaway, head `719abcdd`, from master `9e5c0a21`). Three runs, called R1, R2 and R3 below:

- R1 https://github.com/danitrrga/plasma/actions/runs/51400983594
- R2 https://github.com/danitrrga/plasma/actions/runs/51402625099
- R3 https://github.com/danitrrga/plasma/actions/runs/51403914306

A green job proves nothing by itself: every step prints its own `>>> exit N` line and the job always ends 0. The results below are those lines.

## Answer

| Step, Homebrew's Python | Today | With the change | Seen green |
|---|---|---|---|
| `install.sh` | stops at line 44 | the patch in "Install" (+22 -9 lines) | R1 `install`, both processors; R2 `old-mac` (macOS 15) |
| `plasma toolchain --fix` | exit 1, only at `pip:PyYAML` (PEP 668) | either of two changes, see "Toolchain" | R3 `brew-session` (Apple silicon); R2 `session` (Intel) |
| `install.sh --from` a stack that pins a toolchain | exit 1, on Linux too | `init` runs `toolchain --fix` first, plus one of the two above | R2 `session`: Apple silicon, Intel, Ubuntu |

Of the example list, mise installed node, python, npm:pnpm and agent-browser on both processors at the first try, without a GitHub token.

## Components

- `probe/*.sh`: one script per question. `probe/patch_which.py` and `probe/patch_initfix.py`: the two engine changes tried, applied on the runner to a toy remote.
- `install.sh` on the branch: the patch. `tests/test_{install_scripts,toolchain,skillpins}.py` on the branch: the darwin skips taken out.

## Facts (R1 `facts`, 27 s; R1 `install (macos-26-intel)`; R2 `stubs`, 16 s; R2 `old-mac`, 30 s)

- `macos-latest` is macOS 26.7.3, `Darwin arm64`. `macos-26-intel` is 26.7.3, `Darwin x86_64`.
- With `PATH=/usr/bin:/bin:/usr/sbin:/sbin`, all of git, python3, curl, tar, shasum, sha256sum, zsh, readlink, mktemp, head, uname, cut and grep exist. `head -n 1`, `mktemp -d`, `readlink LINK` and `cut -d ' ' -f 1` work as install.sh uses them.
- **macOS ships `/sbin/sha256sum`**, on 26.7.3 and on 15.8.3, with GNU's output format. The `shasum` fallback is needed only where `/sbin` is not on PATH, or on a macOS older than those tested. The fallback was run with `/sbin` off PATH: exit 0.
- `/usr/bin/python3` is 3.9.6, with no `tarfile.data_filter`: install.sh refuses it. `/bin/sh` is bash 3.2.57.
- Homebrew's python3: 3.15.3 on Apple silicon (`/opt/homebrew/bin`), 3.14.7 on Intel (`/usr/local/bin`). Both carry an `EXTERNALLY-MANAGED` file.
- The Apple silicon runner also has python.org's Python at `/usr/local/bin/python3`. `/etc/zprofile` runs `path_helper`, which puts `/usr/local/bin` first in a login shell, so without `brew shellenv` in `~/.zprofile` that Python wins there.

**A Mac without the Command Line Tools** could be made on the runner (Xcode and the tools moved away, `xcode-select --reset`), so this was run, not looked up:

- `command -v git` still answers `/usr/bin/git`. `git --version` exits 1 at once: `xcode-select: note: No developer tools were found, requesting install.` `xcode-select -p` exits 2.
- `/usr/bin/python3` does the same, unless python.org's Python is at `/usr/local/bin/python3`: then it runs that one (R3 `python-stub`, `sys.executable` printed).
- With git only looked up, as today, install.sh installs mise and then fails: `install.sh: git clone ... failed`, leaving `~/.local/bin/mise` behind. With `git --version` run instead, it stops before writing anything.
- With only the Command Line Tools (no Xcode), Apple's git and Homebrew's python3: install exit 0.

## Install (R1: 31 s on Apple silicon, 62 s on Intel, whole job)

- Master's script: `install.sh: this script is for Linux; on Windows run install.ps1 (macOS is not supported yet)`, exit 1.
- The patch: accept `Darwin arm64` and `Darwin x86_64`, choose the archive and its SHA-256, fall back to `shasum -a 256`, run `git --version` instead of looking git up, a macOS line for a missing tool, and the PATH line in `~/.zshrc`.
- First run: exit 0, 4 s, doctor `17 passed, 1 warnings, 0 failures`. The warning is `claude is not on PATH`.
- Second run: exit 0, `nothing changed: plasma is already installed`. One new file in the home, `~/.local/state/mise/incomplete-installs/.migrated`; plasma's own logs, state and caches were left out of the comparison.
- Wrong checksum: exit 1, `...: nothing installed`, the home is empty.
- PATH bare (Apple's Python only): exit 1, `Python 3.11.4 or newer is missing`.
- mise's binary is signed and notarized: `accepted`, `source=Notarized Developer ID`; no extended attributes on it.
- `plasma --help` and `plasma doctor` run in `zsh -lic` and `zsh -ic` with Homebrew's folder on PATH: exit 0, 0 failures.
- `plasma plugin add danitrrga/apex` in a new session: exit 0 (R2 `session`). https through urllib answered 200 from all four Pythons tried.

Which zsh finds `plasma` (outer PATH bare; the same on both processors):

| PATH line in | `zsh -c` | `zsh -ic` | `zsh -lc` | `zsh -lic` |
|---|---|---|---|---|
| `.zshrc` | no | yes | no | yes |
| `.zprofile` | no | no | yes | yes |
| `.zshenv` | yes | yes | yes, but last on PATH | yes, but last on PATH |
| `.profile` (today's) | no | no | no | no |

Finding `plasma` is not enough. In `zsh -ic` from a bare PATH, with Homebrew's line in `.zprofile`, `python3` is Apple's 3.9 and plasma ends in a traceback: `plasma/adapters/codex.py", line 7 ... ModuleNotFoundError: No module named 'tomllib'`.

## Toolchain (R1: 50 s Apple silicon, 164 s Intel, 37 s Ubuntu, three cases at once)

The expected failure is **confirmed** with Homebrew's Python, on both processors. pip's text:

```
error: externally-managed-environment

× This environment is externally managed
╰─> To install Python packages system-wide, try brew install
```

What plasma prints (it keeps the last three lines of stderr, so that first line is lost):

```
FAIL  pip:PyYAML             missing, pinned 6.0.3; `python3 -m pip install --disable-pip-version-check PyYAML==6.0.3` failed (exit 1):  | note: If you believe this is a mistake, please contact your Python installation or OS distribution provider. ...
```

- Everything else passes (`6 passed, 0 warnings, 1 failures`); doctor then has one FAIL, `toolchain`.
- mise's own python 3.15.1 already has PyYAML 6.0.3 at that moment, from `~/.default-python-packages`. The failing pip call asks a different Python.
- With mise's shims first on PATH: `7 passed`, doctor `18 passed, 1 warnings, 0 failures`.
- With python.org's Python there is no failure: pip installs into it (R2 `session (macos-latest)`, case `unpatched`).

**On Linux the hole is the same.** Nothing in install.sh, install.ps1 or `plasma/` puts mise's shims on PATH or activates mise (searched: `shims`, `activate`); the docstring at `plasma/toolchain.py:228` says "`python3`, which mise puts first on PATH". Results:

- `ubuntu-latest` passes only because its python3 (3.14.4) already has PyYAML 6.0.3.
- Stock `ubuntu:24.04` with git, python3 and curl (R2 `stock-ubuntu`): `/usr/bin/python3: No module named pip`. With `python3-pip` added: the same PEP 668 failure as on macOS.

Two changes, each seen to clear that FAIL:

| | A. shims folder on PATH, before Homebrew | B. `python_exe()` asks `mise which python3`, else `python3` |
|---|---|---|
| Size | one line in the startup file (added by hand after the install, not by install.sh) | 3 lines in `plasma/toolchain.py:229` |
| `toolchain --fix`, doctor in a new `zsh -lic` | exit 0, exit 0 | exit 0, exit 0 |
| `import yaml` under plain `python3` | 6.0.3 | `ModuleNotFoundError: No module named 'yaml'` |
| What else changes | node, python3 and pnpm of every new terminal become mise's | nothing outside plasma |

## Stack, issue #527 (R1: 52 s macOS, 40 s Ubuntu)

- `sh install.sh --from REPO` with `config/toolchain.json` in the stack ends 1 on macOS **and on Ubuntu**: `init` ends with doctor, whose `toolchain` row fails because nothing is installed yet. `! plasma init: failed -- doctor (exit 1)`, then `install.sh: plasma init failed (exit 1)`.
- After it, `toolchain --fix` and doctor pass with the shims on PATH; without them they fail on macOS at PyYAML. A second `install.sh` then says `nothing changed`.
- With `init` running `plasma toolchain --fix` before its `skills` step when the manifest exists (4 lines at `plasma/cli.py:2675`) and change B: `install --from` exit 0 in one go (15 s Apple silicon, 45 s Intel, 13 s Ubuntu), doctor 0 failures, second run `nothing changed`.

## Suites on macOS, darwin skips out (R1 `suites`, 73 s; R2 `suites`, 121 s)

| Suite | Result |
|---|---|
| `test_toolchain.py`, `test_skillpins.py` | `0 failure(s)`; only the skip line changed |
| `test_update.py`, `test_plugin_pin_mise.py` (real mise), `test_toy_home_env.py` | pass; they had no darwin skip |
| `test_install_scripts.py`, Linux path through a fake `uname` | 72 checks ok |
| `test_install_scripts.py`, macOS path | first 4 FAILs, all expectations written for Linux (`apt install git`, `dnf install python3`, `.bashrc`, `.profile`); 72 checks ok once they expect the macOS text and `.zshrc` |

With B and the `init` change applied, `test_toolchain`, `test_update`, `test_skillpins`, `test_toy_home_env`, `test_fresh_install` (123 checks) and `test_adapters` pass on macOS and Ubuntu.

## Intel

Beyond the archive and its checksum, no step behaved differently. Homebrew is at `/usr/local`, its Python was 3.14.7, and it is slower (`toolchain --fix` 104 s against 26 s with three at once). On Apple silicon, a shell under Rosetta answers `x86_64`: install.sh then installs the Intel mise and ends 0 (R2 `old-mac`).

## Met on the way, not macOS

- Stock `ubuntu:24.04`: mise's node 26.12.1 does not start, `libatomic.so.1: cannot open shared object file`; with `libatomic1` it installs (R3 `stock-node`). plasma's line shows only `installation failed; previous lockfiles were preserved`.
- `plasma update --all` on macOS skips the pip libraries: `ship Linux wheels only, not looked at on darwin` (`plasma/update.py:280`).

## Limits

- In: `PLASMA_INSTALL_REPO`, `--from`, PATH, HOME. Out: `~/.local/bin`, `~/.plasma`, `~/stack`, `~/.claude*`, one zsh startup file, mise's folders.
- Every install ran in a toy HOME under the runner's temp folder, with an empty environment (`env -i`).

## Files read

`install.sh`, `install.ps1` (searched), `.github/workflows/checks.yml`, `examples/toolchain.json`, `plasma/toolchain.py`, `plasma/cli.py` (init), `plasma/lib.py` (`may_write`), `plasma/update.py` (searched), `githooks/pre-push`, the six suites (in part), `tests/fakebin.py`, `.apex/durable/toolchain-design.md` (in part), issues #527 and #543, mise's `SHASUMS256.txt` for v2026.12.6 (both macOS checksums match the ones given), the runner-images README.

## Unproven

What only a real Mac can show:

- Apple's install dialog itself: the runner shows the text and the exit code, not the window, nor how the script behaves while a person answers it.
- A Mac that never had Xcode, Homebrew or python.org's Python. The runner's state was made by moving folders away.
- Terminal.app, iTerm or an editor's terminal: `zsh -lic` stands in for them.
- Which startup files Claude Code's own shell reads on macOS, so whether `.zshrc` alone is enough for the agent. Claude Code was not installed, and doctor's `claude` row stayed a WARN.
- The account's own home: every run used a toy HOME, so `may_write`'s branch for the real profile was not run.
- A browser download of install.sh (quarantine attribute), a company-managed Mac, a proxy.

Not run:

- Shims line and `init` change together; `--from` was seen green in one go only with change B.
- The shims line written by install.sh itself, and its effect on a person who already uses nvm, pyenv or their own mise.
- macOS 14 and older; macOS 15 on Intel; the toolchain step on macOS 15.
- agent-browser beyond `--version`.
- The full engine suite with the changes.
