# marshal-factory: review of all the code, module by module

Date: 2026-11-01. Repo `ski043/marshal-factory`, commit `999ad209598517a4c826073b5a0edc2a4097a4fa`, read in
`/tmp/harness-src/marshal-factory` (nothing executed, installed or imported). It complements
`research/marshal-factory.md` (workflow tree), which is not repeated here. All the `path:line` citations are to that commit.

## 0. Method, limits and what each verdict means

- **Who read what.** I read the decision core (`lib/merge-decision.ts`, `trusted-checks.ts`, `evidence.ts`,
  `assessment.ts`, `stages.ts`, `watchdog.ts`, `stop.ts`, `resume.ts`, `cleanup.ts`, `recipe.ts`, `factory.ts`,
  `outbox.ts`, `events.ts`, `config.ts`, `sources/*`, `linear.ts`), the runner's passes (`runner/merge-decision.ts`,
  `merge-service.ts`, `post-merge.ts`, `verify.ts`, `queue.ts`, parts of `ops.ts`), `hooks/`, `mcp/`, `functions/ingest`,
  `eslint.config.mjs`, the two playbooks and the git history. Four Sonnet agents read the rest in slices:
  panel and database; Slack, Modal, T3, GitHub and onboarding; tests and scripts; documentation. Of their reports
  I myself checked six claims against the code (all true): the `sha` pinned in `lib/github/pulls.ts:351-361`;
  that all 51 suites import `./test-guard`; that `scripts/ingest-smoke.ts` has no assert at all; the production
  endpoint written by hand in `lib/migrate-guard.ts:4`; the cap of 3 rounds, which exists only in the prompt (grep of
  `rounds` in `lib/ runner/ hooks/ mcp/`: no code); the line totals.
- **What I could not do.** I executed nothing, so "the tests pass" and "it works" are not verified: "quality"
  here is a reading of code, tests and history. The captures in `docs/screenshots/` were read by one agent (it saw 4 of 20).
- **Verdicts.** **COPY**: the logic works almost as it is and the translation to Python is mechanical (it says what to change).
  **ADAPT**: the idea and part of the code, with changes that are named. **INSPIRATION**: only the idea. **DISCARD**: with
  a reason (Slack, what forge already does, a clash with its rules).
- **License.** The repo has no `LICENSE` (already said in the previous report). The owner decided to take the code anyway;
  what follows assumes it. Practical consequence for forge: a `NOTICE` that names source, commit and "no license
  declared, author: the code is for its audience", as is already done with the outside skills. The code is in
  TypeScript and forge is Python, so what is copied from the code is translated (it is not verbatim); what is verbatim
  are the playbook texts (section 5).

## 1. Summary table

Lines = `wc -l` of the file or group. Repo totals: logic (`lib/ runner/ hooks/ mcp/ functions/ db/`) 17.8 K lines;
with `app/` and `components/` 28.0 K; tests 11,057 lines in 51 suites; `drizzle/` 386 lines of SQL plus 44 K of generated
JSON snapshots. (The previous report counted ~15,800 for `lib+runner+hooks+mcp+functions`; with subdirectories it is 17,331.)

| Module | Lines | Verdict | Reason in one line |
|---|---:|---|---|
| `lib/merge-decision.ts` | 289 | COPY | Pure merge decision (off/trial/auto, reasons in text, pending with timeout); no model and no network |
| `lib/trusted-checks.ts` | 66 | COPY | A PR that edits the recipe, CI or the scripts its checks run goes to a person; covers weak point 7 |
| `lib/evidence.ts` | 276 | COPY | Evidence tied to the exact SHA: 8 states, clean tree, command = recipe; remove only the UI helpers |
| `lib/assessment.ts` | 87 | ADAPT | "Recommendation + confidence + assumptions" schema; drop the mapping of the old format |
| `lib/stages.ts` | 59 | COPY | Table of transitions by cause with an apply/skip/refuse verdict and a reason |
| `lib/watchdog.ts` | 61 | COPY | One nudge and then failure, with an injected clock; change the nudge text |
| `lib/stop.ts` | 112 | ADAPT | Verified stop (5 states, compare-and-set); remove T3 and sandbox |
| `lib/resume.ts` | 63 | ADAPT | Claim the answer before sending it; `qaBlock` and resume text |
| `lib/cleanup.ts` | 39 | COPY | Worktree deletion policy: only what is finished, keeps what does not exist elsewhere |
| `lib/worktrees.ts` | 270 | ADAPT | `cleanupRepo` and salvage to `factory-salvage/`; remove the calls to T3 |
| `lib/conflicts.ts` | 48 | ADAPT | Sending text per conflict (112 words) and claim per head; the SQL part is redone |
| `lib/factory.ts` | 44 | COPY | Convention `factory/<KEY>[-aN]` with parser and limits |
| `lib/events.ts` | 151 | ADAPT | Contract for what the agent reports; `refine` rules (pr requires URL, waiting requires question) |
| `lib/recipe.ts` + `recipe-hash.ts` | 208 | ADAPT | Strict schema of `.factory/setup.json`, canonical hash, `redact`; `buildScript` (Modal) out |
| `lib/globs.ts` | 23 | COPY | Glob to regex with `**`; in Python `fnmatch`/`PurePath.match` almost covers it |
| `lib/merge-comments.ts` | 102 | ADAPT | One comment per PR with a marker, edited in place, with a fingerprint; text in English |
| `lib/screenshots.ts` + `screenshot-files.ts` | 108 | ADAPT | Safe reading of captures (realpath, 1 MB, magic bytes); store in a file, not in the DB |
| `lib/outbox.ts` | 228 | INSPIRATION | Queue on disk with atomic rename; unnecessary if the state is local |
| `lib/transcript.ts` | 95 | INSPIRATION | A `message.id` counts once; paths of subagent transcripts; check against `forge metrics` |
| `lib/config.ts` | 139 | INSPIRATION | Table of limits with default values and a reason; moves to `config/forge.json` |
| `lib/harness.ts` | 40 | DISCARD | T3 providers |
| `lib/playbook.ts` | 59 | INSPIRATION | The playbook lives outside the repo; clashes with "documents inside the repo" |
| `lib/exec.ts`, `git-head.ts`, `branch-sql.ts` | 61 | DISCARD | Node/SQL wrappers; only the rule "secrets by env, not by argv" |
| `lib/session-branch.ts`, `report-identity.ts` | 63 | INSPIRATION | Session-to-work map for subagents in a worktree |
| `lib/ticket-overrides.ts` | 70 | INSPIRATION | Labels choose harness and place; what cannot be applied falls back to the default value and a warning is given |
| `lib/test-mode.ts` + `migrate-guard.ts` | 69 | ADAPT | Guard that denies an action against production and `forbidInTest`; production endpoint by hand |
| `lib/pricing.ts` + `spend.ts` | 130 | INSPIRATION | Unknown cost if a price is missing, never 0; hand-written prices that age |
| `lib/codex-usage.ts` | 193 | DISCARD | Codex only |
| `lib/ingest.ts` | 502 | INSPIRATION | Idempotency rules of an event projection; the code is Postgres SQL |
| `lib/webhooks.ts` | 130 | INSPIRATION | HMAC and marking "partial list" when GitHub truncates; without a public URL there are no webhooks |
| `lib/inbox.ts`, `inbox-actions.ts`, `inbox-deps.ts` | 575 | ADAPT | "Needs the owner" as a list derived from 5 classes; make it a regenerable document |
| `lib/archive*.ts`, `new-job*.ts`, `repositories.ts`, `settings.ts`, `repo-filter/name.ts`, `run-links.ts`, `live-*.ts`, `auth/*` | 0.8 K | DISCARD | Panel plumbing; forge already manages profiles, settings and model |
| `lib/linear.ts` | 325 | ADAPT | GraphQL client with retries and deterministic comment ids; no Drizzle |
| `lib/sources/linear.ts` | 605 | ADAPT | What a claimable issue is, `planResume`, stop by label; remove webhook and DB |
| `lib/sources/types.ts`, `shapes.ts`, `index.ts` | 204 | INSPIRATION | Interface of 15 methods for several sources; with a single source it is one abstraction too many |
| `lib/github/pulls.ts` | 462 | COPY | Merge with `sha`, aggregation of checks, "no CI", required checks; port to `gh api` |
| `lib/github/app.ts` | 174 | ADAPT | GitHub App JWT without libraries; only if he wants a bot identity different from his own |
| `lib/github/installation.ts` | 47 | DISCARD | Repo listing for the panel |
| `lib/host.ts` | 111 | ADAPT | `JobHost` (run, files) and typed errors; remove `t3`, add a threads interface |
| `lib/t3-client.ts`, `t3-pairing.ts`, `t3-state.ts` | 433 | DISCARD | T3 Code |
| `lib/modal-host.ts`, `modal-secrets.ts`, `sandbox.ts`, `sandbox-image-build.ts`, `execution.ts` | 819 | DISCARD | Modal; forge already manages the CLI. 3 security ideas remain (section 3.6) |
| `lib/machine.ts`, `lib/rollout.ts`, `lib/target-wiring.ts` | 347 | DISCARD | macOS, Vercel/Neon rollout, wiring that forge already generates |
| `lib/slack*.ts`, `lib/notifications.ts` | 1.4 K | DISCARD | Slack |
| `lib/onboarding.ts`, `lib/repo-onboarding.ts` | 427 | INSPIRATION | Ask for the secrets by name before building; machine and panel no |
| `runner/merge-decision.ts` | 252 | ADAPT | The evaluate, store, merge pass; rewrite on top of files |
| `runner/merge-service.ts` | 228 | COPY | Single path to merge; `merging` intent stored before the PUT; recovery after a crash |
| `runner/post-merge.ts` | 180 | ADAPT | Watch main for 60 min and revert with `git revert`; exact sequence portable |
| `runner/verify.ts` | 138 | ADAPT | Checks in a new worktree at the exact SHA; remove the Modal host |
| `runner/ops.ts` | 1,012 | ADAPT | Claim, watchdog, resume, cleanup, stops: in chunks, not whole |
| `runner/index.ts` | 343 | INSPIRATION | Loop: intents + timer + reconciliation at startup, all idempotent |
| `runner/queue.ts`, `reconcile.ts`, `recheck.ts` | 138 | INSPIRATION | Serial queue with a hard timeout; unnecessary if a tick is a process that ends |
| `runner/stops.ts`, `binding.ts`, `inbox.ts` | 514 | INSPIRATION | Confirmed stop, `pending:` marker, feedback claimed before sending |
| `runner/launch.ts`, `lifecycle.ts`, `sandbox.ts`, `base-image.ts`, `onboarding.ts`, `intents.ts`, `threads.ts`, `untracked.ts`, `overrides.ts` | 2.7 K | DISCARD | T3 thread launch, Modal hibernation, multi-machine |
| `runner/heartbeat.ts`, `codex-usage.ts`, `slack.ts`, `realtime.ts`, `outbox.ts`, `ingest-client.ts`, `config.ts` | 0.7 K | DISCARD | macOS, Codex, Slack, Neon Realtime |
| `hooks/verify.ts` | 143 | COPY | `factory-verify`: checks at HEAD, clean tree, exit 0/1/2; remove the sending |
| `hooks/report.ts` | 257 | DISCARD | One `bun` per tool call and queries to T3; clashes with "lean hooks" |
| `hooks/budget.ts` | 4 | DISCARD | No-op |
| `mcp/factory-report.ts` | 80 | ADAPT | `report_stage` validates the stage report; the model writes, a script validates |
| `functions/ingest/index.ts` | 108 | DISCARD | Neon Function; no public URL. The single-delivery pattern remains |
| `db/schema.ts`, `db/client.ts`, `drizzle/` | 503 + 386 | DISCARD | As code; as a specification of a factory's state, it works (section 3.7) |
| `app/`, `components/`, `proxy.ts`, `neon.ts`, `vercel.json`, `next.config.ts` | 10.2 K | DISCARD | Next panel + Neon Auth/Realtime + Vercel |
| `playbooks/factory.md` | 75 (1,796 words) | ADAPT | The useful parts, verbatim; remove `report_stage` as decided, T3, Bugbot (section 5) |
| `playbooks/onboarding.md` | 67 (804 words) | ADAPT | "Never ask" clashes with the discuss; the rest works |
| `docs/operations.md` | 294 (14,926 words) | INSPIRATION | The best documentation in the repo; it is not copied whole, rules are extracted |
| `docs/hooks-observed.md` | 53 (1,106 words) | COPY | Only primary source of hook gotchas; correct the matcher |
| `docs/research/` factory-concepts, pstack-lifecycle, pstack-machinery, pstack-playbooks | 649 (13.2 K words) | INSPIRATION | Read from real pstack files; its 11 gaps are what marshal built |
| `docs/research/` claude-code-building-blocks, stack-notes; `README.md`; `docs/mockup`, images, captures | 1.1 K | DISCARD | Summary of public documentation, Next/Convex stack, Mac/Vercel installation, mockups |
| `scripts/merge-decision-regressions.ts` | 514 | COPY | Pure tables of the decision; port 1:1 as cases |
| `scripts/evidence-regressions.ts` | 469 | COPY | What the evidence tests, trusted edits, CLI against real git repos |
| `scripts/stages-regressions.ts`, `watchdog-regressions.ts`, `job-key-regressions.ts` | 195 | COPY | Pure; negatives by Cartesian product |
| `scripts/auto-merge-regressions.ts` | 469 | ADAPT | Merge and revert sequence; redo fake GitHub and state |
| `scripts/github-regressions.ts`, `cleanup-regressions.ts`, `screenshot-regressions.ts`, `migrate-guard-regressions.ts`, `budget-regressions.ts` | 684 | ADAPT | Portable cases (merge results, worktrees with real git, adversarial guard, test of a hook) |
| `scripts/lint-boundary-regressions.ts`, `eslint.config.mjs` | 98 | INSPIRATION | A single path with lint and a message that says how to fix; it is the only one with a negative of its own |
| `scripts/test-branch.ts`, `test-guard.ts`, `fixtures.ts`, `serve.ts` | 199 | ADAPT | Harness: disposable branch, guard, fake HTTP server; no Neon |
| `scripts/canary.ts`, `stage-history-check.ts` | 283 | INSPIRATION | Canary with a ticket that cannot merge; repeat the history against the new code |
| `inbox`, `ingest` and those of the runner's steps (`claim`, `conflict`, `resume`, `retry`, `untracked`, `archive`, `outbox`, `playbook`, `launch`, `overrides`, `fake-source`, `webhook`, `transcript`) | 3.0 K | INSPIRATION | Runner steps; `fake-source` proves that the source abstraction is real |
| Rest of `*-regressions.ts` (Neon, Modal, T3, Slack, Linear, panel) | 5.5 K | DISCARD | They cover discarded modules |
| `scripts/install-*.ts`, `setup-github-app.ts`, `rollout.ts`, `repo-image.ts`, `repo-secret.ts`, `sandbox-image.ts`, `sync-linear-labels.ts`, `sql.ts`, `fake-modal.ts`, smokes | 1.0 K | DISCARD | macOS, Vercel, Neon, Modal, webhooks |
| `package.json`, `bun.lock`, `tsconfig.json`, `.claude/settings.json`, `.gitignore` | — | DISCARD | Bun/Next; the hooks of `.claude/settings.json` are out of date |

## 2. What this review adds to the previous report

1. **The gates the author removed on 2026-10-29 are recovered from the history.** `git show ee22770^:lib/merge-decision.ts`
   has `DEFAULT_PROTECTED_PATHS` (`drizzle/**`, `**/migrations/**`, `**/auth/**`, `**/permissions/**`, `**/billing/**`,
   `**/payments/**`, `.github/**`, `vercel.json`, `**/.env*`), `DEFAULT_MAX_CHANGED_LINES = 300`, `majorBumps()` (a major
   version bump in a `package.json`, read from the diff's patch), the limit "only a first attempt merges by itself" and the
   one for "branch behind". They are the basis of "structural changes by the owner" in the form of a checkable fact, not of
   confidence. Their tests are in the same commit (`scripts/merge-decision-regressions.ts` before the change).
2. **The old six-check assessment is a rubric made for the discuss.**
   `git show 1d5fa08^:playbooks/factory.md` (420 words in "Merge assessment") demanded, to recommend merge: a confident
   interpretation (four tests: a reasonable reading, follows the code, cheap to change, not a decision of taste or of
   business), **proven** (see the failure before and the fix after, a test that fails without the change, `factory-verify`
   at the head, with the SHA and the result in the note), **contained** (does not touch a shared contract or public API), **easy
   to undo** (a revert undoes it; no migration or external effects), **no decisions of taste or product**, **no
   surprises** (no flaky tests). It fell on 2026-10-27 in favor of plain "confidence". For the owner those six are
   exactly the criteria by which the discuss decides whether something can go through the factory. The old code is still in
   `lib/assessment.ts:LEGACY_CHECKS` and in the tests.
3. **The cap of "three rounds" is prompt only.** It appears in `playbooks/factory.md:21,75`; no code counts it. The owner
   approved it as a rule (discuss 2.5, factory round). There is a mechanical counter that marshal does not use: the rows of
   evidence are per `(trabajo, sha)`, so "rounds on the same failure" = how many distinct SHAs with the same check
   red in the attempt.
4. **All the suites require a real Neon branch**, the pure ones too (`stages`, `watchdog`, `job-key`): they begin with
   `import "./test-guard"` and the guard exits if there is no test branch. There are no demonstrated negative controls (grep of
   `mutant|negative control|must fail` in `scripts/`: zero), `test-guard.ts` has no test of its own, and the lint rule
   `mergePull` has no negative case (only the sources boundary has one). What there is: negatives by construction
   (2,474 lines of assert; `stages` generates the forbidden ones by Cartesian product). For forge, which demands "a test
   never seen to fail is not evidence", the control has to be added when porting.
5. **The author himself learned that hooks are no good for measuring cost.** Commit `72c792b` ("rebuild usage from
   transcripts when no Stop hook fires"): an interrupted run does not fire `Stop`. `docs/hooks-observed.md` backs it
   (transcripts that are not flushed when the hook runs; subagent tokens outside the main transcript).
   It matches the owner's "lean hooks": the cost comes from the transcripts, by script, afterwards.
6. **Hard cost limits killed nearly finished work.** Captures `budget-exceeded.png` ("$0.40 of the
   $0.30 cap", 0.46 $ in the panel) and commit `8115a57`. Real data in favor of the owner's decision to measure cost without
   a cap.
7. **The wiring installs a `bun` process for every tool call**: `lib/target-wiring.ts:19` puts
   `PostToolUse` without a matcher (the repo's own `.claude/settings.json` keeps `matcher: "Agent"`, out of date), and each
   firing runs 3 `git` processes before any check (`hooks/report.ts:69-80,134`); only the
   usage snapshot has a 30 s limit, and in `SessionStart` `t3 thread list/show` queries are added
   (`:85-160`). The paths are absolute to the "live checkout"
   (`bun "/ruta/hooks/report.ts"` in the `.claude/settings.json` of each target repo), so moving the checkout
   breaks everything (README, Troubleshooting).
8. **Personal values in the code**: `lib/migrate-guard.ts:4` (Neon production endpoint), `scripts/setup-github-app.ts:27-28`
   (App name and repo URL), `scripts/canary.ts` (`ski043/factory-playground`), team key `FAC` and label
   `factory` as default, and the version pins of `lib/config.ts:25-37` (`claude-opus-5-5`, `gpt-6-astra`). They have to be
   neutralized when bringing something in (rule 5 of forge).
9. **There are no slash commands, skills or agents of its own** in the repo (`.claude/` has only `settings.json`). Everything
   agent-related comes from pstack; the factory adds two playbooks, a one-tool MCP and a CLI (`factory-verify`).
   The author says in the video "I added a few more playbooks and skills" (32:01); the code only backs the playbooks.
10. **Contradiction in the previous report**: the previous report counts 13 patches in `playbooks/factory.md`; there are 14
    (lines 62-75).
11. **Authorship of Linear comments.** `lib/sources/linear.ts:113-135`: the API key is the owner's own, so
    "a comment that is not mine" cannot be told apart by author; the factory stores the ids of its own comments
    (`source_state.factoryCommentIds`). With the `linear-forge` MCP the same happens (the agent's comments come out under
    the owner's user): they will have to be marked (stored id or a mark in the text). If `save_comment` accepts an id of its own,
    the trick of `commentId()` (UUID derived from a hash, `lib/linear.ts:39-45`) makes the retry idempotent; **I did not
    check it**.

## 3. Review by folder

### 3.1 Decision core (`lib/`)

**`lib/merge-decision.ts` (289)**
- **What it does.** `decideMerge(input)` returns `merge | handover | pending` with reasons in a simple sentence. Fixed order
  (`:247`): the agent's reasons, hard limits (label `review`, failed check, conflict, Bugbot), missing
  captures, trusted edits, evidence. Any reason is handover; otherwise, `waitingOn` (checks, Bugbot,
  mergeability, verification) gives `pending` for up to 60 min and then handover; otherwise, merge. Autonomy `off` returns
  handover with no reasons and without reading GitHub (`OFF_DECISION`). Also `approvalBlockers` (the only thing that stops a human
  who approved: facts of the PR, never the agent's reasons), `reviewSummary` and the zod schemas of what is stored.
- **Quality.** Pure, no network; exhaustive `switch`es with `never` (`:219,224`); it throws if `autonomy != off` and the
  PR facts are missing (`:246`). Covered by 116 asserts in `merge-decision-regressions.ts` plus `auto-merge-regressions.ts`.
  Defect: the UI captures rule depends on `browser` (`runner/merge-decision.ts: browser: job.execution === "modal"`),
  so in local jobs it is off by design. Dead compatibility code: `LEGACY` in assessment.
- **Dependencies.** Only zod; it imports `evidence`, `screenshots`, `assessment`. Neutral.
- **Verdict: COPY.** Change: Bugbot becomes "independent reviewer" (or is removed); recover the gates from
  `ee22770^` per profile (protected paths, lines, major bump); add the missing gate, "type of the job" (the
  discuss decides, not the agent: feature/structural = always a person); `review` becomes the
  "human only" label. Reason texts in Spanish or English according to the rest of the framework.

**`lib/trusted-checks.ts` (66) and `lib/globs.ts` (23)**
- **What it does.** `trustedEdits` returns a reason for each thing the PR touches of what its checks take as good:
  the recipe, `.github/workflows/**`, and the `package.json` scripts that the checks run, following a script that
  calls another (`usedScripts`, regex `bun|npm|pnpm|yarn run X`) and also counting the scripts that the head adds. If the
  `package.json` cannot be read, handover.
- **Quality.** Covered by 11 cases in `evidence-regressions.ts:153-165`. Limits declared by the author
  (`operations.md`): only the root `package.json`, and it does not see what a script runs (lint or test config).
  For Python projects (pytest, `Makefile`, `pyproject.toml`, `tox`) the regex is no use: "what the checks
  run" has to be generalized.
- **Dependencies.** None.
- **Verdict: COPY** the pattern and the output contract; rewrite `usedScripts` for the owner's runners.

**`lib/evidence.ts` (276)**
- **What it does.** `planChecks` (recipe or scripts from the lockfile), `runChecks` (all the checks even if one fails; failed
  setup = `custom` check that is named "setup"; 20 min per check; 20 checks), `outputTail` (redacts secrets by
  name and by shape, 40 lines and 4,000 characters), `headEvidence` (8 states: `no_checks`, `missing`, `stale`,
  `dirty`, `incomplete`, `untrusted`, `failed`, `verified`), `notVerifiedWhy`.
- **Quality.** 99 asserts in `evidence-regressions.ts`, with real git repos and the CLI actually executed. Fine
  rules: dirty evidence never replaces clean evidence of the same commit; the command executed must match that
  of the registered recipe (an agent plans its checks from its own worktree, so its command proves nothing).
  The same file carries UI helpers (`evidenceLine`, `CHECK_NAME_LABELS`, `formatDuration`) that are surplus.
- **Dependencies.** zod; `recipe.ts`. Neutral.
- **Verdict: COPY.** Pay attention to where to store the evidence: that of a SHA cannot be inside that SHA (see 6).

**`lib/assessment.ts` (87)**
- **What it does.** The agent's report when opening the PR: `recommendation`, `interpretation` (≤2,000), `assumptions` (≤12),
  `confidence {confident, reason}`, `notes`, `screenshots`. Three `refine` reject merge without confidence, handover with
  confidence and a missing reason (`:48-57`). It still accepts the six-check format and maps it.
- **Quality.** Proven (`merge-decision-regressions.ts:45-80`). The old mapping is dead weight.
- **Verdict: ADAPT.** Keep the current schema; the rubric of six (section 2.2) goes to the discuss, not to a field.

**`lib/stages.ts` (59)**
- **What it does.** `STAGE_TRANSITIONS[desde][causa] = [hacia...]`; the cause comes from the prefix of the event id
  (`causeOf`). `decideStage` returns `apply`, `skip` (already applied, old, previous attempt) or `refuse` with
  `"pr -> queued (report) is not in STAGE_TRANSITIONS"`.
- **Quality.** Pure, 59 lines. `stages-regressions.ts` (93) compares allowed with forbidden ones generated by Cartesian
  product. The cause deduced from a text prefix is fragile but it is documented. The `budget` cause is dead.
- **Verdict: COPY.** Remove `budget`, put in the owner's stages (discuss, waiting-owner...). Central idea: the allowed
  transition depends on who causes it (agent, watchdog, stop, merge), not only on the origin state.
  It fits "classify errors by cause" (discuss 2.7, proposal 5).

**`lib/watchdog.ts` (61)**
- Nudge once at 30 min without events (or 2 if the thread stopped), failure 30 more later; vanished thread = failure.
  Only for a harness that reports stages (`tracked`). 14 asserts with a fixed clock. **COPY**, adjusting the
  thresholds (in the repo there was a real failure with 5 min: `watchdog-failed.png`). The nudge text (50 words) is
  rewritten.

**`lib/stop.ts` (112) and `runner/stops.ts` (227)**
- A stop ends in a verified state (`requested`, `delivered`, `escalated`, `confirmed`, `unconfirmed`), each
  step is compare-and-set, and `unconfirmed` is a valid result that goes to the owner's inbox. 72 asserts in
  `stop-regressions.ts`. The whole how (T3 `interrupt`, destroy sandbox) is discardable. **ADAPT** `lib/stop.ts`
  (the machine), **INSPIRATION** `runner/stops.ts`. For the owner the equivalent is a signal to the `claude -p` process and
  checking that it stopped writing to its transcript.

**`lib/resume.ts` (63) and the resume (`runner/ops.ts:161-240`)**
- `claimReplies` marks the replies as delivered **before** sending them and only reverts if the sending fails; a
  repeated pass does not deliver twice. `qaBlock` quotes question and answer; `resumeMessage` (54 words) resumes
  "from Triage" treating the answer as a specification. Covered by `resume-regressions.ts` (85). **ADAPT**: the
  claim-then-send order is what is reusable.

**`lib/cleanup.ts` (39) and `lib/worktrees.ts` (270)**
- `planCleanup`: only what is finished is cleaned; a failure waits `cleanupGraceDays` (3); it is retained if the thread runs, if
  there are uncommitted files (`git status --porcelain`, it does not count the ignored ones) or unpushed commits
  (`git rev-list <rama> --not --remotes`), unless the PR was merged exactly at that head. The worktrees of
  idle subagents with commits of their own are pushed to `factory-salvage/<rama>` and it is verified with `ls-remote` before
  deleting (`worktrees.ts:238-253`). 22 asserts with real git (`cleanup-regressions.ts`, runs on Linux). It is all git.
  Fragility: `projectThreads` makes N+1 calls to T3; two different parsings of `worktree list --porcelain`.
- **COPY** `cleanup.ts`; **ADAPT** `worktrees.ts` (without T3, with `--dry-run` by default, as its consent rule
  asks). Covers weak points 10 and 11.

**`lib/factory.ts` (44)** and `session-branch.ts`/`report-identity.ts` (63)
- Job key `<PREFIJO>-<n>`, branch `factory/<KEY>` and `factory/<KEY>-a<N>` for attempt N>1, with limits (64
  characters) and parser; 12 asserts. **COPY** (renaming `factory/`). The session-to-work map exists because a
  subagent in `isolation: "worktree"` runs in `.claude/worktrees/agent-<id>` with branch `worktree-agent-<id>`, and its
  hook does not see the job's branch: **INSPIRATION** (the gotcha, not the code).

**`lib/recipe.ts` (201) and `recipe-hash.ts` (7)**
- `.strict()` schema of `.factory/setup.json` (`system`, `runtimes`, `setup`, `checks` test/lint/typecheck/build,
  `env` names only with `required`, `warmKey`), error messages with a path (`.factory/setup.json: checks.test: ...`),
  explicit rejection of `services`, hash over canonical JSON, `redact()` (named variables, bearer, URL userinfo,
  prefixes `ghp_ github_pat_ sk- xox`, strings ≥40 characters), `buildScript` in base64 with exit codes 10-13/20.
  `curl | bash` of nodesource, bun and uv (`:115-125`): Debian-specific. 611 lines of test in onboarding.
- **ADAPT**: schema, parser, messages, hash and `redact` yes (the latter is a partial answer to the gap of
  secrets in transcripts, discuss 2.7.1); `buildScript` and runtimes no.

**`lib/events.ts` (151)**
- Events of 10 types with `kind`; `stageReportShape` with three `refine` (`pr` requires `prUrl`, `waiting` requires
  `question`, only `pr` carries `assessment`) and a renamed field that fails with a message (`issueKey was renamed to
  jobKey`). **ADAPT**: that contract (what the agent reports at each stage and what artifact each step requires) is the
  mechanical version of weak point 4 ("the step without its artifact").

**`lib/merge-comments.ts` (102)**
- One comment per PR with marker `<!-- marshal-factory:decision -->`, edited in place, only when the fingerprint
  of the text changes; the comment in the tracker carries the fingerprint in the key. **ADAPT** (own text).

**`lib/screenshots.ts` (56), `lib/screenshot-files.ts` (52)**
- `readScreenshot`: path containment with `realpathSync`/`relative` (rejects `..`, absolute outside, symlinks), 1 MB with
  a message that says what to do ("take a viewport screenshot instead of a full page"), type by magic bytes
  (`sniffType`) and deterministic event id. 51 asserts, symlink included. **ADAPT**: store the file in an
  evidence directory, not `bytea`; change `SCREENSHOT_DIR`.

**`lib/outbox.ts` (228)**
- One JSON per event, atomic rename, order by name, deleted at 2xx, `outbox-rejected/` after a 400, warning at 1,000
  events and discard with a record at 10,000, draining with a cap of 4 s per hook. 70 asserts. It solves a problem that
  the owner does not have if the state is local (there is no server to send to). **INSPIRATION**.

**`lib/transcript.ts` (95)**
- `sumUsage` counts each `message.id` once with the output of its last line; subagents in
  `<session>/subagents/agent-<id>.jsonl` with `.meta.json`; transcript path by `cwd` with `/` and `.` turned into `-`.
  `forge metrics` does it too (the rule "an id once" is to be checked against it). **INSPIRATION**.

**`lib/config.ts` (139)**
- Table `factorySchema` with values and reasons: `maxInFlight` 4, `stuckAfterMinutes` 30, `stoppedGraceMinutes` 2,
  `failAfterNudgeMinutes` 30, `cleanupGraceDays` 3, `noCiGraceMinutes` 5, `postMergeWatchMinutes` 60,
  `subagentIdleHours` 6, `tickSeconds` 90, stop (15/30/60 s, 5 min), sandbox (4 h, 5 min of hibernation, 30 days of
  snapshot). Configuration in `~/.config/marshal-factory/config.json` with the Linear key and the secret. It moves to
  `config/forge.json` and `credentials/` (rule 7 of forge). **INSPIRATION**.

**`lib/test-mode.ts` (45) + `lib/migrate-guard.ts` (24) + `scripts/test-guard.ts` (28)**
- `endpointOf(url)` interprets the connection string as `pg` does (options `endpoint=`, prefix in the password,
  `hostaddr`, host list, uppercase, `-pooler`) and throws if it is ambiguous; `forbidInTest(servicio)` is at 10 points
  (Linear, Modal, T3, App token, outbox): any real call during a test throws "give the test a fake".
  `migrateRefusal` denies migrating production from a build that is not a production one. 21 adversarial asserts. It is the
  mechanical pattern of "irreversible action only with the correct context". **ADAPT** the pattern (guard with adversarial
  cases and a check that it does not print credentials).

**`lib/inbox.ts` (232), `inbox-actions.ts` (325), `inbox-deps.ts` (18)**
- "Needs the owner": five classes (`question`, `revert_failed`, `stop_unconfirmed`, `handover`, `failed`) derived
  from the state, with rank and recency; they are not stored. Dismissing = comparing `dismissed_at` with `stage_at`, so a later
  failure reappears. Approving fixes the `headSha` seen (a moved head is rejected); the request id makes
  the double click idempotent. 170 asserts in `inbox-regressions.ts`. Texts to the agent: `changesMessage` (~40 words),
  `ownerNoteSection`, `followUpIssue` (~70). **ADAPT** as a regenerable `NEEDS-YOU.md` (it fits "what is
  deduced is regenerated") and with "the state is written by a model": the list is derived, the model drafts it.

**`lib/ticket-overrides.ts` (70)**
- Child labels of groups (`Harness`, `Runs on`, `Repository`) choose model, place and repo; more than one or one that is not
  applicable falls back to the default value and a warning is given **once per attempt** in the issue. Covers the weak point "the fallback
  model degrades without a warning" (discuss 2.7.12). **INSPIRATION**.

**`lib/pricing.ts`, `spend.ts` (130)**
- `knownCostUsd` returns `undefined` if the model has no price (the panel says "unknown cost", not 0);
  `priceKey` prevents `gpt-6-sol` from pricing `gpt-6-sol-mini`. Hand-written prices with a date ("cached 2026-10-06"). **INSPIRATION**.

**`lib/ingest.ts` (502), `lib/webhooks.ts` (130)**
- Idempotent projection of an event log onto Postgres: deterministic event id, per-session lock
  (`pg_advisory_xact_lock`), accumulators with `greatest()` that only grow, a late stage that does not overwrite a new one,
  dirty evidence that does not overwrite clean evidence, `agent_stop` before `agent_launched` resolved with a pending row. Raw SQL of
  Postgres, not portable. The webhooks mark "partial list" (`truncated`) when GitHub lists only 20 commits of a
  push. **INSPIRATION** (rules, not code).

### 3.2 Linear

**`lib/linear.ts` (325)**
- GraphQL client (`api.linear.app/graphql`): 3 attempts with backoff and jitter on 5xx/429, 15 s, zod errors,
  `LinearError` with `code` (`conflict`, `not_found`), deterministic `commentId()`. `forbidInTest`. Covered by
  `linear-regressions.ts` (94) and `attachments-regressions.ts`. It is the only part that needs an API key
  (`credentials/` in forge; scripts, not the MCP).
- **ADAPT**: the owner already has `linear-forge` for the model; a factory that claims and comments by script needs its
  own client or to call the MCP from a session. Open decision (section 8).

**`lib/sources/linear.ts` (605)**
- Claimable = state of type `unstarted` + label `factory` (`readyIssues`, first 50). Webhook: HMAC verification
  with skew ≤ 60 s; `linearIntent` translates Issue/Comment into `claim`/`stop`/`answer`. `planResume` (`:113-135`): the
  replies are the comments after the question that are not from the factory or from a previous resume;
  states `completed/canceled/duplicate` close. Stop if the label is removed or the issue is canceled. States it
  moves: In Progress, In Review, Done, Todo (by name; `README.md:63`).
- **ADAPT**: keep the claim rule, `planResume` and the stop; remove webhook and Drizzle (without a public URL,
  the input is a poll every 90 s or the owner's discuss). Partial source of truth: the fine state does not go to Linear.

**`lib/sources/types.ts`, `shapes.ts`, `index.ts` (204)**: `SourceAdapter` interface of 15 methods (`ready`, `announceClaim`,
`writeBack`, `replies`, `stopWanted`, `note`, `labels`, `overrides`, `reopen`, `requeue`...). `fake-source-regressions.ts`
proves that the runner needs nothing specific to Linear, and ESLint (`eslint.config.mjs:6-45`) forbids importing the
client outside the adapter. The owner has a single source: **INSPIRATION** (the list of operations is a good
checklist of what is needed from the tracker).

### 3.3 GitHub

**`lib/github/pulls.ts` (462)**
- **What it does.** Client with zod. `mergePull` (`:351-361`) pins the `sha`; 403/404 `forbidden`, 405 `not_mergeable`, 409
  `head_moved`, any other code throws. `checkStateOf`: `neutral`/`skipped` count as green, an incomplete listing is
  `pending`, a head with no report is `pending` until the grace passes and the base has no required checks, and then
  `none`; `requiredChecksOf` reads the branch protection and the rulesets (a 403/404 counts as "requires nothing").
  Bugbot: `/bugbot/i` in the check name, findings by GraphQL `reviewThreads` (author `cursor[bot]`, severity
  `**High|Medium|Low Severity**`). `upsertComment` idempotent by marker; `createPull` on a 422 returns the open one.
- **Quality.** `github-regressions.ts` (65 asserts, JWT signed and verified) and `merge-decision-regressions.ts:219-328`
  (pagination, required check that does not report). Fragile: no handling of 429 or retry of 5xx; `reviewThreads(first:100)`
  truncates silently; three functions ask for the same endpoint; Bugbot detection depends on the text format of
  Cursor.
- **Dependencies.** GitHub (App). No Neon, Vercel, Modal or Slack.
- **Verdict: COPY** (port to `gh api`): remove Bugbot or leave it behind a switch, paginate GraphQL, add
  retry.

**`lib/github/app.ts` (174)**
- JWT RS256 with `node:crypto`, installation token per repo with a refresh 5 min before expiring and a single flight,
  `evict` on 401. **Why it matters**: an App gives the merger a bot identity different from the owner's
  (marshal recovers a lost merge because the merger is a bot, `pull.mergedByBot`); with `gh` and the owner's
  token, "only the factory merges" stops being verifiable and the rules of not merging go back to being prompt only.
  **ADAPT** (optional) or stay with `gh` and accept it.

### 3.4 Runner (`runner/`, 6,187)

**`runner/merge-decision.ts` (252)**: the decision pass. Per job in `pr`: the repo's policy, registered recipe,
the attempt's evidence (`job_evidence`), PR facts (files, checks, Bugbot in parallel), `decideMerge`, it stores the
decision **only if it changed** (`merge_decided` audit only on change), and under `auto` it merges in the same pass with
the facts read. A head that GitHub already rejected is not retried (`blocked`). `approveMerge` (human approval) goes through
the same path. A new head resets `headSeenAt`: the 60 min timeout runs from the push. **ADAPT**: rewrite on top of
files (one JSON per job, a single writer) and keep the rules.

**`runner/merge-service.ts` (228)**: `mergeNow` rereads and pins the head, checks `canPush`, **stores the `merging` intent
before calling GitHub**, does the PUT with the `sha`, and records the merge once with who asked for it (`via`), starts the
watch and publishes comments. `recoverMerges` rebuilds a merge that GitHub did but that was not written (a crash
right after the call), only if a bot merged it. On `not_mergeable`/`head_moved` it looks again before giving up.
It is the "single path" that ESLint protects (`eslint.config.mjs:57-63`: `no-restricted-properties` on `mergePull`, with a
message that says what to do). Limit of the lint (my inference, not proven): it is a rule on the name of a property, so an alias does not trigger it; and there is no negative case. **COPY** the
structure; in forge the real protection is a tool guard (see 6) plus the lint.

**`runner/post-merge.ts` (180)**: watches the checks of the merge commit on the base for 60 min (`green`/`expired`/`reverted`/
`revert_failed`). Red: `git worktree add -B factory/revert-<n>`, `git revert -m 1` (or the range if it was a rebase), push with
a credential helper that reads the token from an environment variable (never by argv or URL), PR and merge at once;
`revert --abort` and "revert it by hand" if it fails; a failure is not retried. The git sequence is tested literally
(`auto-merge-regressions.ts:373-392`). **ADAPT**. Limit: it only detects what the checks cover, and a repo that
deploys from main has already deployed.

**`runner/verify.ts` (138)**: in the job's sandbox, `git worktree add --detach <dir> <sha>`, checks that HEAD is the
SHA, runs recipe and checks, publishes the evidence with `producer: runner`, at most one verification per job and 2 at the
same time, once per head. The registered recipe wins over the commit's. **ADAPT** without the Modal `host`: it is "the
maker verifies on its own, without trusting the agent's word".

**`runner/ops.ts` (1,012)**: deterministic work, all idempotent. Pieces: `claim` (with cap `maxInFlight`),
`announceClaims`, `resumeAnswered`, `watchdog`, `reconcileUsage`, `writeBack`, `cleanup`, `sendBackForConflict`,
`deliverStops`, `reconcileStops` (a lost webhook does not leave a live run: each tick rereads the source), `launchMessage`
(121 words of prompt). **ADAPT in chunks**; the T3, Codex, slots and Modal parts no.

**`runner/index.ts` (343)**: Bun daemon: intents by Neon Realtime + 90 s timer + reconciliation at startup
(`--once`); serial queue with a hard timeout of 5 min per step (`queue.ts`), `everyAtMost`. **INSPIRATION**: in forge the
equivalent is a `forge factory tick` run by a user systemd timer (Linux), a process that
ends, with no queue or daemon.

**Rest**: `launch.ts` (507), `lifecycle.ts` (547), `sandbox.ts` (358), `base-image.ts` (108), `onboarding.ts` (638),
`intents.ts` (162), `threads.ts` (68), `untracked.ts` (121), `overrides.ts` (184), `heartbeat.ts` (216),
`codex-usage.ts` (97), `slack.ts` (217), `realtime.ts` (79), `outbox.ts` (53), `ingest-client.ts` (23): T3, Modal,
multi-machine, Codex, Slack, Neon, macOS. **DISCARD**. Loose ideas are salvaged: the `pending:` marker that avoids
launching twice (`binding.ts`), "a `gone` thread only if T3 says so, a timeout does not count" (`threads.ts:42-45`), the
90 min limit of the onboarding agent and 45 min of build.

### 3.5 Hooks, MCP, ingest function, `.claude/`

- **`hooks/verify.ts` (143)** — `factory-verify`. `bun hooks/verify.ts [--json] [--no-post] [--timeout-minutes N]`.
  Plans checks (recipe, otherwise `package.json` by lockfile), marks `dirty` if the tree has changes **or if HEAD
  moved while they ran** (`:97-100`), prints per check and the tail of the failed ones, exits 0 only with a clean tree and all
  green, 1 otherwise, 2 if it is not a repo. Outside a factory branch it does not report. 14 CLI cases against real git repos
  (`evidence-regressions.ts:250-293`). **COPY** (to a forge subcommand, writing an evidence file instead of
  sending).
- **`hooks/report.ts` (257)** — translates 6 hook events into factory events and empties the queue. It waits up to 3 s for
  the transcript to be flushed on `Stop`/`SubagentStop` (`readSettled`). **DISCARD** for what was said in points 5 and 7 of section 2; **COPY
  the gotchas** (section 3.9).
- **`mcp/factory-report.ts` (80)** — tool `report_stage`: validates with the same schema as the hook and returns a
  reminder to run `factory-verify` in the `verifying` and `pr` stages; it rejects unreadable captures. A
  reporting failure never fails the call. **ADAPT**: the model reports the stage and a script validates and annotates; consistent with
  "the state is written by a model, the validation is a script". Register it in `config/mcp-registry.json` (forge
  manages it).
- **`functions/ingest/index.ts` (108)** — three POST routes with a constant-time secret / HMAC; `record()` inserts the
  delivery with `onConflictDoNothing().returning()` and does not create intents if it already existed (`:24-47`). **DISCARD**; single-delivery
  pattern as **INSPIRATION**.
- **`.claude/settings.json` (22)** — dogfood hooks, out of date against `lib/target-wiring.ts` (without `permissions.allow` or
  `enabledMcpjsonServers`). **DISCARD**.

### 3.6 Modal, sandbox, T3, macOS

All **DISCARD** as code (forge manages the Modal CLI; the owner does not use T3; it is macOS). These ideas do remain, with
file:
- `lib/sandbox.ts:26-33`: the agent's browser goes out through a dead proxy `127.0.0.1:9` except loopback, so that a
  page with instructions cannot reach an agent with a GitHub token. Defense against prompt injection from the web.
- `runner/sandbox.ts:152-161,351`: secrets through the file API with `chmod 600`, never on the command line;
  `IS_SANDBOX=1` because Claude Code refuses to give full access as root without it.
- `lib/sandbox-image-build.ts:36-37,224-232`: the image is verified (versions, pstack installed, hooks that run)
  **before** recording its id; if it fails the previous one remains. "Fail if it does not match" pattern (rule 4 of forge).
- `lib/sandbox-image-build.ts:178-197`: lock by pid with dead pid detection, atomic write 0600.
- Hibernation: Modal charges per second, hence `hibernateAfterMinutes: 5`. On Linux a stopped worktree costs nothing;
  no snapshot or "waking up" is needed. What the sandbox really gave is isolation for `full-access` without
  permissions; locally it is covered with worktrees and Claude Code permissions, or `bwrap`/container if more is wanted.
- `lib/host.ts` (111) is adapted: `JobHost` (`run`, `readFile`, `writeFile`, `exists`, `list`, `mtimeMs`, `remove`),
  `localHost` and `modalHost` interchangeable, typed errors (`HostGoneError`, `HostAsleepError`, `WakeDeferredError`),
  injectable registry so that the hooks do not load the Modal SDK. It is not the threads abstraction: that is spread
  across `runner/threads.ts` and `lib/t3-client.ts`. To re-point it at `claude -p` seven operations are needed: `start`,
  `send`, `read` (running/stopped/gone), `activity`, `list`, `interrupt` (idempotent by id) and `subagents`.
  `start` = `claude -p --session-id` in the worktree; `read` = live process + transcript JSONL; `send` =
  `claude -p --resume`, but T3 queued the message after the busy turn and with `-p` a queue of its own would have to be built;
  `interrupt` = signal. It is viable but it is new construction, not ported.
- Exact macOS: `runner/heartbeat.ts` (`scutil` :25, `ioreg IOPlatformUUID` :27-31, `vm_stat` :38-70, `df -k
  /System/Volumes/Data` :71), `scripts/install-runner.ts` (all of it: LaunchAgent, plist, `launchctl`, `~/Library`),
  `scripts/setup-github-app.ts:131` (`open`), `lib/transcript.ts` (prefix `-Users-jan-` in a test), `components/panel`
  (copy with "Mac").

### 3.7 Database and state (`db/`, `drizzle/`)

16 Drizzle tables (`db/schema.ts`, 477): `jobs`, `events`, `runs`, `agents`, `job_evidence`, `job_screenshots`, `intents`,
`intent_receipts`, `webhook_deliveries`, `machines`, `audit_log`, `settings`, `repo_settings`, `codex_slot_leases`,
`slack_messages`, `notification_settings`. 40 migrations in 386 lines of SQL (the JSON snapshots are 99 % of the
directory). **DISCARD the code.** As a specification of what state a factory must track, `jobs` is the map:
- Identity: `id` (`fuente:id_externo`), `key`, `title`, `url`, `description`, `repo`.
- Stage: `stage`, `stage_at`, `stage_summary`, `question`, `pr_url`, `stage_event_id` (the event that set the stage, for
  idempotency of the write-back).
- Attempts: `attempt`, `previous_failure`, `attempt_note` (with the attempt, so that an old note is not applied to a
  retry).
- Conversation: `answer`, `answered_at`, `delivered_reply_ids`, `resume_context`.
- Watch: `nudged_at`, `nudged_stage`, `stop` (verifiable record), `conflict_head`.
- Merge: `merge_assessment` (what the agent says), `merge_decision` (what the code decides), `evidence` (summary).
- Policy per repo (`repo_settings`): `autonomy` off/trial/auto, `protected_paths`, `max_changed_lines`,
  `require_bugbot`. These last two columns remain in the table after the gates were removed.
- `audit_log`: `actor`, `action`, `job_id`, `target`, `head_sha`, `result`, `detail`. It records each merge attempt
  (`merge_requested` before, `merge_failed` when it stops).
- Garbage: `jobs.budget_usd` ("Unused"), enum `budget` in `stages.ts`, 0029-0034 almost only `ALTER TYPE ... ADD VALUE`.
  `source` went from enum to `text` so as not to migrate any more. The migrations seed data with assumptions about the environment (0015
  "only a Mac"). `webhook_deliveries.payload` stores the whole body.

For the owner this becomes files: one JSON per job, a single writer per file, an append-only audit log
(TSV), and the derived `NEEDS-YOU.md` inbox.

### 3.8 Panel, Slack (`app/`, `components/`, `proxy.ts`, `lib/slack*`)

- **Panel (10.2 K lines; `components/panel` 6,286, `components/ui` 2,744, 22 generated shadcn components).** Screens
  Jobs (board/list), Inbox, Machines, Repositories, Settings. Tidy code, `switch` with `never` repeated, logic
  separated from the UI (`cards.ts`, `inbox.ts`) so it can be tested; the large components (`inbox.tsx` 413,
  `repositories.tsx` 414, `settings-form.tsx` 408, `run-detail.tsx` 383) have no test of their own. Dependencies: Neon (data,
  Realtime, Auth), Vercel (the 4 MB image limit comes from Vercel's 4.5 MB cap), T3 (81 references in
  `components/panel`), Modal (21), Slack, and copy with "Mac". **DISCARD.** Presentation ideas that are worth as the
  content of a Markdown that the model writes: `stage-timeline.tsx` marks the rejected steps with their reason;
  `evidence.tsx` shows per commit command, duration and output, opens the failure by default and warns "without a commit it proves
  nothing"; `merge-decision.tsx` puts side by side what the system decides and what the agent says.
- **Authentication (`lib/auth`, `proxy.ts`).** Neon Auth with an email list; `isOwner` requires a verified email because
  registration is opened for a moment to create the owner. It is a good security observation and it is not needed: it is his
  machine. `proxy-regressions.ts` proves that each exclusion of the matcher ends at a path boundary
  (`/auth/sign-in-evil`, `/api/slackx`). **DISCARD.**
- **Slack (≈ 1,500 lines plus 1,200 of test).** Only the design lesson stays: one message per event with a stable id
  and a `posting` row before publishing, `uuidFrom(seed)` that makes a repeated request identical
  (`slack-request.ts`), `SECRET_PATTERNS` of `redact` (`lib/slack.ts:222-238`), quiet hours that let through only
  the failed reverts and the unconfirmed stops. **DISCARD** everything (The owner's decision).

### 3.9 Documentation (`docs/`, `README.md`)

| Document | Lines | Words | Verdict | Note |
|---|---:|---:|---|---|
| `README.md` | 321 | 4,080 | DISCARD | Installation in 9 steps of Mac/Neon/Vercel; the order with dependencies between steps is a good model of form. Two steps force changing the author's values (App name, `PRODUCTION_ENDPOINTS`) |
| `docs/operations.md` | 294 | 14,926 | INSPIRATION | The densest and most faithful reference; 12 checks against the code, 0 errors. Not copied whole |
| `docs/hooks-observed.md` | 53 | 1,106 | COPY | Real hook payloads (2026-10-23, Claude Code 2.1.x). Two mismatches: the matcher it states (`Agent\|mcp__...`) versus `lib/target-wiring.ts:19` (no matcher), and T3 fragments |
| `docs/research/claude-code-building-blocks.md` | 363 | 4,539 | DISCARD | Summary of public documentation; the document itself says it read ~100 K of 274 K characters; many lines "from memory/UNVERIFIED" |
| `docs/research/factory-concepts.md` | 82 | 1,751 | INSPIRATION | List of factory failures (rot, review bottleneck), tagged `[P]/[S]/[V]`; almost all secondary |
| `docs/research/pstack-lifecycle.md` | 166 | 3,364 | INSPIRATION | Read from the real pstack 0.9.69 files; its 11 gaps (§5) are what marshal built |
| `docs/research/pstack-machinery.md` | 200 | 3,989 | INSPIRATION | Inventory; §3: pstack installs only one hook (`SessionStart`), "no guarantee is enforced with code" |
| `docs/research/pstack-playbooks.md` | 201 | 4,129 | INSPIRATION | Overlaps with lifecycle |
| `docs/research/stack-notes.md` | 91 | 1,960 | DISCARD | Next/shadcn/Convex; §4 hooks as a lead |
| `docs/mockup/panel.html`, `docs/images/*`, `docs/screenshots/*` (20 PNG) | 287 | 2,103 | DISCARD | Mockup and captures of 2026-10-23; only worth as evidence of failures (3.10) |

Content of `operations.md` that the previous report did not read and is worth it (rule, and whether code or prompt enforces it according to the doc):
- **Evidence/outbox:** disk queue, 2xx deletes, 400 to `outbox-rejected/` after retrying one at a time, discard with
  record at 10,000, draining with a cap of 4 s per hook and 3 s per `report_stage`. Code.
- **Human GitHub reviews:** a review that is not from a bot with "request changes" or "comment" becomes an intent with
  key `github:review:<id>`; if the job cannot receive it yet it stays open and is discarded at 24 h
  (`runner/inbox.ts:24`). Approving and merging overrides reasons of the agent and of Bugbot, never facts (red or in-progress check,
  conflict). Code.
- **Stop:** polite message, at 60 s `t3_thread_interrupt`, confirmed after 30 s without activity, `unconfirmed` at
  5 min. Declared failure: T3 refuses to interrupt `full-access` threads (`runtime_mode_escalation_denied`). Code.
- **Repos without CI:** a head without checks is `pending` as long as CI can start; after 5 min and with no check required by the
  base, `none`, and the factory's own evidence at the head is the only CI. A permission that the App cannot read
  (403/404) counts as "requires nothing" (the author's decision). Code.
- **Rollout (`scripts/rollout.ts`):** 7 idempotent steps that stop at the first failure, refuse if there are jobs in
  flight (`--wait` up to 6 h), reinstall the runner and demand a tick without errors. The **canary** is a ticket with the
  label `review`, which is a hard limit and therefore is not merged even in `auto` repos: testing the whole factory with
  a ticket that the system is obliged to reject.
- **Testing:** the 51 suites against a disposable Neon branch (expires at 2 h) and `lib/test-mode.ts`.
- **Gates outside declared coverage:** files that a script runs (lint or test configs) and `package.json`
  outside the root.
- **Obsolete after 2026-10-29:** nothing in `operations.md` (traces: `jobs.budget_usd`, `hooks/budget.ts`).

**Gotchas of `hooks-observed.md` that the owner's hooks will also find:**
1. A foreground agent fires PreToolUse, then **SubagentStop**, and then PostToolUse: the end arrives before joining
   `agentId` with `toolUseId`. In the background: PostToolUse, `Stop` of the main turn and SubagentStop much later.
2. `Stop` and `SubagentStop` fire before the last line of the transcript is flushed; the first version reported zero
   tokens. Solution: poll for up to 3 s inside the async hook.
3. No payload says that a subagent failed.
4. Subagent tokens are not in the main transcript; the cost is main + each subagent.
5. `model` in the input is an alias ("haiku"); the resolved id is in the subagent's transcript and in
   `tool_response.resolvedModel`.
6. The MCP server receives `CLAUDE_CODE_SESSION_ID` fixed at startup, which is not updated when resuming or forking; the
   MCP call carries no session id.
7. PostToolUse does fire with MCP tools (`mcp__<servidor>__<herramienta>`).
8. Subagents with `isolation: "worktree"` work in `<repo>/.claude/worktrees/agent-<id>` with branch
   `worktree-agent-<id>`; their hooks see that `cwd`. A session-to-work map is needed. The worktrees in `.claude/`
   break the repo's lint if they are not ignored (`scripts/install-target.ts:128-137` adds `.claude/**` to the ignores).
9. `enabledMcpjsonServers` in `.claude/settings.json` is what loaded the project server (without it, untested).
10. The tests were done with `permission_mode: bypassPermissions`: nothing to say about an environment with permissions.

### 3.10 Real failures that the captures teach

One agent saw four of the 20 and deduced the rest of the names and commits; I mark what is inferred.
- `budget-exceeded.png` (seen): FAC-7 fails with "budget exceeded ($0.40 of $0.30)"; the panel says 0.46 $. The cap is
  checked only when calling a tool. It killed a job with the verification ready.
- `subagent-budget.png`, `interrupted-cost.png` (inferred from `dca6ec2`, `72c792b`): the spend of subagents in flight did not
  count, and an interrupted run does not fire `Stop`.
- `watchdog-failed.png` (seen): FAC-5 fails with "no progress in stage implementing for 5 min after a watchdog nudge";
  today the threshold is 30 min. The thread stopped without warning.
- `conflict-waiting.png` (seen): FAC-10; main had already changed in the opposite direction through another ticket. The agent
  asked with three options. **Two concurrent tickets can contradict each other in product, not only in files**, and
  the factory does not detect it until the second one reaches PR.
- `webhook-latency.png` (seen): FAC-11 with conflict; it justifies the 90 s timer that reconciles lost
  webhooks.

### 3.11 Tests and checks (`scripts/`, `eslint.config.mjs`)

- **Harness.** `scripts/test-branch.ts` (104): creates a Neon branch from production (inherits the real data) with
  `--expires-at +2h`, waits up to 60 s for it to respond, checks `endpointOf(directa)`, runs `drizzle-kit migrate`,
  launches each suite in alphabetical order as a separate `bun` process, deletes the branch in `finally` and on SIGINT/SIGTERM,
  prints `FAILED: a, b` or `all N regression scripts passed`. `serve.ts` (20) acts as a fake HTTP server (port 0).
  `fixtures.ts` (47) has two factories. Each suite is a script with `node:assert/strict` and an intent message in almost
  every assert; the DB ones use `try/catch` with `process.exitCode = 1` and a `finally` that deletes by prefix (exception:
  `source-regressions.ts` does `db.delete(jobs)` without a filter, safe only because of the guard).
- **Figures.** 51 suites, 11,057 lines, 2,474 lines of `assert` (`equal` 1,093, `deepEqual` 844, `ok` 273, `match`
  182, `throws/rejects` 63, `doesNotMatch` 6), underestimated where there are loops or helpers. Test/code ratio 0.62:1
  over the logic. No CI (the repo has no `.github/`); the only verification is `bun run test:regressions` by hand.
- **Determinism.** The pure logic uses a fixed clock; the suites with a DB mix `Date.now()`, and `evidence` uses a real `sleep 1`.

| Suite | Lines | Asserts | Verdict | What is ported |
|---|---:|---:|---|---|
| `merge-decision-regressions.ts` | 514 | 116 (+22 `handsOver`) | COPY | L.45-266 pure; L.331-500 (DB) are redone on top of files |
| `evidence-regressions.ts` | 469 | 99 | COPY | L.75-173 pure; L.175-293 CLI against real git |
| `stages-regressions.ts` | 93 | 14 in loops | COPY | Forbidden ones by Cartesian product |
| `watchdog-regressions.ts` | 50 | 14 | COPY | Fixed clock |
| `job-key-regressions.ts` | 52 | 12 | COPY | 11 invalid branches, round trip |
| `auto-merge-regressions.ts` | 469 | 88 | ADAPT | Merge/revert sequence; redo fake GitHub |
| `github-regressions.ts` | 255 | 65 | ADAPT | JWT, results of `mergePull` |
| `cleanup-regressions.ts` | 114 | 22 | ADAPT | Worktrees with real git |
| `screenshot-regressions.ts` | 180 | 51 | ADAPT | Escape through symlink, UI rule without captures |
| `migrate-guard-regressions.ts` | 71 | 21 | ADAPT | Adversarial cases and "does not print credentials" |
| `budget-regressions.ts` | 64 | 8 | ADAPT | How to test a hook (JSON on stdin, fake HOME, exit code) |
| `lint-boundary-regressions.ts` | 32 | 1 in a loop of 12 | INSPIRATION | `ESLint.lintText` with a virtual `filePath`: positive and negative |
| `inbox-regressions.ts` | 600 | 170 | INSPIRATION | `approvalBlockers` as cases |
| `ingest-regressions.ts` | 163 | 38 | INSPIRATION | Out-of-order events |
| `claim`, `conflict`, `resume`, `retry`, `untracked`, `archive`, `outbox`, `playbook`, `launch`, `overrides`, `fake-source`, `webhook`, `transcript` | 2.4 K | — | INSPIRATION | Runner steps; `fake-source` proves that the source abstraction is real |
| `repositories`, `settings`, `onboarding`, `sandbox`, `lifecycle`, `base-image`, `stop`, `t3-pairing`, `codex-usage`, `heartbeat`, `slack*`, `linear`, `attachments`, `new-job`, `relabel`, `source`, `owner`, `proxy`, `live-mode`, `realtime`, `run-links`, `rollout` | 5.5 K | — | DISCARD | Discarded modules; `source-regressions.ts` compares a literal of ~300 lines |

Individual cases: `canary.ts` (139) and `stage-history-check.ts` (144) are the most original of the test layer. **Canary**:
archives a fixed ticket with the label `review`, waits up to 60 min and checks that it launched, opened a PR, attached a capture,
ran `factory-verify` at the head and "handed over, not merged" (reads the label back before a decision exists).
**`stage-history-check`**: reproduces, without writing, all the historical stage events by the new rules and by the
old ones and compares with the `jobs` rows; exits 1 if there is a discrepancy. It serves to merge a refactor of the state
machine with evidence. `ingest-smoke.ts` has no asserts or exit code: it is not evidence. `scripts/sql.ts` queries
production without a guard.

**`eslint.config.mjs` (66).** Next `core-web-vitals` + TypeScript, plus `boundary({linear, adapters, named})`, which generates
`no-restricted-imports` and `no-restricted-syntax` (covers dynamic `import()`, `require` and `sourceFor("literal")`), once
per zone because flat ESLint replaces the rule instead of merging it (everything, `lib/*.ts`, `lib/sources/**`, `scripts/**`,
adapter and its test with everything off), and `no-restricted-properties` on `mergePull`. Each message says how to fix it
("Record an approve_merge intent instead"), which is proposal 3 of discuss 2.7 ("the error message is the prompt").
**Strong INSPIRATION**: copy the principle, with a negative for each rule.

## 4. Commands and scripts

The repo defines no slash commands, skills or agents. This is what someone runs:

| Command | What it does | Verdict |
|---|---|---|
| `bun run dev / build / start / lint` | The panel's Next.js; `lint` = ESLint | DISCARD |
| `bun run test:regressions` (`scripts/test-branch.ts`) | Disposable Neon branch, migrates and runs the 51 suites; accepts a prefix | ADAPT (without Neon; see 3.11) |
| `bun run db:generate / db:migrate` | Drizzle | DISCARD |
| `bun runner/index.ts [--once]` | The daemon (or one reconciliation and exit) | INSPIRATION (`forge factory tick`) |
| `bun hooks/verify.ts [--json] [--no-post] [--timeout-minutes N]` (`factory-verify`) | Checks at HEAD, evidence | COPY |
| MCP tool `report_stage` (`mcp/factory-report.ts`) | The agent reports the stage, validated | ADAPT |
| `bun scripts/setup-github-app.ts` | Creates the GitHub App by manifest, stores the pem 0600 | ADAPT (name, no webhook, `xdg-open`; only with an App) |
| `bun scripts/install-runner.ts` | macOS LaunchAgent, only restarts if the plist changed | DISCARD (idea: `systemd --user` unit) |
| `bun scripts/install-target.ts <repo>` | Wires hooks, MCP and playbook into a repo | DISCARD (forge generates it; keep the lesson of the ESLint ignore) |
| `bun scripts/install-webhooks.ts` | Linear webhook by GraphQL | DISCARD |
| `bun scripts/rollout.ts [--wait] [--checkout]` | 7-step deployment with canary | DISCARD (Vercel/Neon/Modal; idea: stop at the first failure, redeploy only if the bundle's inputs changed) |
| `bun scripts/canary.ts [--repo] [--timeout-minutes] [--checkout]` | Ticket that cannot be merged, end to end | INSPIRATION |
| `bun scripts/stage-history-check.ts` | Repeats the history against the new rules | INSPIRATION |
| `bun scripts/sandbox-image.ts`, `repo-image.ts`, `repo-secret.ts` | Base Modal image, warm image per repo, Modal secret with hidden input | DISCARD |
| `bun scripts/sync-linear-labels.ts` | Creates the label groups in Linear | DISCARD |
| `bun scripts/sql.ts` | Ad hoc query against production, without a guard | DISCARD |
| `bun scripts/migrate-guard.ts` | Before `db:migrate` on Vercel: denies migrating production from a build that is not one | ADAPT (pattern) |
| `bun scripts/ingest-smoke.ts`, `webhook-smoke.ts` | HTTP smoke test against the deployment; the first one without asserts | DISCARD |
| `neon …`, `vercel …`, `launchctl …`, `t3 …`, `gh …` (README) | External CLIs | DISCARD (forge manages Neon, Vercel, Modal; `gh` is needed) |

## 5. Prompt and playbook texts

Words with `wc -w` (those of code, of the quoted strings of the indicated range: approximate). The owner copies the text
from outside verbatim, so it says what goes in whole, what goes out whole and what has to be rewritten.

**`playbooks/factory.md` (1,796 words, `:1-75`), by sections:**

| Section | Words | Verdict |
|---|---:|---|
| Frontmatter + introduction (`extends: bug-fix, feature, opening-a-pr, babysit`, "No human reads this thread...") | 137 | ADAPT: the introduction says "nobody reads this thread", which does not hold for the discuss |
| Standing rules (`:11-21`, 8 rules) | 487 | ADAPT, see below |
| Triage (`:23-29`) | 104 | COPY (the ambiguity test: write the acceptance criterion from the text alone; if it cannot be done, `waiting`) |
| Resumed runs (`:31-37`) | 145 | COPY ("build that option and nothing the reporter did not ask for") |
| Merge conflicts (`:39-47`) | 180 | COPY (`git merge origin/main`, never rebase or force-push, `merge --abort` and `waiting` if they contradict each other) |
| Merge assessment (`:49-55`) | 295 | ADAPT: it is what decides the merge; replace with the discuss's rubric |
| Changes to the bundled playbooks (`:57-75`, 14 patches) | 448 | ADAPT/DISCARD per patch, see below |

The 8 rules of "Standing rules": **Report every stage** (`report_stage`; depends on whether the tool is adopted: ADAPT);
**Never ask in the thread** (DISCARD: clashes with the discuss); **Blocked or ambiguous means `waiting`** (COPY minus the
tool name); **Never merge yourself** (COPY, and back it with a code guard, not only text);
**Clean up only what you started** (no `pkill`/`killall` by name, stop your own PID; COPY: it answers weak point
11); **Prove the commit you ship** (`factory-verify` on the final pushed commit and with a clean tree; COPY);
**Show the pages you change** (Playwright MCP, up to 6 captures; ADAPT to `agent-browser`); **Giving up means `failed`**
(three rounds; COPY and count by script).

The 14 patches (words): reproduce (18), ask only with a reason (59), plan (10), mandatory failing test (47),
separate commits (30), verify same surface (24), `how` (12), delegate to subagent (17), verify surface
(24), commits with the job key (25), link to the issue in the body (26), immediate babysit (39), no `/loop` (41),
READY and three rounds (70). Those that oblige (`factory-verify`, red test, test commit separate, three rounds) are copied;
those of `report_stage` go out if it is not adopted; all depend on the anchor phrase existing in the pstack that is used (the previous
report checked them against the pin `614d2f9…`).

**`playbooks/onboarding.md` (804 words):** introduction 98, rules 113, "Read the repo" 79, "Write the recipe" 255, "Prove it"
79, "Deliver it" 180. It works whole except "Never ask in the thread. Nobody answers" (113 words of rules, 1 rule): it has to be
changed to "propose and wait for approval". **ADAPT.** Condition of use: that the owner decides to have recipes per repo.

**Prompt strings inside the code:**

| Text | File:line | Words | Verdict |
|---|---|---:|---|
| `launchMessage` (first message: issue, "unattended run", "never merge yourself", `factory-verify`) | `runner/ops.ts:629-660` | ~121 | ADAPT |
| `resumeMessage` + `qaBlock` | `lib/resume.ts:11-21` | ~54 | COPY |
| `nudgeMessage` (watchdog) | `lib/watchdog.ts:55-61` | ~50 | ADAPT |
| `conflictMessage` | `lib/conflicts.ts:35-48` | ~112 | COPY (duplicates the playbook section) |
| Stop message | `runner/ops.ts:955-960` | ~30 | ADAPT |
| `playbookSection` (which playbook, and that the factory's one wins over the repo's copy) | `lib/playbook.ts:40-56` | ~71 | DISCARD (the documents go in the repo) |
| `withRecipeNote` and recipe notes | `runner/launch.ts:383-396` | ~90 | INSPIRATION |
| `changesMessage` ("Update the same branch and PR, then report the PR again with a fresh assessment.") | `lib/inbox.ts:~163` | ~40 + quote | ADAPT |
| `ownerNoteSection`, `followUpIssue` | `lib/inbox.ts:146,~200` | ~70 | INSPIRATION |
| Description of the `report_stage` tool | `mcp/factory-report.ts:66-78` | ~110 | ADAPT |
| `.describe()` of `stageReportShape` and of `assessmentInputSchema` | `lib/events.ts:38-56`, `lib/assessment.ts:14-60` | ~42 + ~144 | ADAPT (they are what the agent sees in the tool) |
| `VERIFY_HINT` | `mcp/factory-report.ts:22` | ~28 | COPY |
| `agentMessage` of onboarding | `runner/onboarding.ts:216-226` | ~100 | ADAPT |
| Text of the `fallbackComment` warnings (fallback model) | `runner/overrides.ts:139` | ~50 | INSPIRATION |
| Slack texts (USAGE, modals, confirmations) | `lib/slack*.ts` | ~190 | DISCARD |

**What a thread loads before starting** (previous report): ~8,340 words for a bug. With this breakdown, factory.md
(1,796) plus the four pstack playbooks (bug-fix 364, feature 431, opening-a-pr 1,092, babysit 1,372) is the bulk; if
the owner adapts his own playbooks, the 14 patches become text of his own and the load drops to what he writes.

## 6. How it would fit into the framework and into forge

The shape of the framework (which folder, which name) is not decided: this is a proposal, not a fact. The rules of forge
that condition where each thing goes: only the installed checkout writes; a generator is dry-run until `--apply`; each new
check carries a negative control; nothing personal in an engine file; a new integration carries a switch, a SKIP line
and a FAIL with the fix; a skill is never part of the engine.

| Piece that stays | Where I would put it | Why there |
|---|---|---|
| `merge-decision`, `trusted-checks`, `evidence`, `stages`, `watchdog`, `globs`, `factory` (key and branch) | An engine package (`forge/factory/`, Python, pure functions) with its tests in `tests/` | It is deterministic logic, without personal data, with a negative control per rule |
| Policy per repo (`autonomy` off/trial/auto, protected paths, maximum lines, "human only" labels) | New profile field in `lib.PROFILE_FIELDS` | "A new profile field has its row"; the profile is per project, just like autonomy per repo |
| Limits (30/30 min of watchdog, 60 of watch, 5 of grace without CI, 3 of rounds) | `config/forge.json` | The user's values go in config, not in the engine |
| `factory-verify` | Subcommand of `bin/forge` (or `scripts/`) | It is a script, not a hook (lean hooks decision); it writes an evidence file |
| PR client (`gh api`): facts, merge with `sha`, comment with marker, revert | Engine module with `gh` as a dependency (`forge doctor` SKIP/FAIL row) | The single merge path must be a single place |
| Single merge path as code | `hooks/guard_tool_use.py` (already exists and fails open; it has to be closed for these cases) | Turns "never merge yourself" from prompt into a code rule; it is the gap "the consent window has to be built" (2.7.2) |
| Approving by fixing the SHA seen | The consent window (`consent-run`) | Consent is about what he saw |
| Factory tick (`claim`, watchdog, resume, decide, watch) | `forge factory tick`, launched by a `systemd --user` timer; or a workflow in `.claude/workflows/` | A process that ends, idempotent, without daemon or queue |
| Job state | Files in the project's repo: one JSON per job with a single writer, append-only TSV audit log, `NEEDS-YOU.md` regenerated by the model | The owner's rules (documents in the repo, one writer, plain text) |
| Transition table | Framework data (JSON next to the playbooks), validated by the engine | It is the tree that the owner wanted to leave written down |
| Playbooks (patches, ambiguity, resume, conflicts) | Framework text / user skills, never the engine's | "A skill is never part of the engine" |
| Worktree cleanup | Engine script, `--dry-run` by default; `hooks/worktree_guard.py` already exists | Same place as the rest of forge's hygiene |
| Linear (claim, comment with own id, `planResume`) | Agent: `linear-forge` (MCP). Script: client with key from `credentials/` via `${VAR}` | Open decision (section 8) |
| `redact` and `SECRET_ENV` | `scripts/security/` or `forge/lib` | Partial answer to the gap of secrets in transcripts |
| `hooks-observed.md` | The framework's `docs/` | Primary source for writing hooks |
| Canary and history repetition | `forge doctor` / `scripts/dev/gate.py` | They are integration checks |

**Order in which it would be brought in** (each step useful on its own, without touching infrastructure):

1. **the owner's prerequisites**: `NOTICE` of the source; language (Python); where the state lives (3.7). Without this, nothing is
   written.
2. **Transition table + merge decision + evidence + trusted edits + globs**, with the pure cases of
   `merge-decision-regressions.ts:45-266`, `evidence-regressions.ts:75-173`, `stages`, `watchdog`, `job-key` ported
   **with a negative control per rule** (one being missing is what the original repo does not have). Output: `forge factory
   decide --json` on a file of PR facts, without network. The gates from `ee22770^` are recovered here.
3. **`factory-verify` as a subcommand**, evidence per SHA outside the SHA. Cases of `evidence-regressions.ts:175-293`.
4. **GitHub facts through `gh api`** (checks, mergeability, files) and **Trial mode**: the decision is run on real
   PRs and "would have merged / would have gone to a person" is recorded without acting, for weeks, comparing with what
   the owner did (marshal recommends Trial but its author chose Auto from day one).
5. **Single merge path + tool guard + audit log**, with the `merging` intent stored beforehand and the
   recovery after a crash. Cases of `auto-merge-regressions.ts`. Here `auto` is activated in one repo, only bugs and
   mechanical changes, only if the discuss marked it.
6. **Watching main and revert** (only in repos with CI that covers something); **watchdog**, **verified stop** and
   **worktree cleanup**.
7. **Linear glue**: claim by label, comments with own id, the wait and resume protocol,
   `NEEDS-YOU.md`.
8. **Playbooks**: the 14 patches and the useful sections of `factory.md`, verbatim, when steps 2-6 exist (the
   text promises things that the code must be able to check).
9. **Optional**: repo recipes (`.factory/setup.json`) if some project asks for it; canary and history repetition
   as release checks.

Never: Slack, panel, Neon, Vercel, Modal, T3, macOS. Size estimate (not measured): what is brought in adds up to ~2,000
lines of TypeScript (≈ 12 % of the logic repo) plus about 1,500 lines of ported test cases.

## 7. What it already solves from discuss.md

**Weak points (2.3)**

| # | Weak point | What marshal brings | Coverage |
|---|---|---|---|
| 4 | The system is skipped | `stageReportSchema` rejects a stage without its artifact (`pr` without URL, `waiting` without question, assessment outside `pr`); watchdog; but the agent reports its own stages | Partial: it validates the report, not that the step was done |
| 5 | Says "done" without it being so | `factory-verify` + `headEvidence`: the runner repeats the checks itself and only accepts evidence of the exact SHA, clean tree, command = recipe | Strong |
| 6 | Green but wrong | Bugbot (external reviewer), mandatory captures in UI changes; in its demo the agent declared itself confident with the visual verification having failed | Partial |
| 7 | Weak tests | `trusted-checks` protects the oracle (recipe, CI, scripts); the red test first and the separate commit are only prompt (`factory.md:65-66`); it does not detect weakened assertions | Partial; the "test seen to fail" control is missing |
| 8 | Changes what nobody decided | `review` label, trusted edits; the gates by paths, size and major bump are in `ee22770^` | Only if recovered |
| 9 | Irreversible without my yes | Single merge path with pinned `sha`, lint, stored intent, audit, migration guard; approve by fixing the SHA seen | Good mechanisms; there is no consent window, and in `auto` the merge does not ask |
| 10-11 | Garbage and writes outside the repo | Worktree policy (`planCleanup`, salvage), rule "clean only what you started" | Partial |
| 12 | Verifies where it should not | Browser in sandbox and captures; the gate only exists if the agent had a browser (`browser: job.execution === "modal"`) | Partial |
| 13 | Cost | Usage by transcripts, "unknown" cost if a price is missing; hard limits withdrawn for having killed jobs | Partial; evidence in favor of not setting a cap |
| 15 | Failures of the framework itself | Watchdog, outgoing queue with rejected items, `forbidInTest`, reconciliation rules | Partial |
| 16 | Asks badly | Ambiguity test, question with 2-3 concrete options, resume with the answer as a specification (`factory.md:16`, `planResume`) | Strong |
| 1 | Misunderstands me | "Assumptions I made" in the PR and the assessment make the reading visible; it does not validate it | Partial |
| 2, 3, 14, 17 | Course after compacting, oversizing, slowness, results | Nothing (it removed the size gates) | None |

**Gaps (2.7)**
- **1 Secrets in transcripts:** `redact` (`lib/recipe.ts:192-201`), `SECRET_ENV`, redaction of the output tail and
  `SECRET` of `runner/untracked.ts`; partial answer, for output text, not for transcripts.
- **2 Consent window:** it gives the mechanics (single path, `sha`, prior intent, audit, `migrate-guard`), not
  the window; marshal does not have it.
- **9 Permissions for many subagents:** no; it solves it with `full-access` in a sandbox.
- **11 Reviewer of findings with judgment and a record of discards:** `reviewSummary` counts open and resolved by
  severity; there is no record of discards with a reason.
- **12 Missing weak points:** *deletes what is not its own*: prompt rule "never stop a process you did not start"
  and the `held`/salvage policy; *the fallback model degrades without a warning*: `announceFallbacks` warns once per attempt in
  the issue; *worktrees without ignored files (`.env`)*: the recipe lists `env` by name with `required` and it is asked for before
  building (`missingEnv`).
- **2.7 proposal 3 (mechanical before text):** the clearest example in the repo is ESLint with the fix in the message.
- **2.7 proposal 5 (classify errors by cause):** the `causa` of `STAGE_TRANSITIONS` and the reason of `refuse`.
- **2.7 proposal 6 (a battery wider than the changed zone):** `stage-history-check.ts`.
- **Closure of "cap of 3 rounds" (2.5):** it is only prompt in marshal; mechanical counter proposed in point 3 of section 2.
- **It does not solve:** 3, 4, 5, 6, 7, 8, 10, 13 of 2.7.

## 8. Open decisions for the owner

1. **Where is the evidence of a SHA stored?** It cannot go inside that commit. Options: a state folder outside the repo
   (breaks "documents inside the repo"), an evidence branch, or the PR comment as a mark. It is the only thing that the
   original design solved with a database.
2. **Who writes the event log and the evidence?** The state is written by a model (decided); the evidence
   has to be written by the script that runs the checks, because its value is that the model does not state it. Proposal: model
   for the narrative state and `NEEDS-YOU.md`, script for evidence and audit.
3. **Own Linear client for scripts or call the MCP from a session?** It changes where the key lives and whether the tick
   needs a model to claim.
4. **Bot identity (GitHub App) or `gh` with his token?** Without an App, "only the factory merges" is not verifiable.
5. **What is recovered from `ee22770^`?** Protected paths, 300 lines, major bump, first attempt only: the natural thing is to
   see them as per-profile policy, not as constants.
6. **Tick by systemd user timer, or a workflow launched by hand?** The original factory assumes an
   always-live process.
7. **Is Bugbot used?** It is a paid Cursor service; without it, the "independent reviewer" is a piece of its own.
8. **Extension of `trusted-checks` to Python/other projects**: there is no equivalent to `scripts` of `package.json`.
