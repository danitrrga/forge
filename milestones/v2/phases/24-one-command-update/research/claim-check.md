# Research: the claim check

Engine read at `origin/master` 0a361bbc, apex at its `origin/master` ebfeae9 (marked `apex:`). `path:line` is that commit. The two reports beside this
one read the engine at 74558560; between the two commits `plasma/plugins.py`, `skills.py`, `sysutil.py`, `uninstall.py`, `adapters/claude.py` and six test files changed,
`update.py`, `lib.py`, `cli.py`, `hooks/` and `bin/` did not. "Trial" = the claim rests on `update-trials.md` and was not run again.

## 1. Claims of context.md

### False, contradicted, or true only in part

| Claim | Mark | What the source says |
|---|---|---|
| "asked through `busy`, a command run once per project that lists the plugin, as `catalogue` is" | false as to `catalogue` | `catalogue` runs for the first such plugin of a project only (`have[0]`, `plasma/plugins.py:797`), and skips a project with no folder here (`:791`) or with no `plugins_keep` (`:794`). `_asks` does not skip frozen projects (`:630-639`). Limit 30 s (`:736`) |
| "a command guard that does not load lets everything pass" | true in part | A syntax error, or an error in lines 25-32 (the imports), exits 1, and Claude Code goes on (hooks page: "The action proceeds unless ... `onFailure`"). From line 46 on, `sys.excepthook` turns any error into exit 2, refused (`hooks/guard_tool_use.py:35-46`). Compiling finds the syntax errors only. The project's guard entry has no `onFailure` (`plasma/skills.py:155-156`); the consent row has `block` (`plasma/hooks.py:124`) |
| "checks nothing at the end and has no way back" | contradicted in part | The four-command recipe ends in `plasma doctor` (`README.md:226-229`). A plugin whose install fails gets its old pin back (`plasma/plugins.py:1361-1366`). `plasma update` alone runs no doctor and puts no tool, engine or stack back (`plasma/update.py:528-534`) |
| "does not work at all for a person who runs Plasma from the folder they build it in" | true for the engine only | The engine is "left alone" with exit 0 (`plasma/update.py:407-412`); tools, plugins and stack still move (`:467-468`, `:433-445`) |
| "`NAME`, with or without `--apply`, and `--check` keep their meaning" | true as a plan, with a gap | Not said: what `--all` without `--apply` means. Today it is the dry-run of everything (`plasma/update.py:510-513`, `:387-389`). `--dry-run` is not an option today (`plasma/cli.py:2906-2914`) |
| "`--dry-run` shows what would move and writes nothing" | not so today | For the engine and stack today's dry-run asks no remote: it only says `--apply` would pull (`plasma/update.py:387-389`) |
| "their hooks run from files that are always whole" | true per file | The guards import no engine module (`hooks/guard_tool_use.py:25-32`, `worktree_guard.py:119-127`, `consent_guard.py:15-29`; the guard loads `consent_guard.py` beside it, `:1196`). The SessionStart hook loads the whole CLI from many files (`bin/plasma:17-27`), so a session that starts during the swap can load old and new files together; a failed import is caught there (`:22-26`) |
| "`init` from the clean clone" | true once | With the stack there, `init` only sets `core.hooksPath` and exits 0; when that is already right it prints "already initialised" and exits 1 (`plasma/cli.py:2650-2656`). A second run of the script meets that exit 1 |

### Unproven

| Claim | Why |
|---|---|
| Way A gives back what was there | no trial. Section 3 lists what does not come back |
| Logins of MCP servers survive way A | see section 3, last row |
| Everything about Linux (swap, going back, guard while files move) | the trials ran on Windows |
| "Claude Code reads changed settings by itself" | the vendor's page says it for `permissions` and `hooks`, and names `model`, `effortLevel` and `modelSettings` as read once at session start (https://code.claude.com/docs/en/settings, "When edits take effect"). Not tried |
| "2 FAILs today", "7.5 s for 85 runs", "0 of 3,750", "5 of 1,492" | trial |

### True

| Claim | Source |
|---|---|
| Four commands today | `README.md:226-229`, `docs/agent-guide.md:259` |
| `doctor` exits 1 with an old problem | `plasma/lib.py:1865-1873` |
| `sync` and `skills` take `lib.lock` | `plasma/cli.py:2095`; `uninstall` too (`plasma/uninstall.py:573`) |
| Loading every module first is not enough: the generators are read from disk at each run | `plasma/cli.py:2052`, `:2066` |
| Today's update calls `cmd_skills` in its own process | `plasma/update.py:369-371` |
| Today's engine refuses a plugin with an unknown key; a key that starts with `_` passes | `plasma/plugins.py:164-166` |
| Plasma names no plugin | ADR 0023 |
| A tool that does not install leaves the new pins today, so going back to the pin is new work | `plasma/update.py:516-534`. All missing tools go in one `mise install` (`plasma/toolchain.py:357-358`) |
| `bin/plasma.cmd`: run lines end at bytes 1077 and 1268 of the CRLF file | computed from the blob: 1,418 bytes with LF, 1,441 as checked out (`.gitattributes`: `*.cmd eol=crlf`). A size test must count the CRLF form |
| The launcher written by the installer starts the engine's file without `call` | `install.ps1:175` |
| Ways B and C leave two guard entries | an entry is Plasma's only by the path of this checkout (`plasma/skills.py:168-188`) |
| `<ROOT>` follows the engine, so the two entries need `~/...` | `plasma/lib.py:217-253`, `plasma/cli.py:2585`. `~/...` passes the `portable config` row (`plasma/cli.py:1763-1796`) |
| `plugin add OWNER/REPO` replaces a link into the working folder | `plasma/plugins.py:1389-1441`. It writes the pin into the stack |
| Open run = state `active`, alive or not | `apex:lib/apex/execute/run.py:42`, `:67`, `:174`; written at `:1674` |
| `--resume` needs state `active`; `wave remove` ends a dead one as `failed` | `apex:lib/apex/commands/wave.py:210`, `apex:lib/apex/execute/cleanup.py:281-317` |
| `wave list` outside a repository | exits 2 today (`apex:lib/apex/commands/wave.py:346-351`), so "prints nothing, exits 0" is new work |

Two more facts on the busy question:
- A broken `.claude/apex.json` also makes `wave list` exit 2, and a test pins it (`apex:tests/test_wave_liveness.py:267-284`). Under "cannot answer counts as busy" that project blocks every update.
- A `state.json` that cannot be read is dropped without a word (`apex:lib/apex/execute/run.py:196-201`, `:246-252`): not listed as open.

## 2. Who and what the change touches

**Callers**
- `update.cmd`: `plasma/cli.py:2914`; `update.plugin_cmd`: `plasma/plugins.py:1379-1381` (`plasma plugin update`).
- `plugins.move_pin`: `plasma/update.py:444` only. `plugins._run`: also `plasma/update.py:382`. `plugins.pins`, `NAME`: `plasma/update.py:427-430`.
- `plugins.load` and `KEYS`: every reader of a manifest, `_asks` (`plasma/plugins.py:636`), `_catalogue` (`:730`). The keys are written out in `docs/agent-guide.md:19-20`.
- `bin/plasma.cmd`: the launcher of `install.ps1:175`; named as the model in `githooks/pre-commit:11`, `commit-msg:8`, `pre-push:13`, `bin/plasma:14`.

**Tests that pin them**

| Test | Pins |
|---|---|
| `tests/test_update.py:408-466` | plain `plasma update` is a dry-run that writes nothing; `--apply` without a scope is refused |
| `tests/test_update.py:497-507` | a failed step keeps the new pins and says where it stopped |
| `tests/test_update.py:755-919` | plugins, engine and stack: the words `pulled 1 commit(s)`, `up to date`, `left alone`, `not tracked`, `cannot be fast-forwarded`; no ` pull` in a dry-run; `may_write` refusing; an inherited `GIT_DIR` |
| `tests/test_plugins.py:859`, `:874` | `move_pin` with an `--edit` link and with an old mise install |
| `tests/test_launchers.py:154-237` | arguments, exit code 3, nothing else run, no Python, fall-through to `py` |
| `tests/test_syspath_shadow.py:130-138` | exactly two run lines that start with `python ` / `py -3 ` and hold ` -P ` |
| `tests/test_gitattributes.py` | `.cmd` checks out as CRLF |
| `tests/test_agent_guide.py` | a guide section for each command and doctor row; none pins the wording of `plasma update` |
| `tests/test_install_scripts.py`, `tests/test_instruction_doctor.py:173` | the launchers; the Quickstart names no `plasma.cmd` |

No test that pins the README's update section was found (searched `plasma update` in `tests/`).

**Texts that describe the update**: `README.md:223-240`, `:460-461`; `docs/agent-guide.md:13`, `:187-190`, `:259`; `plasma/cli.py:22-24`, `:2836`, `:2906-2913`; the docstring of `plasma/update.py:1-26` and the lines it prints (`:512`, `:532`);
`plasma/plugins.py:1329-1331`, `:1376`; `plasma/toolchain.py:32`; `scripts/sync/relink_skills.py:17`; `install.sh:84-86`; `install.ps1:160-162`; `examples/toolchain.json:2`. `AGENTS.md` and `CONTRIBUTING.md` do not name the command.

**Severity** (`.github/tags.json`)

| Files | Floor |
|---|---|
| `plasma/lib.py`, `hooks/**`, `plasma/hooks.py`, `bin/plasma`, `.github/**` (a new test in `checks.yml` included) | critical, the owner merges |
| `plasma/cli.py`, `plugins.py`, `uninstall.py`, `skills.py`, `scripts/maintenance/**`, `examples/**`, `tests/sandbox.py` | high |
| `plasma/update.py`, `bin/plasma.cmd`, `install.sh`, `install.ps1`, other tests (no tag names them) | medium |
| `README.md`, `docs/agent-guide.md` | low; `AGENTS.md` medium |
| apex: `plasma-plugin.json` | critical |
| apex: `lib/apex/execute/run.py` | high; `lib/apex/commands/wave.py`, `lib/apex/routes.py` medium |

The gate also raises a PR that edits a file its checks name (`apex:lib/apex/core/trusted.py`); what that adds here was not worked out.

**Where the tests would run**

| System | Every pull request | Else |
|---|---|---|
| Linux | `suite` of `checks.yml:89-130`: every `test_*.py` | |
| Windows | `portable`, a fixed list (`checks.yml:170-203`): `test_launchers.py` and `test_install_scripts.py` are in it; `test_update.py`, `test_plugins.py`, `test_uninstall.py` are not | nightly `full-suites.yml`; there `test_update.py` is declared not to run |
| macOS | the same `portable` list | nightly, `test_update.py` runs |

`tests/test_update.py:57-58` stops itself on Windows. So a proof on Windows in the pull request's checks needs a file that runs there and a line in `checks.yml`, which is critical. Apex's own Windows and macOS job is a fixed list too,
without the `test_wave_*` files (`apex:.github/workflows/checks.yml`, job `portable`).

**ADRs that bind it**: 0001 (public documents, scrubbed), 0011 (hook changes: the owner merges), 0012 (no new hook where a script does), 0014 (Plasma owns the agent setup, not a project's code), 0016 (pull requests; only the installed checkout writes),
0018 (`docs/` holds what code reads or cites), 0023 (Plasma names no plugin), 0025 (merge by severity).

**Open work on the same files**

| Branch | State | Shared files |
|---|---|---|
| `apex/v2-23-plasma-on-a-mac` | PR 552, draft; one Linux shard and `All checks` red when read | `plasma/update.py` (docstring of `with_python`), `cli.py` (`cmd_init` runs `toolchain --fix` first; the return for an existing stack is unchanged), `toolchain.py`, `uninstall.py`, `install.sh`, `install.ps1`, `checks.yml`, `tests/test_update.py`, `tests/test_install_scripts.py`. Merges into `origin/master` with no conflict |
| `fix/uninstall-scope` | PR 547; the local branch is 2 commits ahead of the pushed one | `plasma/uninstall.py`, `docs/agent-guide.md`, `tests/test_uninstall.py`. The local branch conflicts with `origin/master` in `plasma/uninstall.py` |
| `fix/project-links` | merged (PR 551), no difference left | |
| `probe/unit-t2`, `probe/installer-run` | no pull request | `plasma/update.py`; the second also `cli.py`, `uninstall.py`, the installers |

In apex, PR 44 changes `lib/apex/execute/run.py` and `docs/agent-guide.md`.

## 3. What `uninstall --apply` takes that `skills`, `sync` and `init` do not write again

| Item | Taken by | After NEW has applied |
|---|---|---|
| Everything in `~/.plasma/state`, whoever put it there | `plasma/uninstall.py:619-632`: on Windows each child, elsewhere the tree. No line names the files. A state folder that is a link loses the link only (`:171-173`) | only `owned.json` and `sync.lock` come back. The machine looked at holds one Markdown file there that no engine code writes |
| in it: `config-restore-*` and `new-restore-*` (copies of files from before a change) | the same | gone (`plasma/configure.py:718`, `plasma/new.py:120`) |
| in it: `consent.log` | the same | gone; a new one starts (`hooks/consent_guard.py:1238-1239`) |
| in it: `profile-sessions/`, `profile-switch/` | the same | gone: the profile of an open session is no longer known (`plasma/profiles.py:568-615`) |
| in it: `profile-settings/` | the same | written at the next `plasma start @NAME` (`plasma/launch.py:346`) |
| `.bak` files Plasma made and nobody changed (the copy from before Plasma) | claims, `plasma/uninstall.py:285-294` | the content is gone; the next write makes a `.bak` of the file as it is then (`plasma/lib.py:1152-1162`). Kept: the `~/.claude.json.bak` with user-scope servers (`uninstall.py:490-496`) |
| **Frozen projects**: guard entries, `AGENT-SYSTEM.md` copy, pointer block, claimed values | a whole run covers every project file (`plasma/uninstall.py:231-232`, `:402-405`) | not written: `sync` leaves a frozen project alone (`plasma/sync.py:277-283`, `scripts/sync/sync_system_doc.py:431-433`) |
| Repo-owned projects (`writes_tracked_files: false`): a pointer block in `AGENTS.md` | `plasma/uninstall.py:469-486` | not written (`sync_system_doc.py:435-446`). The change shows in that project's git |
| The same block in a `CLAUDE.md`, any project | the same lines | written to `AGENTS.md` only (`sync_system_doc.py:473`) |
| The place of the pointer block in other projects' `AGENTS.md` | taken out where it is | added at the end (`sync_system_doc.py:326-329`): a block that was elsewhere moves |
| Claimed servers in `~/.claude.json` of a project whose folder is not here | claims | not written (`plasma/sync.py:289-293`) |
| `~/.cache/plasma` | `plasma/uninstall.py:406-409` | fonts of the README images (`docs/assets/src/build.py:27`), fetched again by that script |
| The record of values a person edited | the value stays and is named, its claim goes with the record (`:349-354`) | user-scope keys are set to Plasma's value again (`plasma/hooks.py:695-710`) |

Written again: user hooks and deny rules, user settings keys, guard entries of live projects, `.codex` and Antigravity files of integrations that are on, skill links, ignore lines and blocks, `AGENT-SYSTEM.md` copies, server entries.
Not touched: `credentials/` (the kept user-scope servers included), `data/`, `logs/`, `plugins/`, the stack, plugin commands and launchers in `~/.local/bin`, Claude Code's plugin registry, timers.

**Logins of MCP servers.** `uninstall` deletes the server entries under `projects.<path>.mcpServers` by editing the file, and `sync` writes them back. No engine code opens Claude Code's store of logins (searched `oauth`, `.credentials`: only a Read deny rule, `plasma/hooks.py:367`),
and `uninstall` does not run `claude mcp remove`. That matters because the vendor's page says of that command: "Claude Code also deletes the OAuth tokens and client registration it stored for that server" (https://code.claude.com/docs/en/mcp).
What an open session does with a login when the entry only disappears from the file: not found in the part of the page that was read.

A failure before the end keeps the SessionStart row and the state folder (`plasma/uninstall.py:613-615`), and `~/.claude.json` changed by an open session during the run is such a failure (`:196-199`).

## 4. Whether the write guards stop the update

- `lib.may_write` (`plasma/lib.py:1622-1712`) lets the installed checkout write. It has no rule about the folder written. It refuses a linked worktree, another copy, and on Windows a virtualenv's Python (`:1707-1711`).
- `lib.check_store_write` (`:1055-1091`) covers `~/.plasma` and `~/stack` (`:989`) and returns without a word for the installed checkout (`:1087`). It runs only inside `lib`'s writers and those that call it: a bare `os.replace` is not checked.
- Both read `~/.claude/settings.json` each time it changed (`:1037-1052`). **If the new version leaves that file unreadable or naming two checkouts, both refuse** (`:1084-1086`, `:1635-1637`), and that covers `_write_pins`, `_link` and `move_pin`
  (`plasma/plugins.py:1031`, `:1050`) and the old version's own `skills` and `sync`: the steps of going back.
- `lib.write_text` writes text only, through a link, and waits up to 5 s for a held file on Windows (`plasma/lib.py:946-957`, `:1123`).
- The `Edit` deny rules cover the built-in file tools only (`plasma/sync.py:55-57`).

**K4 when an agent types `plasma update`.** It passes. K4 looks at redirects, at write verbs, at an interpreter with `-c` or `-e`, and at `git rm|mv|restore|checkout` (`hooks/guard_tool_use.py:840-874`); `plasma` is none of these, and what the program writes is not seen.
The suite pins the same for `python3 <engine>/bin/plasma sync --apply` (Plasma's session, `hooks/test_guard_tool_use.py:1514-1516`) and `... doctor` (another project, `:1484-1490`). `plasma update > <file in ~/.plasma>` is refused (`:842-844`).
An agent of any project can therefore run it, as it can today.

## 5. The children under a Claude Code session's variables

| Child | `CLAUDE_PROJECT_DIR` | Inherited `GIT_DIR` and the like |
|---|---|---|
| `skills --apply` | no effect: `--all` is always passed (`plasma/cli.py:2142-2143`, `plasma/lib.py:1784-1786`) | no refusal: `may_write` walks folders and starts no git (`plasma/lib.py:1244-1253`) |
| `sync --apply --all` | no effect, the same line. Without `--all` or a NAME it exits 2 (`plasma/cli.py:2121-2125`) | `lib`'s git calls drop the nine variables that choose a repository (`plasma/lib.py:1326-1335`) |
| `doctor` | not used for scope. The command guard row sets its own (`plasma/cli.py:637`), the consent row removes it (`:1019`) | three rows start git with everything inherited: `pr guard` (`plasma/guard.py:112`), `long paths` (`plasma/cli.py:1456`, `:1464`), `orca leftovers` (`scripts/maintenance/prune_worktrees.py:99`). With `GIT_DIR` set they answer for that repository |

- `git_env` leaves `GIT_CONFIG_*` and `GIT_SSH_COMMAND` as they are.
- In the Bash tool of the session that wrote this report `CLAUDE_PROJECT_DIR` was not set and the only `GIT_` variable was `GIT_EDITOR`. A hook has the first; a git hook has the second kind.

## Files read

Engine: `plasma/update.py` whole; in part `plugins.py`, `uninstall.py`, `lib.py`, `cli.py`, `hooks.py`, `skills.py`, `sync.py`, `mcp.py`, `owned.py`, `toolchain.py`, `lockfile.py`, `marketplace.py`, `guard.py`, `publish.py`, `profiles.py`, `ignoreblock.py`, `usage.py`, `adapters/agy.py`, `codex.py`, `claude.py`;
`bin/plasma`, `bin/plasma.cmd`; `hooks/guard_tool_use.py` and its test in part; `scripts/sync/sync_system_doc.py`, `scripts/maintenance/prune_worktrees.py`, `scripts/dev/posix_calls.py` in part; `install.sh`, `install.ps1` in part; `README.md`, `docs/agent-guide.md` in part;
`.github/tags.json`, `checks.yml`, `full-suites.yml`, `select_suites.py`, `.gitattributes`; `tests/test_update.py`, `test_launchers.py`, `test_syspath_shadow.py`, `test_plugins.py`, `test_uninstall.py`, `test_agent_guide.py` in part; ADRs 0001, 0002, 0011, 0012, 0014, 0016, 0018, 0023, 0025.
Apex: `plasma-plugin.json`, `lib/apex/commands/wave.py`, `lib/apex/execute/run.py`, `cleanup.py`, `lib/apex/core/trusted.py`, `.github/tags.json`, `checks.yml`, in part.
Web: the settings page; the first part of the hooks and MCP pages.

## Limits

- In: `context.md`, the two reports, `origin/master` of both repositories, `gh pr list`, `git diff` and `git merge-tree` of the branches.
- Out: nothing was run that writes. No trial was repeated.

## Unproven

- Whether the undo may put the copied `~/.plasma/state` back as it was: `owned.json` in it describes files that way A has changed since. Not traced.
- Whether a line that `uninstall` takes out of a tracked `.gitignore` comes back in the same place.
- Whether `tests/test_uninstall.py` and `tests/test_plugins.py` pass on Windows today: they are not on the nightly's not-run list; no nightly log was read.
- Whether Claude Code sets `CLAUDE_PROJECT_DIR` for Bash commands in every version: the engine says never (`plasma/lib.py:1773-1774`), the part of the hooks page that was read does not say.
- could not look at the rest of the environment, hooks and MCP pages: each is longer than one fetch returns, and only the first part was read.
- K4's answer to `plasma update` is read from the code and from the suite's cases for other `plasma` commands; the guard was not started with that command.
