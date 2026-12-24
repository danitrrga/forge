---
title: Protect a repository
description: Require pull requests and Apex review checks before code reaches the main branch on GitHub.
---

When coding agents work in parallel, any of them can push unreviewed code to your main branch. `plasma guard` sets three rules on GitHub: changes reach the main branch only through a *pull request*, each pull request gets a `Review gate` check from Apex saying which review it owes, and GitHub allows auto-merge when you or an agent switch it on per pull request while critical ones wait for you.

Your local command guard is separate; see [The guard](/docs/the-guard/).

This setup fits `github.com` repositories where agents write and review pull requests; human GitHub approvals do not count for the gate. Private repositories require a paid GitHub plan.

## Set up the protection

Before you start, make sure:

- `shop` has a `github.com` `origin` remote and is pushed, with `"default_branch_protected": true` in its project file.
- `gh` is signed in as a repository admin (`gh auth login`).
- Apex is installed (`plasma plugin add danitrrga/apex`), listed in `"plugins": ["apex"]`, and synced.
- Any workflow files under `.github/workflows/` are committed on the default branch.

The next command changes repository settings on GitHub, creates a *ruleset*, and opens a pull request, writing nothing locally:

```sh
plasma guard shop --apply
```

```text
example/shop (shop)
  done: turn allow_auto_merge on
  done: create the ruleset [...]
  done: create the Actions policy that allows pull_request_target, issue_comment, workflow_call for .github/workflows/review-gate.yml (a public repository's gate ends in startup_failure without it)
  done: open the guard PR on plasma/pr-guard (.github/workflows/review-gate.yml, .github/tags.json, pin ebfeae98f3)
  stage 2 waits for the first gate status: once the guard's pull request is merged and the gate has posted on a later one, run `plasma guard shop --apply` again
```

From now on nobody can push to the main branch directly, not even you: every change needs a pull request. The ruleset also forbids force-pushing to the main branch and deleting it.

No human approvals are asked, at first or later; `Review gate` is what counts. Merge the guard pull request on GitHub, then open one more pull request with any change so `Review gate` posts its first status.

Run `plasma guard` a second time to require the gate in the GitHub ruleset:

```sh
plasma guard shop --apply
```

```text
example/shop (shop)
  done: update ruleset 'Protect default branch' in place ([...] require Review gate, All checks; `Review gate` only from GitHub Actions)
```

Protection is complete only after this second run. If `All checks` runs on the main branch later, run `plasma guard shop --apply` once more to make it required too. Verify with `plasma doctor shop` (`pr guard` passes).

When `plasma project add ~/code/shop --apply` runs with a GitHub origin, `gh` as admin, and Apex installed, it runs stage 1 at once. With `package.json` or `pyproject.toml`, it also writes `.github/workflows/ci.yml`, `checks.yml`, and `lefthook.yml` (activate it with `mise x lefthook@2.1.17 -- lefthook install`). `lefthook.yml` then stops commits on the main branch and commits that hold a secret, before they leave your computer.

## What the checks on GitHub need

`ci.yml` runs three things on every pull request: your project's own checks, a search for secrets in the commits, and a check of the workflow files. A last check called `All checks` is green only when all three are.

Your project's own checks stand in `checks.yml`. What they run depends on the project, and each kind needs something from you. Without it the first pull request is red:

| Project | What runs | What has to be in the repository |
|---|---|---|
| npm | `npm ci`, then the scripts `lint`, `typecheck`, `build`, and `test`, each if it exists | `package-lock.json` and at least one of the four scripts |
| pnpm | `pnpm install --frozen-lockfile`, then `lint`, `typecheck`, and `build` if they exist, then `test` | `pnpm-lock.yaml`, a `test` script, and the version of pnpm in the field `packageManager` of `package.json` |
| Python | `uv sync --locked`, then `uv run pytest` | `uv.lock` and at least one test |

The files are yours after Plasma wrote them. Change the commands in `checks.yml` when your project works in another way.

### npm or pnpm

Plasma takes npm when the field `packageManager` in `package.json` says so, or when `package-lock.json` is the only lock file. In every other Node.js project it takes pnpm, also when there is no lock file yet. So in an npm project, run `npm install` and commit `package-lock.json` before you register it.

If you have the pnpm files in an npm project, delete `.github/`, `lefthook.yml`, and `pnpm-workspace.yaml`, as long as nothing of your own is in them. Then write the files for npm:

```sh
python3 ~/.plasma/engine/repo-kit/kit.py render --into ~/code/shop --runtime node --package-manager npm
```

```powershell
py -3 "$HOME\.plasma\engine\repo-kit\kit.py" render --into "$HOME\code\shop" --runtime node --package-manager npm
```

## How reviews and merges work

The gate checks changed paths against `.github/tags.json` on the main branch. The highest *severity* sets the requirement for the whole pull request:

| Severity | Examples | Review owed | Who merges |
|---|---|---|---|
| `low` | `README.md`, images | None | GitHub |
| `medium` | Every file no tag names | One reviewer, another model | GitHub |
| `high` | Paths marked `high`, label `sev:high` | Two model families, or Claude Opus and Sonnet if no other family is available | GitHub |
| `critical` | `package.json`, lock files, `.github/**`, `.env` | Same as `high`, plus security review | You |

Agents post a *review record* comment and switch on auto-merge with `apex tags arm --pr 7`.

### Merge a critical pull request

On a critical pull request `Review gate` stays yellow for good. That is meant: GitHub waits for you, and no agent can finish it.

Read the change and the review record. Then open the pull request on GitHub and merge it although `Review gate` is not green. GitHub offers this to you because the ruleset lets admins of the repository pass its rules, and only inside a pull request. Somebody who is no admin cannot merge it.

### Mark your own paths as risky

You have two ways:

- List `"protected_paths"` in your project file, for example `["db/migrations/**"]`, and run `plasma guard shop --apply`. It opens a pull request that you merge. These paths become `critical`, so you merge every pull request that touches one of them.

  A pattern counts only once a file that matches it is in the repository. Before your first migration, `db/migrations/**` is left out without a word. After you add the first such file to git, run `plasma guard shop --apply` again and merge the pull request it opens.
- Edit `.github/tags.json` in a pull request. There you choose the severity yourself, for example `high`, so that two reviewers read the change and GitHub merges it.

If the main branch is one of the `production.branches` in your project file, `plasma guard` also writes `"owner_merges": "medium"` into `.github/tags.json`. You then merge everything from `medium` up yourself. The Apex page [What the gate lets through](https://apex.danitrrga.com/docs/what-the-gate-lets-through/) explains that file.

## Leave a repository unguarded

`plasma project add` sets `default_branch_protected: true` unless you opt out while registering:

```sh
plasma project add ~/code/shop --no-guard --no-guard-reason "a private notebook" --apply
```

`--no-guard` leaves out the repo kit too, adding only `.claude/settings.local.json`. For a registered project, remove `default_branch_protected` from its project file so Plasma stops checking it. On GitHub, remove `Review gate` and `All checks` from `Protect default branch` before deleting the workflow files.

## If something goes wrong

### `Review gate` never appears

Check Actions on GitHub first to see whether Actions is disabled or a private repository's allowance is used up. Run `plasma doctor shop` to check for an Actions policy blocking the gate, then fix it on GitHub.
