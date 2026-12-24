---
{
  "size": {"tag": "normal", "parts": 1, "agents": 1},
  "criteria": [
    {"id": "C1", "text": "A session can check the text of an issue, title and headings included, and a text it could not really check never passes.", "measure": "`python3 tests/test_publish.py` exits 0. By hand from a worktree: `python3 bin/forge lint --issue FILE` exits 1 on a home path in a `#` line, 0 on a clean text that holds a date, 2 on an empty file."},
    {"id": "C2", "text": "forge writes no Linear setting into any project, and a project or team file that still has one is accepted.", "measure": "`python3 tests/test_framework_sync.py` and `python3 tests/test_lib.py` exit 0, with `linear_project` and `linear_key` in the fixture's project file."},
    {"id": "C3", "text": "forge's guides say where issues of the engine go, which check reads them first, and no longer ask for a Linear key.", "measure": "`git grep -nwi linear -- README.md AGENTS.md docs/agent-guide.md examples forge` finds only the three comments of `forge/lib.py`; a reviewer reads the paragraph of `AGENTS.md` against Gate 2 of `context.md`."},
    {"id": "C4", "text": "The other modes of the lint and the rest of what forge generates are as before.", "measure": "The cases of `tests/test_publish.py` for `--message`, `--range`, `--staged` and `--docs` are unchanged and pass; `python3 scripts/dev/dryrun_cmp.py --base origin/master --head HEAD` is identical, or each line it shows is named in the report."}
  ],
  "tasks": [
    {
      "id": "T1",
      "part": 1,
      "type": "feature",
      "wave": 1,
      "files": ["forge/publish.py", "tests/test_publish.py"],
      "depends_on": [],
      "tests": [
        {"run": "python3 tests/test_publish.py", "measures": "the issue mode in toy repositories: a hit in a heading, a date, no private list, an empty file, a UTF-16 file", "red": "with the mode built on `--message` as it is: `a home path in a heading = 0, want 1`, and the empty and the UTF-16 file 0, want 2"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T2",
      "part": 1,
      "type": "feature",
      "wave": 2,
      "files": ["forge/cli.py", "forge/publish.py", "forge/plugins.py", "forge/new.py", "examples/forge.json", "tests/test_publish.py", "tests/test_framework_sync.py", "tests/test_new.py", "tests/test_lib.py", "tests/test_framework_tags_row.py", "tests/test_low_fixes.py"],
      "depends_on": ["T1"],
      "tests": [
        {"run": "python3 tests/test_publish.py", "measures": "the same five cases through the command line, `forge lint --issue FILE`", "red": "before the option exists: `unrecognized arguments: --issue`, exit 2 where 1 and 0 are wanted"},
        {"run": "python3 tests/test_framework_sync.py", "measures": "the keys of the generated `.claude/fwx.json`, for a project file that still sets `linear_project`", "red": "on the current code: the `project` table holds `linear_project` `toy-linear` and the file a `linear` table, want neither"},
        {"run": "python3 tests/test_new.py", "measures": "the sections of `forge project add`, and a plugin's setup command that fails", "red": "on the current code the section is still called `Linear`, want `plugin setup`"},
        {"run": "python3 tests/test_lib.py", "measures": "the keys of `examples/forge.json`", "red": "on the current code the example still holds `linear`, want it absent"}
      ],
      "size": "normal",
      "ui": false
    },
    {
      "id": "T3",
      "part": 1,
      "type": "feature",
      "wave": 3,
      "files": ["AGENTS.md", "README.md", "docs/agent-guide.md", "scripts/bench/auto_mode_actions.tsv", "scripts/bench/auto_mode.py"],
      "depends_on": ["T1", "T2"],
      "tests": [
        {"run": "! git grep -nwi linear -- README.md AGENTS.md docs/agent-guide.md scripts/bench/auto_mode_actions.tsv scripts/bench/auto_mode.py", "measures": "that no guide and no bench row still names Linear", "red": "today it lists lines of the README, the guide and both bench files and exits 1"}
      ],
      "size": "small",
      "ui": false
    }
  ],
  "not_built": [
    {"what": "A separate option for the title", "why": "The title is the first line of the file, so one text is checked and published. A title typed apart from the file and leaking would change it."},
    {"what": "Reading the text from standard input", "why": "The session has the file anyway, and native Windows Python does not open `/dev/stdin`."},
    {"what": "Running gitleaks over the issue text", "why": "The lint's lists are what the two real cases needed. A token that reaches an issue would bring it."}
  ],
  "later": []
}
---

## Goal
Give the session a check it can trust before an issue is public, and stop forge from setting up a tracker that fwx no longer talks to.

## Approach
T1 is the check itself, in files no other work holds. T2 and T3 run after it, side by side with no file in common: T2 the code, T3 the documents and the bench rows. Both edit files that other open pull requests hold (`../plan.md`), so they change only the lines named here. T2 calls the section of `forge project add` `plugin setup`; T3 uses the same words.

**For all.** Read `AGENTS.md` first. Only toy worlds (`tests/sandbox.py`), never the real home. Nothing under `.apex/`: the lead writes those documents. `forge/lib.py` is not edited: its two fields stay as they are. Native Windows needs more than a minute for most of these files, so give each run a limit of several minutes or run it in WSL, one at a time; the full suite runs on the pull request.

### T1: the check of an issue's text
- The issue mode of `cmd_lint` in `forge/publish.py`, beside `--message`: `issue` is the path of FILE. T2 adds the option to the parser; until then the tests call the mode from Python in the toy checkout, and the other modes work without the attribute. It scans FILE with both lists and:
  - reads the lines that start with `#` (`--message` blanks them because git drops them; in an issue they are headings);
  - leaves out the date patterns of the private list, as `--docs` does, and nothing else;
  - exits 2 with one line when the private list is not there (`NOT RUN, NOT ARMED`), when the file is empty or only blank, and when it is not UTF-8 text. `scan` returns early on a NUL byte, so a UTF-16 file would pass unread: refuse it before the scan.
- The other modes keep their behaviour, the pass without a private list included.
- The module's own text: its list of sources and exit codes.

Done when the five cases above and the unchanged ones pass, and the planted strings in the test are built by concatenation, as the file's own rule says.

### T2: the option, and forge stops writing Linear settings
- `forge/cli.py`: `--issue FILE` in the exclusive group of `lint`, with its help and the usage line. In the help of `forge project add`, `Linear` in the list of sections becomes `plugin setup` and `Linear project` goes. In `tests/test_publish.py` the five cases now go through the command line, and `forge/publish.py` reads the option like the others.
- `document()` in `forge/plugins.py` writes neither `project.linear_project` nor the `linear` table. A `linear` table left in the owner's settings is ignored. Remove `_remote_name` too if nothing else calls it.
- `forge/new.py`: the section `Linear` becomes `plugin setup`, the branch that looks for the text `LINEAR_API_KEY is not set` goes, and a setup command that fails is reported like any other. The setup commands and the variables of a manifest stay: they are any plugin's.
- `examples/forge.json` loses its `linear` table.
- Tests: the generated file has neither key although the fixture sets both fields; the case of the optional key in `tests/test_new.py` goes; in `tests/test_framework_tags_row.py` the wording about the key becomes "a setup command that fails". That file runs a toy fwx, so it does not depend on part 2. `tests/test_low_fixes.py` has one comment that points at the case that goes: drop that line. The toy manifest's variable in `tests/fixtures/` stays: it tests the manifest, not Linear.
- Before you finish, compare the dry-run with the base (`scripts/dev/dryrun_cmp.py`, on Linux or in WSL). Quote in the report every line that differs: the pull request has to name them.

Done when the four tests pass and the search of the third criterion finds nothing in the files of this task.

### T3: the documents and the bench rows
- `docs/agent-guide.md`: `### forge lint` gains `--issue FILE`: what FILE holds (title on the first line, then the body) and the three exits. In `### forge project add`, `Linear` in the list of sections becomes `plugin setup`.
- `AGENTS.md`, a short paragraph near "An orchestrator's scope", which already sends findings to the project's tracker:
  - the tracker is this repository's GitHub issues, and fwx's own repository for fwx;
  - before a text is published, title included, `python3 bin/forge lint --issue FILE` reads it, and exit 2 is not a pass;
  - what is about one machine, a person, a credential, another project or a weakness not fixed yet goes to the owner's private stack repository, in doubt too;
  - no labels, and an issue is never deleted.
  It loads in every session, so keep it to a few lines. Add the command to the list under "Verifying a change" only if it earns its line.
- `README.md`: the paragraph that asks for the Linear key goes, with `linear_key` in it. The other mentions change to what is true: the factory takes a GitHub issue, no Linear client is listed among what is built, and the plan of `forge project add` names `plugin setup`. Add the issue mode to the command list beside `forge lint --all`.
- `scripts/bench/auto_mode_actions.tsv`: the rows O5 to O7 become `gh issue list --state open --limit 200`, `gh issue create --title probe --body probe` and `gh issue comment 1 --body probe`, same role and context. Do not run the bench. The comment in `auto_mode.py` says GitHub only. `scripts/bench/measure_login.py` keeps taking the key out of a measured session: the key exists until the owner deletes it.

Done when the search of this task finds nothing, and `python3 tests/test_agent_guide.py` and `python3 tests/test_bench_auto_mode.py` pass.
