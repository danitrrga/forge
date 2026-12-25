---
title: Profiles
description: Run one project with different sets of skills, plugins, and tool servers per session without changing project files.
---

One repository often needs two different sets of tools, such as one for writing code and another for writing documentation. Loading every skill and *tool server* (also called an MCP server) at once fills each session with tools it does not use, while checking out two folders duplicates your setup.

A *profile* is a named set of skills, plugins, tool servers, permissions, environment variables, and instructions passed to one Claude Code session. You write its name with `@`, such as `@docs`, and start it with `plasma start @docs`. Your *project file* is also a profile called `default`, and plain `claude` starts the project as usual.

## How a profile works

A profile uses two files in your *stack*:

- A *definition* at `~/stack/config/profile-defs/docs.json` describes `@docs` so any project can reuse it.
- The `profiles` field in `~/stack/config/projects/shop.claude.json` lists which profiles `shop` *offers* and which skills and servers `@docs` gets there. [Project settings](/docs/project-settings/#profiles) shows an example.

Suppose `shop` normally loads `release-notes` plus `payments-docs` and `orders`, while writing help pages needs `copy-check` and `release-notes` without `orders`. Once you have created `@docs` with [Make a profile](/docs/make-a-profile/), run this in `~/code/shop` to preview what starting it passes to Claude Code:

```sh
plasma start @docs --dry-run
```

```text
plasma start @docs: a dry run, nothing is written and claude is not started
project      shop (~/code/shop)
[...]
would write
  ~/.plasma/state/profile-settings/shop/docs.json  (--settings)
      skills on: copy-check, release-notes; 1 off
      plugins on: none; 0 off
      permissions: {}
      env: none
  ~/.plasma/state/profile-settings/shop/docs.mcp.json  (--mcp-config: payments-docs)
  ~/.plasma/state/profile-sessions/NEW-SESSION-UUID.json  (the session record; the id is a new uuid4)
```

The `would write` block shows where the session's settings go. A real start writes only under `~/.plasma/state/`, leaving `~/code/shop` and `~/.claude.json` untouched. No `plasma sync` is needed after editing a profile because Plasma builds these files fresh on each start.

Because each profile writes its own files and session ID, you can run `plasma start @docs` in one window, `plasma start @code` in a second, and plain `claude` in a third, all in `~/code/shop`.

## What a profile changes and what it does not

A profile replaces the project's active skills, Claude Code plugins, and tool servers for that session. Skills listed in `common_skills` in `plasma.json` and the project's Plasma plugins stay active in every profile.

Permissions and environment variables work differently: a profile's `permissions` and `env` add to the project's settings and never remove them. For that reason, a profile is no safety boundary. The command guard also stays active when enabled for the project, because it lives in `.claude/settings.local.json`.

A profile separates tools while leaving the working folder shared. Two agents running different profiles in `~/code/shop` can still edit the same files; use a git worktree for separate working copies.

Profiles work with Claude Code only, since Plasma builds them from `claude` flags.

## Who does not need profiles

Skip profiles when a project does one kind of work; `skills_keep` and `servers` in the project file are enough. Skip them too when you only want a different model, since `--model` works on its own or after `plasma start @docs`.

## Next steps

Read [Make a profile](/docs/make-a-profile/) to create, edit, and switch profiles, or run one-off prompts. Continue to [Plugins](/docs/plugins/) to see how Plasma bundles skills, scripts, and rules across projects.
