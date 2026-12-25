---
title: When something breaks
description: Diagnose and fix Plasma setup problems using plasma doctor and targeted symptom checks.
---

When something in your setup breaks, run `plasma doctor`. It checks everything without changing a file, and most troubles end there.

## Start here

1. Start a new agent session. It reads its files on startup, so changes made meanwhile are not there yet.

2. Run `plasma doctor` to inspect your setup:

   ```sh
   plasma doctor
   ```

   ```text
   SKIP  server programs        NOT RUN, NOT ARMED: 1 server(s) left out on this machine, a secret of theirs is missing in credentials/secrets.json: orders (shop): SHOP_ORDERS_TOKEN
   [...]
   PASS  hook programs          2 hooks of ~/.claude/settings.json, each program is a file
   SUMMARY: 24 passed, 0 warnings, 0 failures
   ```

   Here `orders` is skipped because its secret is missing:

   | Status | Meaning |
   | --- | --- |
   | `FAIL` | Broken. Start with the first failure, follow what the line says, and run the check again. |
   | `WARN` | Works, though something is odd or missing. Read it once. |
   | `SKIP` | With `NOT RUN, NOT ARMED`, nothing was checked because the feature is off or something is missing; many are normal. |
   | `PASS` | Fine. |

   All checks and repairs: [Health checks](/docs/health-checks/).

3. Check one project for file errors, unwritten files, and missing secrets:

   ```sh
   plasma doctor shop
   ```

4. See which skills and servers `shop` requests:

   ```sh
   plasma list shop
   ```

5. Rewrite everything from your stack; what matches stays:

   ```sh
   plasma skills --apply
   plasma sync --all --apply
   ```

Or ask your agent: "Run plasma doctor and explain each FAIL. Repair what a Plasma command can repair, and show me the rest."

## By what you see

### A skill is missing

If `plasma doctor` names an unlinked skill, run `plasma skills --apply`. Otherwise check `skills_keep` with `plasma list shop`. See [Add a skill](/docs/add-a-skill/).

### A tool server is missing

Run `plasma sync shop`; it prints `server NAME left out` along with the cause, either an empty secret or a missing program. `references servers not in registry` means the name is misspelled or missing from your *server list* in `~/stack/config/mcp-registry.json`. See [Connect a tool server](/docs/connect-a-tool-server/).

### Servers added with `claude mcp add` are gone

Plasma removes them, because each project receives only the servers listed in its project file. See [Connect a tool server](/docs/connect-a-tool-server/#servers-you-added-with-claude-mcp-add) for where the backup copy lives and how to restore a server.

### A plugin such as Apex does nothing

The plugin is not installed here, as the `plugins` row shows. Run `plasma plugin add danitrrga/apex`; see [Plugins](/docs/plugins/).

### Your change to a file is gone

You edited a file Plasma writes, `.claude/settings.local.json` or `~/.claude.json`. Edit `~/stack` instead; see [Projects and sync](/docs/projects-and-sync/).

### Your change in the project file does nothing

Run `plasma sync shop --apply` first. Sync names misspelt fields: `this plasma does not know the field skils_keep (did you mean skills_keep?): nothing reads it`. `"frozen": true` stops every change; see [Project settings](/docs/project-settings/).

### A mistake in a project file

Plasma skips that project until you fix it. Check where the error sits:

```sh
plasma sync shop
```

```text
! plasma sync: config/projects/shop.claude.json: Expecting ',' delimiter: line 6 column 3 (char 115) -- nothing done; fix the file and run this again
```

Check that line and the end of the one before it; here line 5 is missing a comma.

### Commands print `! config/plasma.json unreadable`

The same kind of syntax error is in `~/stack/config/plasma.json`. Fix the reported line or the end of the line above it. If your stack is in git, you can restore the last committed version instead:

**This throws away any uncommitted changes in `config/plasma.json`.**

```sh
git -C ~/stack restore config/plasma.json
```

### `~/code/shop: not on this machine -- nothing written`

The folder moved. Correct `project_path` in the project file.

### `guard_tool_use: BLOCKED`

The guard refused a command; the text after `Instead` explains what to do. If you still want to run that command, run it in your own terminal. [The guard](/docs/the-guard/#refusals-you-will-meet-in-daily-work) lists the most common unexpected refusals and what works instead.

### Even `git status` is refused

Your guard file failed to parse: `guard config: ~/stack/config/guard/shop.json does not parse`. Fix or delete that file; see [The guard](/docs/the-guard/).

On macOS, this can also happen when Claude Code is launched from the Dock; see [Install](/docs/install/#install-on-macos).

### The agent does not follow `AGENTS.md`

Look for a `CLAUDE.md` or `CLAUDE.local.md` in the project or any folder above it. Whenever Claude Code finds one, it ignores `AGENTS.md` completely. See [Coding agents](/docs/coding-agents/#claude-code) for what to do.

### `FAIL  hook programs`

A program that a hook launches is missing, usually Python after an update, so that hook does not run and the guard may be off. Only `plasma doctor` warns about this; run `plasma sync --all --apply`.

### `Direct commits to main are blocked.`

The git hook in `lefthook.yml` (created by `plasma project add`) blocks commits to `main` once you activate the hook. Commit on a branch instead.

### Install, update, and second-computer problems

- `plasma: command not found`: [Install Plasma](/docs/install/)
- Update refused: [Update](/docs/update/)
- A second computer: [Move to another computer](/docs/move-to-another-computer/)

### `plasma -- toolchain: 1 failing` at session start

A pinned tool, Python package, or plugin is not installed at the version in your pin list. Run `plasma toolchain --fix`. That command does not replace a Python package that is already installed at a different version; see [Stack settings](/docs/stack-settings/#what---fix-does). For other lines starting with `plasma --`, see [Projects and sync](/docs/projects-and-sync/#session-start).

### `~/.claude.json -> changed by another process while generating; not written`

An open session wrote the file at the same moment. Run the sync again.

## When the problem is not Plasma

If the agent fails to start or log in, run Claude Code's check:

```sh
claude doctor
```

See [Claude Code troubleshooting](https://code.claude.com/docs/en/troubleshooting).

## Report a problem

Write down `plasma --version`, your system, the command, its output, and the `FAIL` lines. Leave out tokens, anything in `~/.plasma/credentials/`, and `~/.claude.json`.

Save the draft in `report.md`. List words nobody may read (a customer, your name), one per line, in `~/stack/config/publish-deny.txt`; without it nothing is checked. Check the draft for private details:

```sh
plasma lint --issue report.md
```

The command flags lines containing home folder paths, email addresses, private network addresses, your listed words, and access tokens for GitHub, Anthropic, OpenAI, AWS, and Slack. It does not recognize every kind of secret, so review the draft yourself too.

Then open an issue at [github.com/danitrrga/plasma/issues](https://github.com/danitrrga/plasma/issues). Everybody can read it.

## Report a security problem

Do not use a public issue. Open the [Plasma repository on GitHub](https://github.com/danitrrga/plasma), open Security, then select "Report a vulnerability"; only the maintainer sees it.
