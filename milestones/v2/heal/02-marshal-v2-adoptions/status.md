# Status: 02-marshal-v2-adoptions

## Now
Finished on 2026-12-22. Lane 3 corrects the Issues line of `AGENTS.local.md` after engine pull request 519 is merged. The worktree
`design-base` stays: the owner uses it in the new design chat.

## Done
- (g): engine 532 merged. Its first run on master (51020608463) was green on both systems; the job `Nightly issue` ran with `issues: write`
  only, printed "green: no open issue, nothing to do", and no issue was opened. Opening and closing an issue have not been seen on GitHub yet:
  the first red night shows the one, the next green run the other. Worktree and branch removed.
- (a) and (d): fwx 21 merged, DTC-413 closed. (e): engine 521 merged. Stack 23 merged. Worktrees and branches of all three removed.
- Research and verdicts. (f): the stale paths, by documents commit; `AGENTS.local.md` corrected with the owner's yes.
- DTC-409: agent-browser 0.43.0 is installed and fwx finds it through mise; the issue was already closed (Canceled) by a triage.

## Boundaries
- Never push local master or anything based on it: phase 22's notes on it are not approved. Branch from origin/master, and before each push to
  the engine check that `git log origin/master..HEAD -- .apex/milestones/v2/phases/22-brand-identity` prints nothing.
- (b) and (c) are lane 2's, with `brief.py`, `integrate.py`, `rounds.py` and `ci_gate.py`: dead lines there are listed for it, not deleted.
