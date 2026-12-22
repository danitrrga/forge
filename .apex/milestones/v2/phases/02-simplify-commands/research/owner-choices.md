<!-- referent: none, own text: a summary of this folder's research for the owner's discuss -->
# Phase 02: the open questions for the discuss, and the evidence on each

Gathered 2026-11-28 from this folder's research and live checks, then checked by Gemini 4 Neon (13 findings, all fixed
here). An input to the discuss, not a substitute for it: the discuss is long by default (owner, 2026-11-28: "discussions have
to be long by default. Its important to find the right approach and alignemtent with ai"). Each question is taken up in turn,
the owner's view first; no recommendation is written here, so none comes before his view (the discuss skill's round one).

## Phase 02: simplify the commands

1. **The rule for keeping a command.** A command stays public only if it is (a) a gate whose evidence an agent cannot fake
   (`fwx base`, `fwx verify`, `forge lint`), (b) a driver of an outside process (`fwx wave run`), (c) bulk generation
   (`forge sync`), or (d) something you type. Everything else becomes skill text using `git`, `gh` or a file read, or code
   inside the runner. The history and referents councils state this rule (`council-history.md`, `council-referents.md`); the
   cost council reaches the same cut by measuring. fwx has 52 commands today (`fwx --help`); the proposals range from 13-14 to
   29.

2. **One skill per step you take by hand** (your requirement, 2026-11-27). You can call two today: `/fwx:gather-context` and
   `/fwx:discuss`. `pre-mortem`, `plan`, `post-mortem` and `session` are marked not callable by you (`user-invocable: false`)
   and run only inside `/fwx:session`, which carries critiques, plan, execution, UI walk, review and close.

3. **The old UI walk** (8,645 lines). Phase 03's plan (passed its post-mortem; waits on items 8-10 below) deletes it in its
   first two tasks and rebuilds the walk in at most 1,300 lines on Orca.

4. **The GSD converter** (`fwx migrate-gsd`, 2,457 lines plus 2,251 of tests, 16 fixes in 60 days). No project needs it any
   more: project-h, the last one, already runs on `.apex/` (phase 08 in progress); a leftover `.planning/` folder sits beside
   it.

5. **Profiles (`claude @NAME`).** Your fish history (701 commands) has no `claude @NAME` launch and no typed `forge` command.
   In 30 days agents called `forge switch` 0 times (4 from subagents) and `forge run` 2 times (3 from subagents). Three
   projects define profiles, one with real overrides (project-p). The fish shim runs `forge shim --check` then `forge start` only
   for `claude @NAME`. Do you still want profiles?
   - If no: `switch`, `run` and `shim` go with the profiles part of `start` and the shim file; `start` stays for the
     launchers in `config/forge.json`, and `list` and `completion` stay for tab completion.
   - If yes: `start` stays and could take in `shim --check`. `switch` and `run` (1,614 lines with tests) are separate from
     whether profiles stay.

6. **Other forge commands.**
   - `forge update` (1,049 lines with tests; 0 calls from main sessions, 2 from subagents in 30 days); without it, pins are
     bumped by hand.
   - `forge config`'s selector screen (762 lines with its tests); `config --on/--off` stays. Nobody used it in 30 days.
   - `forge metrics` (about 3,000 lines) is what `skills/new-project/references/profile-review.md` runs to build its verdict
     page. Do you want to keep the measured profile review?
   - Proposed to keep by every council: `sync`, `doctor`, `test`, `lint`, `commit`, `skills`, `toolchain` (taking in `lock`),
     `init`, `new`, `uninstall`, and `session-start` (hidden, the hook's entry). Proposed to go: `log` and `versions` (a file
     read does them).

7. **Commands only the paused factory uses.** `fwx linear list`, `linear comment`, `linear label`, `decide` and the
   "waiting" list exist for the factory (phase 07), paused until fwx proves itself.

## Before or with the discuss

- **`/fwx:gather-context` reads the project's open Linear issues even with no topic named** (DTC-154). Today it sweeps
  Linear only for a named topic; this morning's first brief, run with no topic, missed the hand-off kept there and
  recommended pushing the draft you had rejected (`feat/fwx-setup-documents`).
- `/fwx:setup-docs` (DTC-151): option A is decided; its design waits for a conversation with you before any agent builds it.

## Phase 03 (UI walk on Orca): three answers its plan waits for

8. **Captures only from Orca while its window is on screen**, no second headless browser; when Orca is not on screen the walk
   prints NOT RUN (exit 77) instead of passing.
9. **project-a is not walked for now**: its app runs inside its rig's isolated network, so Orca's browser cannot reach its ports
   until project-a exposes them on `127.0.0.1`; the walk prints NOT RUN for it and a Linear issue tracks it. personal-web and
   project-p keep working.
10. **"Before and after captures" means one pair per fix** (the screen before the fix and after it), not the base commit
    against the finished build.

Phase 03's plan was written before phase 02; if phase 02 removes a command it uses, the plan is replanned before it runs.
