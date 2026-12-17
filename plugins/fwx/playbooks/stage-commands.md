<!-- referent: none, own text: the stage -> command table that `discuss`, `catch-up`, `premortem` and `execute` share -->
# Stage to command

A command here is the name of a skill: in Claude Code the owner types it as `/fwx:<skill>`; Codex and agy have no plugin commands, so he asks for the skill by name. The command that continues a phase, from the last `stage` row of its `audit.tsv` (`stage` of `fwx session --json`). It has one row per stage of the `session` machine of `data/stages.json`.

| Stage | Command |
|---|---|
| no stage yet (`stage` is null: a discuss started, not yet frozen) | `discuss`, which continues that discuss |
| `discuss` | `discuss`; `premortem` when he is ready to close it |
| `premortem`, `planning`, `postmortem` | `premortem` until the chain is finished, then `execute` |
| `executing`, `reviewing`, `phase-review` | `execute` |
| `closed`, `cancelled` | nothing: say it is closed or cancelled |

**The chain is finished** (the checks ran and the phase waits at the stop for `execute`): read it with `fwx plan status <phase folder>` and no step. Its first line is `chain: finished (stage postmortem)`, or `chain: finished (stage planning)` for a small plan whose post-mortem is skipped; the lines after it give each step's word (`not run`, `done`, `objections`, `failed: <reason>`), the size and each part's tag, tasks, `ui` and `review blocking`.

Anything else (`chain: not finished: <why>`) is not finished: `premortem` continues it. `chain: passed (stage <stage>)` means the checks are behind the phase.

**Back to the discuss from the stop.** `discuss` refuses a phase past its stage, so in a fresh session ask for `premortem`: at a finished chain it shows the stop again, and answering it with "back to the discuss" writes the stage row and reads `skills/discuss/references/reentry.md` (Back to the discuss of `playbooks/orchestrating.md`). A stage that is not listed here is a stage the table gained: say so rather than guess.
