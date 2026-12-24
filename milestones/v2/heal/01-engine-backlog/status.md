# Status: 01-engine-backlog

## Now
Closed on 2026-12-22 by the owner's word: the work is finished or tracked on GitHub, and no agent, worktree or branch of this heal is left on the machine. One pull request waits for the owner: forge 536, the leftovers of the reviews (critical, head 8c73813f, green, record valid).

## Where the rest is tracked
| What | Issue | Waits for |
|---|---|---|
| `forge uninstall NAME` touches more than its project | forge 531 | nothing |
| A session start names a plugin that is not installed | forge 535, draft pull request 522 | claude-mem-lite (research/claude-mem-lite-install.md) |
| Claude Code without a pin | forge 511, stack pull request 22 | the official install on the Linux machine |
| Install test on a clean Windows profile | forge 450 | the owner, by hand |
| Dependabot as the author of a review record | fwx 34 | fwx pull request 23, then a move of the pins |

The rest is private.

## Good to know
- **A move of the gate's pin** changes the commit in four kinds of places together: twice in `.github/workflows/review-gate.yml` of forge, stack and design, `PROVEN_PIN` in forge's tests/test_pr_guard.py, and `http:fwx` in the stack's config/toolchain.json. It is fwx 18850bee now.
- **A review record** is checked with `forge lint --issue` before it is posted, and posted with `fwx tags record --post --pr N --base origin/master FILE`. Without the base the tool compares with the local master, which can be behind.
- **In Git Bash** an argument such as `origin/master:.github/x` is rewritten before git sees it. Use the commit's hash, or set MSYS_NO_PATHCONV=1.
- A Dependabot update of medium severity or higher needs the owner's bypass until fwx 34 is done.

## Done
- **forge:** 512 (a project's own plugin settings), 513 (instruction files), 514 (the nightly is green), 515 (official Claude Code), 516 (secrets scan, a gate that cannot run is said), 517 (linked projects), 518 (deletions), 533 (tag catalogue, pin), 534 (`cmd_test` beside its runner).
- **fwx:** 24 (tests of the gate), 26 and 28 (the gate's rules). **stack:** 21 (Opus in forge and fwx), 32 (pin). **design:** 7, 8, 9.
- Triage of every open engine issue. Linear is closed for forge and fwx; what stayed open moved to GitHub.
- Ponytail works on the Windows machine: a reviewer gets the ruleset, an executor and a normal session do not.
