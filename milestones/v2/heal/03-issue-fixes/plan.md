# Heal: 03-issue-fixes

## Purpose
Small defects of plasma are open as issues. Uninstalling one project takes away more than its own (#531), two writers of one file can end in an
error on Windows (#524), a test writes into the real home (#538), `plasma doctor` leaves a toy repository behind (#540), and some texts still
carry what the rename could not decide (#539). This heal checks each one on the current master, fixes what still happens and says why for the rest.

## Extent
- In: `plasma/uninstall.py`, the file writer of `plasma/lib.py`, `worktree_probe` of `plasma/cli.py`, the skills screen of `plasma config NAME`,
  the tests of these, and the texts #539 names.
- Out: `plasma/toolchain.py`, the review gate, the workflows, the drawings, the pictures of the README, and phases 06, 21 and 22.
- If it grows past this, stop and say so.

## Assumptions
- An uninstall that cannot tell whose something is leaves it and says so: leaving too much can be repaired, taking too much cannot.
- The cause of #524 is found before its retries are changed.
- One pull request per theme: uninstall; files on Windows; the skills screen and leftovers.

## Growth
What would grow the system beyond the problem (a new capability nobody needs for the fix, or something big) is not done here: it becomes a new phase, or a milestone if it is big enough, and this heal never takes more work for it.
