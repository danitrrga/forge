# Context: 24-one-command-update

## Intent
Updating Plasma takes four commands today, the last of which only shows whether it worked, and there is no way back when it did not. For a person who runs Plasma from the folder they build it in, the engine does not move at all, nor do the plugins linked from their own folders. The owner wants an update that is simple enough to run often, because agents change so fast that a setup of last week can be out of date. "there should be an easier way for us to update our forge and not have that many issues with applying the new changes, because right now it's kind of stuck in a previous version, and I would like to make it much simpler and easier to update."

## What success means
- `plasma update` brings the engine, the plugins, the stack and the pinned tools to their newest version, writes the setup again and checks it. Nothing else has to be typed.
- When the new version is broken, the old one is back and working when the command ends, for the engine and for a plugin, on Windows, Linux and macOS. A test breaks the new version on purpose and finds the old one working.
- While a plugin says that work is running (an Apex run), nothing is touched, and the message says which run it is.
- On a machine where the engine or a plugin is a folder of the person's own, the command says so first, in plain words, and names the script that changes it.
- `plasma update --dry-run` shows what would move and writes nothing.
- A person who builds Plasma can use a clean copy and keep their folder for building, with steps that look first, do it, and can undo it. They still test their own worktree.
- README and guide say one command.

## Decisions
- Two copies, one command, never during a run. Owner: "Yes, build it" (to the coordinator's proposal of these three points). Rejected: an update that runs by itself every day.

## Assumptions
What the command does:
- Plain `plasma update` does the work, because the wish is one easy command; `--dry-run` looks. `--all --apply` is another way to write the same, `--all` alone looks as it does today, `--check` stays. `NAME` moves that one thing and no longer pulls the stack beside it; `plasma update plasma --apply` moves the engine by the same swap, guard trial and question about open runs.
- The engine, the plugins and the stack move together and go back together, because new data can need the new engine. What the pins that arrived ask for is installed before the check, else a stack with a newer pin from another machine would undo a good update.
- Moving the tools to their newest version comes after that and on its own. A tool that does not install, whether its pin arrived or was moved here, is named with what to run and undoes nothing; its pin is not put back by itself (as today).
- What decides that the new version is broken: `skills` or `sync` fails, `doctor` gives no readable result, or a row that `doctor` printed before has more FAILs than before. An old problem does not count (the real machine has 2 today). Reported with their fix and undoing nothing: a row name the old version did not print, `toolchain` (the tools are judged apart) and `pr guard` (it asks GitHub). When it goes back, the FAIL lines that caused it are printed, because the new `doctor` is gone by then.
- When nothing moved, the setup is still written and checked, so a run that was cut off is finished by running the command again. There is then nothing to go back to.
- What could not be asked (no network for one tool) is named and left at its version; it is not a failure of the new version.
- The update writes pins into the stack and never commits there: it says at the end which files to commit and push. So that these do not block the next pull, a stack whose only local changes are fields the update itself writes (version and checksum of an entry it may move in `config/toolchain.json`, and the generated `config/plasma.lock.json`) takes the incoming files and works the pins out again. Any other local change in the way, local commits, or no upstream leaves the stack as it is, named, with the commands to type; that is not a failure either. Going back restores those two files as they were and ends with the tools step on the old pins.
- The first update from today's version still runs today's code, so README and guide say that the old commands are needed once more.

How it stays safe:
- The old program does the going back, and after the move it uses only git, code it already loaded and child programs. The new version runs only as a child program: loading every module first was tried and is not enough.
- The engine does not move by `git pull` but by fetch and then a swap of each changed file (`os.replace`), the same function forwards and backwards. Tried on Windows: a pull with one file held open leaves a half-done engine that `git reset --keep` calls repaired, and the command guard let 5 of 1,492 forbidden commands pass while git rewrote it; with the swap a held file moves nothing and 0 of 3,750 passed. The executable bit and links are kept on Linux and macOS.
- Before the swap, the new command guard is run from the temporary copy as `doctor` runs it: one command refused with the guard's own message (exit 2 alone also means a missing file or a crash) and a harmless one let through. If not, no move. The other hook scripts are only loaded. Compiling alone would miss an import error, and a guard with one lets everything pass. A machine without projects is not blocked by this.
- Going back puts `~/.claude/settings.json` back first when the new version left it unreadable, because an unreadable one makes every Plasma refuse to write.
- `bin/plasma.cmd` ends its run lines so that Windows reads nothing after them (`& call exit /b %%errorlevel%%`, which keeps the exit code), and stays under 990 bytes so that the first update, which starts from the old file, ends well too. A test holds both.
- The update takes a lock of its own against a second update, never `lib.lock`, which its own children take. Git's own variables (`GIT_DIR` and the like) are taken out of what the children see.
- Sessions already open are not closed or waited for: each file they run is always whole, and Claude Code reads changed settings by itself. A session that starts in the second of the swap can load a mix and says so in its start message; the next start is right. The end of the update says that a restart gives open sessions everything.

Open runs:
- With a run open the update stops at once, touches nothing and does not wait: waiting would hold a terminal for hours.
- Plasma asks each plugin through a new optional key of the plugin's own file, `busy`: a command run in the folder of every project on this machine that lists the plugin. It prints one line per open run. Plasma still names no plugin (ADR 0023).
- The message tells an open run from a plugin that did not answer. The second stops the update too: the message names the project, the command's own error, and what repairs it (`plasma plugin add OWNER/REPO` moves a pinned plugin without asking). There is no option to go on without an answer; it is added the day this has blocked somebody. A listed plugin with no `busy` key is named as not asked.
- The Apex half is made in Apex's own project, as a heal there, after this phase's engine has landed: today's engine refuses a plugin with a key it does not know. It is `apex wave list --open` (the runs whose state is `active`, alive or not, because a paused one is resumed with the plugin's code), quick with many runs, each line with how to carry on or drop the run, silent and exit 0 where there are no runs, whatever the state of the project's settings. It has its issue from the start, and the close of this phase says that "never during a run" is not met for Apex until it lands; this phase tests the key with a toy plugin.

Two copies:
- A script for the person, never part of `plasma update`; it looks first, needs `--apply`, has an undo, and is not run on any real machine in this phase. So this phase helps the machine the complaint came from only once its owner has run it; the close hands over the steps.
- No minute without a guard: `sync` replaces the guard entry that another Plasma folder wrote, which also mends a fix that `doctor` names today and that does not work. Only an entry in the exact form Plasma writes, for that same project, with a full path to another Plasma checkout or to one that is gone; a project's own copy of the guard stays. Turned down: `plasma uninstall` from the old folder, because no guard runs in between, frozen projects are not written again and everything in `~/.plasma/state` is lost.
- The script asks about open runs as the update does, clones, points the session-start row at the clean clone, lets that one write everything and set its git hooks, and replaces the launcher in `~/.local/bin`; the undo puts the old launcher back. Frozen projects are not written, so it names them. The trial ends by typing `plasma update --dry-run` through the launcher, after the move and after the undo.
- A stop after any step leaves a machine that works from one of the two folders, and running the script again, or its undo, finishes. The first task is that trial in a toy home.
- Plasma's own project entry, and one below it, are written as `~/...` in the stack before the move, so that they stay on the working folder.
- A plugin linked from inside the working folder is pinned with `plasma plugin add OWNER/REPO`. Links to a folder elsewhere stay as they are, and `plasma update` names them.

Scope:
- Two parts: the update command, and the move to two copies. Each is its own pull request.
- No version manager, no background service, no list of old versions, no commit or push in the stack, no change to how the `claude` program is installed (#511); the last lines of the update do not claim that everything is new.
- Proof on the three systems comes from tests that run in the pull request's checks. `tests/test_update.py` stops itself on Windows today, so the tests of moving and going back must run there, which needs a line in a workflow file: that pull request is critical and the owner merges it.
- The phase of Plasma on a Mac changes `plasma/cli.py`, one line of `plasma/update.py` and both guides: the newer master is merged in before the final review.
- Not UI: lines of text in the form the commands already have.

## Surfaces
security (what runs from the engine's copy includes the command guard and every hook)

## Approved UI
None.

## Research
- `research/two-copies.md`: every place on a machine that names the engine's folder, and what moving it needs.
- `research/update-trials.md`: what really happens when the program that updates is replaced, how to go back, how long the check takes, and how Apex knows its open runs.
- `research/claim-check.md`: each claim of this file against the code, what the change touches, and what an uninstall would lose.
