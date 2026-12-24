# Research: two copies (what names the engine's folder, and moving it)

Code read at `origin/master` 74558560 (`path:line` below is that commit) and the plugin repository apex at its `origin/HEAD` ebfeae9 (marked `apex:`).
Machine observations are one Windows machine, shapes and counts only. Nothing was run that writes: no move was tried. "OLD" is the working folder
(`~/dev/plasma`), "NEW" the clean clone (`~/.plasma/engine`).

## Short answers

- **No command switches the installed checkout.** NEW is refused as long as the SessionStart row of `~/.claude/settings.json` names a `bin/plasma` that exists (`plasma/lib.py:1638-1640`), and OLD keeps existing.
- **`sync --apply --all` from NEW leaves one thing behind: the guard entries of every project.** The old `guard_tool_use.py` / `worktree_guard.py` entry stays beside the new one, so both run. `plasma doctor` fails on it, and the fix it names (`plasma sync --apply NAME`) does not take the old entry out.
- **`<ROOT>` in a `project_path` follows the engine.** Plasma's own project, and any project written `<ROOT>/plugins/...`, must be rewritten to `~/...` before the first sync from NEW.

## Components

- `lib.installed_root` (`plasma/lib.py:1579-1612`): the checkout whose `bin/plasma` the SessionStart hook calls; None when there is no row or its `bin/plasma` is gone; ValueError when the file names two.
- `lib.may_write` (`plasma/lib.py:1622-1712`): the refusal every apply goes through. `lib.check_store_write` (`plasma/lib.py:1055-1091`) refuses again at each file, under `~/.plasma`, `~/stack`, `~/.claude`, `~/.claude.json`, `~/.gemini`, `~/.codex`, `~/.agents` (`plasma/lib.py:989-990`).
- `hooks.reconcile` (`plasma/hooks.py:495-608`): finds Plasma's user hooks by a marker, so an entry with another path is replaced.
- `skills._runs_plasma_guard` (`plasma/skills.py:159-184`): finds a project's guard entry by the path of **this** checkout, so an entry with another path is not Plasma's.
- `plasma/owned.py`: the record `~/.plasma/state/owned.json` of what was written; a claim no longer wanted is taken out when unchanged (`plasma/owned.py:35-44`).
- `plasma/uninstall.py`: takes everything out, run from the installed checkout only (`plasma/uninstall.py:546-548`).

## 1. What holds the engine's path

"Rewritten" = `plasma sync --apply --all` and `plasma skills --apply` from NEW, once NEW may write.

| Thing | Writer | From NEW |
|---|---|---|
| `~/.claude/settings.json` hooks: SessionStart, read scanner, consent row | `plasma/hooks.py:71-106` | rewritten, by marker (`plasma/hooks.py:576-603`) |
| the same file, `user_hooks` rows that use `<ROOT>` | `plasma/hooks.py:242-280` | rewritten, by marker |
| the same file, `Read(<engine>/credentials/**)` and `Read(<engine>/config/secrets*)` | `plasma/hooks.py:359` | new ones added (`:423-435`), old ones dropped by claim (`:438-453`). OLD is then no longer covered by a Read rule |
| each project's `.claude/settings.local.json`: guard entries | `plasma/skills.py:147-150`, `199-209` | **new one added, old one left** (see below) |
| the same file: the project's own `hooks` with `<ROOT>` | `plasma/lib.py:312-349`, merged `plasma/skills.py:616-641` | rewritten: claimed (`plasma/skills.py:294-298`), old one pruned (`:656-660`) |
| the same file: `Edit(<engine>/**)` deny rules, one per sibling for a project inside the engine | `plasma/sync.py:100-137` | dropped by claim. With NEW inside `~/.plasma` the machine rule covers it and no engine rule is written (`plasma/sync.py:117-118`), so OLD has no Edit rule for other projects |
| the same file: `additionalDirectories` | `plasma/plugins.py:275-281` | names `~/.plasma/plugins/<name>` and the project's own real path, not the engine; changes only if `project_path` does |
| `<project>/.claude/<plugin>.json` | `plasma/plugins.py:352-394` | `main_checkout` is the project's path; the engine only through a `<ROOT>` in `paths` (`:393`) |
| `~/.claude.json`, servers per project | `plasma/mcp.py:1002-1069` | keyed by project path. A `project_path` that moves takes the servers along and removes the old key's (`:1046-1069`). A `<ROOT>` in a registry command is expanded (`plasma/mcp.py:102`) |
| `<project>/.claude/AGENT-SYSTEM.md` | `plasma/system_doc.py:26-29`, `scripts/sync/sync_system_doc.py:209-220` | rewritten whole. A repo-owned project gets it only where its own rules ignore the file (`sync_system_doc.py:435-446`) |
| the pointer block in a project's `AGENTS.md` | `sync_system_doc.py:71-84`, folder from `plasma/system_doc.py:22` | rewritten in projects that are not repo-owned: a change to a file git tracks. Two machines with different engine folders write different text |
| skill links `~/.claude/skills`, `$CODEX_HOME/skills`, `.agents/skills` | `scripts/sync/relink_skills.py:39`, `plasma/skills.py:816-819` | do not name the engine: they point into `~/stack/skills` and `~/.plasma/plugins` |
| plugin links `~/.plasma/plugins/<name>` | `plasma/plugins.py:1041-1048` | not touched by sync or skills. One made with `--edit` to a folder inside OLD keeps pointing there |
| plugin commands in `~/.local/bin` | `plasma/plugins.py:1072-1096` | name `~/.plasma/plugins/<name>/bin`, not the engine |
| `plasma` launcher in `~/.local/bin` | `install.sh:95-106`, `install.ps1:172-199` | **not touched**: no `plasma` command writes it |
| `core.hooksPath` of a checkout | `plasma/cli.py:2608-2618` | per repository. OLD keeps its own; NEW has none until `plasma init` |
| `~/.codex/hooks.json` | `plasma/hooks.py:760-780` | rewritten by marker with `codex_harness` on. With it off, entries are taken out by exact command, so only NEW's spelling is looked for (`:741-757`) |
| `<project>/.codex/rules/plasma.rules` | `plasma/adapters/codex.py:37-75`, `129-159` | rewritten whole, with `codex_harness` on |
| `~/.gemini/config/hooks.json` | `plasma/adapters/agy.py:221-262` | rewritten: one fixed key (`HOOK_NAME`, `:72`) |
| `~/.gemini/antigravity-cli/settings.json` deny rules | `plasma/adapters/agy.py:334-420` | rewritten, old ones by claim |
| Claude Code's plugin registry | `plasma/marketplace.py:62-84` | holds `~/.plasma/plugins/<name>`, unchanged |
| trusted folders | not Plasma. Codex: `doctor` only reads it (`plasma/adapters/codex.py:229-288`) | keyed by project folder, so unchanged while projects stay where they are |
| timer for `plasma prune` | the person (`README.md:490-495`) | left. It names OLD and is then refused: exit 1, nothing removed (`scripts/maintenance/prune_worktrees.py:45-52`) |
| shell PATH | `install.sh:108-128`, `install.ps1:201-212` | holds `~/.local/bin`, not the engine |
| shell function and completion | `plasma/shim.py:21-41`, `plasma/completion.py:14` | call `plasma` by name |

**The guard entry, step by step.**
1. `_own_guard` removes what `_runs_plasma_guard` accepts (`plasma/skills.py:207-209`), and that compares with `<this checkout>/hooks/<script>` (`:162`, `:177`, `:183-184`).
2. The prune by claim does not catch it either. Claims are made for the project's own `hooks` (`plasma/skills.py:294-298`) and for what is appended to `written`; no `written.append` is for a guard hook. The docstring says "plasma's per-project hook rows, claimed only when this run wrote them" (`:280-281`); the code has no such line.
3. On the machine: 10 `PreToolUse` guard entries name the engine in 12 project settings files. `owned.json` holds 12 hook claims for those files, none of them a guard.
4. `plasma doctor` sees it: `guard NAME` wants exactly one entry (`plasma/cli.py:626-631`), the worktree guard row the same (`:726-730`). The row's fix is `plasma sync --apply NAME` (`plasma/cli.py:1898-1899`).
5. `plasma uninstall` run from OLD does take them out (`plasma/uninstall.py:432-437`), since there the paths match.

Counts on the machine: user settings 4 values (2 deny rules, 2 hooks); project settings 61 deny rules, 10 guard entries, 7 own-hook entries, 2 `additionalDirectories`; `~/.gemini/config/hooks.json` 1; `~/.codex/hooks.json` 0; 128 skill links, none into the engine.

## 2. Making another checkout the installed one

**What refuses NEW while OLD is installed**
- Every apply: "is not the checkout this machine runs" (`plasma/lib.py:1638-1640`). `plasma sync` and `plasma skills` fall back to a dry-run that looks at no project (`plasma/lib.py:1780-1781`).
- `plasma init`: the stack exists, so "already initialised", exit 1 (`plasma/cli.py:2650-2656`). It sets `core.hooksPath` only when `may_write` allows.
- `plasma plugin add|remove` (`plasma/plugins.py:1379-1382`), `plasma update` with `--apply` (`plasma/update.py:437-441`, `495-499`), `plasma uninstall --apply`.

**The installers do not switch either**
- They clone NEW first (`install.sh:85-93`, `install.ps1:161-170`), then stop at a launcher that is not theirs: "move it away" (`install.sh:98-101`, `install.ps1:191-196`).
- With the launcher moved away they write one for NEW. They then find the stack and keep it: Linux runs `plasma doctor` and stops if it fails (`install.sh:136-141`); Windows only says so (`install.ps1:226-227`). Neither touches the SessionStart row.

**What the code lets through**

| Way | What makes `installed_root` answer | Notes |
|---|---|---|
| A. `plasma uninstall --apply` from OLD, then apply from NEW | no row: None, so any plain checkout may write (`plasma/lib.py:1612`, `1638`) | the only way made of Plasma's own commands. Takes out the guards of every project, the servers in `~/.claude.json`, the hooks and the whole `~/.plasma/state` folder (`plasma/uninstall.py:602-615`), any file in it that is not Plasma's included. No guard runs until NEW has applied |
| B. change the path in the SessionStart row by hand, then apply from NEW | NEW at once | no command does it. An agent cannot do it by shell: K4 refuses a shell write to `.claude/settings*.json` (`hooks/guard_tool_use.py:662-663`). Leaves the old guard entries |
| C. OLD's `bin/plasma` absent while NEW applies | None | the case the docstring calls "plasma relocated" (`plasma/lib.py:1584-1585`), covered for `may_write` alone (`tests/test_lib.py:1551-1552`). Leaves the old guard entries |

A row for each of two existing checkouts makes both refuse: "runs two checkouts" (`plasma/lib.py:1610-1611`).

**Shortest order the code allows, by way A** (read, not run)
1. In the stack, rewrite each `<ROOT>` `project_path` to `~/...` (section 3). From OLD it means the same folder, so it can be done early.
2. `git clone` to NEW. It must not be a linked worktree (`plasma/lib.py:1631-1632`) nor lie in the temp folder (`:1702-1705`).
3. OLD: `plasma uninstall` (dry-run), then `--apply`.
4. NEW: `python bin/plasma skills --apply`, `sync --apply --all`, then `init`, which now sets `core.hooksPath` and exits 0 (`plasma/cli.py:2653-2654`).
5. Launcher: move the old one away and run the installer again, or write it by hand.
6. NEW: `plasma doctor`.

Ways B and C replace step 3, and add: take the old guard entries out of each project's `.claude/settings.local.json`.

**Back** is the same with the two folders swapped. The old guard entries are then NEW's.

## 3. `<ROOT>`

- `<ROOT>` is the checkout that runs (`plasma/lib.py:217-236`). The two guards read it from their own location (`hooks/worktree_guard.py:138-139`, `231-237`; `hooks/consent_guard.py:32`, `611-615`).
- `cmd_init` writes Plasma's project with `lib.portable(lib.ROOT)`, which is `<ROOT>` (`plasma/cli.py:2585`, `plasma/lib.py:239-253`).
- In the stack read: `plasma.json` 1 (in a `_doc` text), `AGENT-SYSTEM.md` 8, and 6 project files. Five of those use it in their own `hooks` (`python3 <ROOT>/hooks/ponytail_subagent.py`); two in `project_path`: Plasma's own (`<ROOT>`) and one project below it (`<ROOT>/...`). No registry entry uses it. No stack file names the working folder literally.

| Use | After the move |
|---|---|
| `hooks`, `user_hooks`, `doctor_extra`, `AGENT-SYSTEM.md` | NEW's file: what is wanted |
| `project_path: <ROOT>` | the Plasma project becomes the clean clone |
| `project_path: <ROOT>/plugins/apex` | a folder NEW does not have (`/plugins/` is ignored by git, `.gitignore:5`): the `projects here` row is a SKIP, "nothing is written for them" (`plasma/cli.py:1584-1597`) |

If Plasma's `project_path` stays `<ROOT>`:
- a session in OLD resolves to no project (`plasma/lib.py:1447-1468`), so its start syncs nothing, the user-scope files included (those follow the project named `plasma`, `plasma/lib.py:1762-1765`);
- OLD's `.claude/settings.local.json` and `.claude/apex.json` are not written again, and NEW gets a set of its own;
- the servers move to NEW's key in `~/.claude.json`;
- the worktree guard of the project protects NEW's worktree folder, not OLD's (`hooks/worktree_guard.py:267-283`).

With `~/dev/plasma` written there:
- the project keeps its name, so it still gets no write-deny rules (`plasma/sync.py:109`) and its session start still brings the user-scope files up to date, now by NEW's code;
- the path is in the shared stack, so a machine with the folder elsewhere needs a link at that path (`docs/agent-guide.md`, "A second machine with the same stack").

No `plasma` command that changes `project_path` was found; it is a file edit.

## 4. The developer in OLD, or in a worktree of it

| Action | After the switch |
|---|---|
| dry-runs of `sync`, `skills`, `update` | work (`plasma/lib.py:1779`). They print what OLD would write, so every engine path shows as a change, as in a worktree today |
| any `--apply`, `plugin add`, `init` | refused in OLD. In a worktree nothing changes: always refused (`plasma/lib.py:1631-1632`) |
| `plasma start @NAME` through OLD | its session files lie in `~/.plasma/state`, a store OLD may not write (`plasma/launch.py:346-365`, `plasma/lib.py:1087-1091`) |
| `plasma doctor` from OLD | compares with OLD's paths, so the guard rows fail (`plasma/cli.py:627-631`) |
| tests | run in toy worlds (`tests/sandbox.py`). `may_write` refuses a toy HOME whose world (the folder holding the checkout) contains the installed one (`plasma/lib.py:1669-1671`). With NEW in `~/.plasma`, the folder holding OLD no longer contains it, so that one refusal no longer applies to a run from OLD |
| git hooks | keep working. They find the engine from their own folder (`githooks/pre-commit:7-9`), so OLD's commits and those of its worktrees are checked by OLD's main checkout, whatever branch it is on |
| `scripts/dev/posix_calls.py` at commit | the copy beside the hook, so OLD's (`githooks/pre-commit:41-48`). `AGENTS.md:127` says "the installed checkout's" |
| `plasma lint` with the private list | works from any checkout or worktree: the last place looked in is `~/stack/config/publish-deny.txt` (`plasma/publish.py:162-173`) |
| `core.hooksPath` lost in OLD | `plasma init` in OLD no longer repairs it (`plasma/cli.py:2653`) |
| `apex docs commit` | works: plain git in the project's main checkout (`apex:lib/apex/commands/state.py`, `cmd_commit_docs` and `_commit`), then OLD's git hooks. No call to `plasma` in it |
| trying a change on the machine | only what is merged and pulled into NEW runs. OLD's code runs in tests, dry-runs and toy worlds |

**K4, the shell write guard.** It is NEW's file, so its engine is NEW (`hooks/guard_tool_use.py:50-51`):
- OLD is no protected folder: shell writes in it pass, for a session of any project.
- A session in OLD is not "in plasma" any more (`is_plasma`, `:182-196`), nor is a worktree of OLD (`:193`). So `hooks/` and `credentials/` written relatively no longer count as harness or secret paths (`:667`, `:694`, `:330`, `:569`), and `git rm` / `git mv` in the stack are refused (`:784-785`).
- Shell writes into `~/.plasma/engine` are refused, and through a `~/.plasma/plugins/<name>` link that leads into OLD (`:773-788`). The same file by its path in OLD passes.
- The rule that knows a checkout's `credentials/` by folder name now looks for `engine/credentials` (`:217-220`). `~/.plasma/credentials` has its own rule (`:229-232`).
- The file tools still write `~/.plasma` and `~/stack` from Plasma's own project (`plasma/sync.py:109`).

## 5. An `--edit` link to a pin, and back

| Step | Command (installed checkout only) | What happens |
|---|---|---|
| to a pin | `plasma plugin add OWNER/apex[@SHA]` | downloads to `~/.plasma/data/plugins/apex/<sha>`, writes the pin into the stack's `config/toolchain.json`, swaps the link, rewrites the commands in `~/.local/bin` (`plasma/plugins.py:1395-1438`). A failed download leaves link and pin as they were (`:1419-1432`) |
| back | `plasma plugin add apex --edit PATH` | swaps the link only (`:1387-1394`) |

What stays:
- The working clone, always: only the link is replaced (`:1041-1048`). A real folder at `plugins/apex` is refused.
- The pin after going back. `plasma update` then leaves the plugin alone (`:1337-1339`) and `toolchain --fix` does not take the link back (`:988-991`). `plasma plugin list` still prints `pin ... at ...` for it (`:1481-1482`).
- The unpacked `data/plugins/apex/<sha>` folder.
- The pin is in the stack, so other machines that share it see it.

Removing the pin alone: no command found. `plasma plugin remove` also drops the link, and is refused while a project lists the plugin (`:1450-1470`). The plugin's path for projects, `~/.plasma/plugins/apex`, is the same in both forms, so no project file changes.

## 6. What a person changes by hand

1. `project_path` of Plasma's project and of each project below the engine, in the stack.
2. The launcher in `~/.local/bin`. On the machine both files are hand-written and name the working folder, so `install.ps1` would stop at them.
3. The old guard entries in each project's `.claude/settings.local.json` (ways B and C).
4. The timer or scheduled task of `plasma prune`, if there is one.
5. A commit in each project whose tracked `AGENTS.md` pointer block changed.
6. With Codex set up by Plasma: the hooks are trusted "by exact definition hash" (`docs/harness-facts.md:237`), so the rewritten ones wait for approval in `/hooks`.
7. A credentials folder left inside OLD, if any: no rule names it any more. The machine has none.

## 7. Sessions already open

- Claude Code "watches your settings files and reloads them when they change, so it applies most edits to the running session without a restart, including edits to `permissions`, `hooks`" (https://code.claude.com/docs/en/settings, "When edits take effect"). So an open session gets NEW's hooks when the files are written, and in way A has none in between.
- The SessionStart row has the matcher `startup` (`plasma/hooks.py:101-104`), so an open session does not run it again.
- What still names OLD in an open session: the text already read (`AGENTS.md` pointer block, `AGENT-SYSTEM.md`), its working directory when it was opened there, running server processes, and a `plasma start` launcher, which is OLD's code in memory. All keep working while OLD exists.
- One thing stops: `plasma switch` in a session started by OLD's `plasma start`. The launcher writes the new profile's files, the write is refused, and it says "cannot switch" and starts claude again with the profile it had (`plasma/launch.py:409-418`).
- Worktrees of OLD keep their link to OLD's `.git`.

## Summary table

| Thing | Who fixes it | Undo |
|---|---|---|
| which checkout is installed | person: way A, B or C | the same with the folders swapped |
| user hooks, user deny rules, own hooks of projects, `AGENT-SYSTEM.md`, Codex and agy files | `sync --apply --all` from NEW | the same from OLD, once installed again |
| guard entries of projects | way A: `uninstall`; ways B and C: by hand (sync adds, never removes the old) | the same |
| `project_path` with `<ROOT>` | person, before the first sync from NEW | none needed: `~/...` is right for both |
| pointer block in tracked `AGENTS.md` | sync writes, person commits | sync from OLD, commit |
| `plasma` launcher | person, or the installer once the old one is away | person |
| `core.hooksPath` of NEW | `plasma init` in NEW, after the switch | none needed |
| `core.hooksPath` of OLD | nobody: unchanged | none needed |
| plugin link to a pin | `plasma plugin add OWNER/REPO` | `plasma plugin add NAME --edit PATH`; the pin stays |
| skill links, plugin commands, plugin registry | nobody: they do not name the engine | none needed |
| `plasma prune` timer | person | person |
| open sessions | nobody: settings reload, the rest ends with the session | none needed |

## Limits

- In: the stack's `config/` and `~/.claude/settings.json`. Out: the files of section 1.
- `plasma update` moves the engine only when it is a git clone under `~/.plasma` (`plasma/update.py:407-413`), which is where this part meets the update command. How the update goes back is `research/update-trials.md`.

## Files read

- Engine, in full: `bin/plasma`, `bin/plasma.cmd`, `install.sh`, `install.ps1`, `plasma/shim.py`, `plasma/uninstall.py`, `plasma/system_doc.py`, `scripts/sync/relink_skills.py`, `githooks/pre-commit`, `commit-msg`, `pre-push`; `plasma/marketplace.py`.
- Engine, in part: `plasma/lib.py`, `cli.py`, `hooks.py`, `skills.py`, `sync.py`, `plugins.py`, `mcp.py`, `owned.py`, `update.py`, `publish.py`, `launch.py`, `new.py`, `toolchain.py`, `completion.py`, `adapters/agy.py`, `adapters/codex.py`, `hooks/guard_tool_use.py`, `worktree_guard.py`, `consent_guard.py`, `scripts/sync/sync_system_doc.py`, `scripts/maintenance/prune_worktrees.py`, `scripts/dev/posix_calls.py`, `tests/test_lib.py`, `README.md`, `docs/agent-guide.md`, `docs/harness-facts.md`, `AGENTS.md`.
- apex: `lib/apex/commands/state.py`, `lib/apex/execute/guard.py` (its head), `plasma-plugin.json`.
- Machine (shape and counts): `~/.claude/settings.json`, the projects' `.claude/settings.local.json`, the stack's `config/`, `~/.plasma/state/owned.json`, `~/.codex/hooks.json`, `~/.gemini/config/*.json`, `~/.claude/plugins/*.json`, `~/.local/bin`, the links of `~/.plasma/plugins` and `~/.claude/skills`, `core.hooksPath` of three repositories.
- Web: https://code.claude.com/docs/en/settings, https://code.claude.com/docs/en/hooks (the first third).

## Unproven

- No move was run, not even in a toy world. Every "rewritten", "left" and "refused" above is read from the code; the leftover guard entry is backed by the machine's record, not by a run.
- could not look at `~/.codex/config.toml`: the command guard refused the read (it can hold credentials). Whether it names the engine's folder as trusted is not known.
- `~/.claude.json` was not opened (Plasma's own deny list covers it). That it holds servers under the working folder's key comes from two claims in `owned.json`.
- could not look at the user PATH in the Windows registry: the guard refused starting PowerShell. The PATH of the shell used here holds `~/.local/bin`.
- Scheduled tasks: `schtasks /query` ran (365 lines) and no line named plasma or its former name. Tasks the account cannot see would not show.
- A Linux machine was not looked at: its launcher link, its timer and its files are from the code and README only.
- Whether open Codex and Antigravity sessions reload their hook files was not looked up.
- Which copy of a plugin Claude Code runs after its link changes (the folder behind the link, or a cached one), and when an open session sees it, was not checked.
- The test suite was not run from a checkout that is not the installed one with the installed one at `~/.plasma/engine`.
- No test for two guard entries after a move was found; searched `_runs_plasma_guard`, `another checkout`, `other checkout`, `relocat` in `tests/`, `hooks/` and `scripts/`.
