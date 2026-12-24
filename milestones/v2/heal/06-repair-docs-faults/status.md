# Status: 06-repair-docs-faults

## Now
Groups 1 to 3 are ready to merge: checks green, review records posted. Group 4 is being built in the worktree `checks-and-guard`, branch `fix/checks-and-guard`.

## Done
- Group 1: pull request 71 of Apex (issues 70, 69, 67), head 91c56ff5.
- Group 3: pull request 585 (584 point 1, 583 points 2 to 5), head f214f9b3. Point 5 of 583 is "won't do": a project that trims nothing loads every global skill, a plugin's included, and the guide says so.
- Group 2: pull request 586 (581, 578, 584 point 2, 583 point 1, 577 points 1 and 4), head 133703de.
- 577 point 6: the sentence in `durable/memory-health-gate.md`.

## Next
- After each merge: say on the issues what was done, remove the worktree and the branch.
- Group 4: pull request, one Claude review, then ready for its second reviewer.
- The list of sentences in the docs that become wrong goes to the coordinator.

## Blocked
Group 4 waits for its second reviewer on 30 December, and then for the owner.
