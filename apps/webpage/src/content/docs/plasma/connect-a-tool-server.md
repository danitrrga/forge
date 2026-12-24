---
title: Connect a tool server
description: Describe tool servers (MCP servers) once in your Plasma stack, store tokens in your secrets file, and assign servers to selected projects.
---

A *tool server* gives your coding agent extra tools, such as searching documentation or a ticket system. Claude Code and most programs call it an MCP server. You describe each server once in your *server list* at `~/stack/config/mcp-registry.json`, then choose which projects receive it. Messages of Plasma call that file the `registry`. Plasma ships no servers of its own.

Edit `~/stack/config/mcp-registry.json` yourself, or ask an agent in a session opened in `~/.plasma/engine`, since agents in other projects cannot write to `~/stack`. Start with one *remote server* at a web address:

`~/stack/config/mcp-registry.json`

```json
{
  "servers": {
    "docs-search": {
      "type": "http",
      "url": "https://mcp.context7.com/mcp"
    }
  }
}
```

The key `docs-search` becomes part of the agent's tool names (`mcp__docs-search__TOOL`). Include `"type": "http"` on every remote server so Claude Code does not treat it as a local program.

Assign `docs-search` to `shop`:

```sh
plasma config shop --on server:docs-search --apply
```

```text
[...]
written: ~/stack/config/projects/shop.claude.json
synced: agent config
```

`written:` and `synced:` confirm Plasma updated two files:

- `~/stack/config/projects/shop.claude.json` adds `docs-search` to `servers`.
- `~/.claude.json` gets the server under `shop`, private to you in that project.

Projects receive only the servers they list, so tools do not leak into other repositories. Omit `--apply` to preview a change, or run `plasma config shop --names` to see every server name you can use.

The next command connects to each configured server over the network to test it. Run it from `~/code/shop`:

```sh
claude mcp list
```

```text
Checking MCP server health…

docs-search: https://mcp.context7.com/mcp (HTTP) - ✔ Connected
[...]
```

`✔ Connected` confirms Claude Code reached the server. Start a new Claude Code session in `~/code/shop` to use it, and type `/mcp` inside the session to check its status.

## Add a server with a secret

When a remote server requires an API token, put a `${NAME}` placeholder under `headers` in `~/stack/config/mcp-registry.json`:

`~/stack/config/mcp-registry.json`

```json
    "orders": {
      "type": "http",
      "url": "https://mcp.example.com/orders",
      "headers": {
        "Authorization": "Bearer ${SHOP_ORDERS_TOKEN}"
      }
    }
```

Open `~/.plasma/credentials/secrets.json` yourself in an editor and add the token:

`~/.plasma/credentials/secrets.json`

```json
{
  "SHOP_ORDERS_TOKEN": "PASTE-THE-TOKEN-HERE"
}
```

Agents cannot read or edit `secrets.json` in any project, and you should never paste tokens into chat because transcripts are saved. `secrets.json` stays on your computer, so `mcp-registry.json` can go into git. Plasma expands `${NAME}` only in `headers` and `env`.

Assign `orders` to `shop`:

```sh
plasma config shop --on server:orders --apply
```

Inspect the saved entry from your own terminal with header values hidden as `[REDACTED]`; the guard refuses this command to an agent:

```sh
claude mcp get orders
```

For a remote server that signs in through your browser, such as `tickets`, omit `headers`. When `claude mcp list` shows `! Needs authentication`, run `claude mcp login tickets` in the project folder (add `--no-browser` over SSH). Claude Code stores that login itself, and `claude mcp logout tickets` signs out.

## Add a local program

A *local server* (`stdio`) is a program Claude Code starts on your computer. Add it to `~/stack/config/mcp-registry.json`:

`~/stack/config/mcp-registry.json`

```json
    "stock": {
      "type": "stdio",
      "command": "python",
      "args": [
        "~/tools/stock_server.py"
      ],
      "env": {
        "STOCK_KEY": "${SHOP_STOCK_KEY}"
      }
    }
```

Add `SHOP_STOCK_KEY` to `~/.plasma/credentials/secrets.json`. Then assign `stock` to `shop`:

```sh
plasma config shop --on server:stock --apply
```

Plasma expands a leading `~` in `command` and `args`. On Windows, Plasma writes the executable's full path at sync time, so re-sync if you move Python or another runtime. On Linux and macOS, bare program names stay as written. Plasma does not verify servers, and a local server runs with your account permissions.

## Change or remove a server

See which projects have each server:

```sh
plasma list
```

```text
shop  ~/code/shop
  servers    docs-search, orders, stock
```

After editing a server address, header, program, or secret value, push the change to all projects:

```sh
plasma sync --all --apply
```

Remove a server from `shop`:

```sh
plasma config shop --off server:docs-search --apply
```

Turn a server off in every project before deleting it from `mcp-registry.json`. To have a server on only one of your computers, see [Move to another computer](/docs/move-to-another-computer/#leave-something-out-on-one-computer).

For a server used in only one kind of session, see [Profiles](/docs/profiles/). For Codex support and limits, see [Coding agents](/docs/coding-agents/).

## Servers you added with `claude mcp add`

Claude Code can add a server by itself, and Plasma treats it by the place where Claude Code wrote it:

| Added with | Reaches | At the next sync |
|---|---|---|
| `--scope user` | Every project | Taken out, with a copy kept |
| No `--scope`, inside `shop` | You, in `shop` | Taken out |
| `--scope project` | Everybody with the repository, through its `.mcp.json` | Left alone |

Plasma takes the first two out because each project should get only the servers that its project file names. A server for all projects would load its tools into every session. A server of the first kind goes at any sync, also `plasma sync shop --apply` and the one at the start of a session in any project. A server of the second kind goes when `shop` itself is synced, so at `plasma sync shop --apply`, `plasma sync --all --apply`, or the start of a session in `shop`.

For a server of the first kind the sync says so:

```text
moved the user-scope MCP servers ['my-notes'] out of ~/.claude.json, where they reach ALL projects (a copy is kept in ~/.plasma/credentials/user-scope-mcp-servers.json; [...]
```

The copy holds the server's whole entry, tokens included, so open it only in an editor of your own. Nothing removes it, not even `plasma uninstall`.

To go on using such a server, write its entry into `~/stack/config/mcp-registry.json`, its token into `secrets.json`, and switch it on for the projects that need it.

The file `.mcp.json` in a repository is yours to keep. Agents behind [the guard](/docs/the-guard/) can neither read nor change it, so edit it yourself. Which of its servers may start is set in the project file with `mcpjson_approved` and `mcpjson_disabled`; see [Project settings](/docs/project-settings/#mcpjson_approved).

If you work in the Orca app, do not use its "Move to Orca" for a server that Plasma manages. The next sync puts the server back.

## If something goes wrong

### Enabling a server fails because a secret is missing

```text
plasma config: server 'orders' cannot be switched on: server 'orders' headers Authorization -> secret SHOP_ORDERS_TOKEN is EMPTY/missing. A sync of project 'shop' leaves the server out until the secret is there. Put that secret in credentials/secrets.json (name it there, never in the registry), or give the registry entry another one
```

The secret has no value in `~/.plasma/credentials/secrets.json`. Add it in an editor, then run the `plasma config` command again.

### Claude Code reports HTTP 401

```text
orders: [...] - ✘ Failed to connect — Server rejected the configured Authorization header (HTTP 401). Check that the token is valid for this MCP endpoint — OAuth fallback is disabled when headers.Authorization is set.
```

The token is wrong or expired, or an `Authorization` header is blocking browser login. Update the token in `~/.plasma/credentials/secrets.json` and run `plasma sync shop --apply`, or remove `headers` if the server uses `claude mcp login`.

### A local program is left out

```text
server NAME left out here: its program NAME is not in a PATH folder on this machine
```

On Windows, Plasma checks at sync time that `command` exists in `PATH` or at the given path. Install the program or set its full path in `command`, then run `plasma sync shop --apply`. On Linux and macOS, `claude mcp list` reports a missing bare command instead.
