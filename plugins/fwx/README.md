# fwx

fwx is a Claude Code plugin and command line for running a software project in structured steps: a plan, waves of
agents that carry it out, and the checks that gate each wave. This folder, `plugins/fwx/` of the forge repository, is the
plugin (`fwx@fwx`, with its marketplace defined here) and the `fwx` command it ships. It was a repository of its own and
moved into forge with its history, so forge's pull requests review it; forge's README describes the workflow as a whole.

## Use

```
python3 bin/fwx help    # lists the commands
python3 bin/fwx model executor normal    # the model for a role and size
python3 bin/fwx phase new <slug>    # the next phase folder, the session bound to it; `phase list` shows them, `phase remove <dir>` deletes one whose discuss was cancelled; `session attach <phase dir>` binds the session to one
python3 bin/fwx phase find [vM --phase N[.K]] [--json]    # the folder of a phase or part, one form, as in `v1 --phase 8.1` (a milestone may be a version, `v1.102`; `.1` only for a part): nothing is the bound phase (else the only open one, else exit 1 listing the open phases); a bare number is refused with the form to type, part of a slug too; `fwx discuss --phase` reads the same forms
python3 bin/fwx subphase new <phase dir> <slug>    # the next subphase folder of a phase
python3 bin/fwx milestone new [vN | vN.M]    # the next whole milestone of a scope, or the one named (v1.102)
python3 bin/fwx audit <dir> [--kind stage] [--last N]    # the rows of a folder's audit log, as TSV under its header
python3 bin/fwx docs commit -m "<message>"    # commits the .md and .tsv files and demo/ pages of .fwx/ in the main checkout, nothing else
python3 bin/fwx docs branch    # a team project that keeps its documents on origin's `fwx-docs` branch (`project.docs_branch`): sets this clone up, once
python3 bin/fwx walk start --dir <D> --part N --round K [--repo P]    # the UI walk: starts the app and a headless browser and arms the run; `walk stop --run R | --dir D` ends it, `walk browser --run R SESSION VERB...` is the walkers' one way to the browser, `walk converge --run R` turns the verifiers' rows into fix.json
python3 bin/fwx session    # the session's phase; `fwx --help` lists every command, grouped by object
python3 bin/fwx stage <dir> <stage> [--why T | --why-file F]    # changes a phase's or a job's stage, if data/stages.json allows it
python3 bin/fwx rounds <dir>    # rounds a job has used of its cap; --use "<why>" (or `--use-file F`) spends one, --reset "<why>" (or `--reset-file F`) restarts the count
python3 bin/fwx plan lint <dir>    # the structure of a phase's plan.md (and each subphase's), premortem.md and postmortem.md; a task lists at most 12 files (warning), 15 (error unless `## Size` says why), 25 (error); exit 1 on an error; --json
python3 bin/fwx discuss --json    # what the discuss opens with: the configuration, the phases, the models and what waits in Linear; read-only
python3 bin/fwx linear list --label factory --json    # the project's Linear issues; needs LINEAR_API_KEY
python3 bin/fwx linear list --open --json             # its open issues (state not completed or canceled), labelled or not
python3 bin/fwx linear list --phase v2/14 --json      # the issues filed for a phase (label `phase:v2-14`; `to-place` = place it at the next planning): what that phase's discuss and planning read
python3 bin/fwx linear new --template general --phase v2/14    # files the JSON issues on stdin under that phase; an issue's own `phase` field wins over the flag
python3 bin/fwx linear label TOY-1 +phase:v2-14        # one phase label per issue: a new one replaces the old; the phase must be a folder of .fwx/milestones/<m>/phases/<NN>-* (`phase:to-place` always passes); Linear's Phase group and the child are made on first use
python3 bin/fwx wave run --part-dir <dir> --plane session --branch <phase branch>    # runs a whole part: validates it and checks its base, then every wave and the gate, each agent an Orca worker (the review runs once at close via `wave close`); prints `run <R> <done|failed|needs-owner>: <why>` and exits 0, 1 or 3 (before any worker: 1 a red base that the part did not make (a red base it made itself, a commit of the phase branch with its `Fwx-Task` trailer, gets a fixer first, one mechanical round, then the waves), 77 a base check out of time, 2 a refusal); `--fix F`, `--revert IDS`, `--from gate` and `--resume R` take a correction, a revert, the gate again and a cut run up; `--orchestrator orca_session_id:<uuid>` (the chat that starts the run; session plane only) sends that chat each worker's question and escalation, a stall notice and one status line at the end, and `orca orchestration send --to dispatch:<D>` answers the worker (started outside an Orca terminal, such a run first moves itself into a `fwx run <part>` terminal of its checkout, where its progress, stderr and a red base's JSON stay; the command gets only its last line and exit code); `wave list` shows the runs
python3 bin/fwx wave new --part-dir <dir> --plane session --branch <phase branch>    # only the validation and the base checks of `wave run`, printing the part's args; `wave merge`, `wave fix`, `wave revert`, `wave remove`, `wave report`, `wave review` and `wave findings` are the steps `wave run` makes, each recorded in the run's files, `wave` alone says whether the gate passed; `wave setup [--force]` runs the project's `worktree_setup` in the current worktree (exit 1: it failed)
python3 bin/fwx base <sha>    # an executor's step 0: exit 0 when the worktree starts at that commit, 42 when not, 43 when the project's `worktree_setup` failed in it
python3 bin/fwx scratch new <run> <unit>    # makes the folder git ignores, in its own worktree where an agent writes its report
python3 bin/fwx wave close --phase <phase dir> [--pr N] [--issue KEY] [--orchestrator orca_session_id:<uuid>]    # the one review of a phase and its record, then labels, post and arm; with `--orchestrator` it moves into a `fwx close <phase>` terminal and sends that chat one status, `[<phase>] close <done|failed|needs-owner>`, after its last step (body: its last line), the closing run none of its own
python3 bin/fwx wave cost --phase <phase dir> [--json]    # what a phase cost, both budgets: the orchestrator's chat and its subagents, the workers per role (Claude tokens and API list-price dollars from Claude Code's transcripts), the Gemini seats (counted, never priced), the council fallbacks; at most 8 `cost:` lines, which `wave close` also ends with and saves in the phase's research/cost.json (a reader failure never changes the close's exit code); exit 2 with no run of the phase, 77 when no Claude token could be read
python3 bin/fwx pr status N    # one line for a pull request, read with one GraphQL call (retried on a transient failure, never written): its state, checks passed of total, `Review gate` and its text, auto-merge on or off, and the head; `pr wait N [--timeout S]` polls every 30 s and prints that line with its outcome at the first read that decides: exit 0 merged, 1 a failed check or gate, a conflict or closed unmerged, 3 the owner's move (the gate says owner merges, a `review` label, or all green and not armed), 124 still waiting at the timeout (default 1500 s, so it ends before Claude Code's 30-minute background limit; run it again), 2 a usage error or no such PR, 77 without `gh` or its login
python3 bin/fwx tags check --base <default branch>    # the parcel of base...HEAD from the base's .github/tags.json (fwx's data/tags.default.json when it has none): `<severity> [<tags>]: <why>`; `tags list` the catalogue in force, `tags record --check FILE` or `--post --pr N FILE` a review record judged by fwx.core.record, `tags arm --pr N` turns on GitHub's auto-merge for the PR as the owner, only when it is open, not a draft, based on the default branch, the repository allows auto-merge and the default branch requires `Review gate`, its severity is below the catalogue's `owner_merges` (a severity of `.github/tags.json`, `critical` when absent) with no `review` label, and a `Review gate` already on its head names that severity (exit 1 and the reason otherwise, 77 without `gh` or its login; never `--admin`); `tags label` disarms an armed PR it raises to `owner_merges` or above, and `wave close --pr N` runs label, record and arm in that order; with no `--base` and no fwx config these verbs read the catalogue at `origin/HEAD`; a `phase:v2-14` or `phase:to-place` tag (a PR label or a Linear issue) is carried in the parcel and never changes its severity; `tags audit` a WARN where 10+ non-test importers or a committed hook command put a file above its floor (exit 77 with no Python file)
python3 bin/fwx verify    # runs the checks on a clean tree at HEAD and records the evidence row; exit 0 green, 1 red, 2 cannot prove the commit
```

Free text (a reason) goes in with the `-file` twin of its option, which reads a file or, for `-`, stdin: `--why-file`, `--use-file`, `--reset-file`. Pasted into a double-quoted `--why "..."`, a backtick or `$(...)` in the text is run by the shell; from a file it is not. Give the option or its twin, not both (exit 2); the text is used as it is, less one trailing newline.

Run these from this folder. The suite is not one of them: forge runs it, as the `fwx` group of its test runner, from forge's top
level (`python3 bin/forge test fwx`); the plugin has no test command of its own, and asking for the old one is refused with a line that names that command. The group prints one line per test file
(`PASS`, `FAIL`, or `NOT RUN, NOT ARMED: <reason>`) and a summary, and runs each file with this folder as working directory. It exits 0
when every file passed, 1 when one failed or when there is no test file, and 77 when none failed but one could not run (a missing tool,
key or network); without this folder (a checkout without the plugin) it prints one SKIP line and exits 0. `--expect-not-run PATH[,PATH...]`
declares tests that cannot run where it is called (CI; paths relative to this folder, as the group prints them): each prints
`EXPECTED NOT RUN: PATH: <reason>` and no longer makes the exit 77; an undeclared one still does, a declared one that fails is still 1,
and a run where nothing passed or a declared path is no test file is 1. `--jobs N` runs up to N files at once (default: the CPUs the
process may use, at most 8; `--jobs 1` is one file after another); the lines and the exit code are the same at any N, and a failing
file's output is shown whole. `python3 bin/forge test` with no group runs forge's own tests and leaves this suite out. A command is a file, `lib/fwx/commands/<name>.py` with a `main(argv)`; its first
docstring line is its help, and there is no list to edit.

The discussion sizes its topic once, through the `fwx:wayfinder` skill, which the discuss calls after it made the phase and gathered context (any agent may call it when unsure how big a task is): plain Claude, a heal (`/fwx:heal`), the one phase, one phase with parts (subphases, which the planner cuts), several phases or a milestone, each made through fwx's commands after the owner's yes.

The flow after the discussion is two commands only the owner starts, typed or asked for in his own words ("premortem", "execute"; the model never starts one on its own judgement, and with no phase named each takes the session's): `/fwx:premortem` closes the discussion (his sign-off) and runs the pre-mortem, the plan and the post-mortem one after the other to a hard stop (`skills/premortem/`: it shows the playback, the final check and the objections, opens `plan.md` and ends the turn), and `/fwx:execute` is the one way through it (`skills/execute/`: the phase branch, the parts, the review and the close; `retake <KEY>` takes a job the factory returned). Both follow `playbooks/orchestrating.md`; `playbooks/stage-commands.md` says which command continues each stage. The chain with `--unattended` is for the factory, which is paused.

`/fwx:catch-up` is pstack's `recall` skill under the name the owner chose (`skills/catch-up/SKILL.md`; source and adapted passages in its header and in `NOTICE`): it rebuilds where the work stands from `.fwx/`, git, `gh` and the project's open issues, hands back a short brief, never starts or binds a session, and ends by naming the command to type for a phase, from its stage (`playbooks/stage-commands.md`), without running it. `/fwx:gather-context` investigates the codebase and the whole project around a theme, at the start of a discuss and on demand, with researchers on separate angles, and returns the forks the code cannot settle as questions for the discuss. The owner starts catch-up, typed or in words ("catch me up"), as he does discuss and heal ("discuss", "heal"); the owner starts gather-context, or the model does when it needs the context. Only factory-issue stays typed-only (`disable-model-invocation: true`), with the factory paused.

## Where the documents go

A phase keeps its documents in its own folder, `.fwx/[subprojects/<name>/]milestones/vN/phases/NN-slug/`. A heal session fixes problems (fixes, deletions, refactors, tests, docs, and the small features that fix the problem), opened by the owner with `/fwx:heal` (`skills/heal/`, which runs `fwx heal new <slug>`); anything that would grow the system beyond the problem leaves as a phase, or a milestone if it is big, and is never more work in the heal. Heals 01-05 stay as history. A heal keeps its `plan.md` (what is being done and why, the items or waves) and its `status.md` (the live state, updated as the work moves) in `milestones/vN/heal/NN-slug/` of the current milestone, and any audit or note in that folder's `research/`. `NN` is the next number under `heal/` of the milestone (it numbers independently of `phases/`) and the slug is lower-case words joined by hyphens. Do not put such a plan in `.fwx/research/` or outside `.fwx/`. A heal folder is documents only: it has no `audit.tsv` and no stage, no command lists it as a phase, and `plan lint` is for phase plans. `lib/fwx/layout.py` is the rule; `forge commit` runs it over every `.fwx/` path it commits and refuses a bad one, saying where it belongs.

## Agents

Each agent gets, by path in its brief, only what its job needs; nothing is injected into every agent. A critic or a reviewer gets files, never the author's reasoning. The agent files are `agents/<role>.md`; the fixer and the conflict resolver are modes of the executor, chosen by the brief.

Claude Code loads the files as they are; `python3 "$(fwx path agents/render.py)" agy|codex --out DIR` writes the same roles in agy's form (its tool names, no `color:`) or as Codex's `.codex/agents/*.toml`. The skills and playbooks find the plugin's files with `fwx path <file>` (its absolute path, on any harness) and name a skill by its name: `/fwx:<skill>` is Claude Code's form of it, and Codex and agy ask for the skill in words.

| Role | Launched by | What its brief gives |
| --- | --- | --- |
| `planner` | `/fwx:premortem` | the phase folder: `context.md` (its `## Decisions` and `## Assumptions`) and any critique, via `fwx plan brief` |
| `pre-mortem` | `/fwx:premortem` | `context.md` of the phase, its `## Decisions` and `## Assumptions` included, `project.md`, the milestone, the open phases (`fwx phase list --json`) and the open issues (`fwx linear list --open --json`) |
| `post-mortem` | `/fwx:premortem` | the plan, `context.md`; on a returned job also `git diff` of the branch |
| `executor` | `fwx wave run` | one task of the plan: its files, tests and limits, with `context.md` and `plan.md` |
| `fixer` | `fwx wave run` | the findings to fix (one commit each) or the red check or gate to fix, with the plan's files as its scope |
| `resolver` | `fwx wave run` | the branch to merge in, the quick checks to run and the task trailers, with the same files as the executor |
| `reviewer` | `fwx wave close` | the diff `<base>..<head>` (or a fix diff in a recheck), `context.md`, `plan.md`, the phase goal and success criteria with the measure of each and, for UI, the approved prototypes; never the author's reasoning |
| `security-reviewer` | `fwx wave close` | the same diff and files as the reviewer and the protected paths the diff touches |
| `review-verifier` | `fwx wave close` | the reviewer's findings and the diff; not the reasoning of whoever wrote them |
| `researcher` | the orchestrator, in a discuss | one angle to read, `context.md`, and the file to write under the phase's `research/` |
| `demo` | the orchestrator, in a discuss | one UI decision, `context.md`, the folder to write and the verdict tool and command from `fwx discuss` |
| `ui-walker` | `/fwx:execute`, the UI walk | one axis (`breaker` or `critic`), a session, the run folder, the tramo's screens with their references and a command budget |
| `ui-verifier` | `/fwx:execute`, the UI walk | the mode (`tramos` or `verify`) and its inputs: the plan and the diff, or a tramo's findings files, `demo/` and `context.md` |
| `skill-proposer` | `/fwx:execute` | `context.md`, `plan.md`, the phase branch and the base commit |

## Where the worktrees live

With Orca on the PATH every worktree fwx makes is an Orca worktree under `~/orca/workspaces/<project>/`, so each shows as a row in Orca: the phase's worktree (`fwx worktree phase`), each executor's, the UI walk's app (`<part>-ui-walk-r<K>`) and a second model's critique seat (`fwx worktree seat`, removed with `fwx worktree remove`). The executors, the walk and the seats are children of the phase's worktree when one holds the phase branch. Without Orca the same worktrees are plain git worktrees under `<main checkout>/.claude/worktrees/`. A reviewer reads an Orca worktree and never a clone; `scripts/dev/review_clone.py` remains only as the opt-in fallback for a fully isolated review.

## Orca plugin

`orca/` is an Orca plugin (Orca 1.4.259 or later): a status bar chip (`<project> · <profile> · ▰▰▰▱▱▱▱▱`, the bar being `progress` of `fwx session --json`; hover shows the roadmap, click opens the "Session" panel) for the fwx session of the workspace in view.
Load it with `orca plugin dev load plugins/fwx/orca` (Orca prints a fingerprint and the access it asks for: read the workspaces, run `fwx` in them; approve with `--approve <fingerprint>`), remove it with `orca plugin dev unload plugins/fwx/orca`.
Its tests are `orca plugin test plugins/fwx/orca` and `orca plugin check plugins/fwx/orca`; `fwx` must be on Orca's own PATH,; loaded from a folder its key is `local.fwx-session` (the worker opens its own panel by that key).

## Configuration

The plugin reads one file, `.claude/fwx.json` of the project's main checkout, and only through `lib/fwx/config.py`.
From a worktree or any subfolder it finds the main checkout's file through git's common directory. A setup tool
(forge) generates it: `forge sync --apply NAME` rewrites it from the project's file (`config/projects/<name>.json`) and from the
`framework` section of forge's `config/forge.json`, so a hand edit there is lost on the next sync. Without such a tool, write it by hand to the schema:

```json
{ "schema": 1,
  "project": { "checks": ["npm test"], "default_branch": "main" },
  "models": { "executor": { "small": "haiku", "normal": "sonnet", "big": "sonnet" } },
  "rounds": 3,
  "linear": { "labels": { "needs-owner": "your-label-for-it" } } }
```

A hand-written file needs `project.checks` (the commands that gate a wave: `fwx verify` and `fwx wave new` refuse with none) and
`project.default_branch` (the session's phase branch starts from it and the closing's pull request goes to it; no setup tool reads it from git for you).
Before the first `fwx wave run`, `worktree.baseRef` must be `"head"` in `.claude/settings.local.json` (or another of the project's Claude settings files): without it an
agent's worktree starts from the default branch and not from the phase branch, and `fwx wave new` refuses and says so.

Keys you leave out keep the defaults in `DEFAULTS` (`config.py`), so a file may hold only what you change; a `models`
entry may name one role and one size. `schema` must be 1. `agents` names the agent a role's Orca worker runs (`claude`,
`antigravity` or `codex`; a role with no entry is `claude`), and each model is a name that agent takes: for Claude Code an alias
(`sonnet`, `opus`, `haiku`, `fable`), never a full model id; for agy a model id of `agy models` (`gemini-...`, `claude-...`); for Codex an
OpenAI id (`gpt-...`). A role switched to another agent needs its `models` entry too. The roles and sizes are the `ROLES` and `SIZES` of `config.py`. A bad file is an error that names the
fix. With no file, the defaults apply and one line on stderr says so. The planner defaults to `opus`: a plan with no Opus sets `models.planner` to
another alias (`"planner": { "small": "sonnet", "normal": "sonnet", "big": "sonnet" }`).

`fwx model <role> <size>` prints the model for a role and size and exits 2 on an unknown role or size, naming the valid
ones. `linear.labels` maps a label's neutral name in this repository to the name it has in your Linear workspace; a
name with no entry is used as it is.

`limits` is the most agents at once, a fixed number that nothing measures: `default_cap` is `{"supervised": 3, "unattended": 4}` (the
owner present, nobody present) and `per_project` maps a role to its own number (`executor`). `fwx wave run` (and `wave new`) read the
executor's as `cap` of the part's `args`. A value that is not a positive whole number is an error that names the key, never "no limit". The agents of other sessions
are not counted, and the older keys `on`, `ram_min_free_gb` and `ram_per_agent_mb` are ignored.

`project.check_timeout_s` (default `1200`) is the seconds one check of `project.checks` or `checks_quick` may run before fwx stops it: `fwx verify`, the
gate, `fwx wave new`'s base checks and `fwx wave merge` use it, and a base check stopped by it is `NOT RUN` and names the limit it had. A project whose suite
needs longer sets it (forge's project field of the same name); anything but a positive whole number is an error that names the key.

### The keys

Every key of `DEFAULTS` (`config.py`), with what it changes and its default; a key left out of the file keeps the default.

- `schema`: the file's format; must be `1`.
- `framework` (default `true`): whether the project runs on the framework; `fwx discuss` stops when it is `false`.
- `project`: the project's own facts, one line each below.
- `models`: the model alias for each role and size, seeded by `_seed()` in `config.py` (the planner on `opus`, the runner on `haiku`, the rest `sonnet` with the exceptions that function lists); `fwx model <role> <size>` prints one.
- `limits`: the most agents at once, above.
- `rounds` (default `3`): the cap of rounds a job may use; `fwx rounds <dir>` counts against it.
- `critique_rounds_unattended` (default `2`): the cap of critique rounds of a plan when nobody is present.
- `linear`: `linear.labels` maps neutral label names to the names in your Linear workspace (default none).
- `factory`: `ui_bugs` (`false`) sends mechanical UI fixes to the factory, and `fwx discuss` reads it. Any other key of the table is ignored.
- `integrations`: which optional tools are armed, each `false` by default: `consent` (the consent window) and `notifications`. forge writes them from its own switches and has none for `notifications`, so that one stays `false`.
- `paths` (default `{}`): where a project's own tools are; `paths.verdict` is the verdict tool `fwx discuss` reports to the demo agent.

The `project` table:

- `project.name`, `project.main_checkout`: the project's name and main checkout; forge writes them, and without a file they are the folder's name and path.
- `project.linear_project`: the Linear project the framework files issues in (default none; forge uses the project file's `linear_project`, else the remote's name).
- `project.default_branch`: the branch pull requests go to, which `fwx verify` treats as the default branch (forge reads it from git); `project.factory_branch` (default `"factory"`) is where factory work lands.
- `project.checks` (default `[]`): the commands that gate a wave; `project.checks_quick` (`[]`) are the quick ones `fwx wave` runs in each worktree. At the end of a part the gate is GitHub CI when it can answer: with a GitHub origin, `gh` signed in and a workflow file named `ci.yml` in the repository's .github/workflows folder, fwx pushes the phase branch (`fwx/<milestone>-<phase>`, never forced) to `origin`, opens a draft pull request for it and takes the CI run on it for `project.checks`, so it needs push rights; with no GitHub origin or no such file, `project.checks` run here; with both, they never do: a pull request that conflicts with the default branch gets that branch merged in, and no `gh`, no run or a red base stops the run for the owner. A check CI cannot run goes in `checks_quick`, which always runs here. In a `checks_quick` command `{base}` is replaced, in the command text before it runs, by the commit origin already holds of the phase branch (`refs/remotes/origin/<branch>`, where the gate's push leaves it), else the merge-base with the default branch, else the head before this merge: the range the next push sends, so a leak that a red check left merged and a fixer removed is still scanned. A check can scan only the commits about to be pushed (`gitleaks git --log-opts={base}..HEAD`); the result keeps the text as written, and every brief (the executors', the fixers', the resolvers') and a red check's `why` show the command with the sha filled in, and that `why` says a leak already in the range cannot be removed by a new commit. A red CI run puts the end of each failed job's log (`gh run view --log-failed`, redacted, the last 40 lines, 4000 characters) in the brief of the fixer, wave gate, final gate or CI-red base alike; a `gh` that cannot give it leaves the job names, and the verdict is the same.
- `project.wave_ci` (`false`): CI after every wave, not only at the end of the part (a run of CI costs minutes, so it is opt-in: private repositories pay for them). With it on, a project with CI, and a wave that is not the last, `fwx wave run` pushes the phase branch (never forced) once the wave is merged and its quick checks passed, and starts the next wave's executors at once, from that head, while CI runs. The next wave's merge (the final one included) first waits for that verdict, by the head's sha, so that no push cancels a run in flight. Green: it goes on. Red: a fixer scoped to the files of that wave's tasks, with the log tails, starts beside the next wave's executors inside the cap of workers; its branch merges before the wave's own at that merge; each executor then running gets one follow-up message naming the red jobs and saying a fixer owns them. A job that is still red after a wave fixer ran for it gets no second one: it stays for the final gate, which is unchanged (its round limits apply). A CI that cannot be asked or shows no run is no stop: the run says it has no verdict and the final gate decides.
- `project.protected_paths` (`[]`): globs a task may not write without the security review, added to the defaults (`DEFAULT_PROTECTED_PATHS` in `plan_form.py`).
- `project.production` (`{"branches": [], "commands": []}`): the branches a merge ships to users from and the commands that deploy; a deploy runs only through the consent window.
- `project.verdict_command` (default none): the command the demo agent runs to show a UI change in the app.
- `project.docs_branch` (`false`): a team project keeps its `.fwx/` documents on one shared branch of their own, `fwx-docs`, so the default branch holds only code; needs `project.team` and is refused beside `default_branch_protected`. It can be set in the shared file. See "Keeping the documents on their own branch".
- `project.ui` (`false`): whether the project has a screen; `fwx discuss` reports it.
- `project.app_run` (default none): how the UI walk starts and stops the app, an object of `up`, `run`, `down` and `url` (strings), and optionally `login` (the command that signs a demo session in), `ready` (a text only the logged-in app shows) and `ready_timeout_s` (the seconds to wait for it, a positive number).
- `project.worktree_setup` (`[]`): the shell commands `fwx wave setup` runs in each new worktree, before any check.
- `project.check_timeout_s` (`1200`): above.
- `project.repos` (`{}`): the git repositories nested in the workspace's folder, each its own repository and no submodule: a table of a name to an entry with a `path` (relative to the workspace, a folder inside it) and, for that repository only, any of `checks`, `checks_quick`, `worktree_setup`, `protected_paths` and `default_branch`. An entry's key replaces the workspace's value and a key it leaves out is the default, never the workspace's: a plugin must not run the workspace's checks or setup. Every other `project` key stays the workspace's. A path outside the workspace or that is not a folder is a `ConfigError` naming the key. Run fwx in such a repository, or in a worktree of it, and the workspace is its home: `.claude/fwx.json`, `.fwx/` and everything fwx writes under `<workspace>/.git/fwx` (`config.fwx_dir`) stay at the workspace, while `config.repo_checkout` is the repository itself. A repository with a `.claude/fwx.json` of its own is its own project and is never re-homed.

### Changing a key

The file is generated, so change its source and not the file. To change one, ask an agent: say which key and which value, and it edits the setup tool's source (for forge, `config/projects/<name>.json` for a `project` key, `config/forge.json`'s `framework` section for any other), then runs `forge sync --apply NAME` (plain `forge sync` only shows what would change). Not every key reads from there, and editing the source forge ignores changes nothing: `factory.ui_bugs` is the project file's `factory_ui_bugs`; `project.name` is the project file's `project`; `project.default_branch` is read from git, so it changes with the repository's branch and not with a file; `project.factory_branch` is fixed at `"factory"`; and each `integrations` switch is forge's own switch for that tool in `config/forge.json`, not a key of the `framework` section. Where no setup tool writes the file, it edits `.claude/fwx.json` by hand to the schema above. Either way, for a model it ends by running `fwx model <role> <size>` to show the new value is the one in force; no command reads the other keys back, so for those it re-reads the file.

### A team's shared file

A project may keep a shared file in its checkout (forge: `.claude/forge-project.json`, named by the project's `shared` field) that the whole team gets by `git pull`. It sets the project's shape and its checks only: `framework`, `factory`, `factory_ui_bugs`, `checks`, `checks_quick`, `worktree_setup`, `protected_paths`, `linear_project`, `check_timeout_s`, `default_branch_protected`, `skills_keep`, `team` and `docs_branch`. It never names MCP servers (each member lists those in their own project file), and nothing in it adds a hook, a permission or an environment variable, with one exception: a shared `framework: true` fills `LINEAR_API_KEY` from the member's own secret and brings fwx's permission rules. A shared `skills_keep` adds no design permission: that comes in only from the member's own `skills_keep`.

### Working in a team

A project runs on five team rules when `team: true` is set, in the project file or in the shared file (it is `project.team` in `.claude/fwx.json`):

1. A phase is made with the Linear issue key (`fwx phase new <slug> --issue <KEY>`, as `VIT-42`), which a number already taken refuses.
2. A session binds only to its own phases: another person's phase is offered and attached to no one but its author, unless `--take` hands it over on purpose.
3. The `.fwx/` documents are pushed straight to origin, by design and not by pull request: to the default branch, or to `fwx-docs` when the project keeps them there (below).
4. `fwx phase list` fetches the place where the documents are kept (the default branch, or `fwx-docs`) and brings the others' phases; when it cannot, it says in one line what to run.
5. The phase's author signs off its stop and gates; the review between people is the merge of its pull request by the people the team document names as mergers.

### Keeping the documents on their own branch

A team can keep the `.fwx/` documents off its default branch, on one shared branch of their own, `fwx-docs`: the default branch then holds only code, a code commit on it is never touched by `fwx docs commit`, and no pull request is added for the documents. The team chooses this at the start with one setting, `docs_branch: true`, set in the shared file (or in each member's project file) and written by `forge sync --apply` to `project.docs_branch` of `.claude/fwx.json`. In order:

1. Set `docs_branch` in the shared file (or in each member's project file), then run `forge sync --apply`.
2. Each person runs `fwx docs branch` once in their clone. The first one creates `fwx-docs` on origin (one empty commit); every clone then makes `.fwx/` a worktree of that branch, where it is, and hides it from the main checkout with the line `/.fwx/` in the clone's own `.git/info/exclude`. No tracked file changes.
3. From then on `fwx docs commit` commits and pushes the documents to `fwx-docs`, from a main checkout on any branch, and `fwx phase list` and `fwx phase new` fetch it first.

Documents already in `.fwx/` that origin's `fwx-docs` lacks stay, and `fwx docs commit` publishes them. One whose path `fwx-docs` also holds with other contents is listed and refused: move it out of `.fwx/`, run the command again, then merge your change into the copy that appears there by hand. The command refuses, in one line and changing nothing, when the setting is off, there is no origin, origin keeps `.fwx/` on its default branch or on both branches (see the next section), the checkout still tracks files under `.fwx/` (run `git pull`), the local `fwx-docs` branch has a commit origin lacks, something is at `.fwx-new`, or, on Windows, another process holds a file or folder inside `.fwx/` open. Run again on a set-up clone it says so and changes nothing; a run that stopped half way is finished by the next one. Until a clone follows the setting, `fwx docs commit` and `fwx phase list` stop at one line that names the command to run.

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

### What is not configurable

The fixed core is code and text, changed by a change to this plugin and never by a key: the stage table (`data/stages.json`), the plan's format, the blocks that stay in every plan and report, the default protected paths, and the texts of the agents and skills.

### Platform

fwx runs on Linux, Windows and macOS. On Windows `bin/fwx.cmd` starts it from cmd.exe and PowerShell, a project's checks and
worktree setup run in Git's bash (MSYS_NO_PATHCONV=1), and what a run starts lives in a job object that ends with it. Without
`/proc` (Windows, macOS) cleanup reads a worktree lock's pid without its start time and lists no leftover processes.

## Install

A setup tool such as forge installs and configures the plugin. By hand, with the `claude` command line:

```
claude plugin marketplace add danitrrga/forge
claude plugin install fwx@fwx
```

The plugin's `bin/fwx` is on `PATH` only inside Claude's Bash tool, so the skills' bare `fwx` works there; in a plain terminal run
`python3 <clone>/plugins/fwx/bin/fwx` from a clone of the repository. fwx needs Python 3.11 or newer.
On Windows it also needs Git for Windows (a project's checks and worktree setup run in its Bash), and the bare `fwx` of the skills
needs `python` or `py` on `PATH` (`bin/fwx.cmd` tries `python`, then `py -3`, and exits 1 saying so when neither runs Python 3).
`fwx wave run` also needs the Orca app and its command line (`orca` on `PATH`, at least the version `orca/orca-plugin.json` names under `engines`) because
every agent of a part is an Orca worker, and refuses with a line that says so when it is missing; discuss, plan and the mortems do not need Orca.
A run survives Orca's own faults: while Orca answers `runtime_unavailable` (restarting), a refused or reset connection or a CLI time-out, the calls of the poll loop are asked again with a
growing pause for `FWX_ORCA_RETRY_S` (300 s); past that the run is fenced (`needs-owner`, state `active`, workers kept, exit 3), never `failed`, and `fwx wave run --resume <run>` polls its workers
again by dispatch (a recorded dispatch that Orca no longer knows ends the resumed run `needs-owner`, naming it). An executor whose report is rejected (for its `outside` list) gets the note back as a follow-up to its own dispatch: Orca reopens the worker with its memory, in the same worktree, under a new
dispatch id, which the run records and polls; one repair per task, and when Orca cannot reopen it, or the rewrite is rejected too, the task starts again in a new worktree as before.
Two needs-owner stops are pauses, fenced like an Orca fault (state `active`, workers kept, `--resume` carries on without starting them again): the shared git setup changed while a batch ran (every live worker of the run is stopped first, and one that cannot be stopped ends the run needs-owner instead; the resume takes the git setup as the owner left it as the new baseline and sends each stopped worker a follow-up, else starts it again), and a read-only seat that left changes in its worktree twice (the resume judges its report with exactly the paths shown; a new path stops it again). The other needs-owner stops (open review findings, rounds or the mechanical limit used up, a trusted edit, a red base the part did not make) are ends, and `--resume` refuses them.
The UI walk needs agent-browser 0.43.0 (forge's toolchain row installs it, or any install of that version on `PATH`).

## Contributing

Work happens in forge's repository, and forge's hooks (`git config core.hooksPath githooks` at its root) run its
personal-data guard, `forge lint`, over every commit, message and push, this folder included. Tests are plain scripts, run with `python3 bin/forge test fwx` from forge's top level
(`forge test` with no group leaves them out and says so; CI runs the group as the `fwx` job of forge's `checks.yml`).
