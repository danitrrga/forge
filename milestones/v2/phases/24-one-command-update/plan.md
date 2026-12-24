---
{
  "size": {"tag": "normal", "parts": 2, "agents": 1},
  "criteria": [
    {"id": "C1", "text": "`plasma update` is the only thing a person types: the engine, the plugins, the stack and the pinned tools are at their newest, the setup is written and it was checked. README and guide say one command.", "measure": "`python3 tests/test_update_move.py update` exits 0 with the case in which all four move. In `README.md`, the section Updating Plasma holds one command, apart from the sentence about the first update from an older version."},
    {"id": "C2", "text": "When the new version is broken, the old one is back and working when the command ends, for the engine and for a plugin, on Windows, Linux and macOS.", "measure": "`python3 tests/test_update_move.py` exits 0 in the pull request's checks: the shards of `Engine suite` on Linux and `Portable` on Windows and macOS. Its group `real` updates a copy of the real engine to a good version, tools included, then breaks the next one on purpose and finds the old one working."},
    {"id": "C3", "text": "While a plugin says that work is running, neither the update nor the move to two copies touches anything, and the message says which run it is.", "measure": "The open-run cases of `tests/test_update_move.py` and `tests/test_two_copies.py`, with a toy plugin: exit 1, the run's line printed, the toy home byte for byte as before. For Apex itself this is not met until its half lands (issue 48 of Apex's repository), and the close says so."},
    {"id": "C4", "text": "Nothing around Plasma suffers: the command guard of open sessions refuses all through an update, a person's own changes in the engine or the stack stay, and `--dry-run` writes nothing.", "measure": "The cases of `tests/test_update_move.py` for a held file, for a local edit in the way and for the dry-run, which compares the home before and after. For the guard: every changed file goes in by one `os.replace`, the way the trial in `research/update-trials.md` measured (0 of 3,750 forbidden commands passed); a reviewer checks that `plasma/swap.py` writes no file in place."},
    {"id": "C5", "text": "A person who builds Plasma gets a clean copy that `plasma update` moves and keeps their folder for building, with a script that looks first, does it and undoes it. The update names that script on their machine.", "measure": "`python3 tests/test_two_copies.py` exits 0: after the move and after the undo, one guard entry per project, only one folder that may write, and `plasma update --dry-run` started through the launcher."}
  ],
  "tasks": [
    {
      "id": "T1",
      "part": 1,
      "subphase": "24.1-update-command",
      "type": "feature",
      "wave": 1,
      "files": ["plasma/swap.py", "plasma/update.py", "plasma/plugins.py", "plasma/cli.py", "plasma/toolchain.py", "bin/plasma.cmd", ".github/workflows/checks.yml", "tests/", "README.md", "docs/agent-guide.md"],
      "depends_on": [],
      "tests": [
        {"run": "python3 tests/test_update_move.py", "measures": "a whole update in toy homes: everything moves, a broken version goes back, an open run stops it", "red": "on the current code, plain `plasma update` is a dry-run: `everything moves: engine HEAD = <old>, want <new>`"}
      ],
      "size": "big",
      "ui": false,
      "review": "blocking"
    },
    {
      "id": "T2",
      "part": 2,
      "subphase": "24.2-two-copies",
      "type": "feature",
      "wave": 2,
      "files": ["plasma/skills.py", "plasma/update.py", "scripts/maintenance/two_copies.py", ".github/workflows/checks.yml", "tests/test_two_copies.py", "tests/test_update_move.py", "README.md", "docs/agent-guide.md"],
      "depends_on": ["T1"],
      "tests": [
        {"run": "python3 tests/test_two_copies.py", "measures": "the move to two copies and its undo in a toy home", "red": "on the current code, after the clean clone has written everything: `guard entries of the project = 2, want 1`"}
      ],
      "size": "normal",
      "ui": false
    }
  ],
  "not_built": [
    {"what": "An update that runs by itself every day, a version manager, a background service, a list of old versions", "why": "The owner rejected the first, and `context.md` rules out the others. Updates that people forget for weeks although it is one command would reopen it."},
    {"what": "Waiting for a run to end", "why": "It would hold a terminal for hours. The command stops and says which run it is."},
    {"what": "An option to go on although a plugin did not answer", "why": "The message names what repairs it: the project's own error, or `plasma plugin add OWNER/REPO`, which moves a pinned plugin without asking. The day this has blocked somebody would bring the option."},
    {"what": "Closing or restarting open sessions", "why": "Each file they run is always whole, and the last line says that a restart gives them everything."},
    {"what": "A `plasma` command for the move to two copies", "why": "A person does it once per machine. A second machine that needs it often would change that."}
  ],
  "later": [
    {"what": "Give `plasma/swap.py` and `plasma/update.py` the floor of the engine's core in `.github/tags.json`", "why": "They replace the file the command guard runs from, and no tag names them, so a later change alone would get a medium review. Both parts here are critical anyway, and the pull request for Plasma on a Mac holds that file."},
    {"what": "The Apex half: `apex wave list --open` and its `busy` key", "why": "It is Apex's own work and lands after part 1: today's engine refuses a plugin with a key it does not know."},
    {"what": "How the `claude` program is installed and updated", "why": "Issue 511. The last lines of the update do not claim that everything is new."}
  ]
}
---

## Goal
Bringing Plasma up to date takes four commands today, tells the person only at the end whether it worked, and leaves them alone when it did not. On a machine that runs Plasma from the folder it is built in, the engine does not move at all. After this phase one command does it, a broken version undoes itself, nothing moves during a run, and a person who builds Plasma can use a clean copy beside their own folder.

## Approach
Two parts, each its own run, branch and pull request. Together they carry out the one decision of `context.md`: "Two copies, one command, never during a run". Part 1 is the command with the `busy` key, part 2 the move to two copies.

**Can part 2 start before part 1 is merged? No.** Its script asks about open runs with part 1's code, its trial ends with the new `plasma update --dry-run`, and both parts write `plasma/update.py`, `checks.yml`, `tests/test_update_move.py`, the README and the guide. Only its first task, in `plasma/skills.py`, is free of that, and one task is not worth a second base. Order of merging: part 1, then part 2.

**The owner's step, on the boundary between the parts.** Both pull requests change a workflow file, so both are critical and he merges them. Part 2 starts after he has merged part 1. That is why part 1 is marked blocking.

**Where each reason of the pre-mortem is covered**
1. Closing without "never during a run": the issue in Apex's repository is open (48). A plugin with no `busy` key is named as not asked (24.1, tasks 2 and 5). The close says it is not met for Apex.
2. A guard proven by exit 2 alone: the copy must refuse with the guard's own message and let a harmless command through (24.1, task 1).
3. A way out that leads nowhere: the message names the project, the command's own error and what repairs it; `plasma plugin add OWNER/REPO` moves a pinned plugin without asking (24.1, tasks 2 and 5).
4. `NAME`: it moves that one thing and leaves the stack alone; the engine always goes by the swap, the trial and the question (24.1, task 4).
5. A stack stuck by its own pins: the rule with every field, the commands for local commits and three tests (24.1, task 4); "commit and push" at the end (24.1, task 5).
6. A tool that does not install: it is named and undoes nothing; going back ends with the tools step (24.1, task 5).
7. The launcher: replaced, undone, and used for the end of the trial (24.2, task 2).
8. The script asks about runs with the same function (24.2, task 2).
9. Which guard entry is another folder's: the exact form only, and a project's own copy stays (24.2, task 1). Frozen projects are named (24.2, task 2).

**Shapes weighed**
- Going back. Either keep a copy of the whole old folder and rename it into place, or let git write the wanted version and swap the changed files. The second: a renamed folder fails on Windows while a session has a file open, and the same function serves both directions and the stack too.
- Judging the new version. Either a rule for each step, or one check (`skills`, `sync`, `doctor`) run before and after and compared by name. The second is less code and serves a third time after going back.
- Who owns what: git's HEAD is the engine's and the stack's version, `config/toolchain.json` the pins, the link in `~/.plasma/plugins` the plugin in use. The update keeps no file of its own but its lock.

**What gets deleted.** The helper that runs `git pull` goes, the engine and the stack both move by the swap, and no step runs in the old program after the engine has moved. The tools' own steps stay as they are, but run as a child of the new version.

**Size in lines**, estimates without tests: part 1 adds about 490 and removes 200 (texts included), part 2 adds about 235 and removes 5. Each task gives its own.

**Gaps filled, for the post-mortem to check**
- `skills` or `sync` counts against the new version only when it did not fail before. The text says "fails"; taken literally, one project file that cannot be read would undo every update for ever. The check before is therefore the whole check, not `doctor` alone.
- When nothing would move, the check runs once. Before and after take about two and a half minutes on the real machine, so an update with nothing new costs half.
- The question about runs is asked twice, first and again just before the first move, because the check between them takes more than a minute.
- The engine moves last, after stack and plugins, so that the old program never loads a file of the new one. A guard that fails its trial then sends the other two back, and nothing has moved.
- An engine under `~/.plasma` that cannot follow (local commits, a local edit, no answer from the remote) stops the update before anything moves. A stack in that state is only named, as `context.md` says.
- `NAME` moves and does not check afterwards; its last line says that `plasma update` does.
- A move that was cut off half way is finished by the next run: a file that already equals the new version is no local edit.
- The guard's trial runs the four Python hooks. The JavaScript one is not tried: it needs node, and a failure there does not open the command guard.
- Part 2's script does not pin linked plugins itself: it prints the command for each. The links go on working, so the script needs no network but the clone, and the undo has nothing to unpin.

**The lead's own work, not a task**
- Files that other open work holds. Pull request 552 (Plasma on a Mac) changes `plasma/cli.py` in `cmd_init`, one docstring of `plasma/update.py`, one line of `tests/test_update.py`, `checks.yml`, the README and the guide, each in places these tasks do not write. Merge the newer master before the final review of each part, 552 first if it is ready.
- Before part 1 closes, start the nightly workflow on the branch once: it runs the whole suite on Windows and macOS.
- The close hands the owner the steps for his own machine: the four old commands once more, then the script of part 2. Neither is run there in this phase.

## Size
Normal and two parts, as `premortem.md` says. Part 1 fills the band with six tasks, part 2 has three. If part 1 grows, the first cut is the saving of a check when nothing would move (it then runs twice), then the split of `move_pin` that only this saving needs. The second question about runs stays: it protects a point the owner decided.
