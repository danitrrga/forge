# plasma for anyone: the engine on GitHub, the owner's configuration on his machine

Design of 2026-10-13. Goal (The owner): someone clones `github.com/danitrrga/plasma`, runs one command, and has a
working setup. The owner's own setup keeps working with no change in behaviour. Constraints, also from the owner on
2026-10-13: only the new public engine repository goes to GitHub. The private repository is deleted there. His
configuration stays on this machine with no remote, consumes the public engine, and needs its own backup.

The publication scan is in `docs/archive/audits/publication-2026-10-13.md` (in the data history). Its findings are used here, not repeated.

## 1. Decision in six lines

the owner answered the design's questions on 2026-10-13. His answers are recorded in section 14 and applied
throughout.

1. **Layout (a).** The public engine is checked out at today's path (`~/dev/Projects/plasma`, with its own
   `.git`). The owner's data stays at today's paths in the same folder, tracked by a second local history
   (`.forge-data.git`, no remote). The engine's `.gitignore` is an allowlist, so the engine history never sees
   the data.
2. **The old `.git` becomes `.forge-data.git`,** so all 991 commits and every hash the plan cites stay. The engine
   starts a fresh history.
   - **No skill is published**; the engine works with zero skills, and users put their own in `skills/`.
   - Today the allowlisted engine files are 56 files and 1.35 MB (list in 3.5), plus the new files of section 12.
3. **Everything personal leaves engine code.**
   - Values go to one data file, `config/plasma.json`: the skill-keep tables, the user-scope defaults, the
     integration switches, the owner's own user hooks and three hardcoded project names.
   - Comments keep the reason but drop the identity (T16).
   - The owner's dry-runs stay byte-identical.
4. **Five optional integrations, all off for a stranger:** Codex, GSD, Jev, Hindsight and caveman. The owner's
   curfew hook and the Hindsight injection audit become `user_hooks` rows in his own config. Switching an
   integration off removes only the entries plasma wrote itself.
5. **One change, one place (section 8).** There is one working copy of every file, so nothing is ever made twice.
   - `plasma commit` sends each changed file to the right history.
   - Every engine commit and push is checked for personal data, and so is CI.
6. **`plasma init` and `plasma new` give a stranger a working setup.** `tests/test_fresh_install.py` proves it in a
   toy HOME with no access to the owner's data, with negative controls, locally and in GitHub CI.

## 2. Inventory: where plasma assumes this machine (measured 2026-10-13)

### 2.1 Counts over tracked files (`git grep`, credentials and secrets excluded)

| Pattern | Lines | Files | Heaviest files |
|---|---|---|---|
| `~` | 248 | 71 | `skills/design-taste/SKILL.md` 13, `config/projects/project-l` 9, the other 18 projects 2–8 each, `config/mcp-registry.json` 7, `docs/archive/audits/round-1.md` (in the data history) 7, `skills/gsd-update/SKILL.md` 5, `scripts/sync/sync_gsd_runtime.py` 5, `config/systemd/hindsight-local.service` 5 |
| `dev/Projects` | 282 | 86 | (same set, plus docs) |
| `danitrrga` | 285 | 80 | |
| `[Oo]marchy` | 190 | 52 | |
| `[Hh]indsight` | 1407 | 100 | |
| `[Jj]ev` | 721 | 77 | |
| `project-L` | 518 | 70 | |
| `[Vv]ault` | 232 | 74 | |
| `[Hh]omelab` | 253 | 49 | |
| `[Cc]odex` | 683 | 77 | |
| `project-p` | 376 | 70 | |
| `\bmise\b` | 55 | 22 | |
| `TypeSafe` | 34 | 13 | |
| `host-1`/`tailscale` | 52 | 18 | |

All 248 `~` lines sit in files that stay private (3.5). The exceptions are the 11 engine
files listed in section 9, which tasks T3, T4, T7, T8 and T11 clear.

### 2.2 The places that change what plasma does

| # | Assumption | Where | Class | Action |
|---|---|---|---|---|
| 1 | **project-n curfew hook** `python3 /usr/local/lib/project-n/project_n_adapter.py` on `UserPromptSubmit`, for both agents | `plasma/hooks.py:62` | data (The owner's own project) | **Blocks every prompt on any other machine.** `python3` on a missing file exits 2 (measured), and exit 2 on `UserPromptSubmit` blocks the prompt (Claude Code hooks reference, https://code.claude.com/docs/en/hooks, exit-code section). → a `user_hooks` row in the owner's `config/plasma.json` (section 4); the `integrations` doctor row FAILs when a user hook's script is missing. |
| 2 | Hindsight hooks: `node ~/.hindsight/coding-agents/dist/*.js` (4 rows), plus the injection audit | `plasma/hooks.py:174,201-210` | integration `hindsight`; the audit script is private | gate the 4 rows; the audit row becomes a `user_hooks` row |
| 3 | Rendering `config/hindsight-coding-agents.json`, the runtime check | `plasma/sync.py:254-260`, `plasma/memory.py:106,175` | integration `hindsight` | gate. A missing canonical file prints `!` and exits 1. |
| 4 | project-L waits for the local Hindsight at session start | `plasma/cli.py:703-746` (`MEMORY_PROJECT = "project-l"`, port 9077, unit `hindsight-local`) | data plus `hindsight` | to `config/plasma.json` `session_wait`, gated |
| 5 | Jev: systemd units, `ANTHROPIC_BASE_URL`, status-line wrap, VS Code extension links, the router hook | `plasma/sync.py:244-247`, `plasma/hooks.py:156`, `skills/jev/scripts/setup.py:138` | integration `jev`; its code (`skills/jev`, `hooks/jev_router.py`, `scripts/tools/statusline-jev`, the units) is private | gate; `skills/jev/scripts/setup.py` is imported only when `jev` is on (today `plasma/hooks.py:27-30` imports it at load, which would break an engine without it) |
| 6 | Codex: `~/.codex/hooks.json`, `~/.codex/skills`, each project's `.codex/config.toml`, `.agents/skills` and `.gitignore` lines | `plasma/hooks.py:500`, `plasma/sync.py:221-224`, `scripts/sync/relink_skills.py:27-30` | integration `codex` | gate. Without Codex this writes `.codex/` into every project. |
| 7 | GSD runtime from the npm package `get-shit-done-cc`, the `gsd-*` baseline in every trimmed project, three GSD hooks | `plasma/cli.py:37`, `scripts/sync/sync_skill_keep.py` (baseline), `plasma/hooks.py:97-128` | integration `gsd` | gate. The JS hooks also need node. |
| 8 | Caveman plugin hooks, and the owner's house rules | `plasma/hooks.py:70,137`, `hooks/caveman_persist_level.js:35` (`const PLASMA = '~/...'`) | integration `caveman`; `hooks/caveman_house_rules.md` is data | gate. Derive `PLASMA` from `__dirname`. The `.py` already exits 0 when the `.md` is absent (`hooks/caveman_house_rules.py:41`). |
| 9 | User-scope defaults `model=sonnet`, `advisorModel=opus`, `MEM_NO_AUTO_ADOPT=1`, `ENABLE_CLAUDEAI_MCP_SERVERS=false` | `plasma/hooks.py:227-228,470-479` | data | to `config/plasma.json` `user_settings`. A stranger gets `{}`, so plasma sets no model and leaves the connectors on. |
| 10 | Every per-project table: `EXTRAS` (16 projects by file name), `NO_GSD_BASELINE`, `COMMON_*`, `COMMON_OPT_OUT`, `COMMON_EXCLUDE`, `DESIGN_SET`, `DESIGN_TREE`/`DESIGN_PERMISSIONS` (absolute paths), `OPENSEO_SET`, `HINDSIGHT_BANK_PROJECTS` | `scripts/sync/sync_skill_keep.py:60-306` | data | to `config/plasma.json` `skill_keep` |
| 11 | `register_project.py` adds a project by **editing the Python source** of `sync_skill_keep.py` (`EXTRAS = {\n` anchor) | `skills/new-project/scripts/register_project.py:132-161` | engine bug for a stranger | edits `config/plasma.json` instead |
| 12 | `INSTRUCTION_NOT_PROJECT = {"dev"}` | `plasma/cli.py:168` | data | `config/plasma.json` `instruction_files_skip` |
| 13 | The `design` doctor row runs `scripts/design/design.py`, which is private | `plasma/cli.py:609` | data | `config/plasma.json` `doctor_extra` |
| 14 | `session_scope`: only a session whose project is named `plasma` writes the user-scope files | `plasma/lib.py:704-707` | engine convention | keep. `plasma init` names the checkout's own project `plasma`. |
| 15 | `config/secrets.json` must be the link to `credentials/secrets.json`, or the run prints `!!` and exits 1 | `plasma/mcp.py:326-331` | engine | `plasma init` creates both |
| 16 | `lib.may_write()`: only the checkout named by the SessionStart hook in `~/.claude/settings.json` writes; a toy HOME writes only a toy world | `plasma/lib.py:585-654` | engine, generic | unchanged. On a fresh machine `installed_root()` is None, so init may write, and its first apply installs the hook. |
| 17 | The session-start hook itself | `plasma/hooks.py:165` | engine | unchanged |
| 18 | `toolchain.json` pins the owner's mise globals (pnpm, neonctl, mcporter, opencli, mcp-todoist, hindsight-control-plane, ccstatusline, the Google libraries…) | `config/toolchain.json` | data | an example ships with `get-shit-done-cc` only (when gsd is on). A missing file makes the row SKIP. |
| 19 | `hindsight_doctor.py` and `hindsight_injection_audit.py`: `PROJECT-L`, `NOT_OPTED_IN` (project-n-control), `BACKUPS=~/backups/hindsight-coding`, bank `owner` | `scripts/sync/hindsight_doctor.py:56,66,72` | data | both scripts and their tests stay private; the owner's doctor runs them through `doctor_extra`; the per-project `hindsight` SKIP row of `plasma doctor NAME` (`plasma/cli.py:655-669`) is dropped (declared) |
| 20 | Hook rows that self-gate and are safe anywhere: `omarchy_notify.py` (exits 0 without `omarchy-notification-send`) and `ref_corpus_router.py` (needs `infra/ref/ref-index.tsv`) | `plasma/hooks.py:79,145` | engine | ship as core |
| 21 | The project-L-only hooks `audit_tool_use.py` and `track_skill_usage.py`, wired from `config/projects/project-l.claude.json:68,73` | `hooks/` | data | private |
| 22 | The Omarchy skill is a link into `~/.local/share/omarchy`, and it is in `COMMON_SKILLS` | `sync_skill_keep.py` | data | moves with `COMMON_SKILLS` |
| 23 | The plasma-own `CLAUDE.md` gets the pointer block with the absolute path (`sync_system_doc.py:54`) | `CLAUDE.md` tail | engine file written by the owner's data | The owner's `plasma` project gets `writes_tracked_files: false` (T10) |
| 24 | Taste library, fonts, `design/interior`, `mcp-servers/`, `repo-kit/`, `benchmarks/`, `scripts/{backup,codex,design,desktop,dev,hindsight,mcp,security,tools}` (except `statusline-jev`), all of `docs/`, `.claude/` | — | data | private. Fonts and screenshots are the scan's blockers. Fresh history means they are never public. |

## 3. The split: options, prior art, recommendation

### 3.1 The paths generated files carry, and what rule 3 allows

Generated files embed paths joined onto the checkout's root, including **data** paths:
- skill links for the personal skills, `~/.claude/skills/<name>` → `ROOT/skills/<name>`;
- `Read(/ROOT/credentials/**)` in `SECRET_DENY`;
- the design permissions;
- `MCPORTER_CONFIG` in every project's env;
- the system-doc banner and pointer;
- the claude-mem-lite store under `ROOT/data/`.

`bin/plasma`, `tests/sandbox.py` and `skills/jev/scripts/setup.py` resolve the root with `realpath`. A symlinked
engine therefore resolves to the engine's own location.

Rule 3 does not forbid moving these paths. It allows a change made on purpose, provided the change declares
exactly which lines move and why. So the overlay is not forced, and the layouts are compared below by what they
cost.

**Measured** on 2026-10-13 by `measure.py` (scratchpad; it counts only, and never reads `~/.claude.json`,
`.codex/config.toml` or `~/.hindsight/*.json`). It looked for every generated line or link naming a path under
`~/dev/Projects/plasma`, and classed each one by whether that path is engine (section 3.5) or data.

| Generated file | engine-path lines | data-path lines | bare root (the pointer and banner text) |
|---|---|---|---|
| `~/.claude/settings.json` (user hooks, deny rules) | 13 | 2 | 1 |
| `~/.codex/hooks.json` | 7 | 0 | 0 |
| `~/.claude/skills` + `~/.codex/skills` links | 68 | 64 | — |
| projects' `.claude/settings.local.json` | 6, in 4 projects; **2 of them in Project-P** (its two guard hooks) | 81 (design permissions, claude-mem-lite store paths) | 0 |
| projects' `.claude/AGENT-SYSTEM.md` copies | 0 | 84 | 63 |
| projects' `CLAUDE.md` pointer blocks | 0 | 5 | 20 |
| `~/.claude.json` + `.codex/config.toml` MCP entries (counted from registry × projects) | 0 | 24 | 0 |
| jev-proxy unit, VS Code extension link | 2 | 0 | 1 |
| **Total** | **96 lines/links in 76 files** | **260 lines/links in 108 files** | |

The GSD runtime (`~/.claude/agents`, `~/.claude/get-shit-done`) names no plasma path.

### 3.2 Options

| Option | Declared dry-run diff for the owner (once) | Code | Verdict |
|---|---|---|---|
| **A. Overlay:** engine checkout at today's path, data at today's paths in the same tree, tracked by a second git dir (`.forge-data.git`) | none | none for the layout | **recommended** (3.2.1) |
| **B. Engine as a submodule of the data repository**, at `plasma/engine/`, pinned. The data repository is today's `.git`, unchanged. | the 96 engine-path lines in 76 files, including 13 user-hook lines and Project-P's 2 guard lines | a `DATA` root at ~20 call sites (`lib.PROJECTS`, `sync.CFG`, `sync_skill_keep.PROF`, `register_project.REGISTRY`, `memory_doctor.KNOWN`, `hindsight_doctor.CANON`, `cli.TOOLCHAIN`, …); relink reads two skill folders (engine and data); 275 path references in 40 data files (docs, workflows, `gate.py`) gain `engine/` | the simplest alternative (3.2.1) |
| C. Data in a sibling folder, engine at today's path | the 260 data-path lines in 108 files (21 `AGENT-SYSTEM.md` copies among them) | as B | worse than B on every count |
| D. Private repo stays the source, a script exports engine files to the public one | none | an export script | dropped by the owner (2026-10-13): the private side must consume the public engine, not feed it |
| E. Ship plasma as a Claude Code plugin from a marketplace | — | — | rejected for the engine (3.3); possible later for the skills alone |

#### 3.2.1 Overlay against submodule, on the owner's daily cost

Over the last 200 commits, 94 touched only engine files, 86 only data files, and 20 both. In either layout a
"both" commit becomes two commits.

| | A. Overlay | B. Submodule |
|---|---|---|
| Commit data (plan, checkpoints, projects: 106 of 200) | `plasma commit` routes each file to its history (section 8); a plain `git add docs/…` fails loudly ("paths are ignored") | `git commit`, as today |
| Commit engine (114 of 200) | `git commit`, as today | `git -C engine commit`, then a pin bump `git commit engine` in the data repository |
| Executor worktree, engine task | `isolation: 'worktree'` makes it from `.git` (the engine), and step 0 seeds the owner's data files into it (T15); public tests still run on fixtures (T7, T8), because CI and strangers have no data | the worktree is the data repository's. Step 0 adds `git submodule update --init engine` (local, from `.git/modules`), which gives both. The engine sits on a detached pinned commit, so the executor branches inside `engine/`. |
| Executor worktree, data or mixed task (private scripts such as T14, projects) | every worktree is seeded with the data files and exports a data patch at the end (T15, section 8 point 3), so one tree has both | as for an engine task: one tree has both |
| Merge (cherry-pick) | engine branches: unchanged cherry-pick; the data half: `fdata apply --3way` of the patch, then `plasma commit`; one gate over both (section 8 point 3) | data: unchanged; engine: cherry-pick in `engine/`, then a pin bump in the data repository, so every engine merge is two steps |
| `scripts/dev/gate.py` | unchanged: it runs in the main checkout, where both histories' files are | every `bin/plasma` and `scripts/sync/…` it runs gains `engine/` |
| Hook tripwire (`scripts/security/security_audit.py:115`, `git status` over `hooks/` against HEAD) | engine hooks against the engine HEAD; the private hooks must also be checked against the data HEAD, or they drop out silently (T14) | engine hooks sit in `engine/hooks` (submodule HEAD), the private ones in `hooks/` (data HEAD); `HOOKS_DIR` becomes two dirs (T14) |
| The switch itself | renames `.git`; the leftover worktrees are deleted first (split step 2) | engine files move to `engine/`, and all 96 lines change at once. Running sessions, Project-P's included, keep hook paths that no longer exist. A missing `UserPromptSubmit` or `PreToolUse` script exits 2 and blocks the prompt or the tool call, so compatibility symlinks are needed until every session restarts. Old worktrees keep working. |
| Approvals | none beyond the split | the 13 user-hook lines and Project-P's file need the owner's and project-P's approval (plan rule 1) |
| Accidental push | a plain `git push` in the folder goes to the **public** engine; its commit and push checks (section 8) guard it | a plain `git push` goes to the private repository, which has no remote and a refusing hook (split step 8) |

**Recommendation: A. The owner chose it on 2026-10-13.**
- **Why.** Nothing any project or running session receives changes, project-P included, and no engine code
  learns a second root.
- **Its costs.** None per commit, since `plasma commit` routes each file (section 8). One-time: the seed and export helper for agent worktrees (T15).
- **What B saves.** Today's git habits for data commits, worktrees that hold everything, and no history rename.
- **What B costs.**
  - The diff above, once, with two approvals.
  - Compatibility symlinks for running sessions.
  - About two more tasks (the `DATA` root and the second skills folder, plus the `engine/` prefix in 40 files).
  - A pin bump on every engine change.
- **B stays recorded** as the alternative, in case this layout ever proves wrong in use.

### 3.3 Prior art (read 2026-10-13)

- **Claude Code plugins and marketplaces** (https://code.claude.com/docs/en/plugins/overview, manifest reference
  https://code.claude.com/docs/en/plugins/manifest-reference; `anthropics/claude-plugins-official`,
  Apache-2.0). A plugin bundles skills, agents, hooks and MCP servers as one unit.
  - It has no generator step. It cannot write `~/.claude.json` per-project MCP keys, a project's
    `settings.local.json` `skillOverrides`, or Codex config.
  - It namespaces skills (`/plugin:skill`), which would rename every `gsd-*` name that projects list.
  - A plugin-provided SessionStart hook is not in `settings.json`, so `lib.installed_root()` would no longer
    find the checkout.
  - Not adopted. Shipping plasma's generic skills as a marketplace later is cheap if someone asks.
- **rulesync** (https://github.com/dyoshikawa/rulesync, MIT, 1.5k stars, active) and **ruler**
  (https://github.com/intellectronica/ruler, MIT) are the closest prior art. They generate rules, MCP, commands,
  subagents, skills, hooks and permissions for Claude Code, Codex and others from one source.
  - Their source lives inside each repository (`.rulesync/`).
  - plasma's is a per-machine registry that also owns `~/.claude.json` project keys, skill trimming, user-scope
    hook reconciliation, secret indirection and frozen projects.
  - Adopting either means rebuilding the owner's setup, which this goal forbids. The README names them for anyone
    who wants per-repo config instead.
- **chezmoi** (https://github.com/twpayne/chezmoi, MIT). A source directory plus `chezmoi init <repo>` and
  `apply`. Its `init` flow (clone, answer a few questions, apply) is the model for `plasma init`; no code is
  taken. Not adopted: plasma's outputs are computed per project from projects, not file templates.
- **yadm** (https://github.com/yadm-dev/yadm, GPL-3.0) and the bare-repository dotfiles pattern
  (https://www.atlassian.com/git/tutorials/dotfiles). One work tree, a git dir with another name, and
  `status.showUntrackedFiles=no`. This is option A's mechanism. **Idea only** (GPL), and it needs no code: two
  git config lines and an alias.
- **GSD** (https://github.com/gsd-build/get-shit-done, MIT, npm `get-shit-done-cc`). Its skills and hooks are
  regenerated from the package by `sync_gsd_runtime.py`. Attribution goes in `NOTICE`.

Own code is still needed because nothing above generates per-project Claude Code and Codex config from a
central registry. That code already exists; this design only moves data out of it.

### 3.4 Layout (a) in detail

```
~/dev/Projects/plasma/
  .git/                 engine history (public, fresh) -- tracks only what .gitignore un-ignores
  .forge-data.git/      the owner's history (local, no remote) -- the old .git, renamed: all 991 commits
  .gitignore            engine's: "/*" then "!/plasma/" ... (allowlist; also ignores .forge-data.git)
  plasma/ bin/ hooks/ scripts/sync/ githooks/ tests/ examples/ ...     engine files
  config/projects/ config/plasma.json skills/ design/ docs/ credentials/ CLAUDE.local.md ...   data files
```

- **Root files.**
  - The engine owns `.gitignore`, `README.md`, `CLAUDE.md` and `AGENTS.md`.
  - The data history drops them (`git rm --cached`) and keeps its own excludes in
    `.forge-data.git/info/exclude`: `/.git`, `/.forge-data.git`, the engine paths, and today's ignore lines
    (`__pycache__/`, `credentials/`…).
- **the owner's plasma instructions** move from `CLAUDE.md` to `CLAUDE.local.md`, which is data. T10 measures that
  Claude Code still loads them. Codex reads only the public `AGENTS.md` (The owner, 2026-10-13).
- **Committing:** `plasma commit` (section 8). `fdata` (`git --git-dir=.forge-data.git --work-tree=.`) stays as a
  documented alias for the rare read commands, such as `fdata log`.
- **`plasma test`** lists `git ls-files` of both histories, so the owner's suite stays the same set (T6).
- **`skills/` is entirely data.** Each user's skills live in `ROOT/skills/<name>/SKILL.md`, are ignored by the
  engine, and are linked into `~/.claude/skills` by `relink_skills.py` as today. A stranger with GSD on gets
  `skills/gsd-*` generated locally from the npm package by `sync_gsd_runtime.py --skills --apply` (run by
  `plasma init`). Nothing is published.
- **Strangers use the same shape.** `plasma init` creates their data in the tree, the engine ignores it, and
  `git pull` never conflicts. To version their data they run `plasma init --track`, which creates
  `.forge-data.git` with the same two config lines as split step 4.

### 3.5 What is engine and what stays private

Engine (public; 56 files and 1.35 MB today):
- `bin/plasma`, `plasma/*.py`;
- in `scripts/sync/`: `relink_skills`, `verify_skill_refs`, `sync_gsd_runtime`, `sync_skill_keep`,
  `sync_agent_config`, `sync_system_doc`, `memory_doctor`, and their tests;
- `scripts/metrics/*`;
- in `hooks/`: `guard_tool_use.py`, `worktree_guard.py`, `gsd-prompt-guard.js`, `gsd-read-injection-scanner.js`
  (both copied from GSD, MIT), `gsd_output_discipline.py`, `ref_corpus_router.py`, `omarchy_notify.py`,
  `caveman_house_rules.py`, `caveman_persist_level.js`, and their tests (`test_guard_mutants.py` runs on
  demand);
- `config/gsd/`;
- `tests/*` except `test_gate.py`.

New files, also engine: `plasma/publish.py`, `githooks/`, `examples/`, `.github/workflows/ci.yml`, `README.md`,
`LICENSE`, `NOTICE`, the engine `CLAUDE.md` and `AGENTS.md`, and the allowlist `.gitignore`.

Everything else stays private:
- every skill, `skills/jev` and `skills/new-project` included;
- Jev's router hook, status-line wrap and units;
- `hindsight_doctor.py`, `hindsight_injection_audit.py` and their tests;
- `audit_tool_use.py`, `track_skill_usage.py`, `caveman_house_rules.md`;
- `design/`, `docs/`, `config/` except `config/gsd/`;
- `mcp-servers/`, `repo-kit/`, `benchmarks/`, the rest of `scripts/`, and `.claude/`.

## 4. `config/plasma.json`, the one data file the engine reads

T2 writes the final shape twice: the owner's copy, and `examples/plasma.json`. Every value is copied from the code,
none retyped. Later tasks only switch code over to read it, so no two tasks edit the file.

```json
{
  "_doc": "...",
  "integrations": {"codex": true, "gsd": true, "jev": true, "hindsight": true, "caveman": true},
  "user_settings": {"model": "sonnet", "advisorModel": "opus",
                    "env": {"MEM_NO_AUTO_ADOPT": "1", "ENABLE_CLAUDEAI_MCP_SERVERS": "false"}},
  "user_hooks": [
    {"event": "UserPromptSubmit", "command": "python3 /usr/local/lib/project-n/project_n_adapter.py",
     "timeout": 10, "marker": "project_n_adapter.py", "matcher": null, "agents": ["claude", "codex"]},
    {"event": "SessionStart", "command": "python3 <ROOT>/scripts/sync/hindsight_injection_audit.py",
     "timeout": 10, "marker": "hindsight_injection_audit.py", "matcher": null, "agents": ["claude"]}
  ],
  "skill_keep": {
    "sets": {"DESIGN_SET": [...], "OPENSEO_SET": [...], "HINDSIGHT_BANK_PROJECTS": [...]},
    "design_permissions": {"allow": [...], "additionalDirectories": [...]},
    "extras": {"project-a.claude.json": ["@DESIGN_SET", "@HINDSIGHT_BANK_PROJECTS"], "...": []},
    "common_skills": [...], "common_permissions": {"allow": [...]},
    "common_env": {"MCPORTER_CONFIG": "~/.config/mcporter/mcporter.json", "CLAUDE_CODE_SUBAGENT_MODEL": "sonnet"},
    "common_plugins": [...], "common_opt_out": {"...": [...]}, "common_exclude": [...]
  },
  "session_wait": {"project": "project-l", "health": "http://127.0.0.1:9077/health", "unit": "hindsight-local"},
  "instruction_files_skip": ["dev"],
  "doctor_extra": [["design", ["scripts/design/design.py", "doctor"], "python3 scripts/design/design.py doctor"],
                   ["hindsight", ["scripts/sync/hindsight_doctor.py"], "python3 scripts/sync/hindsight_doctor.py --probe"]]
}
```

- **Order is output.** The union appends in the list order of `common_skills`, `common_permissions.allow`,
  every `extras` row and `common_env`. That order is what keeps the written projects byte-identical, so the
  loader must not sort; JSON keeps insertion order.
- **Expansion at load.**
  - `~` goes through `os.path.expanduser`, which gives the same string `os.path.join(HOME, …)` gives today.
  - `<ROOT>` becomes the checkout path.
  - `@NAME` in an `extras` row becomes `sets[NAME]`, in place.
- **`user_hooks` rows** are reconciled exactly like `USER_HOOKS` rows: one entry per row, kept by marker.
  - They are appended after the code's rows, so the counts in the status line stay the same.
  - Turning one off means `"on": false`. A deleted row leaves its entry behind, as a retired code row would.
- **The comments survive.** Each table's WHY comment becomes a `_doc` key beside it, in the private file (`_`
  keys never reach generated files).
- **A missing file** makes every generator print `! config/plasma.json missing -- run bin/plasma init` and exit 1.
  A missing integration key reads as `false`.
- **The stranger's example** has every integration `false` (init switches on what it detects, section 6),
  `user_settings: {}`, `user_hooks: []`, empty tables, no `session_wait`, `instruction_files_skip: []` and
  `doctor_extra: []`.

## 5. Integrations

| Integration | What it gates (code reads `lib.on(name)`) | Stranger default | When on but its dependency is missing |
|---|---|---|---|
| `codex` | `write_codex_hooks`, `write_codex_project_mcp`, `mirror_for_codex` (with their ignore lines), `relink_skills` target `$CODEX_HOME/skills`, `memory_doctor`'s Codex checks | on if `codex` is on PATH at init | `integrations` row FAIL: `codex is on in config/plasma.json but not on PATH -- install it or set integrations.codex false` |
| `gsd` | the `gsd runtime` sync step, the `gsd-*` baseline union, the hook rows `gsd-prompt-guard.js`, `gsd-read-injection-scanner.js` and `gsd_output_discipline.py` (x2) | on if `npm` is on PATH at init; init then installs `get-shit-done-cc` at its pin and generates `skills/gsd-*` | the `toolchain` row names the missing package, with `plasma toolchain --fix` |
| `jev` | the lazy import of `skills/jev/scripts/setup.py`, `write_jev_proxy`, `write_jev_status_extension`, `settings_changes`, the router hook row | off; not offered by init or documented (its code is private) | `integrations` row FAIL: `jev is on but skills/jev is missing` |
| `hindsight` | the 4 coding-agents rows, `write_hindsight_config`, `check_hindsight_runtime`, `session_wait` | off; documented as built for one machine | `check_hindsight_runtime`'s existing `!` lines |
| `caveman` | the hook rows `caveman_house_rules.py` and `caveman_persist_level.js` | off | none: both hooks exit 0 without their inputs |

Rules:
- **Off removes only plasma's own entries.**
  - For each row of an off integration, `reconcile()` drops entries whose command **equals** the row's command,
    whatever their matcher or timeout.
  - It never matches by marker. Hindsight's marker `coding-agents` is what Hindsight's own installer writes, and
    a stranger who installed it themselves keeps it.
  - `HOOK_WARDS` (removal by marker) stays for retired rows.
  - The mapping is a dict `ROW_INTEGRATION` keyed by marker, beside `USER_HOOKS`.
- **The `integrations` doctor row:**
  - One line per integration: PASS, FAIL, or `SKIP … NOT RUN, NOT ARMED: <name> is off in config/plasma.json`.
  - One line per `user_hooks` row whose command names a script: FAIL when the file is missing. A `UserPromptSubmit`
    or `PreToolUse` command that cannot start exits 2 and refuses every prompt or tool call (the hazard in 2.2
    #1).
  - It counts what it checked, and fails at 0 (rule 7).
  - A sync step that is skipped says so: `== plasma: gsd runtime == NOT RUN, NOT ARMED (gsd off)`.
- **Jev off** means `settings_changes` is not called. A machine that turns Jev off runs
  `skills/jev/scripts/setup.py --uninstall --apply`, and the SKIP text says so: a base URL left pointing at a
  stopped proxy would break sessions.
- **Codex in a repo that owns its `.gitignore`.** Measured: `lib.ensure_ignored` (`plasma/lib.py:513-541`) refuses
  when `writes_tracked_files` is false and the project's own rules do not ignore `.codex/`.
  - It then prints `! codex mcp -> … NOT written` (`plasma/mcp.py:216-218`; `.agents/` at
    `plasma/skills.py:441-443`), and the sync exits 1. `plasma new` defaults to `writes_tracked_files: false`, so
    every stranger's project would fail every sync with Codex on.
  - Fix (T5): `ensure_ignored` writes the entry to the project's `.git/info/exclude`, which is local and never
    tracked.
  - For the owner this changes only a repo-owned project that prints `!not-git-ignored` today. Any such line shows
    in `gate.py diff`, declared.
- **The `MCPORTER_CONFIG` default** (`plasma/mcp.py:225`) comes from `skill_keep.common_env` when that key is
  present (T5); otherwise plasma writes nothing.

## 6. Install and first run, for a stranger

Requirements: Linux, Python 3.10 or newer, git and Claude Code. Node and npm (for GSD) and Codex are optional.
(As designed. Since then Windows 11 and, with phase 23, macOS on Apple silicon and Intel; Python 3.11.4 or newer. `README.md` is current.)

```
git clone https://github.com/danitrrga/plasma ~/plasma && cd ~/plasma && python3 bin/plasma init
python3 bin/plasma new ~/code/myproject
```

`plasma init [--yes] [--with a,b] [--without a,b] [--track]`:
1. **Preflight**, one line each: the python version, `git`, `claude` on PATH (WARN only), `node`/`npm`, `codex`.
   An existing `config/plasma.json` exits 1 with `already initialised -- run plasma doctor`.
2. **At most two questions:** "Codex found: manage its config too? [Y/n]" and "npm found: install GSD (planning
   skills; npm get-shit-done-cc)? [Y/n]".
   - Only tools it detected are offered, and `--yes` takes the detected defaults.
   - Hindsight and caveman are switched on by hand, as the README shows.
3. **Writes** each path through `lib.write_*` and prints it:
   - `config/plasma.json`, from the example plus the answers;
   - `config/projects/plasma.claude.json` (`project: "plasma"`, `project_path: ROOT`, `servers: []`,
     `writes_tracked_files: false`);
   - `config/mcp-registry.json` (`{"servers": {}}`);
   - `credentials/secrets.json` (`{}`, mode 600) and the link `config/secrets.json → ../credentials/secrets.json`
     (2.2 #15);
   - `docs/AGENT-SYSTEM.md` from `examples/AGENT-SYSTEM.md`;
   - `config/toolchain.json` (only with gsd on);
   - an empty `skills/`;
   - `git config core.hooksPath githooks` (section 8), so the personal-data guard protects a stranger's fork too.
4. **Runs**, in order:
   - with gsd on, `plasma toolchain --fix`, then `sync_gsd_runtime.py --skills --apply`;
   - `plasma sync --apply --all`, which installs the SessionStart hook, so `installed_root()` names this checkout
     from then on;
   - `plasma doctor`. Init exits with doctor's status.
5. **Prints**: `put your own skills in <ROOT>/skills/<name>/SKILL.md (git ignores them; plasma init --track
   versions them), then run plasma sync --apply`, and `next: plasma new <path>`.

Outside the checkout it writes:
- `~/.claude/settings.json`, merged: the core rows (session-start, `memory_doctor --hook`, `ref_corpus_router`,
  `omarchy_notify`) plus the rows of switched-on integrations, and the secret-file deny rules;
- `~/.claude/skills` links, one per skill the user has;
- the plasma project key in `~/.claude.json`;
- `ROOT/.claude/settings.local.json`;
- with codex on, `~/.codex/hooks.json` and `~/.codex/skills`.

`plasma new PATH [--name N] [--writes-tracked-files]` writes `config/projects/N.claude.json` (untrimmed,
`writes_tracked_files: false` unless the flag is given) and runs `plasma sync --apply N`.
- It refuses a path that is not a directory, an existing project, and a name that is not kebab-case.
- The stranger's tracked `CLAUDE.md`, `AGENTS.md` and `.gitignore` are never touched
  (`lib.repo_owns_tracked_files`).

Failing clearly:
- **A check with nothing to look at** prints `SKIP … NOT RUN, NOT ARMED: no project turns on <x>`. That covers
  zero skills, no guard, no memory store, no trimmed project and no toolchain file: none of them is a PASS or a
  FAIL. A zero where something is configured stays a FAIL (rule 7). M1 records each row's output on a fresh
  world, and T9 fixes the rows that differ.
- An off integration prints its SKIP line. One that is on and broken FAILs, naming the fix.
- A missing `config/plasma.json` gives one `!` line that names `plasma init`.

## 7. What ships

**Skills: none** (The owner, 2026-10-13). The engine must work with zero, and does:
- `relink_skills.py` links whatever is in `skills/` and prints a SKIP line at zero (T5);
- `sync_gsd_runtime.py --skills` creates `skills/` when it is missing (T11);
- `verify_skill_refs` has nothing to check without a `skills_keep`;
- the fresh-install test runs with zero skills.

**What the README tells a stranger:**
- where their own skills go;
- that third-party skills come from their upstreams, among them GSD (generated by init), Anthropic's
  skill-creator, kepano/obsidian-skills, pbakaus/impeccable and Panniantong/Agent-Reach.

**Hooks:** the list in 3.5.

**Docs, all in English** (written by T10):
- `README.md`, about 150 lines:
  - what plasma does, requirements, install, `plasma new`, where skills go;
  - the project fields, pointing at `lib.PROJECT_FIELDS` and never copying it;
  - the public integrations (codex, gsd, caveman, hindsight), with how to switch each on;
  - doctor output, `plasma commit` and `--track`;
  - uninstall: remove the hook rows plasma wrote, the `~/.claude/skills` links into the checkout, and the project
    keys;
  - links to rulesync and ruler.
- `examples/AGENT-SYSTEM.md`, about 100 lines.
- `CLAUDE.md` and `AGENTS.md`: a short contributor guide covering tests, `plasma doctor`, `plasma commit`, and rules
  2, 3, 5 and 7.
- `LICENSE`: MIT, the owner 2026-10-13.
- `NOTICE`: the GSD attribution for the two hook copies and the upstream text quoted in `sync_gsd_runtime.py`'s
  patch anchors.

**The Spanish documents stay private,** in the data history: the unify plan, orchestration, the audits and every
design doc.

## 8. One change, one place

**Why there is no double work.**
- The owner's instance runs the very files the public history tracks. There is one working copy of each engine
  file and no second instance to mirror into.
- There is no export, no sync script and no cherry-pick between repositories.
- An improvement is one edit and one commit; publishing it is `git push`.
- A contribution from someone else arrives with one `git pull` in the same folder.
- Data never had a public twin.

What remains is choosing the history at commit time and keeping identity out of the public one. Both are
automated below, and neither adds work where none exists today.

**(1) One commit command: `plasma commit -m MSG [PATH…]`** (`plasma/publish.py`, T1).
- **Which files.** By default, every change in either history:
  - engine `git status` (tracked changes plus new files that are not ignored);
  - `fdata status --untracked-files=all` minus the paths the engine tracks.

  Named paths narrow the set.
- **Routing.** One rule: a path the engine's `.gitignore` does not ignore (`git check-ignore -q --no-index`) goes
  to the engine; every other path goes to the data history. The command stages each set in its own history and
  commits it with the same message, so a mixed change becomes two commits, both hashes printed.
- **A new file outside the allowlist goes private by default.** The command says so: `went to the private
  history; to publish it, add !/<path> to .gitignore`. Making something public is the one decision left to a
  person, and the safe default costs nothing.
- **Without a second history** (before the split, or a stranger without `--track`) it is plain `git add` plus
  `git commit`.
- **The commit-only rule.** CLAUDE.md, `CLAUDE.local.md` and the orchestration doc say "commit with
  `plasma commit`". A plain `git commit` stays safe:
  - engine-only changes commit as before;
  - a data path cannot be added without `-f`, and the pre-commit hook refuses one added with `-f`;
  - data left uncommitted is shown by `plasma commit` the next time it runs.

**(2) Personal-data guard on every engine commit and push.** All of it is `plasma lint` (`plasma/publish.py`,
T1), and the hooks are tracked in `githooks/` and enabled by `core.hooksPath githooks`.
- **`githooks/pre-commit`:**
  - refuses any staged path the `.gitignore` ignores (a `git add -f` of data);
  - then runs `plasma lint --staged`.
- **`githooks/commit-msg`:** the same patterns over the message. `plasma commit` reuses one message for both
  histories, and the owner's messages habitually cite "(The owner, date)".
- **`githooks/pre-push`:** `plasma lint --range <remote>..<local>`, over the content of every pushed
  commit.
- **Two pattern lists:**
  - **Public (in the engine, safe to publish).** Home paths `/(home|Users)/<name>/`, except `/home/user/`. Email
    addresses, except `users.noreply.github.com`, `example.com`, `example.org` and `localhost`. IPv4 in
    10/8, 172.16/12, 192.168/16 and 100.64/10. tailnet host names. Private-key headers. Files over 1 MiB, and
    font and image extensions.
  - **Private (`config/publish-deny.txt`, data, only on the owner's machine):** the owner's names, handle, addresses,
    project names, hosts and tailnet addresses.
  The scan found `owner@example.com` on 1980 old commits; none of them is pushed again. The author name is
  question Q1.

## 10. Testing

1. **`tests/sandbox.py`** gains two helpers (T7):
   - `copy_engine(dst)`, the engine files only. Before the split that is `git ls-files -c` minus
     `git ls-files -c -i --exclude-from=publish/engine.gitignore`; after it, `copy_checkout(untracked=False)`.
   - `seed(dst)`, which copies `examples/` and `tests/fixtures/config/` into a copy.

   Suites that need projects get them from fixtures, never from the owner's data.
2. **M1, before T7 and T8.** Run `plasma test` on an engine-only copy in a toy HOME, at nice 19. Then run
   `plasma doctor` on an engine-only copy seeded by hand with `examples/plasma.json` and a `plasma` project. Write
   every failing file and every row's line to `docs/archive/audits/portable-measure.md` (in the data history).
3. **`tests/test_fresh_install.py`** (T9).
   - **World:** `W/plasma` (an engine-only copy, `git init`, committed), `W/home`, and `W/projects/demo` (a repo
     with one commit), side by side as `may_write` requires. `bare_env` keeps the real PATH, so logging stubs for
     `npm`, `codex` and `systemctl` go first on it.
   - **Run:** `init --yes --without codex,gsd`. **No `unshare`**: Ubuntu 24.04 runners restrict user namespaces,
     and with every integration off nothing connects.
   - **Assertions:**
     - init exits 0 and the `npm` stub's log is empty;
     - every changed path lies under `W/` (manifests before and after);
     - every hook command in `W/home/.claude/settings.json` names a script that exists; it prints
       `N hook command(s) checked` and fails at N=0;
     - zero skills are linked, and the relink line reads `NOT RUN, NOT ARMED`;
     - no file written under `W/` contains the real HOME;
     - `plasma doctor` exits 0, and each of the five integrations' lines reads `NOT RUN, NOT ARMED`;
     - a second `plasma sync --all` dry-run has `pending_writes == 0`;
     - `plasma new W/projects/demo` leaves `git -C demo status --porcelain --untracked-files=no` empty, and its
       untracked files equal the set T9 pins from `sync_system_doc.py:256-264`.
   - **Controls, run every time:**
     - (a) with `integrations.hindsight` true, the hook-path assertion must fail naming
       `W/home/.hindsight/coding-agents/dist/claude-hook.js`;
     - (b) with the real HOME seeded into a project env, the no-real-HOME assertion must fail;
     - (c) on the owner's machine only, a world built with `copy_checkout(untracked=True)` before the split must
       fail the `only the plasma and demo projects` check; elsewhere it prints NOT RUN.

     Each failure message goes in the commit.
4. **`tests/test_publish.py`** (T1):
   - routing on a toy overlay;
   - the public patterns, each seen failing on a planted string and passing on its allowed form
     (`users.noreply.github.com`, `192.0.2.1`);
   - the pre-commit refusal of a `git add -f` data path.
5. **The gate.**
   - Every task in Phases 2–5 passes `scripts/dev/gate.py` with the owner's real data: real dry-runs byte-identical
     or changed only in declared lines, `plasma test`, `plasma doctor`, and project-P's files by md5, mtime and
     mode.
   - From T16b on, the gate also runs the `public tree` row.

## 11. The owner's machine: zero behaviour change, and the split

**Declared changes.** Phases 2–5 change no generated byte except these:
- the system-doc line for `plasma` becoming `SKIP` (T10);
- in `plasma doctor`, the new `integrations` row, `design` and `hindsight` coming from `doctor_extra`, and
  `plasma doctor NAME` losing its `hindsight` SKIP line (T6).

T11 changes only the text of the private `skills/gsd-update/SKILL.md`. Project-P receives nothing new, and the
gate's snapshot proves it at every merge.

**Git reads the split changes.** S moves no work-tree file. These are the git reads plasma makes against its own
checkout:
- `lib.may_write` → `git_dir(ROOT)`: the new `.git` is a main checkout, so the result is unchanged.
- `plasma test` → `git ls-files`: T6 adds the data history's list.
- `sandbox.copy_checkout` → engine only, which T7 prepares.
- `skills.neighbour_skills` → `git_dir(path)`: unchanged.
- `sync_system_doc.py:264` and `ensure_ignored(ROOT, …)`: the allowlist ignores both, and T1 copies today's
  ignore lines into it verbatim.
- `scripts/security/security_audit.py:115` hook manifest: T14 makes it read both histories.

**Already done (The owner, 2026-10-13):**
- the old private GitHub repository is deleted;
- the local `origin` is removed;
- the T7 backup is verified (section 8, point 4).

The orchestrator runs the split procedure in the main checkout, and **the owner approves every command**:
1. `python3 scripts/dev/gate.py baseline portable-split`.
2. Delete the 8 worktrees under `.claude/worktrees/`, plus `plasma-unify` and `plasma-portal-standalone` (The owner,
   2026-10-13). For each, first check that `git status --porcelain` is empty and `git cherry master <branch>`
   has no `+` line. Then `git worktree remove` it and delete its branch. Nothing linked is left to break.
3. `mv .git .forge-data.git`, then:
   - `git --git-dir=.forge-data.git config core.worktree "$PWD"`;
   - `git --git-dir=.forge-data.git config status.showUntrackedFiles no`.
4. In the data history:
   - `git rm -r --cached` every engine path, plus `.gitignore`, `README.md`, `CLAUDE.md` and `AGENTS.md`;
   - write `.forge-data.git/info/exclude`;
   - commit "split: the engine moved to its own repository".
5. In the engine:
   - `git init -b master`;
   - `cp publish/engine.gitignore .gitignore`;
   - `git config core.hooksPath githooks`;
   - set the no-reply `user.email` and the `user.name` of Q1;
   - `git add -A`, and check that the staged count equals `copy_engine`'s;
   - `plasma lint --all`, which must exit 0;
   - commit.
6. `gate.py check portable-split`: `GATE: PASS`, with the same `plasma test` pass count, since both histories are
   listed.

   **On any FAIL, all local:**
   - `rm -rf .git && mv .forge-data.git .git`;
   - unset the two config keys;
   - `git reset HEAD~1` (mixed, never `--hard`: the owner's uncommitted edits stay);
   - `git checkout -- .gitignore`;
   - run the check again.
7. **Seal the private history.**
   - Check that `git --git-dir=.forge-data.git config --get-regexp '^(remote|branch)\.|pushurl'` prints nothing
     (The owner already removed `origin`).
   - Install `.forge-data.git/hooks/pre-push`, mode 755:
     `echo "plasma data history: never pushed (no remote by design)" >&2; exit 1`.
   - **Control:** a push attempt must exit 1 with that message; write the output down.
   - **Why:** the public repository is named `danitrrga/plasma`. A remote re-added out of habit would publish
     everything the scan found.
8. **the owner runs.** A public push cannot be recalled, so the repository is created private and flipped after a
   look:
   - `gh repo create danitrrga/plasma --private --source . --push`;
   - read the file list and the README on GitHub, and wait for the first CI run to go green;
   - `gh repo edit danitrrga/plasma --visibility public --accept-visibility-change-consequences`.

## 12. Task list

**Rules:**
- At most two executors at once.
- Each brief names its files, the test it must see fail first, and the gate: `gate.py baseline/check <id>`, with
  real dry-runs byte-identical unless the task declares a line.
- "Approve" means the owner approves before it runs.

| Phase | Id | Model | Files | What | Test seen failing first | Gate notes | Approve |
|---|---|---|---|---|---|---|---|
| 1 | T1 | Sonnet | `publish/engine.gitignore` (new), `plasma/publish.py` (new), `plasma/cli.py` (two subcommands only), `githooks/{pre-commit,commit-msg,pre-push}` (new), `tests/test_publish.py` (new), `config/publish-deny.txt` (new, data) | the allowlist of 3.5 (`/*`, then `!/dir/` and `/dir/*` pairs, then `/.forge-data.git`, then today's `.gitignore` verbatim); `plasma check-public` and `plasma commit` (section 8) | check-public with the private list on today's engine files must fail and name them; a planted address in a toy tree fails, and its no-reply form passes; `plasma commit` on a toy overlay puts the engine path in one history and the data path in the other; a `git add -f` data path is refused | new files only; byte-identical | — |
| 2 | T2 | Sonnet | `plasma/lib.py`, `config/plasma.json` (new), `examples/plasma.json` (new), `tests/test_lib.py` | `lib.settings()` (cached; a missing file gives the `!` line of section 4), `lib.on(name)`, `INTEGRATIONS`; both JSON files complete (section 4) | `lib.on("codex")` with a toy file holding false gives False; no file gives the `!` line | byte-identical | — |
| 2 | T3 | Sonnet | `scripts/sync/sync_skill_keep.py`, `scripts/sync/test_sync_skill_keep.py`, `skills/new-project/scripts/register_project.py` and its test (private) | tables read from `settings()["skill_keep"]`; `@SET` and `~` expansion; gsd baseline only with `on("gsd")`; register writes the `extras` row into `config/plasma.json` | a toy `plasma.json` without `project-v.claude.json` in `extras` makes `--check` report it; register changes `plasma.json`, not the `.py` | byte-identical; `--check` exits 0 | — |
| 2 | T4 | Sonnet | `plasma/hooks.py`, `hooks/caveman_persist_level.js`, `tests/test_integrations.py` (new) | `ROW_INTEGRATION`; off rows dropped by exact command; `user_hooks` from config, appended after the code rows; the curfew and injection-audit rows deleted from code; `user_settings` from config; lazy import of jev setup; codex and jev writers return the NOT RUN line when off; `PLASMA` from `__dirname` | toy settings holding plasma's exact command for an off row plus a foreign `coding-agents` entry: the first goes and the second stays; a `user_hooks` row is appended | byte-identical in `~/.claude/settings.json` and `~/.codex/hooks.json` | — |
| 2 | T5 | Sonnet | `plasma/sync.py`, `plasma/mcp.py`, `plasma/skills.py`, `plasma/lib.py` (`ensure_ignored` only), `scripts/sync/relink_skills.py`, `scripts/sync/memory_doctor.py`, `tests/test_integration_sites.py` (new) | codex and hindsight gates at the call sites outside `hooks.py`; relink with zero or no `skills/` prints its SKIP line; `ensure_ignored` writes to `.git/info/exclude` for a repo-owned project; `MCPORTER_CONFIG` from config | codex off: no `.codex/` and no ignore line; empty `skills/`: no link and the SKIP line; a repo-owned project with codex on exits 0 (today `! codex mcp -> … NOT written`, exit 1) | byte-identical, or declared `gate.py diff` lines | — |
| 2 | T6 | Sonnet | `plasma/cli.py`, `tests/test_doctor.py` | the `integrations` row (integrations and `user_hooks` scripts); SKIP text for off rows and steps; `doctor_extra`; `session_wait`; `instruction_files_skip`; drop the per-project hindsight row and the `hindsight` and `design` CHECKS rows (they come from `doctor_extra`); `plasma test` lists both histories | a toy `doctor_extra` row appears; jev off gives `NOT RUN, NOT ARMED`; a `user_hooks` row naming a missing toy script FAILs | declared rows (section 11) | — |
| 3 | M1 | orchestrator | `docs/archive/audits/portable-measure.md` (in the data history) | section 10, point 2 | — | text only | — |
| 3 | T7 | Sonnet | `tests/sandbox.py`, `tests/fixtures/config/**` (new), the `tests/*.py` M1 names | `copy_engine`, `seed`; failing suites build their world from fixtures; the section 9 path lines in `tests/` | each named suite, run on `copy_engine`, fails before and passes after | byte-identical; same `plasma test` count | — |
| 3 | T8 | Sonnet | the `hooks/test_*` and `scripts/sync/test_*` M1 names | as T7; the tailnet and IP in `hooks/test_guard_tool_use.py:59,62` become documentation ranges (`192.0.2.1`, `198.51.100.1`), never CGNAT, which the public list flags | as T7 | as T7 | yes: hooks/ files merge after project-P's sign-off |
| 4 | T10 | Sonnet | `README.md`, `LICENSE` (MIT), `NOTICE`, `CLAUDE.md`, `AGENTS.md`, `examples/AGENT-SYSTEM.md`, `CLAUDE.local.md` (new: the owner's current `CLAUDE.md`), `config/projects/plasma.claude.json` (`writes_tracked_files: false`) | section 7 | `plasma metrics plasma --baseline` before and after: the house rules still load (if `CLAUDE.local.md` is not read, use `.claude/rules/house.md` and measure again) | declared system-doc line; `AGENT-SYSTEM.md` checked in master | — |
| 4 | T9 | Sonnet | `plasma/cli.py`, `scripts/sync/verify_skill_refs.py` (if M1 names it), `examples/project.claude.json`, `examples/mcp-registry.json`, `examples/toolchain.json`, `tests/test_fresh_install.py` (new) | `init` (with `--track`) and `add` (section 6); every doctor row M1 shows failing on a legitimate zero; the test (section 10, point 3) | before `init` exists: `plasma: invalid choice: 'init'`; each control's failure message | byte-identical (new commands only) | — |
| 5 | T11 | Sonnet | `scripts/sync/sync_gsd_runtime.py` | `UPDATE_NEW` without an absolute path; `--skills` creates `skills/` when it is missing; the orchestrator then runs `--skills --apply` in master | `--skills` on a toy root with no `skills/` fails today | declared: the `gsd-update` lines | — |
| 5 | T14 | Sonnet | `scripts/security/security_audit.py` and its test (private) | the hook manifest reads both histories | a toy overlay with a private hook modified: FAIL (today a silent pass) | private only | — |
| 5 | T16a | Sonnet | engine `plasma/*.py`, `bin/plasma`, engine `scripts/sync/*.py`, `scripts/metrics/*` | comments and docstrings: drop names, projects and dates, keep the reason; a string literal that names a project is renamed and declared | `plasma check-public --all` with the private list fails on these files before, and passes after | for each `.py`, `ast.dump` with docstrings removed is identical before and after, except declared literals; byte-identical dry-runs | — |
| 5 | T16b | Sonnet | engine `hooks/*`, `tests/*`, `examples/*`, `scripts/dev/gate.py` (adds the `public tree` row, which can only pass from here on) | as T16a; toy project names in tests become neutral (`project-p` → `frozen-app`, `project-v` → `app`) | as T16a | as T16a; the `public tree` gate row now PASSes | yes: hooks/ files merge after project-P's sign-off |
| 6 | S | orchestrator, Opus | — | split procedure (section 11) | the gate's own rows | `GATE: PASS` | yes, every command |
| 7 | T13 | Sonnet | `.github/workflows/ci.yml` | `plasma check-public --all` (public list) and `tests/test_fresh_install.py` on `ubuntu-latest`, on every push | a branch with a planted home path, and one with a hook pointing at a missing file, each go red | read the run's log, never only the badge (rule 8) | — |
| 7 | T15 | Sonnet | `scripts/dev/data_seed.py` (new, private), `docs/archive/workflows/plasma-execute.js` (in the data history), `docs/archive/orchestration.md` (in the data history) (the merge recipe) | `seed` and `export` (section 8, point 3); the two step rules; the cleanup condition | a toy task that edits `config/projects/x.claude.json` and one engine file: before T15 the worktree has no project; after it, the merge leaves two commits, one per history | private only | — |
| 7 | P | orchestrator | `docs/archive/orchestration.md` (in the data history), `docs/archive/unify-plan.md` (in the data history), `docs/AGENT-SYSTEM.md` | `plasma commit`, `fdata`, the new gate row; one decision-log line | — | text only | — |

**Waves:** T1 · T2 · T3+T4 · T5+T6 · M1 · T7 · T8 · T10 · T9 · T11+T14 · T16a+T16b · S · T13+T15 · P.
- T5 follows T2, and T9 follows T6 and T10, because they share files.
- T16 comes after every task that edits engine code, so it strips the final text once.
- T13 needs the public repository, and T15 needs `.forge-data.git`.
- None needs Opus: every decision is made here.

**Count:** 16 tasks plus M1, S and P. Against the previous draft:
- T12 is done by the owner;
- T16a and T16b are new (The owner asked for them);
- T15 replaces the symlink helper.

The net is +1.

## 13. Cut, and why

- **Layouts (b) and (c):** the owner chose (a). The measurements stay in 3.1 and 3.2.1.
- **A plugin or marketplace:** see 3.3.
- **Publishing any skill:** the owner chose this. GSD's skills are generated locally from the npm package instead.
- **The design engine, taste library and fonts; new-project and repo-kit:** personal, licence blockers, or
  the owner's house way. `plasma new` covers registering a project.
- **Hindsight and Jev setup for strangers:** both switch off cleanly. Jev's code is private, and Hindsight on
  is documented as built for one machine.
- **A `plasma data` subcommand, a doctor row for backup age, macOS support, an uninstall command:** no observed
  need. (Of these, macOS support came with phase 23 and `plasma uninstall` exists.)
- **Mirroring or exporting between the histories:** layout (a) has a single copy, so there is nothing to mirror
  (section 8).
- **The Spanish documents in English:** they stay private.

## 14. The owner's answers (2026-10-13), and what is still open

**Answered:**
- Licence: MIT.
- Repository `danitrrga/plasma`, commits under his GitHub no-reply address. The old private repository is
  deleted, `origin` is removed, and the T7 backup is verified.
- Layout (a).
- No skill is published.
- Strangers get none of his defaults.
- Comments lose names, projects and dates (T16).
- The leftover worktrees go, after the usual check.
- GitHub CI runs the fresh-install test on every push.
- Codex reads only the public `AGENTS.md`.
- The branch is `master`.

**Still open:**

- **Q1. Which name goes in the licence line and on the public commits?** MIT needs a copyright holder, and git
  needs an author name.
  - Recommended: your GitHub handle `danitrrga`, as `Copyright (c) 2026 danitrrga` and `user.name danitrrga`.
  - The handle is already public as the repository's owner. `LICENSE` is the one file the name check skips.
  - The other choice is your full name, in `LICENSE` only.
- **Q2. Who publishes engine changes, and when?**
  - Recommended: the orchestrator runs `git push` after each merge that passes the gate. The pre-push name and
    address check runs first, and CI checks the result.
  - The other choice is that you push by hand, batched. That is safer, but it is a step you would have to
    remember.
