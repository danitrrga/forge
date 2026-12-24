---
{
  "size": {"tag": "normal", "parts": 1, "agents": 1},
  "criteria": [
    {"id": "C1", "text": "The client, its command, data, tests, settings, permission rules and key are gone, and `fwx linear` says in one line where issues are now.", "measure": "`lib/fwx/linear.py`, `lib/fwx/commands/linear.py` and `data/linear/` do not exist; `python3 bin/fwx linear list` exits 2 with that line; `forge-plugin.json` has no `setup` and no `env`."},
    {"id": "C2", "text": "Whatever an executor, fixer or resolver reports outside its task is in the part's facts, also when its attempt failed or asked, and shows the GitHub number once the session filed it.", "measure": "`python3 tests/test_wave_report.py`, `python3 tests/test_wave_facts.py` and `python3 tests/test_wave_integrate.py` exit 0."},
    {"id": "C3", "text": "The prompts agree on one filing rule: the session files, after it lists the open issues and has the text checked; private findings go to the private repository and are only counted in public places.", "measure": "A reviewer reads every changed text against `The filing rule` in `../plan.md`: no text tells a worker to file, and no second version of the rule contradicts it."},
    {"id": "C4", "text": "A project that keeps its issues in Linear, a team included, runs every step as before.", "measure": "`python3 tests/test_config.py` loads a file with `linear_project` and `linear`; `python3 tests/test_state_cli.py` makes a team's phase from `VIT-42`, and phases from `42` and `#42`."},
    {"id": "C5", "text": "Labels on pull requests, the close of a phase and the opening of a discuss work as before without the Linear half. The last task and the merge of fwx's pull request 22 are sound, although the installed fwx changed while that task ran: the merge keeps what both sides changed, in the code and in the texts.", "measure": "`python3 tests/test_tags_label.py`, `python3 tests/test_tags_sync.py`, `python3 tests/test_close_record.py` and `python3 tests/test_discuss.py` exit 0. A reviewer reads `git diff 8eb9908..a14b32a` and the commits of T6 with extra care, against pull request 22 and the plan of T6: no change of either side is lost or doubled, above all in `skills/execute/references/executing.md`, `lib/fwx/execute/report.py`, `lib/fwx/execute/review.py` and `lib/fwx/execute/close.py`."}
  ],
  "tasks": [
    {
      "id": "T1",
      "part": 2,
      "type": "feature",
      "wave": 1,
      "files": ["lib/fwx/commands/discuss.py", "lib/fwx/commands/tags.py", "lib/fwx/core/tags.py", "lib/fwx/plan_step.py", "agents/pre-mortem.md", "skills/recap/SKILL.md", "skills/discuss/SKILL.md", "tests/test_discuss.py", "tests/test_tags_sync.py", "tests/test_tags_label.py", "tests/test_plan_cli.py"],
      "depends_on": [],
      "tests": [
        {"run": "python3 tests/test_tags_label.py", "measures": "the labels of a pull request, a severity only raised, and `--issue` refused", "red": "on the current code `tags label --pr 7 --issue 42` is accepted and prints a `linear:` line, want exit 2"},
        {"run": "python3 tests/test_tags_sync.py", "measures": "the labels a repository lacks, on GitHub only", "red": "on the current code the last line still counts `linear not asked`, want GitHub's count alone"},
        {"run": "python3 tests/test_discuss.py", "measures": "the JSON a discuss opens with", "red": "on the current code the key `waiting` is there with `NOT RUN`, want it absent"},
        {"run": "python3 tests/test_plan_cli.py", "measures": "the two commands the pre-mortem's brief names", "red": "on the current code the brief names `fwx linear list --open --json`, want `gh issue list --state open --limit 200`"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T4",
      "part": 2,
      "type": "feature",
      "wave": 2,
      "files": ["lib/fwx/state.py", "lib/fwx/commands/state.py", "lib/fwx/layout.py", "tests/test_state.py", "tests/test_state_cli.py"],
      "depends_on": [],
      "tests": [
        {"run": "python3 tests/test_state_cli.py", "measures": "`fwx phase new auth --issue` with `42`, `#42` and `VIT-42` makes `42-auth`; a taken number and a malformed key are refused and make nothing", "red": "on the current code `42` and `#42` exit 2 with `is not an issue key (LETTERS-NUMBER, as VIT-42)`"}
      ],
      "size": "small",
      "ui": false
    },
    {
      "id": "T2",
      "part": 2,
      "type": "feature",
      "wave": 4,
      "files": ["lib/fwx/execute/report.py", "lib/fwx/execute/facts.py", "lib/fwx/execute/integrate.py", "lib/fwx/execute/brief.py", "lib/fwx/execute/review.py", "tests/test_wave_report.py", "tests/test_wave_facts.py", "tests/test_wave_integrate.py", "tests/test_wave_brief.py", "tests/test_wave_review.py"],
      "depends_on": ["T4"],
      "tests": [
        {"run": "python3 tests/test_wave_report.py", "measures": "the one shape of an item, and that the result of a failed, asking or out-of-scope attempt carries its items", "red": "on the current code an item without `issue` is kept as unreadable (`missing field`), and the result of a scope breach has no `outside`"},
        {"run": "python3 tests/test_wave_facts.py", "measures": "the lines the session reads: items of an attempt that did not merge, and the keys of `filed:` entries", "red": "on the current code a run whose only report failed prints `outside: not run (no executor report)`, and `filed: src/a.py:3 - #42; filed: src/b.py:9 - DTC-7` gives neither item its key"},
        {"run": "python3 tests/test_wave_brief.py", "measures": "what the conflict resolver is told about a defect it sees", "red": "on the current code its brief says `file and report each defect you see`, want it reported in `outside` and nothing filed"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T3",
      "part": 2,
      "type": "feature",
      "wave": 3,
      "files": ["lib/fwx/linear.py", "lib/fwx/commands/linear.py", "data/linear/", "tests/test_linear.py", "tests/test_linear_cli.py", "lib/fwx/config.py", "tests/test_config.py", "lib/fwx/routes.py", "tests/test_cli.py", "forge-plugin.json", "permissions.json", "docs/agent-guide.md"],
      "depends_on": ["T1"],
      "tests": [
        {"run": "python3 tests/test_cli.py", "measures": "`fwx linear` and its old verbs answer with the line that says where issues are", "red": "on the current code `fwx linear list` reaches the client, whose message is about the key"},
        {"run": "python3 tests/test_config.py", "measures": "a file that still holds `linear_project` and a `linear` table loads, whatever the table holds", "red": "on the current code `\"linear\": {\"labels\": 3}` stops with `linear.labels is not a table of neutral name to Linear name`"},
        {"run": "python3 tests/test_agent_guide.py", "measures": "the guide has a section for each command and none for a command that does not exist", "red": "with the routes gone and the section left: `has a section '### fwx linear' for no routes.py object`"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T5",
      "part": 2,
      "type": "feature",
      "wave": 5,
      "files": ["skills/execute/SKILL.md", "skills/execute/references/executing.md", "skills/execute/references/closing.md", "skills/execute/references/part-report.md", "skills/execute/references/factory-return.md", "playbooks/orchestrating.md", "playbooks/principles.md", "templates/phase/report.md", "AGENTS.md"],
      "depends_on": ["T2", "T3"],
      "tests": [
        {"run": "! git grep -niw linear -- skills/execute playbooks templates AGENTS.md", "measures": "that no text the session follows still names Linear", "red": "today it lists lines of eight of these files and exits 1, starting with `playbooks/orchestrating.md`"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T6",
      "part": 2,
      "type": "feature",
      "wave": 6,
      "files": ["agents/executor.md", "agents/reviewer.md", "agents/security-reviewer.md", "skills/factory-issue/SKILL.md", "docs/agent-guide.md", "bin/fwx", "NOTICE", "lib/fwx/commands/wave.py", "lib/fwx/execute/close.py", "lib/fwx/execute/prepare.py", "tests/test_close_record.py", "tests/test_wave_prepare.py"],
      "depends_on": ["T2", "T3"],
      "tests": [
        {"run": "python3 tests/test_close_record.py", "measures": "the close of a phase, and `--issue` refused by it", "red": "on the current code `wave close --phase D --issue 42` is accepted, want the usage line and exit 2"},
        {"run": "! git grep -niE 'fwx linear|LINEAR_API_KEY|linear-forge|Linear (issue|key|project)' -- agents skills/recap skills/discuss skills/factory-issue lib bin data docs NOTICE", "measures": "that no agent text, code or guide still sends anyone to Linear (since the close the guide names `fwx linear` once, in the list of commands that are gone: that one line is expected)", "red": "today it lists lines of these files and exits 1, `agents/executor.md` among them"}
      ],
      "size": "normal",
      "ui": false,
      "review": "blocking"
    }
  ],
  "not_built": [
    {"what": "A permission rule for `gh issue create`", "why": "`permissions.json` takes a rule only after a measured denial, and none was measured. A session that is refused brings it."},
    {"what": "A test that reads the prompts for the filing rule", "why": "It would pin sentences, not behaviour. The reviewer reads them against the plan."}
  ],
  "later": []
}
---

## Goal
Take the tracker client out of fwx without losing a finding: workers report, the facts show everything they saw, and the session files it on GitHub by one rule.

## Approach
Six waves of one task, so that one worker runs at a time. The first three (the commands and texts that read Linear, the phase number, the client) are on the branch already, and a run skips them. Then comes the shape of a finding, then the texts, once the commands they name exist. fwx's pull request 22 changes some of the same files (`report.py`, `integrate.py`, `review.py`, `close.py`, `commands/wave.py`, `agents/executor.md`, the guide): keep each edit small, and leave alone what does not name the tracker or carry the key.

**The step only the owner can do** follows this part: he answers the two lists of `../plan.md` before the pull request merges. T6 blocks on it.

**For all.** This part works in fwx's own repository, and every path is relative to it. The shared names and the filing rule are in `../plan.md`, under `## Approach`: use them as they are. Nothing under `orca/`, `orca-ui/` or `.apex/` is edited. Change only the words that name the tracker, and keep the long paragraphs of the prompts as they are otherwise. On native Windows most of these test files take over a minute and `tests/test_state_cli.py` several: give each run a limit or use WSL, one at a time. The full suite runs on the pull request.

### T1: the commands that read Linear let go of it
- `lib/fwx/commands/tags.py`: `severity` and `SEV` move here from `lib/fwx/linear.py` with their behaviour (case ignored). `tags sync` and `tags label` keep only GitHub; `--issue` leaves `tags label`, its usage and its exit text. The last line of `sync` counts GitHub's labels only.
- `lib/fwx/commands/discuss.py`: `waiting` goes, in the JSON and in the text, with its thread, its groups and its imports.
- `agents/pre-mortem.md` and `lib/fwx/plan_step.py`: `gh issue list --state open --limit 200` in place of the Linear command. When it cannot be read, the line `open issues not read: <what gh printed>` stays.
- `skills/recap/SKILL.md`: the open issues come from the tracker's tool the session has, else `gh issue list`. The words "labelled subset only" go, since the list is whole. `skills/discuss/SKILL.md`: one word.
- `lib/fwx/core/tags.py`: one word of its description, "a Linear issue". The file is part of the review gate: change nothing else in it.

Done when nothing outside `lib/fwx/linear.py`, `lib/fwx/commands/linear.py` and their tests imports the client.

### T2: what an agent sees travels in its report
- `lib/fwx/execute/report.py`: one shape for executor, fixer, resolver and reviewer, `{where, what, fix, size}`. `issue`, `issue_error`, the `who` and `linear` arguments and the key pattern go. An executor's bad item is still kept and marked unreadable; a reviewer's still sends the report back.
- The same file: the result of every report that was read carries `outside`, whatever `next` says. Take the list before a scope breach replaces the report. A report that could not be read carries none.
- `lib/fwx/execute/integrate.py` (`_kept`): count `outside` from every recorded report that has it, not only a merged one. Two attempts that saw the same thing in the same words print one line, as the facts already do.
- `lib/fwx/execute/facts.py`:
  - `outside` is `not run` only when no report was read;
  - both lists take the key from the `filed:` entries, else `not filed`; `no Linear` and the read of `linear_project` go;
  - a `filed:` entry takes the four forms (the pattern of `lib/fwx/state.py`, which T4 wrote, plus `owner/repo#42`), ends at `;` or at the end of the text, and one it cannot read never swallows the next.
- `lib/fwx/execute/brief.py`: `OUTSIDE_IN_MERGE` tells the resolver to file what it sees. It reports it in `outside` and opens no issue. `lib/fwx/execute/review.py`: the call and the comments that name an issue key or Linear.

Done when the facts of a run whose only attempt failed list the item it reported.

### T3: the client goes
- Delete `lib/fwx/linear.py`, `lib/fwx/commands/linear.py`, `data/linear/` and the two test files.
- `lib/fwx/routes.py`: the texts of `tags sync`, `tags label` and `wave close` lose Linear and `--issue`. The `linear` rows go, and with them `LEADING`, `DEFAULTS` and the rows that need a flag, if nothing else uses them. `linear` gets an entry in `GONE`: issues are in the project's own tracker, with `gh issue` where that is GitHub. It answers for the bare word and for every old verb.
- `lib/fwx/config.py`: the `linear_project` and `linear` defaults and the three label functions go. A file that still has the keys loads.
- `forge-plugin.json`: `setup` and `env` go. This is what takes the key out of the sessions at the next sync, and it makes the pull request critical. `permissions.json`: the two `fwx linear` rules go, and no rule replaces them.
- `docs/agent-guide.md`: the section `### fwx linear`, the two keys, the `linear` line of the sample file, the client and its data in the layout, and the sentence that a shared file fills `LINEAR_API_KEY`. `linear_project` in the list of what a shared file may set becomes "accepted and ignored". The other mentions are T6's.

Done when the three tests pass and `python3 bin/fwx --help` lists no `linear`.

### T4: a phase takes a GitHub number
- The one pattern in `lib/fwx/state.py` accepts `42`, `#42` and `VIT-42`; the folder number is the digits at the end. The author row keeps the key as typed.
- The messages of both files name the forms, `42` first: bash and PowerShell read an unquoted `#42` as a comment.
- `lib/fwx/layout.py`: one comment that calls the key a Linear key.
- In `tests/test_state_cli.py`, `42` leaves the list of malformed keys. Keep `VIT-`, `-42` and `VIT-4x` there, and add `#`, `0` and `owner/repo#42`, which `--issue` does not take. A `42` against an existing `42-` folder is refused as `VIT-42` is.

Done when the three forms make the same folder and nothing is made for a refused one.

### T5: the session files
- `skills/execute/SKILL.md`, the `Issues` rule: the filing rule of `../plan.md`, whole, and this is its only copy. Its last sentence: a project whose issues are elsewhere, or that has no GitHub, files as its own instructions say, else the item stays in the report as `not filed`.
- `references/executing.md`: after a run ends `done`, `failed` or `needs-owner`, read the facts' `outside` and `to file` and apply the rule. The `filed:` entry names one of the four forms, and a private item is only counted there, with no place, text or key.
- `references/closing.md`:
  - file from `outside` and the large items of the closing run (`fwx wave --run <R> --json`), before the body is written;
  - in a public repository the body's Outside section counts private items and says nothing else about them, and the project's check reads the body before it is published;
  - `--issue` leaves `wave close`, and "labels the pull request and the issue" becomes the pull request only;
  - a retaken job: the result is posted with `gh issue comment`, and on his yes the issue is closed with `gh issue close` once he has merged, because the keyword does nothing in a pull request into the factory branch.
- `references/part-report.md` and `templates/phase/report.md`: the key as the facts print it, or `not filed`; the report in the chat is whole, the public body is not.
- `references/factory-return.md`: the issue is read with `gh issue view`; the slug is the key in lower case without `#`. The rest stays.
- `playbooks/orchestrating.md`, rules 1 and 5, and `playbooks/principles.md`, rule 12 and its "Enforced by": a worker puts what it does not fix in `outside` and files nothing; the session files. The rule about a tracker that cannot be reached goes.
- `AGENTS.md`, beside rule 8: this repository's issues are on GitHub; the check of a text is forge's `forge lint --issue FILE`, title on the first line, and with no forge at hand the text was not checked; private findings go to the owner's private stack repository. A few lines.

Done when a reader who knows only these files can file one public and one private finding without asking.

### T6: the agents, the close's option and the guide
- `agents/executor.md`, `agents/reviewer.md` and `agents/security-reviewer.md`: the item without `issue`; the executor files nothing, and lists a big defect first in `outside`. Everything else those paragraphs ask stays.
- `lib/fwx/commands/wave.py` and `lib/fwx/execute/close.py`: `--issue` leaves `wave close`, with the parameter it travels in. `"linear"` leaves the run's context here and in `lib/fwx/execute/prepare.py`: nothing reads it.
- `skills/factory-issue/SKILL.md`: the same fields as a body with headings, created with `gh issue create --label factory`; the label is made with `gh label create factory` when the repository lacks it. A run that stopped half way lists the open issues with that label before it creates the rest. Nothing else of the factory changes.
- `docs/agent-guide.md`: what is left: rule 1 of the teams (`42`, or `VIT-42` in another tracker), the pre-mortem's row, `fwx discuss`, `fwx tags`, `wave close`, and the entry about a missing tool. `bin/fwx`: two comments. `NOTICE`: the two lines of the deleted files, and the passage on `recap` if its words changed in T1.

Done when both checks and `python3 tests/test_wave_prepare.py` pass, and `python3 tests/test_agent_guide.py`, `python3 tests/test_skill_descriptions.py` and `python3 tests/test_harness_neutral.py` still do. The last thing the session shows the owner after this task is the step above: his answer to the two lists.
