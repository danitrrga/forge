<!-- referent: none, own text: the stage -> command table that `discuss`, `catch-up`, `/fwx:premortem` and `/fwx:execute` share -->
# Stage to command

The command that continues a phase, from the last `stage` row of its `audit.tsv` (`stage` of `fwx session --json`). It has one row per stage of the `session` machine of `data/stages.json`.

| Stage | Type |
|---|---|
| no stage yet (`stage` is null: a discuss started, not yet frozen) | `/fwx:discuss`, which continues that discuss |
| `discuss` | `/fwx:discuss`; `/fwx:premortem` when he is ready to close it |
| `premortem`, `planning`, `postmortem` | `/fwx:premortem` until the chain is finished, then `/fwx:execute` |
| `executing`, `reviewing`, `ui-walk`, `phase-review` | `/fwx:execute` |
| `closed`, `cancelled` | nothing: say it is closed or cancelled |

**The chain is finished** (the checks ran and the phase waits at the stop for `/fwx:execute`) when one of these holds, read with `fwx plan status <phase folder> <step>`:

- the stage is `postmortem` and `fwx plan status <phase folder> postmortem` says `done`;
- the stage is `planning`, every part's `plan.md` has `size.tag: small` (`head -5`; the post-mortem is skipped) and `fwx plan status <phase folder> plan` says `done`.

Anything else is not finished: `/fwx:premortem` continues it.

**Back to the discuss from the stop.** `/fwx:discuss` refuses a phase past its stage, so in a fresh session type `/fwx:premortem`: at a finished chain it shows the stop again, and answering it with "back to the discuss" writes the stage row and reads `skills/discuss/references/reentry.md` (Back to the discuss of `playbooks/orchestrating.md`). A stage that is not listed here is a stage the table gained: say so rather than guess.
