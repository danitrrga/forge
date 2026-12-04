# forge

forge generates the agent configuration of every project on a machine (Claude Code and, optionally,
Codex) from one checkout: MCP servers, skill and plugin trims, hooks, permissions and the shared
instruction document. This file is for an agent working **on the engine**. A user's own setup (skills,
project files, `config/forge.json`, credentials) lives in the same folder but is data, ignored by the engine's
git; `README.md` is the user guide.

## Layout

```
bin/forge            the one entry point
forge/               the engine: lib, cli, sync, hooks, mcp, memory, skills, publish, ui (the terminal look)
scripts/sync/        the generators, each derives its root from __file__; scripts/metrics/ harness metrics
scripts/bench/       skill-bench, its tasks in benchmarks/skill-bench/ (the one public directory of benchmarks/)
scripts/maintenance/ prune_worktrees.py: removes the worktrees whose PR merged; a user systemd timer runs it hourly with --apply; exit 77 when Orca is closed
hooks/               the shared hooks that user-scope settings point at, with their tests
examples/            what `forge init` copies for a new user (forge.json, AGENT-SYSTEM.md, ...)
plugins/fwx/         the agentic-workflow framework (a Claude Code plugin and the `fwx` CLI), with its own README; its suite is the
                     `fwx` group of the test runner (`python3 bin/forge test fwx`); `forge test` with no group skips it, CI runs the group as the `fwx` job
githooks/            the personal-data guard, enabled with `core.hooksPath githooks`
tests/               the suites; tests/sandbox.py builds a toy world
```

## Verifying a change

```bash
python3 bin/forge sync          # dry-run of every generator; --apply writes; NAME or --all set the scope
python3 bin/forge skills        # dry-run of the user-scope steps (online skills, skill links); --apply writes
python3 bin/forge doctor        # one PASS/FAIL/SKIP line per check, exit 1 on a FAIL; `doctor NAME` scopes it to a project
python3 bin/forge test          # every tracked test_*.py but plugins/fwx's, min(4, CPUs) files at once at nice 19 (`--jobs 1`: one after the other); `--mutants` runs only the on-demand guard mutants
python3 bin/forge test fwx      # plugins/fwx's suite, in parallel (about 4 minutes); `--jobs N`, `--expect-not-run PATH[,PATH]` (paths relative to plugins/fwx);
                                # exit 0 all passed, 77 a test could not run, 1 a failure, 2 an unknown group
                                # both commands start their test files through one runner (`forge/testgroup.py`, `execute`): each file is its own
                                # process group at nice 19 without GIT_*, and SIGINT or SIGTERM ends them all (exit 128 + the signal)
python3 tests/test_<name>.py    # one suite: each is a plain script (no pytest) that prints its FAILs and exits 1 on any
python3 bin/forge lint --all   # personal data in the engine files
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
   `config/forge.json` and project files, never in code, comments or tests, and neither is the date of a decision.
   Fixtures use neutral names, the documentation ranges `192.0.2.0/24` and `198.51.100.0/24`, and the
   documentation addresses under `example.com`, `example.org` and `example.test` (`EMAIL_OK` in `forge/publish.py`).
   A skill-bench task's dates are data: its files are exempt from the private list's date patterns only.
6. **Generated files are never edited by hand:** `~/.claude.json`, any `.mcp.json`, a project's
   `.claude/settings.local.json`. Edit the source (`config/`, a project file, `forge/`) and run the generator.
7. **Never read, print or copy a value from `credentials/`.** `config/secrets.json` links to it and the
   registry refers to a secret as `${VAR}`.
8. **A `copied-from:` header sits only over text or code taken word for word.** Over code that was reimplemented the
   header is `referent:` (a header once claimed a copy of a file that had been rewritten). `plugins/fwx/NOTICE` lists the
   sources of the copies.

## Optional integrations

Codex and Hindsight are switched on and off in `config/forge.json` (`integrations`). Code that
touches one reads `lib.on("<name>")`; with the integration off, forge writes none of its files and removes only
the entries it wrote itself (matched by exact command). A new feature that depends on an external tool needs a
switch, a SKIP line for the off state, and a FAIL naming the fix for on-but-broken.

`codex_harness` in `config/forge.json` (read only with Codex on, default false) says whether Codex is set up like
Claude Code: true, `forge sync` writes its hook rows into `~/.codex/hooks.json` and each project's MCP servers into
`.codex/config.toml`; false, it writes neither and takes out only what it wrote (hook entries by exact command, the
`[mcp_servers.<registry name>]` tables of `.codex/config.toml`, its `[shell_environment_policy]` table when it has the shape forge writes, and the `.bak` of that file when it holds forge's), keeping the `.agents/skills` links, and the `codex hooks`
row of `forge doctor` follows the switch.

## Committing

`forge commit -m MESSAGE (PATH... | --all)` sends each changed path to the history that owns it (the engine's, or the
user's own data history if they keep one) and prints each hash. With no path it refuses unless given `--all`, so one commit never sweeps in unrelated changes. The `githooks/` run `forge lint` on the
staged files, the message and the pushed range, and refuse a commit that carries personal data. Use a
`docs(...)`, `fix(...)`, `test(...)` or `feat(...)` prefix, and describe what changed and why.

## Branches and CI

The default branch takes changes by pull request only: work on a branch (`feat/...`, `fix/...`, `chore/...`),
open a PR from the PR template, and merge when `All checks` is green. `.github/workflows/ci.yml` (from
`repo-kit/`) aggregates the engine's own checks in `checks.yml`, a secrets scan and a workflow audit (actionlint,
zizmor) into that one check; add a job to `checks.yml`, never to `ci.yml`. Every action is pinned by commit hash
(`zizmor.yml` enforces it). `repo-kit/kit.py ruleset --repo danitrrga/forge --coderabbit --apply` puts the same rule on GitHub.
CodeRabbit reviews a PR only when someone asks (`.coderabbit.yaml` has automatic review off): comment `@coderabbitai review` on the PR
(`full review` after a failed one). It gets about one review an hour on the OSS tier, and a rate-limited push gets no review, so
ask only where the standard says to:

- **Security**: a PR that touches the risky paths of `.coderabbit.yaml` or carries the label `security`. Ask BEFORE merge; its
  approval is required: the status `CodeRabbit approval` (`coderabbit-gate.yml`) stays pending until it approves the head commit.
- **Never**: every other PR, architecture and logic included (a contract between parts, fwx core, a PR that closes a part). Its
  review is the part's own fwx reviewer and security reviewer, or a separate reviewer agent outside a phase, and the PR body says
  what they found. CodeRabbit reviews about one PR an hour, one at a time, and that queue was the merge bottleneck.

A PR gets at most one external review, asked only after its separate adversarial review, the fixes and a second pass over them
(CodeRabbit does not review a closed PR, so a request after the merge gets "Pull request is closed"). What it finds is fixed and
checked by the coordinator, with no second review. When several security reviews wait, the oldest goes
first. A finding that is not a real defect is dismissed with one line saying why. A PR too large for CodeRabbit gets a separate
reviewer agent instead of being split. On a Dependabot PR the owner's approval releases the gate. A security PR CodeRabbit never approves (the owner cannot approve
their own PR) is merged by the owner with GitHub's admin bypass, only through a PR; agents never do (`gh pr merge --admin` is denied).
The same holds for a PR whose one review ended as "changes requested": GitHub keeps it blocked after the fixes, even with every
check green.
Work in a git worktree, since only the installed checkout writes (rule 1).
`githooks/ci-local` runs the same checks on this machine (fwx's suite and the engine suite take minutes, the rest seconds) (control: a planted AWS key in a commit makes
its gitleaks step, and so the script, fail); use it when Actions minutes are out.

## Where things go

- A new step of the agent-config generator goes in `forge/sync.py`'s sequence: the sequence is the output, and the output is an API.
  A new generator script, as the system doc is, gets a row in `SYNC` of `forge/cli.py` (in `SKILLS` for a user-scope step).
- A new project field gets a row in `lib.PROJECT_FIELDS`, so `project_error` checks its type once.
- A new hook row goes in `forge/hooks.py`; a row that belongs to an integration is also listed in
  `ROW_INTEGRATION`.
- A new terminal screen or component goes in `forge/ui/`: `tokens.json` is the one source of colours and glyphs, a component
  names a role or a glyph and never holds one, and `tests/test_ui.py` gates contrast, widths, NO_COLOR and the glyph sets
  (`forge/ui/README.md`). `forge/render.py` is the older look and moves onto `forge/ui` screen by screen, each in its own PR.
- A skill is never part of the engine. Skills live in the user's `skills/<name>/SKILL.md`. (The skills under `plugins/fwx/skills/` belong to that plugin, not to the user's `skills/`.)
