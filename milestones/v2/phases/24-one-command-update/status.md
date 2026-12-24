# Status: 24-one-command-update

Closed by the lead on 24 December. Two pull requests wait for somebody else: #571 for the owner's yes, apex#66 for a Gemini reading.

## Done
- **Part 1, the update command:** #553, merged (master 465e50c1). `plasma update` moves the engine, the plugins, the stack and the tools, checks the result, and goes back by itself when the new version is broken. An open run stops it.
- **Part 2, the move to two copies:** #571 at a959156e, ready. `scripts/maintenance/two_copies.py` looks, moves and undoes. All checks are green, the review record is valid at that head.
- **The Apex half:** apex#66 at 0bc023f, open. `apex wave list --open` and the key `busy`.
- **The decision:** ADR 0030, an update asks first, replaces whole files, and goes back by itself.
- **The steps for the two machines:** `research/steps-for-two-machines.md`. Nothing of it was run.
- **Filed:** #556 (a Windows suite that stops), #578 (trying the guard writes a false alert).

## The five criteria of the phase
1. **One command is all a person types:** met, in toy homes on Linux, Windows and macOS.
2. **A broken version is gone when the command ends:** met, for the engine and for a plugin, on the three systems. The words "the old version is back" are said only when no file of the new one is left.
3. **Nothing moves while a plugin says that work is running:** met for a plugin that answers. For Apex it is met only when apex#66 is merged and installed; until then the update says that it did not ask, and the person finishes their Apex runs first.
4. **Nothing around Plasma suffers:** met. The guard under load was measured in a trial before the code, not again after it.
5. **A clean copy beside the building folder, with a way back:** met in toy homes, once #571 is merged. No real machine was moved.

## Not as planned
- **The size.** Part 1 has 558 lines more in `plasma/` and `bin/`, where its plan allowed 350. The script of part 2 has 318 lines, where the plan guessed 170. Both reviews asked for more checks, not fewer.
- **The reviews of part 2 and of the last repair of part 1 were put together by hand** from the readers' own reports, because a run of Apex could not be resumed after a lost connection, and because Gemini's quota allowed one session.

## What stays open, and for whom
1. **#571:** the owner's yes, then the merge. After it, remove the worktree `v2-24-two-copies` and its branch.
2. **This machine, and then the Linux one:** the steps above, by the coordinator with the owner. On Linux Plasma goes before Apex.
3. **apex#66:** critical, because `plasma-plugin.json` is one of the gate's files. Sonnet and Opus read it at d5e4d27, Sonnet rechecked it and read it for security at 0bc023f; nothing serious. It needs one Gemini reading, from Wednesday 30 December, 18:48. The brief, the readers' data and the script that builds the record are in `apex/lane6` under the git folder of the main checkout. The record's severity becomes critical, its `fallback` line goes, the security reader and Gemini are added. After the merge, remove the worktree `open-runs` and its branch, and take the sentences that send people to `apex wave list` by hand out of the README and the guide.
4. **Small, not filed, only worth doing together with something else:** the refusal of a move that goes on after a stop does not name the pull that repairs the clone; a clean clone with local commits becomes the engine as it is, and the update then names it.
