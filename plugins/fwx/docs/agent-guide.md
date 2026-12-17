# fwx: agent reference

For an agent that sets fwx up, repairs it or changes it. Read it on demand (it is never loaded at session start): the
sections are meant to be jumped to. A person wants the [README](../README.md); a contributor also reads
[AGENTS.md](../AGENTS.md) and [CONTRIBUTING.md](../CONTRIBUTING.md).

fwx runs a software project in stages. A phase is discussed, frozen, planned, checked, executed in waves of agents (each an
Orca worker in its own worktree), reviewed, and closed with a pull request that a review gate lets merge. Every step leaves a
file in the project's `.fwx/` folder and a row in an audit log, so a session that dies is picked up from the files.

The doctor rows that check a project's fwx setup (`fwx ignore`, `fwx fields`, `fwx tags`, the harness registration) belong to
the tool that installs the plugin, and each row's cause and fix is in that tool's guide; this guide covers what a row points at.

## 1. Architecture: how the parts fit

```
bin/fwx            the one entry point; routes a command through lib/fwx/routes.py, loads only the module that command needs
lib/fwx/           the engine: routes, config, state, layout, plan, linear; commands/ (one file per object), core/ (the gate's
                   logic: tags, record, globs, trusted, evidence, verify, arm, ci_gate, gh), execute/ (waves: prepare, spawn, run,
                   integrate, review, close, cost)
skills/<name>/     what the owner starts: SKILL.md and the references it loads
playbooks/         rules the skills and agents read by path: orchestrating, principles, stage-commands, style
agents/<role>.md   one agent each, the neutral source; agents/render.py writes agy's and Codex's forms from it
data/              stages.json (the stage machine), tags.default.json (the tag catalogue), linear/ (labels and issue templates), executor-brief.md
templates/         the files `phase new`, `heal new` and `milestone new` write
gate/ and .github/ the review gate: gate/review_gate.py, the reusable workflow review-gate.yml, checks.yml, tags.json
orca/              an Orca plugin: the status chip and the Session panel
forge-plugin.json  the manifest a setup tool reads: skills, harness, permissions file, settings, gate section, the guide
permissions.json   the allow rules a project's settings.local.json gets for fwx's commands
tests/             plain scripts, one file each, run in parallel by the setup tool's runner
```

The pieces and who uses them:

- **Skills** (`catch-up`, `discuss`, `execute`, `factory-issue`, `gather-context`, `heal`, `premortem`, `wayfinder`) are the
  owner's commands. A skill is a runbook for the orchestrating session; it calls `fwx` commands and launches agents. In Claude
  Code the owner types `/fwx:<skill>`; Codex and Antigravity have no plugin commands, so the owner asks for the skill by name.
  `factory-issue` stays typed-only, because the factory it feeds is paused. `premortem` and `execute` start only on the owner's
  words (premortem is his sign-off, execute starts the code).
- **Playbooks** are read by path from the skills and agents, never injected into every agent: `orchestrating` (what a session does
  after the discuss, whichever command started it), `principles` (where a fix goes and the rules of the system, each with what
  enforces it), `stage-commands` (the command that continues each stage) and `style` (colour per role, the `### fwx ▸ <STAGE>`
  banner).
- **Agents** are the twelve roles in `agents/`: `planner`, `pre-mortem`, `post-mortem`, `executor`, `reviewer`,
  `security-reviewer`, `review-verifier`, `researcher`, `demo`, `ui-walker`, `ui-verifier`, `skill-proposer` (the fixer and the
  resolver are modes of the executor, chosen by the brief). Each agent gets, by path in its brief, only what its job needs; a critic
  or a reviewer gets files, never the author's reasoning. See section 6.
- **`.fwx/`** is the state, one writer per file (section 2). **Orca** supplies the workers and their worktrees: `fwx wave run`
  needs the `orca` command line; discuss, plan and the mortems do not.
- **The review gate** decides whether a pull request may merge from the tags of what it changes (section 5).

Where a harness lacks something, the text says so instead of failing: a file of the plugin is found with `fwx path <file>`
(never a harness variable), and a session without the `Agent` tool starts a role with `fwx agent start`.

## 2. Lifecycle and `.fwx/` layout

A project's documents live in `.fwx/[subprojects/<name>/]`:

```
project.md  tree.excalidraw  progress.excalidraw  progress.spec.json
adr/NNNN-slug.md        research/        durable/
milestones/vN/milestone.md
milestones/vN/phases/NN-slug/   context.md premortem.md plan.md postmortem.md audit.tsv research/ demo/
milestones/vN/phases/NN-slug/<NN.K-slug>/    a subphase (a part of the phase), the same files
milestones/vN/heal/NN-slug/     plan.md status.md research/   (documents only: no audit file, no stage)
factory/<KEY>/                  a working folder of the factory
```

`lib/fwx/layout.py` is the naming rule: every path under `.fwx/` is lower-case with hyphens, and `forge commit` runs the rule over
each `.fwx/` path it commits and refuses a bad one, saying where it belongs. `python3 -m fwx.layout [ROOT]` with `lib/` on
`PYTHONPATH` checks a whole tree. Never write a `.fwx/` file by hand: its files come from commands, except the `## Decisions` and
`## Assumptions` of `context.md`. A one-use document (a brief, a report) lives in its run's folder, never in a general one.

**Stages.** `data/stages.json` is the machine. A phase (the `session` table) starts at `discuss` and moves
`discuss` → `premortem` → `planning` → `postmortem` → `executing` ⇄ `reviewing` → `phase-review` → `closed`; `cancelled` ends a
discuss. A factory job (the `factory` table) starts at `claimed` and moves through `intake`, `discuss`, `premortem`, `planning`,
`postmortem`, `executing`, `pr`, `babysit`, `deciding`, `handover` to `done`; `failed` and `needs-owner` return to `claimed`.
Only the orchestrating session writes a stage, only with `fwx stage <folder> <stage> --why-file -`; a refusal exits 1 with
`<a> -> <b> is not in data/stages.json (session)` and writes nothing, and retrying changes nothing. From the execution on the stage
is written on the part's folder (its subphase folder, or the phase folder when there are none).

**One writer per file.** `audit.tsv` gains a row only through `state.append_audit`, in a single write. A command that takes free text
has a `-file` twin of the option (`--why-file`, `--use-file`, `--reset-file`) that reads a file or, for `-`, stdin: pasted inside
double quotes, a backtick or `$(...)` runs in the shell, from a file it does not. Give the option or its twin, not both (exit 2).

**Exit codes** are the same across commands: `0` done, `1` a failure or a refusal of the data, `2` a usage error or an unusable
configuration, `3` the owner's move (a `needs-owner` stop), `42` an executor's worktree starts at the wrong commit, `43` the
project's `worktree_setup` failed, `77` NOT RUN (a tool, key or network is missing), `124` a wait that ran out. A check that cannot
run prints `NOT RUN, NOT ARMED`, and is neither a pass nor a fail.

## 3. Configuration and harness delivery

fwx reads one file, `.claude/fwx.json` of the project's main checkout, and only through `lib/fwx/config.py`. From a worktree or any
subfolder it finds the main checkout's file through git's common directory. A setup tool (forge) generates it: `forge sync --apply
NAME` rewrites it from the project's file and from the `framework` section of forge's own configuration, so a hand edit there is lost on
the next sync. Where no setup tool writes the file, write it by hand to the schema:

```json
{ "schema": 1,
  "project": { "checks": ["npm test"], "default_branch": "main" },
  "models": { "executor": { "small": "haiku", "normal": "sonnet", "big": "sonnet" } },
  "rounds": 3,
  "linear": { "labels": { "needs-owner": "your-label-for-it" } } }
```

A hand-written file needs `project.checks` (the commands that gate a wave: `fwx verify` and `fwx wave new` refuse with none) and
`project.default_branch` (the session's phase branch starts from it and the closing's pull request goes to it; no setup tool reads
it from git for you). Before the first `fwx wave run`, `worktree.baseRef` must be `"head"` in `.claude/settings.local.json` (or
another of the project's Claude settings files): without it an agent's worktree starts from the default branch and not from the
phase branch, and `fwx wave new` refuses and says so.

Keys left out keep the defaults in `DEFAULTS` of `config.py`, so a file may hold only what changes; a `models` entry may name one
role and one size. `schema` must be 1. A bad file is an error that names the fix; with no file the defaults apply and one line on
stderr says so. The roles and sizes are the `ROLES` and `SIZES` of `config.py`. `agents` names the agent a role's Orca worker runs
(`claude`, `antigravity` or `codex`; a role with no entry is `claude`), and each model is a name that agent takes: for Claude Code
an alias (`sonnet`, `opus`, `haiku`, `fable`), never a full model id; for agy a model id of `agy models`; for Codex an OpenAI id. A
role switched to another agent needs its `models` entry too. The planner defaults to `opus`: a plan with no Opus sets
`models.planner` to another alias.

### The keys

Every top-level key of `DEFAULTS`, with what it changes:

- `schema`: the file's format; must be `1`.
- `framework` (default `true`): whether the project runs on the framework; `fwx discuss` stops when it is `false`.
- `project`: the project's own facts, listed below.
- `models`: the model alias for each role and size, seeded by `_seed()` (the planner on `opus`, the runner on `haiku`, the rest
  `sonnet` with the exceptions that function lists); `fwx model <role> <size>` prints one and exits 2 on an unknown role or size.
- `agents`: the agent a role's worker runs (above); default `{"council": "antigravity"}`.
- `limits`: the most agents at once, a fixed number that nothing measures: `default_cap` is `{"supervised": 3, "unattended": 4}` and
  `per_project` maps a role to its own number (`executor`). `fwx wave run` and `wave new` read the executor's as `cap` of the part's
  `args`. A value that is not a positive whole number is an error that names the key, never "no limit". The agents of other sessions
  are not counted; the older keys `on`, `ram_min_free_gb` and `ram_per_agent_mb` are ignored.
- `rounds` (default `3`): the cap of rounds a job may use; `fwx rounds <dir>` counts against it.
- `critique_rounds_unattended` (default `2`): the cap of critique rounds of a plan when nobody is present.
- `linear`: `linear.labels` maps a label's neutral name in this repository to the name it has in your Linear workspace (default none;
  a name with no entry is used as it is).
- `factory`: `ui_bugs` (`false`) sends mechanical UI fixes to the factory, and `fwx discuss` reads it. Any other key is ignored.
- `integrations`: which optional tools are armed, each `false` by default: `consent` (the consent window) and `notifications`. forge
  writes them from its own switches and has none for `notifications`, so that one stays `false`.
- `paths` (default `{}`): where a project's own tools are; `paths.verdict` is the verdict tool `fwx discuss` reports to the demo agent.

The `project` table:

- `project.name`, `project.main_checkout`: the project's name and main checkout; forge writes them, and without a file they are the
  folder's name and path.
- `project.linear_project`: the Linear project the framework files issues in (default none).
- `project.default_branch`: the branch pull requests go to, which `fwx verify` treats as the default branch (forge reads it from
  git); `project.factory_branch` (default `"factory"`) is where factory work lands.
- `project.checks` (default `[]`): the commands that gate a wave; `project.checks_quick` (`[]`) are the quick ones `fwx wave` runs in
  each worktree. At the end of a part the gate is GitHub CI when it can answer: with a GitHub origin, `gh` signed in and a workflow
  file named `ci.yml` in the repository's `.github/workflows`, fwx pushes the phase branch (`fwx/<milestone>-<phase>`, never forced)
  to `origin`, opens a draft pull request for it and takes the CI run on it for `project.checks`, so it needs push rights; with no
  GitHub origin or no such file, `project.checks` run here; with both, they never do: a pull request that conflicts with the default
  branch gets that branch merged in, and no `gh`, no run or a red base stops the run for the owner. A check CI cannot run goes in
  `checks_quick`, which always runs here. In a `checks_quick` command `{base}` is replaced, before it runs, by the commit origin
  already holds of the phase branch (`refs/remotes/origin/<branch>`), else the merge-base with the default branch, else the head
  before this merge: the range the next push sends, so a check can scan only the commits about to be pushed
  (`gitleaks git --log-opts={base}..HEAD`); every brief and a red check's `why` show the command with the sha filled in. A red CI
  run puts the end of each failed job's log (`gh run view --log-failed`, redacted, the last 40 lines, 4000 characters) in the brief of
  the fixer; a `gh` that cannot give it leaves the job names, and the verdict is the same.
- `project.wave_ci` (`false`): CI after every wave, not only at the end of the part (a run of CI costs minutes, so it is opt-in). With
  it on, a project with CI, and a wave that is not the last, `fwx wave run` pushes the phase branch (never forced) once the wave is
  merged and its quick checks passed, and starts the next wave's executors at once, from that head, while CI runs. The next wave's
  merge first waits for that verdict, by the head's sha. Green: it goes on. Red: a fixer scoped to the files of that wave's tasks, with
  the log tails, starts beside the next wave's executors inside the cap of workers; its branch merges before the wave's own at that
  merge. A job still red after a wave fixer ran gets no second one: it stays for the final gate. A CI that cannot be asked or shows no
  run is no stop: the run says it has no verdict and the final gate decides.
- `project.check_timeout_s` (default `1200`): the seconds one check may run before fwx stops it. `fwx verify`, the gate, `fwx wave new`'s
  base checks and `fwx wave merge` use it, and a base check stopped by it is `NOT RUN` and names the limit it had. Anything but a
  positive whole number is an error that names the key.
- `project.protected_paths` (`[]`): globs a task may not write without the security review, added to the defaults
  (`DEFAULT_PROTECTED_PATHS` in `plan_form.py`).
- `project.production` (`{"branches": [], "commands": []}`): the branches a merge ships to users from and the commands that deploy; a
  deploy runs only through the consent window.
- `project.verdict_command` (default none): the command the demo agent runs to show a UI change in the app.
- `project.ui` (`false`): whether the project has a screen; `fwx discuss` reports it.
- `project.app_run` (default none): how the UI walk starts and stops the app, an object of `up`, `run`, `down` and `url` (strings),
  and optionally `login` (the command that signs a demo session in), `ready` (a text only the logged-in app shows) and
  `ready_timeout_s` (the seconds to wait for it, a positive number).
- `project.worktree_setup` (`[]`): the shell commands `fwx wave setup` runs in each new worktree, before any check.
- `project.team` (`false`) and `project.docs_branch` (`false`): section 4.
- `project.repos` (`{}`): the git repositories nested in the workspace's folder, each its own repository and no submodule: a table
  of a name to an entry with a `path` (relative to the workspace, a folder inside it) and, for that repository only, any of
  `checks`, `checks_quick`, `worktree_setup`, `protected_paths` and `default_branch`. An entry's key replaces the workspace's value
  and a key it leaves out is the default, never the workspace's: a plugin must not run the workspace's checks or setup. Every other
  `project` key stays the workspace's. A path outside the workspace or that is not a folder is a `ConfigError` naming the key. Run
  fwx in such a repository, or in a worktree of it, and the workspace is its home: `.claude/fwx.json`, `.fwx/` and everything fwx
  writes under `<workspace>/.git/fwx` (`config.fwx_dir`) stay at the workspace, while `config.repo_checkout` is the repository itself.
  A repository with a `.claude/fwx.json` of its own is its own project and is never re-homed.

### Changing a key

The file is generated, so change its source and not the file. For forge that is the project file's field (`config/projects/<name>.json`
for a `project` key) or the `framework` section of forge's configuration for any other, then `forge sync --apply NAME` (plain `forge
sync` shows what would change). Not every key reads from there: `factory.ui_bugs` is the project file's `factory_ui_bugs`;
`project.name` is the project file's `project`; `project.default_branch` is read from git; `project.factory_branch` is fixed at
`"factory"`; each `integrations` switch is forge's own switch for that tool. Where no setup tool writes the file, edit
`.claude/fwx.json` by hand. Either way, end a model change with `fwx model <role> <size>` to show the new value is the one in force; no
command reads the other keys back, so re-read the file.

### What is not configurable

The fixed core is code and text, changed by a change to this plugin and never by a key: the stage table (`data/stages.json`), the plan's
format, the blocks that stay in every plan and report, the default protected paths, and the texts of the agents and skills.

### Delivery per harness

The manifest's `harness` lists `claude`, `codex` and `agy`. A setup tool delivers the skills to each (for Codex, `.agents/skills`),
and the agents render from their one neutral source: Claude Code loads `agents/<role>.md` as it is; `python3 "$(fwx path
agents/render.py)" agy|codex --out DIR` writes the same roles in agy's form (its tool names, no `color:`) or as Codex's
`.codex/agents/*.toml`. Skills and playbooks find the plugin's files with `fwx path <file>` and name a skill by its name; `/fwx:<skill>`
is Claude Code's form of it.

### Platform

fwx runs on Linux, Windows and macOS. On Windows `bin/fwx.cmd` starts it from cmd.exe and PowerShell, a project's checks and
worktree setup run in Git's bash (`MSYS_NO_PATHCONV=1`), and what a run starts lives in a job object that ends with it. Without
`/proc` (Windows, macOS) cleanup reads a worktree lock's pid without its start time and lists no leftover processes. It needs Python
3.11 or newer; on Windows also Git for Windows, and `python` or `py` on `PATH` for the bare `fwx` of the skills. The UI walk needs
agent-browser 0.43.0.

## 4. Team mode and the `fwx-docs` branch

A project runs on five team rules when `team: true` is set, in the project file or in the shared file (it is `project.team`):

1. A phase is made with the Linear issue key (`fwx phase new <slug> --issue <KEY>`, as `VIT-42`), which a number already taken refuses.
2. A session binds only to its own phases: another person's phase is offered and attached to no one but its author, unless `--take`
   hands it over on purpose.
3. The `.fwx/` documents are pushed straight to origin, by design and not by pull request: to the default branch, or to `fwx-docs`
   when the project keeps them there.
4. `fwx phase list` fetches the place where the documents are kept and brings the others' phases; when it cannot, it says in one line
   what to run.
5. The phase's author signs off its stop and gates; the review between people is the merge of its pull request by the people the team
   document names as mergers.

A project may keep a shared file in its checkout (forge: `.claude/forge-project.json`) that the whole team gets by `git pull`. It sets
the project's shape and its checks only: `framework`, `factory`, `factory_ui_bugs`, `checks`, `checks_quick`, `worktree_setup`,
`protected_paths`, `linear_project`, `check_timeout_s`, `default_branch_protected`, `skills_keep`, `team` and `docs_branch`. It never
names MCP servers, and nothing in it adds a hook, a permission or an environment variable, with one exception: a shared `framework:
true` fills `LINEAR_API_KEY` from the member's own secret and brings fwx's permission rules.

### Keeping the documents on their own branch

A team can keep the `.fwx/` documents off its default branch, on one shared branch of their own, `fwx-docs`: the default branch then
holds only code, a code commit on it is never touched by `fwx docs commit`, and no pull request is added for the documents. The team
chooses this with one setting, `docs_branch: true`, in the shared file (or in each member's project file), written by `forge sync
--apply` to `project.docs_branch` (it needs `project.team` and is refused beside `default_branch_protected`). In order:

1. Set `docs_branch`, then run `forge sync --apply`.
2. Each person runs `fwx docs branch` once in their clone. The first one creates `fwx-docs` on origin (one empty commit); every clone
   then makes `.fwx/` a worktree of that branch, where it is, and hides it from the main checkout with the line `/.fwx/` in the
   clone's own `.git/info/exclude`. No tracked file changes.
3. From then on `fwx docs commit` commits and pushes the documents to `fwx-docs`, from a main checkout on any branch, and `fwx phase
   list` and `fwx phase new` fetch it first.

Documents already in `.fwx/` that origin's `fwx-docs` lacks stay, and `fwx docs commit` publishes them. One whose path `fwx-docs`
also holds with other contents is listed and refused: move it out of `.fwx/`, run the command again, then merge by hand. The command
refuses, in one line and changing nothing, when the setting is off, there is no origin, origin keeps `.fwx/` on its default branch or
on both branches, the checkout still tracks files under `.fwx/` (run `git pull`), the local `fwx-docs` branch has a commit origin
lacks, something is at `.fwx-new`, or, on Windows, another process holds a file or folder inside `.fwx/` open. Run again on a set-up
clone it says so and changes nothing; a run that stopped half way is finished by the next one.

### Moving the documents

fwx never moves the documents between the default branch and `fwx-docs`. A live team moves them by hand, once, with one person (the mover) and the others pausing. In the commands, `<default>` is the name of the default branch. Until the move is done, fwx refuses to set up or to publish where origin's documents are not.

#### Turning it on

The documents are on the default branch and the team wants them on `fwx-docs`.

##### Everyone, first

Publish what you have, and run this again until it says nothing to commit; then pause until the mover says the move is done (a document you did not publish can be replaced by the pull below).

```sh
fwx docs commit -m "documents before the move"
```

##### The person who moves

Take `.fwx/` out of the default branch's index:

```sh
git pull
git rm -r -q --cached .fwx
```

Set `docs_branch` to true in the shared file and stage it with `git add`, if the team keeps the setting there. Then commit, and push both branches in one atomic push: `fwx-docs` gets the documents' tree, the default branch the commit that removes them.

```sh
git commit -q -m "move the documents to fwx-docs"
git push --atomic origin "$(git commit-tree HEAD~1:.fwx -m 'fwx documents')":refs/heads/fwx-docs HEAD:refs/heads/<default>
```

If origin refuses the push, run `git reset -q HEAD~1` and start again from `git pull`. When it is accepted, set up your own clone:

```sh
forge sync --apply
fwx docs branch
```

##### Everyone else

When the mover says the move is done, bring the removal in (it deletes the copies of the documents you had published). If `git pull` stops on a document of yours, move that document out of `.fwx/`, restore the file with `git restore`, run `git pull`, and merge your change back by hand after the setup.

```sh
git pull
```

Set `docs_branch` in your own project file if the team does not keep it in the shared file, then:

```sh
forge sync --apply
fwx docs branch
```

#### Turning it off

The documents are on `fwx-docs` and the team wants them on the default branch again. Everyone first publishes as above (`fwx docs commit` until it says nothing to commit) and pauses.

##### The person who moves

Make `.fwx/` a plain folder again and remove the line that hides it:

```sh
git worktree unlock .fwx
rm .fwx/.git
git worktree prune
exclude="$(git rev-parse --path-format=absolute --git-path info/exclude)"
grep -vx '/.fwx/' "$exclude" > "$exclude.new" || true
mv "$exclude.new" "$exclude"
```

Clear `docs_branch` in the shared file (or in your project file) and stage the shared file with `git add`. Then add the documents (read the `git status --short` it prints: only documents may be staged), commit, and push the default branch and the deletion of `fwx-docs` in one atomic push:

```sh
git add .fwx
git status --short
git commit -q -m "keep the documents on the default branch"
git push --atomic origin HEAD:refs/heads/<default> :refs/heads/fwx-docs
git branch -q -D fwx-docs
forge sync --apply
```

##### Everyone else

Clear `docs_branch` in your own project file if the team does not keep it in the shared file. Then, while `/.fwx/` is still excluded (so the pull keeps your folder), rebuild:

```sh
git worktree unlock .fwx
rm .fwx/.git
git worktree prune
git pull
exclude="$(git rev-parse --path-format=absolute --git-path info/exclude)"
grep -vx '/.fwx/' "$exclude" > "$exclude.new" || true
mv "$exclude.new" "$exclude"
git branch -q -D fwx-docs
forge sync --apply
```

## 5. Review gate and tag catalogue

A pull request's merge rule follows from the tags of what it changes. `.github/tags.json` of the base branch (fwx's
`data/tags.default.json` when the repository has none) gives each tag a `floor` severity and the path globs that carry it; a changed
path takes the highest floor of the tags that match it (`unmatched` when none does, `medium` by default), and a PR's severity is the
highest of its paths, its planner tags and any `sev:` or tag label (a label only raises). An edit to what the checks run
(`trusted_edits`) or to the gate's own files is `critical`. Globs: `**` crosses `/`, `*` and `?` do not, no braces, every match
ignores case. `fwx tags check` prints the parcel, `<severity> [<tags>]: <why>`.

| Severity | Review | Passes when (at the head) | Merges |
|---|---|---|---|
| `low` | none | at once | armed by fwx; GitHub merges |
| `medium` | one reviewer, another session and model than the author | a valid review record | armed by fwx; GitHub merges |
| `high` | a council: two model families, blind to each other (or Opus and Sonnet when the catalogue's `fallback` says so; never Haiku) | a valid review record | armed by fwx; GitHub merges |
| `critical` | as `high`, one seat with the security lens | never: pending "owner merges" | the owner merges |

`owner_merges` in the catalogue lists the severities that wait for the owner (`critical` when absent); a PR with a `review` label waits
too. The workflow `.github/workflows/review-gate.yml` runs on `pull_request_target` and `issue_comment`, both checking out the default
branch so a PR never judges itself, and `gate/review_gate.py` posts the status `Review gate` on the head commit. A status belongs to
the commit, not the PR, so every open PR into the default branch at that head counts together: their labels and files united, the
newest record deciding. A repository guarded by the setup tool calls this workflow from its own caller, pinned by commit; the
manifest's `gate` section (`workflow`, `script`, `catalogue`, `lib`) tells the setup tool where the pieces are.

**The record.** The evidence is a review record, a PR comment posted with `fwx tags record --post --pr N FILE` after the same rules
pass locally (`--check FILE`). The newest collaborator record at the head decides. It is valid when every reviewer read every changed
file (one GitHub shows no patch for is included), no blocker is open and every fixed blocker was re-checked at that head; a new push
makes the gate pending until the reviewers re-check. A reviewer may instead say `read_at` (the head it read): that seat must have a
non-empty `looked_at` and counts beside one or more `recheck: true` reviewers, at least one at the head, each with a valid `read_at`
and non-empty `looked_at`, whose `looked_at` across rounds cover every file the seat's lacks (a fresh session, not Haiku, not the
author's model; it counts toward neither the two families nor the security lens). A record is self-attested: the gate catches a
missing review, a stale head, one family where two are owed and an unread file, not a false record.

**Arming.** Agents do not merge. `fwx tags arm --pr N` arms GitHub's auto-merge as the owner, only when the PR is open, not a draft,
based on the default branch, the repository allows auto-merge and the default branch requires `Review gate`, its severity is below
`owner_merges` with no `review` label, and a `Review gate` already on its head names that severity; otherwise it says why not. It
never uses `--admin`. `wave close` runs label, record and arm in that order.

**Reading a pending gate.** `fwx pr status N` prints the state, the checks, the gate's text and the head. `pending` after a push means
the record is for an older head; `owner merges` means critical or an `owner_merges` severity; a gate that never posts means the
workflow did not run (check the repository's Actions policy and that the caller's pin exists).

## 6. Agents, briefs and execution

Every agent's brief is a file the launch gives by path. The roles:

| Role | Launched by | What its brief gives |
| --- | --- | --- |
| `planner` | `premortem` | the phase folder: `context.md` (its `## Decisions` and `## Assumptions`) and any critique, via `fwx plan brief` |
| `pre-mortem` | `premortem` | `context.md`, `project.md`, the milestone, the open phases (`fwx phase list --json`) and the open issues (`fwx linear list --open --json`) |
| `post-mortem` | `premortem` | the plan, `context.md`; on a returned job also `git diff` of the branch |
| `executor` | `fwx wave run` | one task of the plan: its files, tests and limits, with `context.md` and `plan.md` |
| fixer (an `executor` mode) | `fwx wave run` | the findings to fix (one commit each) or the red check or gate, with the plan's files as scope |
| resolver (an `executor` mode) | `fwx wave run` | the branch to merge in, the quick checks and the task trailers |
| `reviewer` | `fwx wave close` | the diff `<base>..<head>`, `context.md`, `plan.md`, the success criteria with the measure of each and, for UI, the approved prototypes; never the author's reasoning |
| `security-reviewer` | `fwx wave close` | the same diff and files and the protected paths the diff touches |
| `review-verifier` | `fwx wave close` | the reviewer's findings and the diff |
| `researcher` | the orchestrator, in a discuss | one angle to read, `context.md`, and the file to write under the phase's `research/` |
| `demo` | the orchestrator, in a discuss | one UI decision, `context.md`, the folder to write and the verdict tool |
| `ui-walker` | `execute`, the UI walk | one axis (`breaker` or `critic`), a session, the run folder, the tramo's screens and a command budget |
| `ui-verifier` | `execute`, the UI walk | the mode (`tramos` or `verify`) and its inputs |
| `skill-proposer` | `execute` | `context.md`, `plan.md`, the phase branch and the base commit |

**Launching.** In Claude Code the orchestrator uses the `Agent` tool with `subagent_type` `fwx:<role>` and the model `fwx model <role>
<size>` prints. A session that is not Claude Code starts the role as an Orca worker: write the brief to a file, `fwx agent start <role>
--brief FILE` (it prints `{dispatch, run}`), `fwx agent wait <dispatch>`, then release the worker with `orca orchestration
worker-release`. `fwx plan brief <dir> <step> --head` prints a `launch` line that says which applies.

**A part's run.** `fwx wave run --part-dir <dir> --plane session --branch <phase branch>` validates the part, checks its base, then
runs every wave and the gate, each agent an Orca worker; it prints `run <R> <done|failed|needs-owner>: <why>` and exits 0, 1 or 3
(before any worker: 1 a red base the part did not make; 77 a base check out of time; 2 a refusal). `--fix F`, `--revert IDS`, `--from
gate` and `--resume R` take a correction, a revert, the gate again and a cut run up. `--orchestrator orca_session_id:<uuid>` sends
that chat each worker's question and escalation, a stall notice and one status line at the end; `orca orchestration send --to
dispatch:<D>` answers the worker. An executor whose report is rejected gets the note back as a follow-up to its own dispatch; one
repair per task. A needs-owner stop is a pause (state `active`, workers kept, `--resume` carries on) when Orca faulted past
`FWX_ORCA_RETRY_S` (300 s), when the shared git setup changed while a batch ran, and when a read-only seat left changes in its
worktree twice; open review findings, rounds or the mechanical limit used up, a trusted edit and a red base the part did not make are
ends, and `--resume` refuses them. The review runs once at the close (`wave close`).

**Worktrees.** With Orca on the `PATH` every worktree fwx makes is an Orca worktree under `~/orca/workspaces/<project>/`: the phase's
(`fwx worktree phase`), each executor's, the UI walk's app (`<part>-ui-walk-r<K>`) and a second model's critique seat (`fwx worktree
seat`, removed with `fwx worktree remove`). They are children of the phase's worktree when one holds the phase branch. Without Orca
they are plain git worktrees under `<main checkout>/.claude/worktrees/`. A reviewer reads an Orca worktree and never a clone. An agent
that writes starts with `fwx base <sha>` and `fwx scratch new <run> <unit>` and keeps its report and `TMPDIR` in that folder.

**Orca plugin.** `orca/` is an Orca plugin (Orca 1.4.259 or later): a status bar chip for the workspace in view, whose bar is `progress`
of `fwx session --json`, and a "Session" panel. Load it with `orca plugin dev load <plugin folder>/orca` (Orca prints a fingerprint
and the access it asks for: read the workspaces, run `fwx` in them; approve with `--approve <fingerprint>`), remove it with `orca
plugin dev unload`. Its tests are `orca plugin test` and `orca plugin check`; `fwx` must be on Orca's own `PATH`.

## 7. Commands

One section per object of `lib/fwx/routes.py`, the one table that names a command (an object alone runs its default verb). `fwx
--help` lists every command grouped by object; a command is a file `lib/fwx/commands/<name>.py` with a `main(argv)` and its first
docstring line is its help, so there is no list to edit. A command asked for loads only its own module. An old name is refused with
exit 2 and one line `fwx <old>: now 'fwx <new>'`; `fwx test` is refused with `'forge test fwx'`; `fwx decision`, `fwx state decision`
and `fwx project state` are gone and refused with the line that says where their job went.

### fwx model

`fwx model <role> <size>` prints the model for a role and size from `.claude/fwx.json` of the main checkout, or the seed. Exit 2 on an
unknown role or size, naming the valid ones, or on an unusable configuration.

### fwx path

`fwx path <file>` prints the absolute path of a file of the plugin, relative to its folder, the same on every harness. Exit 1 when the
plugin has no such file, 2 for an absolute path or one that leaves the folder.

### fwx rounds

`fwx rounds <dir>` counts a job's implement-verify rounds against the cap (`rounds`). `--use "<why>"` (or `--use-file F`) spends one,
`--reset "<why>"` (or `--reset-file F`) restarts the count.

### fwx stage

`fwx stage <dir> <stage> [--why TEXT | --why-file PATH]` changes the stage of a phase or a job only where `data/stages.json` allows
it, writing one row of `audit.tsv`. A refusal is exit 1 and a row never written.

### fwx verify

`fwx verify [--json] [--pr N] [--dir PATH]` runs the project's checks on a clean tree at the exact commit and records the evidence row.
Exit 0 green, 1 red, 2 cannot prove the commit. Each check runs within `project.check_timeout_s`.

### fwx discuss

`fwx discuss [--json] [--phase PHASE]` is what the discuss opens with, read-only: the configuration, the phases, the models and what
waits in Linear. `--phase` takes the same forms as `fwx phase find`.

### fwx agent

`fwx agent start <role> --brief FILE [--size S] [--agent A --model M] [--worktree P] [--title T]` starts the role's agent as an Orca
worker, with the agent and model `.claude/fwx.json` names for it, the body of `agents/<role>.md` and the brief as its spec, and prints
`{dispatch, run, terminal}`. Exit 0, 2 for a usage error, an unknown role or an unusable configuration, 1 when Orca refused. `fwx
agent wait <dispatch> [--timeout S] [--close TERMINAL]` returns once the worker settled and prints `{state, line}`: exit 0 for
`succeeded`, 1 for `failed` or `stopped` or an Orca that stopped answering, 124 past the timeout. The poll pauses `FWX_AGENT_POLL_S`
seconds (default 5).

### fwx session

`fwx session [--json] [--session ID]` says which phase the session is in, binding it when exactly one is open. `fwx session attach`
binds the session to a phase folder, a subproject or the root.

### fwx phase

`fwx phase list` shows the milestones and phases of a scope with each phase's stage. `fwx phase new <slug>` makes the next phase folder
and binds the session to it. `fwx phase find [vM --phase N[.K]] [--json]` prints the folder of a phase or part by its number, one form,
as in `v1 --phase 8.1` (a milestone may be a version, `v1.102`; `.1` only for a part): with nothing it is the bound phase, else the
only open one, else exit 1 listing the open phases; a bare number or part of a slug is refused with the form to type. `fwx phase
remove <dir>` deletes a phase whose discuss was cancelled and nothing else (it refuses one holding `premortem.md` or `plan.md`).

### fwx heal

`fwx heal new <slug> [--milestone vN] [--subproject S]` makes the next heal folder of the current milestone: `plan.md` and `status.md`,
documents only, no stage. A heal fixes problems (fixes, deletions, refactors, tests, docs and the small features that fix the
problem); anything that would grow the system leaves as a phase or a milestone.

### fwx subphase

`fwx subphase new <phase dir> <slug>` makes the next subphase folder of a phase, one part of it.

### fwx milestone

`fwx milestone new [vN | vN.M]` makes the next whole milestone of a scope, or the one named.

### fwx audit

`fwx audit <dir> [--kind K] [--last N]` prints the rows of a folder's audit log as TSV under its header.

### fwx docs

`fwx docs commit -m MESSAGE` commits the `.md` and `.tsv` files and the `demo/` pages of `.fwx/` in the main checkout, and nothing
else. `fwx docs branch` sets a clone up to keep `.fwx/` on origin's `fwx-docs` branch, once per clone (section 4).

### fwx plan

`fwx plan lint <dir> [--json]` checks the structure of a phase's `plan.md` (and each subphase's), `premortem.md` and `postmortem.md`:
a task lists at most 12 files (warning), 15 (error unless `## Size` says why), 25 (error); exit 1 on an error. `fwx plan brief <dir>
<premortem|plan|postmortem> [--unattended] [--diff BASE..BRANCH] [--head]` prints the brief the step's agent runs; `--head` prints the
`launch` line. `fwx plan status <dir> <step>` is the status line of a step once it ran; `<dir>` alone says where the whole chain stands.

### fwx linear

Needs `LINEAR_API_KEY`. `fwx linear list [--project NAME] --label L | --phase v2/14 [--json]` lists the project's issues (`--waiting`:
the ones waiting for the owner and how many; `--open`: those not completed, canceled or duplicate; `--phase`: the label `phase:v2-14`,
`to-place` meaning the next planning). `fwx linear project ensure NAME` makes the Linear project in the team of `linear.team` when it
does not exist. `fwx linear new --template T [--phase v2/14|to-place]` creates issues from JSON on stdin (an issue's own `phase` wins).
`fwx linear comment ISSUE --kind K` comments, the body on stdin. `fwx linear label ISSUE +L -L ...` adds and removes neutral labels, one
phase label at most (a new one replaces the old; the phase must be a folder of the milestone's `phases/NN-*`, `phase:to-place` always
passes). `fwx linear close ISSUE [--canceled | --duplicate-of KEY]` closes one.

### fwx tags

`fwx tags list [--base REF] [--json]` prints the catalogue in force and where it came from. `fwx tags check [--base REF] [--phase DIR]
[--labels a,b] [--json]` prints the parcel of `base...HEAD`. `fwx tags audit [--base REF]` warns where 10 or more non-test importers or a
committed hook command put a file above its floor (exit 77 with no Python file). `fwx tags sync [--apply]` lists the catalogue's tags
and severities missing as GitHub and Linear labels and, with `--apply`, adds them (never edits or deletes). `fwx tags label --pr N
[--issue KEY]` puts the parcel on the PR and Linear issue as labels, a severity only raised, and disarms an armed PR it raises to
`owner_merges` or above. `fwx tags arm --pr N` arms auto-merge (section 5; exit 1 with the reason, 77 without `gh` or its login).
`fwx tags record (--check FILE | --post --pr N FILE) [--head SHA]` judges a review record, or posts it. With no `--base` and no fwx
configuration these verbs read the catalogue at `origin/HEAD`. A `phase:v2-14` or `phase:to-place` tag is carried in the parcel and
never changes its severity.

### fwx walk

The UI walk. `fwx walk start --dir D --part N --round K [--repo P]` starts the app and a headless browser and arms the run; `fwx walk
stop --run R | --dir D` closes the run's browser sessions, removes its login and profiles and stops the app; `fwx walk browser --run R
SESSION VERB [ARGS...]` is the walkers' one way to the browser (only the agent-browser verbs a walk may use); `fwx walk converge --run
R` turns the verifiers' `verified-*.json` into `fix.json` (for `fwx wave run --fix`) and `contradicted.json`.

### fwx pr

`fwx pr status N` prints one line, read with one GraphQL call (retried on a transient failure, never written): the PR's state, checks
passed of total, `Review gate` and its text, auto-merge on or off, and the head. `fwx pr wait N [--timeout S]` polls every 30 s and
prints that line with its outcome at the first read that decides: exit 0 merged, 1 a failed check or gate, a conflict or closed
unmerged, 3 the owner's move (the gate says owner merges, a `review` label, or all green and not armed), 124 still waiting at the
timeout (default 1500 s, so it ends before Claude Code's 30-minute background limit; run it again), 2 a usage error or no such PR, 77
without `gh` or its login.

### fwx wave

`fwx wave --run R [--part-dir D]` says whether a run's gate passed (`--part-dir D --facts` says what a finished part left). `wave new
--part-dir D --plane session|factory --branch W` only validates and checks the base, printing the part's args. `wave run` runs a
whole part (section 6). `wave close --phase D [--pr N] [--issue KEY] [--orchestrator ID]` is the one review of a phase and its record,
then labels, post and arm; with `--orchestrator` it moves into a `fwx close <phase>` terminal and sends that chat one status,
`[<phase>] close <done|failed|needs-owner>`. `wave cost --phase D [--json]` prints what a phase cost per role for both budgets (the
orchestrator's chat and subagents, the workers, the Gemini seats counted and never priced, the council fallbacks) in at most 8
`cost:` lines, which `wave close` also ends with, saved in the phase's `research/cost.json`; exit 2 with no run of the phase, 77 when no
Claude token could be read. `wave list` shows one line per run (`--json`: also the planned waves, the workers and the last events).
The steps `wave run` makes are commands too, each recorded in the run's files: `wave merge --part-dir D --run R (--branches B... |
--final)` joins the branches and runs the gate; `wave report` judges an executor's report; `wave review` writes a review pass's briefs
and `wave findings` reads it; `wave fix` decides whether a failure may be fixed, spending a round; `wave revert --findings IDS` undoes
the commits of findings; `wave remove --run R` removes what a run's waves left; `wave setup [--force]` runs the project's
`worktree_setup` in the current linked worktree (exit 1: it failed).

### fwx worktree

`fwx worktree phase --phase D [--branch B]` makes the worktree of each repository of a phase, through Orca or git, and prints `{path,
branch, id}` per line. `fwx worktree seat --phase D --step premortem|postmortem` makes the worktree of a second model's critique, under
the phase worktree when one holds the phase branch. `fwx worktree remove --path P` removes a seat once the shared git setup is
unchanged and it is clean; exit 3 on a change, 1 on a stray file.

### fwx base

`fwx base <sha> [--worktree P]` is step 0 of an agent that writes: exit 0 when the worktree starts at the commit, 42 when not, 43 when
the project's `worktree_setup` failed in it.

### fwx scratch

`fwx scratch new <run> <unit>` makes and prints the folder git ignores, in the agent's own worktree, where it writes its report
(`report.json`) and keeps its `TMPDIR` (`tmp/`).

## 8. Setup and recovery recipes

**Enable fwx in a project.** With forge: list `fwx` in the project's `plugins` and run `forge sync --apply NAME`; it writes
`.claude/fwx.json`, the permission rules and the ignore block. By hand: write `.claude/fwx.json` (section 3), set `worktree.baseRef` to
`"head"`, and put `Bash(fwx:*)` and the rules of `permissions.json` in `.claude/settings.local.json`. Check with `fwx discuss --json`
(the configuration and the models it resolves) and `fwx model executor normal`.

**Set the checks.** `project.checks` are what gates a wave and must pass at the exact commit; put what CI cannot run in
`project.checks_quick`. Prove them with `fwx verify` on a clean tree. Add the paths a task may not write without a security review to
`project.protected_paths`.

**A stage is stuck.** Read the last rows with `fwx audit <dir> --kind stage --last 5` and `fwx session --json`. `fwx stage` refuses a
change `data/stages.json` does not list: take the allowed path (for instance `phase-review` → `executing`) instead of retrying. A
discuss cancelled before `premortem.md` exists is removed with `fwx phase remove <dir>`.

**Rounds are used up.** `fwx rounds <dir>` shows the count against `rounds`; an owner decision spends or resets one with `--use-file` or
`--reset-file`. Past the cap the job stops needs-owner: do not reset it to get around the stop.

**A run was cut.** `fwx wave list` shows each run and its last step; `fwx wave run --resume R` polls the workers again by dispatch (a
dispatch Orca no longer knows ends the resumed run needs-owner, naming it). `fwx wave remove --run R` clears what a finished run left.

**An orphaned worktree.** `fwx worktree remove --path P` removes a critique seat; for an executor's, the run's `wave remove` does. A
worktree with a stray file is left (exit 1): read it first.

**A `Review gate` that stays pending.** `fwx pr status N` first. A gate that says `pending` at an older head wants a new review record
(`fwx tags record --check FILE`, then `--post --pr N FILE`); one that says `owner merges` waits for the owner by design; one that
never posted means the workflow did not run, so check the repository's Actions policy for `pull_request_target` on the workflow and
that the caller's pin exists in the provider's repository. Never use the admin bypass.

**`fwx` says NOT RUN or exits 77.** A tool is missing: `gh` and its login, `orca` on the `PATH`, a Linear key, or network. Install or
sign in; the code did not fail.
