---
{
  "size": {"tag": "normal", "parts": 1, "agents": 2},
  "criteria": [
    {"id": "C1", "text": "One bots file gives every folder directly below its path the same setup: the command guard, the listed plugin, the deny rules on Plasma's own folders and the file's own permissions. A new folder gets it at its first chat, nobody edits a list, and with ten folders the wait is not noticeably longer than in any project.", "measure": "`python3 tests/test_bots.py session` exits 0: a folder is made after the last sync, the session-start row is read from the toy home's `settings.json` and run as Claude Code runs it (its own program and arguments, the new folder as working directory and as `CLAUDE_PROJECT_DIR`), and the folder's settings file then holds all four. The group also prints the time from the start of the row to the settings file, three runs each on the Windows machine: for an ordinary project of that toy home (the baseline, measured first; a dry-run of one project takes about 2 s there) and for the new folder beside nine others. Not met when the middle value of the new folder is more than 2 s above the baseline's. The test itself does not fail on a time, since CI machines differ."},
    {"id": "C2", "text": "A bots file takes nothing from a project and changes nothing else in the folders: no server, environment, secret, skill choice or common rule arrives, the files the bots' own program keeps there stay byte for byte, and a link or a folder with a project file of its own is left alone and named.", "measure": "`python3 tests/test_bots.py write` exits 0; it compares every file of the folders before and after a sync, and its two planted changes (Plasma's own exemption given to a bots file; the skip of links and other projects' folders taken out) each make it fail."},
    {"id": "C3", "text": "The person who runs Plasma can see that it holds and can take it out: `plasma doctor` says how many folders it looked at and names one whose guard entry is not right, and after each kind of uninstall the folders are as they were.", "measure": "`python3 tests/test_bots.py doctor` and `python3 tests/test_bots.py uninstall` exit 0; the second runs the three cases (the file frozen, the file deleted, everything) and has a planted change that leaves one guard entry behind and must fail."},
    {"id": "C4", "text": "On Windows a project's main checkout names its settings file in `.worktreeinclude`, so Orca and Claude Code copy it into each new worktree before the agent starts. Git shows no change in the project, a file the person wrote keeps its content, and uninstall takes out the one line. Without a bots file that line is all that differs in what Plasma prints.", "measure": "`python3 tests/test_worktree_include.py` exits 0: `git status --porcelain` in the toy repository is empty after the sync, and a project's dry-run with and without the Windows step differs in that one line. `python3 scripts/dev/dryrun_cmp.py --base origin/master --head HEAD` exits 0 (the same check runs in the pull request on Linux). That the copy arrives before the agent starts is proven in `research/trials.md` with these same two files; it is looked at once more on the real machine after the update."},
    {"id": "C5", "text": "`AGENTS.md` states the merge exception in one narrow sentence beside the rule, in a commit that can be reverted alone.", "measure": "`git show --stat` of that commit lists `AGENTS.md` and nothing else, and a reviewer reads the sentence against the second decision of `context.md`."}
  ],
  "tasks": [
    {
      "id": "T1",
      "part": 1,
      "type": "feature",
      "wave": 1,
      "files": ["plasma/lib.py", "plasma/sysutil.py", "plasma/skills.py", "plasma/owned.py", "plasma/sync.py", "plasma/adapters/claude.py", "scripts/sync/sync_system_doc.py", "examples/bots.claude.json", "tests/test_bots.py"],
      "depends_on": [],
      "tests": [
        {"run": "python3 tests/test_bots.py write", "measures": "the engine's example as the bots file of a toy home with two folders, a link, a folder of another project and an empty bots folder: which settings files are written, what they hold, which fields are refused, and that everything else is byte for byte as before", "red": "on the current code: `settings files written = ['bots'], want ['bots/bot-a', 'bots/bot-b']`; with Plasma's own exemption applied to a bots file: `deny rules on Plasma's folders in bot-a = 0, want 2 or more`; with the skip taken out: `the other project's folder was written = True, want False`"},
        {"run": "python3 tests/test_bots.py session", "measures": "the real session-start row of the toy home, run for a folder made after the last sync, and the time until its settings file is there", "red": "on the current code: `settings file of the new folder = missing, want the guard entry, the plugin and the deny rules`"}
      ],
      "size": "big",
      "ui": false
    },
    {
      "id": "T2",
      "part": 1,
      "type": "feature",
      "wave": 1,
      "files": ["AGENTS.md"],
      "depends_on": [],
      "tests": [
        {"run": "git grep -c 'yes to that very pull request' -- AGENTS.md", "measures": "that the sentence stands in the file, once", "red": "before the edit it prints nothing and exits 1; `AGENTS.md:1` is wanted"}
      ],
      "size": "small",
      "ui": false
    },
    {
      "id": "T3",
      "part": 1,
      "type": "feature",
      "wave": 2,
      "files": ["plasma/uninstall.py", "tests/test_bots.py"],
      "depends_on": ["T1"],
      "tests": [
        {"run": "python3 tests/test_bots.py uninstall", "measures": "the folders before a sync and after each of the three uninstalls, one folder with a settings file of its own from before, and one folder deleted since the last sync", "red": "on T1's code: `frozen: guard entries left below = 2, want 0`; as a planted change (the folders below left out of the scope) in every later run, which must print the same line"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T4",
      "part": 1,
      "type": "feature",
      "wave": 2,
      "files": ["plasma/skills.py", "plasma/adapters/claude.py", "plasma/cli.py", "docs/agent-guide.md", "tests/test_worktree_include.py", "tests/test_doctor.py"],
      "depends_on": ["T1"],
      "tests": [
        {"run": "python3 tests/test_worktree_include.py", "measures": "the line in toy repositories: no file yet, a person's own file, one that git tracks, a linked worktree, a project in a subfolder, a bots file, the system switched to another than Windows, and a settings file that only a tracked `.gitignore` hides, copied into a worktree on a commit from before that line; then a second sync, the doctor row and the uninstall", "red": "on the current code: `.worktreeinclude of the main checkout = missing, want ['.claude/settings.local.json']`; without the exclude step: `git status in the worktree on the older commit = ['?? .claude/settings.local.json'], want []`"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T5",
      "part": 1,
      "type": "feature",
      "wave": 3,
      "files": ["plasma/cli.py", "plasma/adapters/claude.py", "plasma/adapters/codex.py", "scripts/sync/memory_doctor.py", "docs/agent-guide.md", "README.md", "tests/test_bots.py", "tests/test_agent_guide.py"],
      "depends_on": ["T1", "T3", "T4"],
      "tests": [
        {"run": "python3 tests/test_bots.py doctor", "measures": "the doctor's rows for a bots file: all folders right, one guard entry edited, one folder with no settings file, no folder at all, the file frozen; and that no other row warns about the bots file", "red": "on the code of the two waves before: `guard bots = FAIL (the settings file of the bots folder itself), want PASS, looked at 2 folder(s)`"},
        {"run": "python3 tests/test_agent_guide.py", "measures": "a new check in this file: the guide has its section on a folder of bots and names the example file", "red": "the new check, without the section: `FAIL: the guide names examples/bots.claude.json`"}
      ],
      "size": "normal",
      "ui": false
    }
  ],
  "not_built": [
    {"what": "A switch or a check in the program for the merge exception", "why": "The bots file is one for all, so a rule there would bind the lead too. The rule stands in `AGENTS.md`. A bot other than the lead that merges a critical pull request would bring a check."},
    {"what": "Writing the folder of the chat that starts before the others, or that one alone", "why": "The run over all folders is the one `plasma sync` does. A time above the limit of the first criterion would bring it."},
    {"what": "Refreshing or removing the copies in worktrees that exist already", "why": "A worker lives for hours and the next worktree has the newest copy. The guide says to remove such worktrees before Plasma's own folder goes away."},
    {"what": "`plasma project add`, `plasma config`, `plasma start` and `plasma metrics` for a bots file", "why": "The file is written once by hand from the example, and its chats start elsewhere. A second person who sets up bots and gets stuck there would bring it."},
    {"what": "The two new test files in the list of the `portable` job", "why": "It would change the workflow file. The suite on Linux runs them on every pull request, `full-suites.yml` on Windows and macOS on demand and every night. A Windows-only break that a night finds too late would bring them in."},
    {"what": "A rule for hidden folders below the bots folder", "why": "A settings file there does no harm and uninstall takes it out. Seeing one that matters would change it."},
    {"what": "Other fields in a bots file (hooks, environment, servers, a plugin that needs a secret or writes about a repository)", "why": "Nothing in the success lines needs them, and each would carry something of a project into every folder. A real setup for all bots that needs one brings that one."}
  ],
  "later": [
    {"what": "The pages of Plasma's website on project files, health checks and uninstalling", "why": "They describe a project and stay true. The guide and the example carry the first use; the pages follow once it has run for a while."},
    {"what": "The comment on `TOP_LEVEL_PATHS` in `scripts/maintenance/prune_worktrees.py`", "why": "It names the worktree guard as the writer of the copied settings file. The behaviour is right; only the comment needs a word."},
    {"what": "Which rights Orca's copy of the settings file has on Windows", "why": "The original is private to the account and the copy lands in the same account's folder. It is worth one look on the real machine."}
  ]
}
---

## Goal
A setup goes to every folder where its agents start. A project's setup reaches its worktrees, and one file for the bots reaches every bot's folder: the command guard, the plugin that is listed, and the rule that nobody there writes into Plasma's own folders. Nobody has to do anything for a new bot, and the same commands show it and take it out again.

## Approach
One part, one branch, one pull request, three waves. The first builds the bots file and, beside it, the sentence in `AGENTS.md`. The second adds uninstall and the worktrees side by side. The third is the doctor and the guide.

**Which decision each task carries out.** The bots' own type of file: T1, T3 and T5. The merge exception: T2, alone in its commit. The plugin on for the bots: the `plugins` field in T1; for the projects nothing is built, they have it. No bot edits Plasma or the stack: the deny rules in T1. Which bot asks before it acts: nothing is built, that is set in Orca.

**One idea in the code.** `lib.setup_folders(prof)` answers "in which folders does this file's setup belong": for a project its own folder, for a bots file the folders directly below. The writer, the doctor and the uninstall go over that answer, so a project is the case with one folder. The disk is the only list.

**Two shapes weighed.** Either the loader turns a bots file into one project for each folder, or the file stays one entry and three places go over its folders. The second: with the first, every reader of the projects (the start menu, the sidebar's lists, the memory check, the pull request guard) would meet ten projects that are none, and each would need a rule.

**Who owns what.** The bots file owns what the setup is, the disk owns which folders there are, the ownership record owns what Plasma wrote. Orca owns the servers of a bot and whether it asks.

**Words, for every task.** Task reports, commits, comments, test comments and the pull request say what is added and what it does. A test's comment quotes the failing line and no more. None of them names a bot, a home path, a private project or a machine, or says what the state was before. The test names are `bot-a`, `bot-b`, `other` and the folder `bots`.

**Tests, for every task.** Written first and seen failing. A toy home from `tests/sandbox.py`, nothing real, a stand-in for `claude`. One file for the bots with a group for each task (`write`, `session`, `uninstall`, `doctor`), run by name or all together. Each file stays under 30 s on Windows: build the toy home once per file, and start a process only where the case is about a command. The planted changes are three and no more: Plasma's own exemption, the skip of links and other projects' folders, and the guard entry that must not stay.

**Output that changes (rule 2 of `AGENTS.md`).** Without a bots file the dry-run is byte-identical, except that on Windows a project whose main checkout lacks the line prints one more: `   would write .worktreeinclude (+.claude/settings.local.json)`. It is gone after the next sync. The pull request quotes it.

### T1: the bots file, and its setup in each folder below
- **The type.** `type` gets its row in `PROJECT_FIELDS` and the one value `bots` in `PROJECT_CHOICES`. `lib.is_bots(prof)` asks it.
- **What it may hold.** `project_error` accepts in a bots file only `type`, `project`, `project_path`, `command_guard`, `plugins`, `permissions`, `frozen` and notes (`_`), and names any other known field with "a bots file may not set it". A list of what is allowed, so that a later field is refused until somebody decides. A listed plugin whose manifest has `settings`, `ignore`, `worktrees` or `env` is refused too: it writes about a repository or needs a secret.
- **No common tables.** `skills.layered` gives a bots file back as it is: no common rules, environment, skills or plugins, and no `extras` row.
- **The folders.** `lib.setup_folders(prof)` returns the folders and those left alone, each with its reason. For a bots file: the real folders directly below, by name; a link or a junction is left alone. The question "is it a link or a junction" goes into `plasma/sysutil.py`; T3 makes `plasma/uninstall.py` use it in place of its own. The rest is one question, "does a session there belong to this bots file", answered by `lib.resolve_project`, which gets the loaded projects as an argument so that they are read once. In `resolve_project`, a folder directly below a bots folder that is itself the top of a repository still belongs to the bots file, so a bot that puts its notes under git keeps its setup. A linked worktree belongs to nobody, as before.
- **The writer.** In `plasma/adapters/claude.py` a bots file has its own short path: for each folder `sync.settings_inputs` and `skills.write_settings_local` with that folder as `project_path`; then `plugins.write` once with the file as it is, for the marketplace; no `~/.claude.json` step. It prints the usual line for each folder, and one line with the count and the folders left alone. No folder yet is a plain line, not an error.
- **The others.** `sync._run` gives a bots file to no other harness, and `sync_system_doc.py` leaves it out of its projects.
- **The deny rules.** `sync.plasma_deny` never takes a bots file for Plasma's own project, whatever its name.
- **A deleted folder.** With `--apply`, the record's claims under a folder below that is not there any more are dropped.
- **Speed.** `owned.claim_ignore_line` asks git nothing where there is no repository: two git calls for each folder cost about 0.4 s on Windows.
- **The example.** `examples/bots.claude.json` with a `_doc`, no plugin named, no server. The test uses it as its bots file and adds the path and a toy plugin. The `_doc` says that a person who builds Plasma in a folder of their own adds an `Edit` deny rule for that folder under `permissions.deny`.

Done when both groups pass on Windows, the three runs of the times are in the report, and these still pass: `tests/test_plasma_write_deny.py`, `tests/test_owned_settings_local.py`, `tests/test_settings_local_ignored.py`, `tests/test_claude_md_excludes.py`, `scripts/sync/test_sync_system_doc.py`.

### T2: the merge exception in `AGENTS.md`
One commit, this file only. Directly after "agents never use the admin bypass (`gh pr merge --admin` is denied)." add, wrapped as the paragraph is, with "yes to that very pull request" on one line:

> One exception: the bot that leads the owner's lanes may merge a critical PR, the bypass included, after the owner's explicit yes to that very pull request, with every other check green and the reviews done. A general or an older yes, or a yes passed on by another agent, does not count.

Nothing else changes: the table, "Agents do not merge", `CONTRIBUTING.md`, `.github/tags.json`, the website and Apex's own texts describe the default, which stays.

Done when the search finds it and `python3 bin/plasma lint --all` is clean.

### T3: uninstall
- `_is_link_or_junction` gives way to T1's function in `plasma/sysutil.py`.
- The project folders of a run (`Scope.ppaths`) come from `lib.setup_folders`: for a bots file its own path and the folders below, for a project as today. That covers the frozen file and the uninstall of everything. With the file deleted the folders come from the record, as they do today.
- A settings file that was there before keeps what the person had in it; one that Plasma made is gone afterwards, its `.bak` too.
- The case of a folder deleted since the last sync ends with exit 0 while the file is there. With the file deleted as well, the run names that folder and exits 1, as it does for a project.

Done when the group and `tests/test_uninstall.py` pass.

### T4: a project's setup in its new worktrees, on Windows
- One function in `plasma/skills.py`, called by the Claude adapter after a project's settings file was written, with the system as an argument (as `sync.tool_deny` has it), so that Linux runs the test too.
- Only where the project's folder is the top of a main checkout: its `.git` is a folder. That leaves out linked worktrees, a project in a subfolder of its repository, and folders without git. A bots file never gets here.
- The line is `.claude/settings.local.json`, that one file and no pattern: a copied `.bak` would keep `plasma prune` from removing the worktree.
- No file yet: Plasma first has git ignore `.worktreeinclude` through the clone's own exclude file, then makes it with the one line. The person's own file, not tracked: the line is added at the end in the file's own line ending, and the file is not hidden from git. A file that git tracks, a link, or one that has the line already: nothing is written.
- When it adds the line, it also makes sure that the settings file is in the clone's exclude file, with the same line the settings writer uses there (`/.claude/settings.local.json*`) and the same claim, also where a `.gitignore` hides the file already. The exclude file counts in every worktree, whatever commit it stands on.
- The line is claimed in the record only when Plasma added it. Uninstall then takes it out with the code that is there, and a file that is left empty goes.
- A row `worktree include` in the doctor, on Windows, a SKIP elsewhere: how many main checkouts it looked at, and a WARN for one without the line. For a tracked file it says which line to add and commit, otherwise `plasma sync --apply NAME`. `plasma doctor NAME` has the row too.
- The guide gets the row's section, a few lines on what is copied and that a copy is never refreshed, and in the uninstall section: remove the worktrees first, since the hooks in a copy start from Plasma's folder.

Done when the file, `tests/test_uninstall.py`, `tests/test_agent_guide.py`, `tests/test_doctor_platform.py` and `tests/test_doctor.py` pass. The last one lists the rows of `plasma doctor NAME` in "a healthy project's rows"; the new row joins that list.

### T5: the doctor for the bots, and the texts
- `guard NAME` and `powershell deny` look at each folder of `lib.setup_folders`. The live guard command and its config are the same for all folders, so they are tried once. A FAIL names the folder; a PASS says how many it looked at. No folder below is a SKIP with `NOT RUN, NOT ARMED`. The words for a project stay as they are.
- `frozen drift` compares each folder below for a frozen bots file.
- The memory row and Codex's trust row leave a bots file out: neither is meant for it. The group runs `plasma doctor` in the toy home and finds no WARN or FAIL that names the bots file in any other row; a row that does is mended in the same way.
- The guide, section 5: what a bots file is, the few fields, what it gives, which folders are left alone, that a bot can have a project file of its own and then has that one alone, and that it is for Claude Code only. That in the first chat of a new folder the hooks follow a few seconds after the start and a plugin loads from the next start. That on Windows Bash is the shell there. How to protect a folder of one's own: the deny rule for the file tools, `harness_paths` in `config/guard/NAME.json` for the shell. The sentence on `harness_paths` says what it stops, a write with the folder's path in the command, and what it does not: `cd` into the folder and then a relative path, or `git commit` there. That on each machine the file is added only after `plasma update` has brought this version. The sentences on the two doctor rows and on uninstall follow.
- `tests/test_agent_guide.py` gets a new check: the guide names `examples/bots.claude.json`. It is written first and seen failing.
- `README.md`: one or two sentences where project files are explained, pointing at the guide and the example.

Done when both groups and `tests/test_instruction_doctor.py`, `tests/test_adapter_codex.py` and `scripts/sync/test_memory_doctor.py` pass, or say NOT RUN where the system lacks something.

### What the pre-mortem raised
- The merge exception as a lasting rule: the owner was shown that it changes the written one and chose it. T2.
- Agents that run now: an existing worktree is not touched; the next one has the setup.
- What the plugin does in a bot's chat, and "the projects he chooses": the plugin's own behaviour stays, and no work is planned for the projects.
- Who writes the documents of a phase: an agent that starts in Plasma's checkout.
- The bot that asks: Orca's setting, by the owner. Nobody has tried it with an automation yet, so he tries one when he sets it.
- Another agent program, and a chat that goes on for ever: the guide names Claude Code, and `research/trials.md` shows the plugin in a resumed chat.

### Gaps filled, for the post-mortem to check
- The list of allowed fields, `hooks` not among them.
- A bot's folder that is a repository counts as the bots', and git is then told to ignore the settings file in that clone.
- Every start of a bot's chat goes over all folders, under the lock that is there today.
- `.worktreeinclude` is made for each project with a main checkout on Windows, also without Orca: Claude Code reads it for its own worktrees.
- The copy in a worktree holds the same values as the original, resolved secrets included. Apex copies the same file for its workers today.

### The lead's own work, not a task
- Before the final review: `gh workflow run full-suites.yml --ref <branch>`, for Windows and macOS.
- The pull request: ready to merge and no further. It is critical, since `plasma/lib.py` is in it. Its text quotes the one line of the dry-run.
- The new text of ADRs 0011, 0016 and 0025 waits in this folder.

### The owner's steps
Both come after the only part, so no task waits for them and none is marked blocking: his yes to this pull request, and the setting of the one bot that asks. After the merge, in this order: the ADRs are published, `plasma update` on the machine, then the pull request in the stack. It holds the bots file with the plugin and the `Edit` deny rule for the building folder, and the `harness_paths` entry for that folder in `config/guard/NAME.json`. An older engine reads the bots file as a project. Then one look at a real new worktree and at `plasma doctor`, and one in a real bot's chat: the guard answers, the plugin is loaded, an edit in the building folder is refused.

## Size
Normal, with five tasks where six fit. One part instead of the two of `premortem.md`: the worktrees are one small task, they share the Claude adapter, the doctor and the guide with the bots, and one pull request needs one review and one yes. If it grows, the first cut is the claims of deleted folders, then the `frozen drift` row.
