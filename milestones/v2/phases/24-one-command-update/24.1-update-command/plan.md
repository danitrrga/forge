---
{
  "size": {"tag": "normal", "parts": 1, "agents": 2},
  "criteria": [
    {"id": "C1", "text": "Plain `plasma update` moves the engine, the plugins, the stack and the tools, writes the setup and checks it. A second run finds nothing to move, still writes and checks, and ends well. `--dry-run` says what would move and writes nothing.", "measure": "`python3 tests/test_update_move.py update` exits 0; its dry-run case compares every file of the toy home, `.git` included, before and after."},
    {"id": "C2", "text": "A new version that is broken is gone when the command ends, the old one works, and the person reads which check failed. This holds for the engine, for a plugin and for a version that cannot even start.", "measure": "`python3 tests/test_update_move.py` exits 0 in `Engine suite` on Linux and in `Portable` on Windows and macOS, the groups `update` and `real` included."},
    {"id": "C3", "text": "An open run stops the update before anything is touched and is named. A plugin that does not answer stops it too, with the project, its error and what repairs it.", "measure": "The open-run cases of the group `update`, with a toy plugin: exit 1, the run's line printed, no file changed. `python3 tests/test_plugins.py` exits 0 with the cases of the key."},
    {"id": "C4", "text": "People and programs beside it are safe: each file is replaced whole, so the command guard refuses all through the move, a person's own edits and commits stay and are named with the commands to type, and `plasma.cmd` ends with the right exit code although it was replaced while it ran.", "measure": "The groups `swap` and `stack` of `tests/test_update_move.py`, and `python3 tests/test_launchers.py` on Windows, exit 0."},
    {"id": "C5", "text": "The code stays small.", "measure": "Baseline: `plasma/` and `bin/` at the merge base, where `plasma/update.py` has 535 lines. `git diff --numstat <merge base>..HEAD -- plasma bin`: the lines added minus the lines removed fail above 350; the estimate is about 285."}
  ],
  "tasks": [
    {
      "id": "T1",
      "part": 1,
      "type": "feature",
      "wave": 1,
      "files": ["plasma/swap.py", "plasma/cli.py", "tests/test_update_move.py", ".github/workflows/checks.yml"],
      "depends_on": [],
      "tests": [
        {"run": "python3 tests/test_update_move.py swap", "measures": "a toy repository moved to a newer commit and back: changed, added and deleted files, the executable bit, CRLF of a .cmd, a held file, a local edit, and a move cut off half way", "red": "with `git merge --ff-only` as the way of moving, on Windows with one file held open: `held file: files that changed = [...], want []`; on every system, going back with `git reset --keep` after a cut-off move: `added file still there = True, want False`"},
        {"run": "python3 tests/test_update_move.py trial", "measures": "the trial of a copy's guard: one that works, one with a missing import, one that crashes on each call, one that is not there, one that lets everything pass", "red": "with exit 2 alone as the proof: `a guard that crashes on each call: accepted = True, want False`"}
      ],
      "size": "big",
      "ui": false
    },
    {
      "id": "T2",
      "part": 1,
      "type": "feature",
      "wave": 1,
      "files": ["plasma/plugins.py", "tests/test_plugins.py"],
      "depends_on": [],
      "tests": [
        {"run": "python3 tests/test_plugins.py", "measures": "the key `busy`: read from a plugin's file, asked in each project that lists the plugin, and its four answers (an open run, nothing, an error, no key); and a pin that is current while the link is on an older install", "red": "on the current code: `unknown manifest key busy`, and `pin current, link old: plugins/toy -> <old>, want <new>`"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T3",
      "part": 1,
      "type": "bug",
      "wave": 2,
      "files": ["bin/plasma.cmd", "tests/test_launchers.py"],
      "depends_on": ["T1"],
      "tests": [
        {"run": "python3 tests/test_launchers.py", "measures": "on Windows: the program run by `plasma.cmd` replaces `plasma.cmd` by a longer file with the real swap; how often the program ran, what was printed and the exit code (0, 1, 2, 77). On every system: the size with CRLF and the end of both run lines", "red": "on the current file: `replaced while it ran: runs = 2, want 1`, and `size with CRLF = 1441, want under 990`; with `& exit /b` as the ending: `exit code = 0, want 77`"}
      ],
      "size": "small",
      "ui": false
    },
    {
      "id": "T4",
      "part": 1,
      "type": "feature",
      "wave": 2,
      "files": ["plasma/update.py", "tests/test_update_move.py", "tests/test_update.py"],
      "depends_on": ["T1"],
      "tests": [
        {"run": "python3 tests/test_update_move.py stack", "measures": "a toy stack whose remote moved: pins not committed, pins committed and not pushed, an archive with a new checksum, a frozen entry edited by hand, another local edit; and `plasma update plasma --apply` with a guard that fails its trial", "red": "on the current code: `pins not committed: stack HEAD = <old>, want <new>` (`Your local changes ... would be overwritten by merge`), and the engine with the bad guard: `engine HEAD = <new>, want <old>`"},
        {"run": "python3 tests/test_update.py", "measures": "`plasma update PLUGIN --apply` moves the plugin and no longer the stack", "red": "on the current code: `stack HEAD moved = True, want False`"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T5",
      "part": 1,
      "type": "feature",
      "wave": 3,
      "files": ["plasma/update.py", "plasma/cli.py", "plasma/toolchain.py", "tests/test_update_move.py", "tests/test_update.py"],
      "depends_on": ["T2", "T4"],
      "tests": [
        {"run": "python3 tests/test_update_move.py update", "measures": "the whole command in a toy home whose engine is a small stand-in program: everything moves; nothing new; each kind of broken version; old and new problems of `doctor`; an open run; no answer; the dry-run; a settings file left unreadable, on a home that counts as the real one; a second update at the same time", "red": "with `settings.json` put back by `lib.write_text`: `StoreRefused`, and the old version is not back; on the current code: `everything moves: engine HEAD = <old>, want <new>`; with the going back taken out: `sync fails in the new version: engine HEAD = <new>, want <old>`"},
        {"run": "python3 tests/test_update_move.py real", "measures": "a copy of the real engine in a toy home, updated by its own command: first to a good version with one tool that moves (a fake `mise` answers), then to one that cannot be imported", "red": "with the lock taken for names of tools too: `good version: the tool's pin = <old>, want <new>`; with `doctor` called in the old program instead of as a child: the broken version is not noticed, `exit code = 0, want 1`"}
      ],
      "size": "big",
      "ui": false,
      "review": "blocking"
    },
    {
      "id": "T6",
      "part": 1,
      "type": "feature",
      "wave": 3,
      "files": ["README.md", "docs/agent-guide.md"],
      "depends_on": ["T4"],
      "tests": [
        {"run": "! git grep -nE 'plasma update --all --apply|git pull --ff-only' -- README.md docs/agent-guide.md", "measures": "that no text still gives the four commands as the way to update, or says that the engine moves by a pull. The sentence about the first update writes the old form as `plasma update --apply --all`, which works the same", "red": "today it lists lines of both files and exits 1"},
        {"run": "python3 tests/test_agent_guide.py", "measures": "that every command and doctor row still has its section", "red": "with the heading `### plasma update` renamed: a FAIL naming `plasma update`"}
      ],
      "size": "small",
      "ui": false
    }
  ],
  "not_built": [
    {"what": "Taking `lib.lock` for the whole update", "why": "Its own children take it, so the update would wait for itself and fail after a minute (tried). A lock of its own keeps two updates apart."},
    {"what": "A record of the update on disk, to go back after a power cut", "why": "Running the command again finishes what was cut off. A machine that was left broken that way would bring it."},
    {"what": "A machine-readable output of `doctor`", "why": "Its lines have a fixed column for the name, and the same names are compared on both sides. A change of that column that hid a broken version would bring it."},
    {"what": "Putting a tool's pin back when the tool does not install", "why": "`context.md` keeps it as today: the tool is named with what to run."},
    {"what": "Trying the worktree and consent guards in the copy beyond loading them", "why": "They need a toy worktree and a switched-on integration. `doctor` tries them right after the move, and a failure there goes back."},
    {"what": "Making `tests/test_update.py` run on Windows", "why": "It drives fake programs as shell scripts. A new file with real git is smaller and runs on the three systems."}
  ],
  "later": []
}
---

## Goal
`plasma update` brings everything to its newest version, checks it, and undoes itself when the new version is broken or stays away when work is running.

## Approach
Wave 1 is the two pieces with no file in common: the swap with the guard's trial, and the question to the plugins. Wave 2 uses the swap: the Windows launcher that is replaced while it runs, and the engine and the stack. Wave 3 is the command and the texts. At most two workers run at once.

**The names all tasks share**
- `plasma/swap.py`: `newest(repo, fetch)` gives `(old, new or None, why or None)`; `move(repo, old, new, trial=None)` gives why it did not move, or None.
- `plasma/plugins.py`: `busy()` gives `(open, unanswered, not_asked)`.
- The forms: `plasma update` and `plasma update --dry-run`. There is no option to go on without a plugin's answer.
- `tests/test_update_move.py` runs all its groups, or the one named: `swap`, `trial`, `stack`, `update`, `real`.

**For all.** Read `AGENTS.md` and `context.md` first; the reasons are in `research/update-trials.md`. Read the code of `origin/master` (b892b490 or newer). Only toy homes built with `tests/sandbox.py`, toy remotes that are folders, no network, never the real home; nothing under `.apex/`. Keep to the estimate of lines: a task that needs clearly more says why in its report. No new mechanism beyond these texts. A plugin is never named in the code. Every failing message comes with the command to type. The whole of `tests/test_update_move.py` should end within about 90 seconds on Windows, and only the group `real` may take more than a few seconds.

### T1: the swap and the guard's trial
About 130 lines added in `plasma/swap.py`, 20 added and 12 removed in `plasma/cli.py`.
- `newest`: the upstream of the current branch. Without `fetch` it asks `git ls-remote` and writes nothing, not even in `.git` (for the dry-run); with it, `git fetch`. `new` is None when there is nothing to take. `why` says: no upstream, local commits, or git's own error.
- `move`, the same function forwards and backwards:
  1. Git writes the wanted version into a folder inside the repository's git folder, so that it is on the same disk: `read-tree` with an index of its own, then `checkout-index -a --prefix`. The folder has one fixed name and is removed before and after. Write each version when it is moved to, not both at the start: Python takes a compiled file for current by the time and size of its source.
  2. `git diff --raw --no-renames` lists what differs. A changed path that is a local edit, or an untracked or ignored file where a new one goes, refuses the move and is named. One that already equals the new version (`git hash-object`) is not an edit: a move that was cut off is finished this way.
  3. `trial`, when given, looks at the folder and may refuse.
  4. Each file that will be replaced or deleted is asked first (`os.rename(p, p)` fails on Windows while someone holds it), with a few seconds of patience, because a running guard holds its file for a moment. Then the deletions, then `os.replace` for each file, then empty folders, and last `git reset -q <new>`, which moves only HEAD and the index. When a file refuses in the middle, the ones already done go back.
- These git commands were tried together in a small repository, with a relative prefix from its root: CRLF of a `.cmd`, added and deleted files, and the comparison by hash came out right. Check the form of the prefix when the git folder is elsewhere.
- Git runs with `lib.git_env`, so that a hook's `GIT_DIR` does not aim it at another repository. Going back may use only git and code that is already loaded: `plasma/swap.py` imports nothing inside its functions.
- The trial, in `plasma/swap.py` too: the copy's `hooks/guard_tool_use.py`, started without a project (it then reads no project's file, so a machine without projects is not blocked), must refuse the command `doctor` uses with its own `BLOCKED` line, one that does not say that it crashed, and let the harmless one through. The other Python files of `hooks/`, tests left out, are only loaded. A guard that is not there is a refusal.
- `plasma/cli.py`: the loop in `guard_problem` that starts the guard with the two commands becomes one function, used by that row and by the trial. What the row accepts does not change; only the trial wants the guard's own message.
- `checks.yml`: the new test file in the list of `portable`, and one line in the comment above it. No other task of this part writes a workflow.
- On Linux and macOS a held file stops nothing, so that case says there that it did not run.

Done when both groups pass on Windows and Linux here, the reds were seen, and `tests/test_doctor.py` still passes.

### T2: the question to the plugins
About 55 lines added, 20 removed.
- `KEYS` gets `busy`. It is checked as `catalogue` is, by the same lines: a command whose first word is a relative path in the plugin.
- `busy()`: for every project that is on this machine and every plugin it lists, frozen projects included, the command runs in the project's folder. Each line it prints is an open run. Any exit but 0, a program that does not start or 30 seconds without an answer is no answer, with the project and the command's own last line. A plugin without the key, or whose file cannot be read, is not asked and is named once.
- `_catalogue` and this share one function that starts a plugin's command; do not write a second.
- `move_pin` is split where it asks for the newest commit, so that the update can learn whether a plugin would move without printing or moving. When the pin is already the newest, `--apply` still makes sure that it is installed and linked (`ensure`): a pin that came with the stack, or an update that went back, can leave the link on an older install.
- The module's text on the keys, and the docstring of `move_pin`.

Done when the suite passes on Linux.

### T3: the launcher on Windows
About 6 lines added and 14 removed in `bin/plasma.cmd`.
- Both run lines end with `& call exit /b %%errorlevel%%`, and still start with `python -P` and `py -3 -P`: another test reads them. The tried table is in `research/update-trials.md`, section 2.
- The file stays under 990 bytes with CRLF, because the first update starts from today's file and Windows goes on reading the new one at the old place. The long comment moves to the docstring of `tests/test_launchers.py`, with one short line left that says where it is and why the size matters.
- The replacing test uses the real `swap.move` in a toy repository.

Done when the suite passes on Windows with every old case, and `tests/test_syspath_shadow.py` and `tests/test_gitattributes.py` still pass.

### T4: the engine and the stack move by the swap
About 75 lines added and 60 removed in `plasma/update.py`; about 95 removed in `tests/test_update.py`, whose cases of the engine and the stack move to the new file.
- `checkout_pull` goes. The engine moves with the guard's trial, the stack without.
- `plasma update PLUGIN --apply` moves that plugin and `plasma update plasma --apply` the engine. Neither touches the stack any more. Each says at the end that `plasma update` writes the setup and checks it. The question about runs comes with T5.
- The stack's rule. When the local changes in the way are only fields the update writes, the two files take the incoming version and the pins are worked out again later. Those fields are:
  - in `config/toolchain.json`, `version` and `options.checksum` of an entry that is not `frozen`, and nothing else in the file;
  - `config/plasma.lock.json`, whole.
  A local change that is not in the way stays and stops nothing, as today.
- Any other change in the way, local commits or no upstream leaves the stack as it is, named, exit code untouched, with the commands to type. For local commits these are `git -C <stack> pull --rebase` and `git -C <stack> push`, and what to type when the rebase stops at the two files. The test runs the printed commands on two pins that differ and ends level with the remote. Do not advise anything that settles other conflicts by itself: it could drop a person's own change.
- When the move is refused after the two files were set aside, their content comes back.

Done when both suites pass on Linux and the new one on Windows too.

### T5: the command
**The owner's step after this part:** he merges its pull request, and part 2 starts then.

About 145 lines added and 45 removed in `plasma/update.py`, 14 added and 8 removed in `plasma/cli.py`.
- Which form does what: plain, `--apply` and `--all --apply` do the work; `--dry-run`, `--all` alone and `NAME` alone look; `--check` stays; `--dry-run` with `--apply` is refused. Entries of the toolchain by `NAME` work as today.
- The order of the work:
  1. Refuse where `may_write` refuses, and take the update's own lock in `~/.plasma/state` without waiting. `plasma update` with names of tools does not take it: step 8 runs that command as a child while the lock is held.
  2. Say first, in plain words, what does not move because it is a folder of the person's own: the engine, and each linked plugin with the command that pins it. Part 2 adds the name of its script.
  3. Ask about runs. An open one: its lines, exit 1. No answer: the project, the command's own error and what repairs it, exit 1. That is the error itself, or `plasma plugin add OWNER/REPO` with the pin's own repository, which moves a pinned plugin without asking. Plugins that were not asked are named and stop nothing.
  4. Find out what would move. An engine that cannot follow stops here, before anything moved.
  5. When something moves: check once with the old version, keep what going back needs (the two commits, the links, the content of the two files of the stack and of `~/.claude/settings.json`), ask about runs again, then move the stack, the plugins and last the engine.
  6. `plasma toolchain --fix` for the pins that arrived. What does not install is named with what to run.
  7. Check, and compare with the check before.
  8. The tools: the new version's own `plasma update <the entries> --apply`, as a child. That code already exists.
  9. The end: what moved, new problems with their fix, the stack's files to commit and push when it is a repository, and that a restart gives open sessions everything. It does not say that all is new.
- The check is `skills --apply`, `sync --apply --all` and `doctor`, each a child (`lib.run` on `bin/plasma`, with git's own variables taken out). It counts the FAIL lines per name, read from the fixed column, and only from lines that start like a result. Its output is shown when it fails.
- The new version is broken when `skills` or `sync` fails and did not before, when `doctor` ends without its `SUMMARY:` line, or when a name it printed before has more FAILs. A name that is new, `toolchain` and `pr guard` are only reported.
- Going back happens in that case, when a move is refused half way, and when the person presses Ctrl+C or the program fails between the first move and the verdict. Order: `settings.json` when `may_write` refuses now (put back with a temporary file and `os.replace`, because `lib`'s own writers refuse on a real home as long as that file is unreadable), the engine, the stack, its two files, the links, then the check with the old version, then `toolchain --fix` on the old pins. The FAIL lines that caused it are printed, then whether the old version is as it was. Exit 1.
- When the engine itself cannot go back because a file is held, stop there and print the commands that finish it.
- After the engine has moved, the old program runs only git, code it already loaded and children. That is why the engine moves last.
- `NAME` of the engine or a plugin asks about runs too, `plasma plugin update` included.
- Exit 0: the setup is written and as good as before. Exit 1: a run is open, there was no answer, it went back, or a tool needs the person.
- `plasma/toolchain.py`: `tool_run` starts `sysutil.which(argv[0]) or argv[0]`, as `_run` in `plasma/plugins.py` does, so that a `mise.cmd` is found on Windows. Only this function changes there: another open pull request changes the same file.
- `plasma/cli.py`: the options and their help, the lines on `update` at the top of the file. The docstring of `plasma/update.py`.
- Tests. The group `update` calls the command in the test's own process with a stand-in engine: a small `bin/plasma` in a toy repository that prints what a `doctor` prints and fails on demand, so each case takes a second or two. The case of the unreadable `settings.json` runs with `sysutil.real_home` answering the toy home, as `tests/test_hook_programs.py` does: without that a toy home lets every write through and the case proves nothing. The group `real` has a copy of the real engine in `~/.plasma/engine` of a toy home and two updates, one after the other: first a good version, with one tool of the toy stack answered by a fake `mise` (`tests/fakebin.py`), which ends 0 with the tool's pin moved by the child of step 8; then the version that cannot be imported, which goes back to the good one. The cases of `tests/test_update.py` that pin plain `plasma update` as a dry-run now use `--dry-run`, and `--apply` without a scope is no longer refused.

Done when all groups pass on Windows and Linux, `tests/test_update.py`, `tests/test_plugins.py` and `tests/test_engine_names_no_apex.py` pass on Linux, and the report says how long each group took.

### T6: the texts
About 45 lines added, 40 removed.
- `README.md`, "Updating Plasma": one command; what it does, in a few sentences; that it goes back by itself; what stops it; `--dry-run`. One sentence says that the first update from an older version still needs the old commands once, ready to copy: `plasma update --apply --all`, `plasma skills --apply`, `plasma sync --apply --all`, `plasma doctor`. The list of commands has the new forms.
- `docs/agent-guide.md`: `### plasma update` with every form, the options, what counts as broken, the exit codes, and what a person does when the stack has local commits; the recipe "Update"; the row of the engine in the table of folders; `busy` in the list of a plugin's keys, with what the command must print.
- Write from the texts above. The options and their names are fixed there, so this task does not wait for the command.
- Say plainly that Apex is asked only once its own version has the key.

Done when the search finds nothing, and `tests/test_agent_guide.py`, `tests/test_instruction_doctor.py` and `tests/test_readme_homes.py` pass.

## Size
Normal, six tasks, the top of the band. Splitting the engine and the stack from the command keeps each change of `plasma/update.py` readable, at the price of a third wave.
