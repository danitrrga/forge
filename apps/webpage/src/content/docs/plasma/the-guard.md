---
title: The guard
description: What Plasma stops coding agents from doing across its three protection layers, and where those checks stop.
---

Anything a coding agent reads enters its saved transcript, so a secret printed once is out. Under pressure, an agent can also skip hooks with `git commit --no-verify` or edit your stack.

Plasma adds three layers to inspect agent *tool calls* (commands and file reads or edits). A fourth check, the read scanner, only warns. Your own terminal is never checked. `plasma guard` is separate and protects GitHub branches.

## Three layers

- **Deny rules** are file and tool lists Claude Code refuses to open or edit. Plasma writes read-deny rules for credential stores and private SSH keys into `~/.claude/settings.json`, blocks edits to `~/stack` and `~/.plasma` in each project except [`plasma`](/docs/your-stack/#the-project-called-plasma), and denies PowerShell on Windows. Shell commands and `.env` are left to the command guard.
- **The command guard** is a *hook* run before each tool call when `"command_guard": true` is set (`plasma project add` enables it by default). It checks file tools and shell commands, staying silent on normal work.
- **The consent window** is a Linux-only prompt, off by default. After you list branches or commands under `production` in a project file, enable `integrations.consent` in `plasma.json`, and run `plasma sync --all --apply`, it asks before those commands run. It requires the Omarchy desktop. On a Linux computer without Omarchy, leave the switch off, because each of those commands would be refused; see [Stack settings](/docs/stack-settings/#integrationsconsent).

The command guard runs in Claude Code and Antigravity. In Codex, Plasma sets deny rules when `codex_harness` is on, with no command guard.

## What the guard stops and allows

| Agent call | Result | Why |
|---|---|---|
| `cat .env`, `cat ~/.npmrc`, Read on `.env` | Refused | Secret would reach transcript |
| `ls -la .env`, `cat .env.example` | Allowed | Existence check or template |
| `gh auth token` | Refused | Prints a stored login; `gh auth status` is allowed |
| `git commit --no-verify`, `git config user.name Ada` | Refused | Skips hooks or edits git config |
| `echo '{}' > .claude/settings.local.json` | Refused | Shell write to agent settings |
| `cat ~/stack/config/plasma.json`, `npm test` | Allowed | Stack reads and normal work |

### Refusals you will meet in daily work

The guard inspects the command text without knowing your intent. As a result, it also refuses some harmless calls; here are the common ones and what works instead:

| Agent call | Why | What works |
|---|---|---|
| `cp .env.example .env`, `echo SHOP_REGION=eu >> .env`, Edit on `.env` | Agents are not allowed to write to `.env` files either | Do it yourself |
| `docker compose --env-file .env up` | The command names `.env` | Run it yourself, or put it in a project script that the agent calls |
| Read or Write on `.mcp.json`, `cat .mcp.json` | The file may hold tokens | Edit it yourself |
| `git config user.name` | Treated as a git config edit, even though it only reads | `git config --get user.name` |
| `cat ~/.ssh/config`, a search in `~/.aws` | The whole folder is treated as secret | `ls ~/.ssh` is allowed |
| `rm lefthook.yml` | Deletes a file that runs git hooks | Edit it with the file tools, or delete it yourself |

Two more apply on Windows only:

| Agent call | Why | What works |
|---|---|---|
| `git show HEAD~1` | `HEAD~1` looks like a Windows short name for a long file name | `git show HEAD~~`, `HEAD^`, or a commit hash |
| `powershell -c ...`, `cmd /c ...`, `wsl ...` | The guard cannot parse another shell's syntax | Run the command directly in Git Bash |

### What the agent is told

When a call is refused, the agent sees a reason and an alternative:

```text
guard_tool_use: BLOCKED - --no-verify bypasses the git hooks (pre-commit, pre-push). Instead, fix what the hook reports, or ask the user to run it themselves.
```

There is no switch for one refused command; run it yourself. If the guard errors, it refuses the call.

Each refused command that names a secret is logged to `~/.plasma/logs/alerts.jsonl` with a timestamp and its first 200 characters. Check that file when you want to see what an agent tried. `plasma doctor` tests the guard with `cat ~/.npmrc`. That test does not add a log entry, though an older entry in the file may come from an earlier run of that test.

## The read scanner

A file from someone else can contain instructions aimed at your agent, such as "ignore all previous instructions". Your agent reads them like any other text and may follow them.

The read scanner inspects every file Claude Code opens with its Read tool across all projects on your computer. When it finds a phrase like that, or invisible characters, it adds a warning to the agent's context. The warning looks like this:

```text
⚠️ READ INJECTION SCAN [LOW]: File "notes.md" triggered 1 pattern(s): [...]
```

`LOW` means one or two matches, which can be a false alarm, such as a document about this topic. `HIGH` means three or more. The scanner never blocks a call and does not judge what a file is for, so check the file yourself when your agent mentions a warning.

Some content reaches your agent without being scanned:

- Output from a shell command, such as `cat notes.md`, as well as anything returned by a web page or a tool server.
- Images, and any file read again without changes.
- Inside your own project, the `.planning/` and `.claude/hooks/` folders and any `REVIEW.md` file, since they often quote these phrases on purpose.

`plasma init` writes the scanner as a hook in `~/.claude/settings.json`. It runs on Node.js; without `node` on your `PATH`, it is omitted. When `codex_harness` is on, Codex gets it too.

## Extra rules for one project

To block extra private files or folders in `shop`, create a guard file for that project:

`~/stack/config/guard/shop.json`

```json
{
  "secret_paths": [
    { "pattern": "customers\\.csv", "why": "real customers" }
  ],
  "harness_paths": [
    { "path": "deploy/", "why": "deploys go through the owner" }
  ]
}
```

`secret_paths` lists what an agent is not allowed to read, and `harness_paths` lists what a shell command is not allowed to write to. Either list is optional. Both keys are required in each entry, and `why` is a note for you. `pattern` is a regular expression, and `path` is relative to the project folder. Changes take effect immediately with no sync. With this file, `head customers.csv`, Read on `customers.csv`, and `echo x > deploy/run.sh` are refused.

## Where the guard stops

The guard steers agents away from mistakes; it checks command text without running or understanding it, and cannot stop an attacker. Real confinement needs an operating-system sandbox, which Claude Code includes on Linux and macOS but not on native Windows.

It does not judge whether an allowed command is wise. Deleting project files (`rm -rf src`), force-pushing, and publishing packages pass unless you add `permissions.deny` rules. Git and backups do not stop those commands; they only help afterward.

Leave the guard on even in small projects. If a project works directly on credential or hook files, turn it off from your own terminal with `plasma config shop --off option:command_guard --apply` and start a new session. The guard blocks an agent from running that command. In Antigravity, this switch has no effect: while `integrations.agy` is on, the guard runs in every folder.
