# Context: 02-simplify-commands

**Status: not started; the discuss is next, in its own session, long by default (phase 01 closed; the problems backlog
cleared on 2026-11-28, PRs 284-290). Its open questions and their evidence: `research/owner-choices.md`.**

**Open for the owner before or with this discuss (2026-11-28):**
- `/fwx:setup-docs` (Linear DTC-151): option A is decided. It is its own owner-only skill, holds a conversation with the owner
  that reuses the discuss's rounds and read-back, and writes `project.md` and `durable/`. The finished design is reviewed with
  the owner before any agent builds it. The branch `feat/fwx-setup-documents` is the rejected first draft (closed PR 282):
  never reopen it. Gemini 4 Neon's review of that draft is a comment on DTC-151.
- `/fwx:gather-context` should also read the project's open Linear issues, where a session's hand-off lives (DTC-154, needs
  his yes).

**Handed to this phase by the problems orchestrator (2026-11-28), because they overlap the split of the session skill:**
- DTC-144: free text (the owner's words, findings) is pasted into double-quoted `--why`/`--reset`/`--source` arguments, so a
  backtick or `$(...)` in it runs. Its proposed fix: each fwx command takes `--why-file -` on stdin, and the split skills use it
  everywhere.
- DTC-145: the part report reads its outside items and Linear keys from two sources. The `filed:`/`outside:` stage-row prose
  of the session text goes once `integrate._kept` keeps the keyed items.
- DTC-128: closing a phase that `migrate-gsd` brought in as open; it waits for the discuss's decision on the GSD converter.

## Intent
Simplify fwx's and forge's command set, which has grown past what can be sustained (fwx: 59 commands over 25 objects; forge: 23
subcommands). The question that decides each command: when does a command earn its place, rather than an agent doing the task by
hand? Weigh each command's impact against its cost of maintenance (fix commits, test lines, CI time, breakage when Claude Code or
Orca change; the owner, 2026-11-26: "also take into account cost of maintenance of code"). Keep a command where it gives the most impact (what must be deterministic, what an agent gets wrong by hand, what is run
often); delete or merge the rest. A big simplification, run before the UI walk so the walk is rebuilt on the smaller set.

## What the research found (council of four, 2026-11-26)
- **The rule, agreed by the history and referents angles:** a command earns a public slot only at (1) an evidence gate an agent's
  own report cannot prove and agents got wrong by hand more than once (`fwx base`, `fwx verify`, the gate), (2) an outside
  process with a lifecycle (`fwx wave run`, Orca workers, a browser), (3) bulk generation or parsing (`forge sync`, `metrics`), or
  (4) what the owner types (`forge start`, `list`, `completion`). Everything else is prose with git, `gh` or a file read, or code
  inside a runner. pstack has 3 workflow commands and deleted its own bookkeeping CLI; marshal 2; Pocock 0; Every 5.
- **Most impact per line:** `forge commit`, `lint`, `doctor`, `test`, `sync`, `fwx base` and `scratch new` are 69% of the 1,242
  simple calls of the last 30 days; `fwx base` stopped four wrong-base starts. Commands that only print JSON cost more than they
  save (`fwx project state`: 7.2 KB for one PR, against 71 B from `gh`).
- **The size is in two places:** the old UI walk (about 8,900 lines, 411 s of CI, parked) and the GSD converter (4,708 lines, one
  project left to convert).
- **Range of proposals:** the inventory 82 to 59 without a product decision (48 with); the per-command critique 26-29; the
  referents about 15-17 for fwx and 11-13 for forge.
- **Maintenance, last 60 days** (`research/maintenance-cost.md`): the wave engine 85 commits, 44 of them fixes (core, kept); forge's
  `cli.py` 28 fixes; the old walk 30 fixes (`walk.py` 16, `ui-walk.js` 14) and 3,807 test lines; the GSD converter 16 fixes for
  one remaining customer; most small commands 0 fixes but 150-1,350 test lines each.
- **For the owner in the discuss:** delete the old walk now or when phase 03 replaces it; the converter after the last
  conversion; forge's selector screen, `metrics`, `switch`, `run`, `update`; `fwx linear new`.
- **Requirement (owner, 2026-11-27): one skill per step he takes by hand.** "I think it's much better to chop the skill in
  multiple skills for individual steps so it's much more controllable for me in the day-to-day. So, for example, I want to only
  gather context about something but maybe not start a phase or discussion, then I would need a separate skill for this." The
  skills he calls (`/fwx:gather-context`, renamed from `recall` on 2026-11-27, `/fwx:discuss`, `/fwx:session`) are weighed here
  with the commands: each step he may want alone (gather context, discuss, plan, run a part, review) gets its own skill, and none
  starts the next step by itself.
- **Requirement (owner, 2026-11-28): a discuss is long by default.** "no, i dont want the discussion to be quick discussions
  have to be long by default. Its important to find the right approach and alignemtent with ai." Said when a prepared page was
  offered to make this discuss quick; nothing prepared before a discuss stands in for it or puts a recommendation before his
  view. The `/fwx:discuss` skill as it is split here keeps that.

## Research
- `research/commands-inventory.md`: every command, who calls it (skills, agents, code, tests, the owner's shell and sessions),
  its class and a first proposal.
- `research/council-*.md`: independent evaluations (Claude and Gemini agents), each from one angle.
