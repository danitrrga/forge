---
{"verdict": "objections", "security_review": true, "round": 1}
---
## Verdict
objections: the plan builds what was asked, and nothing in it has to be redone. Four warnings, each a line or two in the plan: the size has no decision behind it, two tasks leave out a test file they have to change, and nothing makes sure that the bots stay out of Plasma's building folder on the machine this is for.

## Findings
- warning the change from two parts to one needs a decision line / evidence: `context.md`, Assumptions, "this phase, with two parts", and `premortem.md` `"parts": 2`, against plan.md `"parts": 1`; only the plan's own `## Size` explains it, and `apex plan lint` warns about it / owner: discuss / hint: one line in `context.md` that accepts one part (the plan's reasons are good: a small second part, the same files, one review and one yes), or two parts in the plan
- warning T4 breaks a test it does not name / evidence: `tests/test_doctor.py`, "a healthy project's rows", compares the rows of `plasma doctor NAME` with a full list. In a throwaway copy, with a row `worktree include` added to `project_checks`, the test went from `0 failure(s)` to `FAIL a healthy project's rows`, exit 1. The file is in neither T4's `files` nor its "Done when" / owner: planner / hint: add `tests/test_doctor.py` to both
- warning the second red of T5 cannot appear with the files T5 lists / evidence: T5 expects `FAIL: the guide names examples/bots.claude.json` from `tests/test_agent_guide.py`; that file has no such check ("bots" occurs 0 times in it, and it passes today with 25 checks, 0 failed, without the section), and it is not in T5's `files` / owner: planner / hint: add the file to T5's `files` and say that the check is new
- warning every criterion can pass while a bot may still edit Plasma's source on the machine this is for / evidence: "No bot edits Plasma or the stack: the deny rules in T1" (Approach). Those rules name the stack, the machine folder and the installed engine; `research/claim-check.md` (ctx 19) shows that the building folder is none of them there. `context.md` answers it with a rule in that machine's own bots file, but the plan's steps after the merge do not say that the file must hold it, and the last look covers a worktree and the doctor, not a bot's chat / owner: planner / hint: in "The owner's steps", say what the stack's pull request holds (the plugin, the `Edit` deny rule for the building folder, the `harness_paths` entry in `config/guard/NAME.json`), and add one look in a real bot's chat: the guard answers, the plugin is loaded, an edit in the building folder is refused
- info the sentence for `AGENTS.md` says "the bypass included", and the draft ADR says "`--admin` included"; the second decision of `context.md` does not have those words / evidence: T2 and `adr-draft.md` against Decisions, line 2. It follows from the gate, which never turns green on a critical pull request, so it is no contradiction / owner: planner / hint: name it to the owner when he is asked for his yes to this pull request
- info a copied settings file can show up as a new file in git / evidence: where only a tracked `.gitignore` hides the file, a worktree on an older base without that line shows the copy (tried with a neutral file name: main checkout clean, worktree `?? made.json`). Of the 12 main checkouts here, 10 have the line in the clone's exclude file, 1 is hidden by a `.gitignore` alone and 1 by neither. `git add -A` there would commit the file, and `plasma prune` would keep the worktree. No project file here puts a secret in its `env` today / owner: planner / hint: when T4 adds its line, it also makes sure that the settings file is in the clone's exclude file

## Criteria
- C1: can come out false. The group runs the real session-start row for a folder made after the last sync, with a red on today's code; the time has a baseline measured first and a number that fails (2 s). The number is judged from the report, not by the test, and the plan says so.
- C2: can come out false. Every file is compared before and after, and two planted changes must fail.
- C3: can come out false. Three uninstall cases, and a planted guard entry that must be found.
- C4: can come out false. Its `dryrun_cmp.py` half does not see the new line on any system, since its toy projects are not git repositories; it proves that nothing else changed. The line itself is proven by `tests/test_worktree_include.py`.
- C5: can come out false for the commit's content; the wording is a reviewer's reading, which suits one sentence.
- All together: they prove the setup in a toy home. That it holds for the real bots rests on the steps after the merge (fourth finding).

## Checked
- Decisions, line by line. One type of file for all bots, no assignment: kept (T1). The merge exception: kept, with its limits (T2, C5). The plugin for the bots and for chosen projects: kept, and nothing is built for the projects, as `context.md` says. No bot edits Plasma or the stack: kept for the stack and the installed engine, see the fourth finding for the rest. Only one bot asks: kept, set in Orca by the owner.
- Paths: every file the tasks change or run exists, except the three that tasks create (`examples/bots.claude.json`, `tests/test_bots.py`, `tests/test_worktree_include.py`).
- Tasks side by side: T1 and T2, and T3 and T4, share no file.
- Readers of `PROJECT_FIELDS`, of `resolve_project`, of the examples and of the doctor's rows: searched. The only ones left out that break are the two test files above. Other doctor rows that meet a bots file are covered by T5's run of the whole doctor.
- `harness_paths` for a folder of one's own, which the guide will recommend: tried with the real guard in a toy home. `echo >`, `cp` and `sed -i` with the full path into the folder were refused (exit 2), and passed without the entry. `cd` into the folder and then a relative path passed (exit 0), as did `git commit` there. The guide's sentence should say that.
- Uninstall of one line in a person's text file, with today's code: exact with Windows line endings; a file without a final newline keeps one more newline.
- Security: a refused field list, no common tables, links and other projects' folders left alone, no exemption for a bots file by its name. Nothing found beyond the findings.
- unproven: that Orca's setting makes an automation of a bot ask, and what happens when nobody answers. Read in `research/` only, not run; the plan leaves the trial to the owner.
- unproven: Linux and macOS worktrees read the main checkout's file. From Claude Code's documentation only.
- unproven: newer Orca versions, which read `.worktreeinclude` as patterns, treat the one line the same. Pointed at in `research/claim-check.md`, not run.
- unproven: the time of a session start over ten folders. The code does not exist yet; C1 measures it.

## Needs from the owner before executing
- One part instead of two: a yes, written as a line in `context.md` (first finding).

## Not found wrong
- The shape: one answer to "which folders", used by the writer, the doctor and uninstall, with the disk as the only list. It is what the owner described, and no second system.
- `not_built` and `later`: each entry says why and what would bring it back, and none hides something that was asked for.
- The owner's steps come after the only part, so no blocking review is missing.
- The order after the merge (engine, update, then the stack's file) fits what an older engine does with such a file.
- The Windows-only line in `.worktreeinclude`: the trial in `research/trials.md` used the same two files.
- Agents that run now: an open chat gets the guard, an existing worktree is left alone, and both are written down.
