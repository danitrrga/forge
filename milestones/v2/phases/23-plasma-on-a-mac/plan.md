---
{
  "size": {"tag": "normal", "parts": 1, "agents": 4},
  "criteria": [
    {"id": "C1", "text": "On a clean Mac `sh install.sh` ends without an error and a second run changes nothing and says so. In a new terminal session `plasma --help` runs, `plasma doctor` has no FAIL, and the hooks work as Claude Code starts them: the session start passes, the command guard lets `ls` through and refuses a write into the stack.", "measure": "The job `Installer (macos-latest)` of `checks.yml` runs `python scripts/dev/installer_run.py` from an empty environment: both runs exit 0, the second with `nothing changed` and no file of the home different outside the closed list in T5; in new `zsh -lic` sessions `--help` and doctor exit 0 and the hook commands, taken as written from the settings files, exit 0, 0 and 2 with `BLOCKED`. Its control, the PATH block taken out of `~/.zshrc`, must make `plasma` not found."},
    {"id": "C2", "text": "Only the pinned mise is ever installed: a wrong archive installs nothing on either kind of Mac, and a pin moved in one place and forgotten in another turns a pull request red.", "measure": "`python3 tests/test_install_scripts.py` exits 0 on Linux, Windows and macOS, and the macOS step of the `portable` job finds both macOS checksums in the release's own SHASUMS256.txt."},
    {"id": "C3", "text": "The pinned tools install on Macs with Apple silicon and with an Intel processor, both with `plasma toolchain --fix` on the example list and in one go with `install.sh --from` a stack that pins them; `plasma doctor` has no FAIL after either.", "measure": "`python scripts/dev/installer_run.py --toolchain` exits 0 on `macos-latest` and `macos-26-intel` in the nightly workflow, started by hand on this branch (`gh workflow run full-suites.yml --ref <branch>`) before the pull request is ready."},
    {"id": "C4", "text": "A person keeps what they had and reads what to do. Their lines in `~/.zshrc` and their mise stay, and the libraries go into the Python their mise uses. A missing git or Python stops before anything is written; a toolchain that could not be downloaded leaves the rest set up and names the two commands that finish it. README and guide cover macOS, both processors, and no text says it is not supported. `plasma uninstall` names the block in every shell file the installer writes.", "measure": "`python3 tests/test_install_scripts.py`, `test_toolchain.py`, `test_fresh_install.py`, `test_low_fixes.py`, `test_instruction_doctor.py` and `test_agent_guide.py` exit 0; the search of T6 finds nothing; `README.md` and `docs/agent-guide.md` each have a macOS section and the line that activates mise, and a reviewer follows both line by line."},
    {"id": "C5", "text": "Linux and Windows keep passing every check they pass today, and what changes there is only what `context.md` names.", "measure": "`All checks` is green on the pull request, `Linux dry-run unchanged` without the `dryrun-change` label; the nightly workflow started on the branch is green on Windows and macOS."}
  ],
  "tasks": [
    {
      "id": "T1",
      "part": 1,
      "type": "feature",
      "wave": 1,
      "files": ["install.sh", "install.ps1", "tests/test_install_scripts.py", ".github/workflows/checks.yml"],
      "depends_on": [],
      "tests": [
        {"run": "python3 tests/test_install_scripts.py", "measures": "the installer in toy homes: the archive and checksum chosen for each system and processor, a git that does not run, the shell file written, a second run, and that every checksum in the scripts equals the one in checks.yml", "red": "on the current install.sh, with a `uname` that says Darwin arm64: `this script is for Linux`, exit 1 where the macos-arm64 archive is wanted; with a git that exits 1: `~/.local/bin/mise` is there, want nothing written; with one macOS checksum changed in the script: the pins differ from checks.yml"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T2",
      "part": 1,
      "type": "bug",
      "wave": 1,
      "files": ["plasma/toolchain.py", "plasma/update.py", "examples/toolchain.json", "tests/test_toolchain.py", "tests/test_skillpins.py"],
      "depends_on": [],
      "tests": [
        {"run": "python3 tests/test_toolchain.py", "measures": "which Python is asked for the libraries: the one mise names, the one mise has only just installed in the same run, and plain `python3` when mise names none", "red": "on the current code pip is called as `python3 -m pip install ...`, want the path the fake mise gave; with the interpreter chosen before `mise install` runs (the trial's patch), the first `--fix` still calls `python3`"},
        {"run": "python3 tests/test_skillpins.py", "measures": "that the suite of the skill pins runs on macOS", "red": "on macOS today it prints NOT RUN, NOT ARMED and exits 77, want 0"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T3",
      "part": 1,
      "type": "bug",
      "wave": 1,
      "files": ["plasma/cli.py", "tests/test_fresh_install.py"],
      "depends_on": [],
      "tests": [
        {"run": "python3 tests/test_fresh_install.py", "measures": "`plasma init --from` a stack that pins a tool, with a fake mise. Linux and macOS: the tool is named, then installed before the other steps, exit 0. Every system: what is said and still done when the step fails", "red": "on the current code, Linux and macOS: exit 1, `! plasma init: failed -- doctor (exit 1)`, and the fake mise was never asked to install, want exit 0 and one `mise install`; on Windows: no toolchain step and no line that names the tool, want both before `skills`"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T4",
      "part": 1,
      "type": "bug",
      "wave": 1,
      "files": ["plasma/uninstall.py", "tests/test_low_fixes.py"],
      "depends_on": [],
      "tests": [
        {"run": "python3 tests/test_low_fixes.py", "measures": "which shell files the uninstall names when `~/.profile`, `~/.bashrc` and `~/.zshrc` hold the block, and that one without it is not named", "red": "on the current code only `~/.profile` is named, want all three"}
      ],
      "size": "small",
      "ui": false
    },
    {
      "id": "T5",
      "part": 1,
      "type": "feature",
      "wave": 2,
      "files": ["scripts/dev/installer_run.py", ".github/workflows/checks.yml", ".github/workflows/full-suites.yml", ".github/tags.json", "tests/test_tags_catalogue.py"],
      "depends_on": ["T1", "T2", "T3"],
      "tests": [
        {"run": "python3 scripts/dev/installer_run.py --toolchain", "measures": "the real installer, a second run, new sessions, doctor, the hooks, and the pinned tools with real downloads, in throwaway homes", "red": "with the `cmd_init` of master in the checkout: `! plasma init: failed -- doctor (exit 1)` at the `--from` step, exit 1; on a macOS runner with master's install.sh it stops at `this script is for Linux`"},
        {"run": "python3 tests/test_tags_catalogue.py", "measures": "that the new script, which a required check runs from the pull request's own checkout, is critical like the other two", "red": "against the catalogue without it: `scripts/dev/installer_run.py: want critical, got medium`"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T6",
      "part": 1,
      "type": "feature",
      "wave": 2,
      "files": ["README.md", "docs/agent-guide.md"],
      "depends_on": ["T1", "T2", "T3", "T4"],
      "tests": [
        {"run": "! git grep -nE 'not support (it yet|macOS)|macOS is not supported|script is for Linux;' -- . ':!.apex' ':!tests' ':!scripts/dev'", "measures": "that no text a person reads still says macOS is not supported; tests and `scripts/dev` are left out, since they may quote the old message as the failure they were seen with", "red": "today it lists two lines of README.md, one of install.sh and exits 1"}
      ],
      "size": "small",
      "ui": false
    }
  ],
  "not_built": [
    {"what": "mise's shims first on PATH", "why": "Turned down in the discuss: in a folder that pins an old Python the hooks, the command guard included, run on it or do not start. Seen on runners."},
    {"what": "A doctor row, or a different hook command, for Claude Code opened from the Dock", "why": "A doctor run in a terminal cannot see the PATH an app gets from the Dock, and there is no Mac here to measure it. The README says to start from a terminal. A Mac user whose guard refuses everything would bring it back."},
    {"what": "Stopping to ask before installing what somebody else's stack pins", "why": "`init` already runs such a stack's own commands today, so `--from` is already an act of trust. init names the tools first and the README says it. A stack meant for strangers to try would change the call."},
    {"what": "Progress lines, or a shorter limit, while the tools download", "why": "The line before the step says it can take several minutes. Connections that never answer are the only case seen to take long (about 17 minutes). A report of somebody stopping a healthy install would bring it."},
    {"what": "A GitHub token for mise in the nightly", "why": "The four tools installed several times on both processors without one. A night that is red with GitHub's rate limit would bring it."},
    {"what": "A Linux job that runs the installer with real tools", "why": "Nobody asked for it, and the same path was seen green on stock Ubuntu. The script runs there by hand. A Linux report of a failed `--from` would bring it."},
    {"what": "Following ZDOTDIR, or writing the PATH line for fish or bash on macOS", "why": "zsh with `~/.zshrc` is what a Mac opens; the README gives the line for the rest."},
    {"what": "Showing the first line of pip's refusal", "why": "The last three lines, which name PEP 668, are shown, and with mise's Python the refusal stays only for a stack that pins a library and no Python."}
  ],
  "later": [
    {"what": "`plasma uninstall` does not name `~/.local/bin/mise`, on any system", "why": "It was so before this phase and may be the person's own mise by then: naming it needs a rule."},
    {"what": "The README says shell completion and the prune timer are Linux-only; the runs show zsh and bash completion working on macOS", "why": "A test pins that sentence and phase 11 holds both features."},
    {"what": "In the nightly, `tests/test_doctor_profiles.py` still skips macOS for a reason that is gone, and `tests/test_prune_worktrees.py` is listed as unable to run there but passes", "why": "Neither is the installer or the toolchain."},
    {"what": "`with_python` of `plasma/update.py` no longer decides anything while mise names a Python", "why": "It still serves as the fallback; removing it is a change of `plasma update`, which phase 11 holds for macOS."},
    {"what": "`.apex/durable/toolchain-design.md` says that `plasma init` installs the owner's versions and that `python3` is mise's", "why": "A working document: the lead corrects it at the close of the phase."}
  ]
}
---

## Goal
A person with a Mac, on either processor, installs Plasma with the script Linux already has and ends with a setup that `plasma doctor` accepts, hooks and pinned tools included. Today the script refuses to start on a Mac, and the step that installs the pinned tools fails there. That step fails the same way on a stock Ubuntu, so the repair serves both.

## Approach
Everything carries out the one decision of `context.md` (macOS support, as one phase). Wave 1 is the four changes to the product, with no file in common. Wave 2 is the proof on real Macs and the texts, which need wave 1's behaviour and wording.

**Where each objection of the pre-mortem is answered**
- No other software in the criteria: C1 (Claude Code's hooks) and C4 (a person's own mise and shell file). nvm and pyenv get no code: the installer adds only its PATH block, and the README says which `python3` the hooks need.
- Shims first on PATH, never tried with the `init` change, and never reaching old installs: the shims are dropped, so all three fall. What replaced them was run together on both systems (`research/claim-check.md`, R5).
- "A second run" does not finish a failed setup: T3's message names the two commands that do.
- Installing what somebody else's stack pins: settled in `context.md`; init names the tools (T3) and the README says it (T6).
- Real downloads on every pull request: only the installer runs there. The tools run in the nightly.
- More changes on Linux and Windows than the criteria counted: `context.md` now lists them, and C5 holds the work to that list.

**Shapes weighed**
- The mise pins. Either one file that every reader opens, or a checksum per archive inside `install.sh` compared by a test. The second: a person downloads `install.sh` alone, so it cannot read another file. `install.sh` owns its checksums, and `checks.yml` holds the second copy.
- The proof. Either steps written in both workflows, or one script that both call. The second, so the pull request and the nightly cannot drift apart.
- The Python that pip is asked of has one owner, `python_exe()`.

**Gaps filled here, for the post-mortem to check**
- `install()` chooses the Python before `mise install` has run, so on a first run pip still goes to the system's Python. T2 chooses it afterwards.
- `check()` runs at every session start and would ask mise twice for the same answer. T2 asks once.
- The macOS checksums are compared in the pull request with the list the release publishes. Without that, an Intel checksum that somebody forgot to move would only show at night.
- The new script becomes critical in `.github/tags.json`, by the catalogue's own rule for scripts that a required check runs.
- Activating mise in the shell brings back, in a folder that pins an old Python, the problem the shims had. The README says so beside the line. This was reasoned, not run.
- `plasma sync` is not named among the commands that finish a failed install: init still runs it, and each session start runs it again for its project.

**For all.** Read `AGENTS.md` first. Only toy worlds, never the real home; nothing under `.apex/`. The trial is on `origin/probe/mac-install`: read it, do not merge or copy its test edits. Native Windows is slow for these suites: use WSL or a limit of several minutes. No executor has a Mac. What needs one runs on GitHub's runners at the wave's gate, so say in the report which lines were not seen here.

### T1: the installer
- `install.sh` accepts Linux on x86_64 and macOS on arm64 and x86_64, picks the archive and its checksum from that, and stops as today on anything else, with a line that is true for that system. Checksums of `v2026.12.6`, checked against the release's list while planning: macos-arm64 `6d227bb105a16b01d4a60b3c91c2a9e65787657dbefb30c5569b66548d064e51`, macos-x64 `048b6f7858c66efc1d862911045a2df51dfaa2f2b13f8fbdb7ddf5af7506a9d9`.
- git is run (`git --version`), on both systems, before anything is written. `shasum -a 256` serves where `sha256sum` is missing.
- The macOS lines for a missing tool: `xcode-select --install` for git; for Python, `brew install python3` when Homebrew is there and python.org when not.
- On macOS the PATH block, with the same marker, goes into `~/.zshrc` alone, made when missing and added after what is there. Linux keeps its two files.
- The headers of both scripts and the test's docstring say what is now true: the systems, the number of checksums, the readers. `install.ps1` changes in comments only.
- `checks.yml`, job `portable`: a macOS step that holds the version and both macOS checksums and fails when either is not in the release's SHASUMS256.txt. Correct the comment on `test_install_scripts.py` there.
- The test: `pins()` and `script_pins()` read every checksum, and one that a script holds and `checks.yml` does not is a failure, so none can go uncompared again. The choice of archive and the stop on a wrong one run for the three supported pairs on every system, through a fake `uname`. The whole run uses the system's own path, so on macOS it is the macOS one with `.zshrc`. Both darwin skips go.

Done when the suite passes on Linux and Windows here and in `Portable (macos-latest)` at the gate.

### T2: the Python that gets the libraries
- `python_exe()` off Windows asks `mise which python3` from HOME and takes the answer when it is an absolute path; else plain `python3`. Windows keeps its own.
- `install()` chooses it after `mise install` has ended. `check()` asks once and uses the answer for the libraries and for the line it prints.
- The fake mise of the test learns `which python3`: a path, or the real error (`python3 is not a mise bin`, exit 1). Cases: mise names a Python; mise names one only after the install of the same run; mise names none, and pip's refusal reaches the person.
- The gates of `test_toolchain.py` and `test_skillpins.py` stay for Windows only. `test_toy_home_env.py` follows by itself.
- Texts that become false: the docstrings of `toolchain.py`, the one of `with_python` in `update.py` (no change of code there), and the `_doc` of `examples/toolchain.json`, which also says that `plasma init` copies that file: it does not.

Done when both suites pass on Linux, and `tests/test_update.py`, `tests/test_toy_home_env.py` and the Windows cases still do.

### T3: init installs what the stack pins
- Only `cmd_init` changes in `plasma/cli.py`: other open branches edit other functions of that file.
- After the two homes are written and before the `skills` step, when the stack holds `config/toolchain.json`: a line that names each tool and library this system will get, with its version, and says that it downloads and can take several minutes; then `plasma toolchain --fix` as a step like the others. A list that cannot be read is left to the step, which says why.
- When the step fails the others still run, init ends 1, and a line says how to finish: `plasma toolchain --fix`, then `plasma skills --apply`.
- Without the file the output is as today: assert it in the world that has none.
- The cases use a fake mise and tools only, so they do not depend on T2. What each system asserts:
  - Linux and macOS: the install that succeeds (the tool named, one `mise install` before `skills`, exit 0) and the one that fails.
  - Windows: only the one that fails, because there the fake is a `mise.cmd`, which `toolchain.py` cannot start by its bare name. The line names the tools, the step comes before `skills`, the others still run, init ends 1 and names the two commands. How `toolchain.py` starts mise does not change here.

Done when the suite passes on Linux and Windows, each with its own cases, and the report says that the successful install was not seen on Windows.

### T4: uninstall names every file
Only `_leftovers` changes: it looks for the marker in `~/.profile`, `~/.bashrc` and `~/.zshrc`, and names each file that holds it with the same advice as today. Two open branches change other parts of `uninstall.py`: keep the diff inside the function.

### T5: the proof on real Macs
- `scripts/dev/installer_run.py`, in the manner of `newcomer.py`: it prints each command and its output, and exits 1 when any check fails. It uses throwaway homes with an empty environment and the system's bare PATH; on macOS the home starts with Homebrew's line in `~/.zprofile`, as Homebrew's own installer asks. The engine it installs is the checkout's own HEAD, through a local bare repository (so the job needs the full history).
- Without options: the installer, a second run, then new login sessions with `plasma --help`, `plasma doctor` and the hook commands of C1, and last the control with the block taken out.
- The installer is started from a new login session of that home, so Homebrew's Python is found. One case more, on macOS only: `sh install.sh` started directly with the system's bare PATH, where `python3` is Apple's, must exit 1 naming Python 3.11.4 and leave the home as it was.
- The second run is compared file by file and link by link. Left out, and nothing else: `~/.local/state/mise/` (mise writes there the first time it is asked for its version), `~/.plasma/logs/`, `~/.plasma/state/`, `~/.cache/`, `~/Library/` and `*.pyc`. A difference anywhere else is a failure to report, not a reason to add to the list.
- With `--toolchain`, also: the example list copied into that stack, `plasma toolchain --fix`, doctor; then a second home with `--from` a stack repository that holds the list, a second run and doctor.
- The session shell is zsh on macOS and bash elsewhere, so the executor can run both forms in WSL before any runner does. No Linux job comes with it.
- `checks.yml`: the job `Installer (macos-latest)`, without `--toolchain`. `full-suites.yml`: a job with `--toolchain` on `macos-latest` and `macos-26-intel`. The nightly issue counts both jobs, and its text no longer speaks of the suites alone.
- `full-suites.yml`: `test_skillpins.py`, `test_toolchain.py` and `test_toy_home_env.py` leave the macOS `expect` list, and the comment above it is corrected.
- `checks.yml`, the comment above the step "the toolchain's Windows cases": it says the part with a fake mise is Linux-only, and after T2 that part runs on macOS too.
- `actionlint` must know the runner `macos-26-intel`. Run it and `zizmor` as `githooks/ci-local` does.

Done when the script passes in WSL in both forms, the control and the red of the frontmatter were seen, and the new job is green at the gate.

### T6: the texts
- `README.md`: a `### macOS` section between Linux and Windows. It holds:
  - the same commands as Linux, and both processors;
  - what must be there first: Apple's Command Line Tools for git, and Python 3.11.4 or newer from Homebrew or python.org, because Apple's own is too old;
  - which file gets the PATH line, and the line itself for another shell;
  - start Claude Code from a terminal, not from the Dock, and why: the hooks run the `python3` of the PATH it started with, and that must be 3.11.4 or newer, with pyenv or nvm too.
- For Linux and macOS alike: the line that activates mise, for a person who wants the pinned tools in their own terminals, with its cost in a folder that pins an old Python; and that `--from` installs what the stack pins.
- The two lines that say macOS is not supported go. `Requirements` names macOS. The paragraph on `plasma init` gains the new step.
- `docs/agent-guide.md`: `plasma toolchain` and `doctor: toolchain` (which Python is looked at, so a pass speaks of mise's Python and not the system's; what a person's own mise config changes), `plasma init` (the step, and how to finish a failed one), and the recipe for a fresh machine (`install.sh` on Linux and macOS).
- The guide also gets a short macOS section beside that recipe: both processors, what must be there first, `~/.zshrc`, and Claude Code started from a terminal, each in a few words, pointing at the README for the rest. The line that activates mise is written out in the guide too, with its cost.
- The README may hold the word "Linux-only" in one sentence only, and the Quickstart no "git clone": `tests/test_instruction_doctor.py` checks both.

Done when the search finds nothing, both documents have the macOS section and the line that activates mise, and the two documentation suites pass.

**Before the pull request is ready** (the lead, not a task)
- Merge the newer master: open branches touch `cli.py` and `uninstall.py` in other functions.
- Start the nightly workflow on the branch. It is the only proof of C3.
- The pull request says what only a real Mac could show, as `context.md` lists it, and adds the terminals that Orca opens. It changes workflows, so it is critical and the owner merges it.
- Afterwards the throwaway branch `probe/mac-install` goes.

## Size
Normal, one part, six tasks: the pre-mortem's tag and the top of its band. The toolchain, `init` and the uninstall are separate tasks because their files are disjoint and each has its own failing test, so all of wave 1 runs side by side, one agent each.
