---
title: Make a profile
description: Create a second toolset for a project with plasma new, start sessions with it, switch profiles, and update its settings.
---

A *profile* starts a Claude Code session with its own set of skills, plugins, and *tool servers* (also called MCP servers) without changing your project files; see [Profiles](/docs/profiles/) for how profiles work.

This walkthrough adds a `@docs` profile to `shop`. Start with the linked skills `copy-check`, `release-notes`, and `database-check` in your stack, with `release-notes` kept in `shop`. Also add `payments-docs` and `orders` to your server list in `~/stack/config/mcp-registry.json` and assign both to `shop`, because any server passed to `--server` must already be in that list; see [Connect a tool server](/docs/connect-a-tool-server/).

Change into `shop`, because profile commands detect the project from your working folder:

```sh
cd ~/code/shop
```

Create `@docs` and attach it to `shop`:

```sh
plasma new @docs --skills copy-check,release-notes --server payments-docs --apply
```

```text
plasma new @docs: APPLY in project shop
  profile     @docs: definition config/profile-defs/docs.json is made
              skills copy-check, release-notes; servers payments-docs=payments-docs
  default     the project's own lists are the profile 'default'; the profiles are offered beside it
  project     config/projects/shop.claude.json: profiles.offered.docs (and profiles.default 'default': the project's own lists)
wrote  ~/stack/config/profile-defs/docs.json
wrote  config/projects/shop.claude.json
start it: plasma start @docs
```

The two `wrote` lines confirm what changed on disk:

- `~/stack/config/profile-defs/docs.json` stores the reusable *definition* of `@docs`.
- `~/stack/config/projects/shop.claude.json` offers `docs` alongside `default`, the project file as it stands.

Omit `--apply` to preview first. Use `--server none` when a profile needs no servers. No `plasma sync` is needed because Plasma writes session files when you start the profile.

On Linux and macOS, you can also run `plasma new @docs` on its own in a terminal and pick skills and servers from lists. Use the arrow keys to move, space to toggle an entry, Enter to confirm, and Esc to exit without making changes. On Windows these lists are not available, so pass `--skills` and `--server` as above.

Start Claude Code with `@docs`:

```sh
plasma start @docs
```

Arguments after `@docs` pass to Claude Code, such as `--model opus` or `--resume ID`. Plain `claude` still starts `default`. Run `plasma start @docs --dry-run` to preview the session files under `~/.plasma/state/`.

On Linux and macOS, `plasma shim --shell bash >> ~/.bashrc` (or `~/.bash_profile` on macOS) adds a shell function so new terminals accept `claude @docs`; `zsh` and `fish` are supported too. On Windows PowerShell, use `plasma start @docs`.

## Check what a profile loads

Compare `@docs` against `shop`'s default setup:

```sh
plasma list @docs
```

```text
profile docs of project shop
  description   
  color         
  skills_keep   copy-check, release-notes
  plugins_keep  
  servers       payments-docs
  permissions   {}
  env           {}
differs from the default (the project file as it is):
  skills_keep   +copy-check
  servers       -orders
[...]
```

`differs from the default` shows what `@docs` adds or leaves out compared to `shop.claude.json`. Run `plasma list @` to see all profiles offered in `shop`.

## Switch profiles or run one prompt

Inside a running session, switch profiles without losing your conversation by asking the agent to run `plasma switch @default` or typing `!plasma switch @default`:

```sh
plasma switch @default
```

```text
plasma switch: @default requested; claude restarts in a moment and resumes this conversation
```

In a `plasma start` session, Claude restarts and resumes the conversation. In a plain `claude` session, Plasma opens a copy in a new terminal window and leaves the old session open. Switching cannot restart a session continued with `-c` or resumed by title.

Send one prompt to a profile without opening a session:

```sh
plasma run @docs "list your skills"
```

```text
profile docs session 00000000-0000-4000-8000-000000000001 cost 0.0123 USD
copy-check
release-notes
```

The first line writes the session ID and cost to stderr, and the answer goes to stdout. Use `--model`, `--timeout`, or `--permission-mode` to change the defaults.

## Change or remove a profile

Change the skills on `@docs`:

```sh
plasma config @docs --off skill:release-notes --on skill:database-check --apply
```

```text
plasma config shop @docs: 2 change(s)
  off skill:release-notes          profiles.offered.docs.skills in config/projects/shop.claude.json
  on  skill:database-check         profiles.offered.docs.skills in config/projects/shop.claude.json
command: plasma config shop @docs --off skill:release-notes --on skill:database-check
undo:    plasma config shop @docs --on skill:release-notes --off skill:database-check
written: ~/stack/config/projects/shop.claude.json
```

`written:` confirms `~/stack/config/projects/shop.claude.json` was updated. The change takes effect on the next `plasma start @docs`.

Edit `~/stack/config/profile-defs/docs.json` directly to set `description`, `color`, `instructions`, `permissions`, or `env`:

`~/stack/config/profile-defs/docs.json`

```json
{
  "description": "Write the help pages of the shop",
  "color": "cyan",
  "skills": [],
  "plugins": [],
  "server_kinds": [
    "payments-docs"
  ],
  "permissions": {},
  "env": {},
  "instructions": [
    "You write the help pages. Do not change the code of the shop."
  ]
}
```

### Change the servers of a profile

The definition lists the *kinds* of server a profile needs, and each project maps each kind to one of its servers. In the simplest case, both use the same name.

To also give `@docs` the `orders` server, add that kind to the definition:

`~/stack/config/profile-defs/docs.json`

```json
  "server_kinds": [
    "payments-docs",
    "orders"
  ]
```

Then map the server in the project file, putting the kind on the left and the server name from your server list on the right:

`~/stack/config/projects/shop.claude.json`

```json
  "profiles": {
    "default": "default",
    "offered": {
      "docs": {
        "skills": [
          "copy-check",
          "release-notes"
        ],
        "servers": {
          "payments-docs": "payments-docs",
          "orders": "orders"
        }
      }
    }
  }
```

Check the change with `plasma list @docs`, which shows both servers on the `servers` line. If you edit only the project file, the same command prints `the row assigns a server to the kind 'orders', which the definition does not list`.

### Remove a profile

To remove a profile from `shop`, delete its entry under `profiles.offered`, or delete the whole `profiles` field if it is the only profile in `shop`. Then delete `~/stack/config/profile-defs/docs.json` if no other project offers it.

## If something goes wrong

### `plasma new` rejects the name

```text
! plasma new: plasma new no longer sets up a project: use `plasma project add docs` [...]
```

Prefix profile names with `@` and use lowercase kebab-case (`@docs`, not `@Docs`).

### `plasma start` stops on an unknown skill

```text
! plasma start: profile 'docs' of project 'shop': unknown skill 'old-skill' (no folder of that name in ~/.claude/skills) (`plasma doctor shop` names what is wrong in each profile)
```

A listed skill is not linked in `~/.claude/skills/`. Run `plasma skills --apply` if the folder is in `~/stack/skills/`, or remove it with `plasma config @docs --off skill:old-skill --apply`.

### `plasma start` refuses a Claude flag

```text
! plasma start: --settings is set by the profile: a profile start refuses it in ARGS; run `plasma start @docs` without it
```

Plasma passes `--settings`, `--mcp-config`, `--strict-mcp-config`, and `--append-system-prompt-file` itself. Remove those flags from the command.

### `plasma switch` says you are not in a profile session

```text
! plasma switch: this is not a session started by `plasma start @NAME` [...]: run `plasma start @docs` in a terminal
```

Run `plasma switch` inside a running Claude Code session, or start a new one with `plasma start @docs`.
