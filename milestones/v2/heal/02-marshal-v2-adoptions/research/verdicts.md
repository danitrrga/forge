# Verdicts on the ideas of marshal-factory-v2

Final, after a critic of another model family (Gemini 4 Neon) argued against every row to keep. The rule: no failure of ours behind it and no clear daily gain means no. Evidence is in the files beside this one.

| # | Idea | Evidence in our history | Verdict | Why | Size |
|---|---|---|---|---|---|
| 1 | Watch master for 60 minutes after a merge, then revert | One red push since December 14, a flake. The nightly was red 5 nights and no issue named it. ADR 0004 already rejected a watch with revert | adapt | The nightly run opens one GitHub issue when it fails and closes it when it is green. No watcher, no revert. The critic would rely on GitHub's own failure mail; whether one was sent was not checked, five red nights passed either way, and phase 20 makes GitHub the tracker | S, after lane 1's repair, the owner merges (`.github`) |
| 2 | Clean and fence CI logs in fix briefs | Already there: redacted and labelled as data, and no fixer was hurt. But 16 of 16 test-job tails held only post-job noise, and 6 of 6 fixers fetched the log again in seconds | reject his cleaner, delete our tails | The brief names the failed jobs, the run and the command that reads its log. Less code than repairing the cut | S |
| 3 | DTC-337: a CI fixer may edit failing test files | Already allowed; two fixers asked because one sentence of the brief says the opposite | adapt | Delete that sentence, then close the issue | XS |
| 4 | DTC-364: stop a check the fixer cannot fix | Stopping after one round would have cost three useful second rounds. 2 runs gated one unchanged head again after a fixer reported done with no commit | adapt | A fix round that leaves the head where it was ends the loop with the fixer's reason; the magic first words of `reason` go wherever this covers them | S |
| 5 | Keys and a replay check for `audit.tsv` | 0 double rows, 0 illegal steps; the writer refuses unknown kinds | reject | Nothing to prevent | - |
| 6 | (ours) A red mechanical gate also spends a review round | 1 run ended at "4/3" with no fixer | fix | The code says the opposite of what it does | S |
| 7 | Prompt line: not blocked by a fact you could find | 0 of 8 questions | reject | - | - |
| 8 | Prompt line: disagree and say why | 1 run: two correct refusals had all 7 commits refused and cost a round, and the next fixer made empty commits | adapt by deleting | A finding without a commit no longer refuses the others: it goes to the re-check as open, with the fixer's reason. No protocol | S |
| 9 | Prompt line: steer framing | 0 cases | reject | - | - |
| 10 | Arming: trial mode, own heads only, no checks no arm | 0 cases; `forge guard` already requires both checks | reject | - | - |
| 11 | DTC-413: "unstable status" | 2 pull requests merged by hand | fix | Do what worked by hand, `gh pr merge --auto --match-head-commit`, with no check-reading of our own | S |
| 12 | Stop hook in every session | `forge lint` would have prevented 0 of 63 failed runs read | reject | It would cost every session, and ADR 0012 says hooks stay lean | - |
| 13 | (ours) `posix_calls.py` before a commit | Sole cause of 10 of the 63 failed CI runs read, 17.5 minutes to green at the median; it takes 1.4 s | adopt | One line in the engine's pre-commit, only when a `.py` file is staged | XS, the owner merges (hooks) |
| 14 | Doc-link test | 1 broken link of 27 and six stale names, none ever hit by a person; four dead paths in instruction files that load every session | reject the test, fix the paths | - | XS |
| 15 | "Read / When" index; "do not follow" banner | 0 cases of either | reject | They add text to every session | - |
| 16 | Cost labels | 0 misreadings; the runs' models were priced correctly | reject | The total line already says list price | - |
| 17 | Walk: browser log, stale build, scripted checks | The rebuilt walk has had no real run on this machine | reject | Nothing to improve until it is used | - |
| 18 | (ours) Show assumptions and checks not run | 141 of 164 kept executor reports list checks not run; no code shows them to anyone | adopt, small | "Not run is not green": the part's facts print `could_not_run` when it is not empty. Assumptions stay in the report file | S |
| 19 | (ours) Delete dead code | 734 lines in four files with no caller, about 45 in small pieces | adopt | Delete before adding. `evaluate` in `gate/` stays out, so the pull request is not critical | S |
| 20 | (ours) Rules said twice to every executor | 8 rules | adopt, small | Delete the repeats and the dead Runner section; no code that assembles prompts | S |

Questions of vision
- The walk: 1,824 lines with no real run. Keep it and try it once on a real project, or delete it until one needs it?
- The paused factory: ask the owner and resume, instead of handing the job back. Not needed now; to decide when phase 07 reopens.

Pull requests
- fwx: (a) row 19; (b) rows 2, 3, 18, 20 (briefs and prompts); (c) rows 4, 6, 8 (the fix loop); (d) row 11 (arming).
- forge: (e) row 13, critical; (f) row 14; (g) row 1, critical, after lane 1.
- (b) and (c) are in lane 2's files: agree first.

On the walk, the critic adds that it is not wired either: no project declares `app_run`, and its driver check does not accept the browser Orca ships. The critic and the lead agree: run it once on a real app soon, or delete it and take it back from git when a project needs it.
