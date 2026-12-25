---
title: Update Plasma
description: Update Plasma, your stack, plugins, pinned tools, and online skills, or go back to an earlier version of any part.
---

Nothing in Plasma updates on its own. One command, `plasma update`, updates every part to its latest version, writes the setup for all your projects again, and checks it. If the updated version is broken, Plasma reverts to the version you had.

## Update everything

Check what would update. This command queries GitHub and `mise` over the network and writes nothing:

```sh
plasma update --dry-run
```

```text
stack: up to date
jq  1.8.0 -> 1.8.2  latest
1 to update, 0 up to date, 0 skipped, 0 could not be asked
plugin apex: 5f75fd9 -> 93e3645 (danitrrga/apex), would move; pass --apply
engine: up to date
nothing written; `plasma update` does all of it
```

`engine` is Plasma itself. Two parts have a newer version here: the tool `jq` and the plugin Apex.

Note what `plasma --version` prints so you can go back later. If your stack is in git, commit it too:

```sh
git -C ~/stack add -A
git -C ~/stack commit -m "before the update"
```

If your stack has a remote, push the commit as well. When a commit is unpushed, the update leaves your stack as it is:

```sh
git -C ~/stack push
```

Wait for any active Apex build to finish first. Plasma asks each plugin whether a run is open and changes nothing while one is open. Apex does not see a run during its first minutes, while it is still running its initial checks, or during the last seconds while it closes a phase, so do not update right after starting a build. Then update; this command downloads the newer versions and writes them into your setup:

```sh
plasma update
```

```text
[...]
== moving ==
plugin apex: 5f75fd9 -> 93e3645 (danitrrga/apex); [...]
[...]
== the tools ==
jq  1.8.0 -> 1.8.2  latest
[...]
the pins of your stack changed, and the online skills they brought; commit and push them:
    git -C "~/stack" add -- config/toolchain.json config/plasma.lock.json
    git -C "~/stack" commit -m "plasma update" -- config/toolchain.json config/plasma.lock.json
    git -C "~/stack" push
a session that is open gets all of this when you restart it
```

A *pin* is the exact version recorded in your stack. Run the printed `git` commands to keep the updated pins.

Open sessions keep running. Restart them to pick up the updated version.

## What moves

| Part | Where its version lives | Name |
|---|---|---|
| Plasma *engine* | `~/.plasma/engine`, a git clone | `plasma` |
| Your stack | `~/stack`, if it is a git repository with a remote | None |
| Plugins | `~/stack/config/toolchain.json` | `apex` |
| [Tools you pinned](/docs/your-stack/#pin-a-tool) | `~/stack/config/toolchain.json` | `jq` |
| Online skills | `~/stack/config/toolchain.json` | `http:anthropic-skills` |

For your stack, updating pulls in changes you pushed from another computer.

`plasma update` does not update Claude Code, Codex, Antigravity, `mise`, Claude Code plugins, your own skills, or copies from `plasma import`. Use `plasma import SRC --update` for imported copies, and `plasma sync` after editing your own settings; see [Projects and sync](/docs/projects-and-sync/).

## Update one part

When you pass a name, the command shows the newer version and writes only when you add `--apply`:

```sh
plasma update jq
plasma update jq --apply
```

After updating a plugin or `plasma` this way, apply the changes to your projects yourself:

```sh
plasma skills --apply
plasma sync --all --apply
plasma doctor
```

## Hold a part back

To keep a tool, online skill, or plugin at its current *pin*, the exact version in your stack, add `"track": "frozen"` and a `"why"` note to its entry in `~/stack/config/toolchain.json`.

## When the new version is broken

Plasma writes the setup and runs `plasma doctor` both before and after the update. If a check that passed before fails afterward, Plasma reverts the engine, plugins, and stack, prints the failed checks, and exits with code `1`:

```text
! this update goes back, because of:
[...]
the old version is back, and works as before
```

A problem that was already there before the update does not trigger a rollback. If `plasma skills` or `plasma sync` failed before and still fails, the last lines name the command that failed; fix what that command reported and run it again. A tool that fails to install does not trigger a rollback; its output line tells you what to do.

## Go back to an earlier version

### A tool or online skill

Restore `config/toolchain.json` and the skill folder from git, then reinstall the pinned version:

```sh
git -C ~/stack restore config/toolchain.json skills/skill-creator
plasma toolchain --fix
plasma skills --apply
```

If you already committed, run `git -C ~/stack checkout COMMIT -- config/toolchain.json` using the earlier commit from `git -C ~/stack log --oneline -- config/toolchain.json`. Freeze the tool afterward so the next update does not change it again.

### A plugin

Find the earlier 40-character commit with `git -C ~/stack log -p -- config/toolchain.json` and point Plasma at it directly, because restoring `config/toolchain.json` alone leaves the existing link active:

```sh
plasma plugin add danitrrga/apex@5f75fd9d3f4040a44b213ac09aa4bf41bdc8d343
plasma skills --apply
plasma sync --all --apply
```

Freeze the plugin afterward as well.

### Plasma itself

Check out the engine commit you noted with `plasma --version`, then re-sync:

```sh
git -C ~/.plasma/engine checkout 74558560
plasma sync --all --apply
```

Return to the branch with `git -C ~/.plasma/engine checkout master` before updating again later.

## If something goes wrong

### `unrecognized arguments: --dry-run`

Your installed Plasma is older than this command. Update it once with the commands it supports:

```sh
plasma update --all --apply
plasma skills --apply
plasma sync --all --apply
plasma doctor
```

### `nothing was updated; run this again when [...]`

The line above it names the project and the reason. Three things can cause this:

- **A plugin is working in that project right now.** The line says `a run of plugin NAME is open`. A paused or interrupted run counts too, until you resume it to completion or remove it. The rest of the line prints the commands to do that. Finish or drop that work.
- **A plugin did not respond.** The line says `did not answer whether a run is open` and prints the error. Fix the error it reports, or run the `plasma plugin add OWNER/REPO` command printed below it to install the plugin's latest version.
- **A project file cannot be read.** Without it, Plasma cannot tell which plugins the project uses. Fix the file it names.

Then run `plasma update` again.

Not every plugin can report open runs, and older versions of Apex cannot either. Plasma lists any plugins it could not query and continues the update anyway, so check for open work in those plugins yourself before updating.

### `has files of your own or local edits in the way`

You changed a file that the update also changes. The message names the file and its folder. In `~/.plasma/engine`, discard the local edit and update again:

**This throws away your change in that file.**

```sh
git -C ~/.plasma/engine restore FILE
```

In `~/stack`, the other parts still update. To keep your edit, commit it and follow the next entry.

### `! stack: ~/stack has local commits that its upstream lacks`

Your stack stays untouched while the other parts update. Rebase your commits onto the incoming ones:

```sh
git -C ~/stack pull --rebase
git -C ~/stack push
```

If git stops at a conflict, see [Move to another computer](/docs/move-to-another-computer/).

### `! stack: [...] no upstream configured`

Your stack is in git but has no remote. This is harmless, and the other parts still update.

### `! engine: [...] HEAD does not point to a branch`

You checked out an older commit of Plasma. Return with `git -C ~/.plasma/engine checkout master` and update again.
