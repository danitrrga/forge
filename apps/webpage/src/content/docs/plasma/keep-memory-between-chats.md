---
title: Keep memory between chats
description: Connect a Claude Code project to claude-mem-lite or Hindsight so decisions carry across sessions.
---

Every new chat starts empty: your agent reads project files, not what earlier chats found. Before adding another program, check what Claude Code includes. Put rules that must always be followed in either `AGENTS.md` or `CLAUDE.md`, using only one of the two, because Claude Code ignores `AGENTS.md` whenever it finds a `CLAUDE.md`; see [Coding agents](/docs/coding-agents/). Use auto memory under `~/.claude/projects/<project>/memory/` via `/memory` for short notes. Plasma does not touch those notes.

When you want automatic notes and search across sessions, Plasma connects a Claude Code project to one of two third-party *backends*: `claude-mem-lite` for one person on one computer with no server, or Hindsight for sharing notes across computers, teammates, or agents through a server. Each project uses at most one backend. Plasma wires neither for Codex, Antigravity, or git worktrees.

## What Plasma does and what is stored where

Plasma has no memory of its own: it isolates one store per project, wires Hindsight's hooks and tool server, and checks the setup in `plasma doctor`.

| | `claude-mem-lite` | Hindsight |
|---|---|---|
| Where notes live | `~/.plasma/data/memory-lite/<project>/claude-mem-lite.db` on this computer | In the named *bank* on the Hindsight server |
| In git or synced | No; back up `~/.plasma/data/memory-lite` yourself | No; shared through the server |

## Set up `claude-mem-lite`

Requires Node.js 22 or newer. Its authors test on Linux and macOS; Windows requires Git Bash and is untested.

The next commands add the marketplace for your account and install the plugin for this repository only. Run them in `~/code/shop`:

```sh
claude plugin marketplace add sdsrss/claude-mem-lite
claude plugin install claude-mem-lite@sdsrss --scope local
```

Keep `--scope local`; without it, projects that have no Plasma memory store write into one shared `~/.claude-mem-lite/` store.

Enable the plugin in `shop`:

`~/stack/config/projects/shop.claude.json`

```json
  "plugins_keep": [
    "claude-mem-lite@sdsrss"
  ],
  "skills_keep": [
    "*"
  ]
```

Include any other Claude Code plugins you use in `plugins_keep`, and omit `skills_keep` if `shop` already has its own list.

Sync `shop`:

```sh
plasma sync shop --apply
```

```text
[...]
   overrides -> ~/code/shop/.claude/settings.local.json (plugins 1/1 on, skills off 0, kept-global ALL (*), perms allow 0, env 1, command guard on)
```

`env 1` confirms Plasma wrote `CLAUDE_MEM_DIR` into `~/code/shop/.claude/settings.local.json` and created `~/.plasma/data/memory-lite/shop/`.

Start a Claude Code session in `~/code/shop` and trust the folder if asked; the first start downloads plugin packages. Use `/mem search` or `/mem save` in chat.

## Set up Hindsight

Requires Node.js, a running Hindsight server (Plasma does not start or stop it), and a registered project such as `blog` via `plasma project add ~/code/blog --apply`.

The next command downloads the Hindsight client from npm and registers hooks for your account. Run it once per computer:

```sh
npx @vectorize-io/hindsight-coding-agents install claude-code --server self-hosted --api-url http://localhost:8888
```

Because the installer enables Hindsight in every project, restrict it to chosen folders in `~/.hindsight/coding-agent.json`:

`~/.hindsight/coding-agent.json`

```json
  "optInOnly": true,
  "optInPaths": [
    "~/code/blog"
  ]
```

Add the `hindsight` *tool server*, which lets your agent retrieve its notes, inside `"servers"` in your server list:

`~/stack/config/mcp-registry.json`

```json
    "hindsight": {
      "type": "stdio",
      "command": "node",
      "args": [
        "~/.hindsight/coding-agents/dist/mcp-server.js"
      ],
      "env": {
        "HINDSIGHT_MCP_HARNESS": "claude-code"
      }
    }
```

Enable Hindsight in `blog`. The address must begin with `https://` unless the server runs on this computer. Add `"token": "${HINDSIGHT_TOKEN}"` with its value in `~/.plasma/credentials/secrets.json` if the server requires a token:

`~/stack/config/projects/blog.claude.json`

```json
  "memory": {
    "backend": "hindsight",
    "url": "http://localhost:8888",
    "bank": "blog"
  }
```

Sync `blog`:

```sh
plasma sync blog --apply
```

Plasma moves the account-wide `hindsight` server added by the installer out of `~/.claude.json`, registers `hindsight` for `blog` only, and writes its hooks and `HINDSIGHT_*` variables to `~/code/blog/.claude/settings.local.json`.

## Check memory and turn it off

Check the `memory` row with `plasma doctor shop`. For detailed checks, run from `~/.plasma/engine`:

```sh
python3 scripts/sync/memory_doctor.py --project shop
```

```powershell
py -3 scripts/sync/memory_doctor.py --project shop
```

Once any project uses memory, `plasma doctor` prints a `WARN` for every project that does not use memory, including `plasma`. That warning is harmless; to silence it, list the project in `~/stack/config/memory-known-empty.json`:

`~/stack/config/memory-known-empty.json`

```json
{
  "known": {
    "plasma/memory-backend": { "since": "2026-12", "why": "no memory wanted" }
  }
}
```

To turn memory off, remove `claude-mem-lite@sdsrss` from `plugins_keep` or delete `memory`, then sync; stored notes stay until you delete them.

## If something goes wrong

### `plasma doctor` fails right after enabling `claude-mem-lite`

```text
FAIL  memory                 1 unexpected failure(s) [...]
```

`memory_doctor.py --project shop` prints `FAIL  lite-store-has-rows` until your first session creates `claude-mem-lite.db`. Work one session first; if it stays red, run `claude plugin list` in the project.

### The Hindsight server does not answer

```text
FAIL  hindsight-server   GET http://127.0.0.1:18889/health: no answer ([...])
```

Start the server or fix `url` in `blog.claude.json`. Chats continue without memory until it responds.
