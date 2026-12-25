---
title: Set up a team project
description: Share skills, plugins, and check commands across a team through .claude/plasma-project.json while keeping personal settings local.
---

Normally a project's setup lives only in your *stack* at `~/stack/config/projects/shop.claude.json`. A team project splits it in two: a *team file* at `.claude/plasma-project.json` committed in git, and each member's local *project file* pointing to it with `"shared": ".claude/plasma-project.json"`. Each teammate installs Plasma locally with no server or account in between.

Only Plasma reads `.claude/plasma-project.json`. Teammates without Plasma rely on Claude Code's own repository files, such as `CLAUDE.md` and `.mcp.json`, which Plasma leaves alone. For one person across several computers, share your stack instead; see [Your stack](/docs/your-stack/).

## Set up the repository (first member)

Preview the plan first with `plasma project add ~/code/shop --team`. It writes nothing and lists each GitHub step on a line starting with `would:`. Pass `--no-guard` to leave the repository's GitHub settings untouched; that also omits the GitHub files and `default_branch_protected`.

Register your clone as a team project:

**If Apex is installed on your computer, `gh` is logged in as an admin of the repository, and the clone has a GitHub `origin` remote, `--apply` changes the repository's settings on GitHub for the whole team at once and opens a pull request.**

```sh
plasma project add ~/code/shop --team --apply
```

```text
plasma project add shop: APPLY

== project file ==
  folder       ~/code/shop (adopted as it is)
  project      config/projects/shop.claude.json (shared: .claude/plasma-project.json holds the team's fields)
  shared       .claude/plasma-project.json: team, default_branch_protected (committed by the team)
wrote  ~/code/shop/.claude/plasma-project.json
wrote  config/projects/shop.claude.json
[...]
```

The `wrote` lines confirm both files on disk, along with the untracked `~/code/shop/.claude/settings.local.json`. Omit `--apply` to preview, or add `--plugin apex` or `--no-guard`.

Because `shop` has a `package.json`, this command also creates `.github/` and `lefthook.yml`. Commit what you want to keep, or each member's clone recreates them on registration; see [Protect a repository](/docs/protect-a-repository/).

Edit `~/code/shop/.claude/plasma-project.json` to add the team's settings:

`~/code/shop/.claude/plasma-project.json`

```json
{
  "team": true,
  "default_branch_protected": true,
  "docs_branch": true,
  "plugins": [
    "apex"
  ],
  "skills_keep": [
    "release-notes"
  ],
  "checks": [
    "npm test"
  ]
}
```

Install any listed plugin you do not have yet with `plasma plugin add danitrrga/apex`.

Apply the team file locally and check it:

```sh
plasma sync shop --apply
plasma doctor shop
```

Commit `.claude/plasma-project.json` and any generated files you want to keep, then push.

**`apex docs branch` pushes Apex documents to the `apex-docs` branch on your remote each time they are saved, where everyone can read them in a public repository.**

Your git name and email address are pushed with those documents. In a team, Apex records both in the log of every *phase* (a single piece of work) that you create or take over, so teammates can see who owns the phase. Anyone can read that information in a public repository, so set a different address in this clone first if you do not want to expose yours; see [Use Apex in a team](https://apex.danitrrga.com/docs/use-it-in-a-team/).

After pushing, open an agent session in `~/code/shop` and ask the agent to run `apex docs branch`. It creates `.apex/` as a worktree of `apex-docs` so Apex keeps its documents off your default branch.

If `shop` is already registered, create `.claude/plasma-project.json` with `"team": true` and move the shared fields into it. Then add `"shared": ".claude/plasma-project.json"` to `~/stack/config/projects/shop.claude.json` and run `plasma sync shop --apply`.

## Join the repository (every other member)

Install Plasma first; see [Install Plasma](/docs/install/).

Clone the repository:

```sh
git clone ADDRESS ~/code/shop
```

Register your clone with no extra flags. The GitHub setup is usually already in place from the first member, in which case nothing changes on GitHub. If protection is still missing and you are a repository admin, this command sets it up, so run it without `--apply` first and review the plan.

**If Apex is installed on your computer, `gh` is logged in as an admin of the repository, and the clone has a GitHub `origin` remote, `--apply` changes the repository's settings on GitHub for the whole team at once and opens a pull request.**

```sh
plasma project add ~/code/shop --apply
```

```text
[...]
  project      config/projects/shop.claude.json (shared: .claude/plasma-project.json holds the team's fields)
  shared       .claude/plasma-project.json is kept as it is: [...]
[...]
```

`is kept as it is` confirms Plasma linked `~/stack/config/projects/shop.claude.json` to the team file.

Install any listed plugin (for example `plasma plugin add danitrrga/apex`) and run `plasma sync shop --apply`. Then open an agent session in `~/code/shop` and ask the agent to run `apex docs branch` once to create `.apex/`. Your git name and email address are pushed with your documents too, as described [above](#set-up-the-repository-first-member).

Check what is missing on this computer:

```sh
plasma doctor
```

```text
[...]
WARN  skill refs             shop: release-notes not installed on this machine; [...]
[...]
```

Add missing skills to `~/stack/skills/` or share them in `.claude/skills/`, and add your own tool servers locally; see [Add a skill](/docs/add-a-skill/) and [Connect a tool server](/docs/connect-a-tool-server/).

## Keep settings in sync

After a teammate pushes a change to `.claude/plasma-project.json`, run `git pull`. Plasma applies the update at the start of your next session, or right away with `plasma sync shop --apply`.

Each setting lives in one file only, except `plugins`, which combines both lists:

- **Team file**: `plugins`, `skills_keep`, `checks`, `protected_paths`, `default_branch_protected`, `docs_branch`, `team`, `checks_quick`, `worktree_setup`, and `check_timeout_s`. Two no-op fields are also accepted there, `linear_project` and `framework` (only when set to `false`), and can be deleted. Review changes like code because check commands run on every member's computer.
- **Your project file**: `servers`, `permissions`, `hooks`, `env`, and local preferences. Plasma rejects those four in the team file. For a tool server shared by everyone, use `.mcp.json` in the repository. Edit that file yourself, because [the guard](/docs/the-guard/) blocks agents from reading or changing it.

See [Project settings](/docs/project-settings/) for the full list of fields.

## If something goes wrong

### A plugin listed by the team is missing

```text
plugin extra -> NOT RUN, NOT ARMED: not installed here, so the project gets nothing of it: `plasma plugin add OWNER/REPO` installs it
```

Install the plugin with `plasma plugin add OWNER/REPO` and run `plasma sync shop --apply` (`NOT RUN, NOT ARMED` means Plasma had nothing to apply yet).

### A setting appears in both files or the team file is rejected

```text
plasma -- ! config/projects/shop.claude.json unreadable (skills_keep is set in the project file and in the shared file .claude/plasma-project.json: it has one home, the shared file) -- left out of every sync
```

Plasma skips the project until fixed. Remove the duplicate from `~/stack/config/projects/shop.claude.json` or fix `.claude/plasma-project.json`, then run `plasma sync shop --apply`.

### Git ignores `.claude/plasma-project.json`

```text
The following paths are ignored by one of your .gitignore files: .claude
```

The repository ignores the entire `.claude/` folder. Replace `.claude/` in `.gitignore` with `.claude/*` followed by `!.claude/plasma-project.json`.
