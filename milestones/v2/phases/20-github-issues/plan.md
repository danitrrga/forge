---
{
  "size": {"tag": "normal", "parts": 2, "agents": 1},
  "criteria": [
    {"id": "C1", "text": "Nobody needs a Linear key, server or command to work on forge or fwx: fwx holds no tracker client, and whoever still types `fwx linear` is told in one line where issues are now.", "measure": "In a checkout of each branch, `git grep -niE 'fwx linear|LINEAR_API_KEY|linear-forge|Linear (issue|key|project)'` outside `tests/` and `.apex/` finds only what the part plans allow. `python3 bin/fwx linear list` exits 2 and says it. Once the move is done, `grep -niw linear .apex/AGENTS.local.md` in the installed checkout, a file git ignores, finds no line that sends anyone to Linear."},
    {"id": "C2", "text": "What an agent sees outside its task reaches the session, also from an attempt that did not merge, and only the session files it.", "measure": "`python3 tests/test_wave_report.py` and `python3 tests/test_wave_facts.py` exit 0 with the case of a failed attempt whose item the facts list; no text for an executor, fixer, resolver or reviewer in `agents/`, `data/` or `lib/` tells it to open an issue."},
    {"id": "C3", "text": "A text with personal data is stopped before it becomes a public issue, a heading included, and a private finding never reaches a public pull request body or a committed `.apex/` file as more than a count.", "measure": "`forge lint --issue FILE` exits 1 on a home path planted in a heading and 2 with no private list; a reviewer reads the filing rule, the closing text and the report template against Gates 1 and 2 of `context.md`."},
    {"id": "C4", "text": "The list of what still reads the Linear key can be trusted when the owner deletes the key on it: it covers every place named under `The lead's own work`, and says for each project outside the phase what it loses and how its findings are filed afterwards.", "measure": "Run before fwx's pull request merges, the search finds a reader planted in a scratch folder given to it as one more place, and the two known ones: the `env` row of fwx's `forge-plugin.json` and `scripts/bench/measure_login.py`. If it misses one, the list is not given. The committed evidence holds counts only: places searched, readers found, projects covered."},
    {"id": "C5", "text": "There is less code than before, counted over the two repositories together.", "measure": "Baseline: the merge base of each branch. `git diff --shortstat <merge base>..HEAD` in both, summed: it fails when the lines added are as many as the lines removed. The research estimates about 3,000 removed and under 300 added."}
  ],
  "tasks": [
    {
      "id": "T1",
      "part": 1,
      "subphase": "20.1-forge-side",
      "type": "feature",
      "wave": 1,
      "files": ["forge/publish.py", "forge/cli.py", "forge/plugins.py", "forge/new.py", "examples/forge.json", "scripts/bench/", "tests/", "AGENTS.md", "README.md", "docs/agent-guide.md"],
      "depends_on": [],
      "tests": [
        {"run": "python3 tests/test_publish.py", "measures": "the issue mode of the lint", "red": "without the mode: `unrecognized arguments: --issue`, exit 2 where 1 is wanted for a home path in a heading"},
        {"run": "python3 tests/test_framework_sync.py", "measures": "what forge writes into `.claude/fwx.json`", "red": "today the file holds `linear_project` `toy-linear` and a `linear` table, and neither is wanted"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T2",
      "part": 2,
      "subphase": "20.2-fwx-side",
      "type": "feature",
      "wave": 2,
      "files": ["lib/fwx/", "data/", "agents/", "playbooks/", "skills/", "templates/phase/report.md", "docs/agent-guide.md", "forge-plugin.json", "permissions.json", "tests/", "AGENTS.md", "NOTICE"],
      "depends_on": ["T1"],
      "tests": [
        {"run": "python3 tests/test_wave_facts.py", "measures": "the items the session gets, and the keys it filed them under", "red": "today an item of a failed attempt is missing from the facts, and `filed: src/a.py:3 - #42; filed: src/b.py:9 - DTC-7` gives neither item its key"},
        {"run": "python3 tests/test_cli.py", "measures": "that `fwx linear` is gone and says so", "red": "today `fwx linear list` reaches the client and complains about the key"}
      ],
      "size": "big",
      "ui": false,
      "review": "blocking"
    }
  ],
  "not_built": [
    {"what": "A `fwx issue` command over `gh`, or a switch that keeps both trackers", "why": "`gh issue` already creates, lists, comments and closes. A step that several projects get wrong with plain `gh` would bring a command back."},
    {"what": "A hook that checks or blocks `gh issue create`", "why": "A word-matching hook has known ways round it and the rule has not been tried. One leak after the rule exists brings it."},
    {"what": "Labels on issues, and creating the severity and area labels in fwx's repository", "why": "No reader needs them on an issue. This is all the phase settles of the older request for one set of tags on issues, plans and pull requests: issues carry none. A list nobody can sort without labels would change it."},
    {"what": "A marker or an id against a repeated issue", "why": "One session files, after it lists the open ones. Repeats that slip through more than once would change it."},
    {"what": "Reading old reports that carry `issue` or `issue_error`", "why": "Such an item is treated as any item with an unknown field: kept and shown for an executor, sent back for a reviewer. Nothing is lost."},
    {"what": "Draft security advisories for weaknesses not fixed yet", "why": "The private repository serves. A report from an outside person would bring them."}
  ],
  "later": [
    {"what": "The comments and the empty-value check of `linear_project` and `linear_key` in `forge/lib.py`", "why": "The fields stay accepted, so nothing breaks. The file is critical and forge's open pull request 512 changes it: a later change of that file rewords them."},
    {"what": "The `setup` and `env` entries of a plugin manifest and the code that serves them in `forge/new.py` and `forge/plugins.py`", "why": "fwx was the only plugin that used them. Deleting them is a decision about what plugins may do, not about the tracker."},
    {"what": "Measure whether Claude Code's auto mode lets the session run `gh issue create`, and add a permission rule if it does not", "why": "fwx adds a rule only after a measured denial. The rows of the bench are ready after part 1; the run costs money and is not needed to land this."},
    {"what": "The deny of `gh issue create` in five project files", "why": "Those projects are not changed here. The list for the owner names them."},
    {"what": "Private vulnerability reporting on the two public repositories", "why": "A repository setting, so the owner's. `CONTRIBUTING.md` of fwx already sends security problems to the maintainers in private without saying how."},
    {"what": "The research of phases 02, 06, 07 and 08, and the architecture drawing under `.apex/research/`", "why": "They were written for Linear. Each is read again when its phase opens, and the docs phase that follows this one redraws the architecture."}
  ]
}
---

## Goal
Issues of forge and fwx are kept in two places today, and one of them needs a key, a server and a client of about 900 lines that nobody outside can see. After this phase each repository's issues are in GitHub beside its code, fwx carries no tracker client, and one session, not every worker, decides what is filed and checks the text before it is public. Projects that stay on Linear keep working; their findings come in the part report.

## Approach
Two parts, one pull request each. Part 1 is forge: the check of an issue's text, and forge stops writing Linear settings. Part 2 is fwx: the client goes, findings travel in reports, and the prompts say who files and where. No decision of the owner is carried out by a task: his two say that the phase runs without him and that the key is his to delete, and both shape the order below.

**The names both parts share**
- `forge lint --issue FILE`. FILE holds the title on its first line, then the body. Exit 0 clean, 1 a hit, 2 it could not check.
- An `outside` item is `{where, what, fix, size}`, the same for every agent.
- The facts end each item with the key it was filed under, else `not filed`.
- A `filed:` entry takes `42`, `#42`, `VIT-42` or `owner/repo#42`; `--issue` takes the first three.

**The filing rule.** Part 2 writes it once, in the `Issues` rule of `skills/execute/SKILL.md`; every other text points there.
1. Only the session files. When a run ends, whatever its state, it reads `outside` and `to file` of the facts and files what it judges real and worth doing. The rest stays a line of the report.
2. It lists the open issues first: `gh issue list --state open --limit 200`.
3. A defect or idea about a public repository goes to that repository. Anything about one machine, a person, a credential, another project or a weakness not fixed yet goes to the private repository that the project's `AGENTS.md` names; with none named, the session tells the owner and files nothing. In doubt, private.
4. It writes title and body to one file, runs the check the project's `AGENTS.md` names on it, and publishes that text with `gh issue create`. A project that names no check: the session says the text was not checked.
5. No label. What waits for a phase says so in its title, `[v2/14]` or `[to place]`.
6. In a public pull request body and in a `filed:` entry a private finding is only counted. The report given in the chat is whole.

**Two shapes for the findings of an attempt that did not merge.** (a) The facts read the report files kept in the run's folder. (b) The recorded result of every report that was read carries its `outside` list, and the facts count them all. (b) is chosen: the recorded calls are already the one source of the facts, and (a) would have to tell reviewers' files from executors'. The run's recorded calls stay the only owner of the items, and the stage row the only owner of a filed key.

**Where each part runs.** fwx is a project of its own, with its own `.claude/fwx.json`, and forge's `project.repos` does not list it. So the plan of part 2 has no `repo`: with one, `fwx wave run` refuses it. The lead makes the branch and worktree in fwx's repository and runs part 2 from there with the full path of `20.2-fwx-side`; fwx's own check of the repository accepted a part folder of forge from that checkout when it was tried. File paths in that plan are relative to fwx's repository.

**The closes.** After its own runs each part is closed on its own pull request: `fwx wave close --phase <full path of the part's folder> --pr <N>`, from the worktree of the part's own repository. Given the part's folder and not the phase's, the reviewer is asked only that part's criteria, with the phase's `context.md` and the security review `postmortem.md` asks for; this was read in the code and tried on the function that builds the review, not with a whole close. Each close writes `research/close-record.json` inside its own part's folder, so neither overwrites the other. The five criteria of this file go to no reviewer: the lead checks them after part 2, with both worktrees at hand, before the owner's step.

**Workers.** The parts run one after the other and every wave has at most two tasks, so there are never more than two executors on the machine.

**Order of the merges, the owner's step.** Nothing waits for him inside the runs. After part 2 he answers the list of the open Linear issues and the list of what still reads the key; the last task of part 2 blocks on that. Until then neither pull request merges. fwx's is critical through `forge-plugin.json`, so it waits by itself, and its body says that it merges after his answer. forge's would merge by itself when green, and the next sync would then take the project name from `fwx linear` while the backlog is still there: the lead puts the `review` label on it before the close. After his answer forge's merges first, because fwx's `AGENTS.md` names its check, and fwx's right after.

**The lead's own work, not a task.**
- The list of the open Linear issues, made with `fwx linear list --open --json` as late as possible and before fwx's merge. The text of each issue to publish goes through `forge lint --issue`, which works from part 1's worktree.
- The list of what still reads the Linear key, made before the same merge. The lead searches for the variable's name and for any other secret name a `linear_key` field gives, never for a value and never in the credentials store, in:
  - every project file and its `env`, and the shared files of the projects;
  - the server registry;
  - skills, scripts and hooks, of the stack and of each project;
  - the generated settings of each project on the machine;
  - CI workflows and the names of the CI secrets;
  - the code of forge and fwx;
  - the user's shell environment and profile, by name only.
  A place that could not be read is said as not looked at. At the top of what the owner answers, each project outside the phase has one line: what it loses, and how its findings are filed afterwards, read from its own instructions.
- Both lists go to the owner directly and are never saved under `.apex/`.
- When the move is done, on the machine and in no pull request: the Linear line of `.apex/AGENTS.local.md`, which every session of the installed checkout loads, and the agent memory notes that send work to Linear.
- The stack's pull request (`config/AGENT-SYSTEM.md`).
- `.apex/` in forge's pull request, since executors may not write there: a new ADR that replaces 0013 and keeps "an issue is never deleted"; the clause about Linear in ADR 0014; the Issues line of `project.md`; `durable/command-guard-design.md`, which says that every guarded project denies `gh issue create` and that issues go in Linear, and neither holds; the framework section of `durable/config-architecture.md`.
- The label `dryrun-change` and the changed lines in the body of forge's pull request, if the dry-run comparison shows any.

**Files other open work holds**, as checked when this was amended. A run does not stop between its waves, so before each close the lead brings the default branch into the part's branch and resolves what conflicts.
- Part 1: `forge/cli.py` (pull requests 515, 517, 518), `docs/agent-guide.md` (512, 515, 516, 517, 518), `README.md` (517), `AGENTS.md` (518), `forge/new.py` (516, 518), `forge/plugins.py` and `examples/forge.json` (512), and some of the tests. `forge/publish.py` is free. So the first wave is the lint alone, the shared files come in the second as small edits, and forge's pull request merges after all of these.
- Part 2 starts once the branches of the other work in fwx are open pull requests: `fix/heal01-fixer-briefs` (`brief.py`, `integrate.py`, `facts.py`, `prepare.py`), `fix/heal01-fix-loop` (`integrate.py`, `close.py`) and `fix/dead-code-and-arm` (`config.py`, `routes.py`, `commands/wave.py`, `close.py`, `prepare.py`, `review.py`, `agents/executor.md`). All three change the guide. The first wave holds only free files; `report.py` and `data/executor-brief.md` are free too, but they change shape together with `facts.py`, `review.py` and `brief.py`, so they wait for the second. `facts.py` gains a reader of the kept reports in the first of those branches: keep it.
- fwx's pull request 18 changes `routes.py`, `commands/wave.py`, the guide, `NOTICE` and `AGENTS.md`. Nobody waits for it. Nothing under `orca/` or `orca-ui/` is edited.

**The paused factory stays.** Only what depends on Linear changes in its skill, its return and the README.

**Gaps filled, for the post-mortem to check**
- The issue mode also refuses an empty file and one that is not UTF-8 text. Windows PowerShell 5.1 writes UTF-16 with `>`, and the lint today skips a file with a NUL byte and passes it.
- The text check also reads the body of a public pull request. `context.md` names the leak and gives the check to issues only.
- `fwx wave close --issue` goes with the Linear half of `fwx tags label`: nothing is left for it to do.
- An issue of a retaken factory job is closed by hand after the merge, because GitHub ignores `Fixes #N` in a pull request that does not target the default branch.
- `fwx linear` answers with one line instead of an unknown command, because twelve projects have prompts or habits that may still type it.
- `ui` is false everywhere: no screen is touched.

## Size
normal and 2 parts, as `premortem.md` says. Part 1 has three tasks and part 2 has six, at the edge of the band. The first thing to cut if it grows is the `--issue` half of Gate 3, which is a task of its own in part 2.
