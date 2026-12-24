# Status: 23-plasma-on-a-mac

Resume point, 2026-12-24. Stage `closed`: danitrrga/plasma#552 is merged (master `3e30716e`), #543 and #527 are closed.

- **Cleaned up:** the phase's worktrees, runs, local branches and throwaway remote branches are gone; every phase commit is in master.
- **Design notes** corrected: `.apex/durable/toolchain-design.md`, `.apex/durable/portable-design.md`. No ADR: nothing here is hard to undo.
- **Filed:** danitrrga/apex#52 (`apex wave remove` takes another branch's worktree for the run's; until it is fixed, do not run it for this phase's runs again), danitrrga/plasma#558.
- **Follow-up:** danitrrga/plasma#559, branch `fix/mac-follow-up`, head `66545fe5`, medium. Reviewed by one Sonnet reviewer: two findings fixed and re-checked at the head, two older ones filed (danitrrga/plasma#560, #561).
- **Ready:** every check and the full suites are green at that head, and the review record is posted. The coordinator merges it. After the merge: remove the worktree `mac-follow-up` and its branch.
