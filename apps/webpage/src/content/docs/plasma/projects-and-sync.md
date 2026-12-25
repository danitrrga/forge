---
title: Projects and sync
description: How Plasma turns one project file in your stack into Claude Code settings, handles hand edits, and syncs at session start.
---

Copying agent setups across repositories makes them drift: one project gets a new tool server while another keeps an old token or loses a hook.

In Plasma, each repository has one *project file* in your *stack* at `~/stack/config/projects/NAME.claude.json`. The filename without `.claude.json` is the project's name. Running `plasma sync` reads that file and previews changes; with `--apply`, it writes the *generated files* Claude Code loads. Changes flow one way, from your stack to the generated files, so one edit updates every project.

## From one file to a project setup

Suppose `shop` lives at `~/code/shop`. Your stack holds the skills `release-notes`, `copy-check`, and `database-check`, plus the *tool servers* `payments-docs` and `orders` in `~/stack/config/mcp-registry.json`, your *server list*. A tool server gives your agent extra tools; Claude Code calls it an MCP server. Here is `shop`'s project file:

`~/stack/config/projects/shop.claude.json`

```json
{
  "project": "shop",
  "project_path": "~/code/shop",
  "writes_tracked_files": false,
  "command_guard": true,
  "servers": [
    "payments-docs"
  ],
  "skills_keep": [
    "release-notes"
  ]
}
```

Without `"writes_tracked_files": false`, Plasma also creates `AGENTS.md` in the project, or adds a block to it when it already exists, and adds lines to `.gitignore`; see [Your stack](/docs/your-stack/#instructions-for-the-agents-of-every-project) for why. [Project settings](/docs/project-settings/) lists every field.

Preview what Plasma would write with a *dry run*, a check that writes nothing:

```sh
plasma sync shop
```

```text
[...]
MODE: DRY-RUN (no files written; pass --apply to write)
[...]
   servers +['payments-docs']  -[]
   would write overrides -> ~/code/shop/.claude/settings.local.json (plugins unchanged, skills off 2, kept-global 1, perms allow 0, command guard on)
[...]
```

`servers +['payments-docs']  -[]` shows the server being added, and `skills off 2, kept-global 1` keeps `release-notes` while turning the other two skills off.

Write the changes for `shop`:

```sh
plasma sync shop --apply
```

That updates two generated files:

- `~/code/shop/.claude/settings.local.json`: `shop`'s skill overrides, guard hook, and stack deny rules.
- `~/.claude.json`: the active tool servers for `~/code/shop`.

Restart Claude Code in `shop` to load the new setup.

`plasma sync shop --apply` updates `shop` without touching other projects or `~/.claude/settings.json`. Use `plasma sync --all --apply` to update every project and `~/.claude/settings.json`, your *user-scope files*.

If you also add `orders` to `servers` and its secret is missing, `plasma sync shop --apply` writes the rest of the setup and prints:

```text
server orders left out: NOT RUN, NOT ARMED: secret SHOP_ORDERS_TOKEN is EMPTY/missing in credentials/secrets.json
```

`NOT RUN, NOT ARMED` means there was nothing to do or check; add `SHOP_ORDERS_TOKEN` to `~/.plasma/credentials/secrets.json` and sync again, as shown in [Connect a tool server](/docs/connect-a-tool-server/).

## Hand edits in generated files

Plasma rewrites what it manages and leaves alone what it does not know about. Hand edits to `skillOverrides`, `env`, the guard hook, or Plasma's deny rules are reset on the next sync, while your own extra `permissions.allow` rules and unknown keys stay.

A server you added with `claude mcp add` is removed on the next project sync, including at session start. One added with `--scope project` stays, because it lives in the repository's own `.mcp.json`; see [Connect a tool server](/docs/connect-a-tool-server/#servers-you-added-with-claude-mcp-add). To keep a change, make it in your stack.

## Session start

When you open a new Claude Code session in a registered folder, Plasma checks that project's settings and writes any updates, leaving other running sessions alone. A broken project file never prevents starting a session.

When Plasma writes changes, the session prints a single line starting with `plasma --`:

```text
plasma -- agent config: wrote 2 file(s): ~/code/shop/.claude/settings.local.json, ~/.plasma/state/owned.json
```

When something goes wrong, that line names the problem. This example shows a project file with a syntax error:

```text
plasma -- ! config/projects/blog.claude.json unreadable ([...]) -- left out of every sync
```

Here are the other messages you may see:

| After `plasma --` | What it means | What to do |
|---|---|---|
| `agent config: linked 2: [...]` or `unlinked 1: [...]` | Links were created or removed, such as skill links for Codex | Nothing |
| `agent config: moved the user-scope MCP servers [...]` | Servers you added globally for all projects were removed | See [Connect a tool server](/docs/connect-a-tool-server/#servers-you-added-with-claude-mcp-add) |
| `agent config: ! [...]` | The sync found an error and names it, such as a missing secret | Fix what it reports |
| `agent config: exit 1 [...]` | The sync did not complete everything | Run `plasma sync NAME` with your project's name to see why |
| `toolchain: 1 failing: [...]` | A pinned tool, package, or plugin is not installed at its pinned version | Run `plasma toolchain --fix` |
| `session-start: [...]` | The session check itself aborted, for example because `config/plasma.json` is missing | Run `plasma doctor` |

This line is only for you; the agent does not see it. If no line appears, everything was already up to date and nothing was written.

A session start writes only its own project's files. It also removes tool servers added globally for every project, since no project should inherit those. `~/.claude/settings.json`, which applies across all projects, is written by `plasma sync --all --apply` or by a session started in `~/.plasma/engine`; see [Your stack](/docs/your-stack/#the-project-called-plasma).

## Start a new project from a template

To create a new folder instead of registering an existing one, pass a name and `--template`:

```sh
plasma project add newsletter --template node
plasma project add newsletter --template node --apply
```

Plasma creates the folder inside `projects_dir` (which defaults to `~/code` and must already exist). It writes `.gitignore`, `README.md`, and the project file, then runs `git init` without committing or adding code; see [Commands](/docs/commands/) for the full list of templates.

## Next steps

Continue to [Profiles](/docs/profiles/) to run one project with different sets of tools, or see [Project settings](/docs/project-settings/) for every field a project file accepts.
