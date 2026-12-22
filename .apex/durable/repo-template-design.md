# Repo kit: design (2026-10-07)

the owner decided on 2026-10-07 (`docs/archive/unify-plan.md` (in the data history), decision log, top entry) that the repo template
comes back, built from what project-P found and built. It is a general kit that is easy to change.
new-project copies it once, and it reaches each existing repo as one PR. plasma never rewrites a
project's tracked files on its own. plasma may copy Portal code once for everything, and each copy
records its Portal commit of origin.

> **Updates were removed on 2026-10-12.** The kit is a scaffold that new-project runs once; from the
> first commit the project owns every file it wrote. `kit.py pr`, the stamp `.github/plasma-kit.json`,
> the three-way delta, the hand merges and the `INIT_ONLY` set that only `pr` consulted no longer
> exist, and neither does the PR the kit was to open on Project-A. Why: plasma propagates the agent layer
> (skills, workflows, agents, MCP, harness hooks), and a project's scripts and CI belong to that
> project, which adapts them when it knows what it needs
> (`docs/archive/unify-plan.md` (in the data history), decision log, 2026-10-12, "Qué propaga plasma"). The sections below that
> describe `pr`, the stamp, update PRs or "a later kit update" are the design as it was and no longer
> describe the code; `render`, `init`, `ruleset`, `deps`, the add-ons and the skeletons are unchanged.

Sources read for this design:
- the research `~/project-p-system-research/research/20-que-llevar-a-plasma.md` (section 1 item 3,
  sections 0 and 4) and its evidence files 20a to 20f;
- project-P's own files at `main` = `afb1e5949c18296de3cb4e64fbd52556f77c5e60`, read with
  `git show` (identical to the checked-out `d923f2ce` for every file named here);
- project-P's two rulesets, read from the GitHub API;
- Project-A at `master` = `c9125e5`;
- measurements on this machine, listed under "Measurements" with their commands.

## Where it lives

The kit lives in one directory, `repo-kit/` at plasma's root, next to `benchmarks/`:

```
repo-kit/
  kit.py                      render, init, deps (one script)
  test_kit.py                 picked up by `plasma test`
  files/common/               copied into every repo
  files/node-pnpm/            copied when the runtime is node
  files/python-uv/            copied when the runtime is python
```

Why one top-level directory:
- Two callers use it: the new-project skill and the orchestrator's PR runs. Inside
  `skills/new-project/`, the PR runs would reach into a skill's folder. Inside `scripts/`, the files
  and the script that renders them would be split up.
- It is not a skill. `skills/` is mirrored into `~/.claude/skills`, and the kit has no reason to be
  there.
- Deleting the directory removes the kit whole. Nothing on SessionStart reads it.

## Parameters

Only one value is substituted into the files: the default branch, written in the template as
`__DEFAULT_BRANCH__`. That form is a valid plain YAML scalar. `{{ }}` would collide with GitHub's
`${{ }}`, and a scalar cannot start with `@`.

- **Default branch.** It is read from the target and never typed in.
  - For a new repo, it is the branch after `git init` (this machine's `init.defaultBranch` is `main`).
  - For an existing repo, it is gh's `defaultBranchRef`. Project-A's is `master`.
  - A `--default-branch` value that differs from what was read is refused.
  - The reason is measured: a rule naming `main` in a `master` repo lets the commit through. That is
    Project-A's bug, and it reproduces in the lefthook control below.
  - It appears in exactly two rendered places: lefthook's `only: ref` and ci.yml's `push.branches`.
  - The ruleset uses `~DEFAULT_BRANCH`, so it needs no parameter.
  - The concurrency key uses `github.event_name`, not a branch name. Project-A's
    `refs/heads/main` cancel line goes away with it.
- **Runtime: `node` or `python`.** It picks a variant directory, so no file holds a conditional.
- **Package manager.** It is derived from the runtime: node uses pnpm, python uses uv.
  - Project-A and project-P both use pnpm. That python projects use uv is an assumption.
  - `--package-manager` exists only to be refused with "no variant node-npm in repo-kit/files" until
    someone adds that directory.
  - Adding a stack means adding one variant directory with three files.
- **Deploy target: dropped as a parameter.** No kit file differs by deploy target.
  - Its real effect is a step for the owner. On Vercel, every push to the default branch is a production
    deploy, so with the kit, merging a PR is the deploy.
  - Vercel's own "wait for checks" setting is a dashboard switch, not a file. It is listed under
    what needs the owner.

Two records are kept apart:
- **Portal origin.** It lives only in plasma, in an `ORIGIN` table in `kit.py` (published path ->
  Portal path and commit). A test fails if a file under `files/` has no entry.
- **Kit version in a target.** It lives in one stamp file the kit writes, `.github/plasma-kit.json`:
  `{"kit": "<plasma commit>", "runtime": "node"}`.
  - One stamp means a kit change does not touch a header in every file.
  - The stamp records what is merged, so it lives in the repo and not in the plasma project file, which
    would claim the kit before the PR merges.

Third-party attribution stays inside the rendered files, as project-P wrote it:
- trigger.dev (Apache-2.0) for the lefthook and CI shape;
- Kaneo (MIT) for `zizmor.yml` and the dependabot shape.

## The pieces

All Portal paths are at `afb1e594`. The commit in brackets is the last one that changed that file.

1. **`common/lefthook.yml`**, from Portal `lefthook.yml` [012ab3cc], 38 lines.
   - **Kept:**
     - the job "block direct commits to `__DEFAULT_BRANCH__`" (`:6-9`), with its message;
     - gitleaks on what is staged, `mise x gitleaks@8.30.1 -- gitleaks git --pre-commit --staged
       --redact --verbose --no-banner` (`:10-13`), with the comment on why `--verbose`.
   - **Dropped, because it belongs to project-P:**
     - the fast ratchet (`:14-21`);
     - the harness tests (`:22-30`);
     - pre-push lint and typecheck (`:32-38`).
   - **Added:** a closing comment line, "project jobs below this line are the project's". A later
     kit update patches only the kit's hunks.
   - **Install:** one way for every stack, `mise x lefthook@2.1.17 -- lefthook install`, once per
     clone. Worktrees share the hooks.
     - Project-P installs it through the npm package's postinstall instead. That works only for
       node, and needs `lefthook` in `onlyBuiltDependencies`.
     - The cost: a fresh clone has no hooks until someone runs the install. The server side (CI
       gitleaks and the ruleset) catches what the missing hook would have caught, but later.

2. **`common/.github/workflows/ci.yml`**, the skeleton of Portal `.github/workflows/ci.yml`
   [a64b8c98], 772 lines, cut to about 90.
   - **Kept:**
     - the header's attribution (`:3-7`);
     - the triggers `pull_request` with its types, and `push` to the default branch (`:47-51`);
     - concurrency that cancels on a PR and queues on the default branch, with its reason (`:53-58`);
     - `permissions: contents: read`;
     - `persist-credentials: false` on every checkout;
     - every action pinned by hash, with its version as a comment;
     - harden-runner in audit mode.
   - **Kept, the `gitleaks` job (`:531-564`):** the new commits of the PR or the push, by the
     digest-pinned gitleaks image, with the range passed through `env`.
   - **Kept, the `workflow-security` job (`:587-612`):** actionlint, then zizmor 1.30.1 with
     `advanced-security: false` and `if: ${{ !cancelled() }}`, so one red run shows both tools'
     findings.
   - **Kept, the `all-checks` job (`:737-772`):** named exactly `All checks`, `if: always()`,
     red on `failure` and on `cancelled`. Its visual-regression branch is dropped.
   - **Changed:**
     - **`changes` and its third-party paths-filter are gone (`:64-117`).**
       - workflow-security now runs on every PR, because it is cheap.
       - The full-history scan (`gitleaks-history`, `:566-585`) becomes a second step of the
         `gitleaks` job. It runs only when `git diff --name-only` over the range touches the
         baseline or a gitleaks config.
       - Project-P split that scan out because it passed ten minutes (run 36595100470). Project-A's
         whole history scans in 1.2 s locally. The condition keeps project-P's case cheap
         without a fourth job.
     - **The baseline is passed only when `.github/gitleaks-baseline.json` exists.** A new repo has
       none.
     - **`vars.CI_RUNNER` routing is dropped.** It is project-P's own runner.
     - **The project's own jobs are not in this file.** The job `project` calls
       `./.github/workflows/checks.yml` as a reusable workflow, with `permissions: contents: read`
       and no secrets.
       - `all-checks` has `needs: [project, gitleaks, workflow-security]`.
       - Every job a project adds to `checks.yml` is therefore inside the aggregate, and nobody has
         to remember to add it to `needs`. A job left out of `needs` would never gate anything.
       - It also keeps `ci.yml` wholly the kit's, so a later update to it applies cleanly.

3. **`node-pnpm/.github/workflows/checks.yml`** and **`python-uv/.github/workflows/checks.yml`**.
   They are new, not from project-P. They are a starter that the project owns from the first
   commit, and the kit never updates them. `kit.py` names them, with `ticket.yml`, in an
   `INIT_ONLY` set: `init` writes them, and `pr` never writes or diffs them.
   - **The node version:** `on: workflow_call`, then:
     - checkout;
     - pnpm/action-setup and setup-node, pinned;
     - `pnpm install --frozen-lockfile`;
     - `pnpm run --if-present lint`, `typecheck` and `build`, and `pnpm run test` without
       `--if-present`, so a repo with no test script is red, not falsely green.
   - **The python version:** setup-uv pinned, then `uv sync --locked` and `uv run pytest`.
     - pytest exits 5 when it collects no tests, so an empty project is red, not falsely green.
   - **Rules for every callee:**
     - no triggers of its own other than `workflow_call` and `workflow_dispatch`, or its jobs run
       twice;
     - no top-level `concurrency`, because the caller owns it.

4. **`common/.github/zizmor.yml`**, verbatim from Portal `.github/zizmor.yml` [82c4f978], 12 lines.
   - It keeps hash-pin for every action and the 3-day cooldown. The Kaneo attribution comes with it.
   - **Measured:** under this config, a `dependabot.yml` with no cooldown at all passes. The default
     config flags it, and a 1-day cooldown is flagged under both. The research's "zizmor enforces
     the wait" (20a, 6.6) is half true.
   - So the kit's own test asserts the cooldown (Tests, item 1). A later hand edit that deletes the
     cooldown in a target repo is not caught in CI. That is a known gap, written down rather than
     closed with another check.

5. **`node-pnpm/.github/dependabot.yml`** and **`python-uv/.github/dependabot.yml`**, the shape of
   Portal `.github/dependabot.yml` [caaa062c], 209 lines, without its holds.
   - **Two entries:** the package ecosystem (`npm` for pnpm, `uv` for uv) and `github-actions`.
   - **Settings on both:** weekly, `cooldown: default-days: 3`, one group for minor and patch.
     Majors stay out of the group, so each arrives as its own PR.
   - The npm entry also gets `versioning-strategy: increase`, with project-P's reason.
   - **Dropped:** the `ignore` holds (react, zod, lucide and the rest), the `exclude` list and the
     docker entry for project-P's runner.

6. **`node-pnpm/pnpm-workspace.yaml`**, two keys from Portal `pnpm-workspace.yaml` [a64b8c98]:
   `minimumReleaseAge: 4320` and `blockExoticSubdeps: true`.
   - pnpm 10 reads its settings from this file even in a repo that is not a workspace.
   - **Dropped:** project-P's package list, build allowlist, excludes, peer settings and catalog.
   - **The python counterpart is `python-uv/uv.toml`,** `exclude-newer = "3 days"`. Measured:
     uv 0.11.23 accepts "a friendly duration (e.g. `30 days`)".
     - A `uv.toml` takes precedence over `[tool.uv]` in `pyproject.toml`. That is acceptable in a
       new repo, and it is a hand merge in an existing one.

7. **`common/.github/PULL_REQUEST_TEMPLATE.md`**, from Portal `.github/PULL_REQUEST_TEMPLATE.md`
   [83c2d0e5], 43 lines.
   - **Kept:**
     - Summary in prose;
     - Test plan "with the output, the lines that show the counts";
     - "If the check is new, say how you proved it can fail: what you planted, the exact message,
       and that the plant is gone";
     - "What was not checked".
   - **Dropped:** Project-P by name, `project-p-verify`, the agent-reviewers section, the ADR line
     and the conventional-commit checklist.
   - **Changed:** the mixed Spanish and English line becomes one English sentence.

8. **`common/.github/ISSUE_TEMPLATE/ticket.yml`**, from Portal `.github/ISSUE_TEMPLATE/ticket.yml`
   [56d0029e], 47 lines.
   - **Kept:** "What we want" and "How we know it is done", both required.
   - **Dropped:**
     - the risk-level dropdown and its text, because the risk-level flow stays in project-P;
     - the paths field, which only project-P's dispatcher reads;
     - `config.yml`'s `blank_issues_enabled: false`. A small repo may want blank issues, as Project-A
       says it does.

9. **`rulesets/protect-default-branch.json`**, plasma-only, never rendered into a repo. It is Portal
   ruleset "Protect main" (id 24322011, GitHub API, read 2026-10-07):
   - `~DEFAULT_BRANCH`, enforcement active, no bypass actors;
   - the rules `deletion` and `non_fast_forward`;
   - `pull_request` with 0 approvals.
   - **What changes from project-P:** a `required_status_checks` rule,
     `{"context": "All checks", "integration_id": 15368}`, with
     `strict_required_status_checks_policy: false`.
     - Project-P's rulesets require no check at all, so a red PR can merge there.
     - 15368 is GitHub Actions, read from `gh api /apps/github-actions`.
     - Turning strict off avoids a forced rebase after every merge.
     - With no bypass actors, the required check binds the owner's admin token too.
   - **Fails closed:** a workflow that does not parse produces no "All checks" check, and the PR
     cannot merge.
   - **Left out:** project-P's second ruleset, "Only the owner updates main" (24380211, rule `update`,
     admin bypass). Agents in Project-A act with the owner's own admin token, so that bypass covers them,
     and the ruleset would stop nothing they do. Question 4.

The total is five common files, three per variant, one ruleset, the script and its test.

## new-project: what the skill gains

the owner's standing rule (2026-10-07): everything plasma builds for projects and propagates is
recorded in `skills/new-project/SKILL.md`. The skill gains one step after step 4. Literal text:

> ### 4b. Repo kit (CI, git hooks, Dependabot, PR template)
> For a project that will live on GitHub, copy plasma's repo kit once, before the first commit:
>
> ```bash
> python3 ~/dev/Projects/plasma/repo-kit/kit.py init --into <path> --runtime <node|python>
> ```
>
> `init` does four things, in order:
> 1. it renders the kit into `<path>`;
> 2. when `<path>` has no `pyproject.toml` (python) or `package.json` (node), it adds a minimal project
>    from `repo-kit/skeleton/`, with one smoke test, so the first CI run has something to test (either way the
>    runtime's ignore lines, `node_modules/` or `.venv/`, are merged into the repo's own `.gitignore`);
> 3. it makes the repo's first commit, "chore: initial commit with plasma repo kit <plasma sha>";
> 4. it runs `mise x lefthook@2.1.17 -- lefthook install`.
>
> The order is the point: the kit's hook refuses commits to the default branch, so the first commit
> has to land before the hook exists.
>
> Stacks map as follows. `next`, `node` and `tauri` use `node`; `python` uses `python`. `rust` and
> `generic` have no kit yet, so tell the owner and skip this step.
>
> Then give the owner his two GitHub steps, which the skill never runs:
> - `gh repo create danitrrga/<name> --private --source <path> --push`;
> - `python3 bin/plasma guard <name> --apply` (run from plasma's installed checkout; it sets auto-merge, the ruleset and the guard PR for a repository whose plasma settings say `default_branch_protected: true`).

- **The skeleton, and why not "NOT RUN".** A live test on a private repo (2026-10-12) found that
  `init --runtime python` made a first commit with no `pyproject.toml`, so the first CI run on the
  default branch failed in "Project / Tests" at `uv sync --locked`. Non-negotiable 7 asks that a job
  which cannot run never pass. The other fix, a Tests job that detects the missing project file and
  says NOT RUN, ends as a green check (a job that skips its own steps succeeds) and "All checks"
  counts it as a pass; a warning annotation does not change that. So `init` writes the project:
  `skeleton/python-uv/` is a `pyproject.toml` (pytest in the dev group), a `uv.lock` (generated
  with `uv lock`, 83 lines, six packages besides the project) and `tests/test_smoke.py`;
  `skeleton/node-pnpm/` is a `package.json` (a `test` script, `packageManager` pnpm 10.32.1),
  `scripts/run-tests.mjs` and `test/smoke.test.js`, with no lockfile because a project with no dependency needs none for
  `pnpm install --frozen-lockfile` (measured). The skeleton lives outside `files/`, so `render` and
  `pr` never see it and a first PR into an existing repo never lists `pyproject.toml` as a hand
  merge; `init` skips it when the repo already holds its own `pyproject.toml` or `package.json`.
  Each variant also ships a `.gitignore` (`node_modules/`; `.venv/`, `__pycache__/`,
  `.pytest_cache/`), without which init's own `git add -A` would commit a `uv sync`'s or a
  `pnpm install`'s output. It is merged, not skipped or overwritten, and written even where the
  skeleton is skipped: the repo's text stays, only the lines it lacks (with or without the slash)
  are appended, and one that covers them all is left byte for byte (`test_gitignore`).
  `test_skeleton.py` runs checks.yml's commands in the first commit's tree (NOT RUN, exit 77, with no
  uv, pypi.org or pnpm) with controls for each missing piece. The lock names the project `project`:
  a renamed project runs `uv lock` first, as the `pyproject.toml` header says.
  `node --test` exits 0 when it finds no test file (measured, node 26.8.1), where pytest exits 5, so
  the node `test` script is `scripts/run-tests.mjs`: it runs `node --test` with the TAP reporter and
  exits 1 with "no tests ran" when `# tests` is 0. `test_skeleton.py` controls it with `test/`
  deleted and with `test/` empty. A project that moves to vitest or jest replaces the script.
- **One runtime per repo.** A repo with two runtimes (a Python backend beside a Node frontend, say) is
  not supported: the stamp holds one `runtime`, `variant()` picks one directory, and `checks.yml`
  is one job for one toolchain. Such a repo takes the runtime of the one whose CI it needs the kit
  to own and adds the other's job to its own `checks.yml` by hand, which is the project's from the
  first commit. A second runtime in the stamp is not planned; it is named here so it is a decision
  and not a gap.
- **register_project.py does not change.** Making the first commit is new behaviour for the flow,
  and it lives in `kit.py init`, where the order is code rather than a sentence.
- **How the skill stays in step with the kit.** The skill names one command and its flags, never a
  file. A kit change (a new file, a changed job, a new variant) therefore reaches the next new
  project with no edit to the skill.
- **The one thing that can drift is the flags.** `test_kit.py` parses the `kit.py init` line out of
  SKILL.md and compares its flags and runtime values with `kit.py`'s argparse.
  - Its negative control removes `--runtime` from a copy of the text, and the test has to fail
    naming the flag.
  - The same test checks that every runtime in argparse has a directory under `files/`.

## A PR to an existing repo, and later kit changes

Chosen: a plasma script that writes a branch in a temporary clone, run by the orchestrator. The
alternative, a patch the owner applies, needs the same rendering code and adds the owner's git work on
top of it.

`kit.py pr (--project <name> | --repo <path>) [--push]`:
- **Target.** `--project` names a plasma project file. `--repo` is a local checkout of a repo that has
  no project (found by a live test on a private repo, 2026-10-12: `--project` alone said "no
  project plasma-kit-toy in config/projects"); everything after the target is the same. The two are
  mutually exclusive and one is required.
- **Refusals.**
  - It calls `lib.require_write()`, so a worktree copy of plasma cannot open PRs.
  - It refuses a project with `frozen: true` or `writes_tracked_files: false`. That covers the
    Portal, which owns its own files. `--repo` is matched by real path against every project's
    `project_path`, and so are its top level and the main checkout its `.git` belongs to, so naming
    project-P's directory, a symlink to it, a linked worktree of it or a subdirectory is refused the
    same way. A directory that is no git checkout is refused too.
- **Clone and branch.** It clones the project into a temp directory and points `origin` at the
  GitHub remote. It branches `plasma/repo-kit-<short sha>` off the default branch read from gh.
  The project's own checkout and worktrees are never touched.
- **No stamp (first PR).**
  - It renders the kit without the `INIT_ONLY` files (the `checks.yml` starter and `ticket.yml`)
    and writes each file the repo does not have.
  - It lists each file the repo already has as "hand merge". For Project-A those are four: `ci.yml`,
    `dependabot.yml`, `pnpm-workspace.yaml` and `PULL_REQUEST_TEMPLATE.md`.
  - It writes the stamp.
- **With a stamp (later kit change).**
  - It renders the kit at the stamped commit and at plasma `HEAD`, each from `git archive` of
    `repo-kit/`, both without the `INIT_ONLY` files.
  - It applies `git diff --no-index old new` with `git apply -3`.
  - Hunks the project changed come back as conflicts, listed by path. The stamp moves to `HEAD`.
- **Commit.** It commits on the branch. With `--push` it pushes the branch and opens a draft PR
  with `gh pr create --draft`. The body follows the kit's PR template, including "What was not
  checked".
- **Hand merges.** An executor agent resolves them in the same temp clone before `--push`. Its gate
  is under Tests, item 6.

How a kit change reaches the repos that already have it: the change merges in plasma, then the
orchestrator runs `kit.py pr --project X --push` for each project whose default branch holds a
stamp. Each repo gets one PR and the owner merges it. Nothing runs on SessionStart. A `plasma doctor`
line "kit stamp behind plasma" is possible later, but it is not built until a stale stamp is seen.

## Add-ons, and design-tokens

An add-on is an optional set of files a project opts into with `--with NAME` on `init`, `render` and
`pr`. It is a directory `addons/NAME/` of the design plugin (`plugins/design/addons/`), named in `ADDONS` in `repo-kit/kit.py`, and each
file is published at its own relative path. The stamp's `addons` key lists what a repo took, so a
later `pr` renders the same add-ons at the stamped commit and applies the delta, as it does for the
kit. `kit.py` holds the rest of the contract, each part beside its reason:
- `ADDON_ORIGIN` and `ADDON_AUTHORED`: where each file came from, checked by `test_addons` in
  `repo-kit/test_kit.py` the way `ORIGIN` checks `files/`.
- `ADDON_STARTERS`: files the project owns from the commit that adds the add-on. The first PR that
  carries the add-on writes them, no later one does.
- `ADDON_PLASMA_ONLY`: directories under the add-on that stay in plasma and are never published (the
  test's package lockfile, below, and `ci/`).
- `ADDON_CI_JOBS` and `addons/NAME/ci/JOB.yml`: a CI job the add-on adds. `add_ci_jobs` splices it
  into ci.yml before `all-checks` and adds it to that job's `needs`, in `render`, `init` and `pr`
  alike, so the add-on's check is inside the one required "All checks". Without the add-on ci.yml
  is the kit's text byte for byte. A live test on a private repo (2026-10-12) found the design lint
  wrote `tools/design-lint/` and ran nowhere in CI. A plasma commit whose add-on has no `ci/` adds
  no job, so a repo stamped before the job existed gets it from the 3-way delta of its next `pr`.

Adding an add-on to a repo that is already stamped is `kit.py pr --with NAME`: the add-on's files
are written the way a first PR writes them (ci.yml's new job comes in with the 3-way delta, so the
project's own edits to ci.yml are kept), a file the repo has that differs is a hand merge, and
the stamp names the add-on from then on. `render` is for a fresh repo and refuses a stamped one,
since its stamp would name an add-on that the stamped kit commit may not contain. An add-on names the
runtimes it works with (`ADDON_RUNTIMES`): design-tokens is `node` only, because its `design-lint` job
runs `pnpm install --frozen-lockfile` and ESLint over the project's own `package.json` and eslint
config. `--with design-tokens --runtime python` is refused by `render`, `init` and `pr` (a stamp that
already names it too) with "nothing written", rather than rendered as a job that could never go
green; the smaller of the two fixes, since a job that installs its own copy of the lint's packages
would still need the project's eslint config and sources to lint.

**design-tokens** (`plugins/design/addons/design-tokens/`, the design plugin's) is the design-token lint: ESLint rules that
make a colour written by value, a stock-palette colour, an arbitrary Tailwind value and a class no
token generates into findings, judged against the project's own token CSS. Its design, the
measurements behind it and what it leaves out are in
`~/project-p-system-research/research/21-para-plasma/09-guarda-de-tokens.md`. The
header of `tools/design-lint/config.mjs`, the project's from its first commit, says what to set and
which rule is an error or a warning.
- **Its CI job**, `design-lint` ("Design lint"), runs `node --test tools/design-lint/` and
  `pnpm exec eslint .` after `pnpm install --frozen-lockfile`, with the same pinned actions as the
  kit's other jobs. ESLint over the sources is what fails on a phantom class: the node test lints
  only a probe string. Until the project wires `designTokens` into its eslint config the job is
  red, never green. The add-on is for a node repo; a python repo has no pnpm project to install.
- **Its test** is `repo-kit/test_design_tokens.py`: the add-on rendered into a toy repo, run against
  a real ESLint, with a control for each way the lint could silently stop working. Its docstring
  lists them.
- **Its packages** are plasma's own, not a project's: `kit.py deps` installs them with pnpm
  `--frozen-lockfile` from `addons/design-tokens/lint-deps/` into `~/.cache/plasma/design-lint`
  (`$PLASMA_DESIGN_LINT_CACHE` moves it). When pnpm or the registry is missing the test is **NOT
  RUN**: it exits 77, which `plasma test` (`NOT_RUN` in `plasma/cli.py`) shows as a WARN, never a
  pass. A registry that answers while the install fails is a FAIL.
- **The ratchet** (what the code already gets wrong is recorded once with `eslint --suppress-all`
  and committed as `eslint-suppressions.json`) cannot run inside `pr`, because wiring the add-on
  into the project's `eslint.config` is a hand merge. The command is in the `render` and `init`
  note and in the `config.mjs` header, and the test proves it on the real ESLint.

**backlog** (`repo-kit/addons/backlog/`) is the GitHub issues and GSD backlog script,
`scripts/backlog/backlog.mjs` and its test (design: `docs/gh-backlog-sync-design.md`). It is node with no
dependency and has no CI job and no `ADDON_RUNTIMES` entry, so `--with backlog` works on `init` and
`render` for a node and a python repo; wiring (a `backlog` script in `package.json`, the test listed
among the project's script tests) is a printed note, as for design-tokens. `render` writes the whole kit
and so refuses a repo that already has a `ci.yml`; `kit.py addon --into DIR --with NAME` is the way in
there. It writes only the add-on's files through the same `write_tree` (a path the repo already has is
refused, naming it, and nothing is written), commits nothing, prints the add-on's note, and refuses an
add-on that has a CI job (design-tokens needs the kit's `ci.yml`: use `render` or `init`). Its test is
`repo-kit/test_backlog.py`: the add-on rendered into a toy repo through `addon`, its own `node --test`
run there against a fake `gh`, then the script's numbering, slugs and `ROADMAP.md` checked against the
real `gsd-tools` (NOT RUN, exit 77, without node or GSD's engine).

## Project-A, the first target

### What its PR contains

1. **`.github/workflows/ci.yml` is renamed to `checks.yml` with `git mv`**, so its history follows.
   - The triggers become `workflow_call` and `workflow_dispatch`. `push: [main]`, `pull_request` and
     the top-level `concurrency` are dropped. A callee keeping the caller's group
     `ci-${{ github.workflow }}-...` would share its concurrency group.
   - The 27 unpinned action refs are pinned by hash.
   - `persist-credentials: false` is added to the 7 checkouts without it.
   - The nine jobs themselves do not change.
2. **The kit's `ci.yml` is added**, pushing on `master`.
3. **Every finding of the kit's own zizmor run is fixed or justified.** Otherwise "All checks" is
   red on the PR that adds it.
   - `build-images.yml`:
     - 6 refs pinned;
     - `on.workflow_call.secrets` declares `GH_PACKAGE_TOKEN` and `SENTRY_AUTH_TOKEN`. Today it
       declares only `inputs`, and the named secrets below need the declaration;
     - the template injection at `run: node scripts/release/apply-version.mjs "${{ inputs.version }}"`
       moves to `env: VERSION`.
   - `nightly.yml`:
     - 2 refs pinned;
     - `secrets: inherit` becomes the two named secrets (`GH_PACKAGE_TOKEN`, `SENTRY_AUTH_TOKEN`).
   - `docker.yml`: the same named secrets.
   - `self-repository` (×2, `docker.yml` and `nightly.yml`): fixed as zizmor's audit page says, or
     ignored inline with the reason. That page has not been read yet.
   - `auto-assign.yml`: `pull_request_target` stays, with an inline
     `# zizmor: ignore[dangerous-triggers]` and its reason: no checkout, it only assigns.
   - **Pin rule:** pins are resolved from tags to commit SHAs, dereferencing annotated tags. Offline
     zizmor never checks that a pin matches its comment. CI's online audits (impostor commits,
     stale pins) judge that on the PR.
4. **`.github/zizmor.yml`** from the kit.
5. **`.github/dependabot.yml`:** `cooldown: default-days: 3` on both entries. Project-A's groups already
   keep majors apart.
6. **`pnpm-workspace.yaml`:** `minimumReleaseAge: 4320` and `blockExoticSubdeps: true`.
   - They go in only if `pnpm install --frozen-lockfile` passes with them in a temp clone (Tests,
     item 6). Otherwise they leave the PR, and the reason goes in its "What was not checked".
7. **husky out, lefthook in.**
   - `lefthook.yml` holds the kit's two jobs plus Project-A's `pnpm exec biome ci $(ls -A)`, moved from
     `.husky/pre-commit` with its whole comment on the worktree bug.
   - `.husky/` is deleted. `"prepare": "husky"` and the `husky` devDependency go, and the lockfile
     changes with them.
   - Why husky has to go entirely: `lefthook install` exits 1 while `core.hooksPath` is set (measured
     below), and husky's `prepare` sets it again on every `pnpm install`.
8. **`.github/gitleaks-baseline.json`:** Project-A's history holds 21 findings. It is generated with
   `--redact`, so no value enters the file.
9. **`.github/plasma-kit.json`,** the stamp.
10. **The PR template:** Project-A keeps its own, which already asks how a new check was seen to fail.
    The PR adds one section, "What was not checked". The ticket form is not added: Project-A has its own
    forms and allows blank issues on purpose.
11. **`docs/CONTRIBUTING.md`:**
    - `:55-58` says husky runs biome. It becomes lefthook.
    - `:72-78` becomes "work lands by PR; CI runs on every PR and on master". It said there is no
      git remote, which is false today (`origin` is `github.com/danitrrga/project-a`), and that CI
      triggers on `main`.

### Which existing workflows it touches

All five: `ci.yml` (renamed, triggers changed, pinned), `nightly.yml`, `build-images.yml`,
`docker.yml` and `auto-assign.yml`.

Only `ci.yml`'s behaviour changes. The other four get security fixes with the same behaviour. The
named secrets replace `inherit`, so a secret the reusable workflow needs and nobody named would now
be missing. Today `build-images.yml` reads exactly two secrets.

### What it deliberately does not fix

- **The production migration without a backup.** The Vercel `buildCommand` runs `db:migrate` when
  `VERCEL_ENV=production` (STATE.md:28-41). That fix is Project-A's own, on Drizzle and Neon.
- **The nightly publish.** It stays red after the merge: the `GH_PACKAGE_TOKEN` secret, inferred
  from "Password required". Nobody should read that red as this PR's regression.
- **The two missing workflows.** `auto-assign.yml` and `docker.yml` are absent from the Actions API.
  The cause is unknown, and the PR does not claim to fix it.
- **Smaller items left alone:**
  - Dependabot's npm runs cancelled at about 55 minutes;
  - the CI Node pin (24.19.0) against `engines` (>=24);
  - the ratchet and Stop-hook reconciliation with project-P;
  - executors sharing one test database and port 1337.

### What changes in Project-A's daily work

Once the ruleset is on, `master` moves only through a PR with a green "All checks".
- GSD's local merge to `master` still works on disk, because a merge runs no pre-commit hook. The
  push that follows is refused, so work lands by PR.
- **Merging is a production deploy.** Vercel builds on every push to `master`, and the production
  build migrates Neon. Merging the kit PR itself is one. The owner picks that moment (question 3).

## What runs locally and what needs the owner

**Runs locally (orchestrator or executor):**
- rendering, the fixtures, actionlint, zizmor and gitleaks;
- the lefthook toy;
- the temp clone, its commit and the hand merges;
- `kit.py pr` up to the local commit;
- read-only gh calls (`defaultBranchRef`, the rulesets list, `/apps/github-actions`).

**Needs the owner, or his explicit yes to that one command:**
- `--push`, which opens the draft PR. It pushes to Project-A's GitHub, and that triggers Actions runs
  and Vercel preview builds.
- Applying the ruleset: `python3 bin/plasma guard project-a --apply` (run from plasma's installed checkout; it sets
  auto-merge, the ruleset and the guard PR for a repository whose plasma settings say
  `default_branch_protected: true`). It needs repo admin; gh's token has it.
  - **Order:** the PR's "All checks" is green, then the ruleset goes on, then the merge goes through
    it. GitHub must show "All checks" as required on that PR, which proves the context name
    matches.
- Reviewing the gitleaks baseline before the merge. The 4 `private-key` findings and the one under
  `.planning/` are his to judge; this design never opened them.
- The merge, and with it the production deploy.
- **Once per clone of Project-A:** `mise x lefthook@2.1.17 -- lefthook install --reset-hooks-path`.
  Husky's `core.hooksPath` is in the local git config that the worktrees share.
- **Optional:** Vercel's dashboard setting that waits for GitHub checks before a production deploy.
- **The escape hatch, if CI itself breaks and nothing can merge:** set the ruleset's enforcement to
  `disabled` in the repo settings, fix, then re-enable it.

## Tests

`test_kit.py` runs in `plasma test`.

The tools come through `mise x <tool>@<version>`, pinned to the versions the CI uses: actionlint
1.7.12, zizmor 1.30.1, gitleaks 8.30.1 and lefthook 2.1.17. A missing `mise` makes the test fail
with "mise not found". It never skips, so it can never pass without running.

Every repo the test creates is a temp dir with `GIT_*` cleared first.

1. **Render fixture.** It renders both runtimes into `git init -b main` and `git init -b master`
   repos (four fixtures) and asserts:
   - no `__DEFAULT_BRANCH__` survives;
   - the branch appears in lefthook `only.ref` and in ci.yml `push.branches`, equal to the repo's
     branch;
   - every dependabot entry has `cooldown.default-days: 3`;
   - pnpm's `minimumReleaseAge` is 4320, or uv's `exclude-newer` is "3 days";
   - every file under `files/` has an `ORIGIN` entry or is marked plasma-authored.

   Negative controls:
   - `--default-branch main` into a `master` repo is refused;
   - a planted stray token fails the first assertion, naming the file;
   - a dependabot fixture without cooldown fails the cooldown assertion. This is the one zizmor does
     not catch.
2. **actionlint and zizmor on each rendered fixture**, offline, with the kit's `zizmor.yml`. Each
   must exit 0. actionlint refuses to run outside a git repo (measured), which is why the fixtures
   are `git init`'d.

   Negative controls:
   - a planted `uses: actions/checkout@v4` must give `error[unpinned-uses]`;
   - a planted `${{ github.event.pull_request.title }}` in a `run:` must give
     `error[template-injection]`.
3. **lefthook toy.** The rendered `lefthook.yml` goes into a fixture, followed by `lefthook install`.
   - A commit on the default branch must exit 1 with
     "Direct commits to <branch> are blocked. Commit on a branch and open a PR.".
   - A commit on a feature branch must exit 0.
   - A staged file with a planted token in the shape of a GitHub PAT, random and not a real secret,
     must be refused with "leaks found: 1".

   The control that proves the test can fail was run today: a rule naming `main` in a `master` repo
   let the commit through (exit 0).
4. **Ruleset shape.**
   - The JSON has `~DEFAULT_BRANCH`, no bypass actors, and `required_status_checks` with
     integration 15368.
   - Its context equals the `name:` of the aggregator job in the rendered `ci.yml`.

   Negative control: renaming the job in a fixture fails the test with both names printed.
5. **SKILL.md and argparse agree** (the new-project section above), with its control.
6. **Project-A's PR gate, before `--push`,** run in the temp clone:
   - actionlint and offline zizmor over `.github` exit 0. Today they give 68 findings and exit 14.
   - `pnpm install --frozen-lockfile` passes with the two pnpm settings.
   - `lefthook install --reset-hooks-path` passes, and a commit on `master` is refused.
   - gitleaks over the whole history with the baseline reports no new finding.
   - Then, on GitHub, the PR's own run: "All checks" green, with zizmor online.
7. **Live ruleset controls.** They never run on Project-A's `master`, because a push there is a
   production deploy and a migration. They run on a private throwaway repo carrying the kit and the
   ruleset (question 2):
   - a direct push to the default branch is refused with "GH013: Repository rule violations found";
   - a PR whose "All checks" is red cannot merge;
   - the same PR made green can.

## Measurements behind this design

All of these ran on this machine on 2026-10-07. Project-A's files were copied into the scratchpad with
`git show`, and nothing was written in Project-A or project-P.

- **zizmor 1.30.1 on Project-A's five workflows and dependabot.yml.**
  - Command: `mise x zizmor@1.30.1 -- zizmor --offline --config <Portal zizmor.yml> .github`
  - Result: "68 findings (20 suppressed, 10 unsafe fixes): 0 informational, 9 low, 2 medium, 37
    high", exit 14.
  - By file:
    - `ci.yml`: 27 unpinned-uses and 7 artipacked;
    - `build-images.yml`: 6 unpinned-uses and 1 template-injection;
    - `nightly.yml`: 2 unpinned-uses, 1 secrets-inherit and 1 self-repository;
    - `docker.yml`: 1 secrets-inherit and 1 self-repository;
    - `auto-assign.yml`: 1 dangerous-triggers.
- **actionlint 1.7.12 on the same copies:** 0 findings.
- **The zizmor cooldown probe.** The fixture `dependabot.yml` was run with cooldown 1, with
  cooldown 3, and with no cooldown.
  - Under project-P config (`days: 3`), cooldown 1 gave `warning[dependabot-cooldown]`. Cooldown 3
    and no cooldown both gave "No findings to report".
  - Under the default config, no cooldown gave `warning[dependabot-cooldown]`.
- **Project-A's history under gitleaks 8.30.1.**
  - Command: `gitleaks git --redact --report-format json` over 990 commits, 1.2 s.
  - Result: 21 findings. By rule: generic-api-key 13, private-key 4, curl-auth-header 2,
    slack-webhook-url 2.
  - By folder: 16 under `apps/docs/`, 3 under `tests/`, 2 under
    `.planning/phases/02-the-creator-pipeline`.
  - Only counts were printed, and the report was deleted.
- **The lefthook toy** (`git init -b master`, a rule `only: ref: master`):
  - a commit on master exited 1 with the block message;
  - a commit on a branch exited 0;
  - **control:** the same rule naming `main` let a commit on master through (exit 0).
- **lefthook 2.1.17 with `core.hooksPath=.husky/_` set:** `lefthook install` exited 1 with
  "core.hooksPath is set locally to '.husky/_' ... `lefthook install --reset-hooks-path`".
- **GitHub, read only:**
  - Project-A: private, default branch `master`, `rulesets` `[]`, admin true; Actions lists CI, Nightly
    and Dependabot Updates.
  - Project-P's two rulesets, as described in piece 9.
  - `gh api /apps/github-actions` gives id 15368.

## Prior art

- **copier** (github.com/copier-org/copier, MIT) and **cruft** (github.com/cruft/cruft, MIT) both:
  - render a template with answers;
  - record the answers and the template commit in the target;
  - update by applying the template's own delta as a 3-way merge.
- **Adopted from them:** the stamp with the template commit, and an update that is the diff between
  the old and new renders, applied with `git apply -3`.
- **Why there is code of our own anyway:**
  - Both template with Jinja, and `{{ }}` collides with `${{ }}` in every workflow line. That means
    raw blocks or custom delimiters throughout.
  - Both add a tool to every machine that runs the kit.
  - With one token, `str.replace` does the rendering. The update is the 3-way apply, which git
    already has.
- **Copied code:**
  - Project-P's files come under the owner's permission of 2026-10-07; project-P is "all rights
    reserved".
  - trigger.dev (Apache-2.0) and Kaneo (MIT) keep their attribution lines in the rendered files.

## Not checked

- Whether Dependabot's `uv` ecosystem honours `cooldown`.
- Whether uv writes a relative `exclude-newer` into `uv.lock` stably.
- Whether `blockExoticSubdeps` accepts Project-A's lockfile. That one is gated before the PR.
- Whether zizmor's `self-repository` finding needs a code change or an ignore.
- Whether a reusable workflow's jobs show under the caller's check names the way project-P's
  single file does. "All checks" is unaffected, because it is the caller's job.

## Questions for the owner

1. **Project-A's hooks.** The design replaces husky with lefthook. That costs one
   `lefthook install --reset-hooks-path` per clone, and installs stop being automatic. Or keep husky
   and add the kit's two checks to `.husky/pre-commit`, which makes the kit carry a husky variant.
   Which one?
2. **May plasma create a private throwaway repo** (for example `danitrrga/plasma-kit-toy`) to run the
   ruleset's live controls? Or do you run them once by hand?
3. **When does Project-A's kit PR merge?** Merging deploys to production and migrates Neon. Merge when
   no migration is pending, or wait for Project-A's own backup fix?
4. **Ship only "Protect main" with the required "All checks" check (recommended)?** Or also "Only
   the owner updates main", which stops nothing while agents use your admin token, and would mean
   giving agents a separate identity like project-P's App?
