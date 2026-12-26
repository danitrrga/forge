# Map of the area: how plasma ties a setup to one folder

Read at engine commit `440ac38f` (master). Line numbers are of that commit. "Measured" marks what was run, read-only, on
Windows 11; everything else is read from the code or quoted from Claude Code's documentation (fetched 2026-12-25).

## Components

- `plasma/lib.py`: `projects()` loads every project file (139), `PROJECT_FIELDS` / `project_error` check it (399, 640), `resolve_project`
  maps a folder to a project (1487), `may_write` says which checkout writes (1662), `context` gives a generator its scope (1809).
- `plasma/sync.py`: `_run` is the per-project loop (229-350); `plasma_deny` adds the `Edit` deny rules (100).
- `plasma/adapters/claude.py`, `codex.py`, `agy.py`: what each harness gets per project (`sync_project`).
- `plasma/skills.py`: `settings_document` / `write_settings_local` (437, 781), the `.agents/skills` links (`_mirror`, 1045), the shared
  layers (`resolve_lists`, 1338; `layered`, 1370).
- `plasma/mcp.py`: `ClaudeJson.project` writes a project's servers in `~/.claude.json` (1056); `drop_old_keys` takes old ones out (1101).
- `scripts/sync/sync_system_doc.py`: the document copy and the pointer block in `AGENTS.md`.
- `plasma/cli.py`: `cmd_session_start` (2261), `project_checks` (2060).
- `plasma/owned.py` and `plasma/uninstall.py`: the record of what was written, and taking it out.

## 1. What a project file needs, and what a sync writes in a folder that is no git repository

**Minimum.** `project_path` alone. `project_error({"project_path": P})` is None (measured); `{}` also passes `project_error`, but the sync then
prints `! no project_path -- nothing written` (`plasma/sync.py:288-292`). `project` is required only with a guard on: "project is missing, and
command_guard is on (its command names the project)" (`plasma/lib.py:745-748`, measured). The path must be absolute, `~/...` or `<ROOT>/...`
(`plasma/lib.py:696-698`). `plasma project add DIR` fills `project`, `project_path`, `writes_tracked_files: false`, `command_guard: true`,
`servers: []` (`examples/project.claude.json`, `plasma/new.py:637-641`) and wants a lowercase-and-dashes name (`plasma/new.py:41`).

**Files of `plasma sync --apply NAME`** (F = the folder):

| File | What is written | When | Source |
|---|---|---|---|
| `F/.claude/settings.local.json` | the keys below | almost always: the deny rules alone are enough | `plasma/skills.py:502`, `plasma/sync.py:100` |
| `F/.claude/settings.local.json.bak` | the file as it was, once ever | only if the file was there before; no repository counts as "ignored", so the copy is made | `plasma/skills.py:793-818`, `plasma/lib.py:1451` |
| `~/.claude.json` | `projects["<real path of F>"].mcpServers`, whole, secrets resolved; `{}` with no servers | always, unless a secret fails | `plasma/mcp.py:1056-1096` |
| `~/.claude.json.bak` | once ever | first change of that file | `plasma/mcp.py:1138` |
| `F/.claude/AGENT-SYSTEM.md` and the pointer block in `F/AGENTS.md` | generated text | only when `writes_tracked_files` is not false | `scripts/sync/sync_system_doc.py:437-475` |
| `F/.claude/<plugin>.json` | the plugin's settings | only for a listed plugin that asks for one | `plasma/plugins.py:560-596` |
| `F/.agents/skills/<name>` | links to the folder's own skills, kept extras and listed plugins' skills | `codex` or `agy` on | `plasma/skills.py:1045`, `plasma/adapters/codex.py:210`, `plasma/adapters/agy.py:689` |
| `F/.agents/mcp_config.json` | the servers, for Antigravity, no `.bak` | `agy` on | `plasma/adapters/agy.py:563-625` |
| `F/.codex/config.toml`, `F/.codex/rules/plasma.rules` | servers and rules, for Codex | `codex` on and `codex_harness` true | `plasma/adapters/codex.py:192-203` |
| `~/.plasma/data/memory-lite/<project>/` | an empty folder | claude-mem-lite in `plugins_keep` | `plasma/memory.py:141-172` |
| `~/.plasma/state/owned.json` | the claims of all the above | always | `plasma/owned.py:274` |

**Keys of `settings.local.json`** (`plasma/skills.py:437-778`): `permissions.deny` (the `Edit` rules on plasma's homes; `PowerShell` on Windows,
`plasma/sync.py:154`); `permissions.allow` / `ask` / `additionalDirectories`; `env`; `hooks` (the project's own and the guards); `skillOverrides`
and `enabledPlugins` while the project trims; `extraKnownMarketplaces` and `worktree.baseRef` for a listed plugin; `claudeMdExcludes`;
`enableAllProjectMcpServers`, `enabledMcpjsonServers`, `disabledMcpjsonServers`.

**Ignore lines: none.** `ensure_ignored` returns `(True, " (no repo, no gitignore)")` (`plasma/lib.py:1451-1452`, measured on a bot folder), the
plugin block says the same (`plasma/ignoreblock.py:365-366`), and `exclude_site` is None (measured).

**Profiles write no file in the folder.** They are passed to `claude` by flags (`plasma/launch.py:181`); session records are in `~/.plasma/state`.

**`writes_tracked_files: false` in a folder with no repository** gives no document copy at all: the copy needs git to ignore the path
(`scripts/sync/sync_system_doc.py:441-449`), and `git check-ignore` cannot say yes there (measured: False).

### What collides in a folder whose `.claude/skills` and `.agents/skills` are links another program made

- **`.agents/skills`: a real collision.** `agents_skills_dir` refuses a link at `.agents` or `.agents/skills` (`plasma/skills.py:928-948`;
  measured on a bot folder: "`.agents\skills` is a symlink or junction"). `_mirror` then returns a `!` line even when there is nothing to link
  (`plasma/skills.py:1084-1086`), so with `codex` or `agy` on **every sync of that project exits 1** (`plasma/sync.py:226`), the session start shows
  the line plus "exit 1" each time (`plasma/cli.py:2288-2294`), and the doctor's `generated` row is a FAIL (`plasma/cli.py:2053-2057`). The rest
  is still written: the settings and the servers do not depend on it. With both off, nothing is said.
- **`.claude/skills`: no collision.** plasma writes nothing under it. It reads it through the link (`plasma/skills.py:18`; measured: the bot's own
  skill is seen), so a trimmed project keeps the bot's skills on (`plasma/skills.py:518-520`).
- **`.agents/mcp_config.json`: no collision.** Only a link at `.agents` itself or at the file is refused (`plasma/adapters/agy.py:540-552`); in the
  layout seen, `.agents` is a real folder and only `skills` in it is a link.
- **`AGENTS.md`: a collision when `writes_tracked_files` is not false.** plasma appends its pointer block, and Orca's own text in that file says:
  "Orca writes this file, CLAUDE.md and bot.json; edits to them are replaced." Each would undo the other.

## 2. Registering a bot folder today

Measured by calling `resolve_project(<bot folder>)` with a made-up registry: registered at the bot's own folder, the answer is that project;
registered at `~/.orca/bots`, the answer is that one project for every bot; with both, the deepest wins (the bot's own); with neither, None. No
`.git` exists at or above the folder on the machine looked at, so the two git tests of the function (1497, 1506) do not apply.

| | Project at `~/.orca/bots/<bot>` | One project at `~/.orca/bots` |
|---|---|---|
| Session start finds it | yes | yes, for every bot |
| Where the settings land | `<bot>/.claude/settings.local.json` | `~/.orca/bots/.claude/settings.local.json` |
| Does a chat started in `<bot>` read them | yes | **no**, by the documentation |
| Key in `~/.claude.json` | the bot's folder | `~/.orca/bots`, not the bot's |

Claude Code's documentation: `.claude/settings.local.json` is kept at the repository root only inside a git repository; "outside a git repository,
when the repository root is your home directory, on Windows, or when [...] isn't owned by your user" the file "stays with `.claude/settings.json`",
which is read "from the session's primary working directory" (https://code.claude.com/docs/en/settings.md, "Where Claude Code keeps the local file").
So one parent project would sync with no error and give the chats nothing. The instruction files are the exception: "Claude Code loads `CLAUDE.md`
and `CLAUDE.local.md` from your current working directory and the directories above it" (https://code.claude.com/docs/en/memory.md). An `AGENTS.md`
in the parent is not read, since the bot's own `CLAUDE.md` (which holds `@AGENTS.md`) counts first (same page).

**The session-start hook runs on `startup` only** (`plasma/hooks.py:104`), so a bot chat that is resumed, cleared or compacted does not sync.

**What refuses or complains, for a project at a bot's folder:**

- `project_error`: nothing. A `project_path` that is a list is refused: "project_path is not a string" (measured).
- `generated`: FAIL while `codex` or `agy` is on (the `.agents/skills` link, above).
- `agents md`: a WARN that the bot's `CLAUDE.md` shadows `AGENTS.md` (`_shadow_files`, `plasma/cli.py:416-435`, does not look for the `@AGENTS.md`
  import), with the advice to move its text and remove the file (`plasma/cli.py:438-449`), which Orca would write again. `plasma sync --migrate` would stop: "both
  CLAUDE.md and AGENTS.md exist" (`scripts/sync/sync_system_doc.py`, `migrate_files`).
- `framework ignore`: a FAIL when the project lists a plugin with an ignore block, such as apex, and is the only one looked at: "not a git
  repository", "looked at 0" (`plasma/plugins.py:703-727`).
- `worktree_guard`: cannot be used: the hook raises "project_path is in no git checkout" (`hooks/worktree_guard.py:271-273`).
- `skill names`: a WARN when a bot's skill has a global skill's name (`plasma/cli.py:99`).
- `project roots`: passes (no repository, `plasma/cli.py:175-177`). `not_here`: only when the folder is gone; then the sync skips it with a plain
  line (`plasma/sync.py:293-297`) and `projects here` is a SKIP (`plasma/cli.py:1636`).
- `plasma project add <bot folder>`: a bot folder whose name is not lowercase-and-dashes needs `--name`; without `--no-guard` it sets
  `default_branch_protected` and lists the ruleset and the repo kit under missing (`plasma/new.py:562`, `guard_section`).

## 3. What is shared today

**What reaches many projects without being repeated:**

| Mechanism | Where | What it gives | Limits |
|---|---|---|---|
| `common_skills` | `skill_keep` in `config/plasma.json` | skills, for every trimmed project | not one with `skills_keep: ["*"]`; `common_exclude`, `common_opt_out` |
| `common_permissions`, `common_env` | same | allow rules and env, for every project | allow only, no deny; `common_exclude` |
| `common_plugins` | same | Claude Code plugins, for every project with `plugins_keep` | ignores `common_exclude` (`plasma/skills.py:1278`) |
| `extras` | same, one row per project file | the project's whole `skills_keep`, `@group` allowed | one row for each file |
| `plugins` | a project's list of plasma plugins | skills, allow rules, instructions, settings, env, `additionalDirectories` | each project lists it; no servers, no hooks of the project |
| `shared` | a JSON file inside the project's folder | the `SHARED_FIELDS` | must be inside that folder, one per folder; no servers, permissions, env or hooks (`plasma/lib.py:473`, 575-607) |

The layers are computed at every load and never written back (`plasma/skills.py:1370`). There is no "extends" and no template a project file can
point at: servers, deny rules, hooks and guards are written in each file.

**One file for several folders: no.** `project_path` is one string (`plasma/lib.py:400`); there is no list and no glob. `repos` names git
repositories nested in one workspace and only for apex: plasma writes nothing in them (`plasma/lib.py:543`, `plasma/plugins.py:408`).
`memory_lite_store` lets several projects share one memory store (`plasma/memory.py:122`).

### Readers of `project_path`

Counted with a syntax-tree walk over `plasma/`, `scripts/` and `hooks/`, tests left out: **80 functions, 134 places, 20 files.**

- **Finds the project (3):** `lib.resolve_project`, `consent_guard.consent_project`, `worktree_guard.load_config`.
- **Loads and checks (6):** `lib.resolved`, `shared_fields`, `with_shared`, `project_error`, `may_write`, `not_here`.
- **Writes for a project (22):** `sync._run`, `settings_inputs`, `plasma_deny`, `_deny_lines`; `claude.sync_project`; `codex.write_codex_rules`,
  `drop_codex_rules`, `take_out`; `agy.write_project_mcp`, `drop_project_mcp`; `mcp.write_codex_project_mcp`, `drop_codex_project_mcp`,
  `ClaudeJson.project`; `skills.settings_document`, `write_settings_local`, `project_extra_skills`, `_mirror`, `drop_agents_links`;
  `plugins.merge`, `document`, `_write_file`, `write`.
- **Compares projects or takes out (5):** `mcp.not_in_use`, `ClaudeJson.drop_old_keys`, `skills.neighbour_skills`, `recorded_agents_links`,
  `uninstall.Scope.__init__`.
- **The instruction document (5):** `ui_paragraph`, `plugins_paragraph`, `profiles_paragraph`, `pointer`, `main` of `sync_system_doc.py`.
- **Doctor rows and probes (26):** `claude.deny_row`; `codex.trust_row`, `leftovers_row`; 14 in `cli.py` (all but the two metrics ones);
  `plugins.tracked_generated`, `ignore_row`, `busy`, `_settings_fix`, `tags_row`; `memory_doctor` (3); `consent_guard.consent_config`.
- **Commands and tools (13):** `cli.metrics_usage`, `cmd_metrics`; `configure.card`, `new_profile`; `guard.find`; `launch.session_files`, `_profile`,
  `switch`; `new.add`; `consent_guard.consent_match`; `dryrun_cmp.world`; `two_copies.stack_paths` (2).

### Where a project that owns several folders could enter

Three shapes, with what each touches. No choice is made here.

1. **Turn one file into one entry per folder when it is loaded.** Each entry keeps a single `project_path`, so most of the 80 functions stay as they are.
   It touches four loaders: `lib.projects()` (139), `World.claude_projects` (`plasma/world.py:42`), and the two hooks that read the files themselves,
   `consent_guard.consent_config` (623-699) and `worktree_guard.load_config` (255-274). It also breaks the rule "the project's name is its file's
   name", used in `sync.py:259`, `cli.py:210`, `cli.py:2064`, `configure.py:73, 117, 146, 268`, `new.py:258`, `plugins.py:833`,
   `profiles.py:267` and `consent_guard.py:864`, and in the keys of `skill_keep.extras`, `common_opt_out` and `common_exclude`. `World.claude_projects` returns one entry for each file path.
2. **A new field with more folders, read only where it matters.** At least `PROJECT_FIELDS` and `project_error`, `resolved` (to expand `~`),
   `resolve_project`, the loop of `sync._run`, `sync_system_doc.main`, `mcp.not_in_use`, `uninstall.Scope`, and each doctor row that should look
   at the other folders.
3. **`project_path` itself as a list or a glob.** All 80 functions.

Two facts bind every shape:

- **`ClaudeJson.drop_old_keys` would undo it** (`plasma/mcp.py:1101-1124`). It removes the servers recorded for the same project name under any key
  that no project of `lib.projects()` resolves to. Two folders written under one name erase each other's servers unless `not_in_use` knows both.
- **The record's owner is the project's name** (`plasma/owned.py:19`), and `uninstall NAME` finds what is that project's by owner and by folder.

**With no engine change**, N bots are N project files, each with its `project`, `project_path`, servers and one plasma plugin that brings the common
skills, permissions and instructions.

## 4. The session start

**Flow** (`plasma/cli.py:2261-2305`): the folder is `CLAUDE_PROJECT_DIR`, else the current one → `lib.projects()` → `resolve_project` → with a project that is not
frozen, each `SYNC` step (agent config, system doc) runs with `--apply` under the lock, scoped to that project → `check_and_tell()` → one
`systemMessage` if something changed or failed. It always exits 0.

**A folder that is no project, and a linked worktree:** `resolve_project` is None, so no step runs, nothing is written and nothing is said about it. Only
unreadable project files and a broken toolchain are reported (`plasma/cli.py:2274`, 2296).

**Why a linked worktree resolves to None.** The code says: "A linked worktree belongs to no project: a session there must not write the main checkout's
config" (`plasma/lib.py:1491-1492`), and "It once happened that every plasma or sibling-project session start rewrote all 19 projects -- hot-reloading
another project's sessions -- and a session in a plasma worktree ran master's generators over all of them" (1815-1817). `git blame` gives the
test to the first public commit, `be5a7690` (2026-10-14); no older history is in the repository.

**The rest of plasma already maps a worktree to its project.** `profiles.project_here` ("A linked worktree is its main checkout's project",
`plasma/profiles.py:316-325`) does it for `plasma start`, `switch`, `run`, `list @`, `config` and the shim, held by `tests/test_profiles.py:390` and
`tests/test_launch.py:427-433`. `consent_guard.py:880` does the same through git's common directory.

**What Claude Code itself does in a linked worktree differs by system** (https://code.claude.com/docs/en/settings.md):

- **Linux and macOS:** "In a worktree, it uses the file at the main checkout's root." A worktree session has the project's settings with nothing written in it.
  plasma's own note agrees, measured on 2.1.280 (`durable/config-architecture.md:244`, which names no system).
- **Windows:** the exception quoted in section 2. The file is read from the worktree, where there is none. "Before v2.1.211, Claude Code kept the file
  in the starting directory" on every system.
- **Skills:** a worktree with no `.claude/skills` loads the main checkout's, from 2.1.277 (https://code.claude.com/docs/en/worktrees.md).

**apex already gives its own workers a copy.** `prepare_worker` in apex's `lib/apex/execute/orca.py:492` copies the main checkout's file into the worktree,
adds its own keys, writes it private and adds the line to the common `info/exclude`. A worktree that Orca or a person makes without apex gets none.

### The smallest change that gives a linked worktree its project's settings

- **Where:** `cmd_session_start`, when `resolve_project` is None: ask `profiles.project_here`, and put the project's `settings.local.json` in the
  worktree. Making `resolve_project` itself answer is a wider change: `lib.context` uses it too (1828), and the generators would then
  write the main checkout, since they write to `project_path` and not to the session's folder.
- **Rule 1 of `AGENTS.md`** is about which *checkout of plasma* writes: `may_write` tests `git_dir(ROOT)` and not the target (`plasma/lib.py:1669`). A write
  *into* another project's worktree by the installed engine does not break it. A session in a worktree of plasma still starts the installed engine, since the hook names it.
- **Tests it touches:** changing `resolve_project` breaks `tests/test_lib.py:1398-1399` (`app-wt` and `app-wt/src` are None) and the mutation its header
  describes (lines 9-12). A change only in `cmd_session_start` leaves them green. `tests/test_sync_fixture.py:383-393` is about a worktree
  of the engine and does not change.
- **Git stays clean:** `write_settings_local` already puts `.claude/settings.local.json*` in the clone's `info/exclude` (`plasma/skills.py:793-801`), and `exclude_site`
  uses the common directory (`plasma/lib.py:1387-1398`), so the line covers every worktree.
- **`plasma prune`** allows that file in a worktree it removes (`TOP_LEVEL_PATHS`, `scripts/maintenance/prune_worktrees.py:87`), but not a `.bak` beside it.
- **Secrets:** the file can hold resolved `env` values, so a copy has to be 0600 like the original (`plasma/skills.py:802-818`).
- **The record:** claims are kept by absolute path; a worktree removed later leaves its claims behind. The `owned` row then only counts the files as
  not there (`plasma/cli.py:1289-1311`).
- **The servers** are under the main checkout's key in `~/.claude.json`, and nothing writes the worktree's.

### Do settings written by a SessionStart hook reach the session that is starting?

The documentation answers it in parts; none of it was measured here.

| What | Reaches the starting session | Source |
|---|---|---|
| `permissions`, `hooks` | yes, by the file watcher: Claude Code "loads a settings file you create mid-session", and for the project's `.claude/` "even when you create the folder in the same session" | settings.md, "When edits take effect" |
| `env` | applied again when it changes | `durable/modes-design.md:196-199`, quoting settings-reference |
| `model`, `effortLevel` | no, read once at the start | settings.md |
| `enabledPlugins` | no: `/reload-plugins` or a new session | `durable/modes-design.md:202-203` |
| MCP servers in `~/.claude.json` | no: a restart | `durable/modes-design.md:204-206` |
| `skillOverrides` | the documentation does not say | `durable/modes-design.md:200` |
| New skill files | only with `reloadSkills: true` in the hook's output, which plasma does not send | https://code.claude.com/docs/en/hooks.md |

The first prompt waits for the synchronous SessionStart hooks (hooks.md). Whether the watcher has reloaded the file by then is not stated.

## 5. Uninstall and the record

**Condition:** `plasma uninstall NAME` is refused while the project is live: it must be `frozen: true` or its file deleted
(`plasma/uninstall.py:248-250`). With the file gone, the folder is found from the record (251-255).

**Taken out:**

- Each claimed value under the folder that is still exactly what plasma wrote: list items, keys and hooks of `settings.local.json`, the plugin's file, the
  claimed `.bak` (`_claims`, `Scope.select`). A `settings.local.json` left as `{}` is deleted.
- Its servers in `~/.claude.json`, old folders' keys included, less a key another project uses now (276-279).
- Its guard entries, the unedited `AGENT-SYSTEM.md` copy and the pointer block, with no claim needed (`_project_files`, 479).
- plasma's links in `.agents/skills`, **never through a link** (`_agents_links`, 406): in a bot's folder nothing under it is looked at.

**Stays:** whatever was edited since (named on a line); a `.bak` older than the record; empty `.codex/` and `.agents/skills/` folders; the rest of the
folder's entry in `~/.claude.json` (trust, history); the memory store in `~/.plasma/data`; and every file plasma did not write, so the bot's own files
and links.

**A folder that is gone:** its claims stay on record and the run fails, naming the folder, because it may be a link that is missing (`_unreached`, 644-656). A
bot deleted in Orca is this case.

**A project dropped from the registry without an uninstall** keeps everything: a sync loops over the project files only (`plasma/sync.py:258`).

## Files read

- `plasma/`: `lib.py`, `sync.py`, `skills.py`, `mcp.py` (1-100, 925-1149), `memory.py`, `owned.py`, `uninstall.py`, `world.py`, `cli.py` (95-560, 1273-1311, 1590-1660,
  2040-2380), `plugins.py` (268-460, 545-740), `new.py` (510-907), `profiles.py` (285-360), `launch.py` (150-330), `hooks.py` (60-260), `guard.py` (255-300), `ignoreblock.py`
  (358-428), `shim.py` (20-60), `sysutil.py` (327-365), `adapters/claude.py`, `adapters/codex.py` (135-275), `adapters/agy.py` (520-740).
- `scripts/sync/sync_system_doc.py`, `verify_skill_refs.py`, `memory_doctor.py` (parts); `scripts/maintenance/prune_worktrees.py` (parts); `hooks/worktree_guard.py` (255-300).
- `tests/test_lib.py` (1-40, 1345-1530), `test_launch.py`, `test_orca_coexist.py` (parts); `docs/agent-guide.md`; `examples/project.claude.json`.
- `durable/modes-design.md`, `durable/config-architecture.md`; apex's `lib/apex/execute/orca.py` and `prepare.py` (parts).
- The layout of two bot folders, and the text Orca writes in `AGENTS.md` and `CLAUDE.md`.
- https://code.claude.com/docs/en/ : `settings.md`, `worktrees.md`, `hooks.md` (the first 200,000 of 308,565 characters), `mcp.md`, `skills.md` (the first 100,000 of
  109,715), `memory.md`.

## Limits

- **In:** `config/projects/*.claude.json`, `skill_keep` of `config/plasma.json`, `config/mcp-registry.json`, the secrets by name, the plugins' `plasma-plugin.json`.
- **Out:** the files of the table in section 1, and the user-scope files, which only a session of plasma's own project or `--all` writes (`plasma/lib.py:1803-1806`).
- **Orca** owns a bot's `AGENTS.md`, `CLAUDE.md`, `bot.json` and the two skill links. **Claude Code** decides which settings file a session reads.

## Unproven

- No sync was run on a bot folder or in a toy world: the files of section 1 are read from the code, not seen written.
- That a chat in `<bot>` does not read `~/.orca/bots/.claude/settings.local.json`: documentation, not measured.
- That a worktree session on Windows does not read the main checkout's file: documentation, not measured. `durable/config-architecture.md:244` states the opposite with
  no system named, and apex's `prepare.py:21` says "read from a linked worktree too: Claude Code does".
- Which `~/.claude.json` key a session in a linked worktree reads its local servers from: `mcp.md` does not say.
- Whether settings written by the SessionStart hook are active at the first prompt, and whether `skillOverrides` reloads.
- Whether project skills of a parent folder load outside a git repository: `skills.md` only says "up to the repository root".
- Whether Orca starts a bot's chat with the bot's folder as its working directory, and whether it repairs the two skill links if they are replaced.
- `hooks.md` past character 200,000 (the `ConfigChange` section) and the end of `skills.md` were not read.
- The history before `be5a7690` is not in the repository, so the first reason for the linked-worktree test is known only from its docstring.
