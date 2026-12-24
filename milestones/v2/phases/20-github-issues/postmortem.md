---
{"verdict": "objections", "security_review": true, "round": 1}
---
## Verdict
objections: the plan builds what the owner asked, in the small form he was shown, and its predicted failures are real. Four things around the code need a line before it starts: the list of what reads the key has no method and no criterion, one instruction file keeps saying Linear, the two closes are not described, and the list of files other work holds is out of date.

## Findings
- warning the list of what still reads the Linear key can be missing or wrong with every criterion met / evidence: it is the second decision of `context.md` ("a checked list of everything that still reads it, in every project with fwx, forge or a Linear server"), and the third assumption adds "for each project how its findings are filed afterwards". plan.md gives one method for both lists, `fwx linear list --open --json`, which prints issues and cannot find a reader of a key. None of the 14 criteria names either list, and the filing per project is not in the plan. The owner deletes the key on the strength of this list / owner: planner / hint: say where the lead looks (project files, server registry, skills, scripts, generated settings, CI secrets), add the filing per project, and add a criterion that a planted or known reader is found; the measure holds counts only, since the list stays out of `.apex/`
- warning forge sessions will still be told to file in Linear / evidence: `.apex/AGENTS.local.md` line 15 says "Issues are tracked in Linear (ADR 0013)" and points at `linear-forge` and `fwx linear`; `AGENTS.md` includes it, so it loads in every session of the installed checkout, beside the new paragraph that says GitHub. `research/context-whole-project.md` lists it as "Must change", with the machine's agent memory notes that say the same. The lead's list in plan.md names neither. The file is git-ignored and phase C1 leaves out `.apex/`, so no search would show it / owner: planner / hint: add that line, and the memory notes, to the lead's own work, changed when the move is done; add the file by name to C1's search
- warning the plan does not say how each pull request is closed, and a close on the phase folder judges both parts / evidence: `review._context` on this phase folder, run read-only, returns 14 criteria: C1 to C5, 20.1/C1 to C4 and 20.2/C1 to C5. The reviewer must answer each one, and a `no` is also a finding (`agents/reviewer.md`), so the review of forge's branch would be asked whether fwx's client is gone. With no `repo` in the part plans, the skill's "once per distinct repository" does not apply either. Both closes also write the same `research/close-record.json` / owner: planner / hint: one line under "Where each part runs": from which worktree, with which folder and after which part each close runs, and that the reviewer is given both worktrees if it is the phase folder
- warning the list of files other work touches is out of date / evidence: plan.md says the open heals have "no branch yet" and names only pull requests 512 and 18. In fwx, `fix/dead-code-and-arm` has commits in `commands/wave.py`, `close.py`, `prepare.py`, `review.py`, `routes.py`, `config.py`, `agents/executor.md` and the guide; `fix/heal01-fix-loop` in `integrate.py`, `close.py` and two test files of T2; a third worktree has uncommitted edits in `brief.py`, `integrate.py` and `prepare.py`. In forge, pull requests 516 and 517 and the branch `chore/delete-unused` change `forge/new.py`, `forge/cli.py`, `tests/test_new.py`, `tests/test_framework_sync.py`, `tests/test_framework_ignore_block.py`, `README.md`, `AGENTS.md` or the guide / owner: planner / hint: refresh the list, and say which of these land before each part starts; most are small and nearly done
- info 20.1 C3 describes a result its command cannot give / evidence: `git grep -nwi linear` does not match `linear_project` or `linear_key` (the underscore is a word character). What stays in `forge/lib.py`, which no task may edit, is three comments, lines 429, 432 and 652 / owner: planner / hint: write "finds only the three comments of `forge/lib.py`"
- info one comment points at a test case that T2 removes / evidence: `tests/test_low_fixes.py` line 11 says the optional key is checked in `tests/test_new.py`; the file is in no task / owner: planner / hint: add it to T2's files, one line

## Criteria
- C1: can fail; the search finds lines in both repositories today. It cannot see `.apex/AGENTS.local.md` (second finding).
- C2: can fail; the failed attempt is the case that is lost today.
- C3: can fail; today a home path in a heading passes the lint with exit 0. Its second half rests on a reviewer, which is right for prose.
- C4: can fail; the old settings and the letter key each have a test.
- C5: can fail and has a baseline, though the deleted tests alone nearly decide it.
- 20.1 C1, C2, C4: can fail. C3: can fail, with the wording above.
- 20.2 C1 to C5: can fail. C3 there is a reader's judgement against one written rule, and the plan says so.
- Would meeting them all solve the problem? For the code and the prompts, yes. Not for the owner's step: the two lists he answers are measured nowhere, and he deletes the key on one of them.

## Checked
- Every file the tasks name exists in forge or in fwx.
- Predicted failures, run on the current code: `--issue` is refused by the lint; a home path in a `#` line, an empty file and one with NUL bytes all pass `--message`; `42` and `#42` do not match the issue pattern and `VIT-42` does; the two-entry `filed:` text gives one wrong match.
- T5's search lists the eight files the plan says, starting with `playbooks/orchestrating.md`. Every file T6's search hits today belongs to a task of part 2.
- `GONE` in `routes.py` matches on the first word, so one entry answers for `fwx linear` and all its verbs once the rows are gone.
- `_kept` counts `outside` only from a merged report, and `judge` replaces the report on a scope breach: the change in T2 is where the loss is.
- The repository check of a run compares the checkout with its own main checkout when the plan names no `repo`, so part 2 can run from fwx with a part folder of forge.
- `permissions.json` keeps three allow rules after the two go, so it is not left empty.
- unproven: that fwx's remaining tests pass without the client; no suite was run (walked the imports).
- unproven: whether a session may run `gh issue create` without a permission rule; it would be a write (said so). The plan lists it under `later`.
- unproven: whether a close works on a part folder instead of the phase folder; it starts agents (pointed at a line).

## Needs from the owner before executing
None.

## Not found wrong
- Intent: the owner asked for the move and was told what Linear gives; the plan moves in the smallest form and builds no second client.
- Decisions: the phase runs without him. The key is not touched, and the variable leaves the sessions only when fwx's pull request merges, after his answer. That step sits after part 2, with a blocking review on its last task.
- The five gates of `context.md` are kept: who files, where a finding goes, the key forms, repeats, no labels.
- Private findings: the rule covers the pull request body and the `filed:` entry too, and both lists stay out of `.apex/`.
- The pre-mortem's points on dates in the lint, fwx's missing check, the `factory` label, the stack's rule and the order of the merges are answered.
- The gaps the plan filled (empty and non-UTF-8 files, the check of a public body, `wave close --issue`, closing a retaken issue by hand) each have a real path behind them.
- Size: normal, two parts, as `premortem.md` says; eight tasks against its estimate of nine. The cut is named and stands alone.
