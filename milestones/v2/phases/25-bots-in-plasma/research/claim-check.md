# Claim check of context.md

Read at engine commit `712956f7` (master; the building folder and the clean copy this machine runs are both at it), apex at its `origin/master` `0da5b10` (the installed copy is `086e345b`; `lib/apex/execute/orca.py` is the same in both), and these documents at `f7b8d6a1`.
Paths without a prefix are the engine's; `apex:` is apex's repository; `adr/`, `durable/`, `milestones/` are this branch. `ctx:N` is a line of `context.md`.
Nothing was run in a toy world: what a sync would write is read from the code. The trials are quoted, not repeated.

Verdicts: **held**, **false**, **unproven**, **contradicted** (the code or a document says otherwise today), **to build** (what will be made; no code yet).

**One fact the context does not have: this machine already runs from two copies.** The session-start row and the guard start from `~/.plasma/engine`; the folder Plasma is built in is a plain project folder now. `milestones/v2/phases/24-one-command-update/status.md` still says "No real machine was moved". It changes ctx:9, ctx:19 and ctx:36 below.

## 1. The claims

### Contradicted and unproven

| ctx | Claim | Verdict | Evidence |
|---|---|---|---|
| 19 | "A bot does not edit Plasma or the stack itself, the one that leads work included" | **contradicted** for Plasma on that day (the bots file has a rule for it now), held for the stack within the limits the guide names | The deny rules name the stack, the machine folder and the engine the machine runs (`plasma/sync.py:107-118`). With two copies the folder Plasma is built in is none of them: another project's generated file here holds `Edit` rules for `~/stack` and `~/.plasma` only. The guide says it: "shell writes into it pass, its `hooks/` included, and sessions of other projects may edit it" (`docs/agent-guide.md:361`). So the bots file has to name the building folder itself. What the shell guard does not see is in section 6 of the guide |
| 26 | "The common tables (allow rules, environment, skills) do not reach a bots file" | **contradicted** | `_apply_common` adds `common_permissions` and `common_env` to every project file that is not in `common_exclude`, whatever else it holds (`plasma/skills.py:1295`, `:1312-1333`). Only the skills need a keep list (`:1302-1310`). Here that is 22 allow rules and 2 variables, and `common_exclude` is empty. It needs a line of code, or the file's name in `common_exclude` (data) |
| 13 | "A user without Orca sees nothing of this" | **contradicted** by ctx:34 | "in each project's main checkout, on Windows": a Windows user without Orca gets a new `.worktreeinclude` and a new `info/exclude` line in every project. The file is not Orca's alone: Claude Code reads it for the worktrees it makes itself (`research/context-orca-and-claude.md`, "Claude Code: other ways to give settings") |
| 10 | "An agent that starts in a new worktree of a project has that project's setup when it starts, on every system" | **contradicted** for one kind of project, **unproven** on Linux and macOS | A workspace project (`repos`) has its worktrees made from the nested repositories, and plasma writes only at `project_path` (`plasma/lib.py:456-458`, `plasma/skills.py:490-491`): their main checkouts have no file to copy or to read, on any system. Two project files here use `repos`. Linux and macOS: documentation only, `research/trials.md:18` "not run here" |
| 17 | The bot that leads the lanes may merge a critical pull request after the owner's yes; "for every other agent the rule stays" | **contradicted** by three ADRs, and **unproven** as a standing rule | `adr/0011-hook-changes-are-merged-by-the-owner.md:3` "the owner always merges it [...] the per-session delegation is over", `:5` "its merge is never delegated"; `adr/0016-engine-changes-land-by-pull-request.md:3` "a critical [...] PR is the owner's, never `--admin`"; `adr/0025-merging-by-severity-armed-by-fwx.md:4-6`. The quote is the same sentence that answered the build question (ctx:16, `audit.tsv`); `premortem.md` asks about it too. Section 2 |
| 18 | "cache-tax is on for the bots and for the chats that lead work in the projects he chooses, not on the whole computer" | first half **to build**, second half **contradicted** today | cache-tax is in `common_plugins`, which goes to every project with `plugins_keep` and has no exclude (`plasma/skills.py:1278-1289`): 19 of the 21 project files, for every chat of those projects, not only the ones that lead. No opt-out row names it. The setting is per project; nothing in plasma knows which chat leads |
| 12 | "uninstall leaves the folder as Orca made it" | **contradicted** by today's code, to build | Section 4: the guard entry stays in every bot's folder in two of three cases |
| 36 | "The real bots folders get the setup only from the installed version, after the merge" | **contradicted** by the order of the two pull requests | An engine that does not know `type` prints one note and goes on (`plasma/sync.py:278-280`, `plasma/lib.py:625-637`). If the stack's file is there first, the next bot chat syncs it as an ordinary project (section 4). The stack may land only after the engine is merged **and** `plasma update` has run, on each machine that shares it |
| 30 | "A chat that is open when the setup arrives gets the guard at once" | **unproven** | The trial wrote the file while a chat was starting (`research/trials.md:21-28`); an already open chat was not tried. The documentation says so |
| 30 | "In the very first chat of a new bot folder the guard comes about a second after the start" | **unproven** for plasma's own hook | The trial's hook only wrote a file. The real one takes a lock of up to 20 s and runs two generators one after the other (`plasma/cli.py:2282-2285`). "About a second" is a lower bound |
| 30 | "and cache-tax in its next chat" | held for a new chat, **unproven** for one that is resumed | `research/trials.md:28` opened a new chat. The session-start row runs on `startup` only (`plasma/hooks.py:101-104`), so a resumed chat does not sync either |
| 28 | "Whether a bot asks is set in Orca, its one home [...] Nothing is built for it" | **unproven** | `research/council-2.md`: "Orca's own per-bot setting makes chats and automations ask: **not checked**". The proven other way is `permissions.disableBypassPermissionsMode` (`research/trials.md:51`); plasma never takes that key out again once written (`plasma/skills.py:633-636`, `:765-769`) |
| 12 | "Nothing that Orca writes in a bot's folder is changed" | held by the design, **unproven** the other way round | plasma would write only `.claude/settings.local.json` and its `.bak`. That Orca leaves the file alone is read from its source, not seen over days (`research/council-1.md`) |
| 31 | "A worker that a bot starts in a project's worktree gets the project's setup, not the bot's" | held on Windows, **unproven** elsewhere | `research/trials.md:67-70`. A worker started with `--worktree current` is in the bot's folder and gets the bot's |
| 6, 16-20 | The owner's quotes | not checkable here | The chat is not in the repository |

No claim was plainly false.

### Held

| ctx | Claim | Evidence |
|---|---|---|
| 11 | The deepest project wins | `plasma/lib.py:1499-1503`, `tests/test_lib.py:1396`. It decides which project a **session** belongs to. A writer that walks the folders below does not ask it: it has to skip a folder that is another project's (section 5) |
| 13 | The engine does not know the word Orca for it | Nothing in `plasma/`, `hooks/`, `scripts/` names a bot's folder. Orca is in the engine for other things (`plasma/cli.py:1903`, `scripts/maintenance/prune_worktrees.py`) |
| 24 | `"type": "bots"` is free | `PROJECT_FIELDS` has no `type` (`plasma/lib.py:399-464`) |
| 25 | "never the exemption of Plasma's own project" | The exemption goes by the name `plasma` or by the engine's folder (`plasma/sync.py:109`), and so does the user scope by the name (`plasma/lib.py:1806`). The file may not be called `plasma` |
| 26 | `plugins` only adds; a keep list switches the others off | `plasma/skills.py:532-540` against `:547-552`; `plugins.merge` adds no `skills_keep` to an untrimmed project (`plasma/plugins.py:267`, `:274`). cache-tax brings no settings file, no ignore block and no rules |
| 27 | "the server step would set each folder's servers to an empty list" | `plasma/mcp.py:1086-1094` |
| 32 | MCP servers of bots stay with Orca | No engine code reads `~/.orca`. Consistent with "User scope stays EMPTY" (`durable/config-architecture.md:225-228`) |
| 33 | The skill list costs the same either way | `research/trials.md:34-37` |
| 34 | Orca copies the file into a new worktree before the agent starts | `research/trials.md:67-71`: Windows, Orca 1.4.313, a throwaway repository. Neither the engine nor apex has code on `.worktreeinclude` today (searched, no match) |
| 34 | The copy is kept out of git | `write_settings_local` puts `/.claude/settings.local.json*` in the common `info/exclude` (`plasma/skills.py:798-801`, `plasma/lib.py:1387-1398`), which covers every worktree. Not when the main checkout's `.gitignore` already covers it (`plasma/lib.py:1463-1464`): then a worktree on an older base without that line shows the copy as untracked |
| 27, 29 | Doctor and uninstall do not look in the folders below today | `plasma/cli.py:635`, `plasma/adapters/claude.py:118-123`, `plasma/uninstall.py:257`, `:443-446` |
| 37 | Nothing about one machine in what is published | `AGENTS.md` rule 5, `plasma lint` |
| 41 | Surface `security` | `plasma/lib.py` is critical, `sync.py`, `skills.py`, `cli.py`, `uninstall.py`, `scripts/maintenance/**`, `examples/**` high (`.github/tags.json`). The pull request of this phase is itself a critical one |

### To build

ctx:9, 24, 25, 27, 29, 34 (the line, its claim, its removal), 35, 38: no code contradicts them. One meets a rule: "at most one line of Plasma's own" in a `.worktreeinclude` that git tracks goes against `writes_tracked_files: false`, "plasma must never write a file git tracks in this project" (`plasma/lib.py:1356-1361`), and a tracked file plasma changes leaves the main checkout dirty, which `apex verify` refuses (`plasma/skills.py:794-797`). None of the 12 project folders on this machine has a `.worktreeinclude` today.

## 2. Where the merge rule is written

The rule has three wordings: a critical pull request is the owner's; agents do not merge; no admin bypass.

### Plasma

| Where | Words |
|---|---|
| `AGENTS.md:166` | "critical \| as high, one seat with the security lens \| never: pending "owner merges" \| the owner merges" |
| `AGENTS.md:168-170` | "Agents do not merge: the wave close arms the PR [...] A critical PR, one under `owner_merges` in the catalogue and one with a `review` label wait for the owner." |
| `AGENTS.md:177-178` | "A critical PR is merged by the owner, only through a PR; agents never use the admin bypass (`gh pr merge --admin` is denied)." |
| `CONTRIBUTING.md:40-41` | "a change to the hooks, the workflows or the review gate waits for the owner." |
| `.github/tags.json:3`, `:17` | "critical waits for the owner's merge"; "holds may_write and the secrets writer: the owner merges it" |
| `adr/0011-hook-changes-are-merged-by-the-owner.md:1`, `:3`, `:5` | "is merged by the owner"; "the owner always merges it"; "its merge is never delegated" |
| `adr/0016-engine-changes-land-by-pull-request.md:3` | "a critical or `review`-labelled PR is the owner's, never `--admin` (the bypass is his, only through a PR)". Its "An agent merges a low, medium or high PR with `gh pr merge N --merge`" is already older than `AGENTS.md:168` and ADR 0025 |
| `adr/0025-merging-by-severity-armed-by-fwx.md:4-6`, `:10` | "in which case the owner merges it"; "never arms a PR the owner must merge"; rejected: "an agent merging by hand on green" |
| `apps/webpage/src/content/docs/plasma/protect-a-repository.md:92`, `:98`, `:100` | "critical [...] You"; "GitHub waits for you, and no agent can complete the merge."; "open the pull request on GitHub and merge it even though `Review gate` is not green" |
| `apps/webpage/src/library/text/table-four.md:6` | "critical \| [...] \| you" |
| `milestones/v2/phases/23-plasma-on-a-mac/context.md:36`, `24-one-command-update/context.md:55` | "it is critical and the owner merges it" (closed phases: history) |

### apex

| Where | Words |
|---|---|
| `apex:docs/agent-guide.md:414`, `:416` | "never: pending "owner merges" \| the owner merges" |
| `apex:docs/agent-guide.md:436`, `:440` | "**Arming.** Agents do not merge."; "It never uses `--admin`." |
| `apex:docs/agent-guide.md:762`, `:764` | "one that says `owner merges` waits for the owner by design"; "Never use the admin bypass." |
| `apex:docs/agent-guide.md:524-525` | the sidebar's merge, pressed by the owner, "adds `--admin` only where the gate holds the PR for the owner" |
| `apex:docs/agent-guide.md:689`, `:694` | exit 3 "the owner's move"; "the owner merges" |
| `apex:AGENTS.md:47` | "`gate/` and `.github/` are `critical` and wait for the owner." |
| `apex:CONTRIBUTING.md:39` | "Agents do not merge their own pull requests." |
| `apex:README.md:118` | "Critical: two reviewers and one for security, and you merge it yourself." |
| `apex:.github/tags.json:3`, `apex:.github/workflows/review-gate.yml:4` | "critical waits for the owner's merge"; "critical or `review`-labelled never (pending, "owner merges"" |
| `apex:permissions.json:39-51` | `owner_only`: `Bash(gh pr merge` and `Bash(git merge`, "merging is the owner's". Read by the lint only: no deny rule comes from it (`_doc`, line 2) |
| `apex:gate/review_gate.py:21-22`, `:74` | "never passes here: pending, "owner merges", and the owner's merge is what releases it" |
| `apex:lib/apex/core/arm.py:10-20`, `:113-118` | "not armed: owner merges"; "Never `--admin`." |
| `apex:lib/apex/core/tags.py:11`, `:102-104`; `lib/apex/commands/tags.py:32`; `lib/apex/commands/pr.py:23`, `:300-301`, `:344`; `lib/apex/commands/panel.py:212-214` | the same rule in code: "owner's move: the gate says owner merges" |
| `apex:skills/execute/references/executing.md:11`, `apex:skills/factory-issue/SKILL.md:14` | "waits for the owner's merge" |
| `apex:skills/execute/references/closing.md:11` | "merging into the default branch is his" (a repository with no `origin`) |
| `apex:apps/webpage/src/content/docs/apex/`: `what-the-gate-lets-through.md:19`, `:69`, `:81`, `:114`; `what-apex-is.md:50`; `commands.md:164`; `your-first-piece-of-work.md:108`; `when-something-breaks.md:34` | "You"; "Read the change and merge it on GitHub"; "you merge it yourself" |
| Tests that hold it: `apex:tests/test_tags_arm.py:244`, `test_panel.py:155-170`, `test_pr.py:279`, `test_review_gate.py:158` | "no call of any case used --admin" |

Two global skills of the owner say it too.

### What enforces it

- Which rules deny it on one machine is that machine's own setup, and is not repeated here. A deny in the bots file would bind the lead as well: one file for all bots cannot tell one from another.
- **`--admin` skips every required check, not only the gate** (`apex:lib/apex/commands/panel.py:214`: "the admin bypass would also skip what is still owed"). "With every other check green and the reviews done" has no program behind it for an agent. apex works out exactly that as `can_merge`, for the sidebar (`_pr_view` in `apex:lib/apex/commands/panel.py`), and pins the head with `--match-head-commit` (`apex:orca/src/worker.ts:223`).
- GitHub cannot tell them apart: agents act with the owner's login, and the ruleset gives the bypass to the repository role (`plasma/guard.py:365`, `:499-500`; `durable/repo-template-design.md:229-230`).

## 3. A worktree that already holds a copied settings file

### prepare_worker (`apex:lib/apex/execute/orca.py:492-543`)

1. It reads the **main checkout's** file (`:496`), never the one in the worktree. A missing main file counts as `{}`.
2. It adds its own: `env.FORCE_PROMPT_CACHING_5M`, the unused tools in `permissions.deny`, `disableBundledSkills`; for a review role the lean form (`:506-515`).
3. The copy that is there is **replaced whole**, with no look at its content: `write_private` writes a temporary file and renames it over (`:528`). Same source, so the project's part is the same; anything written by hand in the worktree goes.
4. It refuses, "NOT written: it resolves to", only when the file or `.claude` is a link that leads elsewhere (`:516-519`). A plain copy, which is what the trial saw, passes. A link (Orca's own "shared paths" setting makes links) stops the worker.
5. It adds `.claude/settings.local.json` to the common `info/exclude` when no line is exactly that (`:538-540`). Plasma's line is `/.claude/settings.local.json*`, so both stand. This one also covers the older base of section 1.

Order: Orca makes the worktree and copies, apex prepares, the worker starts (`apex:lib/apex/execute/run.py:903`; `lib/apex/commands/worktree.py:155`). So the phase changes nothing for a wave's worker or a review seat.

**It does change the phase worktree.** `apex worktree phase` calls `worktree_create` and not `prepare_worker` (`apex:lib/apex/commands/worktree.py:83`). On Windows such a worktree has no settings today and would have the project's.

Without `orca` on PATH apex uses `git worktree add` (`apex:lib/apex/execute/spawn.py:34`), which copies nothing; `prepare_worker` still writes the file for apex's own workers.

`apex:lib/apex/execute/prepare.py:21` and `durable/config-architecture.md:244` say that a linked worktree reads the main checkout's file, naming no system. On Windows that is not so (`research/trials.md:12`). `_base_ref` reads the main file itself (`prepare.py:233-235`), so its answer stays right.

### plasma prune (`scripts/maintenance/prune_worktrees.py`)

- The copy does not hold a worktree back: an ignored `.claude/settings.local.json` at the top is on the allowlist (`:87`, `:193`; `tests/test_prune_worktrees.py:322`). It goes with the folder.
- The comment there, "generated per worktree by the worktree guard" (`:87`), is wrong: that hook writes no such file (searched).
- It **does** hold the worktree back when git does not ignore the copy ("uncommitted changes", `:217`: the older base), when a `.bak` came along (so the line must name the one file, not `settings.local.json*`), and when the project is a subfolder of its repository (`sub/.claude/...` is not the allowed path).
- The `orca leftovers` row counts by the same script (`plasma/cli.py:1870-1903`).

### What a copy does after that

- **It is never refreshed or taken out.** A session in a worktree resolves to no project (`plasma/lib.py:1496-1498`), the record knows only the main file, and `plasma uninstall` looks at the record and the project folders. Its hooks name the engine's folder of the day it was copied. After an uninstall, or when the engine's folder changes (the move to two copies, or its undo), the guard's script may be gone, and then every call in that worktree is refused (`research/council-1.md`: "A hook whose script is missing blocks the call", held).
- **It can hold resolved secrets** from `env` (`plasma/skills.py:493-502`). Plasma writes the original for the user alone, and apex its copy. Orca's copy on Windows, looked at after the run: only the account, the system and the administrators can read it, by the folder's own rights.
- **New behaviour on Windows:** the worktree guard, the command guard and the refusal of the PowerShell tool reach worktree sessions there for the first time, apart from apex's own workers. Five project files have a `worktree_guard`, nine a `command_guard`.

## 4. A bots file in each step

"Today" is what the code does with a file whose `project_path` is the folder that holds the bots, no repository, with `command_guard` and cache-tax in `plugins`. "Below" is what changes when the setup is written into each folder directly below.

| Step | Today | Below |
|---|---|---|
| **Load** (`lib.projects`, `World.claude_projects`) | Passes. `type` is a note (`plasma/sync.py:278-280`) and a WARN in `doctor NAME` (`plasma/cli.py:2070-2073`). `command_guard` needs `project` (`plasma/lib.py:746-748`). The common tables join (section 1) | `type` needs a row in `PROJECT_FIELDS` and its values in `PROJECT_CHOICES` (`plasma/lib.py:657`), and a refusal of the fields a bots file may not have: `servers`, `env`, `repos`, `shared`, `production`, `default_branch_protected`, and above all `worktree_guard`, whose hook raises "is in no git checkout" on each call (`hooks/worktree_guard.py:271-273`) |
| **Settings** (`skills.write_settings_local`) | One file, in the parent, which no chat reads (`research/trials.md:14`). **Every bot is without a guard and `doctor` is green**, since its rows look at that same file | The writer and what feeds it take the folder from `prof["project_path"]` (`plasma/skills.py:490`, `:789`, `:800`; `plasma/sync.py:108`, `:185`, `:191`): a copy of the project for each folder serves them all |
| **Servers** (`ClaudeJson.project`) | Writes an empty list under the parent's key (`plasma/mcp.py:1086-1094`) | Must not run. It is called **before** the settings writer, in the same function (`plasma/adapters/claude.py:65`), and an old key is cleaned only from inside it (`plasma/mcp.py:1095`) |
| **Plugin steps** (`plugins.write`, `plasma/plugins.py:626-651`) | cache-tax: no `.claude/<plugin>.json`, no ignore block; it registers the marketplace, looks for an old block to drop and drops stale files in the parent. apex would get `.claude/apex.json` in the parent, `main_checkout` that folder and `default_branch` null (`:374-391`), and no ignore block (no repository) | The marketplace step must still run once: without it `enabledPlugins` names a plugin Claude Code does not know. `_drop_stale` looks at one folder (`:606`), so a plugin with a settings file would leave its file in each bot when it is unlisted: refuse such a plugin in a bots file, or look below |
| **Codex** | `codex` on: nothing in the parent, which has no skills. Off: takes out what it wrote | In a bot's folder `.agents/skills` is a link, so `_mirror` prints a `!` line and every sync exits 1 (`plasma/skills.py:1083-1086`). Skip `sync_project` and `off_project` |
| **Antigravity** | `agy` on: writes the parent's `.agents` server file with no server in it (`plasma/adapters/agy.py:609-621`) | The same in each folder, unless skipped |
| **System document** | **A step of its own**, `scripts/sync/sync_system_doc.py`, which goes over the project files itself (`:419-439`) and does not pass through `plasma/sync.py`. Without `writes_tracked_files: false` it writes `.claude/AGENT-SYSTEM.md` and an `AGENTS.md` with the pointer into the parent (`:462-478`); with it, nothing | "Written by the Claude settings writer alone" (ctx:27) needs a skip here as well |
| **Session start** | `resolve_project` gives the bots file for the parent, every bot and every plain folder below (`plasma/lib.py:1499-1508`); None for a repository or a linked worktree inside a bot's folder. Then both steps run, scoped to that one file (`plasma/cli.py:2276-2295`) | Each new chat of any bot goes over **all** the folders, under the lock. A file that did not change is not written. `startup` only |
| **Doctor: guard rows** | `guard NAME` and `powershell deny` read the parent's file (`plasma/cli.py:632-669`, `plasma/adapters/claude.py:118-133`) | Both turn FAIL the day the parent has no file, until they learn the folders. The guard row starts the hook twice for each folder |
| **Doctor: other rows** | `instruction files` walks three levels down and reads every bot's `AGENTS.md` and `CLAUDE.md` (`plasma/cli.py:298-316`), unless `instruction_files_skip` names the file. `memory` WARNs "has no memory backend" (`scripts/sync/memory_doctor.py:282-290`), silenced in `config/memory-known-empty.json`. `skill refs`, `skill names`, `project roots`, `agents md` and `long paths` look at the parent alone: no failure, and nothing seen of the bots. `pr guard`, `framework *`, `worktree guard`: not asked for | `generated` (`plasma/cli.py:2040-2057`) follows the dry-run, so it covers the folders once the sync prints a line for each |
| **`owned`** | Counts files that are gone and stays PASS (`plasma/cli.py:1289-1311`) | Each deleted bot leaves its claims for ever |
| **Consent window** | Reads every project file itself (`hooks/consent_guard.py:677-698`). A file with no `project_path` string **refuses every call on a machine** where the window is on (Linux). A bot's folder resolves to the bots file, which has no `production`: never asked | The bots file must keep a plain `project_path`, `~/...` or absolute. Nothing else to do |
| **The guard's own config** | `~/stack/config/guard/<project>.json`, by the name in the command (`hooks/guard_tool_use.py:1228-1239`); no file is fine | The same for every folder. Its relative paths go by the chat's folder (`:1270`) |

### Uninstall (`plasma/uninstall.py`)

The guard entry is no claim: it is found "by construction", in the project folders only (`:443-446`, `:479-508`; `_own_guard`, `plasma/skills.py:241-251`, claims nothing). So, with settings in the folders below:

| Run | Claims (deny rules, plugin row, `.bak`) | Guard entry in each bot |
|---|---|---|
| `uninstall NAME`, file kept with `frozen: true` | taken out: they lie under the parent (`:314`) | **stays**: only the parent is looked at (`:257`) |
| `uninstall NAME`, file deleted | taken out | taken out: the folders come from the record (`:251-255`) |
| `uninstall` of everything | taken out | **stays** (`:259`). Once the person deletes the engine's folder, as the command's last line tells them, every call of every bot is refused |

- A bot deleted in Orca: with the project file deleted, its folder comes from the record, is not there, and the run exits 1 naming it (`_unreached`, `:644-655`).
- A `settings.local.json` left empty is deleted (`:211-215`). A file that was there before stays, without plasma's part.
- `.worktreeinclude`: the record has a kind for a line in a text file (`owned.is_line`, `plasma/owned.py:166`), but `claim_ignore_line` knows only the `.gitignore` and the `info/exclude` (`:323`). `Scope._takes` would find such a claim by the project's folder (`:314`), and an emptied text file is deleted.

## 5. What the change touches that the context does not name

**Rules and ADRs**
- ADR 0011, 0016 and 0025 (section 2): the exception stands against all three until a new ADR replaces those sentences.
- ADR 0014, "forge is responsible for every project's agent setup"; bots are no project. `durable/modes-design.md:130`, `:140` ("One file per project") gains an exception.
- ADR 0028: keepwarm only in chats that lead. What cache-tax does in a bot's chat is its own behaviour.
- ADR 0023, "forge names no plugin": an engine example or comment that names cache-tax goes against it.
- ADR 0012 (no hook for what a script can carry): respected.
- `AGENTS.md` rule 2: on Windows the dry-run changes for **every** project by the `.worktreeinclude` line, and the pull request has to say so. Rule 4: how many folders were looked at, and what zero means (a machine whose bots folder is empty or not there). "Where things go": the field row, and a `### doctor:` section for a new row. "An orchestrator's scope": a change in apex's texts or in cache-tax is a pull request in its own repository.

**Behaviour**
- On Windows each bot **loses the PowerShell tool**: `tool_deny` goes to every managed folder (`plasma/sync.py:154-159`, `:183-185`), and the guard refuses the tool and other shells started from Bash (`hooks/guard_tool_use.py:1175`).
- `premortem.md` says the lead can no longer write a phase's documents, because `.apex/` lies in the engine's folder. With two copies that does not hold: the folder Plasma is built in gets no rule (section 1, ctx:19). It holds on a machine that runs plasma from its building folder.
- "Every folder directly below" also takes a group chat's folder (`research/context-orca-and-claude.md`, "Files in a bot's folder"), hidden folders and links to elsewhere. A folder that is another project's has to be skipped, else both setups go into the same file in turn: nothing in `lib.projects()` or `sync._run` compares them.
- A bot that already has a settings file gets a `.bak` beside it: outside a repository `ensure_ignored` says yes (`plasma/lib.py:1451-1452`).

**Commands that take a project and would meet a bots file:** `plasma project add` (cannot make one: it writes an ordinary file), `plasma config` (offers servers, skills and plugins), `plasma start`, `list`, `new @NAME` and `run` in a bot's folder (`project_here`, `plasma/profiles.py:316-325`; `start` takes `project_path` as the folder, `plasma/launch.py:185`), `plasma metrics NAME` (the parent's transcript folder alone, `plasma/cli.py:2385-2395`), the shim (`plasma/shim.py:50`), completion.

**Readers that go over the project files on their own:** `hooks/consent_guard.py:681`, `hooks/worktree_guard.py`, `scripts/sync/sync_system_doc.py:178`, `scripts/dev/dryrun_cmp.py:69`, `scripts/maintenance/two_copies.py:81`, `:237` (it moves the machine by `sync --apply --all`: if the folders below do not follow, their guard names the old engine).

**Tests:** `test_lib.py`, `test_sync_agent_config.py`, `test_sync_fixture.py` (golden output), `test_plasma_write_deny.py`, `test_owned_settings_local.py`, `test_settings_local_bak.py`, `test_settings_local_ignored.py`, `test_uninstall.py`, `test_doctor.py` (stops with a KeyError on Windows, #556), `test_instruction_files.py`, `test_adapter_claude.py`, `test_prune_worktrees.py`, `test_two_copies.py`, `test_agent_guide.py` (fails without the guide's section), `test_portable_config.py`, `scripts/sync/test_sync_system_doc.py`. In apex: `test_worker_settings_link.py`, `test_worktree_cli.py`, `fake_orca.py`.

**Documents:** `docs/agent-guide.md` sections 2, 5 and 6 (`:78-84`, `:97-113`), `### plasma uninstall` and the doctor rows; `README.md:242`, `:406`, `:464`; the `_doc` of `examples/project.claude.json`; `apps/webpage/src/content/docs/plasma/`: `project-settings.md`, `projects-and-sync.md`, `the-guard.md`, `health-checks.md`, `uninstall.md`, `coding-agents.md`; `durable/config-architecture.md:244` (not so on Windows); `durable/command-guard-design.md:48-50`.

**Phases:** `07-factory` (paused; its plan adds an `orca` integration), `11-deferred-platform` (profiles off Linux, the other way to give one session a setup), `24-one-command-update` (closed; its `status.md` is behind on the move of this machine).

**Issues, plasma, open:** #453 and #530 (setup seen from Orca), #575 (takes fields out of the project file; this adds one), #528 (the consent window as a plugin), #556. **apex:** #31 (one task, one worktree). None asks for this phase. No pull request is open in either repository.

## Files read

Engine: `AGENTS.md`, `CONTRIBUTING.md`, `.github/tags.json`, `docs/agent-guide.md` (sections 5 to 8, the rest by search), `README.md` (by search), `examples/project.claude.json`; `plasma/`: `lib.py`, `sync.py`, `skills.py`, `mcp.py`, `plugins.py`, `owned.py`, `uninstall.py`, `cli.py`, `world.py`, `profiles.py`, `swap.py`, `hooks.py`, `adapters/claude.py`, `codex.py`, `agy.py` (the named parts); `scripts/sync/sync_system_doc.py`, `memory_doctor.py`, `verify_skill_refs.py`; `scripts/maintenance/prune_worktrees.py`; `hooks/guard_tool_use.py`, `consent_guard.py`, `worktree_guard.py`; `tests/test_lib.py`, `test_prune_worktrees.py` (parts); the website's pages by search.
apex: `lib/apex/execute/orca.py`, `run.py`, `prepare.py`, `guard.py`; `lib/apex/commands/worktree.py`, `panel.py`; `lib/apex/core/arm.py`; `docs/agent-guide.md`, `permissions.json`, `plasma-plugin.json`; the rest by search.
Documents: this phase's `context.md`, `premortem.md`, `research/*`; ADR 0004, 0011, 0012, 0014, 0016, 0021, 0023, 0025, 0028; `durable/*` by search; phase 24's `context.md`, `status.md` and `steps-for-two-machines.md`; `milestone.md`.
This machine: `config/plasma.json` and the project files of the stack, for field names and counts; the session-start row of the user settings; the deny list of two generated settings files. GitHub: the open issues and pull requests of both repositories.

## Unproven

- Nothing of section 4 was run. A toy world settles it: an ordinary file over two folders, then sync, doctor and the three uninstalls.
- That a missing guard script refuses every call: from council 1's check, not repeated.
- Whether Orca removes a worktree that holds the ignored copy without `--force` (apex never forces: `worktree_rm` in `orca.py`).
- Whether Orca 1.4.322 and later, which read `.worktreeinclude` as patterns, treat the one line the same.
- How long the real session start takes over many bots.
- `apex walk` makes its own worktrees (`apex:lib/apex/commands/walk.py:249`): not traced.
- could not look at the owner's chat, at Orca's setting for a bot, or at the bots' folders (left alone, as asked).
