# After a merge: what broke the default branch, and who noticed

Measured from GitHub's run list of the engine's repository (400 push runs of `CI`, 57 days) and its nightly `Full suites`.

- Push runs: 343 success, 33 cancelled (a newer push replaced a queued one, so that merge got no verdict of its own), 24 failure, in 16
  red windows of 0.2 to 26 hours. Every window ended with a later merge.
- Since the full Windows and macOS suites moved to a nightly run: one red push, a known flake (`test_sysutil`, kill_group: DTC-385).
- The nightly itself failed the last 5 nights of 7 with the same causes, and no issue or pull request named it: `test_update.py` on macOS
  (33 failures, every night), `test_profiles.py` on Windows (3 nights), then `test_guard_tool_use.py` on Windows (2 nights).
- fwx's repository: 12 of 12 push runs green since it became its own.

What marshal does (`packages/core/src/watch.ts`): for 60 minutes after a merge it compares main's failed checks with those of the commit
before, and reverts only a failure the merge is proven to have caused. Any doubt ends as "expired".

Against our history: a 60-minute watch of push runs would have said something once since December 14, about a flake. It would have missed
the five red nights. A wave run already refuses a red base (`RedBase`, `lib/fwx/execute/prepare.py`). The real gap is that a red nightly
tells nobody. The smallest fix: the nightly opens one issue when it fails and closes it when it is green again.

# Arming (DTC-413)

Seen twice (engine PR 440, fwx PR 11): `enablePullRequestAutoMerge` answers "unstable status" because a superseded gate run ended
cancelled, and `lib/fwx/core/arm.py` handles only "clean status". `gh pr merge --auto --merge --match-head-commit <head>` worked by hand
both times. A real defect: adopt, whatever marshal does.

# Rows of audit.tsv

`state.append_audit` raises on a row kind it does not know, so the study's claim that a misspelt kind is silently dropped does not hold
for any row fwx writes.
