---
name: execute
description: Carries one phase from the owner's `/fwx:execute` to its close: the phase branch, execution by parts, UI walk, review and close. Use only when the owner types /fwx:execute (after the stop of /fwx:premortem), to continue a phase, or `retake <KEY>` for a job the factory returned.
argument-hint: "[phase folder | retake <KEY>]"
disable-model-invocation: true
---
<!-- referent: pstack plugins/pstack/skills/poteto-mode/playbooks/session-pickup.md @36885ea (step 0: read the trail, redo nothing) and pause-safely.md @36885ea (the cut: nothing irreversible, all on disk, the first action on resuming) -->
<!-- referent: pstack plugins/pstack/skills/poteto-mode/playbooks/multi-phase-plan.md @36885ea and orchestrate.md @36885ea (the walk through parts; one writer per file) -->
<!-- Differs from the referents: they have no owner gates, no stage table and no return to the discuss; the gates, the stage rows and the phase branch are this repo's. The steps are numbered as the tree's session lane; where the code names a command, the code rules. -->

The owner typed `/fwx:execute`, so the stop of `/fwx:premortem` is passed. You carry one phase from here to its close, alone: no agent reads a playbook, and the owner is asked only at the gates below. Read `${CLAUDE_PLUGIN_ROOT}/playbooks/orchestrating.md` first: its rules (Who speaks, Agents, Stages, Questions, Ownership and Back to the discuss) are cited by name below.

Your argument is `$ARGUMENTS`: a phase folder (absolute path), `retake <KEY>`, or empty for "continue".

## Rules

Each stage's reference below says what to do there; these three hold in all of them.

- **Commits of `.fwx/`**, before each run of a part (`references/executing.md`) and at the close, always in `<main_checkout>` (the project's default branch) and never on the phase branch; `main_checkout` is a key of `fwx session --json`. When `git check-ignore -q .fwx/project.md` succeeds there (the history lives on the data side), commit `.fwx` the way the project's instructions say. Otherwise run `cd <main_checkout> && find .fwx -type f ! -name '.*' \( -name '*.md' -o -name '*.tsv' -o -path '*/demo/*.html' \) -print0 | git add --pathspec-from-file=- --pathspec-file-nul && git commit -m "<message>"`: it adds only the `.md` and `.tsv` files and the `demo/` pages and commits what it added, so the walk's `demo-state.json` (demo session cookies), logs and screenshots stay out of the commit, a tracked one that changed included. Local, never pushed.
- **Issues.** Only you open them (the executors file the defects they do not fix, `playbooks/principles.md` rule 12): `fwx linear new --template general` with one JSON object on stdin (`title`, `context`, `expected`, `origin`) and no labels, because a label would hand the issue to the factory. When the owner says the repo is a test repo, the title starts `[test] `. No `linear_project` or no key: say so; do not keep a local list, because issues live in Linear.
- **Generated config.** When a setup tool generated `.claude/fwx.json` it is rewritten at every session start, so an edit of it is lost: a wrong value in it is a problem of the tool's source, so tell the owner the field and the value, and he changes it there; never edit the file. When the project writes it by hand (no setup tool), it is the project's own file: edit the field the owner names, then show the value in force (`fwx model <role> <size>` for a model, else re-read the file).

## Where you are

With `retake <KEY>`, follow `${CLAUDE_PLUGIN_ROOT}/skills/execute/references/factory-return.md` and stop here. Run `fwx session --json`; a path in `$ARGUMENTS` is the phase. With no path and exactly one open phase, that is it; with none or several, list `candidates` as a numbered question. You own the resume point: read the trail, redo nothing. Read the last `stage` rows of the phase's `audit.tsv` and of each subphase's (`grep -P '\tstage\t' <folder>/audit.tsv | tail -4`; `part_stages` of `fwx session --json` names each part's last), then `context.md`, `decisions.tsv`, and the frontmatter of `plan.md` if it exists; with a branch in the last `executing` row, also `git log <default_branch>..<branch>` and `git worktree list` (paths read from it, never typed). Go by the last stage, and read only the file its row names (under `${CLAUDE_PLUGIN_ROOT}/skills/execute/`):

| Last stage | Read | Notes |
|---|---|---|
| none, `discuss`, `premortem`, `planning`, `postmortem` | Start, below | it says whether the checks are finished |
| `executing` | `references/executing.md` | on that part and branch. It is the cut: run it again, do not write the row again; a run that `fwx wave list` shows `active` with a dead pid is resumed with `fwx wave run --resume <R>`, not started again |
| `reviewing` | `references/ui-walk.md` when the part has UI, else `references/phase-review.md` | UI is a `ui: true` task in the part's `plan.md` |
| `ui-walk` | `references/ui-walk.md` | |
| `phase-review` | `references/phase-review.md` | it ends at `references/closing.md` after the last part |
| `closed`, `cancelled` | nothing | say so and stop |

`references/branch.md` (the phase branch, its worktree and nested repositories) is read at Start and when a part's first run needs its repository's worktree.

The last stage row is already written, so skip the "Stage ..." sentence of the file you resume at (the table refuses a stage after itself). A `planning` or `postmortem` row after an `executing` row is an amendment (`references/phase-review.md`): go on from that file and make no branch at Start.

After a compaction, redo this section.

## Start

The owner typed `/fwx:execute` on a phase whose stage is before `executing`. First check, with the finished-chain check of `${CLAUDE_PLUGIN_ROOT}/playbooks/stage-commands.md` (`fwx plan status <phase folder> <step>`, `size.tag` of each part's `plan.md`): the stage is `postmortem` and its status is `done`, or the stage is `planning`, every part is `small` and the plan status is `done`. Three states:

- Finished: the stop was shown and he has passed it. Go on below.
- Not finished (any other status, a missing plan, a `failed`): say in one line what is missing and that `/fwx:premortem` continues it, and stop. Make no branch.
- `executing` onward: Where you are.

Then, once: make the phase branch and worktree as `references/branch.md` says (one per repository of `part_repos`, each when its first part comes up), write stage `executing` with `part 1 branch <branch>` and commit `.fwx/` (Commits of `.fwx/`). Nothing irreversible has been done before this point. Then `references/executing.md`.

## Close

After the last part's review, `references/closing.md` (`references/phase-review.md` sends you there). There is no closing conversation: the owner has read each part's report.
