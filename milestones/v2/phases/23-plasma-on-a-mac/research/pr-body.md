feat(macos): install Plasma on a Mac, pinned tools included
Parcel: critical [area:core, area:docs, area:gate, area:protected]: the workflows, the tag catalogue and a script that a required check runs change, so the owner merges it

## Summary

A person with a Mac, on Apple silicon or Intel, installs Plasma with the same `install.sh` as on Linux and ends with a setup that `plasma doctor` accepts. Until now the script refused to start on a Mac. Closes #543 and closes #527.

- **The installer** picks the mise archive for the system and processor and checks it against its own pinned SHA-256. It runs git instead of only looking it up, because a Mac without Apple's Command Line Tools has a `git` that only opens an install dialog. On macOS it puts `~/.local/bin` on PATH in `~/.zshrc`.
- **The pinned libraries** go into the Python that mise installed. The system's Python refuses them with Homebrew and on stock Ubuntu, so this repairs Linux too.
- **`plasma init`** first installs what the stack pins, and names it. Before, `install.sh --from STACK` ended in an error on Linux and macOS for a stack that pins tools the machine does not have yet.
- **`plasma uninstall`** names the PATH lines in `~/.bashrc` and `~/.zshrc` too.
- **README and guide** have a macOS section.

What changes on purpose outside macOS. On Linux: git is run, the libraries go into mise's Python, init installs the pinned tools, and uninstall names `~/.bashrc`. On Windows: init installs the pinned tools, and a second `install.ps1` ends with the verdict of `plasma doctor`, as `install.sh` already does. Whoever passes `--from` is not asked first, because init already runs such a stack's own code; the README says to name only a stack you trust.

Intel is supported because mise and every tool of the example list have an Intel build at the pinned version, and the runs showed no other difference than the archive. It costs one checksum and one nightly job.

## Test plan

`scripts/dev/installer_run.py` runs the real installer in throwaway homes with an empty environment: install, a second run that must change nothing, new terminal sessions with `plasma --help` and `plasma doctor`, and the hooks started as Claude Code starts them (the guard must let `ls` through and refuse a write into the stack). With `--toolchain` it also installs the pinned tools with real downloads, and a stack given with `--from`.

- Every pull request runs it on Apple silicon. The nightly runs it with `--toolchain` on Apple silicon and Intel. Started by hand on this branch, all green: [run 51439204512](https://github.com/danitrrga/plasma/actions/runs/51439204512) at the head, `installer_run: 0 failure(s) in 23 checks` on both, and the full suites on Windows and macOS (macOS: `122 passed, 0 warnings, 0 failures`; Windows: `116 passed, 0 warnings, 0 failures`). The Windows suite needed a second attempt: in the first, `tests/test_new.py` could not delete its own toy folder, with no check failed. This change does not reach that test; it is #558.
- It can fail, [run 51419833575](https://github.com/danitrrga/plasma/actions/runs/51419833575): with the old `install.sh` it stops at `this script is for Linux`; with the old `plasma init` it stops at `! plasma init: failed -- doctor (exit 1)`, on macOS and on Ubuntu. A control in the script takes the PATH lines out and wants `plasma` not found.
- The library step, [run 51414735782](https://github.com/danitrrga/plasma/actions/runs/51414735782): 10 failures on Linux and on macOS without the change, 0 with it ([run 51415009563](https://github.com/danitrrga/plasma/actions/runs/51415009563)).
- A changed macOS checksum turns `tests/test_install_scripts.py` red, and a step compares both with the list the release publishes.
- **Review:** Claude and Gemini each read the whole change, and a security reviewer read it apart from them. Three findings were fixed and checked again at the head: the README opened the new terminal too late, a second `install.ps1` did not run the doctor, and pip now runs from the home folder. Five small ones wait for a follow-up.

## What was not checked

- **A person's own Mac.** All runs were on GitHub's machines. Not seen: Apple's install dialog, a real account's home, the terminals that people and Orca open, and Claude Code itself.
- **Claude Code opened from the Dock.** It gets no terminal's PATH, so its `python3` should be Apple's old one, on which the hooks cannot run. The README says to start it from a terminal.
- **mise activated in the shell, in a project that pins an old Python.** The same problem is expected there. This was reasoned, not run; the README says it beside the line.
- **Profiles on macOS** (`plasma start`, `plasma run`): their tests cover Linux and Windows only.
- **No network.** If connections hang instead of failing, the tool step can stay silent for about 17 minutes. init says before it that it can take several.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
