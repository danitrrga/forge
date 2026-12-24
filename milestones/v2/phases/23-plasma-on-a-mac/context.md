# Context: 23-plasma-on-a-mac

Issues: danitrrga/plasma#543 (the installer) and danitrrga/plasma#527 (the toolchain step). One phase, because a person needs both for a complete setup.

## Intent
A person with a Mac installs Plasma with the same script as on Linux and ends with a setup that `plasma doctor` accepts. Today they cannot start: `install.sh` stops on any system that is not Linux. The engine is already tested on macOS; what is missing is the way in, and the one step nobody ever ran there, `plasma toolchain --fix`.

## What success means
- On a clean macOS runner with Apple silicon, `sh install.sh` ends without an error; a second run changes nothing and says so.
- In a new zsh session `plasma --help` runs, and `plasma doctor` has no FAIL.
- The macOS archive of mise is pinned by checksum; a wrong archive installs nothing; the test that compares the pins covers it.
- `plasma toolchain --fix` with the example list, then `plasma doctor`, pass on that runner.
- Whether Macs with an Intel processor are supported is decided and written down, and the installer says it when they are not.
- README and guide have a macOS section, and no text still says that macOS is not supported (the web page excepted: another session's).
- The hooks Plasma writes start in a new login zsh session (`zsh -lic`, what a terminal opens) as Claude Code starts them there (a bare `python3 -P`).
- Linux and Windows keep passing every check they pass today; what changes there on purpose is named under Assumptions.

## Decisions
- macOS support is wanted, as one phase led by an agent (D111 of phase 06, 2026-12-23). Rejected: leaving the installer Linux-only.

## Assumptions
- One `install.sh` for Linux and macOS: trying it took about 20 lines, so there is no second script.
- Macs with an Intel processor are supported. mise and all four tools of the example list have an Intel build at the pinned version, and trying it showed no difference but the archive and its checksum. Cost: one checksum line and one nightly job. It is dropped the day mise or a pinned tool drops it.
- git is run (`git --version`), not only looked up, on both systems: on a Mac without Apple's Command Line Tools `/usr/bin/git` exists and only opens an install dialog, and today's check would leave mise behind and then fail at the clone.
- On macOS the PATH block goes into `~/.zshrc` alone, made when missing. It is read after Homebrew's line and by every terminal. A person whose shell is not zsh is told the line in the README.
- The pip step asks the Python mise installed (`mise which python3`, asked from HOME; plain `python3` when mise names none), on Linux and macOS; Windows keeps its own. Today it asks the system's Python, which refuses (PEP 668) with Homebrew's Python and on stock Ubuntu alike. Turned down after the pre-mortem: mise's shims first on PATH, because in a project that pins an old Python the hooks, the command guard included, would run on it or not start.
- The pinned tools reach a person's own terminals when they activate mise in their shell, as on Linux today. The README and the guide say the line; the installer does not write it. So `doctor` passing means the library is in the Python mise resolves (the pinned one, or the one the person's own mise config asks for, which stays a WARN), not in the system's; the guide says so. When mise names no Python (a stack that pins a library and no python), plain `python3` is asked as today and pip's own refusal is shown.
- `plasma init` runs `plasma toolchain --fix` before its other steps when the stack holds `config/toolchain.json`, on every system. Today `install.sh --from STACK` ends 1 on Linux and macOS alike for a stack that pins tools, because init's doctor runs before anything is installed. A stack without that file sees no change.
- `plasma init` says before it starts that it installs the tools the stack pins, and names them (asked by the coordinator). A stack that is not the person's own: nobody is asked, because init already runs such a stack's code today (its `doctor_extra` command, `research/claim-check.md`), so whoever passes `--from` already trusts it; the README says that `--from` installs what the stack pins. A machine without network: init ends 1 and the rest of its steps still run; seen to take seconds when connections fail and up to about 17 minutes, silent, when they never answer, so the line before it says that it downloads and can take several minutes.
- `plasma/cli.py` and `plasma/uninstall.py` are changed by other open branches too, in other functions: only `cmd_init` and `_leftovers` are touched here, and the newer master is merged in before the final review.
- `plasma uninstall` names the PATH block in every shell file `install.sh` writes: `~/.zshrc`, and `~/.bashrc`, which it misses today.
- Proof: on every pull request, one job on the Apple silicon runner from an empty environment: the real installer, a second run, new zsh sessions, `plasma doctor`. The toolchain step and `--from` a stack that pins tools download from GitHub, nodejs.org and npm, so they run in the nightly (Apple silicon and Intel) and by hand on this pull request's branch before it is ready; a bad moment there must not block every pull request.
- The darwin skips of the installer, toolchain and skill-pin tests go away: on macOS the last two passed as they are, the installer's once its Linux expectations (package manager's line, shell files) had macOS twins.
- What changes on Linux: git is run and not only looked up, the pip step's Python, `init` installing what the stack pins, and `uninstall` naming `~/.bashrc`. On Windows: only `init` installing what the stack pins.
- After a failed toolchain step in `init`, the message names `plasma toolchain --fix`, then `plasma skills --apply`, as the way to finish: a second `install.sh` only runs the doctor and a second `init` refuses.
- One part and one pull request. It changes workflow files, so it is critical and the owner merges it.
- The pull request says what only a real Mac could show: Apple's install dialog, a real account home, the terminals themselves, Claude Code's own shell, and an app opened from the Dock: it gets no shell's PATH, so its `python3` is Apple's 3.9, which the hooks cannot use. The README says to start Claude Code from a terminal.
- Out: the consent window (#526), the web page, profiles on macOS (`plasma start`, `plasma run`), the prune timer, pip libraries in `plasma update` on macOS, a Rosetta shell (it gets the Intel mise, which works), node on stock Ubuntu without `libatomic1`.
- Not UI: the installer prints lines of text, in the form it already has.

## Surfaces
security (a downloaded program is checked and installed; a workflow changes)

## Approved UI
None.

## Research
- `research/probe-macos-runner.md`: what the installer and the toolchain step do on real macOS runners (both processors) and Linux, the patch tried and what only a real Mac could show. The patch is on the throwaway branch `probe/mac-install`, to read, never to merge.
- `research/context-map.md`: every line of code, test, workflow and text this touches, the uninstaller, the macOS skips, the ADRs and the review severity of each file.
- `research/claim-check.md`: each claim of this file against the code, the chosen pair of changes run together, no network, someone else's stack, the hooks from a new zsh.
