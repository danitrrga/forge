# fwx and forge command inventory

Facts for the owner's question: is the command system too big to sustain, and should it be simplified. Measured 2026-11-26 on `master` (56a196a). Nothing in the repo was changed.

## Totals

| | Now | After tier 1 and 2 (no product decision) | After tier 3 too (owner's call) |
|---|---|---|---|
| `fwx` commands in `--help` | 59 | 40 shown (47 exist; 7 wave verbs hidden) | 29 shown |
| `forge` subcommands | 23 | 19 (`log` deleted; `lock`, `versions`, `update` become verbs of `toolchain`) | 19 |
| Total shown | 82 | 59 | 48 |
| Lines saved (command code + tests) | | tier 1 about 3,050 (already decided by phase 01), tier 2 about 1,050 | about 13,600 more (walk 8,900, migrate-gsd 4,700), plus about 3,500 of forge profile and update tools if the owner drops them |

Classification of the 59 `fwx` rows: core 16, core-internal 6 (the wave verbs only `wave run` calls), used 14, parked 10 (UI walk), being-removed 7, unused 4 (`decide`, `statusline`, `linear label`, `linear list --waiting`), tests-only 1 (`walk selftest`), duplicate 1 (`wave new`).

What the facts say, in order of weight:
1. Most of the surface is not the problem; the line count is. Two things hold 17,000 of the plugin's lines (with tests): the UI walk (about 8,900) and `migrate-gsd` (4,708). The walk is parked (base context, D171) and 0 of its commands ran in the owner's own sessions in 30 days; `migrate-gsd` has one `.planning/` project left in `~/dev/Projects` to convert.
2. Phase 01 already removes 7 rows (about 3,050 lines). That is the largest decided cut.
3. The 12-row `wave` family is really 4 public commands (`run`, `list`, summary, `remove`/`setup`) plus 7 journal steps that only `wave run` calls through a subprocess (`execute/run.py:334-338, 597, 629, 676-726`). Hiding them from `--help` removes 7 rows and no code.
4. Name collisions that look like duplicates but are not: `fwx review new|read` is the owner's review page (walk.py), `fwx wave review` writes the reviewers' briefs; `fwx report lint` checks a phase report (being removed), `fwx wave report` judges an executor's report. Different jobs, same word. The only real duplicate is `wave new`, which does what `wave run` does in-process before it starts workers.
5. Agents still call old names: 339 refused calls in 30 days (`context-base audit` 62, `plan check` 51, `test` 65, `context-base check` 42, `state decisions` 19, `state new-phase` 17). The refusal line works; the old-name table in `routes.py` (column 2 of every row, `OLD_*`, `refusal`) is still earning its keep and should stay for now.

## How the numbers were taken

- Callers: grep over `plugins/fwx/{skills,agents,workflows,lib,hooks,orca,data,README.md}`, `skills/`, `forge/`, `scripts/`, `hooks/`, `.github/`, `CLAUDE.md`, `CLAUDE.local.md`, `config/`. The table counts files that call the command, after removing its own module (docstrings, usage text), `README.md`, `data/context-map.md`, the router table and `scripts/bench/auto_mode_actions.tsv` (a list of sample actions, not a caller). Hits in code that only name a command in an error message (for example `plan_step.py` telling the agent to run `fwx stage`) are not callers. Orca's TypeScript calls were read by hand (`orca/src/worker.ts:49-55`).
- Tests: lines in test files that mention the command. This is a mention count, not a coverage figure. A command only tests call is `tests-only`.
- Owner's use, 30 days: `main / sub` = Bash tool calls in Claude Code transcripts under `~/.claude/projects/*forge*` (171 session files, 1,051 subagent files; heredoc bodies and quoted strings removed before matching, only known command names counted). `main` is the orchestrator session the owner talks to; `sub` is subagents (executors, reviewers, tests). Neither is the owner typing. Calls that `wave run` makes in a subprocess never reach a transcript. `linear list` and `linear list --waiting` share one count, as do `walk stop` and `walk stop --orphans`.
- Fish history (`~/.local/share/fish/fish_history`): 24 lines contain `fwx ` or `forge `; 0 are `fwx`, and 4 are `forge` commands (`sync`, `doctor`, `toolchain`, `commit`, one each); the rest are `git`/`gh` lines that name the repo. The history is nearly empty because the owner runs everything through Claude. His real shell use of `forge` is hidden in two fish files: `~/.config/fish/conf.d/forge-claude.fish` (every `claude` start runs `forge start`) and `forge-completion.fish` (every tab runs `forge completion`, `forge list --names`, `forge list @ --names`).
- Lines: `wc -l` of the command module and the tests that name it. Where several commands share a module the row says `shared` and the module is counted once. A line range marked `~` is a function span read from `def` lines, not a diff.
- Not measured: the share of `test_state.py` and `test_state_cli.py` that covers `state lint`, `report lint` and `decision list`; the second half of `walk` helpers outside the `cmd_*` functions.

## `fwx` (59 rows)

Class: `core` = the session pipeline cannot run without it; `used` = called by a skill, agent, code or the owner; `being-removed` = phase 01 decisions D1, D3, D7; `parked` = used only by the UI walk, which D171 parks.

| Command | Callers (files) | Test lines | Owner 30d main / sub | Class | Proposal | Lines |
|---|---|---|---|---|---|---|
| `fwx model` | 1 skill file | 6 | 19 / 50 | core | keep | 21 + 126 tests |
| `fwx statusline` | none | 3 | 6 / 9 | unused | DELETE | 70 + 154 tests = 224 |
| `fwx rounds` | 2 skill files | 3 | 8 / 0 | used | keep | 41 (+66 core, in-process) + 221 tests |
| `fwx stage` | 3 skill files | 11 | 107 / 18 | core | keep | 47 (+189 core/stages) + 395 tests |
| `fwx decide` | none | 3 | 0 / 1 | unused | DELETE the CLI row (core/decide.py, 520, stays: wave merge and plan_form call it) | 35 |
| `fwx verify` | 1 agent file, run.py subprocess | 12 | 0 / 3 | core | keep | 73 (+core 899 shared with wave) + tests |
| `fwx discuss` | 2 skill files, 1 agent file | 10 | 7 / 6 | core | keep | 195 + 474 tests |
| `fwx migrate-gsd` | none | 1 | 0 / 57 | used | DELETE after the last conversion (owner) | 2457 + 2251 tests = 4708 |
| `fwx session` | 3 skill files, Orca panel (worker.ts) | 15 | 17 / 11 | core | keep | shared: state.py 710 + commands/state.py 318 |
| `fwx session attach` | 1 skill file | 0 | 19 / 0 | used | keep | shared (above) |
| `fwx phase list` | 1 skill file, Orca panel (worker.ts) | 10 | 27 / 40 | core | keep | shared |
| `fwx phase new` | 3 skill files | 10 | 31 / 2 | core | keep | shared |
| `fwx phase remove` | 2 skill files | 0 | 0 / 0 | used | keep | shared (~30) |
| `fwx subphase new` | 1 agent file | 0 | 0 / 2 | used | keep | shared (~15) |
| `fwx milestone new` | 1 skill file | 2 | 3 / 0 | used | keep | shared (~20) |
| `fwx decision new` | 5 skill files | 17 | 168 / 111 | core | keep | shared |
| `fwx decision list` | none | 4 | 20 / 44 | being-removed | DELETE (phase 01, D7) | <= 82 code (state.py 415-465, commands/state.py 202-232) + test_decisions_in_force 276 |
| `fwx state lint` | 1 agent file | 1 | 1 / 18 | being-removed | DELETE (phase 01, D3) | state.py check_state ~15 + agents/state.md 48 + tests (unmeasured, inside test_state*.py) |
| `fwx report lint` | 1 skill file | 6 | 8 / 0 | being-removed | DELETE (phase 01, D3) | state.py check_report ~15 + cmd_check 11 + tests (unmeasured) |
| `fwx plan lint` | 2 skill files, 3 agent files | 4 | 20 / 103 | core | keep | 124 + plan 517 + plan_form 353 + plan_step 323 (shared by 3 plan commands) + tests 1301 |
| `fwx plan brief` | 3 skill files, 1 agent file | 3 | 49 / 75 | core | keep | shared (above) |
| `fwx plan status` | 3 skill files | 1 | 47 / 16 | core | keep | shared (above) |
| `fwx context new` | subagent_context hook | 2 | 3 / 2 | being-removed | DELETE (phase 01, D1) | commands 150 + context_base 389 + context_audit 245 + hook 143 + data 34 + forge doctor row ~88 = 1049; tests 480+316+493+251 = 1540 |
| `fwx context seal` | none | 0 | 11 / 0 | being-removed | DELETE (phase 01, D1) | in the above |
| `fwx context lint` | forge doctor row (cli.py) | 1 | 30 / 3 | being-removed | DELETE (phase 01, D1) | in the above |
| `fwx context audit` | none | 2 | 0 / 0 | being-removed | DELETE (phase 01, D1) | in the above |
| `fwx linear list` | none | 0 | 1 / 28 | used | keep (28 subagent calls; owner decides if factory stays paused) | commands/linear.py 175 + linear.py 425 shared; tests 633+465+253 |
| `fwx linear list --waiting` | none | 0 | 1 / 28 | unused | DELETE (discuss reads Linear in-process) | ~15 (commands/linear.py 100-110, linear.py waiting) |
| `fwx linear new` | 2 skill files, 1 agent file | 5 | 10 / 1 | used | keep | shared |
| `fwx linear comment` | 1 skill file | 1 | 4 / 0 | used | keep | shared |
| `fwx linear label` | none | 0 | 0 / 0 | unused | DELETE | ~45 (commands/linear.py 116-122, linear.py label 343-) |
| `fwx project state` | Orca panel (worker.ts) | 1 | 0 / 5 | used | keep | 103 + 341 tests |
| `fwx wave` | 3 skill files, 2 agent files | 29 | 14 / 4 | core | keep | commands/wave.py 456 + execute/* 4075; tests 6640 |
| `fwx wave new` | none | 13 | 41 / 1 | duplicate | HIDE from --help (wave run prepares in-process; same flags) | 0 saved |
| `fwx wave run` | 3 skill files, Orca (session.ts, text only) | 37 | 10 / 2 | core | keep | execute/run.py 872 |
| `fwx wave list` | 4 skill files, Orca panel (worker.ts) | 9 | 25 / 29 | core | keep | in wave.py |
| `fwx wave merge` | run.py subprocess | 5 | 3 / 0 | core (internal) | HIDE from --help | 0 saved |
| `fwx wave report` | 1 agent file, run.py subprocess | 5 | 0 / 2 | core (internal) | HIDE from --help | 0 saved |
| `fwx wave review` | run.py subprocess | 3 | 0 / 0 | core (internal) | HIDE from --help | 0 saved |
| `fwx wave findings` | 1 agent file, run.py subprocess | 2 | 0 / 0 | core (internal) | HIDE from --help | 0 saved |
| `fwx wave fix` | 1 skill file, run.py subprocess | 1 | 0 / 0 | core (internal) | HIDE from --help | 0 saved |
| `fwx wave revert` | run.py subprocess | 0 | 0 / 0 | core (internal) | HIDE from --help | 0 saved |
| `fwx wave remove` | 1 skill file | 2 | 2 / 4 | used | keep | execute/cleanup.py 267 |
| `fwx wave setup` | 2 skill files | 3 | 0 / 3 | used | keep | execute/worktree_setup.py 354; tests 897 |
| `fwx base` | 1 agent file | 8 | 26 / 4 | core | keep | execute/base.py 126 |
| `fwx scratch new` | 4 agent files | 19 | 22 / 2 | core | keep | ~15 |
| `fwx walk start` | 1 agent file, workflow | 12 | 0 / 0 | used (parked) | owner: keep or DELETE the UI walk | walk.py 2116 + screenshot.py 219 + ui-walk.js 782 + 2 agents 102 = 3219; tests 5677 |
| `fwx walk stop` | 1 skill file, workflow | 5 | 0 / 3 | used (parked) | same decision | in the above |
| `fwx walk stop --orphans` | 1 skill file, workflow | 2 | 0 / 3 | used (parked) | same decision | in the above |
| `fwx walk ab` | 2 agent files, workflow, screenshot.py subprocess | 7 | 0 / 1 | used (parked) | same decision | in the above |
| `fwx walk pw` | workflow | 4 | 0 / 0 | used (parked) | same decision | in the above |
| `fwx walk check-screens` | workflow | 4 | 0 / 0 | used (parked) | same decision | in the above |
| `fwx walk converge` | 1 agent file, workflow | 12 | 0 / 0 | used (parked) | same decision | in the above |
| `fwx walk selftest` | none | 7 | 0 / 1 | tests-only | DELETE (also if the walk stays) | cmd_selftest 79 + test_walk_selftest 583 = 662 |
| `fwx walk capture` | workflow | 7 | 0 / 0 | used (parked) | same decision | screenshot.py 219 + test_screenshot 405 |
| `fwx control new` | workflow | 3 | 0 / 0 | used (parked) | same decision | in the walk lines |
| `fwx control judge` | 1 agent file, workflow | 8 | 0 / 0 | used (parked) | same decision | in the walk lines |
| `fwx review new` | 1 skill file | 1 | 0 / 0 | used | keep (owner's review page); moves out of walk.py if the walk goes | cmd_review_page ~60 |
| `fwx review read` | 1 skill file | 3 | 0 / 0 | used | keep (as above) | cmd_review_answers ~180 |

## `forge` (23 subcommands)

| Command | Callers | Test lines | Owner 30d main / sub | Class | Proposal | Lines (module + tests) |
|---|---|---|---|---|---|---|
| `forge sync` | SessionStart hook chain, `init`, `new`, `gate.py`, `CLAUDE.md`, new-project skill | 73 | 308 / 216 | core | keep | `forge/sync.py` 407 + `cli.py` `run_steps` + `scripts/sync/*` |
| `forge session-start` | the SessionStart hook row (`hooks.py`) | 19 | 3 / 0 | core | keep | `cli.py` `cmd_session_start` ~56 |
| `forge doctor` | `gate.py`, CI, `CLAUDE.md`, new-project skill, 5 project files | 73 | 131 / 67 | core | keep | `cli.py` doctor rows ~1000 lines (138-1124) |
| `forge test` | CI (`checks.yml`, `select_suites.py`), `gate.py`, `ci-local`, `kit.py` | 82 | 88 / 171 | core | keep | `testgroup.py` 354 + `cli.py` ~190; tests 746 + 276 |
| `forge lint` | CI, githooks, `gate.py` | 4 | 51 / 353 | core | keep | `publish.py` 487 (shared with `commit`) |
| `forge commit` | githooks, `kit.py`, `CLAUDE.md` rule, new-project skill | 6 | 960 / 171 | core | keep | `publish.py` (shared); test_publish 1096 |
| `forge skills` | `update --apply`, `sync_skill_keep.py`, `CLAUDE.md` | 28 | 16 / 2 | used | keep | `skills.py` 769 + `skillpins.py` 162 |
| `forge toolchain` | `update --apply`, `launch.py`, new-project skill | 25 | 56 / 9 | used | keep; becomes the one noun for `lock`, `versions`, `update` | `toolchain.py` 351; tests 661 |
| `forge lock` | `update --apply`, `skillpins.py` | 6 | 16 / 1 | used | MERGE into `toolchain lock` | `lockfile.py` `cmd_lock` ~30; tests 165 |
| `forge versions` | release notes, by hand | 1 | 2 / 0 | used (rare) | MERGE into `toolchain versions` (or `lock --md`) | `lockfile.py` ~31 |
| `forge update` | by hand, bumping pins | 3 | 0 / 2 | low-use | MERGE into `toolchain update`; owner may drop it | `update.py` 427; tests 622 |
| `forge start` | owner's fish `claude` wrapper, every launch; `run`, `new`, profiles | 82 | 0 / 4 | used (owner, daily) | keep | `launch.py` 667 (shared with `switch`) + `profiles.py` 607 |
| `forge list` | owner's fish completion, every tab; `configure.py` | 58 | 13 / 27 | used (owner, daily) | keep | `configure.py` 985 (shared with `config`) |
| `forge completion` | owner's fish `forge-completion.fish` | 3 | 3 / 1 | used (owner, daily) | keep | `completion.py` 294 |
| `forge config` | by hand; selector screen | 51 | 12 / 20 | used | keep | `configure.py` (shared) + `selector.py` 228; tests 957 + 279 + 255 |
| `forge new` | new-project skill (17 mentions) | 86 | 4 / 21 | used | keep | `new.py` 835; tests 1648 |
| `forge init` | first run of a checkout | 19 | 0 / 0 | used (first run only) | keep (public product) | `cli.py` `cmd_init` ~155 |
| `forge uninstall` | public product, tests | 19 | 0 / 8 | tests-mostly | keep (public product) | `uninstall.py` 530; tests 608 |
| `forge metrics` | new-project skill, project files | 16 | 11 / 15 | used | keep | `usage.py` 546 + `cli.py` ~175 + `scripts/metrics/*` 806 (+508 test); tests 277 + 426 + 274 |
| `forge switch` | new-project skill; `launch.switch` | 42 | 0 / 4 | low-use | owner: keep or drop with `run` | `launch.py` 533-580 ~47; test_switch 815 |
| `forge run` | new-project skill; headless profile session | 43 | 2 / 3 | low-use | owner: keep or drop with `switch` | `run.py` 155; test_run 597 |
| `forge shim` | prints the fish function the owner installed | 11 | 0 / 3 | used (owner, once) | keep | `shim.py` 96; test_shim 337 |
| `forge log` | none (only its own parser) | 13 | 0 / 0 | unused | DELETE | `cli.py` `cmd_log` 1304-1377 = 73; `test_journal.py` 205 covers the journal writer too, so only part goes |

Duplicates in forge: `lock`, `versions`, `update` and `toolchain` are one concern. `update --apply` already runs `toolchain --fix`, `skills --apply` and `lock --apply` in sequence (`update.py`), and `versions` only prints the lock and the pins together. Four top-level names, one noun. No code is saved by merging; the listing loses three rows and the grammar matches fwx's (tool, object, verb).

## Proposed command set

### Tier 1: phase 01 (decided, listed so the totals add up)

Delete `fwx context new|seal|lint|audit` (4), `fwx decision list`, `fwx state lint`, `fwx report lint`, with their modules, the `state` agent, the SubagentStart hook, forge's `context_base_row` doctor check and their tests. About 1,230 code lines and 1,816 test lines (`test_context_base` 480, `test_context_audit` 316, `test_subagent_context` 493, `test_context_base_row` 251, `test_decisions_in_force` 276). `fwx stage`, `plan_step.py` and `execute/run.py:277-281` read the base context today and change in the same phase.

### Tier 2: no product decision, delete or hide now

| Change | Why | Lines saved |
|---|---|---|
| Delete `fwx statusline` | No caller anywhere; the status line is `ccstatusline` (`~/.claude/settings.json:310`); 6 main and 9 subagent calls in 30 days | 70 + 154 = 224 |
| Delete the `fwx decide` row | README and a playbook name it; no skill, agent or hook calls it; `wave merge` and `plan_form` call `core/decide.py` in-process, which stays | 35 |
| Delete `fwx linear label` | No caller, no transcript call | about 45 |
| Delete `fwx linear list --waiting` | No caller; `fwx discuss` reads what waits in Linear in-process | about 15 |
| Delete `fwx walk selftest` | Only README and tests call it | 79 + 583 = 662 |
| Delete `forge log` | No caller, no call in 30 days | 73 |
| Hide `wave new|merge|report|review|findings|fix|revert` from `--help` | Only `wave run` calls them (a subprocess so each step is journaled); `wave new` duplicates `wave run`'s own preparation. Keep them routable | 0 lines, 7 rows |
| Fold `forge lock|versions|update` into `forge toolchain` verbs | One concern, four names | 0 lines, 3 rows |

Tier 2 total: about 1,050 lines, 13 rows gone or hidden.

### Tier 3: the owner decides

| Question | Facts | Lines |
|---|---|---|
| Keep the UI walk (10 rows: `walk start|stop|stop --orphans|ab|pw|check-screens|converge|capture`, `control new|judge`)? | Parked by D171. 0 main-session calls in 30 days, 5 subagent calls (`walk stop` 3, `ab` 1, `selftest` 1). `test_walk` alone is 3,224 lines and, with `test_ui_walk_workflow`, are named with `test_worktree_setup` as the slowest files in CI (`checks.yml:90`: 290 s). `PROJECT.md` lists the UI walk as part of what makes the output look good, so this is direction, not cleanup. If dropped, `review new|read` (about 240 lines) move out of `walk.py` and stay | 3,219 code + 5,677 tests = about 8,900 |
| Delete `migrate-gsd` once the last project is converted? | One `.planning/` directory is left under `~/dev/Projects`; 57 subagent calls in 2 sessions this month (the project-o and home-server conversions). GSD is out of forge and the machine (D176) | 2,457 + 2,251 = 4,708 |
| Keep `forge switch` and `forge run` (session profiles)? | 0 and 2 main-session calls in 30 days; `forge start`, `list` and `completion` are used daily through fish and are not part of this question | 47 + 815 + 155 + 597 = about 1,614 |
| Keep `forge update`? | 0 main-session calls, 2 subagent calls | 427 + 622 = 1,049 |
| Keep `fwx linear list`? | No skill or agent calls it; 1 main and 28 subagent calls (shared count with `--waiting`); its owner is the paused factory | shared with `linear.py` |

### The resulting `fwx` surface after tiers 1 and 2 (40 shown)

`model`, `rounds`, `stage`, `verify`, `discuss`, `migrate-gsd`, `session`, `session attach`, `phase list|new|remove`, `subphase new`, `milestone new`, `decision new`, `plan lint|brief|status`, `linear list|new|comment`, `project state`, `wave` (summary), `wave run|list|remove|setup`, `base`, `scratch new`, the 10 walk/control rows, `review new|read`.

### The resulting `forge` surface (19)

`sync`, `skills`, `doctor`, `metrics`, `test`, `toolchain` (with `lock`, `versions`, `update` as verbs), `start`, `list`, `config`, `switch`, `run`, `shim`, `session-start`, `lint`, `commit`, `init`, `new`, `completion`, `uninstall`.

## Not changed by any tier

The core pipeline (`session`, `phase new`, `stage`, `decision new`, `plan *`, `wave run`, `verify`, `base`, `scratch new`) is called by every session and reached by Orca's panel (`fwx session --json`, `phase list --json`, `wave list --json`, `project state`). `routes.py` (179 lines) is the single table behind all of it and is not a cost worth cutting: the listing is generated from it. Hiding a row needs a small `hidden` flag that the table does not have today.
