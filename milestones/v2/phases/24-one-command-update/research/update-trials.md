# Update trials: how `plasma update` can replace itself and go back

Engine tried: `74558560`; apex read at `ebfeae9`. Windows 11, git 2.56.1, Python 3.12.10. Toy homes built with the values of `tests/sandbox.py`:
the engine cloned in `~/.plasma/engine`, two projects, a bare "remote" with newer commits.

**Not tried:** Linux (the command guard of the session refuses `wsl`, and it was not gone round), `plasma.cmd` started from PowerShell or typed
in an open cmd window (it was started as a program, which goes through `cmd /c`), a real plugin download, a machine with no network, two updates
at once, an update under a live Apex run. What is said about those comes from reading the code and says so.

## 1. Today's `plasma update --all --apply`

- It pulls the engine and stops there: `engine: pulled 1 commit(s)`. Nothing under the home changed. A dry-run after it said
  `would write ~/.claude/settings.json -> appended PostToolUse hooks/new_gate.py [Write]`. So `sync` is never run, nor `skills` when no tool moved.
- A stack that is a git repository with no upstream makes the whole command exit 1 after the engine has already moved.
- From the code: `lock --apply` runs inside the tools part, before the plugins, the engine and the stack move.

## 2. `plasma.cmd`

**The fault is real.** With a real `git pull` that added 339 bytes at the top of `bin/plasma.cmd`, `plasma.cmd update plasma --apply` ran the
update **twice** and printed `'runs' is not recognized as an internal or external command`. In a sweep of file sizes the program ran twice in most
cases where the file grew; other results were exit 9009 or 255 for a wanted 0, and exit 1 for a wanted 77.

**`... %* & exit /b` is not a fix: it loses the exit code.** Program exits, then what the caller got:

| Run line ends with | 0 | 1 | 2 | 77 | 255 | File replaced under it |
|---|---|---|---|---|---|---|
| `& exit /b` | 0 | **0** | **0** | **0** | **0** | nothing extra runs |
| `& exit /b %errorlevel%` | 0 | **0** | **0** | **0** | **0** | nothing extra runs |
| `& call exit /b %%errorlevel%%` | 0 | 1 | 2 | 77 | 255 | nothing extra runs |

The third form is the fix, on both run lines (`python` and `py`). Arguments arrive the same as today: `a b`, `100%`, `x=1`, `50%% y`, `(z)`,
an empty one, `!x!`. An unquoted `a&b` breaks today and still does.

**The first update, which starts from the old file.** cmd goes on reading the new file at the old place. If the new file ends before that place,
cmd finds the end of the file and stops, with the right exit code. The old run lines end at byte 1077 and 1268. A new `plasma.cmd` without the
long comment is about 650 bytes, and through every older version but the first (a 779-byte file) it gave 0, 1, 2 and 77 correctly, one run each,
nothing printed. So: **move the comment out and keep the file under 990 bytes**, with a test on the size. With the first old version it still fails.

**The launchers are safe.** `~/.local/bin/plasma.cmd` starts the engine's file without `call`, so cmd never comes back to it: replaced while it ran,
0, 1, 2 and 77 survived. The `sh` one uses `exec`: same result. `bin/plasma` is read whole by Python before it starts.

The very first update still runs the **old** Python code: it only pulls. The new behaviour starts with the second one.

## 3. Modules loaded after the pull

- `plasma.cli` loads 32 modules. Not loaded: `hooks`, `ignoreblock`, `marketplace`, `memory`, `publish`, `stack_io`, `sync`, `system_doc`,
  `testgroup`, `tmpscope`, `uninstall` and others of that kind.
- New `hooks.py` that uses a new name of `lib.py`, then `sync` in the same process: `AttributeError: module 'plasma.lib' has no attribute 'NEW_NAME'`.
- **Importing everything first is not enough.** `run_steps` loads `scripts/sync/*.py` from disk at each run. With all modules loaded before,
  a new script on an old `plasma.sync` failed the same way.
- The new version started as its own program worked in both cases. So after the move the old program may only use git, its own loaded code and
  child programs. It should not call `cmd_skills` or `cmd_sync` itself, as `step_skills` does today.

## 4. Going back

**When git finished the pull**, `git reset --keep <old>` works and keeps an unrelated local edit:

| New version breaks | What the new one does | After going back |
|---|---|---|
| every import | every command exits 1; `session-start` exits 0 with a message | `skills`, `sync`, `doctor` exit 0, home identical |
| only `sync` | `sync` exits 1, `doctor` exits 1 | the same |
| one doctor row | `sync` exits 0, `doctor` exits 1 | the same |

**The old `skills --apply` and `sync --apply --all` do undo what the new one wrote.** The new version had added a hook row and the stack a skill;
after going back both were gone. Left over: `~/.claude/settings.json.bak` and its entry in `owned.json`. A new kind of file, which the old engine
does not know, would stay (from the code, not tried).

**When a file is held open (Windows), `git pull` leaves a half-done engine:**

- `error: unable to unlink old 'hooks/guard_tool_use.py': Invalid argument`, exit 1. HEAD stays at the old commit, but other files already have the
  new content and new files are there. Today's update prints `nothing changed` in this case, which is false.
- **`git reset --keep <old>` then exits 0 and repairs nothing.** `git reset --hard` restores the files but leaves the new ones, and the next pull
  refuses because of them (`untracked working tree files would be overwritten`). It would also delete a person's own edits.
- A file held while going back: `reset --keep` exits 128 and leaves a mix; run again with the file free, it still exits 128.
- A running guard is enough to cause this: 1 of 196 `git reset --hard` failed while guards were starting.
- A running script's own file, or a program whose folder is inside the engine, does not block anything.

**Two ways that worked:**

1. *Repair by name.* `git diff --name-status --no-renames <old> <new>`; `git reset -q <old>`; `git checkout <old> -- <changed and deleted files>`;
   delete the added ones. It repaired the half-done pull and kept the unrelated edit. With a file held it fails and says so, and works when run again.
2. *Swap the files.* Git writes both versions in a temporary folder (`read-tree` with its own index, then `checkout-index --prefix`), each file goes
   in with `os.replace`, then `git reset -q <new>`. A held file: `nothing moved`, status clean. A local edit in the way: refused before anything.
   Going back is the same function the other way round. CRLF of `plasma.cmd` kept.

Asking first is cheap: `os.rename(p, p)` on a held file gives error 32 and changes nothing.

## 5. `plasma doctor` before and after

- On the real installation: 74 s and 91 s, exit 1 both times, the same counts: 44 PASS, 11 WARN, 24 SKIP, 2 FAIL (79 results, 44 rows).
  Before and after is about two and a half minutes. In a toy home: 6 s.
- Slowest: `pr guard` 35 s (GitHub), `orca leftovers` 9 s, `framework tags` 6 s, `portable config` 3 s, `worktree guard` 3 s, `command guard` 3 s.
- Network: `pr guard`. With no network or login it is a SKIP, but a GitHub error in the middle makes it a FAIL (from the code). A plugin that is not
  installed also asks GitHub.
- The exit code cannot be the test: it is 1 with an old problem. Compare names. 58 names for 79 results: `integrations` 8, `harness gaps` 10,
  `agents md` 4, `instruction files` 3 repeat. Others carry the project in the name (`guard <project>`).
- A rule that holds: for each name, count the FAILs; more than before is a new problem. Do not compare the text, it has counts in it.
- A detail can have several lines (`orca leftovers` printed JSON). Read only lines that match `^(PASS|WARN|SKIP|FAIL) {2}`.
- No result at all, or no `SUMMARY:` line, is a broken version and not "nothing failed".

## 6. Locks, sessions and the command guard

- `sync --apply` and `skills --apply` take `lib.lock` themselves; a dry-run does not. A program that holds the lock and starts `sync --apply` waits for
  itself: exit 1 after 61 s. So the update must not hold that lock around its children. It needs a lock of its own if two updates must not meet.
- Today's update takes no lock: it pulled while another process held it.
- A session that starts while the lock is held waits 20 s, starts, and says `another plasma sync still holds ...`. It exits 0.
- A session that starts on a broken engine starts, with `plasma session-start could not load plasma (...)`.

**The command guard lets commands pass while its file is being written.** A command it must refuse, with the file in each state:

| `hooks/guard_tool_use.py` | Exit | |
|---|---|---|
| whole | 2 | refused |
| missing | 2 | refused (Python's own "can't open file") |
| empty, half, or without its last two lines | 0 | **passes** |
| syntax or import error | 1 | **passes** |
| whole, `plasma/lib.py` broken | 2 | refused: the guard does not need the engine |

With guards starting all the time while the engine moved between two versions:

| Way of moving | Moves | Guard runs | Passed |
|---|---|---|---|
| `git reset --hard` | 346 | 1,492 | **5** |
| swap with `os.replace` | 202 | 3,750 | 0 |

The window is short, but it is real, and only the swap closes it. A new version whose guard does not load lets everything pass until the update goes
back, so the guard is the first thing to try after the move, or before it on the copy in the temporary folder.

## 7. Apex

**Where the runs are.** `<git common dir>/apex/runs/<run>/state.json`: per repository, shared by its worktrees. Nothing per machine.

| `state` | Pid | Meaning |
|---|---|---|
| `active` | alive, branch lock held | running |
| `active` | dead | paused or killed: workers and worktrees kept, `--resume` carries on |
| `done`, `failed`, `needs-owner` | - | ended |

A paused run prints `needs-owner` but its file still says `active`. So **open = `active`, whatever the pid**. A run killed long ago stays open until
`apex wave remove --run R`; the message should say so. On the real machine: 9 repositories, 90 runs, 1 open.

**What an update under a live run would break** (from the code):

- The plugin: each commit has its own folder and none is deleted, so the running program keeps its files. Its workers call the plugin through the
  link and would get the new version, and a later `--resume` would read an old `state.json` with new code.
- The engine: the run stops itself when git config, the hooks path or a hook file of its repository changes. A repository whose `core.hooksPath` is the
  engine's `githooks/` would see that when an update changes a file there.

**Smallest addition:** `apex wave list --open` in `do_list`: the same lines, only for `state == "active"`, nothing printed when there is none, exit 0.
Plasma runs it once per project that lists the plugin, with the project as the working folder: only Plasma knows the projects, so Apex needs no list
of repositories. Two things to mind:

- Outside a git repository it exits 2. If "cannot answer" counts as busy, a project folder without git would block every update.
- It is slow where there are many runs: 7.5 s for 85, because it starts 223 processes, git for the folder of each run. Reading the 85 files takes 0.1 s.
  Work out the folder once.

**`catalogue` as the model:** `python <plugin>/<first word> <the rest>`, working folder = the project's folder, 30 s limit, git's own variables taken
out, once per project here that lists the plugin.

**A new manifest key: the engine must land first.** With an old engine and a plugin that has the key:

- `unknown manifest key busy (the keys are ...)`: the plugin is refused whole.
- `sync --apply --all` still exits 0 and prints no `!` line, but **takes the plugin's rules out of the project's settings**. The command guard stays.
- `doctor` shows it: FAIL on `plugins`, exit 1.
- Going back to the old commit of the plugin needs no network (its folder is still there); after `sync` the settings were identical.

So an engine that goes back must take the plugins back with it, before the old `sync` runs. A key that starts with `_` is let through by today's engine.

## 8. The stack

`plasma update` leaves `config/toolchain.json` and `config/plasma.lock.json` changed and not committed. Then `git pull --ff-only`:

| The remote | Result |
|---|---|
| changed another file | exit 0, the local changes stay |
| changed the same files | exit 1, `Your local changes to the following files would be overwritten by merge`, nothing touched |
| changed them to the very same content | exit 1, the same |
| moved, and the pins were committed here but not pushed | exit 128, `Not possible to fast-forward` |

With two machines on one stack this happens after the first tool update on each. Either the update pulls the stack **before** it writes pins and says
that the two files are to be committed, or a stack with only those two files changed gets a treatment of its own.

## What this suggests

1. `plasma.cmd`: `& call exit /b %%errorlevel%%`, no long comment, a size test. This has to be in the version before the new command is of use.
2. Order: open runs, `doctor` before, stack, engine and plugins, then the new version as child programs (`skills`, `sync`, `doctor`).
3. Move the engine by the swap, not by `git pull`: `git fetch`, check that the new commit is ahead of the old one, swap.
4. Back: plugins' pins and links, engine by the same swap, stack, then the old version's `skills` and `sync` as child programs, then `doctor`.
5. Land the engine that knows the new key before the Apex that has it.
