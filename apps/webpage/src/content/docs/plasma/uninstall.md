---
title: Uninstall Plasma
description: Remove Plasma from your computer, from one project, or for one integration while keeping your own settings intact.
---

`plasma uninstall` lists the entries, hooks, skill links, and pointer blocks Plasma wrote into your agent files; pass `--apply` to remove them while keeping your own lines and any value you edited. Plasma compares files against `~/.plasma/state/owned.json` so it touches only what it wrote. It never deletes `~/stack`, secrets, plugins, downloads, or the program itself.

Always run `plasma uninstall --apply` before deleting `~/.plasma`, or hooks in your agent files will point to missing scripts. For smaller changes, pause one project with `"frozen": true` in [Project settings](/docs/project-settings/), turn off the guard in [The guard](/docs/the-guard/), or remove a plugin in [Plugins](/docs/plugins/).

## Remove Plasma from this computer

Close all running agent sessions first, because Claude Code also writes `~/.claude.json`.

Preview what Plasma will remove without changing any file:

```sh
plasma uninstall
```

```text
plasma uninstall: everything (dry-run: nothing is written; --apply removes)
== claims (~/.plasma/state/owned.json) ==
[...]
   ~/.claude/settings.json -> would remove 26 claim(s)
[...]
   ~/code/shop/.git/info/exclude -> would remove 1 claim(s)
   ~/code/shop/.claude/settings.local.json -> would remove 3 claim(s)
[...]
== made by construction ==
   ~/.claude/skills -> would remove 2 link(s) into plasma's skills/
[...]
   ~/code/shop/.claude/settings.local.json -> would remove 1 guard entry(ies)
== last ==
   ~/.claude/settings.json -> would remove 1 claim(s)
   ~/.plasma/state -> would remove
[...]
```

A *claim* is an entry recorded in `~/.plasma/state/owned.json`. Items under `made by construction` are links, guard hook entries, copies of `AGENT-SYSTEM.md`, and pointer blocks. A *pointer block* is the marked section Plasma writes into a project's `AGENTS.md`.

Pointer blocks exist only in projects where Plasma is allowed to write git-tracked files; see [Your stack](/docs/your-stack/#instructions-for-the-agents-of-every-project). For those projects, the preview also includes these lines:

```text
   ~/code/shop/.gitignore -> would remove 1 claim(s)
   ~/code/shop/.claude/AGENT-SYSTEM.md -> would remove
   ~/code/shop/AGENTS.md -> would remove the pointer block
```

Run the removal in your own terminal; the guard blocks agents from running this command:

```sh
plasma uninstall --apply
```

Plasma removes its claims, links, and `~/.plasma/state`, while keeping your own hooks, permissions, `AGENTS.md` text, and edited values.

Two effects take place immediately:

- Plasma's command guard, secret-file deny rules, and [read scanner](/docs/the-guard/#the-read-scanner) are turned off. Add your own rules in `~/.claude/settings.json` if you still want them.
- Tool servers you had before installing Plasma do not return on their own; see [Connect a tool server](/docs/connect-a-tool-server/#servers-you-added-with-claude-mcp-add) for why they were moved. Find them in `~/.plasma/credentials/user-scope-mcp-servers.json` or `~/.claude.json.bak` before deleting `~/.plasma`, then add them back with `claude mcp add`.

## What stays behind

`plasma uninstall --apply` leaves behind and lists `~/stack`, `~/.plasma/credentials`, `~/.plasma/plugins`, `data`, `logs`, `~/.plasma/engine`, the `plasma` command and `mise` in `~/.local/bin`, the `PATH` entry, Claude Code entries for your Plasma plugins, and older `.bak` files including `~/.claude.json.bak` if it holds your own servers (Plasma deletes `.bak` files that Plasma itself created). Next to each item, Plasma prints the command to remove it.

Two things stay without being listed: files created once in a repository (`.github/`, `lefthook.yml`, `.apex/`) and GitHub rulesets from `plasma guard`.

Omit `~/stack` below if you want to keep your skills.

**This permanently deletes your local secrets, local memory stores, and any unpushed files in `~/stack`.**

```sh
rm -rf ~/.plasma ~/stack
```

```powershell
Remove-Item -Recurse -Force "$HOME\.plasma"
Remove-Item -Recurse -Force "$HOME\stack"
```

## Remove one project

Delete `~/stack/config/projects/notes.claude.json` or add `"frozen": true` to it first. Run `plasma uninstall notes` to preview, then apply:

```sh
plasma uninstall notes --apply
```

```text
[...]
   ~/code/notes/.git/info/exclude -> remove 1 claim(s)
   ~/code/notes/.claude/settings.local.json -> remove 3 claim(s)
== made by construction ==
   ~/code/notes/.claude/settings.local.json -> remove 1 guard entry(ies)
```

Your code stays untouched and `plasma doctor` passes. If `notes` trimmed its skills, it sees every skill in `~/.claude/skills/` again. Files shared with another registered project in the same folder are left alone.

## Remove one integration

Set `"codex": false`, `"agy": false`, or `"consent": false` under `integrations` in `~/stack/config/plasma.json`, then remove its files and re-sync:

```sh
plasma uninstall --integration codex --apply
plasma skills --apply
plasma sync --all --apply
```

Codex and your own settings in its files stay intact.

## If something goes wrong

### You deleted `~/.plasma` before uninstalling

Because `~/.plasma/state/owned.json` is gone, reinstall Plasma without touching `~/stack`, then let Plasma write its managed entries once more so it knows what it owns:

```sh
plasma toolchain --fix
plasma sync --all --apply
```

`plasma toolchain --fix` restores plugins such as Apex; without those plugins installed, their entries in `.claude/` would stay behind. Then run `plasma uninstall --apply` in your own terminal. If it lists a `server` under `Left in place`, that server may hold an old token: run the printed `claude mcp remove` command in that project's folder.

### `~/code/notes is not there: what plasma wrote in it stays on record`

You ran `plasma uninstall notes`, but the project's folder is missing. If the folder was a link or moved elsewhere, recreate the link and run the command again.
