# Context map: the installer and the toolchain on macOS

Read at `origin/master` 9e5c0a21. A bare `path:line` is that revision. `[run N]` is a GitHub Actions run whose log was read:
run 51353014083 (CI on master, 2026-12-23) and run 51306563476 (nightly Full suites, 2026-12-23, green).

`macos-latest` in both runs is the image `macos-26-arm64`, macOS 26.7.3: Apple silicon. No job runs on an Intel Mac.

---

# A. Map of the area

## A1. install.sh, step by step

| Step | Lines | On macOS | Windows twin |
|---|---|---|---|
| Header, pin | install.sh:2, 12-16 | "plasma on Linux"; "the three readers"; one `MISE_SHA256`, no name of its platform | install.ps1:14-22 |
| Package manager's line | install.sh:33-42 | knows apt, dnf, pacman, zypper, apk; else "install $1 with your distribution's package manager". No brew, no `xcode-select` | install.ps1:119-124: `winget` when it is there, else the download page |
| OS gate | install.sh:44 | stops: "this script is for Linux; on Windows run install.ps1 (macOS is not supported yet)" | none |
| CPU gate | install.sh:45 | `uname -m` must be `x86_64`, else "plasma installs on x64 only; this machine is ..." | install.ps1:116-117: asks `PROCESSOR_ARCHITEW6432` first, so an emulated shell still tells the real CPU |
| git | install.sh:46 | presence only (`command -v git`), it is not run | install.ps1:118: presence only too |
| Python | install.sh:47-50 | runs `python3` and wants `tarfile.data_filter`, 3.11 or newer. Its answer comes from running it, so a stub or an old Python stops here | install.ps1:61-70: runs `python`, then `py -3` |
| curl, tar | install.sh:51-52 | presence | not needed there |
| sha256sum | install.sh:53, 74 | the tool is required by name; no `shasum -a 256` branch | install.ps1:145: `Get-FileHash` |
| A mise already there | install.sh:61-68 | same logic; the note compares with the pin | install.ps1:134-135: kept, with no version note |
| Temp folder | install.sh:70-71 | `mktemp -d` with no template, `trap ... EXIT` | install.ps1:139-157 |
| Archive | install.sh:72-76 | the URL ends in `linux-x64.tar.gz`, written in place; checksum before `tar xzf` | install.ps1:142-147 |
| Binary | install.sh:77-81 | wants `mise/bin/mise` in the archive, copies to `mise.new`, `mv -f` | install.ps1:148-152 |
| Unsigned program | none | nothing about the system refusing the program | install.ps1:85-92, 133-138: Smart App Control asked first; mise left out, the install goes on |
| Clone | install.sh:85-93 | same | install.ps1:161-170 |
| Link | install.sh:96-106 | `ln -s`; `readlink` without options, compared as a string with `$HOME/.plasma/engine/bin/plasma` | install.ps1:174-199: files, not a link |
| PATH | install.sh:108-128 | `~/.profile` always, `~/.bashrc` when it exists; marker found with `grep -qs`. No zsh file. **When the run's own PATH already holds `~/.local/bin`, no file is written at all** (lines 111-112) | install.ps1:201-208: asks the *saved* user PATH, not the session's; the session is asked apart (211-212) |
| Proof | install.sh:131-133 | in `sh` only | install.ps1:215-223: in each shell an agent types in (Git Bash and PowerShell) |
| Stack | install.sh:136-148 | same; a second run ends with `plasma doctor` and stops on a FAIL (#462) | install.ps1:226-233: the second run does **not** run the doctor |
| Last lines | install.sh:150-159 | `changed`, `session_had`, next steps | install.ps1:235-246 |

The case-blind disk: `case ":$PATH:"` (install.sh:111) and the `readlink` test (98) compare as text, with case. In the engine,
paths are folded for darwin (plasma/sysutil.py:347-356; plasma/skills.py:182).

mise's folders, from its own documentation: config `~/.config/mise`, data `~/.local/share/mise`, state `~/.local/state/mise` are the
same on macOS as on Linux; only the cache differs, `~/Library/Caches/mise` (https://mise.jdx.dev/directories.html). So
`toolchain.mise_file()` (plasma/toolchain.py:164-167) and the `installs` path of the uninstall (plasma/uninstall.py:660) name the right folders.

## A2. The readers of the mise pin

Version `v2026.12.6` and a checksum are written in four places:

| Place | Lines | Archive |
|---|---|---|
| install.sh | 15-16, URL 72 | linux-x64.tar.gz |
| install.ps1 | 20-21, URL 142 | windows-x64.zip |
| checks.yml, job `suite` | 122-129 | linux-x64.tar.gz, checked with `sha256sum -c` |
| checks.yml, job `portable`, `if: runner.os == 'Windows'` | 157-169 | windows-x64.zip |

What a second and third checksum meets:

- **`pins()`** (tests/test_install_scripts.py:81-85): the regex names two archives, `(linux-x64\.tar\.gz|windows-x64\.zip)`, and needs the
  comment naming the archive on the line **directly above** `MISE_SHA256:`. A macOS block in checks.yml is not seen until the regex names it,
  and nothing fails: a silent gap.
- **`test_pins()`** (102-107): `len(shas) == 2` turns red once a third archive is seen; the loop at 106 has one key per script.
- **`script_pins()`** (88-99): `re.search`, so one checksum per script, from a line that starts `MISE_SHA256="`. A second one under another
  name is not read, and nothing fails.
- **`with_pin()`** (154-160): wants the checksum exactly once in the script and replaces that one. Called with `script_pins()["install.sh"][1]` (321).
- **The URL case** (315-316): wants `linux-x64.tar.gz` at the end.
- **The toy archive** (139-151): its fake mise prints `2026.12.6 linux-x64`.
- **Text that counts the readers or checksums**: install.sh:12-13, install.ps1:14-15 ("three readers"); test docstring :15 ("both SHA-256 values",
  "one pin, three readers"); message :104 ("both archives' SHA-256").
- **install.ps1**: its own value does not change.

Not readers of the pin: Dependabot tracks `github-actions` only, "The engine has no package manifest, so only the actions it pins are tracked"
(.github/dependabot.yml); plasma/update.py moves the entries of `config/toolchain.json`, and mise is not one; `githooks/ci-local`:13-14, 32
uses whatever `mise` is on PATH; README and the guide say "a pinned version" with no number (README.md:149, docs/agent-guide.md:240).
Searched: `git grep` for the version, both checksums and the variable names over the whole tree.

## A3. init, doctor and toolchain on darwin

**Seen on macOS** (job `Newcomer (macos-latest)` [run 51353014083]): `plasma init --yes`, project add, sync and doctor end with exit 0 and no FAIL.
- WARN: `claude` / `integrations`, "claude is not on PATH". It does not change the exit code.
- SKIP because of the system: `consent` ("Linux-only for now, not looked at on darwin"), `powershell deny`.
- SKIP because nothing is set up: `skills`, `memory`, **`toolchain`** ("no config/toolchain.json, so no third-party tool is pinned"),
  `profiles`, `plugins`, `plugin cli`, `orca leftovers`, and the codex and agy rows.
- PASS without looking, by design: `developer mode`, `long paths` (plasma/cli.py:1429-1430, 1452-1453).

**init does not write `config/toolchain.json`.** `init_write` writes plasma.json, the project file, mcp-registry.json, gateway.json, AGENT-SYSTEM.md,
.gitignore and secrets.json (plasma/cli.py:2577-2604); README.md:248-250 lists the same. Two texts say otherwise:
- examples/toolchain.json:2: "The template plasma init copies for a new user ... Copy it to config/toolchain.json and edit"
- .apex/durable/toolchain-design.md:89 and :126: "a newcomer's `plasma init` rebuilds the copies from the lock", "installs the versions the owner runs"

So on a fresh machine of any system `plasma toolchain --fix` has nothing to do until a person copies the example (plasma/toolchain.py:252-254).
The example has four tools (node 26.12.1, python 3.15.1, npm:pnpm 10.32.1, aqua:vercel-labs/agent-browser 0.43.0) and one library
(PyYAML 6.0.3); none has an `os` (examples/toolchain.json).

**Which `python3` toolchain.py asks.**
1. `python_exe()` is the bare word `python3` off Windows, "which mise puts first on PATH" (plasma/toolchain.py:226-229).
2. Nothing in the repository activates mise: a `git grep` for `mise activate` matches nothing; mise's shims are named only in the design
   document (.apex/durable/toolchain-design.md:62, 315). install.sh puts the `mise` program in `~/.local/bin` and stops there (install.sh:78-80).
3. So on a machine whose shell does not activate mise, Linux too, `python3` is the first one on PATH: the system's or the package manager's,
   the same one install.sh:47 accepted and `bin/plasma` starts with (`#!/usr/bin/env python3`, bin/plasma:1).
4. `--fix` then does two things: `mise install python@3.15.1`, inside which mise applies `~/.default-python-packages` to **mise's** python
   (toolchain-design.md:46-48); and `python3 -m pip install ... PyYAML==6.0.3` into the **PATH** python (plasma/toolchain.py:352-361).
5. The second call has no `--user`, `--break-system-packages` or virtualenv. The check that follows asks the PATH python (232-241), so if pip
   refuses, `pip:PyYAML` stays a FAIL that carries pip's last three lines (191-200, 385).
6. The tool rows PASS on what `mise ls --json` says, asked from HOME (208-223, 282-287): installed and resolved by mise. That is not whether
   `node` or `python3` on PATH is the pinned one.

**Hooks have the same dependency.** Off Windows plasma's hook rows are shell lines starting with a bare `python3 -P`
(plasma/lib.py:1483-1499, plasma/hooks.py:64-69), resolved on Claude Code's PATH. The row `hook programs` looks the word up on the PATH of
the process that runs the doctor (plasma/cli.py:1481-1517). plasma/mcp.py:221 says that SessionStart inherits Claude Code's launch PATH.

**Rows that would FAIL or say something false on darwin**
- `toolchain` with no `mise` on PATH: every mise tool is a FAIL, "mise is not on PATH -- install it" (plasma/toolchain.py:211-214, 280-281).
- `toolchain` counts an entry left out by its `os` as "off by their `when`" (402-404). True on every system.
- `plasma update`: the pip libraries are a SKIP off Linux, "the pinned libraries ship Linux wheels only, not looked at on darwin"
  (plasma/update.py:279-280). `--fix` has no such gate and installs them.
- `plasma switch` outside a launcher: the default terminal off Windows is `xdg-terminal-exec` (plasma/launch.py:575-583); when it is missing the
  command refuses and names the setting (589-591).

## A4. plasma uninstall

`uninstall` removes nothing install.sh wrote. It names what is left, with the command to run by hand: `_leftovers` (plasma/uninstall.py:639-678), run
for a whole uninstall only (633-635).

| Written by install.sh | Named? |
|---|---|
| the link `~/.local/bin/plasma` | yes, 644-646 |
| the PATH block in `~/.profile` | yes, 647-652, found by the text `plasma: ~/.local/bin on PATH` |
| the PATH block in `~/.bashrc` (install.sh:115) | **no**, on Linux too |
| `~/.local/bin/mise` | **no**, on Linux too |
| the engine's checkout | yes, 635 |
| mise's `plasma.toml`, `~/.default-python-packages` (from `toolchain --fix`) | yes, 655-658; `~/.config` written in place, so `XDG_CONFIG_HOME` and `MISE_CONFIG_DIR` are not followed, as `mise_file()` does |
| mise's `installs` | only the `http-*` folders, 660, 666-670 |

A new zsh file meets: the single `profile` path at 647, the same marker, and the docstring at 640-641 ("its PATH block").

Tests: tests/test_uninstall.py has no case for `.profile`, `.bashrc`, the link or mise (searched those words). `_leftovers` is tested in
**tests/test_low_fixes.py:68-86** (#471), which calls the function in a toy HOME and looks only at the `http-*` line. Both files run on macOS and
pass there [run 51306563476].

The guard: `.bashrc`, `.bash_profile`, `.profile` and `.zshrc` are protected from an agent's file tools (hooks/guard_tool_use.py:252, pinned at
hooks/test_guard_tool_use.py:1080-1081). `.zprofile` and `.zshenv` are named nowhere in the engine (searched). `hooks/**` is critical.

## A5. Tests on darwin

**tests/test_install_scripts.py** exits 0 on macOS with 6 checks and two NOT RUN lines [run 51353014083]:
- `test_sh`: 289-291, "install.sh: Linux only (macOS has no sha256sum and is not supported yet, DTC-208)"
- `test_sh_kept_mise`: 375, returns with no line
- `test_ps`: 500-502, Windows only
- Its docstring (22) says "the exit code is 77 only when nothing at all ran"; the code ends in 0 or 1 only (641-651).

What its toy world takes for granted, for when the cases run on macOS:
- `SH_TOOLS` (167-168) has `sha256sum`, not `shasum`; a tool that is missing is left out in silence (213).
- The fake `uname` prints `Linux` for all but `-m` (178-180) and is used only on Windows or when `arch` is not `x86_64` (212). On a Mac the default
  world gets the real `uname`: Darwin, arm64.
- The `aarch64` case wants "x64" in the line (305-307).
- The PATH check reads `.bashrc` and `.profile` (326-338). `SH` runs the script; no case opens a zsh.
- Off Windows each tool is a link in a toy folder, which alone is the PATH (tests/fakebin.py:20-27).

**The macOS `expect` list** (.github/workflows/full-suites.yml:39), 16 files, and what each printed [run 51306563476]:

| File | Reason | Needs what |
|---|---|---|
| hooks/test_consent_guard, tests/test_consent_adapter | the consent window is Linux-only | stays |
| repo-kit/test_design_tokens, test_kit, test_skeleton | the design plugin, PyYAML, uv and pnpm are missing | the runner |
| tests/test_discover, test_shim | "fish (exit 77)": only fish is missing, the bash and zsh cases ran | the runner |
| tests/test_doctor_profiles | "the doctor's profiles row is a SKIP elsewhere" (:64-65); the row has run everywhere since 1cf914ef (cli.LINUX_ONLY is consent alone, plasma/cli.py:2243) | the test's gate |
| tests/test_launch, test_run | "not ported to macOS: its fakes and its parent-death cases" (:29-31, :56-58) | out of this phase |
| tests/test_plugin_pin_mise | mise is not on PATH (:26-28) | mise on the runner |
| tests/test_skillpins | "Linux-only until phase 11" (:27-29) | the test's gate |
| tests/test_sync_fixture | no `unshare` | stays |
| tests/test_toolchain | "toolchain and update stay Linux-only: the suite drives a fake mise and a fake python3 as shell scripts" (:127-128); the two Windows cases before it do run | the test's gate |
| tests/test_toy_home_env | imports test_toolchain (:36), so it ends with that line | follows test_toolchain |
| tests/test_prune_worktrees | listed, but it **ran and passed** (77.7 s) | nothing |

- tests/test_update.py also drives a fake mise as scripts, and runs and passes on macOS (skipped on Windows only, :57-58).
- `test_install_scripts.py` is **not** in the list, since it never exits 77. Its cases running on macOS changes nothing there.
- The rules of the list (plasma/testgroup.py:345-347): listed and 77 is a SKIP; an unlisted 77 makes the run exit 77; a listed file that passes is a
  plain PASS, so a stale entry is not reported; a listed file that fails still fails.
- No test runs the real `toolchain --fix` on any system: tests/test_toolchain.py uses fakes, and the newcomer job has no toolchain.json.

## A6. CI

- **checks.yml** says where a job goes: "Add jobs here, not in ci.yml: every job in this file is already inside 'All checks'" (6-7; AGENTS.md:134-135).
- **`All checks`** counts `project` as one result (ci.yml:163-190): red on failure, cancelled or skipped among its three `needs`. A job skipped
  *inside* checks.yml counts as passed (checks.yml:21-23). A red macOS job there therefore blocks every PR.
- **macOS today**: `portable` (142-203) and `newcomer` (211-243), on every PR, documentation included: neither has `needs: changes`. They took 44 s
  and 9 s [run 51353014083]. `portable` already runs test_install_scripts.py on macOS (199) and installs mise on Windows only (157-158).
- **select_suites.py** decides only `suite`; it names no job and no system (26-31). A new job touches it only if it should wait for `changes`.
  It skips the suite for README.md, AGENTS.md and docs/assets alone, "files no test reads for their content" (21-23); tests/test_instruction_doctor.py:164
  reads README.md and AGENTS.md.
- **Comments a macOS installer makes incomplete**: checks.yml:132-138, 205-210; full-suites.yml:28-34.
- **The other files**: the ubuntu jobs start with harden-runner, the macOS and Windows ones do not (checks.yml:151, 220). Actions are pinned by hash;
  actionlint and zizmor read the workflow on every PR (ci.yml:140-161).
- **Cost, as written**: "macOS 10x on a private repository" (full-suites.yml:5). This repository is public (AGENTS.md, ADR 0001).

---

# B. Texts and rules

## B1. Texts about macOS

**False once the installer and the toolchain support macOS**

| Where | Text |
|---|---|
| README.md:163 | "macOS: the installer does not support it yet." |
| README.md:499 | "Linux, or Windows 11 with Developer Mode on (the installer does not support macOS yet)." |
| install.sh:2 | "plasma on Linux, for the agent a person already has" |
| install.sh:44 | "this script is for Linux; on Windows run install.ps1 (macOS is not supported yet)" |
| install.sh:45 | "plasma installs on x64 only" (for arm64 Macs) |
| docs/agent-guide.md:240 | "runs `install.sh` (Linux) or `install.ps1` (Windows)"; "in Git Bash and PowerShell" |
| tests/test_install_scripts.py:290 | "Linux only (macOS has no sha256sum and is not supported yet, DTC-208)" |
| tests/test_install_scripts.py:7-10, 15 | "the package manager's command on Linux"; "an architecture other than x64 stops"; "both SHA-256 values" |
| tests/test_toolchain.py:128 | "toolchain and update stay Linux-only" |
| tests/test_skillpins.py:28 | "the toolchain (mise, plasma update) is Linux-only until phase 11" |
| checks.yml:138 | "install.ps1 on Windows (and install.sh's Linux path through Git Bash)" |
| full-suites.yml:31 | "toolchain and update (skillpins, toy_home_env)" among what cannot run |

**Already false today, near this area**: tests/test_update.py:58 ("doctor SKIPs them off Linux"); tests/test_doctor_profiles.py:65;
tests/test_lib_portable.py:6 ("profiles stay Linux-only until phase 11").

**Stay true**: consent, in docs/agent-guide.md:342-344, plasma/lib.py:41-44, plasma/cli.py:899, 1045, 2243-2250, scripts/dev/newcomer.py:23; Claude Code's
sandbox, in README.md:433-434, AGENTS.md:81, docs/agent-guide.md:99; `os` accepts `macos`, in docs/agent-guide.md:246 and examples/toolchain.json:2;
docs/agent-guide.md:421 (`developer mode` always a PASS).

**In doubt**: README.md:204, "What stays Linux-only for now: the consent window, skill-bench, the shell completion and the prune timer". The runs show zsh and bash
completion and the prune script working on macOS (B2).

**No mention**: CONTRIBUTING.md and docs/harness-support.md say nothing about a system. There is no SECURITY.md in the tree.

**Sentences pinned by tests** (tests/test_instruction_doctor.py)
- :167-173: before "### Your first skill", the Quickstart names install.sh and install.ps1, each followed by `plasma plugin add`, and holds neither
  "git clone" nor "plasma.cmd". `find` reads the first mention of each only.
- :175-180: the README has **exactly one** sentence with the word "Linux-only"; it names the consent window, skill-bench, completion and the prune timer,
  and holds neither "profiles" nor "toolchain". A macOS section that uses the word again turns this red.
- :193: the README does not hold "Windows and macOS the deny rules". :191 and tests/test_agent_guide.py:134-135 pin the sandbox sentence.
- tests/test_doctor_platform.py:82-88 pins `cli.LINUX_ONLY` to consent and to newcomer.py's list.

## B2. What the README and the guide promise, and macOS

| Promise | Runs on macOS? | Tested there? [run 51306563476] |
|---|---|---|
| Profiles, `plasma start @NAME`, `run` (README.md:275-303; "run there too" on Windows, :203) | No gate in the code. `die_with_parent` does nothing there (plasma/sysutil.py:152-162, 184-186), so a child can outlive its launcher | test_launch and test_run: no. test_profiles, test_switch: pass. test_shim runs a real `plasma start` end to end in bash and zsh (:246-267) |
| Shell function, `plasma shim` | fish, zsh, bash (plasma/shim.py:19); help: `plasma shim --shell zsh >> ~/.zshrc` (plasma/cli.py:2896) | bash and zsh yes, fish no |
| Completion | fish, zsh, bash (plasma/completion.py:18, 219); help line at plasma/cli.py:2972 | bash and zsh yes, fish no |
| `plasma prune` | Yes, asks Orca instead of /proc (scripts/maintenance/prune_worktrees.py:17-21, 224-227) | test_prune_worktrees and test_plasma_prune pass |
| Prune on a schedule (README.md:490-495) | "nothing is installed for you": a systemd timer for Linux, `schtasks` for Windows. **Nothing for macOS** | nothing to test |
| Uninstall (README.md:505-518) | No gate. Only the Windows lock differs (plasma/uninstall.py:603) | test_uninstall passes; what install.sh wrote is not covered (A4) |
| Update (README.md:223-235) | Yes; pip libraries are a SKIP off Linux | test_update passes |

## B3. Decisions and durable documents

- **ADR 0005**, "fwx runs on Linux only": the only one that speaks against another system. It is about apex, not plasma: "portability is a later phase if a
  second user appears". README.md:171-172 already tells Windows users that `apex wave run` needs Orca, so the README treats it as usable there.
- **.apex/durable/portable-design.md:653**: "macOS support ... no observed need"; :345 "Requirements: Linux, Python 3.10 or newer". Older than D111 of phase 06
  ("macOS support is wanted", 06-identity/context.md:128, not committed yet).
- **.apex/durable/identity.md:21**: "Not tied to one operating system."
- **.apex/durable/toolchain-design.md**: mise installs, plasma declares; two generated files; mise and uv "become required rows of `plasma init`'s preflight" (113-114),
  which `init_preflight` does not have (plasma/cli.py:2524-2544).
- **Phase 11, deferred platform** (.apex/milestones/v2/phases/11-deferred-platform/context.md, not started) holds profiles, the prune timer (launchd), skill-bench,
  toolchain and update (Linux-only wheels) and completion for Windows and macOS.
- **ADR 0011**: a PR that touches `hooks/` is merged by the owner. **ADR 0016, 0025**: critical is the owner's merge.
- **ADR 0018**: docs/ holds only what code reads or cites. **ADR 0006**: the gate of a part runs on GitHub CI.
- **AGENTS.md, rules 1 to 5**: only the installed checkout writes; a change that should not alter output leaves the dry-run identical (job `dryrun_cmp`);
  a test is seen failing first; looking at zero is a failure; nothing personal. A new doctor row needs its section in the guide.

No ADR about the installer, the mise pin or the CPU was found (searched `macos|darwin|mac|install.sh|homebrew|linux` in .apex/adr and .apex/durable).

## B4. History and issues

- install.sh: 7 commits, all from 2026-12-19 on. 908fe8d0 made it, with the macOS stop in it from the first day; 38a2d903 (a rerun ends with the doctor's
  verdict, #462); 55b93cc4 and 189ef251 (a kept mise of another version is said, #472).
- 041b9837 and 36f02b92 (2026-12-19): macOS put as NOT RUN in the installer's test, and the test added to `portable`.
- plasma/toolchain.py: 889ccf69 made the row NOT RUN on Windows, and aa050b85, the same day, made it run there and added `os`. 9928157d: pip asks
  `sys.executable` on Windows. af188c07: plugins stopped needing mise. 40db8ee5 and e1f00372: a pin another mise config overrides is a WARN and is not downloaded (#486).
- The macOS jobs: a15b9924 (portable), 27c1bc4a (newcomer: "there is no Mac here"), 1696bc06 (the full suites left `All checks` for a nightly: 13 minutes on
  macOS, and "a macOS-only failure turned the base red", full-suites.yml:4-5), e3fbaad0 (a red night opens an issue).
- Lessons from macOS failures: `ps` missing on a toy PATH (2bdd857f); `getfqdn` 35 s on the runner (994c95c0); `/var` is a link to `/private/var` (0728734c);
  a file name that is not UTF-8 is refused (tests/test_lib.py:878-879); `nice` is capped (303ef466).
- No revert of install.sh, toolchain.py or a macOS job (searched `^revert`).

Open issues: **#543** (the installer) and **#527** (the toolchain step) are this phase. Beside it: #526 (consent window for Windows and macOS), #528 (that window
as a plugin), #450 (live install test on Windows: it lists what CI cannot show, the counterpart of "only a real Mac"), #511 (two installs of claude, native and mise,
on one PATH). No open pull request. #543's last point, the web page's macOS tab, is out by the phase's context.

## B5. Severity (.github/tags.json)

| File | Severity | Tag |
|---|---|---|
| .github/workflows/checks.yml, full-suites.yml, .github/scripts/* | **critical** | area:gate (22-23) |
| scripts/dev/newcomer.py, plasma/testgroup.py | **critical** | area:gate |
| hooks/guard_tool_use.py (only if `.zprofile` or `.zshenv` is added) | **critical** | area:hooks (18) |
| plasma/uninstall.py, plasma/cli.py, examples/toolchain.json, tests/sandbox.py | high | area:core (11-14) |
| AGENTS.md | medium | area:agent-config (8-9) |
| install.sh, install.ps1, plasma/toolchain.py, plasma/update.py, tests/*.py | medium | no tag: `unmatched` (4) |
| README.md, docs/agent-guide.md, .apex/**/*.md | low | area:docs (6) |

A PR takes the highest of its paths, so one that changes a workflow is critical and the owner merges it. install.sh downloads and installs a program, and no tag names it.

---

# Files read

Whole: install.sh, install.ps1, plasma/toolchain.py, checks.yml, full-suites.yml, ci.yml, select_suites.py, tags.json, dependabot.yml, tests/fakebin.py, scripts/dev/newcomer.py,
examples/toolchain.json, CONTRIBUTING.md, docs/harness-support.md, ADR 0002, 0004-0006, 0011, 0014, 0016, 0018, 0025 (0006 and 0025 cut at line width), identity.md, issues #543 and #527.
In part: README.md (95-541), docs/agent-guide.md, AGENTS.md, plasma/{uninstall,cli,lib,sysutil,hooks,launch,update,testgroup}.py,
tests/test_{install_scripts,toolchain,skillpins,toy_home_env,plugin_pin_mise,launch,run,shim,discover,doctor_profiles,low_fixes,uninstall,instruction_doctor,tags_catalogue}.py,
hooks/guard_tool_use.py, .apex/durable/{toolchain-design,portable-design,config-architecture,verifying-a-change}.md, phase 11's context, issues #450, #511, #526, #528, #539.
By search only: the rest of the tree.

# Limits

- In: a shell, git, a Python 3.11.4 or newer, curl, tar, a checksum tool, GitHub.
- Out: `~/.local/bin/{mise,plasma}`, `~/.plasma/engine`, `~/stack`, one or two shell files. From there `plasma init` (cli.py) and `plasma toolchain` (toolchain.py) take over.

# Unproven

Nothing was run on a Mac. The macOS facts come from the two logs; these were not checked:

- Whether macOS 26, or an older one, has a `sha256sum`. The repository (test:290) and #543 say a Mac has none; not looked up.
- What `/usr/bin/git` and `/usr/bin/python3` do on a Mac without the command line tools. install.sh:46 only asks whether `git` is there, so a stub would pass.
- Whether pip in the PATH `python3` refuses with "externally managed" on Homebrew, or on a current Debian or Ubuntu (A3, point 5). The code has no answer for it; the refusal was not provoked.
  The runner's `python3` comes from setup-python, so a green job may not show it.
- Whether the macOS runner's PATH already holds `~/.local/bin`. If it does, install.sh writes no shell file (111-112) and a job proves nothing about zsh. The log does not print PATH.
- `uname -m` in a terminal under Rosetta; which zsh files a login, an interactive and an agent's shell read; whether the mise program for macOS is signed and starts.
- That the example's four tools install on macOS arm64, `aqua:vercel-labs/agent-browser` above all.
- The names and checksums of mise's macOS archives: not looked up here.
- `Portable` and `Newcomer` on an Intel image: no run exists.
- Could not look at the commit messages of every macOS fix: only the ten that decide something were opened, the rest by title.
- tests/test_uninstall.py was searched, not read to the end.
