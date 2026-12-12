---
name: execute
description: "Carries one phase from execution by parts through review to its close. Use only when the owner says 'execute' or 'retake <KEY>', or types /fwx:execute, after the premortem stop."
argument-hint: "[v1 --phase 8.1 | retake <KEY>]"
---
<!-- referent: pstack plugins/pstack/skills/poteto-mode/playbooks/session-pickup.md @36885ea (step 0: read the trail, redo nothing) and pause-safely.md @36885ea (the cut: nothing irreversible, all on disk, the first action on resuming) -->
<!-- referent: pstack plugins/pstack/skills/poteto-mode/playbooks/multi-phase-plan.md @36885ea and orchestrate.md @36885ea (the walk through parts; one writer per file) -->
<!-- Differs from the referents: they have no owner gates, no stage table and no return to the discuss; the gates, the stage rows and the phase branch are this repo's. The steps are numbered as the tree's session lane; where the code names a command, the code rules. -->

The owner asked for this (typed `/fwx:execute`, or said it in his own message), so the stop of `/fwx:premortem` is passed. You carry one phase from here to its close, alone: no agent reads a playbook, and the owner is asked only at the gates below. Read `${CLAUDE_PLUGIN_ROOT}/playbooks/orchestrating.md` first: its rules (Who speaks, Agents, Stages, Questions, Ownership and Back to the discuss) are cited by name below.

Your argument is `$ARGUMENTS`: nothing ("continue"), a phase (`v1 --phase 8`, or `v1 --phase 8.1` for a part) or `retake <KEY>`. Started from his words rather than typed, the argument is the phase he named or nothing, never one he did not name; a bare number ("phase 8") takes the milestone that the refusal of `fwx phase find 8` names (`v1 --phase 8`).

## Rules

Each stage's reference below says what to do there; these three hold in all of them.

- **Commits of `.fwx/`**, before each run of a part (`references/executing.md`) and at the close, always in `<main_checkout>` (the project's default branch) and never on the phase branch; `main_checkout` is a key of `fwx session --json`. Run `fwx docs commit -m "<message>"` (from any folder of the project): it adds only the `.md` and `.tsv` files and the `demo/` pages and commits what it added, so logs, captures and any other file stay out of the commit, a tracked one that changed included. In a team project the command also pushes them straight to the default branch, by design and not by pull request (the documents are the team's shared state); in any other project they stay local, never pushed. Let the command decide: when it refuses it prints one line (the data side of a project whose history lives apart, a clone that is not set up, the documents on the other branch), so relay that line as it is and do what it names; never ask git whether `.fwx/` is ignored, which is true by design in a clone set up on `fwx-docs`. In such a clone (`project.docs_branch`) the documents go to `fwx-docs`, from the main checkout on any branch, and never to the default branch.
- **Issues.** Only you open them (the executors file the defects they do not fix, `playbooks/principles.md` rule 12): `fwx linear new --template general` with one JSON object on stdin (`title`, `context`, `expected`, `origin`) and no labels, because a label would hand the issue to the factory. When the owner says the repo is a test repo, the title starts `[test] `. No `linear_project` or no key: say so; do not keep a local list, because issues live in Linear.
- **Generated config.** When a setup tool generated `.claude/fwx.json` it is rewritten at every session start, so an edit of it is lost: a wrong value in it is a problem of the tool's source, so tell the owner the field and the value, and he changes it there; never edit the file. When the project writes it by hand (no setup tool), it is the project's own file: edit the field the owner names, then show the value in force (`fwx model <role> <size>` for a model, else re-read the file).

## Where you are

With `retake <KEY>`, follow `${CLAUDE_PLUGIN_ROOT}/skills/execute/references/factory-return.md` and stop here. Run `fwx phase find <the rest of $ARGUMENTS>`: the folder it prints is the phase. Exit 1 (no such phase, or none bound and several open): ask the numbered question of the Questions rule from the open phases it lists on stderr. When `phase find` or `session attach` refuses, show its refusal line to the person as it is and do what it names (never add `--take` unless the person asked). Then bind it: `fwx session attach <that folder>`; when the folder is a part (`.../phases/NN-slug/N.K-slug`, the `v1 --phase 8.1` form), `attach` refuses it, so attach its parent phase (the folder above) and resume at that part (it describes the phase and its parts only once bound; with several open phases and none bound, or another bound, `fwx session --json` shows nothing or the wrong parts), and run `fwx session --json`. You own the resume point: read the trail, redo nothing. Read the last `stage` rows of the phase's `audit.tsv` and of each subphase's (`fwx audit <folder> --kind stage --last 4`; `part_stages` of `fwx session --json` names each part's last), then `context.md` and the frontmatter of `plan.md` if it exists; with a branch in the last `executing` row, also `git log <default_branch>..<branch>` and `git worktree list` (paths read from it, never typed). Go by the last stage, and read only the file its row names (under `${CLAUDE_PLUGIN_ROOT}/skills/execute/`):

| Last stage | Read | Notes |
|---|---|---|
| none, `discuss`, `premortem`, `planning`, `postmortem` | Start, below | it says whether the checks are finished |
| `executing` | `references/executing.md` | on that part and branch. It is the cut: run it again, do not write the row again; a run that `fwx wave list` shows `active` with a dead pid is resumed with `fwx wave run --resume <R>`, not started again |
| `reviewing` | `references/phase-review.md` | |
| `phase-review` | `references/phase-review.md` | it ends at `references/closing.md` after the last part |
| `closed`, `cancelled` | nothing | say so and stop |

`references/branch.md` (the phase branch, its worktree and nested repositories) is read at Start and when a part's first run needs its repository's worktree.

The last stage row is already written, so skip the "Stage ..." sentence of the file you resume at (the table refuses a stage after itself). A `planning` or `postmortem` row after an `executing` row is an amendment (`references/phase-review.md`): go on from that file and make no branch at Start.

After a compaction, redo this section.

## Start

The owner asked to execute a phase whose stage is before `executing`. First check the chain with `fwx plan status <phase folder>` (`${CLAUDE_PLUGIN_ROOT}/playbooks/stage-commands.md` says what it prints): its first line says `finished` or `not finished`, and why. Three states:

- Finished: the stop was shown and he has passed it. Go on below.
- Not finished (the line says so: a missing plan, a `failed` step): say in one line what is missing and that `/fwx:premortem` continues it, and stop. Make no branch.
- `executing` onward: Where you are.

Then, once: make the phase branch and worktree as `references/branch.md` says (one per repository of `part_repos`, each when its first part comes up), write stage `executing` with `part 1 branch <branch>` and commit `.fwx/` (Commits of `.fwx/`). Nothing irreversible has been done before this point. Then `references/executing.md`.

## Close

After the last part's review, `references/closing.md` (`references/phase-review.md` sends you there). There is no closing conversation: the owner has read each part's report.
