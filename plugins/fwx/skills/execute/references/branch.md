<!-- referent: pstack plugins/pstack/skills/poteto-mode/playbooks/session-pickup.md @36885ea (step 0: read the trail, redo nothing) and pause-safely.md @36885ea (the cut: nothing irreversible, all on disk, the first action on resuming) -->
<!-- referent: pstack plugins/pstack/skills/poteto-mode/playbooks/multi-phase-plan.md @36885ea and orchestrate.md @36885ea (the walk through parts; one writer per file) -->
<!-- Moved from SKILL.md, text unchanged except the pointers. -->
# The phase branch and its worktree

Read at Start, and again when a part's first run needs its repository's worktree.

## Phase branch

`fwx/[<subproject>/]<milestone>-<phase folder name>`, from `project.default_branch` of `.claude/fwx.json`. Make it with `git worktree add <main_checkout>/.claude/worktrees/<name> -b <branch> <default_branch>` and work from that folder with `cd`: `fwx wave` runs there, while `.fwx/` stays in `<main_checkout>`, where this session started and may write. `fwx wave run` (`executing.md`) runs the project's `worktree_setup` in that folder before its base checks and stops on its failure, so `fwx wave setup` there is only for seeing a failing setup before anything else is done: it prints `worktree setup: 1 command ran (log <path>)` (`2 commands ran` and so on; `already done ...` when nothing was owed; `no worktree_setup configured`), and on exit 1 `fwx wave setup: worktree setup failed: <command> (exit N, log <path>)`, on exit 2 another one-line reason. Stop on either and give the owner the line as printed. The owner's own checkout never changes branch and nothing merges into the default branch, because that merge is the owner's.

## Nested repositories

When `part_repos` of `fwx session --json` is not null (the workspace's `project.repos` names the repositories its code lives in), each entry is the repository one part works in, in part order (`subphases`, or the one phase), and its worktree is made in that repository, never in the workspace's: `git -C <path> worktree add <worktree> -b <branch> <default_branch>` with the entry's `path`, `worktree` and `default_branch`, the same branch name in every repository. Take `worktree` as printed (it is `<repo>-<milestone>-<phase>`, so a phase that touches two repositories gets two folders; an entry with `name` null is the workspace itself and keeps `<milestone>-<phase>`), and make one worktree per distinct repository, when its first part comes up, however many parts name it. A null `default_branch` (the repository's entry has none) or a null `path` (the plan names a repository `project.repos` lacks) stops you: tell the owner which. `fwx` finds the workspace from any of these worktrees, so `.fwx/` and the run files stay in the workspace; the run files are in `fwx_dir` of `fwx session --json`.
