# UI walk: ours against marshal-factory-v2's `verify` skill

Read 2026-12-21. Ours: the `fwx` repository at 9f6ce5e (2026-12-19), paths relative to it. Theirs: v2 at 641b310 (2026-12-17), paths
relative to `src/.claude/skills/verify/`. Other projects are "project A" and "project B".

## Result

**The rebuilt walk has never run against a real app, as far as this machine shows.** No failure of the current walk exists, so none could
have been prevented. The browser log is already in the walkers' instructions.

## 1. Real walks

| Walk | When | Real runs found |
|---|---|---|
| A project skill (another driver, own script) | 2026-10-14 to 10-21, project A, a web app | 8 walk folders and 1 closing check |
| fwx's first walk (deleted 2026-12-05, PR 351, 8,878 lines) | 2026-11-10 to 11-23 | rehearsals only; one record says 8 live walks never found the planted fault, another that 3 of 16 found it |
| Today's walk (PR 381, merged 2026-12-09; own Orca worktree since PR 411, 2026-12-13) | since 2026-12-09 | **0** |

Evidence for the 0:
- No `ui-walk/<N>-<K>/` run folder, `tramos.json`, `down.json`, `verified-*.json` or `contradicted.json` in any checkout under the projects
  and Orca workspace folders. The `03-ui-walk-orca-*` runs in forge's `.git/fwx/runs` are the waves that built the walk.
- 1,994 local agent transcripts: every `fwx walk` command since 2026-12-08 is a build or review probe on a scratch folder, text inside
  another command, or one `walk stop --dir` sweep (2026-12-14). None is a `walk start` on a project.
- No project declares `app_run`: 0 in the stack's `config/` and 0 in the projects' `.claude/fwx.json`. Without it `start` is a NOT RUN
  (`lib/fwx/commands/walk.py:171-176`).
- This laptop has no accepted driver. `walk._driver()` called here answers `no agent-browser 0.43.0 (found: none)`. The stack's
  `config/toolchain.json` does not list agent-browser (only `examples/toolchain.json:20` does). Orca bundles 0.43.0, and `_driver` never looks there.
- No `plan.md` found holds `ui: true`, the trigger in `skills/execute/references/ui-walk.md:6`.
- PR 381's own text: "The walk against a real app was not run before the merge"; "the suite drives a fake agent-browser".

What the project A walks found (their reports, not re-checked):
- Where a report gives a total it is 11 to 25 confirmed defects per language pass (17, 11, 13, 25, 12). Most are minor or cosmetic.
  At least one was data loss: Enter in two fields did not save, found by reloading (2026-10-19).
- Missed by every walker, seen by the verifier: a wrong tab title that came and went (2026-10-14, English), and an id in the wrong font
  (2026-10-19, both passes).
- Wrong: each pass dropped 1 to 4 whole findings where it gives a count. On 2026-10-19 the API went down mid-walk and 14 findings could not be checked.
- Time: not recorded in the reports.
- What fwx's first walk cost: about 14 USD for three acceptance passes (PR 103); 12.7 minutes for one walk that found its planted fault
  (PR 198); 13 minutes spent on pages that answered 404 (PR 126).

## 2. Browser log

Already there:
- The allow-list has `console`, `errors` and `network` (`walk.py:419-421`), with `route`, `unroute` and `requests` for `network` (`:426`).
  `har` and `request <id>` are refused.
- `agents/ui-walker.md:15` tells every walker to read all three after an action, and `:52` repeats it for the breaker. The verifier has
  the same verbs (`agents/ui-verifier.md`, mode `verify`, second paragraph).
- Tested here with the real 0.43.0 on a toy page, two pages in one session. `console`, `errors` and `network requests` kept both
  pages' entries after the navigation. `network requests --status 400-599` listed the 404s and 500s. A refused connection shows in
  `network requests` with no status, so the status filter hides it.

The driver therefore keeps the log for the life of the session. What we lack is a file: `walk stop` closes the sessions and it is gone.
v2 writes `browser.log` through four Playwright listeners (`scripts/drive.ts:41-47`). 1 of its 28 checks asserts on it (`checks/health.ts:147-148`);
for the rest, prose tells the agent to read it (`SKILL.md:156`, `features/README.md:24`).

Findings we missed that a kept log would have caught: **0 found**. The known misses were a title and a font. The one finding about failed
requests (2026-10-19: a deleted item's address asked 3 times, 6 console errors) was reported by a walker.
Smallest version: nothing to add. If a real walk ever misses one, `_stop_run` could save the three outputs per session before `close`
(`walk.py:302`), about 5 lines.

## 3. Stale build

- `run.json` does not record the commit. `_make_worktree` reads the sha (`walk.py:263`) and keeps only path, branch and id (`:257`).
- With Orca, the app runs in a fresh worktree made at HEAD, and `spawn.create` checks that HEAD (`lib/fwx/execute/spawn.py:50-57`). Nobody else
  works there, the walk stops before any fix (`ui-walk.md` step 6), and the recheck gets a new worktree at the new head (step 8).
- `start` refuses when something already answers at the url (`walk.py:360-361`), so an old server left running cannot be walked.
- Without Orca the app runs in the part's worktree, where the tree could move. No such run exists.
- What stays open is a project whose own `up` command serves an old build.

v2 builds its server from the checkout being edited, and the server stays up across edits: `up.sh:56` stores the commit, `doctor.sh`
prints a WARN when HEAD or the count of changed files differs. It warns only; the exit code does not change.

Walks of ours that judged an old build: **0 found**. Project A's reports name the served commit from 2026-10-15 on; the 2026-10-14 ones name
only the container's build time. One related case outside any walk: project B's sign-in test script ran against a server holding an old build,
and it was read as an auth timeout (recorded 2026-08-18).

## 4. Scripted checks, and stored state after a click

v2: 28 check scripts (3,360 lines), 20 feature files and an index (881), 1,635 lines of scripts to start, seed, fake services and drive.
- Each check clicks one fixed path of that one product by role and visible name, then most read the database through `db.sh` (36 lines,
  read-only transactions). `new-job.ts` compares the page with the event log and fails on a repeated stream version.
- They assert known behavior, do not look for unknown defects or judge a screen, and are tied to the product's copy and flows: 268 commits touch the skill since 2026-12-07, merges included.

For us they would replace nothing: fwx has no app of its own, so such scripts belong in each project's tests.

Stored state: our walkers must prove a change by `reload` and in every place the app shows it (`ui-walker.md:46`); the verifier the same
(`ui-verifier.md`, "counts only after `reload`"). That is how project A's data loss was found. A database read would catch
a wrong stored value that the page shows as right. Cases of ours: **0 found**.

## 5. What could go

| Piece | Lines | What the record says |
|---|---|---|
| Verbs no agent text names in its instructions: `vitals`, `a11y`, `pushstate`, `pdf`, `highlight`, `storage`, `mouse`, `drag`, `keyboard`, `download`, `eval` | names, plus special cases in `_vet` (`walk.py:453-498`), `VALUE_FLAGS`, `CAPTURE` | `vitals` and `a11y` needed three rounds of url fixes on 2026-12-08 (e251309, 2d6ce11, f08fd84) |
| The same-app url check (`_origin`, `_same_app`, the `urls` table) | about 20 | PR 381: a guard against a mistake, "not a boundary (eval, clicks and links navigate anywhere)" |
| `stop`'s ending of a daemon that outlives `close` (`_ours`, half of `_stop_run`) | about 30 | came from review rounds; no leftover daemon recorded for today's walk |
| A worktree of its own (`_make_worktree`, `_drop_worktree`) | 40 | never used for a real walk; it is also what answers question 3 |
| Tests and the fake driver | 896 + 186 | more than the 621 lines they test |

v2 has none of the first three: its scripts are trusted, use Playwright directly, and stop processes by stored group id. Its harness is
larger than ours overall (5,876 lines without `SKILL.md`, against 1,824 for our six files), so it does not show a smaller walk, only a different one.

The whole walk is the other candidate: 1,824 lines and 0 real runs in 12 days. Against that, project A's skill shows that walks of this
shape found real defects, one of them data loss.

## Files read

Ours: `walk.py`, `ui-walker.md`, `ui-verifier.md`, `ui-walk.md`, `docs/agent-guide.md` (walk parts), `spawn.py:21-66`; `test_walk.py` by search only.
Theirs: `SKILL.md`, `scripts/drive.ts`, `scripts/doctor.sh`, `scripts/db.sh`, `checks/new-job.ts`, `features/README.md`; the other checks by count and search.
History: PRs 103, 125, 126, 144, 198, 351, 381; phase 02's `council-history.md`; headers and matching lines of project A's reports.

## Unproven

- Could not look at the Linux side of this machine (WSL): the command guard refused the command. fwx has been run there, so a walk could exist there.
- Could not look at forge's old data history (`.forge-data.git` is not in this checkout), so "8 walks" and "3 of 16" are quoted from
  `council-history.md` and PR 144, not from their source.
- Linear issues about the walk were not read (GitHub has none in either repository). Transcripts cover this Windows account only.
- The line counts marked "about" in question 5 are estimates; nothing was deleted to test them.
