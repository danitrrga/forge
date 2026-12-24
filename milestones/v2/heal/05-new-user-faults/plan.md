# Heal: 05-new-user-faults

## Purpose
Collecting the facts for the docs, by running every step in empty test homes, showed about 55 faults of plasma. Most are met in the first hour:
a first install that ends in a failure though it worked, a server left out, a list that switches every skill off with "OK.". This heal checks each
one on the current master, fixes what still happens and says why for the rest. Two points of the guard and of the plugin files come first.

## Extent
- In: the plasma faults of that list, by their numbers: 1 to 28, 30 to 36, 44 to 55, 59, 60, 62, 63, 71 to 82 and the issues 558, 560 and 561 (added by the coordinator on 24 December), and 29 as far as it is plasma's.
- Out: 56, 57, 58 and 61 (phase 24), the faults of apex, phases 06, 21, 22, 23 and 24, and everything a person sees as design.
- A fault that needs a new feature is listed for the owner, not built.
- If it grows past this, stop and say so.

## Assumptions
- One pull request per group of files, so that each file is changed once: guard and plugin files; servers and sync; new projects; skills and profiles;
  install and uninstall; plugins; the doctor's words.
- A wrong sentence is corrected, not explained by another one. "Won't do" with a reason is an answer.
- A test of behaviour is seen failing first. A changed sentence gets a test only where one already reads that sentence.

## Growth
What would grow the system beyond the problem (a new capability nobody needs for the fix, or something big) is not done here: it becomes a new phase, or a milestone if it is big enough, and this heal never takes more work for it.
