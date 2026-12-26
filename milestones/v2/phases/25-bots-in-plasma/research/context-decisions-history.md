# The whole project, decisions and history

Read at engine commit `440ac38f` (master) and the installed apex copy `086e345b`. Paths without a prefix are the engine's; `durable/`, `adr/` and `milestones/` are in this branch; `apex:` is apex's own repository. "Before the rename" texts say forge and fwx.

## Components

- `resolve_project` (`plasma/lib.py:1487`): which project a folder belongs to, by directory alone.
- `context` and `session_scope` (`plasma/lib.py:1803-1828`): what one run of a generator may write: the session's own project, and the user scope only for the project named `plasma`.
- `cmd_session_start` (`plasma/cli.py:2262`): syncs the session's own project at each start. With no project it runs no sync step and only does `check_and_tell`.
- `project_here` (`plasma/profiles.py:316`): the second resolver. It maps a linked worktree to its main checkout's project.
- `plasma project add` (`plasma/new.py:600`): the one way a folder becomes a project.
- `prepare_worker` (`apex:lib/apex/execute/orca.py:492`): copies the main checkout's settings into a worker's worktree.
- `scripts/maintenance/prune_worktrees.py`: the engine's one feature that calls Orca.

## 1. Where this sits

Phase 25 is in milestone v2, "fwx as the owner's SOP" (`milestones/v2/milestone.md:1`). No other milestone exists.

**Open phases that touch it**

| Phase | How |
|---|---|
| `07-factory` (paused) | Its plan adds an `orca` integration: "`lib.INTEGRATIONS` gains `orca` and `notifications`"; "`orca`: FAIL "orca not on PATH (install Orca or set integrations.orca false)"" (`milestones/v2/phases/07-factory/research/plan-5.3-factory-entry.md:74-75`). Never built: `lib.INTEGRATIONS` is the harness adapters plus `consent` (`plasma/lib.py:39`). |
| `08-weekly-improvement` (paused) | Reuses that `orca` step for a second automation (`milestones/v2/phases/08-weekly-improvement/research/plan-6.3-harness-versions.md:82`). |
| `06-identity` | Holds the research on what a plugin can put in Orca (`research/orca-surfaces.md`, `orca-chat-chip.md`). Nothing on bot folders. |
| `11-deferred-platform` (not started) | Lists session profiles on Windows and macOS among the deferred items. |
| `24-one-command-update` | Writes the project paths as `~/...` and handles every place that names the engine's folder (`context.md:49`, `:66`). |

**Heals.** None of the six (`01-engine-backlog` to `06-repair-docs-faults`) has an item on bot folders or on settings in a worktree, by a search of their files for the words `bot`, `bots` and `settings.local` (one match, about bot chats in another tool's plan).

**Issues.** Searched in both repositories, all states: `worktree`, `bot`, `settings.local`, `folder`, `inherit`, `catch-all`, `session profile`. `bot` and `catch-all` match no issue in either. No issue, open or closed, asks for settings in a worktree or for a bot's folder. Related:

| Issue | State | Relation |
|---|---|---|
| plasma #453 "Show each session's forge profile natively in Orca (and pick it there)" | open | "A session Orca starts itself (a chat, a worker) shows nothing"; asks that "Starting a chat in Orca can pick a profile". The source of truth "stays forge's profile definitions". |
| plasma #530 "[to place] See and change a project's setup from Orca" | open | A panel per project. "It uses Orca's own panels". |
| plasma #575 "Settings that do nothing: remove them" | open | Removes project fields. A new field goes the other way. |
| plasma #528 "[to place] Move the consent window out of the engine, as a forge plugin" | open | "Other parts that serve one use, such as fwx, are plugins with a repository of their own." |
| plasma #501 "A shared project file has one project_path for every machine..." | closed (PR 517) | A folder elsewhere is reached with a link at `project_path`; the `projects here` row says so (`plasma/cli.py:1637-1647`). |
| plasma #461 "forge sync leaves .claude/settings.local.json.bak untracked in the project..." | closed | A written settings file must not dirty the tree. |
| apex #31 "[to place] One task, one thread in Orca" | open | "one task is one worktree, one issue and one pull request; agents that only read run inside that worktree". Changes how many worktrees need a setup. |
| apex #32 "[to place] fwx in Orca: what comes after the first sidebar" | open | "It never rebuilds what Orca already has". |

## 2. What is already decided

### What a project is

- "**One file per project.** `config/projects/<project>.claude.json`" (`durable/modes-design.md:130`). **Holds**: `lib.PROJECTS` (`plasma/lib.py:29`), read by `lib.projects()`.
- "**Which project a session belongs to** is decided by directory: `lib.resolve_project(path)` picks the deepest project whose `project_path` contains the directory" (`durable/modes-design.md:140`). **Holds** (`plasma/lib.py:1499-1503`), and `tests/test_lib.py:1396` has "deepest project wins".
- "forge is responsible for every project's agent setup (its profile, skills, workflows, tools and harness) and keeps it up to date" (`adr/0014-forge-owns-each-projects-agent-setup.md:3`). It speaks of projects only, not of folders of other tools.
- Every settings file is generated: "**Never hand-edit** `~/.claude.json` or a project's `.claude/settings.local.json`" (`durable/config-architecture.md:46`).

### Folders that are not repositories

- **Allowed, and already in use.** "Every project was a checkout until the ~/dev one, which is a plain directory holding the other projects" (`plasma/lib.py:1447-1448`). `ensure` of an ignore line then answers " (no repo, no gitignore)" (`plasma/lib.py:1451-1452`), and `plasma/ignoreblock.py:366` does the same.
- `plasma project add DIR` "adopts a folder as it is" (`docs/agent-guide.md:272`). For a folder with no repository it lists the repo kit under `missing` and goes on (`plasma/new.py:794`). A made project can skip git with `--no-git` (`plasma/cli.py:3060`).
- Against it stands a rule about nesting: "**One git repository per project**" and "`skills/new-project` makes every project its own repository" (`durable/config-architecture.md:318`, `:325`). The check behind it is narrower than the title: `nested_project_roots` FAILs only for a project **with skills of its own** inside **another project's repository** (`plasma/cli.py:155-185`). With no repository above, `root is None` and the row skips the folder (`plasma/cli.py:176-178`).

### The catch-all project

- "Neither does an unregistered repository nested inside a project's directory, e.g. a new repo under ~/dev, which the catch-all `dev` project would otherwise claim" (`plasma/lib.py:1490-1494`). So a plain subfolder **is** claimed and a repository is not. **Holds** (`tests/test_lib.py:1397-1400`).
- `instruction_files_skip` exists for it: "a machine's lists `dev`, all of ~/dev: it would repeat every other project" (`plasma/cli.py:304`). First listed as data in `durable/portable-design.md:76` (row 12).
- **What a project one level above a set of folders does not do.** The sync writes to `project_path` itself: `os.path.join(ppath, ".claude", "settings.local.json")` (`plasma/skills.py:491`), and the servers under the key of `project_path` (`plasma/mcp.py:1060`). Claude Code reads the local file "outside a git repository" from where it reads `.claude/settings.json`, "the session's primary working directory" (https://code.claude.com/docs/en/settings.md, "Where Claude Code keeps the local file in a git repository"). By those two texts, a session started in a plain subfolder resolves to the parent project and syncs it, yet does not read the file that was written. Not run here.

### User scope stays empty of servers

- "**User scope (`~/.claude.json` top-level `mcpServers`) stays EMPTY** (enforced 2026-06-11). Every server is project-assigned per-project; anything at user scope leaks into ALL projects" and "Give a project a server via its project, never user scope" (`durable/config-architecture.md:225-228`). **Holds**: `plasma/mcp.py:1061-1072` moves them out on each run and keeps a copy.
- Only a session of the project named `plasma` writes the user scope: `durable/portable-design.md:78` (row 14, "keep"). **Holds**: `return Scope({name} if name else set(), name == "plasma")` (`plasma/lib.py:1806`).
- "A PR that touches `hooks/` or user-scope settings is critical and the owner always merges it" (`adr/0011-hook-changes-are-merged-by-the-owner.md:3`).

### Worktrees belong to no project

- "A linked worktree belongs to no project: a session there must not write the main checkout's config" (`plasma/lib.py:1491-1492`); the same in `durable/modes-design.md:141-143`. **Holds** (`if linked: return None`, `plasma/lib.py:1496-1498`; two rows of `tests/test_lib.py:1398-1399`).
- The incident behind it: "every plasma or sibling-project session start rewrote all 19 projects -- hot-reloading another project's sessions -- and a session in a plasma worktree ran master's generators over all of them" (`plasma/lib.py:1814-1817`). The reason is about **writing**, not about what a worktree session may read.
- `may_write` has its own worktree rule, about the engine's checkout: "A linked worktree never does -- relink_skills run from one repointed all 176 skill links at it" (`plasma/lib.py:1664-1665`).
- **The two resolvers disagree on purpose.** `profiles.project_here`: "A linked worktree is its main checkout's project" (`plasma/profiles.py:317`). It serves `plasma start`, `list`, `config`, `new` and the shim (`plasma/launch.py:316`, `plasma/configure.py:83`, `plasma/shim.py:50`). It answers the question `durable/modes-design.md:459-460` had left open: "decide how a linked worktree (no project) gets a mode".

### How a worktree gets its settings

- The recorded fact: "(2.1.280) A session started in a linked worktree reads the main checkout's `.claude/settings.local.json`, and a `settings.local.json` inside the worktree adds on top. Project hooks therefore reach worktree sessions" (`durable/config-architecture.md:244`).
- **Claude Code's documentation limits it by system.** "In a worktree, it uses the file at the main checkout's root", with an exception: "**When the file stays with `.claude/settings.json` instead**: outside a git repository, when the repository root is your home directory, **on Windows**, or when the repository root or its `.git` or `.claude` entry isn't owned by your user" (https://code.claude.com/docs/en/settings.md). The worktrees page says the same of approvals: "On Windows and in the other cases ... the rule stays with that worktree" (https://code.claude.com/docs/en/worktrees.md, "What worktrees share with the main checkout").
- So the two sources disagree for Windows: line 244 names no system. apex carries the same unqualified claim: "read from a linked worktree too: Claude Code does" (`apex:lib/apex/execute/prepare.py:21`).
- `.worktreeinclude` copies git-ignored files into a new worktree, but only one "Claude Code creates with git" (worktrees page). Neither the engine nor apex uses it: the name is only in two research files of the paused phase 07.
- Non-goal of the profiles design: "No per-session isolation by worktree or by directory" (`durable/modes-design.md:333-334`).

### Session profiles: the existing way to give one session a setup

- "A session profile is the third case: a set of skills, plugins and MCP servers that holds for **one session** of a project" (`durable/config-architecture.md`, "Session profiles", line 691 on). It writes nothing in the project and passes `--settings` and `--mcp-config`. **Holds** (`plasma/launch.py`, `_flags`).
- It covers a worktree, through `project_here`, but not a plain `claude`: the default profile is "the project file as it is: no flags, no documents" (`plasma/launch.py`, `_flags`). A session Orca starts by itself does not pass through `plasma start` (issue #453).

### Common skills and plugins

- "**Every project is trimmed:** every project carries both `skills_keep` and `plugins_keep`" (`durable/config-architecture.md:306`). The trim lives in the project's `settings.local.json`; a folder that is no project gets no trim. In the code a project with neither field is legal and stays untrimmed (`docs/agent-guide.md:63`).
- `common_skills`, `common_permissions` and `common_env` reach every project outside `common_exclude`; `common_plugins` "**ignores `common_exclude`**" (`durable/config-architecture.md:334-338`, `:563`). **Holds**: `lib.common_skills_for` (`plasma/lib.py:120-127`). None has a notion of a group of projects; the nearest is a named set (`@SET`) in a project's `skill_keep.extras` row (`durable/portable-design.md:291`).
- "forge names no plugin: a plugin describes itself, a project lists it" (`adr/0023-forge-names-no-plugin.md:1`). **Holds**: `plugins` is a project field (`plasma/lib.py`, `PROJECT_FIELDS`), read from `plasma-plugin.json`.

### The write-deny rules

- Three layers (`docs/agent-guide.md`, section 6): `Edit` deny rules written "in every managed project but the one that is allowed to change them"; K4 in `hooks/guard_tool_use.py`, "on while `command_guard` is true for the project"; an OS sandbox. **Holds**: `plasma_deny` works per project and exempts the project `plasma` and a folder that does not exist (`plasma/sync.py:100-137`).
- `durable/command-guard-design.md:48-50`: "A project turns the guard on with `"command_guard": true`". Per project, "Claude Code only". The secret-read rules are separate and at user scope (`plasma/hooks.py:423`).
- `durable/command-guard-design.md:50` still lists the guarded projects of its own time. `plasma project add` now turns the guard on by default (`docs/agent-guide.md:272`).

### General decisions a new mechanism meets

- "Do not add a hook for an idea that a script or a rule in a workflow can carry" (`adr/0012-keep-hooks-lean.md:3`).
- "**Delete before simplifying**", "**One home for each thing**", and "Build nothing "just in case"" (`durable/philosophy.md`, Principles).
- "**Orca first, other harnesses after**" (`durable/philosophy.md:24`), and apex is "Not a replacement for Orca or the agent harness" (`durable/identity.md:16`).

## 3. History

**`resolve_project`.** The rule on worktrees is in the first public commit, with the same words: `be5a7690` (2026-10-14, `forge/lib.py:660`). `git log -L` shows five later commits on those lines; each changes naming or path comparison, none the rule. What came before is in a private history.

**Settings in the engine.** `git log -S` and `--grep` on `worktree`, `linked worktree`, `resolve_project` and `settings.local` find **no commit that wrote a project's setup into a worktree, and none that rejected it**. The near ones:

| Commit | What |
|---|---|
| `850fd443` (2026-11-04) | Writes `worktree.baseRef: "head"` into the project's file: "Without it a worktree starts from the fresh default, not the local HEAD". |
| `e8f47b5b` (2026-11-04) | Adds the main checkout to `additionalDirectories`, for agents that work in worktrees. |
| `cb7710d2` (2026-10-23) | The `project roots` row. An outer `off` beats an inner `on`, seen with `claude -p`. |
| `f45bb4b4`, `530051b7` (2026-11-17) | Session profiles. `project_here` arrives in the first. |
| `7b50ed1b` (2026-12-04) | Engine and apex refuse to write `settings.local.json` through a planted link. |
| `bbb39057` (2026-12-18) | `write_text` refuses the account's stores from a worktree. |
| `d7c26e06`, reverted by `f3e9e4da` (2026-10-25) | A `resolve_project` use dropped with the built-ins choice. Not about worktrees. |

**Why apex copies the main checkout's settings.** Introduced by `9730c8a7` (2026-11-25), "every agent an Orca worker", the commit of `adr/0007-wave-agents-run-as-orca-workers.md`. The reason given is **the cache setting, not missing settings**:

> "a worker is a top-level session and writes its cache at one hour without it; `worker-start` takes no `--env`, and the settings' `env` was seen to work" (`apex:lib/apex/execute/orca.py:28-32`)

The control of that commit says the same: "settings as they are: FAIL: the worker's settings write the cache at 5 minutes -> env has no FORCE_PROMPT_CACHING_5M". Nothing broke before it: workers were new that day. No commit found says that a worker lacked its hooks or skills without the copy. The copy then grew:

- `8a637511` (2026-11-25): mode 0600, since the file holds resolved values.
- `021de320` (2026-12-06): a private write on Windows, and `/` in the `info/exclude` line.
- `08e93f5b` (2026-12-13, PR 411): the worktree itself comes from Orca when `orca` is on PATH, git otherwise.
- `03a3b9ce` (2026-12-14): a review role gets a leaner copy, because "Every worker started at about 45k tokens".

Today it always does four things: the copy with changes, a marker in the git dir, a line in the shared `info/exclude`, and a refusal to write through a link (`apex:lib/apex/execute/orca.py:492-558`). Two callers: a wave's worker (`apex:lib/apex/execute/run.py:903`) and a plan or review seat (`apex:lib/apex/commands/worktree.py:155`). A worktree that Orca or a person makes outside apex passes through neither.

## 4. How plasma registers itself

- **`plasma init` writes one project by itself: the engine's checkout.** `project.update(project="plasma", project_path=lib.portable(lib.ROOT), writes_tracked_files=False)`, kept when the file exists (`plasma/cli.py:2664-2665`). This is the only project plasma makes unasked. The name matters: `session_scope` and `PLASMA_PROJECT` (`plasma/sync.py:53`) read it.
- **The stack is not registered by init.** It can be a project like any other: `<STACK>` is a token for `project_path` (`plasma/lib.py:193`) and `plasma_deny` leaves the stack writable for the project whose folder it is (`plasma/sync.py:114`). It is a folder of configuration and skills, a repository only when the person makes it one.
- **`toolchain.py` registers nothing.** A search for `project_path` in it finds no match; `may_write` is its one link to projects.
- **Precedents, then:**
  - not a repository of code: the stack;
  - not a repository at all: the `~/dev` one, with `writes_tracked_files` and the ignore steps already handling it;
  - made by plasma itself: the engine's own.
  - **None** is found by looking at what another tool put on the disk: every project other than `plasma` comes from `plasma project add` or a hand-written file.
- **Limits a generated project would meet.** The name is lowercase kebab-case (`KEBAB`, `plasma/new.py:41`, `:611`); one folder is one project ("is already registered as the project", `plasma/new.py:633-635`); a project whose folder is gone stays as a SKIP in `projects here` until someone removes its file (`plasma/cli.py:1637-1647`). The project files are in the stack, which is shared between machines and pushed.

## 5. What the integrations rule asks

> "Code that touches one reads `lib.on("<name>")`; with the integration off, plasma writes none of its files and removes only the entries it wrote itself (matched by exact command). A new feature that depends on an external tool needs a switch, a SKIP line for the off state, and a FAIL naming the fix for on-but-broken." (`AGENTS.md:106-109`)

- `lib.on` is true only for the JSON `true`; an unknown name is a `ValueError` (`plasma/lib.py:104-117`). `LINUX_ONLY_INTEGRATIONS` turns one off on other systems (`plasma/lib.py:45`).
- **There is no `orca` switch today.** What touches Orca asks for the program instead: `orca leftovers` is a SKIP with "orca is not on PATH" and a FAIL when Orca lists no worktree at all (`plasma/cli.py:1903-1920`); `plasma prune` exits 77 without `orca` or `gh` (`prune_worktrees.py`, docstring). Neither writes a setup file, so no off state had to be cleaned.
- No engine code reads or writes `~/.orca`. It appears only in tests of coexistence, as the path of Orca's own hook rows (`tests/test_orca_coexist.py:4`, `:50`). README promises "Plasma takes out only the hook rows and servers it wrote, matched by exact command, so Orca's own hook" rows stay (`README.md:406`).
- A new doctor row also needs a `### doctor: <row>` section in `docs/agent-guide.md`, and a new project field a row in `lib.PROJECT_FIELDS` (`AGENTS.md`, "Where things go").
- A feature that is only a project file with a path needs no switch by this text: it does not depend on Orca running. The text does not discuss that case.

## Flow

1. A session starts. The user-scope hook runs `plasma session-start` with `CLAUDE_PROJECT_DIR`.
2. `resolve_project` answers: a project, or `None` for a linked worktree, for an unregistered repository, and for a folder under no project.
3. With a project that is not frozen, each step of `SYNC` runs for it and writes `<project_path>/.claude/settings.local.json` and its key in `~/.claude.json`. With `None`, nothing is written.
4. Claude Code reads the local file: from the session's folder outside a repository; from the main checkout's root in a repository or a worktree, except on Windows, where it stays with the session's folder.
5. An apex worker is the exception: `prepare_worker` has put a copy in the worktree before the session starts.

## Files read

Engine: `plasma/lib.py`, `cli.py`, `sync.py`, `skills.py`, `mcp.py`, `new.py`, `profiles.py`, `launch.py`, `shim.py`, `hooks.py`, `ignoreblock.py`, `toolchain.py` (by search, the named parts read); `scripts/maintenance/prune_worktrees.py` (docstring); `tests/test_lib.py`, `tests/test_orca_coexist.py`; `docs/agent-guide.md`, `docs/harness-facts.md` (by search); `AGENTS.md`, `README.md`; `examples/plasma.json`.
Documents: `durable/config-architecture.md`, `portable-design.md`, `modes-design.md`, `command-guard-design.md`, `philosophy.md`; the ADRs 0002, 0007, 0010, 0012, 0014, 0023, 0030 whole and the others by search; `project.md`; `milestones/v2/milestone.md`; the contexts of phases 11 and 24; `plan-5.3-factory-entry.md`.
apex: `lib/apex/execute/orca.py`, `prepare.py`, `run.py`, `commands/worktree.py`, `docs/agent-guide.md`, `tests/test_worker_settings_link.py` (by search).
Web: https://code.claude.com/docs/en/settings.md, https://code.claude.com/docs/en/worktrees.md. GitHub: the issues and pull requests named above.

## Limits

- Inputs: a folder, the project files of the stack, and Claude Code's own rule for where it reads each file.
- Outputs: the two generated files per project, and the user scope for the `plasma` project only.
- Not covered here: what Orca writes in a bot's folder, how Orca starts a bot, and how Claude Code finds skills, instructions and servers in a folder without a repository.

## Unproven

- **The Windows exception was read, not run.** No session was started in a worktree on either system. `durable/config-architecture.md:244` does not say on which system it was measured.
- That a session in a plain subfolder does not read the parent project's file: from the documentation and the generator's code, not run.
- `cb7710d2` measured an outer project's settings applying in a nested folder **inside one repository**. Not checked without a repository.
- could not look at the research on the worktree guard (`research/21-para-forge/04-guarda-de-worktrees.md`) or `docs/archive/unify-plan.md`: they are in the private data history, not in this repository or the stack folder.
- could not look at the documents of phase 16 (Orca worktrees by default): the folder is not in `apex-docs`, nor in the tree before the documents left the default branch. A rejection of worktree setup could be written there.
- could not look at history before `be5a7690`: it is the first public commit. When `resolve_project` first refused a worktree is not known.
- apex's commits were read in plasma's history, up to the move to its own repository. Changes to `prepare_worker` made after that were seen only as the installed code, which has no git history.
- Issue searches use GitHub's own matching, at most 60 results for each word; private issues in the stack's repository were not searched.
