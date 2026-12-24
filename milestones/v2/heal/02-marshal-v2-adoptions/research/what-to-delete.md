# What fwx could delete, and what v2 has that we had not listed

fwx at `9f6ce5e` (paths relative to its repository), v2's source as unpacked (paths start `v2:`). `orca/` and the Linear module are left out.

**How it was checked.** For each command: a grep for `fwx <name>` over skills, playbooks, agents, data, templates, `lib`, `gate`, `.github`,
the guide and forge's own code. For each of 1,387 functions and constants: a second mention anywhere in the code. For use: the journals
of the 90 run folders (82 have a `state.json`, 658 recorded steps).
**What the journals cannot show:** they hold only the steps `fwx wave run` makes itself (`merge`, `report`, `review`, `findings`, `fix`).
A command an orchestrator typed (`rounds`, `tags`, `walk`, `phase`, `agent`) leaves no trace there, so for those only "no caller" is proven.

## 1a. Dead: no caller at all

| What | Where | Lines | How checked |
|---|---|---:|---|
| The lint of workflow scripts | `lib/fwx/lint_models.py` | 333 | Nothing imports or runs it: no test, no CI job, no guide line. It reads `workflows/*.js`; that folder is gone (`022c493`, `f9c7605`) and its suite was deleted in `5c47541`. Its check of `agents/*.md` would still work, but nobody runs it |
| The stub that ran those scripts | `tests/workflow_stub.mjs` | 221 | Named only by itself |
| The session rubric | `docs/session-rubric.md` | 115 | Named by no other file |
| The style playbook | `playbooks/style.md` | 65 | No skill, agent, playbook or brief names it; only the guide's list and `tests/test_model.py:85-126` (42 lines), which checks its table. Lines 26, 30 and the `log()` section describe the deleted scripts. The one live rule, the stage heading, is also in `playbooks/orchestrating.md:8` |
| The `runner` role | `agents/executor.md:73-75` (131 words), `lib/fwx/config.py:28,45-49`, `execute/prepare.py:594`, `execute/close.py:209`, guide `:127` | ~12 | The model is put in the args and nothing reads it (0 reads of `models["runner"]`). No runner among 460 or so recorded workers. Two suites assert its model |
| `--control-findings` | `execute/review.py:447-456`, `execute/prepare.py:506,608`, `execute/run.py:1438`, `commands/wave.py` flags | ~20 | No skill and no guide line names it; empty in 82 of 82 runs and absent from 132 of 132 `findings` calls. 13 test lines |
| `--security` on `wave new` and `wave run` | `commands/wave.py:161,179` | ~5 | No prose names it. In 82 runs the reason is the post-mortem's (64) or none (18), never the flag. `wave review --security` is live |
| Run arguments nobody reads | `isolation`, `plan_failures`, `control_findings` (`execute/prepare.py:591-608`, `execute/close.py:207-214`) | 5 | 0 reads in `lib` |
| Configuration default nobody reads | `integrations` (`lib/fwx/config.py:68`) | 1 | One mention in all of `lib`, `gate`, `bin`, `skills`. forge writes the key |
| `worktree_show` | `lib/fwx/execute/orca.py:405` | 2 | One mention |
| `evaluate` | `gate/review_gate.py:81` | 3 | One mention (the workflow calls `evaluate_head`). In `gate/`, so a critical path: not worth a pull request of its own |

About 780 lines, of which 734 are four whole files.

## 1b. Documented, but nothing asks for it

| What | Where | Lines | Note |
|---|---|---:|---|
| `wave revert` and `--revert` | `execute/integrate.py:647-694`, `execute/run.py:1495-1511,1531-1539`, `execute/prepare.py:312-319` | ~85, and 66 in three test cases alone | 0 of 82 runs. `ui-walk.md:17` says "a revert only on his word" and names no command. The code itself answers one case with "revert by hand" (`integrate.py:669`) |
| `tags audit` | `lib/fwx/core/reach.py`, `commands/tags.py:224-260`, `tests/test_tags_audit.py` | 150 + 37 + 137 | Only guide `:587`. A human might have typed it |
| `tags sync` | `commands/tags.py:267-338`, `tests/test_tags_sync.py` | 64 + 200 | Only guide `:588`; half of it is Linear, so it falls to the tracker's lane |
| `wave cost` | `commands/wave.py:316-334` | 19 | The block itself is live: `wave close` prints it |
| `wave new` as a command | `commands/wave.py:160-172` | 13 | `wave run` prepares in process. The suites use the command heavily, so the saving is not worth the test churn |

`wave merge`, `report`, `review` and `findings` have no prose caller either, but they are live: `run.py` calls them (section 3).

## 1c. Never used yet: a caller exists

| What | What it is | Cost of keeping it |
|---|---|---|
| The factory plane | `skills/factory-issue/SKILL.md` (26), `execute/references/factory-return.md` (12), the second machine of `data/stages.json` (20), `--plane factory`, `--unattended`, `critique_rounds_unattended`, `factory.ui_bugs` | Plane is `session` and `unattended` false in 82 of 82 runs; no `.apex/factory/` folder and no factory branch exist. 86 lines of `lib` and 139 of `tests` mention factory or unattended. No context cost: the skill is typed-only. The skill rests on `data/mechanical.tsv`, "not written yet" (`SKILL.md:13`) |
| The UI walk | `commands/walk.py` (621), `agents/ui-walker.md`, `agents/ui-verifier.md`, `ui-walk.md`; tests 1,082 with the fake browser | No `ui-walk/` folder in this repository or its history (its projects have `ui: false`). Other projects were not looked at. The heal plans to extend it: ask first for one real walk. Step 3 of `ui-walk.md` launches a "`breaker`" and never names the `ui-walker` role |
| The documents branch | `docs_branch.py` + `commands/docs_branch.py` (310), tests 582 | Off here, for team projects only, but decided in ADR 0024 |
| `skill-proposer` | `agents/skill-proposer.md` (30) | Only after a UI phase (`phase-review.md:12`); no recorded use, one role in every table |
| The names from before the grammar | 20 rows and `refusal` in `routes.py` | About 45 lines. Rule 3 of `AGENTS.md` asks for them; the grammar is from 2026-11-13 |

## 2. Rules said twice

The executor reads both files of the first five rows in the same launch, 206 times so far.

| Rule | One place | The other |
|---|---|---|
| No rebase, no push | `executor.md:37` "Workers never rebase and never retarget or merge PRs. You do not push either, force or not" | `data/executor-brief.md:33` "no PR retargets or merges, no rebase, no force-push, no push" |
| Nothing in `.apex/` | `executor.md:35` "never in `.apex/`: the `fwx` commands keep the state there" | brief `:12` "Write nothing under `.git`, in the main checkout or in `.apex/`", and again `:34` "no writing in `.apex/`" |
| The report's shape | `executor.md:71` (283 words) | brief `:37-38` (137 words): the same fields, the same `outside` shape, the same "no code change cures this:" rule, the same reply line. The `outside` shape is a third time in `principles.md:37` |
| First steps | `executor.md:31` "Run `fwx base` ... Then run `fwx scratch new <run> <unit>`" | brief `:14` "Your first step is `fwx base` with that sha", `:17` "Your scratch folder is the one `fwx scratch new $run $unit` prints" |
| Which tests to run | `executor.md:49` "run only those: `fwx verify` runs the checks later" | brief `:26` "Run only these ... `fwx verify` runs the project's checks later" |
| A small defect outside the task | `executor.md:43` (230 words) | brief `:11-12`, and `principles.md:37` (372 words) |
| An orchestrator's scope | `orchestrating.md:10` "start no heal, fix or worker for it unless the owner says yes in your own session" | `principles.md:28` "the orchestrator starts no heal, fix or worker for it without the owner's yes", `principles.md:37` again, `AGENTS.md` rule 8 again |
| Free text and the shell | `orchestrating.md:8` "never pasted inside double quotes, where a `$(...)` or a backtick in it would run" | `orchestrating.md:9` "never through the shell (... can hold a quote, a backtick or a `$(...)` that a shell would run)" |

`principles.md:25` is the rule they break: "Each thing is said in one place and the rest point to it."

**Text every executor carries and few need:** "A UI task" (211 words), "Fixing findings" (105), "Resolving a conflict" (105), "Runner" (131):
552 of 2,526 words. v2 sends such text only in the turn that needs it (`v2:packages/core/src/prompts.ts:19-26,201-208,225`).

**Needed only by an older model: not proven.** Candidates are the lines of "What good work is" that record no incident: "Name the data shape
first" (`:19`), "Comments say why, never what" (`:21`), "Fix the fault, not the surface" (`:20`). Nothing in the repository measures a run
without them; `skill-bench` could. Lines with a reason of their own stay: `:24` (acceptance check), `:25` (two fixes), `:35` (the guard refuses).

**v2's equivalent** (`v2:packages/driver/src/bin/skills/factory/SKILL.md`): 68 lines, 728 words, against our 2,526 and about 390 fixed words
of the brief. It leaves out: the base check, the scratch folder and the push ban (its machine prepares the checkout and the agent
holds no push credential), the report's shape (a tool schema), commit trailers, test-first with a quoted red, defects outside the
task, process hygiene, and the security pass. The last four are ours on purpose. It says one thing better: what counts as blocked, with an
example ("Add pagination to the links list" is blocked), where ours says only "if you cannot, write no code: return `question`" (`:24`).

## 3. Where v2 has one mechanism and we have several

1. **How a turn ends.** v2: one tool call, checked against a schema. Ours: a `report.json` and a reply line that repeats it. The line is parsed
   in two places (`orca.py:52-56`, `report.py:43`), has its path guarded (`match_reply`, `report.py:182-207`), is compared with the file's
   `status`, and is waited for (`run.py:925-932`). Yet `recorded_file` (`report.py:160-174`) already reads the worktree the run recorded
   and ignores the echoed path, and `commits=<n>` is read by nothing. Reading the report when the worker settles would drop roughly 50 lines
   and a sentence in each prompt. No recorded failure came from the line's form, so the gain is size only.
2. **Facts the run already holds.** The executor must report `branch`, `worktree`, `head`, `commits`, `red`, `green`. Code reads only `branch`, and
   rejects a wrong one (`_branch_problem`, `report.py:253-267`) although the run made the branch (`recorded_branch`, `:241`). v2: "The
   branch name, base and repo come from the job row, never from the agent's payload" (`v2:docs/architecture.md:653`).
   `red` has one reader, the next fixer's brief, by path.
3. **One step, two records, through a subprocess.** `run.py:446-490` starts `fwx wave <step>` as a process, parses its JSON into
   `state.json`, and that process writes the same result to `<n>-<step>.json` (`commands/wave.py:423-435`). v2 calls a function and appends one
   fact. An earlier council put the glue at about 200 lines. A real refactor of the core with the resume journal on top: not for a heal.

Not simpler in v2: round limits (it also has one cap each for CI, conflict and review, `v2:packages/core/src/job-steps.ts:973`). Not
comparable: review records. v2 has no reviewing agent; it trusts the author's own `confident` flag, CI and a person.

## 4. Worth having and not in the heal's list

One, and v2 only prompted the look: it is a gap of ours.

- **What an executor assumed or could not run reaches nobody.** All 164 kept executor reports carry `assumptions` and 141 carry `could_not_run`.
  No code prints either: `fwx wave --facts` prints as `not run` only the run's own gaps (`facts.py:120`, `integrate.py:714-770`), and the
  report template asks for "each choice you made yourself", meaning the orchestrator's. ADR 0009 wants the assumptions kept in the
  report. Case: in 14.5 task T7 reported that `test_launch.py` and `test_switch.py` had not run on Linux; both then failed on CI,
  in two fix rounds. Showing it would have pointed there; it would not have prevented the red. Fix: print both from the kept
  reports in `--facts`, or stop asking for them. v2 stores its `assumptions` and, in the code read, acts only on the `confident` reason.

Looked at and dropped: checking a report before the agent ends (v2's tool refuses in the same turn). Three runs died on a report's shape and
nine relaunches were for it, but `f720de5` and `bf45a15` cured it: no run after the second shows one. Reviving a dead run: 8 runs ended with
their process dead, seven retired together on 2026-12-13, one since; `--resume` exists.

Against the heal's list: an after-merge watch was rejected in ADR 0004 ("a one-hour post-merge watch with auto-revert").

## 5. What v2 would change in the paused factory plan

- Its licence is MIT; the first version had none (`marshal-code-review.md`). Copying with a notice is now clean.
- No pre-mortem, plan and post-mortem per job: one turn, and 9 job stages (`v2:packages/core/src/stages.ts:4`) against 14 in our factory machine.
- A question ends the turn and the answer resumes the same session. That replaces `needs-owner` as an ending, and most of `retake`.
- Intake by a closed list goes: any task enters, and a sharp definition of "blocked" sends the choice back.
- The sandbox holds no push credential; the factory pushes, and takes branch and repository from its own record.
- `off`, `trial`, `auto`, with `would_merge` recorded in trial (`v2:packages/core/src/merge-decision.ts:8,17`): our Trial, already worked out.
- Not to copy: merging on the author's own confidence with no reviewer. Its hosted database, dashboard and sandboxes are out of scope.

## Unproven

- Commands typed by hand, and use in other projects: not looked at (outside this brief). Before deleting 1b, ask the owner.
- Line counts marked `~` are read from the code, not measured by a deletion. No test suite was run.
- Whether v2's dashboard shows assumptions some other way: only a grep for `.assumptions` was made.
