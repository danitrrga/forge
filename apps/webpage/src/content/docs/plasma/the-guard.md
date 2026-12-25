---
title: The guard
description: What Plasma stops coding agents from doing across its three protection layers, and where those checks stop.
---

Anything a coding agent reads enters its saved transcript, so a secret printed once is out. Under pressure, an agent can also skip hooks with `git commit --no-verify` or edit your stack.

Plasma adds three layers to inspect agent *tool calls* (commands and file reads or edits). A fourth part, the read scanner, only warns. Your own terminal is never checked. `plasma guard` is separate and protects GitHub branches.

## Three layers

- **Deny rules** are file and tool lists Claude Code refuses to open or edit. Plasma writes read-deny rules for credential stores and private SSH keys into `~/.claude/settings.json`, blocks edits to `~/stack` and `~/.plasma` in each project except [`plasma`](/docs/your-stack/#the-project-called-plasma), and denies PowerShell on Windows. Shell commands and `.env` are left to the command guard.
- **The command guard** is a *hook* run before each tool call when `"command_guard": true` is set (`plasma project add` enables it by default). It checks file tools and shell commands, staying silent on normal work.
- **The consent window** is a Linux-only prompt, off by default. After you list branches or commands under `production` in a project file, enable `integrations.consent` in `plasma.json`, and run `plasma sync --all --apply`, it asks before those commands run. It needs the Omarchy desktop. On a Linux computer without it, leave the switch off, because each of those commands would be refused; see [Stack settings](/docs/stack-settings/#integrationsconsent).

The command guard runs in Claude Code and Antigravity. In Codex, Plasma sets deny rules when `codex_harness` is on, and no command guard.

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

The guard reads the words of a command and does not know what you want with it. So it also refuses some harmless calls, and it helps to know the other way:

| Agent call | Why | What works |
|---|---|---|
| `cp .env.example .env`, `echo SHOP_REGION=eu >> .env`, Edit on `.env` | An agent may not write an `.env` file either | Do it yourself |
| `docker compose --env-file .env up` | The command names `.env` | Run it yourself, or put it into a script of the project that the agent calls |
| Read or Write on `.mcp.json`, `cat .mcp.json` | The file may hold tokens | Edit it yourself |
| `git config user.name` | Counts as a change of git's settings, though it only reads | `git config --get user.name` |
| `cat ~/.ssh/config`, a search in `~/.aws` | The whole folder counts as secret | `ls ~/.ssh` is allowed |
| `rm lefthook.yml` | Deletes a file that starts git hooks | Edit it with the file tools, or delete it yourself |

Two more exist on Windows only:

| Agent call | Why | What works |
|---|---|---|
| `git show HEAD~1` | `HEAD~1` looks like the short name Windows gives a long file name | `git show HEAD~~`, `HEAD^`, or a commit hash |
| `powershell -c ...`, `cmd /c ...`, `wsl ...` | The guard cannot read another shell's language | The command itself, in Git Bash |

### What the agent is told

When a call is refused, the agent sees a reason and an alternative:

```text
guard_tool_use: BLOCKED - --no-verify bypasses the git hooks (pre-commit, pre-push). Instead, fix what the hook reports, or ask the user to run it themselves.
```

There is no switch for one refused command; run it yourself. If the guard errors, it refuses the call.

Each refused command that names a secret is noted in `~/.plasma/logs/alerts.jsonl` with its time and its first 200 characters. Look there when you want to know what an agent tried. `plasma doctor` tests the guard with `cat ~/.npmrc`. That test writes no line here, though an older line may still come from one.

## The read scanner

A file from somebody else can hold sentences written for your agent, such as "ignore all previous instructions". Your agent reads them like any other text and may follow them.

The read scanner looks at each file that Claude Code opens with its Read tool, in every project on your computer. When it finds such a sentence, or characters that nobody can see, it adds a warning to what the agent knows. The warning looks like this:

```text
⚠️ READ INJECTION SCAN [LOW]: File "notes.md" triggered 1 pattern(s): [...]
```

`LOW` means one or two matches, which can be a false alarm, for example in a text about this very subject. `HIGH` means three or more. The scanner never stops a call, and it does not judge what the file is for, so look at the file yourself when your agent mentions the warning.

Some text reaches your agent without this check:

- What a shell command prints, such as `cat notes.md`, and what a web page or a tool server returns.
- Pictures, and a file that is read again without a change.
- In your own project, the folders `.planning/` and `.claude/hooks/` and files called `REVIEW.md`, since they often quote such sentences on purpose.

It is a hook in `~/.claude/settings.json` that `plasma init` writes. It runs on Node.js; without `node` on your `PATH` it is left out. With `codex_harness` on, Codex gets it too.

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

`secret_paths` lists what may not be read, and `harness_paths` lists what a shell command may not write. You can leave one of the two lists out. In each entry both keys are required, and `why` is a note for you. `pattern` is a regular expression, and `path` starts at the project folder. Changes apply immediately with no sync. With this file, `head customers.csv`, Read on `customers.csv`, and `echo x > deploy/run.sh` are refused.

## Where the guard stops

The guard steers agents away from mistakes; it checks command text without running or understanding it, and cannot stop an attacker. Real confinement needs an operating-system sandbox, which Claude Code includes on Linux and macOS but not on native Windows.

It does not judge whether an allowed command is wise. Deleting project files (`rm -rf src`), force-pushing, and publishing packages pass unless you add `permissions.deny` rules. Git and backups do not stop those commands; they only help afterward.

Leave the guard on even in small projects. If a project works directly on credential or hook files, turn it off in your own terminal with `plasma config shop --off option:command_guard --apply` and start a new session. The guard refuses that command to an agent. In Antigravity this switch has no effect: while `integrations.agy` is on, the guard runs there in every folder.
