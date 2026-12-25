---
title: Your first project
description: Register an existing repository with Plasma, open a Claude Code session behind the guard, and see what changed on disk.
---

`plasma project add` registers a folder, creates its *project file* in your stack, and writes Claude Code's local settings. Without `--apply`, it prints a plan and writes nothing.

Suppose `~/code/shop` is a Node.js git repository with `package.json`, `package-lock.json`, `.gitignore`, `README.md`, and one commit.

## Register the folder

Preview the plan:

```sh
plasma project add ~/code/shop
```

```text
plasma project add shop: PLAN, nothing written (--apply makes it)
[...]
  project      config/projects/shop.claude.json
  fields       default_branch_protected=true
[...]
  guards       command_guard
[...]
  would: render the node-npm repo kit into the folder (CI, git hook, Dependabot, PR template)
[...]
```

Plasma names the project after the folder; pass `--name` for another.

If you installed *Apex*, the optional plugin that plans, builds, and reviews larger work with agents, read the warning below before continuing. Without Apex, the command writes only on your computer; see [Apex](/docs/apex/).

Apply it:

**If Apex is installed, `gh` is logged in, and the folder has a GitHub `origin` remote, `--apply` changes that repository's settings on GitHub at once and opens a pull request.**

```sh
plasma project add ~/code/shop --apply
```

```text
wrote  config/projects/shop.claude.json
[...]
  done:  plasma sync --apply shop
[...]
  done:  render the node-npm repo kit into the folder (CI, git hook, Dependabot, PR template)
[...]
== missing ==
  review gate    no installed plugin provides the gate: [...]
[...]
SUMMARY: 9 passed, 0 warnings, 0 failures
```

`0 failures` confirms registration succeeded. To let an agent run this, ask it to preview `plasma project add ~/code/shop` and wait for your yes before `--apply`.

### What `missing` means

The output has a section for each part of the setup. The `missing` section lists anything Plasma could not set up, along with the reason.

The `review gate` line appears for everyone who does not use Apex. The *review gate* is a GitHub check provided by that plugin, so nothing is broken and no action is needed. If you do use Apex, that line stays until `shop` is on GitHub; once it is, run `plasma guard shop --apply` as described in [Protect a repository](/docs/protect-a-repository/).

Any other line names a step that could not run and gives the reason. When GitHub or another program refuses a step, Plasma prints that program's own message. The rest of the setup still completes, and `shop` is registered.

When you register a project with Apex, one more section appears at the end with text to paste into your agent; see [Apex](/docs/apex/#what-the-handover-is-for).

To create a new folder from a template instead, pass a name and `--template`; see [Projects and sync](/docs/projects-and-sync/).

## Open your first session

Start Claude Code in the folder:

```sh
cd ~/code/shop
claude
```

Claude Code asks once if you trust an unfamiliar folder. Plasma checks the settings when a session starts and repairs them.

Your agent runs behind the *command guard*. Normal commands like `git status` pass silently. Ask it to run `cat ~/.npmrc`, and the guard stops the call and replies:

```text
guard_tool_use: BLOCKED - this command names a credential store (matched ~/.npmrc), and its value would reach the transcript. Instead, to check that it exists or is ignored, use ls, stat or git check-ignore. To search code for the name, use the Grep tool; to read an ordinary file, use the Read tool. A value you need, ask the user for.
```

The agent follows `Instead` or asks you. Shell commands writing into `~/stack` or `~/.plasma` are refused too; see [The guard](/docs/the-guard/).

Every linked stack skill is available. A *tool server*, also called an MCP server, gives your agent extra tools. Plasma adds none to the project until a server is defined in `~/stack/config/mcp-registry.json` and enabled for `shop`; see [Connect a tool server](/docs/connect-a-tool-server/). Servers from the repository or a plugin are not managed by Plasma.

## What changed on disk

Registered this way, Plasma does not edit your code, `CLAUDE.md`, `AGENTS.md`, or `.gitignore`. The two files to know:

- `~/stack/config/projects/shop.claude.json`: the project file listing what `shop` gets (`command_guard`, `servers`, `default_branch_protected`).
- `~/code/shop/.claude/settings.local.json`: Claude Code's local settings with the guard hook, deny rules for `~/stack` and `~/.plasma`, and PowerShell disabled on Windows; existing files are merged with a `settings.local.json.bak` backup.

A line in `~/code/shop/.git/info/exclude` keeps the second file out of git in your clone only.

If you pass `--writes-tracked-files`, Plasma may also add a marked block to `AGENTS.md` and an entry to `.gitignore`. That block explains this setup to your agent; see [Your stack](/docs/your-stack/#instructions-for-the-agents-of-every-project).

## New files in your repository

For `shop`, Plasma adds the *repo kit* as untracked files: `.github/` (CI, Dependabot, templates, and `zizmor.yml`) and `lefthook.yml`. A project that uses pnpm also gets `pnpm-workspace.yaml`, and a Python project gets `uv.toml`. A folder without `package.json` or `pyproject.toml` gets none of these files.

Plasma writes them once and commits nothing. Keep what you want, delete the rest, and commit.

Once pushed to GitHub, they run your project's checks on each pull request. They need a lock file and a script such as `test`, or the first pull request will fail; see [what the checks need](/docs/protect-a-repository/#what-the-checks-on-github-need).

## Check the project

Check `shop` any time:

```sh
plasma doctor shop
```

```text
PASS  project                config/projects/shop.claude.json reads, every field well-typed
[...]
PASS  guard shop             one canonical entry, config ok, `cat ~/.npmrc` refused, `git status` allowed
[...]
SKIP  pr guard               NOT RUN, NOT ARMED: the review gate comes with a plugin and no installed plugin brings one, so no repository was looked at
[...]
SUMMARY: 9 passed, 0 warnings, 0 failures
```

`PASS guard shop` confirms secret reads are refused and `git status` passes. `NOT RUN, NOT ARMED` means nothing was ready to check. With Apex installed, the `pr guard` line reads `not looked at: shop (no github.com origin)` until the project is on GitHub. Any `FAIL` prints its fix.

Every project `plasma project add` registers without `--no-guard` gets `default_branch_protected: true` for GitHub branch protection; see [Protect a repository](/docs/protect-a-repository/).

## If something goes wrong

### The folder name has capitals or spaces

```text
! plasma project add: 'My Shop' is not a project name (lowercase letters and digits, single dashes between them; it cannot start with @ or -) -- pass --name
```

Use lowercase letters, digits, and single dashes with `--name my-shop`; the folder keeps its name.

### A name is passed without a path

```text
! plasma project add: nothing written, --template is missing (one of: generic, next, node, python, rust, tauri) (no directory notes here: to adopt a directory, give its path)
```

Pass a path to adopt a folder: `plasma project add ~/code/notes`.

### A repo kit file already exists

```text
repo kit       the folder has its own lefthook.yml and the kit overwrites no file, so none of the kit was written: move that away and run repo-kit/kit.py render [...]
```

Plasma skips the kit without failing and registers the project. To add the kit, move that file away and run the printed command.

### You move or remove the project later

If you move the folder, `plasma sync` prints:

```text
~/code/notes: not on this machine -- nothing written
```

Update `project_path`, or link the old path to the new one. To remove a project, delete its project file and run `plasma uninstall <name>` then `plasma uninstall <name> --apply`.

## Next steps

Continue to [Your stack](/docs/your-stack/) or [Add a skill](/docs/add-a-skill/).
