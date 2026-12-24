# Modes: several toolsets inside one project (design input, not a plan)

Written 2026-10-23, from one session with the owner. **Nothing is built, decided or changed on the
machine.** This is the knowledge base for a *later* session that will plan the work, which is large:
it touches the project model, every generator, the hooks, the doctor, memory and the way Claude Code
is launched. Read it top to bottom before planning. Section 11 says how to start.

Claims carry a status, because the research was short and some of it came from subagents:

- **VERIFIED**: seen first-hand this session (a command run, a file read).
- **REPORTED**: a research subagent's finding, with its file:line or URL; not re-checked.
- **DOCS**: stated in Claude Code's documentation (code.claude.com/docs/en/), not run.
- **UNKNOWN**: nobody has checked. Section 8 lists what to test and how.

Working names: "mode" is the new thing inside a project (The owner says "profile"). In plasma today
"profile" already means the per-project file `config/profiles/<project>.claude.json`, so the name is
an open decision (section 8.7). This document says "mode" for the new concept and "profile" for today's file.

---

## 1. What the owner asked for, in his words

Cleaned of speech-to-text clutter (the dictation looped on one sentence for several paragraphs;
that loop is removed). Nothing is added or reinterpreted. Section 1.1 is the original idea,
1.2 what he added when answering the design questions.

### 1.1 The original idea

> I have a big new idea for plasma: a way to improve the system and make it more helpful for other
> people too.
>
> I have projects like Project-P and Project-A that need several different skill sets, depending on the
> task I'm doing. All the dev tasks in plasma are already nicely built, and the skill set we have for
> producing code is excellent. But in the future, for projects like Project-A, I want marketing skills
> and a marketing skill set: copywriting, editing, scripting, video editing, generating content for
> that same project.
>
> I'd like to change the skill set with a command in Claude, reload plugins and skills right after
> (like a hook), and get a completely different set of skills and plugins from the ones used for dev.
>
> That means multiple profiles per project, which is messy, so we have to think about how to
> present and store it. I don't want 300 individual profiles and then assign the ones that belong
> to the same project one by one. I want them inside a bigger object, a project, with the different
> profiles inside it. A Claude command, or a terminal command via plasma, would change the profile.
>
> This would standardize MCPs and skills across projects, so marketing skills and the like can be
> reused, while everything specific to one project stays in that project: its resources, the
> workflows of each product (like Detox). Plasma only handles skills, hooks, MCPs and that kind of thing.
>
> A possible problem: we have to check whether Claude can reload plugins, skills and everything
> else. Not even necessarily in the middle of a session, I don't think that would be used often.
> But we manage a huge number of plugins, so this has to be integrated with how we are solving the
> rest of plasma's problems.
>
> The point is to help people, in the future, isolate things per project and not need two folders
> for the same project, one for marketing only and one for the rest.
>
> I think memory will be really important in the future, so having the greatest possible context of
> a project is better. So: memory providers could classify or tag each memory as relevant only to
> code, only to marketing, and so on, and we filter. In code mode the memory shows only what is
> relevant to code plus the general things. The marketing mode uses the same memory bank, filtered
> to marketing-specific things (the workflows the user does, how things work inside) plus the
> general things that are always relevant to the project. I'd like to research whether that is
> possible with Hindsight, claude-mem-lite and the memory provider we will introduce in the future,
> MemPalace.

### 1.2 What he added while answering

> **MCP differences between modes.** Mostly the MCPs will change, I think. So we'll have to reload
> the session. If that could be done automatically, that would be great: I run a script, or call a
> skill, in the middle of a session; Claude closes that session, changes the profile, and launches
> me into either a new session or the last one, with the context of the session where I ran the
> command, but in the other profile.
>
> **How far to split.** We should specify to what extent we create different profiles. In project-P
> I'd have a profile for coding, but I'm not sure whether marketing and SEO should be another one.
> They are similar, but they need really different skills and MCPs. We should acknowledge that and
> be as systematic and intuitive as possible, with the profile definition inside the object of a
> project, and think about how everything is structured internally.
>
> **Concurrent sessions.** It would be nice to isolate them, but that would be a crazy amount of
> work. One requirement could be: only one session at a time per profile. For now we force all
> sessions of the same project to share the same profile. I agree.
>
> **Orchestration (an idea, not a build).** It would be really cool to have an orchestrator that
> easily starts agents in different profiles: one agent is a marketer, another is doing a UI
> mockup. Agent swarms and teams become more efficient when each works on its own task in the same
> project with a completely different skill set and MCPs. I'm not trying to build this; I'm
> exploring whether it can be done simply.
>
> **CLAUDE.md.** Different CLAUDE.md per mode may be going too far. CLAUDE.md should stay general
> for the whole project, so it is useful to every profile.
>
> **Status bar.** Now that Claude Code gives so much freedom with mods, a bar field that says which
> profile is loaded would be nice.
>
> **Marketing sets.** I don't have any marketing skills, plugins or open-source projects in mind
> right now. I'm building the foundations for what can be found later. Don't create any profiles
> or sets.
>
> **Why a document.** Plasma has grown a lot in two weeks. This is a complex system. We want to
> build this intentionally, knowing how each part moves on its own and how the change and
> migration would affect it. This document starts a separate session that gathers all of this to
> plan the move; it is too big for one session.

### 1.3 The requirements, distilled

Each stands on its own sentence so a planner can check a design against it.

1. A project holds several modes; modes are not separate top-level profiles.
2. A mode swaps skills, plugins, MCP servers (and their hooks/permissions where needed); a project's
   own workflows and resources stay in the project.
3. A mode definition such as "marketing" is written once and reused by many projects.
4. Switching is one command, from a terminal (via plasma) or from inside Claude.
5. A switch that changes MCP servers relaunches the session, resuming the conversation in the new mode.
6. Memory is one store per project, viewed through a mode filter plus the general memories.
7. `CLAUDE.md` stays one general file per project.
8. The active mode is visible in the status bar.
9. Concurrent sessions in one project must not corrupt each other (The owner accepts "same mode for all"
   as a fallback; section 4.1 shows a better option).
10. Orchestrators starting agents in other modes should be *possible* later; not built now.
11. No mode, set or profile content is created in the foundation work.
12. A project that defines no modes keeps working with today's output unchanged.
13. Built deliberately: every part of plasma affected is understood before anything moves (section 7).

---

## 2. How plasma models a project today (VERIFIED, read this session)

- **One file per project.** `config/projects/<project>.claude.json`, 15 of them today (project-a, project-c,
  dev, project-p, project-p-hero, plasma, home-server, project-h, learnharness, project-l,
  project-o-server-project-o, omarchy-plugins, personal-web, tutor, web-owner-consulting). The file
  name minus `.claude.json` is the project name. `lib.projects()` (`plasma/lib.py:83`) loads them all;
  a file that is unreadable or has a wrong-typed field is skipped and named, never fatal.
- **Fields** are typed once in `lib.PROJECT_FIELDS` (`plasma/lib.py:118`): project, project_path,
  servers, skills_keep, plugins_keep, mcpjson_approved, mcpjson_disabled, env, permissions, hooks,
  frozen, writes_tracked_files, enableAllProjectMcpServers, command_guard, worktree_guard. A new
  field needs a row there, so `project_error` checks its type. Keys starting with `_` (`_doc`,
  `_plugins_doc`...) are free-form notes.
- **Which project a session belongs to** is decided by directory: `lib.resolve_project(path)`
  (`plasma/lib.py:717`) picks the deepest project whose `project_path` contains the directory. A
  linked git worktree belongs to **no** project, nor does an unregistered repository nested inside
  a project's directory.
- **`project-p-hero` is already a workaround for this very problem**: a second folder and second
  project for the same product, sharing Project-P's backend servers. Modes would make that
  structure unnecessary; whether to migrate it is a planning question.
- **`skills_keep` is derived output stored in the project.** project-a's holds 71 names. The values come
  from `config/plasma.json` (`skill_keep`: `sets` DESIGN_SET / OPENSEO_SET / HINDSIGHT_BANK_PROJECTS /
  ARCHITECTURE_SET, `extras` per project, `common_skills`, `common_plugins`, `common_permissions`,
  `common_env`, `common_opt_out`, `common_exclude`, `gsd_exclude`, `gsd_opt_in`)
  through `scripts/sync/sync_skill_keep.py`. With `integrations.gsd` on, every project with a `skills_keep` gets the whole
  `gsd-*` baseline unioned in; it is off for every project. `verify_skill_refs.py` exits 1 on
  an empty keep list. This is why 300 mode-profiles would be 300 copies of a 70-name list: the
  sets mechanism is the thing to reuse, and modes should reference sets, never copy them.
- **What reaches Claude Code** is the generated `<project>/.claude/settings.local.json`. For project-a it
  carries: `env`, `permissions`, `enableAllProjectMcpServers`, `enabledMcpjsonServers`,
  `skillOverrides` (30 entries, value `"off"`: the trim is expressed as the skills turned *off*),
  `enabledPlugins` (14, true/false) and `hooks` (5). MCP servers go to `~/.claude.json` under one
  forward-slash project key per project (a backslash duplicate breaks env loading).
- **Generators**, run in a fixed sequence in `plasma/sync.py` ("the sequence is the output, and the
  output is an API"): `sync_agent_config.py` (servers, settings.local.json), `sync_skill_keep.py`,
  `sync_system_doc.py` (propagates AGENT-SYSTEM.md and the CLAUDE.md pointer block),
  `sync_gsd_runtime.py` (GSD agents/engine/skills with plasma's patches), `relink_skills.py`
  (`~/.claude/skills` is a pure symlink mirror of plasma's `skills/`). Everything is a dry run until
  `--apply`.
- **SessionStart** runs `plasma session-start` (`plasma/hooks.py:121-123`), which syncs only the
  session's own project and writes only when the checkout is the installed one (`lib.may_write()`).
  A frozen project gets nothing. A project with `writes_tracked_files: false` (project-p) has no
  tracked file written.
- **Servers that log in to an account** (PostHog, Supabase, Vercel, Neon, Notion...) are never
  shared between projects: OAuth tokens are keyed by server name + URL, so one entry is one login.
  Each project gets `<service>-<project>`, pinned in the URL where the service allows. The claude.ai
  connectors are off everywhere (`ENABLE_CLAUDEAI_MCP_SERVERS=false`). Consequence for modes: a shared
  mode cannot name `posthog`; it can only name a *kind* of server that each project fills with its own
  pinned entry (section 5.2).
- **Guards** (`command_guard`, `worktree_guard`) are wired per project with `--project <name>`;
  they are project-wide, not mode-wide.
- **Status bar today**: `~/.claude/settings.json` has `statusLine: {type: command, command:
  ccstatusline}`. ccstatusline is an npm global pinned in `config/toolchain.json`.
- **Memory today**: Hindsight (one bank per project, via `hindsight-coding-agents` +
  `hindsight-recall`) for most coding projects; claude-mem-lite still in use in some (this one:
  `CLAUDE_MEM_DIR=.../data/memory-lite/plasma`); claude-mem retired (archive in `~/archive/forge-claude-mem`).
  Doctors: `hindsight_doctor.py`, `memory_doctor.py`, known-empty stores in
  `config/memory-known-empty.json`.
- **Codex** is optional (`integrations`, `codex_harness`): plasma writes `.codex/config.toml` MCP
  tables and `.agents/skills` links per project when on.

---

## 3. Facts about Claude Code relevant to this (version 2.1.308 on this machine)

### 3.1 What reloads inside a running session

From a docs-reading subagent (DOCS unless noted; pages under code.claude.com/docs/en/):

- Settings files are watched and reloaded; "applies most edits to the running session without a
  restart, including edits to `permissions`, `hooks`, and credential helpers" (settings.md#when-edits-take-effect).
  `env` also re-applies when the merged `env` changes (settings-reference#env). Keys read once at
  start: `model`, `effortLevel`, `modelSettings`.
- `skillOverrides`: **UNKNOWN** timing (docs silent). Plugin skills ignore `skillOverrides`
  (docs), so trimming a plugin's skills goes through `enabledPlugins`, not through the skill trim.
- `enabledPlugins`: not live. "Changes to settings or to disk don't reach this layer until you run
  `/reload-plugins` or start a new session" (plugins/loading.md).
- MCP config: not live. "The new config takes effect only after a restart" (prompt-caching.md).
  Docs do not address `enabledMcpjsonServers`/`disabledMcpjsonServers` timing or whether `/mcp`
  reconnect re-reads config.
- `/reload-plugins [--force]`: reloads plugins, skills, agents, hooks, plugin MCP/LSP servers; not
  user settings or `.mcp.json`; refuses without `--force` when it would break the prompt cache.
  `/reload-skills` exists for a skills directory created after start. Skill files in
  `~/.claude/skills`, `.claude/skills` and `--add-dir` are watched live.
- **No documented way** for a hook or a custom slash command to trigger a reload. The one
  programmatic trigger is `hookSpecificOutput.reloadSkills: true` from a SessionStart hook.
  `UserPromptSubmit` hooks have no reload field. Docs are silent on invoking `/reload-plugins` from
  a hook.
- Reloading costs the prompt cache; a relaunch does too.

Conclusion for design: live switching of MCP servers is not available; a mode change that touches
MCP or plugins means a new process.

### 3.2 Per-process configuration (the finding that changes the design)

`claude --help` (VERIFIED) lists `--settings <file-or-json>`, `--mcp-config <configs...>`,
`--strict-mcp-config` ("only use MCP servers from --mcp-config"), `--setting-sources`,
`--plugin-dir`, `--agents <json-or-file>`, `--add-dir`, `-c/--continue`, `-r/--resume
[id]`, `--fork-session`, `--session-id`, `--bare`.

**Experiment (VERIFIED, 2026-10-23).** In a throwaway directory (a git repo under /tmp, deleted
afterwards) with two project skills `alpha` and `beta` and a project `.claude/settings.local.json`
containing `{"skillOverrides":{"alpha":"off"}}`, `claude -p --model haiku --setting-sources
project,local "<list the skills named alpha or beta>"`:

- Run A (no extra flag): the model listed only `beta`. This is the control: the baseline answer
  differs from run B's, so the check can tell the two apart.
- Run B (`--settings '{"skillOverrides":{"alpha":"on","beta":"off"}}'`): the model listed only `alpha`.

So `--settings` overrides the project's local file for one process, per key, without writing it.
What this does **not** establish: that `enabledPlugins`, `permissions`, `hooks`, `env` merge the
same way (arrays may concatenate rather than replace), that `--mcp-config` combines predictably with
a project `.mcp.json` and `enabledMcpjsonServers`, that user-level (symlinked) skills behave like
project skills, or anything about `--resume`. The test used `--setting-sources project,local`, which
excluded user settings; the real launch will not.

Why it matters: if a mode is applied by launch flags, **the shared settings file is never rewritten
at switch time**, so concurrent sessions of one project can run different modes, and the
"one mode per project" rule is unnecessary. It also means a plain `claude` still behaves exactly as
today (the default mode).

### 3.3 Session identity (VERIFIED)

Inside a session the shell has `CLAUDE_CODE_SESSION_ID` (uuid), `CLAUDE_PID`, `CLAUDE_CODE_ENTRYPOINT=cli`.
A skill running a shell command therefore knows which session and which process it is in. The
`SessionStart` row of plasma's hook is registered with a `startup` matcher (`plasma/hooks.py:121-123`,
the fourth element of the tuple appears to be the matcher: **verify**), so a resumed session may not
re-run `plasma session-start`.

---

## 4. The proposed shape (hypotheses to be challenged, not decisions)

### 4.1 Mode applied per process

A plasma-owned launcher (`plasma claude [--mode NAME] [args]`) resolves the project from the directory,
reads the mode, and starts `claude` with `--settings` (skillOverrides, enabledPlugins, permissions,
env, hooks as needed), `--mcp-config` + `--strict-mcp-config` (the mode's MCP servers), and exports
`PLASMA_MODE`, `PLASMA_PROJECT` and `PLASMA_WRAPPER_PID`. The default mode is what the generator already
writes into `settings.local.json`, so a project without modes, or a session started with plain
`claude`, is unchanged (requirement 12; the dry-run must stay byte-identical, `CLAUDE.md` rule 2).

Open: whether `--strict-mcp-config` is right (it also drops `.mcp.json` servers and the plugin
servers? **UNKNOWN**) or whether the mode should only *add* servers and the default's disabled list
handle removal.

### 4.2 Switching from inside a session

`/mode NAME` is a plasma skill (user-invocable only). It runs a shell command that: validates the
mode, writes a request file naming the new mode and `CLAUDE_CODE_SESSION_ID`, and ends the Claude
process. The launcher is a loop: when `claude` exits and a request exists for its wrapper, it starts
`claude --resume <id>` (or `--fork-session` to keep the original) with the new mode's flags. The
user lands in the same conversation with a different toolset. A session started without the launcher
has no wrapper to relaunch it, so `/mode` prints the command to run instead of killing anything.
Everything here is UNKNOWN beyond the env vars: ending the process from a tool call, transcript
integrity after the kill, `--resume` with different `--settings`/`--mcp-config`, what the user's
terminal shows between the two processes, and whether the Omarchy terminal needs special handling.

### 4.3 Where modes live

Two layers, so a mode is written once and a project row stays small:

- **Mode definitions, shared:** e.g. `config/modes/<name>.json`: the skill sets, plugin sets, the
  *kinds* of MCP server needed (for example "analytics", "search-console"), permissions/env
  additions. Defined once, reused by every project.
- **The project:** its existing project gains the list of modes it offers, the default mode, and the
  mapping from a server kind to that project's own pinned server (`posthog-project-a`). Project-only
  extras (an extra skill for one mode of one project) are rows here.

Rejected shape: one profile file per (project, mode). That is the "300 profiles" the owner does not
want and re-creates the 70-name duplication. The active mode is not stored in the profile (switching
must not dirty git): the launcher passes it per process; a "default for plain `claude`" is the
profile's default mode.

### 4.4 How far to split (a rule of thumb, my judgment, not measured)

Split into a separate mode when it needs **different MCP servers**, or a skill set whose
descriptions would crowd the other mode (skill descriptions load into every session and Claude Code
silently drops what does not fit its listing budget, about 1% of context). Do not split when only
the workflow differs: that is a skill inside the project (the Detox workflows stay in the project).
For Project-P that suggests `dev` plus one `growth` mode covering marketing and SEO (shared tools),
and a `design` mode only if mockup work needs its own tools. The planner should turn this into a
checkable criterion (for example "a mode exists only if it differs from the default by at least one
MCP server or N skills") and test it against the real projects.

### 4.5 Status bar

The launcher exports `PLASMA_MODE`; the status line prints it. Today's `ccstatusline` may or may not
support a custom-command field (**UNKNOWN**); the alternative is a small plasma status script that
wraps or replaces it. Claude Code "mods" (the `plugin-authoring` skill covers them) are another
route, unevaluated.

### 4.6 Agents in other modes (not to be built now)

Starting a headless agent as `plasma claude --mode growth -p "..."` uses the same flags as 4.1.
Agent definitions can also carry their own skills/MCP settings in their frontmatter (**UNKNOWN**
for the installed version; `--agents <json>` exists). Left as a later question; the foundation
should not block it.

### 4.7 CLAUDE.md

Stays one general file per project (requirement 7). Per-mode instruction text, if ever needed, can
be a skill. plasma's CLAUDE.md pointer block (`sync_system_doc.py`) is unaffected.

### 4.8 Non-goals

No marketing, copy or video skill set, plugin or profile is created in the foundation work. No
per-session isolation by worktree or by directory. No patch to claude-mem-lite. No change to
CLAUDE.md per mode.

---

## 5. Memory by mode

One convention across providers: **unlabelled means general**; only a write made in a non-default
mode carries the mode; a mode's recall asks for "its mode + general". Because a process has exactly
one mode (section 4.1), tagging per process is enough; a mid-session mode change is a relaunch, so
a session never mixes modes. All of this was researched by subagents reading code and docs; **none
of it was run against a live server**.

### 5.1 Hindsight (the main provider): yes, with work (REPORTED)

- **Write.** The server accepts `tags` (string list), `metadata` (string map returned with each
  memory), `context` and `observation_scopes` per retained item. Today's plugin sets tags from
  `retainTags` in `config/hindsight-coding-agents.json:79` (templated, placeholders such as
  `{gitProject}`; reserved prefixes rejected) and from `HINDSIGHT_RETAIN_TAGS`. It calls retain at
  `~/.hindsight/coding-agents/dist/claude-stop-hook.js:1914` with `[...retainTags, "source:chat",
  "harness:<id>"]`; `buildRetainStamp` is at `:2125-2160`. Tags are per project/session, not per
  prompt: fine here. `retainMetadata` is not set. The runtime read is the staged one under
  `~/.hindsight`, not the checkout.
- **Read.** Recall and reflect accept `tags` and `tags_match` (`any` default, `all`, `any_strict`,
  `all_strict`, `exact`). The non-strict modes also return untagged memories; `any_strict` is the
  clean partition. `tag_groups` (nested and/or/not) was seen in docs only, not the API reference.
  `recallObservations` (`claude-hook.js:1030-1040`) posts `{...recallOptions, query}`, so `tags` in
  `recallOptions` (`config/hindsight-coding-agents.json:92`, or per bank at `:28`, `:39`, `:50`,
  `:61`) filters with no code change, but statically per project. `hindsight_reflect`
  (`mcp-server.js:33180`, `claude-hook.js:994`) sends only `query` and `budget`. plasma's on-demand
  wrapper `scripts/mcp/hindsight-recall-server.mjs:137` builds its body from `cfg.recallOptions` +
  `query` and `:225` calls recall: the natural place for a per-call mode filter.
- **A recorded claim in plasma is wrong.** `config/hindsight-coding-agents.json:79-86` and
  `docs/archive/designs/memory-migration.md:271-274` (in the data history) say recall does not filter on tags. That describes the plugin,
  not Hindsight's API (hindsight.vectorize.io/developer/api/recall).
- **The observation leak.** The plugin sends `observation_scopes: "shared"` by default
  (`claude-hook.js:728`, `:738`, `DEFAULT_OBSERVATION_SCOPES`): consolidated observations are then
  untagged and global, so a strict tag filter drops them and a non-strict one lets every mode's
  through; plasma recalls with `types` observation, world and experience. Consolidation is scoped by
  tag set, so a per-mode `observationScopes` (`claude-hook.js:1484`) partitions observations too.
  Existing documents can be re-tagged with `PATCH` on the document, which rebuilds observations at
  LLM cost.
- **Backfill.** Existing memories carry only project-level tags; a strict mode filter would drop
  them, so they need a one-time tag (an explicit `general`), or the filter must be non-strict.
- Not verified: any filter against the live server (success or failure), the server's pinned API
  version, `tag_groups` on the running server, `types: observation` honouring `tags`, the
  `observationScopes` default on the running server.
- Bank `owner` (project-L) is the only bank with its own `retainTags`; the four coding banks inherit
  the top-level one.

### 5.2 claude-mem-lite 6.30.1: partly, a hard partition only (REPORTED)

No tags or metadata column. `observations` (`schema.mjs:247-265`) has `project TEXT NOT NULL`, a
closed `type` enum (decision/bugfix/feature/refactor/discovery/change), free-text `concepts`,
`scope`, `branch`, `importance`. `mem_save` (`tool-schemas.mjs:413-457`) takes no tags and no
concepts; concepts only via `mem_update` (`:589`). `mem_search` filters: project, obs_type, branch,
tier, importance, dates; `concepts` is FTS text only. Injection queries are `WHERE project = ?`
(`hook-context.mjs:81, 215, 626, 641`), with `project` from `inferProject()` (`project-utils.mjs:33`,
derived from cwd). So "mode = a project-name suffix" partitions exactly but gives no general view;
a general view needs a patch to injection in third-party code (section 4.8: not planned). Not
verified: whether an env var overrides the project name or whether `resolveProject`
(`project-utils.mjs:129`) lets an explicit `project` bypass the cwd. Not run against a live DB.

### 5.3 MemPalace: wing/room filters, no free metadata (REPORTED, docs only)

Not installed locally (`pip show mempalace` and `uv tool list` both empty). Upstream
github.com/MemPalace/mempalace, docs mempalaceofficial.com/reference/mcp-tools. `mempalace_search`
takes `query`, `limit`, `wing`, `room`, `since`, `before`, `max_distance`; `mempalace_add_drawer`
requires `wing` and `room` and has no general metadata; `mempalace_update_drawer` can change wing and
room; tunnels (`mempalace_create_tunnel`) link rooms across wings. Mapping: mode as a room inside
the project's wing; "mode + general" is two searches (or a general room queried alongside) because
`wing` is a single string. The docs disagree on the tool count (19, 29, 47). plasma mentions it
only in `.apex/durable/toolchain-design.md:376-378` (the GSD curator gated on `mempalace.enabled`). Not
verified: whether `wing` accepts a list; whether knowledge-graph facts are wing-scoped.

### 5.4 Questions the memory work must answer

Which memories are "general" by default (probably everything written before modes exist); who
decides the mode of a memory written by a hook (the session's mode, via env); how Hindsight's
reflect/consolidation behaves when two modes write about the same entity; whether a per-mode
`observationScopes` fragments the observations so much that recall quality drops; the cost of
re-tagging existing banks; whether claude-mem-lite is worth keeping for any project that has modes.

---

## 6. Constraints from plasma's own rules (CLAUDE.md, CLAUDE.local.md)

The planning session must stay inside these; they come from the repo, not from this session:

- Only the installed checkout writes (`lib.may_write()`); anything that writes is tested in a toy
  world from `tests/sandbox.py`, never against the real HOME or a real project.
- A change that should not alter generated output leaves the dry-run byte-identical (`cmp`); one
  that does says exactly which line changes and why.
- Every new check has a negative control proved able to fail; a check says how much it looked at and
  looking at zero is a FAIL where zero is impossible; a check that cannot run prints `NOT RUN, NOT
  ARMED`; a feature the user switched off is a SKIP.
- Nothing personal in an engine file; fixtures use neutral names and `192.0.2.0/24`,
  `198.51.100.0/24`. (`docs/*` is git-ignored here, so this document may name people and projects;
  anything lifted into the engine may not.)
- Generated files are never hand-edited (`~/.claude.json`, any `.mcp.json`, `settings.local.json`).
- Never read, print or copy a value from `credentials/`.
- A new feature that depends on an external tool needs a switch in `integrations`, a SKIP for the
  off state, and a FAIL naming the fix for on-but-broken. A new project field gets a row in
  `lib.PROJECT_FIELDS`; a new hook row goes in `plasma/hooks.py` (and `ROW_INTEGRATION` if it belongs
  to an integration); a new generator step goes in `plasma/sync.py`'s sequence.
- Skills are never part of the engine; they live in `skills/<name>/`. Keep the skill surface small
  (descriptions load into every session): `/mode` is one skill, and it should be user-invocable only.
- Anything plasma builds and propagates is recorded in `skills/new-project/` in the same change.
- The default branch takes changes by pull request; work in a worktree; commit with
  `plasma commit`; `githooks/ci-local` runs the CI checks locally.
- Process (docs/archive/orchestration.md, in the data history): a structural step gets a `docs/<step>-design.md` first, reviewed
  by the `advisor`; the owner is asked once per step, all questions together, in plain words.
  `docs/archive/unify-plan.md` (in the data history) is the rebuild this must fit into; **it was not read in full for this
  document**, so its non-negotiables and its current checkpoint are unchecked here.

---

## 7. Impact map: each part of plasma, how it moves, what the change touches

For every part: what it does today, what modes would change, what must stay true, what is unchecked.
"Unchecked" means this session did not read the code.

- **`plasma/lib.py` (project model).** `projects()`, `PROJECT_FIELDS`, `project_error`,
  `resolve_project`. Modes add fields (the project's mode list, default mode, server-kind mapping)
  and probably a loader for shared mode definitions with its own type checks and "skipped, named"
  behaviour. `resolve_project` should not change (a mode is not a directory); decide how a linked
  worktree (no project) gets a mode. Must stay: a bad mode file skips that mode, never breaks every
  session start. Unchecked: every caller of `projects()` and what it assumes about field shapes.
- **`plasma/sync.py` and the sequence.** A new step (mode artefacts) belongs in the sequence; the
  sequence is the output, so ordering matters. Unchecked: the sequence itself.
- **`sync_agent_config.py` (servers, settings.local.json, `~/.claude.json`).** Today writes one
  server set per project. A mode's server set must be computed from the mode definition + the
  project's pinned entries, and written where the launcher can read it (a per-mode MCP file under a
  plasma-owned, git-ignored location), without altering `settings.local.json` for the default mode.
  Question: does a mode's `.mcp.json` approval (`mcpjson_approved`/`mcpjson_disabled`) need a per-mode
  form? Printed-mode (`-p`) agents start an unapproved `.mcp.json` server anyway; the existing
  disabled+deny double layer (project-p) must hold in every mode.
- **`sync_skill_keep.py` and `verify_skill_refs.py`.** `skills_keep` is derived; with modes each
  mode needs its own derived list, computed from sets, not stored per mode if it can be avoided.
  The GSD baseline is unioned into every list: decide whether every mode gets it. `EXTRAS`,
  `common_opt_out`, `common_exclude` and the sets keep meaning "per project"; a "per mode" axis is
  new. `verify_skill_refs.py` must check every mode's list resolves and none is empty. A skill that
  is `off` in the default mode and `on` in another needs the skill to be linked: confirm
  `relink_skills.py`'s links cover skills no default mode keeps.
- **`relink_skills.py`.** `~/.claude/skills` is a user-level mirror shared by every project, trimmed
  per project through `skillOverrides`. Whether `--settings` can turn on a user-level skill that the
  project file turned off was only shown for project-level skills. UNKNOWN for user-level.
- **`sync_system_doc.py` / AGENT-SYSTEM.md.** Describes how the agent system works to every project's
  agent. It must gain a mode section (the `docs/AGENT-SYSTEM.md` source is kept current, per
  CLAUDE.local.md), and the pointer block stays one general text.
- **`sync_gsd_runtime.py`.** GSD's agents and skills are unioned into each keep list; GSD agents run
  as subagents inheriting the session's settings (UNKNOWN whether a mode's trimmed skills/MCP are
  inherited as expected). The "never run GSD's installer against `~/.claude`" rule is unaffected.
- **Hooks (`plasma/hooks.py`, `hooks/`).** Session start syncs the project and writes the default
  mode's settings; it must not be confused by a session that runs a non-default mode (and a resumed
  session may skip it, section 3.3). Guards, the ponytail hook and the memory hooks are wired in
  `settings.local.json`; hooks passed via `--settings` may **add to** the project's rather than
  replace them (UNKNOWN), which could double-run guards. The `ROW_INTEGRATION` rule applies if a mode
  row belongs to an integration.
- **`plasma doctor`.** New rows needed (each with a negative control): every mode of every project
  resolves (skills exist, servers exist in the registry, secrets exist as `${VAR}`), a project's
  default mode equals what `settings.local.json` holds, the launcher is on PATH, the status field
  works. Frozen projects (project-p) and `writes_tracked_files: false` must be honoured.
  `plasma doctor NAME` scopes per project; decide whether it scopes per mode.
- **`plasma metrics NAME`, `plasma test`, `tests/sandbox.py`.** Metrics read per-project transcripts;
  per-mode reporting would need the mode recorded somewhere (the env var does not appear in the
  transcript). The mutant suite and the sandbox world must be extended for modes without touching
  the real HOME.
- **Memory (`hindsight_doctor.py`, `memory_doctor.py`, `config/hindsight-coding-agents.json`,
  `scripts/mcp/hindsight-recall-server.mjs`, `docs/archive/designs/memory-migration.md`, in the data history).** Section 5. The
  doctors must learn about the mode tag; the wrong "recall does not filter on tags" claim is
  corrected as part of it. The `~/.hindsight/coding-agents/dist/` runtime is staged by someone else
  (the plugin), so edits there are not durable: configuration, not patching.
- **Codex (`codex_harness`, `.codex/config.toml`, `.agents/skills`).** UNKNOWN whether Codex has any
  per-process settings/MCP flags like `--settings`/`--mcp-config`; if not, modes are Claude-only and
  the Codex harness keeps the default mode. Decide and state it.
- **`skills/new-project/`.** Must record anything plasma builds for projects: a new project's file
  scaffold (does it start with a default mode only?) and the mode launcher.
- **`ccstatusline` / `config/toolchain.json`.** The status field either needs a ccstatusline feature
  or a plasma status script, which then needs its own toolchain/doctor row.
- **Plugins.** `plugins_keep` becomes `enabledPlugins`. Plugins that bring their own MCP servers
  (for example the Vercel plugin's unpinned `plugin:vercel:vercel`, denied per project today) must be
  handled per mode, as they bypass `--strict-mcp-config` if plugin servers are loaded separately
  (UNKNOWN). Plugin skills cannot be trimmed by `skillOverrides` (DOCS).
- **`project-p-hero` and `frozen` projects.** Decide whether the hero project folds into Project-P's
  modes; a frozen project gets no modes until lifted.
- **User habits.** Plain `claude` in a project directory must keep working as the default mode; the
  launcher is an opt-in, with an alias or PATH shim decision (shell is fish; the Bash tool is zsh).

---

## 8. What still has to be investigated, and how

Each item says what decides the design. None of this was done.

### 8.1 Claude Code launch flags (highest value: it decides the whole architecture)

In a toy world, with a negative control for each (a run where the expected effect is absent):

1. Do `enabledPlugins` from `--settings` override the project's per key? Does a plugin disabled by
   the project come on? Does a plugin's skill set follow?
2. Do `permissions.allow/deny` and `hooks` from `--settings` replace or concatenate with the
   project's and the user's? (Hooks double-running guards is the risk.)
3. `--mcp-config` + `--strict-mcp-config`: does it exclude the project's `.mcp.json`, the
   `~/.claude.json` project entries, and plugin-provided servers? Does `enabledMcpjsonServers` still
   apply? Can a server logged in by OAuth keep its token across a relaunch in a different mode?
4. Do user-level symlinked skills (`~/.claude/skills`) obey a `--settings` flip as project skills did?
5. Size and form limits for `--settings` (inline JSON vs file) with a 70-name `skillOverrides`.
6. `--resume <id>` with different `--settings`/`--mcp-config` than the original run: does the
   conversation load, do the new tools apply, and what happens to tool calls recorded earlier for
   servers that are now absent? `--fork-session` behaviour.
7. Ending the Claude process from a tool call (SIGTERM to `CLAUDE_PID`): is the transcript complete?
   Does the SessionStart hook run on a resumed session (matcher `startup` vs `resume`)?
8. Do GSD subagents and `claude -p` children inherit the mode's trimmed skills and servers?
9. Does `--settings` change how the workspace-trust dialog treats `env` and hooks?
10. Skills: timing of `skillOverrides` edits mid-session (matters only for a no-relaunch path).

### 8.2 Launcher and switching

Where `plasma claude` lives; alias/PATH versus shim; how it behaves when started outside any project
or in a linked worktree; the relaunch loop's failure modes (user presses Ctrl-C, request file left
over, two terminals); how `/mode` finds its wrapper; how the Omarchy terminal presents the
relaunch; whether a relaunch needs the user's confirmation (it ends a process).

### 8.3 Status bar

Does `ccstatusline` support a custom command or environment field; can the status line read
`PLASMA_MODE`; is a Claude Code mod better; what the bar shows when no mode is defined.

### 8.4 Memory

Run against a live Hindsight: retain with a mode tag, recall `any_strict` with `[mode, general]`,
check observations (`observationScopes` per mode), `tag_groups`; measure recall quality before and
after partitioning on a real bank copy (never the live bank); cost of re-tagging. Install
MemPalace in a toy world and test wing/room filters, `wing` as a list, KG scoping. Check
claude-mem-lite env overrides for `project`. Decide per provider whether it joins the convention.

### 8.5 Data model

Exact schema of a shared mode definition and a project's mode rows; how sets compose; where per-mode
derived lists are stored (generated, git-ignored?) versus declared; what a "server kind" is and how
a project maps it; how to migrate the 15 existing projects without changing one byte of generated
output; whether `skills_keep` should stop being stored in the project at all.

### 8.6 Granularity criterion

Turn section 4.4 into a rule and check it against the real projects (project-a, project-p,
project-p-hero, web-owner-consulting, personal-web, project-c...): which would have more than one
mode, and which MCP servers and skills would differ.

### 8.7 Naming

"Mode", "profile", "workspace", "role"? Today's "profile" is the per-project file and appears in
`config/profiles/`, `PROFILE_FIELDS`, `profile_error`, docs and tests. Pick a term before any code.

### 8.8 Codex, plugins with MCP, concurrency, orchestrator

Codex flags; plugin-provided MCP servers per mode; what happens when two sessions of one project
use different modes against the same account-bound MCP server (shared OAuth, shared memory bank);
whether an orchestrator needs modes defined for agents only.

---

## 9. Risks

- The per-process route depends on flag behaviour that is documented but mostly untested: if
  `--strict-mcp-config` or the hook merge behaves differently, the shape changes (the fallback is
  rewriting `settings.local.json` per switch, which brings the concurrency problem back).
- Plasma's output is an API: any change to the generated files for existing projects breaks the
  byte-identical rule. Modes must be additive.
- The skill listing budget makes the number of default-mode skills matter; modes help only if
  non-default skills are really absent from the default session.
- Memory partitioning can hurt recall if over-split; observations leak without per-mode scopes.
- Resuming a conversation in a different toolset may confuse the model (earlier tool calls for
  absent servers), and a relaunch costs the prompt cache.
- The launcher adds a second way to start Claude; drift between it and the generated settings is a
  new failure class the doctor must watch.

## 10. Open questions for the owner (plain words, to ask once when planning)

1. The name: "mode", "profile" or something else?
2. Is a relaunch acceptable whenever the MCP servers differ, with the conversation resumed?
3. Should plain `claude` stay exactly as today and the launcher be opt-in?
4. Should Project-P's second folder (`project-p-hero`) fold into modes later?
5. Which memory providers must support modes at launch: Hindsight only, or also claude-mem-lite and
   MemPalace?
6. Is Claude-only acceptable for the first version, leaving Codex on the default mode?
7. Is one skill, `/mode`, the right surface, or should there be other commands (list, current)?

## 11. How to start the planning session

1. Read `docs/archive/unify-plan.md` (in the data history), then `docs/archive/orchestration.md` (in the data history) (the checkpoint and the merge gate), then
   this document, then `.apex/durable/config-architecture.md` and `docs/AGENT-SYSTEM.md`.
2. Run section 8.1 first, in a toy world, because its answers can change sections 4 and 7 entirely.
   Keep each failing control in the test comment and the commit message.
3. Read the code the impact map marks unchecked (section 7), in this order: `plasma/lib.py` callers,
   `plasma/sync.py`'s sequence, `sync_agent_config.py`, `sync_skill_keep.py`.
4. Write `docs/modes-plan.md` with the data model, the migration of the 15 projects, the doctor
   rows with their controls, and the memory step, split into steps with disjoint files per the
   orchestration method; have the `advisor` review it before the owner is asked section 10.
5. The foundation creates no mode content (requirement 11).

## 12. Evidence log

- Read this session: `config/projects/*` listing, `project-a`, `project-p-hero`, `project-p` projects,
  `plasma/lib.py` (`projects`, `PROJECT_FIELDS`, `project_error`, `resolve_project`), `config/plasma.json`
  keys, project-a's generated `settings.local.json` keys, `~/.claude/settings.json` (`statusLine`),
  `plasma/hooks.py:121-123`, `docs/archive/unify-plan.md` (in the data history) (only the lines mentioning projects),
  `docs/archive/orchestration.md` (in the data history) (first 60 lines).
- Run: `claude --version` (2.1.308), `claude --help` (flags in 3.2), the toy-directory experiment
  in 3.2 (directory deleted afterwards; no plasma or project file touched), `env` (3.3).
- Subagents (all read-only, Sonnet): Claude Code live-reload behaviour (docs); Hindsight tag filtering
  (staged runtime under `~/.hindsight/coding-agents/dist/` plus upstream docs); claude-mem-lite and
  MemPalace (plugin cache at `~/.claude/plugins/cache/sdsrss/claude-mem-lite/6.30.1/` plus upstream
  docs). Their file:line references are theirs and were not re-read.
- Not done: any live Hindsight call, any MemPalace install, any `plasma doctor`/`plasma sync` run, any
  edit to plasma's code, config or projects.
