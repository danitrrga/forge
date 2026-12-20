# Council: cost from the agent's side

Measured 2026-11-26 on `master` 56a196a. Tokens are bytes / 4. Transcript figures: Bash calls in `~/.claude/projects/*forge*`, last 30 days (1,566 files), simple one-command calls only (no heredocs). By-hand costs are estimates unless marked "measured".

## Recommendation
Keep a command only if it is (a) a **gate** an agent cannot reproduce (checks over 883 files, exit codes at a sha, legal stage moves), (b) a **per-launch or per-commit step** that runs hundreds of times and must not be skipped or mistyped, or (c) a **driver that keeps orchestration out of a model's context** (`wave run`). A command that only prints what one or two file reads or one `gh --jq` give is cost, not saving: its token saving is under 1k and its help line and skill text are paid by every agent that reads them. Impact per line kept, best first:
1. `forge commit`, `forge lint`, `forge doctor`, `forge test`, `forge sync`: `commit`, `lint`, `test` and `sync` are 4 of the 6 most-called commands (295, 93, 76, 75 calls); `lint`, `doctor` and `sync` cannot be done by hand (see table).
2. `fwx base` and `fwx scratch new` (141 lines): one call each per executor, replies of 31 and 116 bytes, 4 distinct wrong-base stops in 30 days. Cheapest line in the system; merge them into one step 0.
3. `fwx wave run` (+ hidden verbs), `fwx stage`, `fwx plan brief|status|lint`, `fwx decision new`, `fwx verify`: gates and drivers; large (wave about 5,000 lines) but the one place code replaces a long agent loop.
Lowest impact per line: `project state`, `wave list --json`, `decision list`, `statusline`, `decide`, `linear label|list --waiting`, `walk selftest`, `context *`, `model`, `rounds` (see below).

## The command surface costs less than the text around it
- `fwx --help` 6,020 B (about 1.5k tokens, 75 lines); `forge --help` 3,321 B. Read only when an agent runs them: 42 bare `fwx --help` calls since the rename (14 main, 28 sub), about 135 `fwx <object> --help`; includes agents working on the CLI itself and the councils, so an upper bound (regex over transcripts, not split further).
- Skill, agent and playbook text (`plugins/fwx/{skills,agents,playbooks}`): 159,559 B in 28 files; 24 files name a command, 144 mentions; lines naming a command hold 58 KB of it (36%, long lines, so an upper bound). `skills/session/SKILL.md` 28,340 B (53 mentions, about 7k tokens each session). Always-loaded skill and agent descriptions: 4,148 B.
- `agents/executor.md` is 11,979 B and is read at each of about 148 launches (148 `scratch new` calls in 30 days), about 1.8 MB (about 440k tokens); only two commands (`base`, `scratch new`) are things the executor runs.
- Largest cost in the neighbourhood is not a command: the SubagentStart base context (`framework-discuss/context-base.md`, 7,090 B) was in 716 of 1,053 subagent launches, about 5.1 MB (about 1.3M tokens), 4.8 times the 1.07 MB of output of every simple fwx/forge call put together (1,242 calls). Phase 01 D1 removes it.

## Old-name refusals: the 339 is not reproduced
- 1,589 Bash calls in 30 days name an old command in their text, but about 1,320 predate the rename (2026-11-13, `d963ba0`, when those names were valid) and 252 are undated; only about 18 are after 2026-11-14. The inventory's 339 looks like the text count, not refusals.
- Refused results (line `fwx <old>: now '...'` returned by a Bash call): 11 in 30 days. 8 were the rename day itself (grammar tests and the rehearsal). After it, 8 more: 6 by subagents (`state list` x2 in the project-o/home-server conversion 11-17, `context-base --help` 11-20, `state new-phase` 11-21, `playbooks tree` 11-23, `walk down` 11-24) and 2 by me while probing today. 0 from the main session. No old name appears in a skill, agent, playbook, workflow, README or CLAUDE file today (grep over the old-name table of `routes.py`, 0 hits).
- So the refusal line saved about 6 stumbles in 12 days, each costing one extra call. The 37-name table (`routes.py`) is cheap but its recorded benefit is small; a briefs-written-before-the-rename cause is likely for 11-17 and 11-21 (not checked).

## Per command group (measured = transcript or run; est. = my estimate)
| Group | What it replaces by hand | Saving | Wrong-result risk removed |
|---|---|---|---|
| `forge commit` (295 calls, 245 main, reply 75 B) | `git --git-dir=.forge-data.git --work-tree=. add/commit` per path, plus choosing the history | 2-3 calls and about 150 tokens per commit (est.) | Committing into the wrong history; lint hook still runs |
| `forge lint` (93 calls, reply 81 B) | nothing: 30 patterns over 883 files | cannot be done by hand | personal data published; its failures are real catches (11-24 `workflow-tree.excalidraw:15498 [home path]`) |
| `forge doctor` (34 calls; bare 7,440 B, 53 lines, 45 PASS) | nothing: about 48 rows (about 1,000 lines of code) | cannot be done by hand | broken setup; but 85% of the bare output is PASS lines: a non-PASS-only default would cost about 1 KB instead of 7.4 KB (est.) |
| `forge sync` (75 calls) | writing 16 projects' settings by hand | cannot be done by hand; bare dry-run is 12,258 B (159 lines), scoped `forge sync forge` 1,462 B | wrong settings file overwritten |
| `forge test` (76 calls) | a loop over `tests/test_*.py` | 3-4 calls; keeps nice 19 and parallel jobs | missing a suite, wrong exit code |
| `fwx base` (138 calls, 31 B median) | `git rev-parse HEAD`, compare, move a fresh worktree, run worktree setup | 2-3 calls | measured: 4 distinct "wrong base: HEAD x, expected y" exit-42 stops 2026-11-23 before any executor wrote (`council-history.md` counts about 2 independent mistakes) |
| `fwx scratch new` (148 calls) | `mkdir -p .fwx-agent/R/U/tmp` plus a `*` .gitignore | 1 call, about 0 tokens | a typo path under `.git` (Claude Code blocks it) |
| `fwx session --json` (2,253 B) / `phase list` (609 B, 23 lines) / `discuss --json` (2,287 B) | `ls` of phases, last row of each `audit.tsv`, `fwx.json` (4,124 B), the session binding in `.git/fwx` | 4-12 reads replaced by 1; about 500 tokens in, versus about 1-3k by hand (est.) | wrong phase bound; unbound session prints a 2 KB list of 10 absolute paths |
| `fwx stage` (data/stages.json 1,458 B) | appending an `audit.tsv` row | tokens none | an illegal move: measured `premortem -> plan is not in data/stages.json` |
| `fwx plan brief` (977 B for a pre-mortem) / `status` / `lint` | the paths and counts typed into the launch prompt | brief stays out of the orchestrator's context; about 250 tokens | stage gate, counted decisions in force, the round check (measured in a toy copy: `round: 1 in the file, but this is round 0`) |
| `fwx decision new` (23 calls) | TSV append with tabs, id, UTC time | 1 call | tab or newline inside a field breaks the table (est.) |
| `fwx decision list` (34 calls, 230,427 B returned, median 5.5 KB, max 16 KB) | `cat decisions.tsv` (phase 01's file: 4,433 B) | none: the file read is no bigger | raw read shows superseded rows; `plan brief` keeps the in-force count in code. Largest output of any fwx command: D7 cuts nothing of value |
| `fwx wave run` family (`wave` 4,075 + 456 lines) | the orchestrator launching, tracking, merging, gating and journaling N workers in its own context | not measured: no by-hand baseline exists; reply of a run step 427 B median | skipped gate, lost run on a dead orchestrator (`wave run --resume`) |
| `fwx project state --json` (7,230 B for 1 open PR) | `gh pr list --json ... --jq` (71 B measured; raw JSON 4,416 B) | negative for an agent: 100x larger; its consumer is the Orca panel (`worker.ts`) | none |
| `fwx wave list --json` (12,295 B, one line) / text (996 B) | reading journals | Orca-only in practice | none |
| `fwx model` (21 lines) | reading `fwx.json` | 1 call; roles list in the error is 307 B | wrong model for a role |
| `fwx linear *`, `statusline`, `decide`, `rounds` | MCP `linear-forge`, `ccstatusline`, in-process | `linear list` 1,171 B median; others negligible | none measured |
| `forge start|list|completion|config|new|toolchain|metrics` | owner's fish wrapper and tabs (`start`, `list`, `completion` run on every claude start or tab); agents call `new` 4 times, `start` 2 | agent-side saving small; their value is the owner's | not agent-side |

## Findings that decide
1. **Impact comes from gates and from steps run per launch or per commit**, not from the number of verbs: 5 forge commands plus `fwx base`/`scratch new` account for 859 of the 1,242 simple calls (69%) with replies under 120 B except `sync` and `doctor`. The reads that return JSON (`session`, `discuss`, `project state`, `wave list --json`) cost the agent 2-12 KB each; two of them are for Orca's panel, not for an agent.
2. **Two cheap cuts of agent cost with no loss**: `forge doctor` and bare `forge sync` print 7-12 KB where the answer is "0 failures" or a scoped 1.5 KB; and `base` plus `scratch new` are two calls for one step 0.
3. **The 339 refused calls is not a cost today** (about 6 agent stumbles in 12 days, 0 from current instruction text); dropping the old-name table is a low-risk cut, keeping it a low-cost one. Decide on the code lines, not on the refusals.

Not checked: by-hand baselines for `wave run` and `verify` (no way to run the pipeline by hand here); other projects' use of fwx (forge transcripts only); how often the executor's 12 KB is read from cache; whether any of the 252 undated old-name calls were refused.
