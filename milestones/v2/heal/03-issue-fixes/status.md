# Status: 03-issue-fixes

## Now
Pull request 547 (#531, uninstall) is ready at da588c8d: checks and review gate green, severity high. After its merge: remove the worktree
`uninstall-scope` and its branch, and the heal is finished.

## Done
- 544 merged (#524, #538, #540): one bounded retry for a rename Windows refuses, a test that keeps to its toy home, `sysutil.rmtree` for trees with git
  objects. The cause of #524 was the other writer, which reads the file before each of its writes.
- 549 merged (#550, the docstring of #539): the skills a listed plugin brings are ticked and named.
- The milestone's document says how to read texts from before the rename (#539).

## Left, each in an issue
- #539: the drawing and the README pictures, the owner's.
- #546: a project synced through a link that is gone; servers of a shared folder; two rare cases of links found by the reviews.
- #548: temp folders of the bench and the test runner on Windows.

## Learned
- `apex tags check` and `apex tags record` compare with the local master when no base is named. After a merge of origin/master into the branch, pass
  `--base origin/master`, or files that came with the merge count as the pull request's.
- `gh pr checks --watch` never ends while the review gate waits for a record.

## Blocked
Nothing.
