---
title: Update Plasma
description: Update Plasma, your stack, plugins, pinned tools, and online skills, or go back to an earlier version of any part.
---

Nothing in Plasma updates on its own. One command, `plasma update`, moves every part to its newest version, writes the setup of all your projects again, and checks it. If the new version is broken, Plasma returns to the version you had.

## Update everything

See what would move. The next command asks GitHub and `mise` over the network and writes nothing:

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

To be able to go back later, write down what `plasma --version` prints. If your stack is in git, commit it too:

```sh
git -C ~/stack add -A
git -C ~/stack commit -m "before the update"
```

If your stack has a remote, push the commit as well. With an unpushed commit, the update leaves your stack where it is:

```sh
git -C ~/stack push
```

Let work that Apex is building finish first. Plasma asks each plugin whether a run is open and changes nothing while there is one. Apex does not see a run in its first minutes, while it still makes its first checks, nor the last seconds in which it closes a phase, so do not update right after you started a build. Then update; this command downloads the newer versions and writes them into your setup:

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

A *pin* is the exact version written in your stack. Run the `git` commands it prints to keep the new pins.

Open sessions go on working. Restart them to give them the new version.

## What moves

| Part | Where its version lives | Name |
|---|---|---|
| Plasma *engine* | `~/.plasma/engine`, a git clone | `plasma` |
| Your stack | `~/stack`, if it is a git repository with a remote | None |
| Plugins | `~/stack/config/toolchain.json` | `apex` |
| [Tools you pinned](/docs/your-stack/#pin-a-tool) | `~/stack/config/toolchain.json` | `jq` |
| Online skills | `~/stack/config/toolchain.json` | `http:anthropic-skills` |

For your stack, updating means bringing in what you pushed from another computer.

`plasma update` does not update Claude Code, Codex, Antigravity, `mise`, Claude Code plugins, your own skills, or copies from `plasma import`. Use `plasma import SRC --update` for imported copies, and `plasma sync` after editing your own settings; see [Projects and sync](/docs/projects-and-sync/).

## Update one part

With a name, the command shows the newer version and writes only when you add `--apply`:

```sh
plasma update jq
plasma update jq --apply
```

After updating a plugin or `plasma` this way, write the setup of your projects yourself:

```sh
plasma skills --apply
plasma sync --all --apply
plasma doctor
```

## Hold a part back

To keep a tool, online skill, or plugin at its current *pin*, the exact version in your stack, add `"track": "frozen"` and a `"why"` note to its entry in `~/stack/config/toolchain.json`.

## When the new version is broken

Plasma writes the setup and runs `plasma doctor` both before and after the move. If a check that passed before fails afterward, the engine, the plugins, and the stack go back, the failed checks are printed, and the command ends with exit code `1`:

```text
! this update goes back, because of:
[...]
the old version is back, and works as before
```

A problem you had before the update undoes nothing. If `plasma skills` or `plasma sync` failed before and still fails, the last lines name the command to repair and run again. A tool that fails to install undoes nothing; its line says what to do.

## Go back to an earlier version

### A tool or online skill

Restore `config/toolchain.json` and the skill folder from git, then reinstall the pinned version:

```sh
git -C ~/stack restore config/toolchain.json skills/skill-creator
plasma toolchain --fix
plasma skills --apply
```

If you already committed, run `git -C ~/stack checkout COMMIT -- config/toolchain.json` using the earlier commit from `git -C ~/stack log --oneline -- config/toolchain.json`. Freeze the tool afterward so the next update does not move it again.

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

Your Plasma is older than this command. Update it once with the commands it knows:

```sh
plasma update --all --apply
plasma skills --apply
plasma sync --all --apply
plasma doctor
```

### `nothing was updated; run this again when [...]`

The line above it names the project and the reason. There are three:

- **A plugin is working in that project right now.** The line says `a run of plugin NAME is open`. A run that was paused or cut off counts too, until it is resumed to its end or removed. The rest of the line names the commands for that. Finish or drop that work.
- **A plugin gave no answer.** The line says `did not answer whether a run is open` and gives the error. Repair what it names, or run the command `plasma plugin add OWNER/REPO` that stands below it, which installs the plugin's newest version.
- **A project file cannot be read.** Plasma then does not know which plugins the project uses. Repair the file it names.

Then run `plasma update` again.

Not every plugin can report this, and an old version of Apex cannot either. Plasma names those it could not ask and updates all the same, so look for their open work yourself before you update.

### `has files of your own or local edits in the way`

You changed a file that the update also changes. The message names the file and its folder. In `~/.plasma/engine`, drop the edit and update again:

**This throws away your change in that file.**

```sh
git -C ~/.plasma/engine restore FILE
```

In `~/stack`, the other parts are updated all the same. To keep your edit, commit it and follow the next entry.

### `! stack: ~/stack has local commits that its upstream lacks`

Your stack stays as it is and the other parts are updated. Put your commits on top of the incoming ones:

```sh
git -C ~/stack pull --rebase
git -C ~/stack push
```

If git stops at a conflict, see [Move to another computer](/docs/move-to-another-computer/).

### `! stack: [...] no upstream configured`

Your stack is in git but has no remote. This is harmless, and the other parts are updated.

### `! engine: [...] HEAD does not point to a branch`

You checked out an older commit of Plasma. Return with `git -C ~/.plasma/engine checkout master` and update again.
