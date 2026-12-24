# Claim check of context.md

Against `origin/master` 9e5c0a21 and context.md as it stood at 19:22 on 2026-12-23 (after the pre-mortem). A bare `path:line` is that revision.
"B" is the change where `python_exe()` asks `mise which python3` from HOME; "init change" is `init` running `toolchain --fix` first. Both were tried as patches on `probe/mac-install`, never merged.

- **R5** https://github.com/danitrrga/plasma/actions/runs/51406265978 : B + init change, install.sh as in the earlier trial (no shims). Jobs `r5-*`, macos-latest and stock ubuntu:24.04 with no python3-pip (libatomic1 added).
- **R4** https://github.com/danitrrga/plasma/actions/runs/51405710772 : shims line + init change, the design since dropped.
- R1, R2: runs 51400983594 and 51402625099 of `probe-macos-runner.md`; their logs were opened again for the lines used here.

A green job proves nothing: the results are the `>>> exit N` lines inside the logs.

## False, or true only in part

| Claim | Verdict | Evidence |
|---|---|---|
| "plain `python3` when mise names none" is enough for the pip step | **False** for a stack that pins a library and no python: `install.sh --from` ends 1, and `--fix` ends 1 every time | R5 `r5-which`. `mise which python3`: `python3 is not a mise bin. Perhaps you need to install it first.`, rc 1; B then answers `python3`. macOS: PEP 668 refusal. Ubuntu: `/usr/bin/python3: No module named pip` |
| The pip step asks "the Python mise installed" | **In part.** It asks the python mise *resolves* from HOME, so the person's own `~/.config/mise/config.toml` wins over the pin. Three cases below | R5 `r5-which` |
| "`doctor` passing means the library is in the pinned Python" | **False** when the person's own mise config asks for another python that is installed: the library is in 3.13.11, the pin 3.15.1 is a WARN, doctor exits 0 | R5 `r5-which`, `own-installed` |
| "leave a setup that `plasma toolchain --fix` completes" | **True for the example list, in part otherwise.** (1) With no node on PATH the read-scanner hook row stays unwritten, a WARN, even after `--fix`. (2) A stack with online `skills` also needs `plasma skills --apply`: that step needs the tool installed (plasma/skillpins.py:107-109), `--fix` does not run it, and no doctor row reads skillpins | R5 `r5-offline`; (2) from the code, not run |
| "a second `install.sh` only runs the doctor" | True on Linux and macOS. **False on Windows**: a second `install.ps1` finds the stack, runs no doctor and says `nothing changed: plasma is already installed`, also after a failed init | R5 `r5-offline`; install.ps1:226-227, 235 (code only) |
| `~/.zshrc` "is read ... by every terminal" | **In part.** Read by `zsh -lic` and `-ic`, not by `-c` or `-lc`. Homebrew's line is in `~/.zprofile`, which a shell that is not a login shell skips: `python3` is then Apple's 3.9.6 | R1 `install`; R5 `r5-hooks` |
| "The hooks Plasma writes start in a new zsh session" | True for `zsh -lic`. **False where `python3` is Apple's**: see "The hook rows" | R5 `r5-hooks` |
| The installer's darwin skip goes away because "they passed on macOS without them" | **In part.** test_toolchain and test_skillpins passed as they were. test_install_scripts failed on its macOS path (exit 1) and passed (72 checks) after its expectations were edited | R1 `suites`, R2 `suites (macos-latest)` |
| A bad moment at GitHub "must not block every pull request" | The job that stays on every pull request still downloads mise from GitHub. The `suite` job already does | install.sh:72; checks.yml:120-129 |
| "What changes on Linux" lists four things | It leaves out: the `toolchain` doctor row and the SessionStart note look at another python (cli.py:1902, 2185-2193), and `plasma update` (see "Touched") | the code |

What B answers when the person's own mise config names a python (R5 `r5-which`, the same on both systems):

| Own config | `mise which python3` | B | `install.sh --from` | `--fix` later |
|---|---|---|---|---|
| `3.13.11`, installed | that python, rc 0 | that python | exit 0, `python` WARN | exit 0 |
| `3.12.11`, not installed | `...is a mise bin however it is not currently active`, rc 1 | `python3` | **exit 1** at `pip:PyYAML` | **exit 1** |
| `system` | the same error, rc 1 | `python3` | **exit 1** at `pip:PyYAML` | **exit 1** |

A python that mise holds and no config asks for gives the same error, and B answers `python3`.

## Unproven

- "The pinned tools reach a person's own terminals when they activate mise": seen only with the shims line also there (R4 `from plain`).
- With `mise activate` in the shell file, mise picks the version by folder. A session started in a project that pins an old python may therefore meet the reason the shims were turned down. Not run.
- "It is read ... by every terminal", for real terminals: only `zsh` flags were run. Also Claude Code's own shell, Apple's dialog and a real account home, as context.md says.
- Stopping the install by hand (Ctrl-C) in the middle of the toolchain step. The R4 case `offline cut` was stopped before the clone, so it says nothing about this.
- The text `init` will print before it starts, and the new failure message: they do not exist yet. Today's last line is `! plasma init: failed -- toolchain (exit 1), doctor (exit 1)`; only doctor's FAIL line names `plasma toolchain --fix`.
- The init change on Windows: from the code only.
- A stack whose project lists a plugin, after a failed first run: whether `plasma sync --apply` is needed too.

## True

- **One script, about 20 lines**: +22 -9 (`git diff --numstat` of the trial).
- **Intel**: all four example tools installed on `macos-26-intel` (R1 `toolchain`; R4 `from plain`: `--from` exit 0 in 34 s).
- **git run, not looked up**: with git only looked up, `install.sh: git clone ... failed`, exit 1, mise left behind (R2 `stubs`).
- **`git --version` is harmless** on Linux (72 checks ok, R4 `test_install_scripts (ubuntu-latest)`) and in the toy PATH. That PATH links the real git (tests/test_install_scripts.py:167-168, 213; tests/fakebin.py:20-27), and without it the script stops with the same line. On Windows the no-git and full cases passed on this PC.
  R4's Windows job failed for its own reason: it ran under PowerShell, where `sh` is Git's `bin/sh.exe`, which finds the real `uname` before the fake one. Reproduced here with both `sh` programs. checks.yml runs this suite under `shell: bash`.
- **Pip refusal today** with Homebrew's Python and on stock Ubuntu with pip. Without python3-pip, Ubuntu says `No module named pip` instead.
- **`install.sh --from` a stack that pins tools ends 1 today** on Linux (R1 `stack (ubuntu-latest)`: `! plasma init: failed -- doctor (exit 1)`). On a Mac master's script stops earlier, at install.sh:44.
- **A second `init` refuses**: `! plasma init: already initialised -- run plasma doctor`, exit 1 (cli.py:2650-2656; R5).
- **Uninstall misses `~/.bashrc`** (uninstall.py:647-654 reads `.profile` alone).
- **On Windows only init changes**: install.sh is not used there and `python_exe()` keeps `sys.executable` (toolchain.py:229).
- **Other branches touch other functions**: PR 544 changes cli.py near 713 and 2454; PR 547 changes uninstall.py up to the end of `_uninstall`, just above `_leftovers`.
- **Critical, the owner merges**: `.github/**` is `area:gate`, critical (.github/tags.json). **D111** is there (06-identity/context.md:128, not committed).
- **The nightly can be run by hand on a branch**: full-suites.yml has `workflow_dispatch`.
- **`plasma update` skips the pip libraries on macOS** (update.py:279-280).

## Question 1: `--from` in one go

**B + init change (the design now), R5 `r5-hooks`: yes.** The stack pinned the example list; the home was as the system makes it.

| | macos-latest | ubuntu:24.04, no pip |
|---|---|---|
| `install.sh --from` | exit 0, 17 s, doctor 0 failures | exit 0, 10 s, doctor 0 failures |
| second run | exit 0, `nothing changed`, no file differs | the same |
| doctor in a new shell | exit 0, 18 passed, 1 warning | exit 0, 18 passed, 2 warnings |
| `import yaml` under plain `python3` | `ModuleNotFoundError` | `ModuleNotFoundError` |
| `command -v pnpm` | nothing | nothing |
| `command -v node` | Homebrew's, not the pinned one | nothing |

Ubuntu's second warning: `the hooks/read-injection-scanner.js hook row is not written ... node is not on PATH` (hooks.py:128, 131-134). The pinned node does not count, since it is on nobody's PATH. A Mac with no node of its own would meet the same.

**Order inside the first `--fix`.** `install()` builds both commands before it runs either (toolchain.py:356-361), so `python_exe()` is asked while mise has no python yet, and the pip call goes to the system's Python and fails.
The recheck then asks mise's python, which has the library from `~/.default-python-packages`, and passes. So on a first run pip still runs against the system's Python; one that does not refuse gets the library too.

**Shims line + init change (dropped), R4**: `--from` ended 0 in one go in all seven cases, on Apple silicon, Intel and Ubuntu, `~/.local/bin` already on PATH included; new shells had node, python3, pnpm and yaml.
In a folder whose `mise.toml` pins a python that does not install, or is not trusted, the hook's bare `python3 -P` exits 1: the pre-mortem's reason is confirmed.

Later init steps run with the Python that started `init` (`sys.executable`, lib.py:1855-1858). Hooks use the bare `python3` of Claude Code's PATH (lib.py:1494-1497).

## The hook rows, as the settings hold them (R5 `r5-hooks`)

Run with `sh -c`, the payload on stdin, from the plasma project's folder.

| Shell | python3 | SessionStart | Guard, `ls` | Guard, a refused `cp` |
|---|---|---|---|---|
| `zsh -lic`, Homebrew's line in `.zprofile` | 3.15.3 | exit 0, no message | exit 0 | exit 2, `BLOCKED` |
| `zsh -ic` and `zsh -c`, outer PATH bare | Apple's 3.9.6 | `Unknown option: -P`, then `plasma session-start could not run (is python3 on PATH?)` | **exit 2** | not run |
| `bash -lic` on Ubuntu | 3.12.3 | exit 0 | exit 0 | exit 2, `BLOCKED` |

In the second row the guard refuses a harmless `ls`: python's own usage error is exit 2, the code the guard uses to block. A program opened from the Dock starts with a bare PATH like that one; which PATH Claude Code has there was not seen.
From a folder that pins python 3.9.6, without shims, the guard row exits 0 on both systems.

## No network at the toolchain step (R5 `r5-offline`)

mise was already installed, and the engine and the stack came from local folders, so only this step met the missing network.

| | Connections fail at once | Connections never answer |
|---|---|---|
| exit code of `install.sh --from` | 1 | 1 |
| whole run | macOS 34 s, Ubuntu 1 s | macOS 1030 s, Ubuntu 1010 s |
| toolchain step alone | macOS 29 s, Ubuntu under 1 s | macOS 902 s (the 900 s limit, toolchain.py:36), Ubuntu 885 s |
| printed during that step | nothing until it ends | nothing until it ends |
| second `install.sh` | exit 1, doctor's FAIL | the same |
| second `plasma init` | exit 1, already initialised | the same |
| `plasma toolchain --fix`, network back | exit 0, 10 s and 8 s | exit 0, 13 s and 7 s |
| doctor, then `install.sh` | exit 0, exit 0 `nothing changed` | exit 0, exit 0 |

- `init` goes on after the failed step: skills, sync and doctor run, so the hooks and settings are written. It ends `! plasma init: failed -- toolchain (exit 1), doctor (exit 1)`.
- The reason shown is not the network. Each tool says `npm:pnpm@10.32.1: Skipped due to failed dependency | mise ERROR Version: ... | mise ERROR Run with --verbose`: `tool_run` keeps the last three lines (toolchain.py:200). At the limit it says `timed out after 900 seconds`.
- When connections never answer and mise is already there, `install.sh` is silent for about 125 s before its first line, at `mise --version` (install.sh:63). That is so today.
- With no network from the start, the clone of the stack fails first and nothing is written (cli.py:2665-2669), so `init` can be run again (from the code).

## A stack that is not the person's own (from the code)

**Today, `plasma init --from REPO`:**

- **Runs code during init**: `doctor_extra` of the stack's `config/plasma.json`. Each row's words go to this Python (`lib.run`, cli.py:1286, 1301; lib.py:1855-1858), and init ends with the doctor (cli.py:2681). A row may be `-c` and any code.
- **Writes what runs in the next Claude Code session**: `user_hooks`, any command, into `~/.claude/settings.json` (hooks.py:250-280); `user_settings`, any key and `env` (hooks.py:691-710); a project's own `hooks`, `env` and `permissions` (skills.py:405-416), for each project whose folder exists, the engine's own included; MCP servers with any `command` (mcp.py:97-120, 1031-1037).
- **Writes what agents read**: the stack's skills, linked into `~/.claude/skills` (relink_skills.py:42-45), and its `AGENT-SYSTEM.md`, copied into the projects.
- **Does not install** a tool, a library or a plugin pin. A listed plugin that is missing is a doctor FAIL (cli.py:1663-1674).

**What `plasma toolchain --fix` adds:**

- **mise tools of any name and backend**, with any option but `version` (toolchain.py:74-97, OPTION_KEY at 33). The options go into mise's file as they are.
  - `postinstall` runs a command after the install (https://mise.jdx.dev/dev-tools/tool-options.html).
  - npm: "By default mise does not run dependency scripts"; the entry's own `allow_builds` turns them on (https://mise.jdx.dev/dev-tools/backends/npm.html).
  - `http:` tools take any `url`. plasma asks for a checksum only when a skill uses the tool (examples/toolchain.json:2).
- **pip libraries**: `pip install name==version`, no hashes (toolchain.py:360); also through `~/.default-python-packages`.
- **Plugin pins**: plasma downloads the archive of a 40-character commit, https only, from the host the entry's `url` names (plugins.py:883, 945-947), unpacks it with the `data` filter (921) and links it under `~/.plasma/plugins` (982-990). Nothing of it runs then.
  With the init change the plugin is there before skills and sync, so its skills are linked, and for a project that lists it its permission rules are written and `claude plugin marketplace add` is run (plugins.py:277-282, 618-620). R4 `from plugin`: exit 0.
  A private plugin needs its key in `credentials/secrets.json`, which init has just made empty: the pin fails with a 404 line (994-997).

## Question 3: init's toolchain step on Windows, and with no mise

- **Windows, mise there**: tools are installed that today only `--fix` installs; pip goes into the Python running plasma (toolchain.py:229). mise's tools still are on no PATH (toolchain-design.md:315).
- **No mise** (Smart App Control on, or removed): each mise tool is a FAIL (toolchain.py:211-214, 280-281) and init ends 1, as today through doctor. Nothing is downloaded for them: the failed `mise install` cannot start.
- **Plugin pins** need no mise (toolchain.py:141-144, 363-367). A stack that pins only plugins ends 1 today and would end 0, on every system.
- `mise ls` is not asked when the list has no mise tool (toolchain.py:259).

## Question 4: mise's shims

- The folder is `<data dir>/shims`: `MISE_DATA_DIR`, else `XDG_DATA_HOME/mise`, else `~/.local/share/mise`; `MISE_SHIMS_DIR` moves it (https://mise.jdx.dev/directories.html). Seen in R4 `from plain`: `md/shims/agent-browser` and `xd/mise/shims/agent-browser`.
- mise on both together: "You can do both: put `mise activate --shims` in a login profile and `mise activate` in your interactive startup file"; "By default, activation also keeps the shim directories on `PATH`, behind the real tool directories" (https://mise.jdx.dev/dev-tools/shims.html).
- plasma/uninstall.py:660 and any fixed `~/.local/share/mise` path do not follow those variables.

## Touched, and not in the two research files

- **plasma/update.py:326-347, 355-360**: `with_python` puts the new python's folder first on PATH so that pip and the check ask it. B does not read PATH, so that has no effect while mise names a python.
- **SessionStart**: `check_and_tell` runs `toolchain.row()` in every session (cli.py:2185-2193, 2230). `check()` calls `python_exe()` twice (toolchain.py:234, 327), so B adds two runs of `mise which` to each session start, inside the 60 s limit.
- **tests/test_toolchain.py:174-206**: the fake mise exits 99 on `which`, so the suite passes through the fallback and does not test B's new answer.
- **tests/test_fresh_install.py:460**: init is tested only without `config/toolchain.json`; the new step has no test.
- **Windows**: the `uname` fake works only under Git's `usr/bin/sh.exe` (checks.yml, `shell: bash`).
- **Texts on init's steps**: README.md:245-251; docs/agent-guide.md:204-206 and the recipe "A second machine with the same stack" (section 8); cli.py:3 and 2927; docs/assets/src/transcript.json (made by capture.py:27).
- **Texts on which python is asked**: toolchain.py:12-16, 227; cli.py:2186-2188; docs/agent-guide.md:155 and `### doctor: toolchain`; examples/toolchain.json:2 ("libraries scripts import under plain python3").
- **install.ps1:131, 137**: "only a tool pinned in config/toolchain.json does" need mise; still true, but init now meets it.
- **Open pull requests**: 544 (cli.py, lib.py), 547 (uninstall.py, docs/agent-guide.md, tests/test_uninstall.py), 545 (ci.yml, not checks.yml), 549 (configure.py).
- **Other work**: heal 03-issue-fixes leaves toolchain.py and the workflows out (plan.md:11). Phase 11 lists toolchain and update as its own.
- **ADRs**: 0011 (user-scope settings changes are critical, the owner merges) and 0012 (keep hooks lean), next to the two that context-map.md names for the gate.

## Could not look at

- Nothing was run on a real Mac. The black-hole case used an unreachable proxy address, not a cut cable.
- mise's page on `mise which` documents no errors; the messages above come from the runs.
- mise's pages do not say whether `postinstall` needs a trusted file.
