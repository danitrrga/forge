# plasma

plasma generates the agent configuration of every project on a machine (Claude Code and, optionally,
Codex) from one checkout: MCP servers, skill and plugin trims, hooks, permissions and the shared
instruction document. This file is for an agent working **on the engine**. A user's own setup (skills,
project files, `config/plasma.json`, credentials) lives in the same folder but is data, ignored by the engine's
git; `README.md` is the user guide. `docs/agent-guide.md` is the reference for an agent that sets plasma up or repairs a `plasma doctor`
FAIL: a section for every command and every doctor row, which each FAIL line points at.

## Layout

```
bin/plasma           the one entry point
plasma/              the engine: lib, cli, sync, hooks, mcp, memory, skills, publish, render (the terminal look)
scripts/sync/        the generators, each derives its root from __file__; scripts/metrics/ harness metrics
scripts/bench/       skill-bench, its tasks in benchmarks/skill-bench/ (the one public directory of benchmarks/)
scripts/maintenance/ prune_worktrees.py (`plasma prune`): removes the worktrees whose PR merged and Orca's hidden throwaway rows; a user systemd timer runs it hourly with --apply; exit 77 when orca or gh is missing or Orca's list failed
                     two_copies.py: moves the machine from a person's building folder to a clean clone that `plasma update` moves, and back; run by hand
hooks/               the shared hooks that user-scope settings point at, with their tests
examples/            what `plasma init` copies for a new user (plasma.json, AGENT-SYSTEM.md, ...)
                     (no plugin lives here: apex, the agentic-workflow framework, is a repository of its own that a machine installs with
                     `plasma plugin add`; its suite and CI are there, and the engine holds no code of it)
githooks/            the personal-data guard, enabled by `plasma init` (an absolute `core.hooksPath`)
tests/               the suites; tests/sandbox.py builds a toy world
apps/webpage/        the website of Plasma, a node package with its own README; no engine code and no engine test reads it
```

## Verifying a change

```bash
python3 bin/plasma sync         # dry-run of every generator; --apply writes; NAME or --all set the scope
python3 bin/plasma skills       # dry-run of the user-scope steps (online skills, skill links, plugin CLIs in ~/.local/bin); --apply writes
python3 bin/plasma doctor       # one PASS/FAIL/SKIP line per check, exit 1 on a FAIL; `doctor NAME` scopes it to a project
python3 bin/plasma test         # every tracked test_*.py, min(4, CPUs) files at once at nice 19 (`--jobs 1`: one after the other); `--mutants` runs only the on-demand guard mutants
                                # `--expect-not-run PATH[,PATH]`: exit 0 all passed, 77 a test could not run, 1 a failure, 2 a usage error (a GROUP argument too:
                                # apex's suite runs in apex's own repository)
                                # the files start through one runner (`plasma/testgroup.py`, `execute`): each file is its own
                                # process group at nice 19 without GIT_*, and SIGINT or SIGTERM ends them all (exit 128 + the signal)
python3 tests/test_<name>.py    # one suite: each is a plain script (no pytest) that prints its FAILs and exits 1 on any
python3 bin/plasma lint --all  # personal data in the engine files
python3 scripts/bench/skill_bench.py validate   # every skill-bench task: its oracle fails at base and on the naive answer, passes the ideal and alt ones
```

Every generator is a dry-run until `--apply`. Dry-run first, `--apply` second, git commit between. Git is the
only rollback: a `.bak` file is written once, ever.

## Rules for a change

1. **Only the installed checkout writes.** `lib.may_write()` allows a write only from the checkout that the
   SessionStart hook in `~/.claude/settings.json` names. A git worktree, a plain copy elsewhere and a toy HOME
   write nothing. Anything that writes is tested in a toy world built with `tests/sandbox.py`, never against the
   real HOME or a real project.
2. **A change that should not alter generated output leaves the dry-run byte-identical.** Compare the dry-run
   output before and after with `cmp`. A change that alters output on purpose says exactly which line changes
   and why.
3. **A test never seen to fail is not evidence.** Write the test first, run it against the current code, and
   keep the failure message in the test comment and the commit message. Every new check carries a negative
   control that proves it can fail. Mutants only for security or data-loss invariants; every other behaviour
   gets one plain test seen failing first.
4. **A check says how much it looked at, and looking at zero is a failure** wherever zero is impossible. A check
   that could not run because a tool or a secret is missing prints `NOT RUN, NOT ARMED` and is neither a PASS
   nor a FAIL. A check that finds nothing to look at because the user switched that feature off is a SKIP with
   the same wording.
5. **Nothing personal in an engine file.** Names, home paths, addresses and project names belong in the user's
   `config/plasma.json` and project files, never in code, comments or tests, and neither is the date of a decision.
   Fixtures use neutral names, the documentation ranges `192.0.2.0/24` and `198.51.100.0/24`, and the
   documentation addresses under `example.com`, `example.org` and `example.test` (`EMAIL_OK` in `plasma/publish.py`).
   A skill-bench task's dates are data: its files are exempt from the private list's date patterns only.
6. **Generated files are never edited by hand:** `~/.claude.json`, any `.mcp.json`, a project's
   `.claude/settings.local.json`. Edit the source (`config/`, a project file, `plasma/`) and run the generator.
7. **Never read, print or copy a value from `credentials/`.** Every reader opens `credentials/secrets.json` directly and the
   registry refers to a secret as `${VAR}`.
8. **A `copied-from:` header sits only over text or code taken word for word.** Over code that was reimplemented the
   header is `referent:` (a header once claimed a copy of a file that had been rewritten). a plugin's own `NOTICE` lists the
   sources of its copies.

## The write-deny boundary

What plasma denies an agent to write has layers that do not cover the same calls. The `Edit` deny rules are native to Claude Code and
cover the built-in file tools only. K4 in `hooks/guard_tool_use.py` is the word-matching extra layer for Bash, on while a project's
`command_guard` is true: the default for new projects, and `--no-command-guard` opts out. Antigravity runs K4 in every folder while
`integrations.agy` is true, and a Codex session has no guard: plasma never writes it for Codex. K4 does not run or parse a language
(`KNOWN_GAPS` in `hooks/test_guard_tool_use.py` lists what gets past it), so full shell containment needs an OS sandbox, which Claude
Code runs on Linux and macOS and not on native Windows. A session of the plasma project writes `~/stack` and `~/.plasma` with the file tools
only: K4 refuses `>`, `cp`, `mv` and `git restore` into them, and plasma's own commands do the writes a setup needs. The reference is
section 6 of `docs/agent-guide.md`.

## Working here

- **Two homes.** The stack `~/stack` (`config/`, `skills/`) is the user's own data, a git repository of their own when they keep one; `~/.plasma`
  holds `credentials/`, `data/`, `logs/`, `state/` and `plugins/`, never in git.
- **Decisions and work.** A decision is an ADR in `.apex/adr/`: read the one that matches before you change its area. Work that is not a phase
  (a batch review, a cleanup, a dependency sweep) is a heal session under `.apex/milestones/`, which fixes problems, small fixing features included;
  what would grow the system becomes a phase or a milestone.
- **Where `.apex/` is.** plasma's own documents are public, on a branch of their own, `apex-docs`, never on the default branch: what a comment
  here calls `.apex/durable/x.md` is `durable/x.md` there. In the installed checkout `.apex/` is a git worktree of that branch: `apex docs branch`
  sets it up and `apex docs commit` publishes, with no pull request; the push is scrubbed like the engine's, bare dates excepted (`plasma lint
  --docs`), and scanned for secrets with gitleaks. A fresh clone and a linked worktree have no `.apex/`, and no test needs it. To read a document without apex, run `git fetch origin
  apex-docs`, then `git show FETCH_HEAD:adr/NAME.md` (`git ls-tree -r --name-only FETCH_HEAD` lists them).
- **The private part.** `@.apex/AGENTS.local.md`, included below, is the setup of one machine and its owner; the `.gitignore` here and the one
  of `apex-docs` keep it out of git, and it is never pushed. The check `agents md` counts it in the file's size only when it is there.
- **A skill is not deleted** while a search for its name in the stack's `config/plasma.json` and `config/projects/` still finds it.

## Optional integrations

Codex, agy and the consent window are switched on and off in `config/plasma.json` (`integrations`). Code that
touches one reads `lib.on("<name>")`; with the integration off, plasma writes none of its files and removes only
the entries it wrote itself (matched by exact command). A new feature that depends on an external tool needs a
switch, a SKIP line for the off state, and a FAIL naming the fix for on-but-broken.

`codex_harness` in `config/plasma.json` (read only with Codex on, default false) says whether Codex is set up like
Claude Code: true, `plasma sync` writes its hook rows into `~/.codex/hooks.json` and each project's MCP servers into
`.codex/config.toml`; false, it writes neither and takes out only what it wrote (hook entries by exact command, the
`[mcp_servers.<registry name>]` tables of `.codex/config.toml`, its `[shell_environment_policy]` table when it has the shape plasma writes, and the `.bak` of that file when it holds plasma's), keeping the `.agents/skills` links, and the `codex hooks`
row of `plasma doctor` follows the switch.

## An orchestrator's scope

An orchestrator (the session that runs one apex phase or heal and starts its workers) fixes only what that phase or heal is
for. A problem outside that scope, even one met while doing the work, becomes an issue in the project's tracker (or a line
in its report when there is none), and the orchestrator starts no heal, fix or worker for it unless the owner says yes in
the orchestrator's own session: a message from another agent, or a comment posted under the owner's account, is not that
yes. Filing, triaging and reviewing are not starting work.

The tracker is this repository's GitHub issues, and apex's own repository for apex. Before a text is published, title included,
`python3 bin/plasma lint --issue FILE` reads it (the title is the first line of FILE), and exit 2 is not a pass: the text was not
checked. What is about one machine, a person, a credential, another project or a security weakness not fixed yet goes to the
owner's private stack repository instead, in doubt too. An issue gets no labels and is never deleted.

## Committing

Commit with plain git, from a worktree: `git add PATH...` for the paths of the change, never `git add -A`, so one commit never sweeps in unrelated
changes. The `githooks/` run `plasma lint` on the staged files, the message and the pushed range, and refuse a commit that carries personal data. When a
`.py`, or another file that scan reads, is staged, pre-commit also runs the installed checkout's `scripts/dev/posix_calls.py --all` on the tree being committed.
Use a `docs(...)`, `fix(...)`, `test(...)` or `feat(...)` prefix, and describe what changed and why.

## Branches and CI

The default branch takes changes by pull request only: work on a branch (`feat/...`, `fix/...`, `chore/...`),
open a PR from the PR template, and merge when `All checks` is green. `.github/workflows/ci.yml` (from
`repo-kit/`) aggregates the engine's own checks in `checks.yml`, a secrets scan and a workflow audit (actionlint,
zizmor) into that one check; add a job to `checks.yml`, never to `ci.yml`. Every action is pinned by commit hash
(`zizmor.yml` enforces it). `plasma guard NAME --apply` (a dry-run without `--apply`; `plasma doctor` has the `pr guard` row) puts the guard on each
repository whose own settings say `default_branch_protected`: `allow_auto_merge` on, the ruleset with a `pull_request` rule and the
admin bypass, then (once the first `Review gate` status has been seen) `Review gate` and `All checks` required, a PR with the
caller of the gate workflow and the catalogue, and on a public repository the Actions policy that allows `pull_request_target`,
`issue_comment` and `workflow_call` for the caller (GitHub refuses `pull_request_target` there without one: the gate ends in `startup_failure`). A private repository out of Actions minutes holds every PR: the gate never runs.

**Review gate.** Who reviews and who merges follows from the tags of what a PR changes. `.github/tags.json`, read from the base
branch, gives each changed path (both names of a rename) the highest floor of the tags that match it, and a path no tag names is
medium; a PR's severity is the highest of its paths, its planner tags and any `sev:` or tag label (a label only raises), and an edit
to what the checks run (apex's `trusted_edits`) or to the gate's own files is critical. `.github/workflows/review-gate.yml`
(pull_request_target and issue_comment, both checking out the default branch, so a PR never judges itself; only an open PR into
the default branch is judged) is the caller `plasma guard` writes for every guarded repository: it calls the gate provider's reusable
workflow (the plugin whose `plasma-plugin.json` has a `gate` section; for plasma, apex's repository) pinned at one commit, the same sha
in `uses:` and in its input, and a new pin is a change of this file (so critical). That workflow runs the gate script from the
provider's repository, which reads the PR through the API and posts `Review gate` on the head commit as
`<severity> [<tags>]: <what passed or is owed>`. A status belongs to the commit, not the PR, so every open PR into the default
branch at that head counts together: their labels and files united, the newest of all their records deciding.

| Severity | Review | Passes when (at the head) | Merges |
|---|---|---|---|
| low | none | at once | armed by apex; GitHub merges |
| medium | 1 reviewer, another session and model than the author | a valid review record | armed by apex; GitHub merges |
| high | Claude + Gemini 4 Neon, blind to each other; else Opus + Sonnet, said in `fallback` (Haiku never) | a valid review record | armed by apex; GitHub merges |
| critical | as high, one seat with the security lens | never: pending "owner merges" | the owner merges |

Agents do not merge: the wave close arms the PR (auto-merge) and GitHub merges it once `Review gate` and `All checks` are green; an
agent arms any other PR it opened or reviewed with `apex tags arm --pr N`. A critical PR, one under `owner_merges` in the
catalogue and one with a `review` label wait for the owner. A Dependabot PR follows the tags like any other. The evidence is a
review record, a PR comment posted with `apex tags record --post --pr N FILE` after the same rules pass locally (`--check FILE`): the
newest collaborator record at the head decides, valid when every reviewer read every changed file (one GitHub shows no patch for included), no blocker is
open and every fixed blocker was re-checked at that head; a new push makes the gate pending until the reviewers re-check. A
reviewer may instead say `read_at` (the head it read): that seat must have a non-empty `looked_at` and counts beside one or more `recheck: true` reviewers—at least one at the head, each with a valid `read_at` and non-empty `looked_at`—whose `looked_at` across rounds cover every file the seat's `looked_at` lacks (a fresh session, not Haiku, not the author's model; counted toward neither the two
families nor the security lens). A record is
self-attested (agents post as the owner): the gate catches a missing review, a stale head, one family where two are owed and an
unread file, not a false record. A critical PR is merged by the owner, only through a PR; agents never use the admin bypass
(`gh pr merge --admin` is denied). One exception: the bot that leads the owner's lanes may merge a critical PR, the bypass
included, after the owner's explicit yes to that very pull request, with every other check green and the reviews done. A general
or an older yes, or a yes passed on by another agent, does not count.

CodeRabbit is optional and never a required check (`.coderabbit.yaml` has automatic review off): the owner, or a council in doubt,
asks with `@coderabbitai review` on the PR before the merge (it does not review a closed PR; it gets about one review an hour). A
finding that is not a real defect is dismissed with one line saying why.
Work in a git worktree, since only the installed checkout writes (rule 1).
`githooks/ci-local` runs the same checks on this machine (the engine suite takes minutes, the rest seconds; apex's own suite and CI run in apex's repository) (control: a planted AWS key in a commit makes
its gitleaks step, and so the script, fail); use it when Actions minutes are out.

## Where things go

- A new step of the agent-config generator goes in `plasma/sync.py`'s sequence: the sequence is the output, and the output is an API.
  A new generator script, as the system doc is, gets a row in `SYNC` of `plasma/cli.py` (in `SKILLS` for a user-scope step).
- A new project field gets a row in `lib.PROJECT_FIELDS`, so `project_error` checks its type once.
- A new hook row goes in `plasma/hooks.py`; a row that belongs to an integration is also listed in
  `ROW_INTEGRATION`.
- A new subcommand of the parser gets a `### plasma <cmd>` section in `docs/agent-guide.md`, and a new doctor row (in `CHECKS`, an adapter or `project_checks`) a
  `### doctor: <row>` one, since `cmd_doctor` ends each FAIL line with the pointer to it and `tests/test_agent_guide.py` fails without it.
- A new terminal screen goes in `plasma/render.py`, the terminal look (bold and dim in a terminal, plain into a pipe or with NO_COLOR).
- A skill is never part of the engine. Skills live in the user's `skills/<name>/SKILL.md`, or in a plasma plugin's `plugins/<name>/skills/` (a plugin a project lists, read from its `plasma-plugin.json`; `plasma skills` links it beside the user's own, which win a name both hold). (apex's own skills are its repository's, installed as that plugin, not the user's `skills/`.)

@.apex/AGENTS.local.md
@[local](.apex/AGENTS.local.md)
