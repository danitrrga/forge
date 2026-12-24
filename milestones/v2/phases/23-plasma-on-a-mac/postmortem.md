---
{"verdict": "objections", "security_review": true, "round": 1}
---
## Verdict
objections: the plan builds what the owner asked and nothing blocks it, but one measure is false as written, one task cannot be finished on Windows as described, and the guide falls short of its success line. All three are small edits of the plan.

## Findings
- warning C1 asks for something the trial already saw fail: "no file of the home different" after the second run / evidence: runner log of R1, job `install (macos-latest)`, the diff after the second run: `> e3b0c442...  ./.local/state/mise/incomplete-installs/.migrated`, `>>> exit 1 ... files changed by the second run`. The second run is the first to ask an installed mise for its version, and mise then writes its own file. The job without `--toolchain` is that same case; R5 saw no difference because mise had already run there. The trial also left out plasma's logs and state, caches, `Library` and `*.pyc` (`probe/lib.sh`, `sums`), and the plan names none of this / owner: planner / hint: C1 and T5 name the closed list of what is not compared (mise's state folder and that list), so the executor does not widen it alone; everything else in the home stays compared.
- warning T3 cannot end as written on Windows: "the cases use a fake mise" and "done when the suite passes on Linux and Windows" / evidence: `tests/fakebin.py` makes `mise.cmd` on Windows, and `toolchain.tool_run` starts the bare name `mise`. Run here: `shutil.which` finds it, `subprocess.run(["mise", ...])` gives `FileNotFoundError [WinError 2]`, the full path works. `init` starts the step as another process, so it cannot be patched from the test. `test_toolchain.py` and `test_update.py` skip Windows for this reason. The `init` change is the one thing that changes on Windows on purpose / owner: planner / hint: say what each system asserts: the successful install on Linux and macOS; on Windows the line that names the tools, that the step runs before `skills`, that the others still run, exit 1 and the two finishing commands. Changing how `toolchain.py` starts mise is T2's file, not T3's.
- warning the guide gets less than `context.md` asks / evidence: "README and guide have a macOS section" (also in issue 543) and "The README and the guide say the line" that activates mise. T6 gives `docs/agent-guide.md` the recipe line "`install.sh` on Linux and macOS" and three edited sections; no macOS section, and the activation line is not among them. No measure would notice / owner: planner / hint: add both to the guide's bullet in T6, short, pointing at the README for the rest.
- info T6's search can turn red on a correct change / evidence: rule 3 of `AGENTS.md` keeps the failure message in the test's comment, and today's message, `this script is for Linux; on Windows run install.ps1 (macOS is not supported yet)`, matches the search (run: 1 match). T6 may not edit the tests / owner: planner / hint: leave `tests/` and `scripts/dev/` out of the search, or tell T1 and T5 to quote the message only up to "Linux".
- info a comment that T2 makes false has no task / evidence: `checks.yml`, above "the toolchain's Windows cases": the part with a fake mise "is Linux-only". T1 names only the comment on `test_install_scripts.py`, T5 only the one in `full-suites.yml` / owner: planner / hint: add it to T5, which edits the file after T2.

## Criteria
- C1: can come out false, and the control (PATH block removed) is a good one. As written it comes out false on a correct installer: first finding.
- C2: can come out false: a changed checksum, a wrong archive, and the release's own list. Both macOS checksums of the plan match that list (downloaded today).
- C3: can come out false: without T2 and T3 the trial saw exit 1 on both. Its only proof is the nightly started by hand, a step of the lead; the pull request must not be called ready without that run's link.
- C4: can come out false in the tests. The guide's part rests on a reader: third finding. On Windows the `init` part has no proof yet: second finding.
- C5: can come out false. The nightly is green on master today (run 51306563476), so a red one on the branch means something.
- Together they answer the premise "a person with a Mac ends with a working setup", as far as a runner can. What only a real Mac shows is written in `context.md` and goes into the pull request.

## Checked
- Ran T6's search: two lines of `README.md`, one of `install.sh`, as the plan says.
- Every file the tasks name exists, but `scripts/dev/installer_run.py`, which T5 creates. The branch `probe/mac-install` is there.
- `actionlint` 1.7.12, the version CI pins, accepts `macos-26-intel` (exit 0) and refuses an invented label (exit 1): no configuration file is needed.
- Who reads what the plan changes: the pins (`install.sh`, `install.ps1`, `checks.yml`, the test), the macOS `expect` list, `tags.json` and its test, `python_exe()` (`toolchain.py`, `update.py`). All are in the tasks or named as unchanged.
- Open pull requests: 544 and 551 change `cli.py`, 547 and 551 `uninstall.py`, 547 the guide, 545 `ci.yml` and `ci-local`. The merge of the newer master covers them. 551 is not in the research files.
- Runner logs of R1 (`install`, macOS) and R5 (`r5-hooks`, macOS) opened: `--from` exit 0 in 17 s, second run exit 0, as the research says.
- unproven: a Mac where the installer is started from Apple's bare PATH. The trial ran it through `zsh -lic` with Homebrew's line; with the bare PATH it stops for Python, as it should. T5 does not say which shell starts the installer (pointed at a line).
- unproven: `mise activate` in a folder that pins an old Python. The plan says it was reasoned, not run, and so do I (said so).
- unproven: pip run against mise's Python after the install of the same run, T2's new order. R5 saw pip work in a Python of the person's own mise; the new order runs first in the nightly on the branch (read the report).

## Needs from the owner before executing
None. Two choices sit under Assumptions and not under Decisions, so read them at the stop: `init` installs what the stack pins on Linux and Windows too, and it does so without asking when the stack is somebody else's. The pre-mortem asked for your word on both.

## Not found wrong
- Intent: every line of "What success means" has a criterion, and the one decision is kept.
- The pre-mortem's eight objections: each has an answer in the plan, and the replacement for the shims was run on both systems.
- Order: wave 1 has no file in common; `checks.yml` is edited in T1 and then in T5, in different waves. No step of the owner falls between waves.
- Proportion: `not_built` holds the extras nobody asked for. The critical class for the new script follows the catalogue's own rule. Six tasks in one part fits the pre-mortem's size.
- Security: the archive is checked before it is unpacked, the new jobs need only read permission, and the nightly's write token stays in a job without a checkout. The pull request is critical, so the owner merges it.
