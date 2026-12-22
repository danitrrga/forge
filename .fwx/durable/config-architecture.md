# forge Config Architecture — single source → Claude Code

> **Split 2026-08-28.** This config plane lived inside project-L until it was moved into its own
> repo, `forge`. project-L had become the parent of fourteen unrelated projects purely because the
> config happened to live there; it is now store-J — the vault and the personal data — and consumes
> this system like any other project. What deliberately stayed behind: the vault, `goals.yaml`,
> `state/` and the Todoist and calendar cache refreshers. The project-L-specific prompt-context hook
> was retired on 2026-09-10. Paths below
> that still read `project-L/…` are about one of those, and are correct as written. The claude-mem
> stores came here on 2026-08-28 (`data/memory/`; now `~/archive/forge-claude-mem`), and the three Python MCP servers with them
> (`mcp-servers/`).
>
> **Simplification 2026-06-22 (Musk-algorithm curation).** Three big deletions:
> 1. **Antigravity + Gemini support removed.** Claude Code was then the *only* agent; the generator
>    now also writes for Codex (the targets head `forge/sync.py`). The generator's
>    dual-agent half (`sync_global_hooks`, hook translation, the `antigravity` branch — ~485 lines),
>    all `*.antigravity.json` profiles, and every generated `.gemini/`+`.antigravitycli/` dir were
>    deleted. The `_archive/multi-agent-2026-06-22/` they went to no longer exists, on disk or in
>    forge's or project-L' git history. Sections below mentioning Antigravity/
>    Gemini/`.gemini`/`.antigravitycli` are **historical** — ignore for live work.
> 2. **Open Notebook (RAG) retired** — project context/memory plus current web evidence replaced it.
>    The MCP server, `/notebook` skill and notebook-routing table were removed.
> 3. **Memory separated from notes:** project memory lives in Hindsight (project-L since 2026-09-17, OpenViking before that; its bank was self-hosted in the home-server until that container was destroyed on 2026-10-05, and moved to this laptop's local daemon) or an
>    isolated claude-mem-lite store (claude-mem itself was retired on 2026-09-25). Obsidian is a user-directed note/file system, not an automatic
>    memory surface. Native auto-memory and stale manual feedback promotion are retired —
>    auto-memory only in name until 2026-09-23, when `"autoMemoryEnabled": false` went into
>    `~/.claude/settings.json` (hand-kept, not generated). Its 207 files were carried into each
>    project's own store first by `import_auto_memory.py` (removed 2026-09-29, in git history).
>
> Also: the Windows→Linux hook migration — dead `.ps1` and superseded MCP generators archived.

**Goal.** forge is the single source of truth for all agent configuration. Changes made
once in forge propagate outward to every project (project-L, project-p, project-a, Claudian-in-vault, …)
for **Claude Code**. Each target receives only the **subset** of skills / MCP servers /
permissions it is allowed — but that subset always tracks the canonical version in forge automatically.

---

> **Agent-facing summary:** `docs/AGENT-SYSTEM.md` is the concise "how the system works" contract
> synced into every project's `.claude/AGENT-SYSTEM.md` (by `scripts/sync/sync_system_doc.py`, at
> SessionStart) and referenced from each project's CLAUDE.md/AGENTS.md. THIS file is the deep
> internal reference. Keep both current when the system changes.

## TL;DR for a new agent (read this first)

- **Never hand-edit** `~/.claude.json` or a project's `.claude/settings.local.json` for MCP
  servers/tokens. They are **generated** (the targets head `forge/sync.py`). A `.mcp.json` is not:
  nothing generates it (AGENT-SYSTEM.md, "NEVER hand-edit these").
- To change which servers/tokens a project or agent gets, edit the **canonical source**:
  - `config/mcp-registry.json` — server definitions (secret env as `${VAR}`)
  - `credentials/secrets.json` — the ONLY place real tokens live (git-ignored). `config/secrets.json`
    is a back-compat symlink to it; `credentials/secrets.env` is the KEY=VALUE mirror for docker/shell.
    All secrets live under `credentials/` (OAuth files in `credentials/oauth/`). See `credentials/README.md`.
    Rotate a key THERE only; the generator injects it into every generated file. Do not paste
    tokens anywhere else.

    > ⚠ **That symlink is load-bearing and had silently become a regular file** (found 2026-09-17,
    > stale since 2026-09-07). The generator reads `config/secrets.json`, so while it was a copy it
    > was reading a frozen snapshot: **six secrets added to `credentials/` since were invisible**
    > (`HINDSIGHT_API_TOKEN` -- CT 113's bearer, which no tracked config names any more --,
    > `HINDSIGHT_DASHBOARD_ACCESS_KEY`, `GOOGLE_GEMINI_API_KEY`,
    > `LITELLM_MASTER_KEY`, `COUCHDB_URL`, `COUCHDB_USER`), two retired ones lingered, and
    > `OPENVIKING_API_KEY` held a different value in each. Nothing errored — a project only fails
    > when it *references* a missing secret, and none of the six was referenced yet, so the fault
    > was invisible until one was. Restored with `ln -s ../credentials/secrets.json`; all seven
    > referenced secrets now resolve. Check with:
    >
    > ```bash
    > test -L config/secrets.json && echo "symlink OK" || echo "BROKEN: stale copy"
    > ```
  - `config/projects/<project>.claude.json` — the subset that target receives
- Then run: `python scripts/sync/sync_agent_config.py` (dry-run) → `--apply` to write.
  `forge session-start` runs it at **SessionStart** for the session's own project only (a frozen
  one gets nothing: frozen means forge writes nothing there, not that the files do not change, since Claude Code itself
  rewrites `settings.local.json` (approvals, permissions), which the `frozen drift` row of `forge doctor` reports);
  `forge sync --all --apply` brings every project up to date.
- File-based config (skills, hooks) is shared by **symlink** from forge,
  not generated — `scripts/sync/relink_skills.py` (per-skill symlinks) is the last step of `forge skills`.
  The commands split by what they write (`SYNC` and `SKILLS` in `forge/cli.py`): `forge sync` runs two
  steps, agent config then system doc, per project (links no skills); `forge skills`
  runs two, online skills, skill links, for the whole machine. A session start runs the
  steps of `forge sync` for its own project and only checks the toolchain, printing a
  line when it needs `forge toolchain --fix`.

## Current configuration

**Registry.** `config/mcp-registry.json` (key `servers`) is the list of servers, one definition
each. The claude-mem stores are not servers any more (retired 2026-09-25).

`open-notebook` was retired on 2026-06-22. **`magic` (21st.dev) was removed on 2026-08-09**: it had
no API key in the registry or `credentials/secrets.json` and was failing with *"Not authenticated -
your API key is missing or was reset"*, costing session startup for nothing. It is in the registry
again, with `env.API_KEY: "${TWENTYFIRST_API_KEY}"`, and a project gets it by listing `magic` in
its `servers`.

**Servers that run from npm.** Never `npx -y <pkg>` (a floating fetch on every launch, outside the lock):
each is a pinned `npm:` tool in `config/toolchain.json` and the registry launches it by binary name. That
holds for `firecrawl`, `playwright`, `higgsfield` (`mcp-remote`), `magic`, `substack-project-l` and `rea`, and
for `todoist` and `githits` before them; which package and version each pins is the manifest
(`docs/toolchain-design.md` section 5b has the reasoning). `service-w` and `service-t` are retired (gone from
the registry). Google is the server `google-workspace` (`@aaronsb/google-workspace-mcp`, pinned like the
others; replaced forge's own `mcp-servers/google-mcp.py`, 2026-10-23), launched by
`scripts/tools/google-workspace-mcp-launch`, which reads its OAuth client from `credentials/oauth/` at
launch so the registry names no secret; `scripts/tools/google-client-import` makes that file from a
downloaded client JSON.

**Secrets.** The ones in use are the `${VAR}` references in `config/mcp-registry.json`; the store
was consolidated from the old `.env`/`tokens.json` during the 2026-06-22 credentials
standardization.

**Projects.** `config/projects/*.claude.json` is the set, one per project, each with a `_doc` (and
`_*_doc` keys) saying what the project is and why its choices were made; project-n-control's was
added 2026-06-14. A project's `servers` field is the only source of its server list: a table that
used to sit here copied those lists, and went stale every time a server came or went (Servers
column dropped 2026-10-06, the table 2026-10-07). The six `claude-mem*` registry servers were
retired on 2026-09-25, and the shared `supabase` and `posthog` entries became one server per
project on 2026-09-27. Which memory each project uses is AGENT-SYSTEM.md's "Memory backends are
project-scoped" section.

**Antigravity per-project (added 2026-06-14, removed 2026-06-22):** each dev project then also had
a `<project>.antigravity.json` profile (project-p, project-p-hero, project-v, personal-web,
project-y, project-n-control) granting its claude-mem/dev servers to the Antigravity agent,
and `sync_agent_config.py` wrote `.gemini/mcp_config.json` + `.gemini/settings.json` +
`.antigravitycli/settings.json` for those.

**Conventions captured in the projects (not enforced by code — keep them by hand):**
- **supabase secret handling (fixed 2026-08-09).** The PAT used to sit inline in the registry's
  `args` as `--access-token sbp_…`, in plaintext, committed to git — the one server that broke
  the `${VAR}` rule. It now uses `env.SUPABASE_ACCESS_TOKEN: "${SUPABASE_ACCESS_TOKEN}"`
  (the server resolves `--access-token ?? process.env.SUPABASE_ACCESS_TOKEN`, so dropping the
  arg suffices), and the value already existed in `credentials/secrets.json` — identical, verified
  by hash. **The old token remains in git history: rotate it in the Supabase dashboard, then
  `python3 scripts/tools/rotate_secret.py SUPABASE_ACCESS_TOKEN`** (hidden prompt — the value
  never reaches argv, shell history or the transcript; it also regenerates every config).
  Note `resolve_secrets()` interpolates `${VAR}` in
  **`env` and `headers` only, never in `args`** (the loop in `resolved_server()`,
  `forge/mcp.py`; `headers` since 2026-08-31) — a secret placed in `args` is emitted verbatim.
- **StitchMCP removed everywhere** (dropped from registry + all projects). Re-add to the
  registry first if it's ever needed again. (2026-06-11: a `stitch` server had re-appeared inside
  project-p's gitignored `.mcp.json` with a plaintext Google API key — stripped.)
- **project-p MCP scoping (2026-06-11).** The `project-p` MCP (`portal-mcp.py`, the owner's
  personal-account read/write) is removed from `project-p.claude`; never add it to the project-p dev
  project. Which other projects grant it is their `servers` lists. project-p runs
  `enableAllProjectMcpServers: false` so its gitignored `.mcp.json` (the app's own dev MCP at
  `src/mcp/index.ts`, dormant unless explicitly enabled) can't auto-trust servers; only the servers
  in `config/projects/project-p.claude.json` are active.
- **PostHog is one server per project (2026-09-27).** `posthog-project-p` (project 173613) and
  `posthog-project-a` (project 286015, org Project-A Studio on a separate Google account) replaced a shared
  `posthog` entry that ran through `mcp-remote`. That proxy keys its OAuth token in `~/.mcp-auth/`
  by a hash of the URL, so both projects held one token and one active organization, and two
  sessions could not work in both at once. Both are native `type: http` now, each with its own
  OAuth token, and each is pinned with `?project_id=` so PostHog withholds its switch tools. The
  rule is general; it is in AGENT-SYSTEM.md's invariants.
- **Supabase, Vercel and Neon followed the same day.** `supabase-project-p` and
  `supabase-project-p-hero` (project ref `hrmemkwrdjbwtqguuqjm`, Supabase's remote OAuth MCP)
  replaced the shared PAT stdio `supabase` entry, which `project-p-hero.claude` also carried (a
  project lists only its own); `vercel-project-p`, `vercel-project-p-hero` and
  `vercel-web-owner-consulting` (team `danitrrga`) replaced the shared `vercel`; `neon-project-a`
  (project `lively-brook-89376553`, renamed glade -> project-a) replaced the shared `neon`, which went
  with project-f when that project was retired the same day. The
  vercel plugin's own unpinned server is denied (`mcp__plugin_vercel_vercel`) in project-p and
  project-p-hero so the pinned entry is the only Vercel server there. Left behind:
  `vendor/supabase-mcp/` (nothing launched it; deleted 2026-09-29, it was never tracked) and `SUPABASE_ACCESS_TOKEN` in
  `credentials/secrets.json`, read by nothing. **That PAT is still in git history** (committed
  in plaintext until 2026-08-09): revoke it in the Supabase dashboard rather than rotate it. It
  is not the token the `supabase` CLI uses (`~/.supabase/access-token` differs), so revoking it
  does not log the CLI out.
- **project-p canonical endpoint**: `https://app.project-p.app/api/mcp` with `PORTAL_API_KEY`
  ending `…b2dc`. The old `project-p-app.vercel.app` pair is **stale** — never reintroduce it.

**Runtime notes (not config bugs):**
- Each `supabase-project-p*` server needs its own one-time OAuth the first time it is used in its project.
- `~/.claude.json` still contains two **legacy** backslash project keys for old 31DAP paths.
  They are unrelated to active projects and harmless; sweep only if asked.

---

## Two propagation mechanisms (this is the key insight)

Config splits into two kinds, each needing a different mechanism:

| Config kind | Files | Mechanism | Why |
|---|---|---|---|
| **File-based**: skills, hooks, plugins, settings *fragments* | dirs / standalone files | **symlink** from forge | The agent reads the file as-is; a link makes the forge copy the live copy. Edit once → seen everywhere instantly. |
| **Machine-owned**: MCP servers, permissions, enable/disable lists | `~/.claude.json`, `settings.local.json`, `.codex/config.toml` (the full list heads `forge/sync.py`) | **generate / sync** from the canonical forge registry | These files are *rewritten by the agent itself* and are *per-project keyed*. You cannot junction them — the agent would clobber the link. They must be **regenerated** from a source. |

> **Status (2026-06-09): BUILT and live.** Both halves below are implemented — skills via
> symlinks, MCP/permissions/plugins via the generator.

---

## Current state (built + live)

### Claude Code
- **Skills**: per-skill symlinks — `~/.claude/skills/<name>` →
  `forge/skills/<name>`, maintained by `relink_skills.py` (a dry-run until `--apply`;
  `forge skills --apply` runs it). Per-project skill *visibility* is then trimmed via generated `skillOverrides`
  (see Per-Project Skill + Plugin Trim below).
- **MCP / permissions / plugins**: generated from `config/` by `sync_agent_config.py` at
  SessionStart. It writes the canonical forward-slash project key in `~/.claude.json`
  (`mcpServers` subset), the per-project `settings.local.json` overrides (`enabledPlugins`
  whole-object + `skillOverrides` + the `.mcp.json` approval keys `enabledMcpjsonServers` and
  `enableAllProjectMcpServers`, which Claude Code reads from there and strips from `~/.claude.json`), and dedupes
  any case/slash project-key duplicates.

### Antigravity (historical: removed 2026-06-22)
- `.antigravitycli/{skills,hooks}` + `.gemini/memory` → symlinks into the source repo.
- **Hook Translation (2026-06-18)**: Hooks are translated and synced bidirectionally between the agent-agnostic `.agents/hooks.json` and `.gemini/settings.json`. An `auto-sync-config` hook is automatically injected into Antigravity's `SessionStart` event so that configurations and hooks refresh globally every time a session boots up.
- `.antigravitycli/settings.json` + `.gemini/mcp_config.json` → generated (mcpServers subset +
  trust refs; preserves `tools`/`permissions`/`hooks`).

### Secrets
- The store is the TL;DR's. After rotating a key, regenerate the `credentials/secrets.env` mirror.
  The old `.secrets/` is now a symlink to `credentials/oauth/`. SSH/AWS are unused — all git
  remotes are HTTPS; GitHub auth is `gh auth login`.

---

## Invariants (lessons from the 2026-06-04 split-brain bug)
- Exactly **one** `~/.claude.json` project key per project, **forward-slash** path. The generator
  detects + collapses case/slash duplicates (e.g. the 2026-06-09 `project-n-control` sweep).
- Generated files are **idempotent** and **atomic** (temp→replace), with a `.bak` written once,
  ever; canonical source (`config/`) wins.
- Never emit an MCP server with an empty/missing token env.
- **User scope (`~/.claude.json` top-level `mcpServers`) stays EMPTY** (enforced 2026-06-11).
  Every server is project-assigned per-project; anything at user scope leaks into ALL projects.
  `sync_agent_config.py` clears it on every run, so a stray `claude mcp add -s user` / Antigravity /
  manual edit gets swept next SessionStart. Give a project a server via its project, never user scope.
- **claude-mem stores were centralized in `forge/data/memory/<name>/` by design (now `~/archive/forge-claude-mem`, moved out on 2026-10-25)** — they moved
  there from project-L on 2026-08-28 via `scripts/sync/migrate_memory_stores.py` (removed 2026-09-26:
  since the retirement no worker writes to them, so a plain copy is safe); forge's own store is the one exception, in forge's repo (decision
  2026-06-09). Config lives per-project dir (`<project>/.claude/settings.local.json`), but the
  memory SQLite stays central — private, kept out of every deployable repo (no `.gitignore` /
  `.vercelignore` leak risk across product repos like personal-web / project-p-hero / project-v), and one
  backup target. Do NOT relocate stores into individual project dirs.

---

## Measured facts the harness depends on

These facts were recorded on this machine between 2026-09-28 and 2026-10-08, each with the date or version its source gives; one is documented rather than measured, and says so. A newer version may differ: re-measure before building on one.

**Claude Code** (versions 2.1.280 and later)
- (2.1.280) A session started in a linked worktree reads the main checkout's `.claude/settings.local.json`, and a `settings.local.json` inside the worktree adds on top. Project hooks therefore reach worktree sessions.
- Worktree isolation refuses, from an isolated agent, any command that wraps git (a script that runs `git push` for it), with "a worktree-isolated agent's git operations must target its own worktree" (2026-10-07). An isolated agent commits on its branch; the session that launched it pushes and opens the PR.
- (2.1.280) When a subagent stops, Claude Code does not call the WorktreeRemove hook and keeps a worktree that a WorktreeCreate hook made. Cleanup is the project's job.
- "Read-only" tools are not confined to the working directory: with only Read, Grep and Glob allowed and no deny rules, Grep found a token in `/proc/self/environ` and Read read files in the home folder. Deny rules with absolute `//` paths hold, including through symlinks and `..` (2026-10-01, `claude -p` with test values).
- Denying a tool by name is not a tool set: with Bash denied, the Monitor tool still ran a shell command. A session that must be read-only fixes its tools with `--tools` and checks the list in the session's init message (2026-10-02).
- A wildcard agent deny (`Agent(<prefix>-*)`) is not honoured; one rule per agent is.
- Documented, not measured here: turning a skill off through settings does not touch skills that come from plugins.
- In headless mode, approving or not approving a server from a project's `.mcp.json` does not keep it out; listing it as disabled does.
- A message sent with SendMessage to an agent that is still running is queued, and lost if the agent stops right after; resend it after the agent delivers. An agent stopped by hand cannot be resumed; one cut by the usage limit can.
- Resuming a workflow without its `args` fails ("undefined is not an object (evaluating 'args.units')"); pass them again.
- Model-graded checks and evaluations are spent from the plan's usage and its weekly limit, not billed in dollars; count them as usage.

**Git and test suites**
- A suite that creates repositories, run from inside a git hook, inherits `GIT_DIR` and `GIT_INDEX_FILE`; in a linked worktree those are absolute, so the suite's `git init` and `git commit` hit the real repository (seen: `core.bare = true` in the shared config, stray commits and branches). Clear every `GIT_*` variable before such a suite, and compare refs, config, hooks and the worktree list before and after it.
- `git patch-id --stable` ignores whitespace, so two different indentation changes get the same id. To carry a review verdict from one commit to another, use `--verbatim`, and never for binaries.
- Agents that review a branch need three-dot diffs (`base...head`); two-dot diffs showed them changes that were not there.
- A reviewer or helper agent works in a folder of its own, with absolute paths. A failed `cd` once sent a read-only reviewer's writes into the main checkout, and a clone shared by reviewers was deleted mid-review with their reports in it.

**GitHub** (2026-10)
- With a ruleset that requires a pull request but no approval and no status check, and Actions allowed to approve pull requests, a workflow on the PR's own branch can approve and merge its PR during its CI run. A required status check closes it.
- A repository secret reaches every job of every pull request from the same repository. A secret only the default branch may use goes in an environment whose deployment branches are the default branch only, and the environment is created with that policy before the secret: a workflow that names an environment that does not exist creates it unprotected.
- `GITHUB_TOKEN` cannot change `.github/workflows/`, but on an unprotected default branch it can push any other file, including scripts a privileged job runs.
- A job that hits its `timeout-minutes` ends `cancelled`, not `failure`.
- `dorny/paths-filter` on a push, with `persist-credentials: false`, needs `fetch-depth: 0`; on pull requests it uses the API and the problem does not show.
- The activity API records a branch's first push as `branch_creation`, not `push`.
- `anthropics/claude-code-action` splits `claude_args` with shell-quote, so a single quote inside an interpolated value adds options to the command line.
- A third-party reviewer's status can read success when it skipped the review (CodeRabbit: "Review skipped" for a merged PR, its hourly cap or a bot author). A merge gate reads the status description, not only the state, and accepts a skip only where a skip is expected.

**Dependabot** (2026-10)
- The `npm` ecosystem covers pnpm.
- An `ignore` with no version range does not stop security updates; one with a range does.
- Ignoring a major version makes Dependabot offer the previous major as a "minor".
- An ignore command given in a PR covers only that PR's packages.
- A group's exclusion covers direct dependencies only.
- A package whose newest release is a major leaves the minor group and arrives alone.
- After a configuration change Dependabot closes the old group PR and opens a new one.

**This machine**
- `/tmp` is a 16 GB tmpfs and fills up; large output goes to a folder under `~/.cache/`.
- A hook runs with the hook environment's PATH, not the interactive shell's: a Stop hook that found the system Node 22 instead of the project's mise Node hung and exited 124 on every turn. A hook names its interpreter or puts the project's toolchain first.
- Codex outside a git repository needs `--skip-git-repo-check`.
- An install script that downloads a binary without checking it runs unverified code wherever it runs; in a build, that is with the build's secrets. Pin the version and check the checksum, or do not use the script.

## Per-Project Skill + Plugin Trim (Approach A) — added 2026-06-08

**Problem.** MCP servers are per-project (projects). But **skills and plugins are user-global** in
Claude Code: every entry in `~/.claude/skills` is a symlink from `forge/skills`, and `enabledPlugins` lives in `~/.claude/settings.json`. They load in *every* project.

**Rejected approach: `CLAUDE_CONFIG_DIR`.** Empirically (CC 2.1.168, 2026-06-07) it relocates
`.claude.json` / settings / sessions / MCP but **NOT skills or plugins** — those resolve from the
real `~/.claude` regardless of `CLAUDE_CONFIG_DIR`, `USERPROFILE`, or `HOME`. See the BLOCKED plan
`docs/archive/project-l/2026-06-07-per-project-config-home-isolation.md` (in the data history).

**Chosen approach: generated per-project overrides.** For dev projects we generate, into each
project's gitignored `<project>/.claude/settings.local.json`:
- **`enabledPlugins`** — the FULL canonical plugin map with that project's wanted plugins `true`
  and all others `false`. Must be whole-object: CC ignores per-key partial overrides (bug #40826).
- **`skillOverrides`** — every user-global standalone skill set to `"off"`, EXCEPT names the project
  defines in its own `.claude/skills/` (those survive). `skillOverrides` (CC ≥ May 2026) hides
  user-global skills per-project by name; built-in bundled skills (`/run`,`/review`…) can't be
  hidden (harmless, kept).

**Every project is trimmed:** every project carries both `skills_keep` and `plugins_keep`. forge,
which authors the skills, still keeps every global one through the wildcard (see the
`skills_keep: ["*"]` paragraph below).

**`skills_keep` flapping fix (2026-06-14).** `write_settings_local()` (`forge/skills.py`)
FULL-REPLACES `skillOverrides` every SessionStart (incl. `/clear`/resume/compact) = "all globals
off EXCEPT project-local + `skills_keep`". So any skill absent from `skills_keep` is disabled on
the next `/clear`, and in-session on-toggles are wiped. Cure: declare what a project keeps in its
project's `skills_keep`. The projects list the common baseline + per-project extras (`skill_keep.extras` in `config/forge.json`), computed when the
project is read.
Never rely on in-session toggles to keep a skill.

**One git repository per project (`project roots` row of `forge doctor`, `nested_project_roots` in
`forge/cli.py`).** `skillOverrides` of an outer project switch off the skills that are not its own, Claude
Code applies the outer project's settings inside a nested directory, and an outer `"off"` wins over an inner
`"on"` (tested with `claude -p` on a toy tree, 2026-10-23). A project with skills of its own inside another
project's git repository therefore never sees them: the row FAILs on it. A nested project with no skills of
its own, one with its own repository and one in a repository no project owns are fine. Standard: `git init`
in the nested directory, ignored by the outer repository (`scripts/tools/split-nested-repo.sh` keeps the
history). `skills/new-project` makes every project its own repository.

**Single source of truth.** Each trimmed project in `config/projects/<project>.claude.json` carries
a `plugins_keep` array. `write_settings_local()` in `forge/skills.py` reads the plugin
universe from `~/.claude/settings.json`, the global skill names from `~/.claude/skills`, and the
project's own skills from `<project>/.claude/skills`, then merge-writes the two keys into the
project's `settings.local.json` (preserving other keys). Runs at SessionStart, so a global skill
linked by `forge skills` is hidden in trimmed projects at the next launch.

**`common_plugins` — a plugin every project keeps (2026-08-17).** `config/forge.json` (`skill_keep`) carries a
4th layer, `common_plugins`, union-merged into every project's `plugins_keep`, minus that
project's `common_opt_out` entries.
Unlike `common_skills`/`common_permissions`/`common_env` it **ignores `common_exclude`**: the client
sites are excluded from the research/skill surface, not from fleet-wide output behaviour.
Its one member is **`ponytail@ponytail`**, which starts every session off (`PONYTAIL_DEFAULT_MODE=off` in
`user_settings.env`; decision of 2026-10-21 in `docs/archive/unify-plan.md`, in the data history). To add another fleet-wide plugin:
install it user-scope, append it to `skill_keep.common_plugins`, then
`sync_agent_config.py --apply`. **caveman** (compressed replies, a member from 2026-08-17) was switched off on
2026-10-14 and removed with its forge integration and its house-rules overlay hook on 2026-10-21: measured
over 2,158 turns it did not shorten replies (0.99x) and cost 4-6% of output tokens in context. The house
rules it carried live in `~/.claude/CLAUDE.md`.

**Add / adjust:** edit (or create) `config/projects/<project>.claude.json` with `plugins_keep`
(+ `servers`), then `python scripts/sync/sync_agent_config.py --apply`. To un-trim a project,
remove `plugins_keep` and delete the `enabledPlugins`/`skillOverrides` keys from its settings.local.json.

**`skills_keep` (allowlist) — choose which GLOBAL skills survive in a project.** By default a
trimmed project hides ALL global skills (off-list = all globals minus the project's own). Add a
`skills_keep` array to the project to whitelist specific global skills that stay available there:
the generator computes `skillOverrides = globals − project_own − skills_keep`. A project may carry
`skills_keep` with or without `plugins_keep` (either key triggers override generation).

**A project that stands on its own (project-p, 2026-09-28).** These switches let a repo that owns
its engineering system take only the machine-local layer from forge:

- `skill_keep.common_opt_out` in `config/forge.json` — per-project names the COMMON layer must not add back
  (and strips from the project). Narrower than `common_exclude`, which drops the whole layer.
- `writes_tracked_files: false` in the project — forge writes nothing git tracks in that repo:
  no CLAUDE.md pointer, no AGENTS.md symlink, no `.gitignore` line. A
  generated file the repo's own ignore rules do not cover (`git check-ignore`) is not written.
**`ui: true` (project field, `lib.PROJECT_FIELDS`).** The verdict page is the design plugin's: a project that lists
`"plugins": ["design"]` gets the plugin's paragraph in its forge pointer block in `CLAUDE.md` (`AGENTS.md` links to it):
a visual choice for the owner goes on a verdict page, never into a chat question; write `decisions.json` in a folder, run
`python3 <forge>/plugins/design/scripts/design.py verdict <folder>`, end the message with the open line it
prints (format: `plugins/design/verdict/README.md`). A project that names its own command for it in its `CLAUDE.md`
takes precedence. `forge config NAME --on option:ui` sets the field. `verdict_command` (project field, a non-empty string such as
`pnpm verdict <dir>`), beside `ui`, makes `sync_system_doc.py` (`ui_paragraph`) write a paragraph naming that command
and saying to use it, with or without the plugin. A plugin paragraph that opens with the same bold words (`UI_LEAD`) is then
left out, so the project has one; the plugin's other paragraphs stay.

Permissions are union-merged, so a row a project adds to `permissions` (or
`additionalDirectories`) survives a revert of the project. Rolling back means deleting the row
from the project AND from that project's `settings.local.json` by hand; the generator never adds
back a row the project no longer lists. The tombstone lists that used to do this
(`settings_remove_permissions`, `settings_remove_mcp_names`, `hooks_remove_commands`) were
removed on 2026-09-29, after a check found none of their 35 entries still present in any
project; so was the `agent` key, which was `claude` in every project.

**`skills_keep: ["*"]` — keep-all wildcard (2026-09-01).** `["*"]` keeps EVERY global skill while
`plugins_keep` still trims plugins: the generator writes no `skillOverrides` at all and deletes any
stale one left in `settings.local.json`. forge is the case it exists for. forge pins `plugins_keep`
(only to hold the memory-capture plugin off — `openviking-memory` then, `hindsight-memory` now) and that alone switched trimming on, so its missing
`skills_keep` hid all 68 globals in the repo that authors them — "untrimmed" in its project doc,
fully trimmed in fact. Naming the 68 instead would go stale the next time a skill is authored here.
`skills.resolve_lists` skips the `common_skills` union for a `["*"]` project (already implied) and
`verify_skill_refs.py` treats `*` as a wildcard, not a dangling name. Note that other names listed
beside `*` are not checked — the wildcard makes them redundant anyway.

**Vault (Claudian) — study env + dedicated memory (2026-06-09).** The vault is no longer
full-butler; it's a trimmed study env, with what it keeps in `config/projects/learn.claude.json`
(`skills_keep`, `plugins_keep`). Its memory was claude-mem-lite (a dedicated claude-mem store,
`claudian`, until 2026-09-12; `tutor` after that); it has none since 2026-11-12 (`_memory_doc` of
`config/projects/learn.claude.json`).

**Project-scoped memory.** Which project uses claude-mem-lite, which uses Hindsight and which has
none: "Memory backends are project-scoped" in `AGENT-SYSTEM.md`. project-L's
memory is the Hindsight bank `owner`; OpenViking held that role from 2026-08-31 to 2026-09-17.
From 2026-09-17 the bank lived in the home-server, shared with Hermes; both containers were destroyed
on 2026-10-05, and the bank moved to this laptop's local daemon. Where each bank is served from is
`config/hindsight-coding-agents.json`. On 2026-09-17 the per-agent
hindsight-memory plugin was replaced by `@vectorize-io/hindsight-coding-agents`, which does both
halves; the plugin is out of `plugins_keep` and disabled. Its MCP server reaches project-L as the
`hindsight-coding-agents` registry entry rather than the `claude mcp add --scope user` its
installer performs, which this generator clears every run. One non-obvious thing makes it work and
will be undone by re-running its installer: its SessionStart hook is deliberately NOT installed (on
a bank with no knowledge pages it suppresses the first prompt's injection). The home-server server
also needed its reranker cap cut from 150 candidates to 20 (it was 99.6% of a 12-22 s recall,
against a 7 s budget compiled into the package); the local daemon's reranker is described in
`config/systemd/hindsight-local.service`. Full record: the home-server repo,
`docs/architecture/hindsight-coding-agents.md`.

**claude-mem (thedotmack) was retired on 2026-09-25** (The owner: "claude mem no lo usamos mas
realmente"). Removed that day: the Claude Code plugin and its `thedotmack` marketplace (472 MB of
cache), the Codex plugin and its local marketplace (146 MB), its five Codex hook trust records, the
running workers, the six `claude-mem*` registry servers, every project grant, the derived
`CLAUDE_MEM_DATA_DIR` / `CLAUDE_MEM_WORKER_PORT` env and Codex `mcp-search` blocks, the user-scope
schema-audit hook (now warded off both agents), and forge's own SessionStart scripts
`reap_claude_mem_worker.py` (wedged-worker reaper, from the 2026-06-11 Windows socket bug),
`sync_claude_mem_store_settings.py` (capture exclusions) and `strip_claude_mem_plugin_mcp.py`, plus
`claude-mem-launcher.cjs`, `update_claude_mem_marketplace.sh` and `check_capture_exclusions.cjs`.
The stores stayed under `forge/data/memory/<name>/` (git-ignored) as an archive, and since 2026-10-25 sit in `~/archive/forge-claude-mem`:
at retirement home-server held 5562 observations, project-o-server-project-o 9629, dev 282, store-j 693,
project-p none. `git log` before this date has every removed piece.

**Note:** this trims the *butler* skills (the global symlinks). The dev plugins each
project keeps (vercel/shadcn/playwright/etc.) remain available — that's intentional for dev work.

## MemPalace: the memory of the code projects (retired, D190)

Moved to `docs/archive/config-architecture-mempalace.md` (in the data history). The code projects keep claude-mem-lite.

## Research layer — Agent Reach (added 2026-08-09)

**Problem it solves.** Only the projects whose `servers` names `firecrawl`
(`config/projects/*.claude.json`) had a web-retrieval MCP. The rest — including every dev
project and the vault — had none at all, just the built-in `WebSearch`/`WebFetch`. Research
capability was therefore accidental and unequal across the fleet.

**What was installed.** [Agent Reach](https://github.com/Panniantong/Agent-Reach) v1.5.0 — a
*selector / installer / health-checker*, **not** a wrapper. It picks and probes the most
reliable backend per platform; agents then call the upstream tools directly.

| Piece | Where | Install command used |
|---|---|---|
| `agent-reach` CLI | `~/.local/bin` (isolated uv tool venv at `~/.local/share/uv/tools/agent-reach`) | `uv tool install "agent-reach @ https://github.com/Panniantong/agent-reach/archive/main.zip"` |
| `mcporter` + Exa MCP | npm global (mise shim); config at `~/.config/mcporter/mcporter.json` | `npm i -g mcporter` + `mcporter config add exa https://mcp.exa.ai/mcp --scope home` |
| `opencli` | npm global | `agent-reach install --env=auto --system --channels=…` |
| `twitter` (twitter-cli) | `~/.local/bin` | same |
| `yt-dlp`, `gh`, `feedparser` | already present / bundled in the venv | — |

`uv` was used instead of the documented `pipx` (not installed) and instead of bare `pip`
(would land in the mise-managed Python 3.14). The venv is fully disposable:
`uv tool uninstall agent-reach` removes it with all its dependencies.

**Channel status** — verified by running each command, not by trusting `doctor` (which is
deliberately conservative: it never runs a platform command or reads a cookie, so a working
channel still reports `warn`).

| Live | Needs a login | Not configured |
|---|---|---|
| web (Jina), Exa, GitHub, YouTube, RSS, V2EX, Bilibili search, **Reddit** search/read/subreddit, **Instagram** project/user | Facebook (all commands), Reddit `home`/`saved`/`subscribed`, Instagram `explore`/`saved`, Twitter/X (Cookie-Editor export), LinkedIn (`uvx mcp-server-linkedin --login`) | XiaoHongShu, Xueqiu, Xiaoyuzhou (deliberate) |

**OpenCLI needs Chrome, not a login.** It has no native-messaging host — the extension talks
to a local daemon on `127.0.0.1:19825`, so any Chromium-based browser works. The extension is
installed in **Chrome** (Web Store build v1.0.22, 2026-08-09); Chrome must be *running* for
any `opencli` command to work. Driving a real browser is precisely what defeats the 403s that
block server IPs, which is why Reddit search works while `reddit whoami` returns
`AUTH_REQUIRED` — no login, and none needed for research reads.

**The bridge-disconnect problem, and the `oc` wrapper (2026-08-09).** OpenCLI's browser bridge
intermittently reports `BROWSER_CONNECT`. `opencli daemon restart` does not fix it — the daemon
is healthy; the extension's MV3 service worker is gone. Invoking the browser binary restores it.
`scripts/tools/oc` wraps that: check bridge → wake if down → `exec opencli "$@"`. Symlinked to
`~/.local/bin/oc`, granted fleet-wide via `common_permissions`. **The skill tells agents to
always call `oc`, never `opencli`.**

> **Two wrong diagnoses, recorded so they are not repeated.**
> 1. *"Reddit and Facebook crash the bridge."* They don't — `reddit search` runs clean and
>    leaves the bridge up. Those commands merely happened to follow a pause.
> 2. *"The worker sleeps after ~30s idle."* Disproved by a controlled test: polling only the
>    daemon's `/status` endpoint (which never touches the extension) the connection survived
>    **7+ minutes** of zero opencli activity. Note the first test was invalid because it polled
>    with `opencli doctor`, whose connectivity check round-trips through the extension and so
>    kept alive the very thing it was measuring.
>
> The real trigger is **not established**. The wrapper does not need to know it — it checks and
> repairs. Do not write a new theory into this doc without a controlled test behind it.

The wake is two-stage: `--no-startup-window` first (verified to create no window across 3
calls), falling back to the bare invocation (verified to work, but costs one window per call)
only if the bridge is still down. Common case is window-free; the fallback stays correct.

Separately, heavy sites (Facebook, sometimes LinkedIn) drop the connection mid-navigation
unless the tab is visible — add `--window foreground` for those.

Distinguish `BROWSER_CONNECT` (bridge — `oc` fixes it) from `AUTH_REQUIRED`/exit 77 (not
logged in — the owner's call, not something to work around).

**Verified session state 2026-08-09:** logged in on X (`danitrrga_2`), Instagram, Facebook and
LinkedIn; **not** on Reddit — which needs no login for search/read anyway.

⚠ **The Spanish-UI failure mode.** Several OpenCLI adapters wait for literal **English** UI
strings (`dist/src/browser/dom-helpers.js` → `Text not found: <text>`), and the owner's LinkedIn
and Facebook render in Spanish. `linkedin search` dies on `Text not found: Jobs` (the page says
*Empleos*); `linkedin profile-read` returns name+headline but empty about/experience/education
(*Acerca de / Experiencia / Educación*); `facebook profile` returns `name: Notificaciones` and
`facebook search` returns the filter bar (*Todo*, *Publicaciones recientes*).

This was first misread as "the Facebook adapter is broken" — it isn't; it is locale-sensitive.
Switching the **account** display language to English on those two sites should fix all of it.
Adapters that read APIs or stable DOM structure (`reddit`, `twitter`, `instagram`,
`linkedin people-search`/`whoami`, and every research adapter) are unaffected.

**OpenCLI carries ~190 adapters, not the 15 Agent Reach documents.** This turned out to be the
larger half of the value and it changed two decisions:

- **Twitter/X no longer needs cookies.** `opencli twitter search/thread/article` reaches the
  same content through the live Chrome session, so the Cookie-Editor export +
  `agent-reach configure twitter-cookies` path was **not** used — nothing is stored on disk.
  `twitter-cli` stays installed as a headless/server fallback only.
- **LinkedIn no longer needs an MCP server.** Upstream's `mcporter config add linkedin` +
  `uvx mcp-server-linkedin@latest --login` route was **not** installed; `opencli linkedin`
  covers profiles, people search, jobs and inbox off the same session.

Zero-login adapters verified 2026-08-09: `arxiv search`, `pubmed search`, `hackernews search`,
`stackoverflow search`, `github-trending repos`, `npm search`, `nvd cve`. Command names are not
uniform across adapters (`github-trending` uses `repos`, `nvd` uses `cve`) — the skill tells
agents to run `opencli <adapter> --help` rather than guess. `semanticscholar` throttles
anonymous traffic (HTTP 429, wants a free API key) and is documented as "use another adapter".

> ⚠ **OpenCLI exposes `[write]` commands** that act as the owner on his own accounts
> (`reddit comment/upvote/subscribe`, `instagram like/follow`, `facebook add-friend/join-group`).
> The skill forbids them; `common_permissions` grants a blanket `Bash(opencli:*)`, so the
> read-only rule lives in the skill prose, not in the permission layer. If that ever feels too
> loose, narrow the grant to per-verb rules.

**`MCPORTER_CONFIG` is mandatory, not cosmetic.** agent-reach's doctor probes the pre-0.8
mcporter path `~/.mcporter/mcporter.json`; mcporter 0.13 writes the XDG path. Without the
var, Exa *works* but doctor reports the channel `off` — and the skill instructs agents to
route by `active_backend`, so they'd skip the best search backend they have. A symlink is
not a workaround: agent-reach reads that file with `read_small_text_no_follow`, which
refuses symlinks by design. It is therefore set fleet-wide via `common_env`.

**Two skills, one source of truth.**
- `skills/agent-reach/SKILL.md` — the router authored here (retrieval order, which tool for
  which job, read-only rule, the firecrawl-vs-Jina split). `references/` is upstream content,
  left verbatim so upstream updates apply cleanly. `UPSTREAM-SKILL.md` is the pristine v1.5.0
  copy kept as a diff baseline.
- `skills/research/SKILL.md` — rewritten. It previously referenced Open Notebook
  (`search_knowledge` / `create_note` / `add_source` + a notebook routing table), all retired
  2026-06-22. It now uses relevant project context/memory plus current public evidence and saves to
  Obsidian only on explicit request.

> ⚠ **`agent-reach install --system` overwrites `skills/agent-reach/SKILL.md`.** The upstream
> installer writes `~/.claude/skills/agent-reach/SKILL.md`, which now resolves *through the
> relink symlink into this repo*. After any install/update run, `git diff skills/agent-reach/`
> and restore this repo's version if it was clobbered.

**Propagation.** `agent-reach` and `research` reach every project outside `common_exclude` through `common_skills`, and
the research CLIs and `MCPORTER_CONFIG` through `common_permissions` and `common_env`. The
members and the excluded projects are the tables themselves, in
`config/forge.json` (`skill_keep`); AGENT-SYSTEM.md § The COMMON layer explains the layer.

**No MCP registry entry was added.** Exa is reached through the `mcporter` CLI, not as a
Claude MCP server, so `config/mcp-registry.json` is untouched. If Exa is ever wanted as a
first-class MCP server, add it to the registry and the relevant projects instead — do not
hand-add it with `claude mcp add`.

### ECC harness in project-p (2026-06-08)

project-p has the [ECC](https://github.com/affaan-m/ecc) agent harness installed **project-scoped**
(target `claude-project`, profile `minimal` — no hooks): 21 skills under `.claude/skills/ecc/`,
64 agents in `.claude/agents/`, 84 commands in `.claude/commands/`, rules under `.claude/rules/ecc/`.
All namespaced/non-colliding with project-p's own surfaces; `settings.local.json` (the trim) untouched.
Install-state at `.claude/ecc/install-state.json`. ECC's skills are *project* skills, so the
butler `skillOverrides` don't hide them (intended). Re-clone + `install.ps1 --target claude-project
--profile minimal` (run from project-p) to update; the install is self-contained copies (no link to
the clone). Do NOT use the global `claude` target — it would pollute `~/.claude`.

> **Linux migration (2026-06-22):** the ECC **plugin** is NOT installed on Linux (only
> `claude-mem`, `rust-analyzer-lsp`, `context7`, `code-review` are), so ECC's `node -e` hook
> bootstraps in `project-p/.claude/settings.json` could not resolve `CLAUDE_PLUGIN_ROOT` and were
> dropped. ECC's *skills/agents/commands* are plain file copies and still work. project-p's hook
> **harness** was rebuilt to point at the Linux hook ports — see the Hook harness section below.

## Hook harness (Linux-native; ported from Windows 2026-06-22)

The hooks (store-J security/context/memory) were authored on Windows
(`powershell …~/.claude/hooks/*.ps1`, `node.exe …\*.js`, `bash.exe …\*.sh`). On the
Linux box those paths are dead and **`pwsh` is not installed**, so `.ps1` hooks cannot run at all.

**Where the hook scripts live (single source of truth):** `forge/hooks/` — a flat dir holding the
Linux implementations (`ls hooks/`; the `test_*.py` beside them are their tests). **Every file
in `hooks/` is referenced by some settings.json — that is the rule.**
Removed 2026-08-27 as unwired anywhere: `hooks/config.yaml` (stale Hermes manifest), and `memory_nudge.py` (it nudged toward `memories/`,
which CLAUDE.md forbids writing).

**The one hook that is not in `hooks/`:** the curfew adapter. It moved out on 2026-09-20 to the
project-n-control repo, which deploys it root-owned to
`/usr/local/lib/project-n/project_n_adapter.py`, and its `USER_HOOKS` row in
`forge/hooks.py` wires that deployed path. Here it sat in a user-writable directory, which
made the component that decides whether a prompt is refused rewritable with no password by the
person it exists to bind. The consequence for this repo: the hook-manifest tripwire in
`security_audit.py` no longer covers it — root ownership does. Nothing in `hooks/` should carry
that name again.

**Golden rules for hook commands (all settings files):**
1. **Absolute paths only.** Claude Code cascades hooks down from ancestor `.claude/` dirs, so a
   session started in a subfolder runs the command with that subfolder as cwd. A relative
   `python3 hooks/x.py` then resolves under the wrong dir and the hook errors out, **blocking the
   prompt**. Always `python3 ~/dev/Projects/forge/hooks/x.py`. (`$CLAUDE_PROJECT_DIR`
   is NOT a fix — it points at the launch dir, i.e. the subfolder.)
2. **Linux interpreters.** `.py`→`python3`, `.js`/`.cjs`→`node`, `.sh`→`bash`. Never `powershell`,
   `cmd /c`, `node.exe`, `bash.exe`, `C:\` paths, or `%VAR%` Windows env refs.
3. **Curfew is the project-n subsystem**, not a hook — `curfew_guard.ps1` is archived, superseded
   by `scripts/project-n` + systemd.

**What is wired where:**
- **Every session, user scope (`~/.claude/settings.json`, `~/.codex/hooks.json`)** — one table,
  `USER_HOOKS` in `forge/hooks.py`: each row is event, command, timeout, marker, matcher and
  which agents get it, with the reason for the hook as a comment above it. `reconcile()`
  keeps exactly one conforming entry per row, repairs a relocated script, a changed timeout or a
  wrong matcher, drops duplicates, and never touches an entry without the row's marker (herdr's).
  `HOOK_WARDS` strips the hindsight SessionStart hook from both agents on every run. Each file is
  loaded and written once, and not written at all when nothing changed. Until 2026-09-25 this was
  thirteen near-identical functions, each reloading and rewriting `~/.claude/settings.json`. To add
  a user-scope hook, add a row.
- **The session sync** is the user-scope `forge session-start` row above (SessionStart, matcher
  `startup`, Claude only; the two steps of `forge sync`, then the read-only toolchain check), scoped to the session's own project. Until 2026-09-29 the generators
  sat in project-L's and forge's `.claude/settings.json`; both files now carry no hooks.
- **project-L (store-J), `.claude/settings.local.json`** — PreToolUse (`guard_tool_use`),
  PostToolUse (`audit_tool_use`,
  `track_skill_usage` + cache-refresh matchers).

**`guard_tool_use.py`** (the PreToolUse security guard) blocks dangerous shell (base64→shell,
netcat, `/dev/tcp`, OOB-exfil domains, `.env`/SSH-key harvesting), protected-file writes/reads
(`.env`, `.ssh/`, `credentials.json`, `id_rsa`, `.pem`/`.key`, `.mcp.json`, browser profiles), and
logs MCP-allowlist deviations. The MCP allowlist defaults to **warn** (`STORE_J_GUARD_ALLOWLIST=enforce`
to hard-block) so store-J's broad legitimate tool use isn't blocked. Global bypass: `STORE_J_GUARD_BYPASS=1`.
Do NOT add `.claude/settings.json` to its protected list — config work edits those.

**Propagation to Gemini/Antigravity (historical: removed 2026-06-22 with that support; neither
function below exists any more).** `scripts/sync/sync_agent_config.py` built each project's
`.gemini/settings.json` + `.antigravitycli/settings.json` hooks from the clean sources
(`.agents/hooks.json`, `.claude/settings.local.json`) **and** carried forward any pre-existing hook
block. To stop Windows cruft from surviving, `sanitize_hook_block()` ran on every write and
`translate_hook_command()` **repointed** each command to its Linux implementation rather than dropping
it: `C:\…\hooks\X.ps1`→`python3 <ROOT>/hooks/X.py` (when a port exists), `node.exe X.js`→`node
<ROOT>/hooks/X.js`, `bash.exe X.sh`→`bash …`, Windows/relative `scripts/…` → absolute under ROOT.
Only genuinely-superseded hooks are dropped (curfew, and `.ps1` stubs with no Linux port:
`verify_hook_integrity`, `fix_mcp_approvals`, `sync_permissions`, `security_audit`). This is
idempotent and self-healing — it runs at every SessionStart, so stale Windows entries cannot
reaccumulate.

### The consent window: `production` and `config/gateway.json`

`integrations.consent` (absent counts as off) adds one `PreToolUse` row to `~/.claude/settings.json`:
`guard_tool_use.py --consent`, matcher `Bash|mcp__.*`, `onFailure: "block"`. Nothing else is generated for
it: the hook reads the two sources below on every call, so editing either needs no `forge sync`.

- **`production`** (project field, validated by `project_error`): `{"branches": [str], "commands": [str]}`,
  both optional, no other key, every string non-empty. `branches`: a `git push` to one of these in this
  project's checkout (or a worktree of it) is asked about. `commands`: a command prefix (`gh pr merge`,
  `vercel --prod`, a deploy script) or an exact MCP tool name `mcp__<server>__<tool>`. An MCP tool resolves
  to the project whose `commands` names it, so each project's own server (`<service>-<project>`) belongs to
  one project. A project reached through an unpinned plugin names the plugin's tools
  (`mcp__plugin_vercel_vercel__*` for project-a). A script that pushes inside itself is invisible to the
  matcher; name the script in `commands`.
- **`config/gateway.json`** (private data, template `examples/gateway.json`): `consent.adapter` (`"omarchy"`
  or a path inside `scripts/consent/`), `consent.timeout_s` (below the hook's 300 s cap) and `consent.rules`
  (`id`, `match` of `production.branches` or `production.commands`, `label`, non-empty `risks` shown in the
  window). Unknown keys are an error. With the file broken or missing every Bash and MCP call is refused with
  `CONSENT_ERROR`; the way out is in AGENT-SYSTEM.md, "The consent window".

### Forge-owned plugins: `local_plugins` (2026-11-06)

A folder under `plugins/` that is a directory marketplace (a `.claude-plugin/marketplace.json` whose name is also the name of its one plugin) is loaded by Claude Code once the machine's registry, `~/.claude/plugins/known_marketplaces.json`, holds the folder. The registry is machine-wide, so one registration serves every project; which project loads the plugin is `enabledPlugins["<name>@<name>"]` in its `settings.local.json`, written from `plugins_keep` (the name goes into every project through `skill_keep.common_plugins`, or into one project by hand). Measured on Claude Code 2.1.308 (`framework-discuss/archive/research/cache-tax-medidas.md`, in the data history): declaring the marketplace in a settings file does not load it; `claude plugin install` is not needed and enables the plugin in the user's settings, so a project that does not list it would get it; `claude plugin list` shows nothing for a plugin loaded without install. `forge/marketplace.py` holds the primitives the plugin step (`forge/plugins.py`) calls; one runs `claude plugin marketplace add <folder> --scope local` in a throwaway folder (`--scope local` writes `<cwd>/.claude/settings.local.json`, and every real folder is a generated file's). `local_plugins` in `config/forge.json` is not read any more: while it is not empty, `forge sync` prints a line and the `local plugins` row of `forge doctor` is a FAIL; `forge plugin add NAME --edit PATH` links such a folder. Undo: `claude plugin marketplace remove <name>`.

### The framework step and the `framework` section of `config/forge.json`

`forge/framework.py` is one step of the sequence in `forge/sync.py`, run per project **right after
`settings.local.json`**, because that file carries part of its output (the order inside `_run`: MCP servers in
`~/.claude.json`, the memory invariant, `settings.local.json`, then the framework step, then the Codex project
files). `framework.plan(prof, name)` decides without writing; `framework.with_env` adds `LINEAR_API_KEY` to the
project's env for `write_settings_local`; `framework.write` then prints and writes the rest. Each of its writes is
a claim of part `framework` (`forge/owned.py`), so `forge uninstall` and a project switched to `false` take out only
what forge wrote and still holds.

- **Inputs.** The project's `framework` (bool; absent is `false`), `factory` (`"off"` | `"trial"`),
  `factory_ui_bugs`, `checks`, `protected_paths`, plus `production`, `verdict_command`, `ui`, and `checks_quick`,
  `surface_context`, which no `PROJECT_FIELDS` row checks yet and which are copied as they are. Then the
  `framework` section of `config/forge.json`, and the integration switches (`lib.INTEGRATIONS`).
- **`framework` section keys** (all optional but `plugin_source`; a missing key is left out of the generated file, so
  the plugin's own default applies): `plugin_source` (`source: "directory"` and an absolute or `~/` `path`; no other
  source until the plugin is published), `models` (role to `{small, normal, big}` aliases), `limits`
  (`on`, `per_project`, `ram_min_free_gb`), `rounds`, `critique_rounds_unattended`, `factory` (the `ui_bugs` switch),
  `paths`, `linear.labels`. `examples/forge.json` has the empty template.
  The project's `factory` and `factory_ui_bugs` win over keys of the same name in the section's `factory` table.
- **Output.** `<project>/.claude/<plugin>.json` (schema 1: `project`, `factory`, `models`, `limits`, `rounds`,
  `linear`, `integrations`, `paths`), where `<plugin>` is the `name` of
  `<plugin_source.path>/.claude-plugin/marketplace.json`, which must be a plain identifier and list a plugin of that
  name; the file is git-ignored by a line in `.gitignore`, or in `.git/info/exclude` with `writes_tracked_files: false`.
  In `settings.local.json`: `enabledPlugins["<plugin>@<plugin>"]`, `extraKnownMarketplaces.<plugin>` and
  `env.LINEAR_API_KEY`. `integrations` in the file is `consent` and `notifications`, each
  from `lib.on` (a name forge has no switch for, `notifications`, is `false`).
- **Marketplace registration.** On `--apply` one `claude plugin marketplace add <path> --scope local` runs from the
  project's folder, while `~/.claude/plugins/known_marketplaces.json` lacks the marketplace at that path (a dry-run only
  prints the line; `claude` missing from PATH is a `!` line). Measured with Claude Code 2.1.308: `extraKnownMarketplaces`
  and `enabledPlugins` in `settings.local.json` without the registry entry do not load the plugin; with it, the next
  session installs it unprompted. Switching the framework off does not undo the registration (it is the machine's);
  `claude plugin marketplace remove <plugin>` does.
- **Permissions step (3.6).** `framework.permissions(prof, p, path)` reads `config/framework-permissions.json`
  (schema 1: `allow` rows with `rule` and `roles`, `not_allowed`, `only_daniel`), `permission_errors` lints it (a rule
  with no specifier, `Bash(*)` or an interpreter followed by a wildcard, an overlap with an `only_daniel` prefix or a
  `production.commands` entry, a role that is not a key of `framework.models`, a schema other than 1: each a `!` line, exit 1,
  nothing written for the project) and `framework.with_permissions` adds the rules to the project's
  `permissions.allow` and the main checkout to `permissions.additionalDirectories` before `write_settings_local`, so the
  claims of `forge/skills.py` write and remove them item by item. The dry-run prints `+ allow <rule>  (framework:
  <roles>)` per new rule; a missing file is one `NOT RUN, NOT ARMED` line and exit 0.
- **A `true` project that cannot be served** gets one `!` line, exit 1 and nothing written for the framework: no
  `plugins_keep`, no or unusable `plugin_source`, no `marketplace.json`, a marketplace without a plugin of its name.
  The missing `LINEAR_API_KEY` secret is not an error: it prints `NOT RUN, NOT ARMED` and exits 0.
- **Integrations.** The framework has no integration switch of its own: `agent_browser` was removed with the UI walk (#358), and
  `lib.INTEGRATIONS` holds `codex`, `hindsight` and `consent`. The operational summary is in AGENT-SYSTEM.md, "The agent framework".

### Session profiles: one session, per-process flags, no file of the project

The two mechanisms above (symlink, generated file) both give a project **one** configuration. A session profile is the
third case: a set of skills, plugins and MCP servers that holds for **one session** of a project, so that a marketing session
does not list the code skills (the skill listing has a budget) and two sessions of one project can differ. Code:
`forge/profiles.py` (the field, `forge list`, the session record), `forge/launch.py` (`forge start @NAME`, `forge switch`),
`forge/run.py` (`forge run`), `forge/shim.py` (`forge shim`).

- **Two layers.** A definition, shared by every project, is `config/profile-defs/<name>.json` (`examples/profile-def.json`
  has its shape): description, colour, skills (names or `@SET` of `skill_keep.sets`), plugins, the kinds of MCP server it
  needs, permissions, env. A project's file chooses among them in `profiles`: `{"default": LABEL, "offered": {NAME: {skills,
  plugins, servers}}}`, where the row holds what is only this project's and `servers` maps each kind of the definition to
  a server of `config/mcp-registry.json`. `lib.project_error` checks the shape (`profiles.shape_error`), so a malformed field
  leaves the project out of `lib.projects()` with a `!` line. A profile is complete, never inherited from the default.
  `default` is only the label of the project file as it is: it is never resolved, which is why a project without `profiles`,
  and the default profile of one with them, produce exactly what they did before.
- **Why per-process flags, and no file.** The shared generated files (`settings.local.json`, `~/.claude.json`) hold one
  state per project, so applying a profile by rewriting them would change it for every session of the project at once, and two sessions could not
  differ. Claude Code takes the same things per process:
  `--settings` (skills, plugins, permissions, env), `--strict-mcp-config --mcp-config` (servers), and `--settings` overrides the
  project's local file per key without writing it (measured 2026-10-23, `docs/modes-design.md` §3.2, with the control run
  without the flag giving another answer). So `forge start @NAME` writes its two documents under `~/.local/state/forge/profile-settings/<project>/`
  (mode 0600, regenerated at every start; the servers' file holds resolved secrets), writes nothing of the project and
  not `~/.claude.json`, and passes the flags; two sessions of one project run two profiles at once. `ARGS` may not carry
  `--settings`, `--mcp-config` or `--strict-mcp-config`: the last `--settings` would win and replace the profile while
  `FORGE_PROFILE` says it is on. Claude Code only: Codex has no per-process flags of this kind and keeps the default.
- **The session.** `forge start @NAME` runs claude as a child with a `--session-id` of its own and writes a record under
  `~/.local/state/forge/profile-sessions/<id>.json` (`profile`, `project`, `launcher_pid`, `at`). Its environment gets
  `FORGE_PROFILE` and `FORGE_PROJECT` (and `FORGE_SESSION`, `FORGE_LAUNCHER_PID` when the id is ours): `forge start` and
  `forge run` set them, a plain `claude` does not. `forge switch @NAME` writes a request under `profile-switch/`; the
  launcher that is claude's parent ends claude and starts `claude --resume <id>` with the new profile's flags. It works only
  in a session started by `forge start @A` that has an id of ours. `forge shim` prints a `claude` function (fish, zsh, bash)
  so that `claude @NAME` runs `forge start @NAME` and any other `claude` is the real one.
- **An agent launching another: `forge run`.** A `claude -p` started from a session's Bash tool does not inherit that
  session's profile (measured, 4.3 U0), so the profile is passed explicitly: `forge run @NAME "PROMPT"` is one headless
  `claude -p` with the same flags `forge start` builds (`launch._flags`), the prompt on its stdin, `--model` always passed
  (`sonnet` by default), no permission mode of its own (never `bypassPermissions`), a timeout (1800 s) and a depth limit
  (`FORGE_RUN_DEPTH`, a `forge run` three levels deep is refused). The line that tells an agent it can do this is a
  paragraph of the block forge writes into the `CLAUDE.md` of each project that declares `profiles`
  (`profiles_paragraph` in `scripts/sync/sync_system_doc.py`): `AGENT-SYSTEM.md` is read only when the configuration is
  touched, and nothing else an agent always reads would say it. A project without `profiles` gets the block byte for byte as before.
- **Not built yet, so not documented as existing:** a `/profile` command inside a session and a status-bar widget. **Not built,
  measured:** memory filtered by profile (MemPalace 3.12.0's capture hook takes no room, so a profile's memories cannot be kept apart
  by configuration; every profile of a project sees the project's one palace).

## Codex: memory provider and the disk-filling marketplace (2026-09-17; historical since 2026-09-25)

> **Historical since 2026-09-25, when claude-mem was retired.** Gone since then: the Codex plugin
> `claude-mem@claude-mem-local` and its five hooks, the local marketplace directory,
> `sync_claude_mem_store_settings.py` and the `CLAUDE_MEM_EXCLUDED_PROJECTS` list it wrote, the
> `mcp-search` rename and the `[plugins."claude-mem@claude-mem-local"] enabled = false` block,
> `derive_mem_env()`, the per-store workers on ports 37777-37792, and
> `check_capture_exclusions.cjs`. What still holds: `write_codex_project_mcp()` (`forge/mcp.py`)
> writes each managed project's `.codex/config.toml` (a frozen one gets none), which Codex reads, with the project's servers and
> env and no claude-mem block; `scripts/codex/prune_codex_tmp.sh`, the only file left in
> `scripts/codex/`, runs on the `codex-tmp-prune.timer` user unit against the generic `git-*` and
> Git-marketplace staging leak. The rest of this section is the record of what was built.

### cloudmem is not a thing; claude-mem and cmem.ai are

There is no product called "cloudmem" on this machine, and nothing in the repo uses that
name. Two distinct things get conflated under it:

- **claude-mem** — the memory system then installed, by Alex Newman (thedotmack), the plugin at
  version 13.25.1. Everything ran locally: a per-store SQLite database under
  `data/memory/<store>/claude-mem.db` (now `~/archive/forge-claude-mem/<store>/`), a `worker-service.cjs` daemon per store on ports
  37777-37789, and an `mcp-search` MCP server that read it.
- **cmem.ai** — the vendor's optional paid cloud sync (SyncHub), reached through the
  plugin's `cloud-sync` skill. It is **not configured**: `GET /api/sync/status` on the
  worker returns `{"configured":false}`, and no sync token, user id or Hub URL is set.
  The `sync_outbox` table has 2809 queued rows, which is what an unconfigured install
  looks like — nothing is being sent anywhere.

So the memory provider for Codex was claude-mem, entirely local, and connecting it needed no
account and no network.

### Codex does read a project's `.codex/config.toml`

Confirmed by the stores themselves: the forge store holds Codex sessions stamped with
`worker_port` 37787 and the project-a store one stamped 37789 — the exact ports those projects'
`[shell_environment_policy.set]` blocks exported. A Codex session in a project with a
claude-mem store therefore captured into that project's store, not into a global one.

### What the global Codex plugin broke, and the fix

`claude-mem@claude-mem-local` was installed globally in Codex and fired five hooks
(SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, Stop) in **every** Codex session
on the machine. A project can turn a plugin off for Claude Code; it cannot turn it off for
Codex. So the project-L decision recorded in `project-l.claude.json` — claude-mem off in all
three halves, capture hooks included — was silently not being honoured in Codex: on
2026-09-17 the store-J store held 23 Codex sessions and 1061 observations, project-L among them.

store-J was the fallback on purpose (the `claude-mem` registry entry said: "the claude-mem
plugin's explicit fallback target for detecting misrouted projects"), so that tripwire did
its job. The fix was not to move the fallback, which would hide the next case, but to stop
the misrouting: `sync_claude_mem_store_settings.py` then also reconciled
`CLAUDE_MEM_EXCLUDED_PROJECTS`, deriving it from the projects — every managed project whose
project granted no `claude-mem*` server was excluded from capture by absolute path.

Two things about that list were established by measurement, not by reading the source:

- The patterns must be written into **each store's** `settings.json`, not only into
  `~/.claude-mem/settings.json`. With the list in the global file alone, a Codex
  SessionStart in project-L still returned 8910 characters of project-L memory; with the
  identical list in the store's `settings.json`, the same call returned an empty context.
- claude-mem anchors each pattern (`^...$`) against the full path and the basename, so a
  bare path does not cover subdirectories: `.../project-L/vault` matched, `.../project-L/vault/4 - Life`
  did not. Each excluded path is therefore emitted twice, as `<path>` and `<path>/**`, and
  the globstar is suppressed when a project that DOES have a store lives underneath.

Settings are cached per process (`fi()` memoises into a module global), so a running worker
keeps the old list until it is restarted.

### The marketplace that filled the disk

`[marketplaces.claude-mem-local]` was `source_type = "git"` on
`https://github.com/thedotmack/claude-mem.git`. Codex runs a background auto-upgrade task
over every configured Git marketplace with a 30-second clone budget. This repo does not
clone in 30 seconds, so each attempt died with `git clone marketplace source timed out
after 30s` / `fatal: early EOF` and Codex left the partial tree in
`~/.codex/.tmp/marketplaces/.staging`. 231 `marketplace-upgrade-*` directories, about
144 GB, took the root filesystem to 99%.

There is no configuration knob for the auto-upgrade task — the only strings in the binary
are the failure messages (`failed to start configured marketplace auto-upgrade task`,
`failed to auto-upgrade configured marketplaces`) — and Codex's own stale-directory cleanup
covers only the curated-plugins temp dir. Three things held the line; only the second remains:

1. **The source was local.** `source = ~/.local/share/codex-marketplaces/claude-mem-local`,
   a plain directory with no `.git`, so Codex never cloned it. Dropping the git history took
   it from 622 MB to 147 MB.
2. **`scripts/codex/prune_codex_tmp.sh`**, on a systemd user timer every 10 minutes
   (`codex-tmp-prune.timer`). It removes only `marketplaces/.staging/*` and
   `plugins/.marketplace-plugin-source-staging/*` older than 10 minutes and `git-*` older
   than 60 minutes, only under `~/.codex/.tmp`, and refuses any other root. This is not
   redundant with the local source: `claude-plugins-official` is still a Git marketplace,
   and the `git-*` leak is generic — 750 of them had accumulated since 2026-09-07.
3. **`scripts/codex/update_claude_mem_marketplace.sh`** (removed 2026-09-25 with claude-mem)
   was how claude-mem got updated once Codex would not do it. It shallow-cloned into a temp
   dir that a trap deleted on every exit path, swapped the worktree in, verified Codex still
   resolved the plugin, and rolled back if not. Updating the marketplace did NOT update the
   running plugin: the cache under `~/.codex/plugins/cache/` was a separate copy, refreshed
   with `codex plugin remove/add claude-mem@claude-mem-local`.

Watch out for `cmd | grep -q` under `set -o pipefail`: grep exits at the first hit, the
producer takes SIGPIPE, the pipeline reports 141, and a successful match reads as failure.
That rolled two good updates back before the cause was found; the script matched in-shell from then on.

### One store per project, for both agents (2026-09-17, second pass; historical since 2026-09-25)

The first pass stopped the misrouting but left Codex with **two** memory servers in every
project: the project's own `claude-mem-<project>`, and the plugin's `mcp-search`, which
read whatever `~/.claude-mem/settings.json` pointed at. Same tools, two different databases.
Codex does not pass `[shell_environment_policy.set]` to a plugin's MCP servers — checked by
reading `/proc/<pid>/environ` of two live plugin servers, one with cwd in forge and one in
project-L/vault: **no `CLAUDE_MEM_*` variables at all** — so the plugin's copy could not be
pointed anywhere useful, and `codex mcp` has no per-server disable, only `add`/`remove`.

The way out is a name collision. A project's `.codex/config.toml` **wins** over a plugin's
MCP definition (measured: adding an `mcp-search` block to `forge/.codex/config.toml` made
`codex mcp list` show forge's launcher in that slot). So `write_codex_project_mcp` emitted,
until 2026-09-25, a project's claude-mem server under the name `mcp-search`, displacing the plugin's copy and
leaving exactly one memory server per project. Claude Code kept the descriptive
`claude-mem-<project>` name, because only Codex had a plugin server to displace.

Where a project granted no claude-mem server at all, the same file got
`[plugins."claude-mem@claude-mem-local"] enabled = false`, which removed the plugin's reader
**and** its five capture hooks for that directory — the all-three-halves-together rule
`project-l.claude.json` states, finally enforced in Codex too.

To make that one rule hold everywhere rather than as a special case, project-p,
project-i-main and quick-task got their own stores (ports 37790-37792). Only project-L,
project-L/photos and project-L/vault were then without one, which is the deliberate Hindsight
cutover. Verified live then: `codex mcp list` reported exactly one memory server in forge,
quick-task and project-a, and none in project-L or project-L/vault; forge's and project-a's servers returned
different content from stores holding 1146 and 239 observations respectively.

The generator used to refuse a project that had a store but no `CLAUDE_MEM_DATA_DIR` /
`CLAUDE_MEM_WORKER_PORT` in its `env` — capture would land in store-J while the MCP server read
the project store. That invariant caught all three new projects on the first dry run.

**From 2026-09-21 until the retirement there was nothing to catch:** `derive_mem_env()` filled
both keys from the registry entry for the server the project already granted, so the second copy went from all
fifteen projects. Proved by removing them and regenerating: all 36 generated files came back
byte-identical. Changing the port in the registry alone then moved `settings.local.json`, the
Codex MCP block and the Codex shell env together — verified, then reverted.

`scripts/codex/check_capture_exclusions.cjs` was the control for the exclusion list. It
re-implemented claude-mem's matcher and asserted both directions across every project: off
where memory is off, on everywhere else. Proved able to fail — an empty list gave 6
mismatches, wrongly excluding forge gave 7.

## Session model and the advisor (2026-09-25; Jev and the advisor removed 2026-10-20)

**Goal:** a cheaper Claude that stays as good. The account is a Team seat on the Max 5x tier, so
"cheaper" means the 5-hour and weekly limits last longer; Opus spends them far faster than Sonnet.

**Defaults.** `write_user_settings()` writes `user_settings` from `config/forge.json` into
`~/.claude/settings.json`: `model: sonnet` and `CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1`. No project sets
either, so user scope reaches all of them. A session that needs Opus is started on it
(`claude --model opus`, or `/model` before the first prompt), never switched mid-session: each model
has its own prompt cache, so a switch re-reads the whole history uncached (Anthropic's example:
~182k tokens Sonnet to Opus, ~$1.14 of cache write against ~$0.04 read from cache).

**What was measured** (2.1.280, isolated `--setting-sources project` sessions):

| Attempt | Result |
|---|---|
| Skill with `model: haiku`, invoked by Claude via the Skill tool | every call stayed on Opus (also with `sonnet` and the full Haiku id) |
| Same skill typed by the user, `/nivel-haiku ...` | whole turn on Haiku, no Opus call |
| UserPromptSubmit output fields (read from the binary's schema) | `additionalContext`, `sessionTitle`, `suppressOriginalPrompt` — no model |
| Hook rewrites `model` in `settings.local.json` mid-turn | not re-read; stayed on Opus |
| `--model sonnet --advisor opus`, and the same via settings keys | works; one consult cost $0.15 (31k input, uncached) against $0.05 for the rest of the turn |
| Subagent spawned during a turn | UserPromptSubmit did not fire for it; SubagentStart did |

**Why the advisor is off.** The docs (code.claude.com/docs/en/advisor): "Each advisor call processes
the full transcript anew, with no reuse between calls", and nothing caps how often Claude calls it.
The vendor figure in its favour (+2.7 points, -11.9% cost per task on SWE-bench Multilingual) has
no independent replication and is for long multi-step tasks. The owner saw it fire on ordinary turns.
`CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1` removes the tool, so Claude cannot call it.

**Why Jev is gone.** From 2026-09-25 to 2026-10-20 a UserPromptSubmit hook (`hooks/jev_router.py`)
sent each prompt and the skill listing to TypeSafe's Jev, injected the skill it picked, and on a
session's first prompt chose Sonnet or Opus, applied by a local proxy at `ANTHROPIC_BASE_URL`
(`routerd.py`, systemd `jev-proxy.socket`). Its own log, while on (2026-09-25 to 2026-10-14): 1,194
prompts sent, a suggestion injected on 355 (30%), 78 errors, ~0.4 s median and 1.1 s p90 added to
each prompt; the most frequent pick was a GSD skill, 61 times. The vendor's own cookbook
says its suggester "broke 7 the agent had right" alongside the 37 it fixed. No expert source found
on 2026-10-20 recommends per-prompt injection or routing; the guidance is to load context on demand
and get skills chosen by a smaller catalog and better descriptions (`/skill-doctor`,
`skillOverrides`, `disable-model-invocation`, skill-creator's description optimizer). The owner's
decision: removed for good, the `jev` skill with it. Its code and this section's former detail are
in the data history before `fb0a273`. Claude Code mods (v2.1.287) can rewrite a request's model
in-process (`turn.step`), so a proxy is not the way back if per-session routing is ever wanted.
