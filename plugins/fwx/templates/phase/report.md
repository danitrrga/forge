<!-- referent: none, own text: no source has a one-screen report of this shape. The orchestrator fills it from `fwx wave --part-dir <part> --facts` (which reads the runs, the last `evidence` row of `audit.tsv` and the `filed:` stage entries); it is pasted to the owner after a part and is the pull request body at the close, so nothing is saved. At most 40 lines filled. -->
Parcel: <severity> [<tags>]: <why, from the first line `fwx wave close` prints; a part report before the close: `not computed yet`>
# Report: <phase folder name>, <part N | all parts>

## Goal
<The problem this work solves, in one or two sentences, in the owner's words where they exist. Not the diff.>

## Done
<One line per part or task: what now works, in plain words. What the review found (`runs`) and what was checked (`criteria`, `not run`) and tried (`tried`), including the `consider` ones not fixed.>

## Assumptions taken without asking
<Each choice you made yourself because one option was clearly better, one line: the choice and why. `None` otherwise.>

## Outside
<Each defect seen outside the work (`outside` and `to file` of the facts): where, what, the fix, and its Linear key as the facts print it (`none filed` or `no Linear` when it has none). `None` otherwise.>

## Evidence
<Commit `<sha>`, the command and its exit code, copied from the facts' gate line (the last `evidence` row of `audit.tsv`). The `protected` paths the part changed, when there are any.>

## PR
<The pull request URL. Before the close: `not opened yet`. With no GitHub `origin`: `git diff <base>..<head>`.>
