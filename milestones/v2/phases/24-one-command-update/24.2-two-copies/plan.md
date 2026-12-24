---
{
  "size": {"tag": "normal", "parts": 1, "agents": 2},
  "criteria": [
    {"id": "C1", "text": "After the move the clean copy is the one the machine runs, `plasma` starts it, every project that is written has one guard entry and it is the clean copy's, and `plasma update` moves it. The person's folder and what is in it are untouched.", "measure": "`python3 tests/test_two_copies.py` exits 0 on Linux, Windows and macOS in the pull request's checks: the case of the whole move ends with `plasma update --dry-run` through the launcher."},
    {"id": "C2", "text": "The undo gives the old state back, the launcher included, and `plasma` runs the person's folder again.", "measure": "The undo case of the same file: `~/.claude/settings.json`, the project's settings and the launcher as before the move, and the dry-run through the launcher once more. It runs with the toy home counting as the account's real one, where Plasma's writers refuse a folder that is not the installed one."},
    {"id": "C3", "text": "No minute without a guard, and no half state: a stop after any step leaves a machine that works from one of the two folders, and running the script again or its undo finishes. A guard that a project keeps for itself is never taken away.", "measure": "The case that stops after each step: exactly one folder may write, and the guard entries in the project's settings name files that exist. The case with a project's own copy of the guard finds it still there."},
    {"id": "C4", "text": "A person knows beforehand what will change and what is left to them: without `--apply` the script only tells, an open run stops it, and frozen projects, linked plugins and the stack's files to commit are named. README and guide have the steps, and the update names the script.", "measure": "The look-only, open-run and naming cases of the same file; `python3 tests/test_update_move.py update` for the line of the update; a reviewer follows the guide's steps against the script's output."}
  ],
  "tasks": [
    {
      "id": "T1",
      "part": 2,
      "type": "bug",
      "wave": 1,
      "files": ["plasma/skills.py", "tests/test_two_copies.py", ".github/workflows/checks.yml"],
      "depends_on": [],
      "tests": [
        {"run": "python3 tests/test_two_copies.py script:move", "measures": "the way of moving, done by hand in a toy home with two copies of the real engine: the session-start row pointed at the clean clone, then its `skills` and `sync`; the guard entries of each project before and after, and the same back again", "red": "on the current code: `guard entries of the project after the clean clone wrote = 2, want 1`, and `doctor`'s row for that project is a FAIL"},
        {"run": "python3 tests/test_two_copies.py entries", "measures": "which entries count as another Plasma folder's: a checkout that exists, one that is gone, one written by another Python, another project's name, extra arguments, a relative path, a project's own copy", "red": "with a match by the script's file name: `a project's own copy: still there = False, want True`; with the first word compared too: `written by another Python: entries = 2, want 1`"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T2",
      "part": 2,
      "type": "feature",
      "wave": 2,
      "files": ["scripts/maintenance/two_copies.py", "tests/test_two_copies.py", "plasma/update.py", "tests/test_update_move.py"],
      "depends_on": ["T1"],
      "tests": [
        {"run": "python3 tests/test_two_copies.py script", "measures": "the script in the same toy home: looking only, the move, a stop after each step, a second run, the undo, an open run, a frozen project", "red": "without the launcher step: `plasma through the launcher runs <the old folder>, want <the clean clone>`; with the row pointed after the writing instead of before: `the clean clone may write = False, want True`; with the undo's row written by the building folder: `StoreRefused`, and the row still names the clean clone"},
        {"run": "python3 tests/test_update_move.py update", "measures": "that the update names the script on a machine whose engine is a person's own folder", "red": "on part 1's code: `the first lines name the script = False, want True`"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T3",
      "part": 2,
      "type": "feature",
      "wave": 2,
      "files": ["README.md", "docs/agent-guide.md"],
      "depends_on": ["T1"],
      "tests": [
        {"run": "git grep -q 'scripts/maintenance/two_copies.py' -- README.md && git grep -q 'two_copies.py --undo' -- docs/agent-guide.md", "measures": "that the README points at the script and the guide gives the way back", "red": "today neither names it: exit 1"}
      ],
      "size": "small",
      "ui": false
    }
  ],
  "not_built": [
    {"what": "`plasma uninstall` from the old folder as the way to switch", "why": "No guard runs in between, frozen projects are not written again, and everything in `~/.plasma/state` is lost."},
    {"what": "The script pinning linked plugins", "why": "The links keep working after the move, and a pin needs GitHub. The script prints the command for each. People who forget it and stay on an old plugin would change that."},
    {"what": "The undo deleting the clean clone or changing the stack back", "why": "The clone does no harm and `~/...` means the same folder in both states."},
    {"what": "Moving the hourly `plasma prune` timer", "why": "The person made it, with their own scheduler. From the old folder it refuses and removes nothing. The guide says to change it."},
    {"what": "Writing frozen projects", "why": "`frozen` means that Plasma writes nothing there. They go on running the old folder's guard, and the script names them."}
  ],
  "later": [
    {"what": "What `AGENTS.md` says about the check that git hooks run from the installed checkout", "why": "They run the copy beside the hook, so with two copies the building folder's. It is a sentence about the commit rules, not about the move."}
  ]
}
---

## Goal
A person who builds Plasma runs a clean copy that `plasma update` keeps new, and keeps their own folder for building, without losing a guard on the way and with a way back.

## Approach
The first task is the trial that `context.md` asks for, in a toy home, together with the one change in `sync` it needs. The script and the texts follow side by side. The part is built on part 1's branch while part 1 waits for its merge, and the owner merges this one too: it changes a workflow file and moves what every hook runs from.

**Two shapes for the switch.** Either `sync` learns to replace the guard entry of another Plasma folder, or the script edits every project's settings itself. The first: `sync` stays the one writer of those files, and it also mends a repair that `doctor` names today and that does not work.

**Who owns what.** The session-start row in `~/.claude/settings.json` says which folder is installed; the script keeps no record of its own beside it. The old launcher is kept as a file beside the new one.

**For all.** Read `AGENTS.md`, `context.md` and `research/two-copies.md` first. The script is never run on a real machine in this phase. Toy homes only, the remote is a folder, no network, nothing under `.apex/`. `may_write` accepts a toy home whose own folder holds the building copy directly (`<home>/plasma`, written `~/plasma`) and the clean one in `<home>/.plasma/engine`, with the projects under that home.

### T1: the trial, and the guard entry of another folder
About 18 lines added and 3 removed in `plasma/skills.py`, one in `checks.yml`.
- `_own_guard` also takes an entry for its own when all of this holds: it has the exact form Plasma writes, on this system, for that same project and that script, its first word left out of the comparison; its path is absolute; and the folder above `hooks/` is a Plasma checkout or does not exist any more. Everything else stays, a project's own copy above all. The first word is the Python that wrote the entry: on Windows a full path, which differs after an upgrade or with a second Python.
- `_runs_plasma_guard` keeps its meaning, because the uninstall and a doctor row use it too.
- The trial does the steps of `context.md` by hand, forwards and back, with real copies of the engine and the fixture projects of `tests/fixtures/config`, one of them frozen. It says how long it took. If a step does not work as written there, stop and report it: the script builds on it.
- The test file goes in the list of `portable` in `checks.yml`.

Done when both groups pass on Windows and Linux, and `tests/test_hook_identity.py`, `tests/test_project_hooks.py` and `tests/test_uninstall.py` still pass.

### T2: the script
About 170 lines, and 3 in `plasma/update.py`.
- It is run from the building folder: `python scripts/maintenance/two_copies.py`, with `--apply` or with `--undo --apply`. Without `--apply` it only tells. It refuses in a linked worktree and when Plasma already runs from another folder than these two.
- First it asks about runs with part 1's function and its messages: an open run or no answer stops it. A plugin that could not be asked is named, and the person is told to check for open work themselves.
- The steps, each one done only when it is not done yet:
  1. In the stack, a `project_path` that starts with `<ROOT>` is written as `~/...`: Plasma's own project and one below it. A building folder outside the home folder stops here, because `~/...` cannot name it.
  2. Clone the building folder's `origin` into `~/.plasma/engine`. A clone of the same origin that is already there is used; anything else there stops the script.
  3. Set that clone's git hooks to its own `githooks/`. `plasma init` is not used for this, since a second run of it exits 1.
  4. Point the session-start row of `~/.claude/settings.json` at the clone, in one write by the script itself. From here on the clone may write and the building folder may not.
  5. The clone's own `skills --apply` and `sync --apply --all`, as children. Until they are done both guards exist as files, so every entry still runs.
  6. The launcher in `~/.local/bin`, as the installers write it: a link on Linux and macOS, `plasma.cmd` and the `sh` file on Windows. Take the text of the latter from the clone's `install.ps1`, so that there is one source. What was there is kept beside it.
- The undo: the row back to the building folder, that folder's `skills` and `sync`, the old launcher back. The first of these is written by the clone's own copy of the script, started as a child with the building folder as its argument: the clone is the installed copy then, and on a real home Plasma's writers refuse everybody else. Going forward, step 4 is written by the building folder, which is still the installed one.
- The end, printed: what is left to the person. That is frozen projects, each linked plugin inside the building folder with its `plasma plugin add OWNER/REPO` (from the plugin's own remote), the stack's files to commit and push, and that open sessions should be restarted. The guide says the rest.
- `plasma/update.py`: the line about an engine in a person's own folder names the script.
- The test runs the steps one by one from a list, so that stopping after each needs no switch in the script. After each stop it looks only at who may write and at the guard entries; one stop is then finished by a second run and one by the undo. The undo's case runs with `sysutil.real_home` answering the toy home, in the clone's copy too: a toy home that is not taken for the real one lets every write through. The end types `plasma update --dry-run` through the launcher, after the move and after the undo.

Done when the group passes on Windows and Linux, `python3 bin/plasma lint --all` is clean, and the report shows the script's output of a look and of a move.

### T3: the texts
About 45 lines added, 2 removed.
- `docs/agent-guide.md`, beside "Work on the engine from a clone": who needs two copies, the look, the move, the undo, and what to type when it stops half way. Then what changes for the building folder afterwards, from section 4 of `research/two-copies.md`: it no longer writes the machine, tests and worktrees work as before, a change reaches the machine by a merge and `plasma update`, and the command guard no longer treats that folder as Plasma's own. How to look for open Apex runs until Apex answers itself. What the script does not list: the instructions of projects that git shows as changed after the move, to commit there, and a `plasma prune` timer, which still names the building folder and has to be pointed at the clean one.
- `README.md`: a few lines under "Updating Plasma" for a person who builds Plasma, pointing at the script and the guide.
- The steps and options are the ones above, so this task does not wait for the script.

Done when the search finds both, and `tests/test_agent_guide.py`, `tests/test_instruction_doctor.py` and `tests/test_readme_homes.py` pass.

## Size
Normal, three tasks: the trial with its one change, the script, the texts. If it grows, the first cut is the closing list, down to frozen projects and linked plugins.
