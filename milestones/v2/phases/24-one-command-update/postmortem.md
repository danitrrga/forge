---
{"verdict": "objections", "security_review": true, "round": 2}
---
## Verdict
objections: the findings of round 1 are met and the plan is what the owner asked. One new test cannot work on Windows as written. The cause is the hint of round 1, which was wrong, and the repair is one line.

## Findings
- warning The good update of the group `real` must be able to pass on Windows / evidence: 24.1 T5 lets a fake `mise` from `tests/fakebin.py` answer. On Windows that is a `mise.cmd`, and the engine starts `mise` by its bare name (`tool_run` in `plasma/toolchain.py`), which finds only an `.exe`. Run on Windows with that fake on PATH: `tool_run` gave `FileNotFoundError: [WinError 2]`; the same call with the path from `sysutil.which` gave `(0, '9.9.9', '')`. The `Portable` job on Windows also has the real `mise.exe` on PATH, so the test would ask that one and the network. C2 wants this group green there / owner: planner / hint: let `tool_run` start `sysutil.which(argv[0]) or argv[0]`, as `_run` in `plasma/plugins.py` does, and add `plasma/toolchain.py` to the files of 24.1 T5 and of T1 in `plan.md`. Pull request 552 changes that file too, but not this function.
- info The first cut named for part 2 breaks one of its criteria / evidence: 24.2, Size, would stop at a clone that is already there. After a stop at step 2 or later, and after an undo, the clone is there, so running the script again would no longer finish (24.2 C3) / owner: planner / hint: name another cut, for instance keeping only frozen projects and linked plugins in the closing list.
- info Issue 48 of Apex's repository is still marked "to place" / evidence: its title. Until it lands, an open Apex run does not stop `plasma update`, as the plan says / owner: planner / hint: place it right after part 1.

## Criteria
- C1 (one command): can fail, now with the real engine and a tool that moves, once the warning is met.
- C2 (going back): can fail. The unreadable settings file is tried on a home that counts as the real one.
- C3 (open runs): can fail, with a toy plugin. Reported as not met for Apex until issue 48.
- C4 (nothing around it suffers): can fail. For the guard it rests on the trial and on a reviewer who checks that no file is written in place.
- C5 (two copies): can fail, the undo included.
- 24.1 C5 (small code): can fail, baseline 535 lines and a limit of 350 added.
- 24.2 C3 (no half state): can fail, a stop after each step is looked at.
- 24.2 C4 (the person knows beforehand): can fail, except the reviewer who follows the guide.

## Checked
- Round 1, first warning: met. The undo's first write is made by the clone's copy, `settings.json` goes back by `os.replace`, and both cases run with the toy home counting as the real one, each with its red.
- Round 1, second warning: met in the text. A good version comes first, and names of tools do not take the lock. What is left is the warning above.
- Round 1, infos: the first word is left out of the guard comparison, with a case. The second question about runs stays. The toy guard under load, the option to go on without an answer, two lines of the script's closing list and the change of the `doctor` row are gone.
- The cut option is gone from `context.md` and the three plans, and its place is taken by a message that names what repairs it.
- The first cut of part 1 (the check runs twice when nothing moves) loses only time.
- `origin/master` is now b892b490. Since round 1 it gained only the uninstall fix, which changes no code these tasks write; the guide is merged as the plan says.
- Still holds from round 1, not repeated: the move by hand in a toy home, with 2 guard entries as the predicted red; the engine written into a folder inside `.git`; a plugin moved by an engine that does not know its new key.
- unproven: the guard's trial from the temporary copy. The session's command guard refused the trial command and it was not gone round; read only. 24.1 T1 runs it first.
- unproven: the swap on Linux and macOS, the executable bit and links included; read only. The pull request's checks run it.

## Needs from the owner before executing
None.

## Not found wrong
- The three points of the decision are there, and nothing that was rejected came back.
- The order of the parts, the owner's merge on the boundary, and part 1 marked blocking.
- The engine moving last, and only child programs after it.
- Tasks of the same wave still share no file, also with `plasma/toolchain.py` added to 24.1 T5.
- The size: normal and two parts, as the pre-mortem says.
