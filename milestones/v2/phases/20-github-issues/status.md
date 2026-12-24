# Phase 20: closed

Closed on 2026-12-22. Issues of forge and fwx are on GitHub, beside the code, and neither repository holds a client for an issue tracker. The decision is ADR 0029, which replaces ADR 0013. The stage rows of `audit.tsv` are the record.

## What was done

- **forge pull request 519** (3beeef98): `forge lint --issue FILE` reads the text of an issue before it is published, and forge writes no Linear setting.
- **fwx pull request 23** (36c6066c): the Linear client is gone, an agent files nothing and reports what it saw, the session files by one rule, and a phase takes a GitHub issue number.
- **The stack's pull request 31:** the system document and the settings follow.
- **Issues:** 19 texts moved, each checked before it was published and read back after: forge 524 to 531, fwx 29 to 33, stack 24 to 29. The other three of the 22 were fixed by pull requests in the meantime. Four Linear issues were dropped with the owner's yes. The Linear project of forge has no open issue left.
- **The Linear key** is revoked, and the owner has closed every connection to Linear.
- **The Linear servers:** the stack's pull request 40 takes them out of the setup of every project. It is reviewed and waits for its merge.

## The five criteria

1. **No key, server or command is needed.** `fwx linear list` exits 2 with one line that says where issues are. What still names the key outside `tests/` and `.apex/` is two comments in `forge/lib.py`, the row of `scripts/bench/measure_login.py` that removes it, and the guide's line on commands that are gone.
2. **What an agent sees reaches the session.** The suites `test_wave_report.py` and `test_wave_facts.py` pass in CI. One limit is known: fwx 35, point 1.
3. **Private text is stopped.** The lint fails on a home path in a heading. It also stopped a review record with two paths of a machine before it was posted.
4. **The list of readers can be trusted.** The search found both planted files. What it did not look at is named in the list, and the Linux machine is a step of its own.
5. **Less code.** Over both repositories 734 lines were added and 3,398 removed.

## What is left, and where it is

| Issue | What |
|---|---|
| fwx 35 | five small leftovers from the review of pull request 23 |
| fwx 36 | a run that is stopped while a worker starts cannot be resumed |

The rest is private.

Nothing of this phase is running. Its worktrees and branches are gone.
