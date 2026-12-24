# Steps: two copies on the two machines

Written for the coordinator, to run with the owner. Nothing of it was run on a real machine. It needs #571 on master.

## The Windows machine, which runs Plasma from the folder it is built in

1. **No open work.** Finish or drop the Apex runs: `apex wave list` in each project that uses Apex; a line with `active` is an open run. The script stops for them by itself only once apex#66 is installed.
2. **Bring the building folder to master** as usual, so that it has the script. Its private commits stay in it. The clean copy comes from GitHub and does not get them.
3. **Look**, in the building folder's main checkout: `python scripts/maintenance/two_copies.py`. It writes nothing. Read the six steps and `left to you afterwards`.
4. **Move:** the same line with `--apply`. Where it stops, it says what to repair; the same line goes on from there.
5. **Do what its last lines name.** Expected here: `plasma plugin add OWNER/REPO` for each plugin that is linked from inside the building folder (or leave the link, if that plugin is built there too), the stack's project files to commit and push, the frozen projects.
6. **Check:** a new terminal, `plasma doctor` (as good as before the move) and `plasma update --dry-run` (names the engine in `~/.plasma/engine`).
7. **Restart the open sessions**, one by one, when they are at a good point.
8. **A scheduled `plasma prune`** that names the building folder is pointed at `~/.plasma/engine/bin/plasma`.

**Back:** in the building folder, `python scripts/maintenance/two_copies.py --undo` to look, and with `--apply` to go back. The clean copy stays where it is and does no harm.

**What changes for agents that build Plasma:** the building folder no longer writes the machine, as a worktree never did. Tests, worktrees and commits work as before. A change reaches the machine by a merge and `plasma update`. The command guard no longer protects the building folder as Plasma's own.

## The Linux machine

1. **Plasma first, then Apex.** An older Plasma refuses the Apex that has the key `busy` (apex#66).
2. The first update still runs the old code, so it needs the four old commands once: `plasma update --apply --all`, `plasma skills --apply`, `plasma sync --apply --all`, `plasma doctor`. When the engine is a folder of the owner's own, bring that folder to master with git instead of the first one.
3. Then the steps above, with `python3`.
