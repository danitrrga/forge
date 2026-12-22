# marshal-factory: the workflow tree of a "software factory" on Claude Code + pstack

Date of the report: 2026-11-01. For the owner's discuss (`discuss.md`, 2.5 "Software factory").

## 0. The essentials before the detail

- **The factory does not distinguish bug from feature.** The type is decided by the agent itself reading the ticket, only to choose
  which pstack playbook it follows (`playbooks/factory.md:26`). Neither the code nor the decision to merge use that type
  (grep of `bug`/`feature` in `lib/`, `runner/`, `mcp/`, `hooks/`, `db/schema.ts`: no results outside Bugbot). A
  feature that the agent considers "confident" merges by itself just like a bug. "Bugs without me, features with me" is a
  rule that the owner would have to add; the factory does not bring it. What it does bring to implement it: the label `review`
  (forced handover, `lib/merge-decision.ts:19,169`) and the autonomy per repo Off/Trial/Auto (`:10-14`).
- **The human still writes every ticket.** There is no input from CI failures, monitoring or user
  reports: only Linear with the label `factory`, the panel ("New job", which creates the issue in Linear) and Slack
  (`/factory`) (`README.md:5`, `docs/operations.md:23`). "Without going through me" holds only downstream of the ticket.
- **The author measures nothing.** No merge rates, no revert rates, no cost per ticket of a real project; the only thing measured in
  the video is the cost of a toy ticket (0.35 $, 21:43).

## 1. Sources, method and limits

- **Video:** "I Built My Own Software Factory with Claude Code", Jan Marshal, uploaded on **2026-10-30**, 44:09, with
  declared sponsorship by TestSprite (YouTube marks it "Includes paid promotion"; segment 07:46-10:34).
- **Transcript:** `framework-discuss/archive/research/marshal-factory-transcript.txt`. `yt-dlp` gave HTTP 429 twice (vtt and
  json3); it came from youtubetotranscript.com with Firecrawl (YouTube automatic subtitles, blocks of ~20 s,
  mark = start of the block). Last segment 44:04 of 44:09, complete. Subtitle errors uncorrected: "Pystack"
  and "P stack" = pstack, "potato mode" = poteto-mode, "Model" = Modal, "cursor bug board" = Bugbot, "Jared" = Jan.
  **I did not watch the video**: the on-screen diagrams I know only from what he says and from `docs/images/factory-diagram.jpg`
  of the repo (not opened).
- **Repo:** `https://github.com/ski043/marshal-factory`, cloned in `/tmp/harness-src/marshal-factory`, **commit
  `999ad209598517a4c826073b5a0edc2a4097a4fa`** (2026-10-31, merge of PR 75). Only read; nothing run or imported.
  All the `path:line` citations are to that commit.
- **pstack:** the verbatim quotes of the playbook were checked with `git show` against the commit that the factory pins
  (`614d2f9791ddf73e0654c9be5a42c5a48d8f5ba0`, `michael-denyer/pstack-claude`, version 0.9.69; `lib/config.ts:31-37`)
  in the local copy `/tmp/pstack-src/repo`, which is the HEAD `36885ea` of the annex. It is not the same commit that the annex read.
- **What I did not read whole:** `docs/operations.md` (14,926 words) I read in the sections Parts (truncated by the
  tool), Sources, Reporting, Onboarding (partial), Merge decisions, Evidence, Screenshots, Needs you, Stopping,
  Testing. I did not read Slack, Modal sandboxes, panel access, rollout. Nor `docs/research/*` except `factory-concepts.md`.

## 2. Who the author is and how much he counts

- **Jan Marshal**, web development YouTuber (channel `@janmarshalcoding`, 57.1 K subscribers according to the transcription
  site; the video ~14 K views according to the search engine), GitHub `ski043` (account from 2020-12-19, 110 public repos,
  936 followers, company "MarshalCode", `janmarshal.com`).
- **Credible as a builder, not as a researcher of the harness.** In favor: the repo exists, it is large and tested
  (342 commits from 2026-10-23 to 10-31, 78 PRs, 51 regression suites with 11,057 lines against a disposable Neon
  branch, ~15,800 lines of `lib/`+`runner/`+`hooks/`+`mcp/`+`functions/`); 120 of the 342 commits carry
  `Co-Authored-By: Claude`, so he wrote it with agents. Against: no measurement at all, a demo on a toy recipes repo
  (16:50-27:07), a 9-day project that he himself calls "work in progress. There are still bugs"
  (43:56), sponsored video, and **the repo has no license** (`license: null` in the GitHub API, no `LICENSE`): the
  ideas are valid, the code cannot be copied.
- **I did not find a single piece of data on results in production.** The only external check is from his own agents in
  `docs/research/factory-concepts.md`, marked `[S]`/`[V]` (secondary/vendor).

## 3. The workflow tree

Legend: `[Actor]` who executes the step (deterministic code or model); `[Human]` where it intervenes or not;
`video mm:ss`; `path:line` in the pinned commit. `↻ N` = loop that returns to node N. The Linear states go in
bold (see 3.2).

### 3.1 Tree

```
0. INPUT (only three gates, all with a human who decides that it enters)
   0.1 Linear issue with label `factory` in an unstarted state (Todo)      lib/sources/linear.ts:84
       [Human] writes the ticket + label (the ticket "is a prompt": success criterion, what to do) video 05:19, 19:17
       optional labels: Harness / Runs on / Repository (groups)                 README.md:231; video 18:56
   0.2 Panel "New job" (creates the issue in Linear)                                README.md:5,231
   0.3 Slack `/factory` or "Send to factory" on a message                       README.md:5,231
   0.4 DO NOT exist: CI failures as input, monitoring, user reports, GitHub Issues
       (the video cites them as "next step", 34:25; in the code only the Linear source, operations.md:23)
   transport: Linear webhook (Issue and Comment) -> ingest function in Neon -> intent; a timer
       of 90 s reconciles lost webhooks                                      operations.md:10; README.md:303
   [Actor: code] runner (Bun daemon on macOS) claims the issue                operations.md:11
       cap: 4 jobs at a time (`maxInFlight`)                                lib/config.ts:63; README.md:256
       routes: ticket label > repo default > Settings        README.md:251
       isolation: local Mac = T3 Code thread in `git worktree` from origin/main, branch `factory/<KEY>`
                    cloud = own Modal sandbox per job (warm image per repo) operations.md:11; video 33:23-34:05
   [Linear] issue -> **In Progress** + comment "Picked up"                   lib/sources/linear.ts:241,289

1. TRIAGE   [Actor: model] the harness thread (by default Claude Code + Opus 5.5)  lib/harness.ts:5-6
   1.1 report_stage("triage")                                                   playbooks/factory.md:25
   1.2 Decides type by reading the text: symptom != expected behavior -> BUG (pstack bug-fix playbook);
       new behavior -> FEATURE (pstack feature playbook)             factory.md:26
       (there is no type "structural change", "refactor" or "CI": it falls into BUG or FEATURE according to the agent)
   1.3 Ambiguity test: write the acceptance criterion with only the text of the issue
       - cannot -> AMBIGUOUS BRANCH                                               factory.md:27
   ├─ AMBIGUOUS BRANCH / BLOCKED
   │    [Actor: model] report_stage("waiting") + one question with 2-3 concrete options; ends the turn;
   │                    forbidden AskUserQuestion, approving a plan or guess        factory.md:15-16
   │    [Linear] the question is posted as a comment; the state does NOT change (stays In Progress)  lib/sources/linear.ts:206-209
   │    [Human] answers in Linear, in the panel's Inbox or in Slack ("Answer")  README.md:241; operations.md:165
   │              video 22:26-23:31 (shown with the ticket "make the recipe book nicer")
   │    [Actor: code] sandbox hibernation after 5 min, wakes up on answer  README.md:277; lib/config.ts:46; video 39:45
   │    ↻ 1.1 with the answer as the specification; if still ambiguous, another question factory.md:30-37
   └─ CLEAR BRANCH -> 2

2. INVESTIGATE   [Actor: model + pstack subagents]                          report_stage("investigating") factory.md:62,68
   BUG:     reproduce on the real surface with the "driver" skill, bisect the cause, now with
            runtime evidence                                                    pstack bug-fix.md:7-8 (in the pin)
            if it cannot reach the target: "waiting" with the exact repro it needs (instead of asking)  factory.md:63
   FEATURE: `how` on the subsystem, `architect` to explore design          pstack feature.md:5-6

3. IMPLEMENT   [Actor: model + subagents]                                    report_stage("implementing") factory.md:64,69
   BUG:     test that reproduces the failure MANDATORY (in pstack it was optional); it is run, the failure is cited,
            commit of the test alone and then commit of the fix                     factory.md:65-66
            if no test can express the bug: "waiting" and why
   FEATURE: "throughput checkpoint" list, delegate the writing to a subagent with its worktree, small commits  pstack feature.md:7-12
   subagent models: the ones pstack sets per role (bug-fix = level "strongest", feature = "default"
            in its `models.json`); the factory does not override them (no override in the repo)  pstack models.json in the pin

4. VERIFY   [Actor: model executes, code records]                          report_stage("verifying") factory.md:67,70
   4.1 lint + typecheck + tests + build locally before pushing               factory.md:67
   4.2 UI: start the dev server, open the page in Playwright MCP's headless Chromium (it only reaches localhost),
       capture a screenshot of each changed page/state (up to 6, PNG/JPEG/WebP < 1 MB)  factory.md:20,58
   4.3 `factory-verify` on the final commit already pushed and with a clean tree: it runs the checks of
       `.factory/setup.json` (or the package.json scripts), records SHA, clean tree, exit code and the
       last 40 lines; exits 0 only if everything passed                              factory.md:19; operations.md:138
   ↻ 3 if something fails (implement-verify loop, video 18:14-18:34); after 3 rounds on the same failure -> FAILURE

5. PR   [Actor: model]                                                        report_stage("pr") factory.md:14
   5.1 title `FAC-n fix(scope): subject`, body with a link to the issue and section "Assumptions I made"  factory.md:58,71-72
   5.2 merge evaluation: interpretation, assumptions, recommendation (merge | handover), confidence + reason
       (the schema rejects merge without confidence and handover with it)             factory.md:49-58; operations.md:121
   5.3 immediate BABYSIT of the PR in the foreground (pstack's `drive` watcher, with no /loop or wake-ups)  factory.md:73-75
       - CI or Bugbot red -> the agent fixes and pushes -> ↻ 4.3 (max. 3 rounds) -> if not, FAILURE with the PR's URL
       - ready (READY) or only approval missing -> `factory-verify` again -> report_stage("pr")
   [Linear] **In Review** + link to the PR + the assumptions                        lib/sources/linear.ts:195-205
   [Actor: external model] Bugbot (Cursor) reviews the PR; its unresolved medium/high findings block
       (Require Bugbot review, on by default)                                   operations.md:125; video 06:23, 16:07
   The agent does NOT merge, does not activate auto-merge, does not push to main (prompt only)    factory.md:17

6. MERGE DECISION   [Actor: deterministic CODE, no model]                lib/merge-decision.ts:244-259
   autonomy per repo (chosen in the panel; OFF by default)                   operations.md:120
   ├─ OFF    -> handover without evaluating anything                                       lib/merge-decision.ts:242,245
   ├─ TRIAL  -> evaluates and only shows "Would merge (trial)" or the reasons; never merges
   └─ AUTO ("Merge when confident") -> HANDOVER if any of:
        - the agent is not confident or gave no evaluation                        :180-184
        - `review` label on the issue                                         :169
        - a check failed on the head, or conflict with base                       :170-171
        - Bugbot: unfinished, or unresolved medium/high findings           :172-176
        - changes UI files without screenshots (only if the agent had a browser) :187-193
        - the PR edits what its checks take as good: `.factory/setup.json`, `.github/workflows/**`, or the
          package.json scripts that the checks use                           lib/trusted-checks.ts:46-66; operations.md:140
        - no `factory-verify` evidence for EXACTLY the head's SHA, dirty tree, or commands different
          from those of the registered recipe                                         lib/merge-decision.ts:196-228; operations.md:139
          (if missing, the runner runs the checks itself in the sandbox before deciding  operations.md:141)
        - repo without checks: "No checks defined for this repo."                   :201-202
        - something is still running (checks, Bugbot, mergeability): "pending" up to 60 min, then handover  :250-257
      otherwise -> MERGE
   There are NO longer limits by size, protected paths, major dependency bump, no. of retries or
   budget: they were removed on 2026-10-29 (commit `ee22770`) and on 2026-10-27 (`8115a57`, `hooks/budget.ts:1-4`)
   and remain "at the agent's discretion"                                               operations.md:123

7. LANDING
   7.1 MERGE by the runner with the GitHub App: `PUT .../merge` with `sha` = the evaluated head (an intermediate push
       rejects it), squash if the repo allows it; a single merge path (`runner/merge-service.ts`), and ESLint
       forbids `mergePull` outside it                                        operations.md:118,127; eslint.config.mjs:57-63
       [Linear] **Done**; sandbox and worktree are cleaned up                         lib/sources/linear.ts:218; README.md:243
   7.2 HANDOVER -> panel Inbox (and optional Slack)
       [Human] reviews the PR on GitHub: Approve and merge (overrides the reasons of the agent and of Bugbot, not the facts:
                red/running check, conflict) | Request changes -> ↻ 3 (new evaluation) | Close (closes the PR,
                fails the job) | Dismiss                                      operations.md:161-170; video 26:22-27:07
       [Linear] stays in **In Review**; on merging -> Done
   7.3 A human can also request changes from GitHub with a review ("request changes") -> ↻ 3  operations.md:170 (GitHub reviews)
   7.4 CONFLICT with main after someone else's push: the runner notifies the thread -> `git merge origin/main` (never rebase nor
       force-push) -> verify -> ↻ 5; if both changes contradict each other: `merge --abort` and "waiting"  factory.md:39-47; operations.md:18
   7.5 DEPLOYMENT: it does not exist in the factory. It ends at the merge; what the repo deploys with CI/CD is left out.

8. POST-MERGE  [Actor: code]
   8.1 watches main's checks for 60 min (`postMergeWatchMinutes`)       lib/config.ts:77; operations.md:130
       - green or no verdict -> end
       - RED -> automatic revert: branch `factory/revert-<n>`, `git revert`, PR "Revert ..." and it is merged instantly
         [Linear] comment "Reverted: main went red"; the issue STAYS in Done (reopening it is manual)
         [Human] only if the revert fails (conflict, push rejected): inbox with "File a follow-up", which creates a
                  new issue in Linear "Fix main: revert of <KEY> failed"; the revert is not retried  operations.md:130,164

9. FAILURE AND RECOVERY
   9.1 the agent gives the work up as lost (3 rounds, broken toolchain, dead end): report_stage("failed")  factory.md:21
   9.2 WATCHDOG [Actor: code]: no events for 30 min (or thread stopped 2 min) -> ONE nudge to the thread; if 30 min later
       it is still in the same stage -> FAILURE; thread gone -> immediate FAILURE   lib/watchdog.ts:31-53; lib/config.ts:65-67
       (only for Claude Code: other harnesses are not nudged for silence)       operations.md:19
   9.3 [Linear] **Todo**, `factory` is removed, `factory-failed` is added, comment with the reason and "add the label
       again to retry"                                                          lib/sources/linear.ts:212-217
   9.4 [Human] retry: Retry button of the panel or putting the label back -> new branch `factory/<KEY>-a2`
       with the previous failure and an optional note in the launch message; ↻ 1  README.md:247; operations.md:13,167
       the failed worktree is kept for 3 days                                 README.md:247

10. STOP
   [Human] removes the label `factory`, cancels or deletes the issue; or "Close" in the Inbox
   [Actor: code] polite message to the thread -> at 60 s `t3_thread_interrupt` -> confirmed after 30 s without activity;
       sandbox: it is destroyed and checked that it no longer responds. Not confirmed -> inbox "check the thread in T3"
       [Linear] **Todo** (reopened) without the work in progress                   README.md:245; operations.md:172-182; lib/sources/linear.ts:361

11. ASIDE: ONBOARDING OF A NEW REPO
   [Actor: model, own playbook of 804 words] an agent reads the repo in a sandbox, writes
   `.factory/setup.json` (system, runtimes, setup, checks, env names only, warmKey), runs everything until
   it passes and opens the PR "Add the factory setup recipe" (touches nothing else, does not invent secrets)
                                                                                playbooks/onboarding.md:11-14,40,51-55
   [Human] merges that recipe (it is the one later considered trusted); pastes the necessary secrets
            (they go to a Modal secret, never to the database); builds the warm image  operations.md:60-62; video 14:44-16:50
   setting "Require Bugbot" and autonomy per repo: in the video he chooses "merge when confident" from the first day (15:46),
   although the documentation recommends trying Trial first (operations.md:120)
```

### 3.2 How an issue moves through Linear

States that the factory takes for granted in the team: Todo, In Progress, In Review, Done (`README.md:63`). The factory
moves states **by name** and the labels `factory`, `factory-failed`, `review` and the groups Harness / Runs on /
Repository are its own or the owner's. It is **a single partial source of truth**: the fine-grained state (triage, investigating,
verifying…) lives in the Neon database and in the panel, not in Linear (`lib/sources/linear.ts:186`: "Stages without an entry
stay in the panel").

| Moment | Linear state | Labels and comment | Citation |
|---|---|---|---|
| Human creates the issue | Todo | puts `factory` (and perhaps Harness / Runs on / Repository) | `lib/sources/linear.ts:84` |
| The runner claims it | **In Progress** | comment "Picked up"; on a retry removes `factory-failed` | `:241,289` |
| Question (`waiting`) | no change (In Progress) | comment with the question; answering = commenting on the issue | `:206-209`, `:63-65` |
| PR ready (`pr`) | **In Review** | comment with the PR's URL and "Assumptions I made" | `:195-205` |
| Merged (auto or by the human) | **Done** | decision comment | `:218` |
| Handover | stays in In Review | comment with the reasons (on the PR as well) | `operations.md:129` |
| Revert after red main | stays in Done | comment "Reverted: main went red" | `operations.md:130` |
| Failure (`failed`) | **Todo** | removes `factory`, puts `factory-failed`, comment with the reason | `:212-217` |
| Stop (removing the label or canceling) | **Todo** on reopening | the thread stops | `:72-83,361` |
| Retry | Todo + `factory` -> In Progress | new branch `-a2` | `operations.md:166` |

Two details of Linear that matter to the owner: (1) **any new comment on the issue is a possible answer**
(`lib/sources/linear.ts:63-65`); the runner tells its own apart by the ids it stores in `source_state.factoryCommentIds`
before publishing (`:223-232`), and (2) an issue is only claimed if it is in a state of type **unstarted** and carries `factory`
(`:84`); the factory uses **a personal Linear API key** and the team key `FAC` by default (`README.md:24,65`),
not an MCP server.

### 3.3 Paths by type of work

- **Bug.** It enters as a ticket; triage classifies it as BUG; reproduce, red test and separate commit, fix, verification at
  the head, PR; automatic merge if everything complies and the agent is confident (nodes 1-8).
- **Feature.** Same lane with the feature playbook; there is no gate of its own. For it to go through the human it takes that he
  not put `factory`, that he put `review`, or that the repo be in Off/Trial. Example from the video: the three tasks of the demo
  were features ("mark recipes as favorites", "total cooking time", "make the recipe book nicer") (16:50-17:10).
- **Structural change / refactor / performance.** No lane: they fall into BUG or FEATURE depending on how the agent reads them. The size and
  protected-path limits that would have stopped them were removed on 2026-10-29. A migration, auth or
  schema change merges just the same if the agent says it is confident and the checks pass.
- **CI failure.** It only exists **on the factory's own PR** (node 5.3: the agent fixes it, maximum 3 rounds) and
  **on main after merging** (node 8.1: revert). A red CI that already existed is not an input.
- **Bugbot finding.** Same as CI: the agent fixes it in the babysit; unresolved = handover (6).
- **Conflict, ambiguity, failure, stop, retry:** nodes 7.4, 1.3, 9, 10, 9.4.

## 4. How it uses pstack

- **How it installs it:** the plugin `pstack@pstack-claude` of `michael-denyer/pstack-claude` (the Claude Code port of
  Poteto's pstack), pinned to the commit `614d2f9…` in the sandbox image and enabled for Claude Code and Codex
  (`lib/sandbox-image-build.ts:75-78`; `lib/config.ts:31-37`).
- **How it extends it: patches over the playbooks, not copies.** `playbooks/factory.md` begins with
  `extends: bug-fix, feature, opening-a-pr, babysit` (`:2`) and its final section lists 13 rules "Before / Replace / After"
  against literal phrases of pstack's playbooks (`:60-74`). **I checked the anchor phrases against the pin:** they exist
  verbatim "Reproduce it yourself on the matching surface via the driver skill", "Ask the user only with a stated,
  specific reason…", "Skip it when the test would be expensive, integration-heavy, or unclear.", "Stage the commits so the
  failing repro lands before the fix in git history.", "Delegate code-writing to a subagent using your configured feature
  model", "Verify on the same surface." / "Verify on the matching surface.", "Use Conventional Commits in the form
  `type(scope): subject`.", "Drop a section when it has nothing to say.", "Opening a PR does not start a babysit.",
  "Babysitting never authorizes merging." (`babysit.md:23` of the pin) and "Run `drive` and `background` under `/loop` in dynamic mode." (`babysit.md:12` of the pin).
- **What it changes of pstack:** failing test first **mandatory** (pstack lets it be skipped); a commit only for the
  test; immediate babysit in the foreground (pstack defers it until asked and runs it under `/loop`); never asking (pstack
  allows asking with a reason); reporting stages with an MCP tool of its own; titles with the issue key.
- **pstack principle that holds up the whole design:** `principle-never-block-on-the-human` ("Every permission pause stalls
  the pipeline and makes the human the bottleneck"; "Irreversible actions … still require confirmation"; "Product
  direction comes from the human. Execution should not block."). The factory takes the first half and **replaces the
  second with the agent's confidence + deterministic gates**: there is no consent window for irreversible actions,
  because merging to main is not treated as irreversible.
- **He says in the video** that he builds a project verification skill with pstack (07:04) and that "actually also builds on
  top of P stack. I added a few more playbooks and skills" (32:01): in the repo there are only two playbooks (`factory.md`,
  `onboarding.md`) and no skill of its own; the verification code is `hooks/verify.ts` (143 lines).

## 5. Tools and where each thing lives

| Piece | What it is | Citation |
|---|---|---|
| Tracker | **Linear** (team `FAC`, label `factory`, personal API key, webhook of Issue and Comment); also panel and Slack | `README.md:5,24,65`; `docs/operations.md:10,23` |
| Agent orchestration | **T3 Code** (`t3 thread start`), controlled by CLI; the factory never talks to Claude Code or Codex directly (video 29:14-29:55) | `docs/operations.md:182` |
| Trigger | webhooks + intents in Postgres + a 90 s timer; there is no cron or GitHub Actions (the repo has no `.github/`) | `lib/config.ts:86`; `git ls-files` |
| Agents and models | One thread per job, harness and model per label/repo/setting: Claude Code + `claude-opus-5-5` by default, Codex or others; pstack subagents with their models per role; **the merge decision and the runner use no model** | `lib/harness.ts:5-6`; `README.md:257` |
| External reviewer | Bugbot (Cursor) on the PR | `docs/operations.md:125` |
| Isolation | local: T3 worktree from origin/main, branch `factory/<KEY>`; cloud: one **Modal** sandbox per job (cap 4 h, hibernation after 5 min of waiting, 30-day snapshot); runtime `full-access` | `docs/operations.md:11`; `lib/config.ts:44,46,48`; `runner/sandbox.ts:119` |
| State | **Neon Postgres** (tables events, runs, agents, jobs, job_evidence, job_screenshots, intents, machines, settings, repo_settings, audit_log…), panel on **Vercel** with Neon Realtime; outbox on disk (`outbox/`) to survive outages; **no documents in the project's repo** except what `install-target` writes: `.claude/settings.json` (report hooks), `.mcp.json`, `.agents/playbooks/factory.md`, `.factory/setup.json` | `db/schema.ts`; `README.md:193`; `docs/operations.md:37` |
| Machine requirements | **macOS** (LaunchAgent, hardware UUID), Bun, `gh`, T3 Code, Neon and Vercel CLIs; accounts of Linear, GitHub, Neon, Vercel, optional Modal and Slack | `README.md:20,32` |

## 6. Sizes and what the code imposes against what it leaves to the model

**Words** (`wc -w`): `playbooks/factory.md` 1,796; `playbooks/onboarding.md` 804; `README.md` 4,080;
`docs/operations.md` 14,926; `docs/research/*` 19,732 in six files; `docs/hooks-observed.md` 1,106. The pstack playbooks
that the factory extends, in the pin: bug-fix 364, feature 431, opening-a-pr 1,092, babysit 1,372, and the `SKILL.md` of
poteto-mode 3,716. **What a thread loads before starting** ≈ 1,796 + 364 + 1,092 + 1,372 + 3,716 = **8,340 words for
a bug** (8,407 for a feature), not counting the launch message (`lib/playbook.ts:46`, not measured) nor the pstack
skills that it invokes during the work.

**Imposed by code** (verifiable, fails in an observable way):

- A single merge path, with the head pinned by SHA, and a lint that forbids calling it from anywhere else (`eslint.config.mjs:57-63`).
- The entire merge decision (`lib/merge-decision.ts`, 289 lines), including the evidence by exact SHA, the
  trusted recipe and the files that count as "edits what its checks take as good" (`lib/trusted-checks.ts`).
- Automatic revert after red main; watchdog with one nudge and failure; confirmed stop; retries with a new branch.
- Validation of the `report_stage` schema: it rejects merge without confidence, handover with confidence, unreadable screenshots
  (`mcp/factory-report.ts:63-73`).
- Redaction of secrets in the output tails of the checks (`docs/operations.md:137`) and a guard that keeps the
  tests from touching production (`docs/operations.md:288`).
- **The hooks only report**, asynchronous and never blocking (`.claude/settings.json`; `hooks/report.ts`, 257 lines); the
  budget hook that existed is now a no-op (`hooks/budget.ts:1-4`).

**Only in the prompt** (the model can skip it): not asking in the thread; not merging, nor activating auto-merge, nor pushing to
main (`factory.md:15,17`; locally the thread uses the owner's own `gh` credentials, `docs/operations.md:9`); the
bug/feature classification; the ambiguity test; the red test first; cleaning up only the processes it started; listing
assumptions; **the confidence itself**; `runtime full-access` (`runner/sandbox.ts:119`).

## 7. The author's recommendations (verbatim) and what is measured

Literal quotes from the automatic subtitles (the mark is the start of the ~20 s block).

- 01:26: "most people usually get this wrong. They think that the software factory is something that they built once, it
  runs forever, and you never touch it again. And this is just not true. […] It's not a hands-off machine that works
  autonomously. You still need human supervision. You need a human layer that stays in control."
- 03:54-04:15: "you don't want you micromanage. […] But at the same time, you don't want to do nothing. You don't want to let
  your factory run in the blind. The goal is to kind of be in between."
- 06:23: "I have like a confidence criteria. If the agent is very confident and if CI is green and if I don't have any cursor
  bug board comments, then I let the factory merge everything by itself. But, if the agent is not confident or if it's
  unsure, then it turns over to me".
- 06:44: "the only reason why my factory is able to merge PRs automatically without needing any input from me […] is because I
  set a very big focus on making it as easy as possible for my agents to review their work and with that also tested very
  thoroughly."
- 15:46: "I always have it set to merge when confident, and it's safe, it works well."
- 24:36: "Most of the factories I saw on the web that other people created were kind of wipe coding slot machines if I'm honest.
  […] Your agent has to or your factory has to follow a specific recipe."
- 17:10: "in this factory I'm using linear, but it's not a requirement. You just need some sort of source."
- 14:03: "this allows us to essentially scale infinitely."

**Really measured:** a ticket of the demo cost "35 cents" and verified "four out of four checks" (21:43); the panel shows
"tokens today 10 million, spent today $10" (33:02), without saying for which job. Nothing else: no automatic merge rate, no
reverts, no cycle time, no comparison with working by hand.

**Hot air or claims without evidence:**

- "$3,000 worth of tokens" for creating the factory (27:27), in nine days of repo; not verifiable.
- "it's safe, it works well" (15:46) without a single datum; in his own demo, **the agent declared itself confident having failed
  the visual verification** (25:18-26:01: "it says confident, but there was an issue"). He does not say which gate prevented the merge.
  The code only requires screenshots if the agent had a browser (`lib/merge-decision.ts:187`; `operations.md:152`): in a
  job without a browser that gate is switched off by design.
- "scale infinitely" (14:03) against 4 parallel jobs by default (`README.md:256,275`).
- "Opus 5.5, the best model ever created" (13:22): opinion.
- "around a 50% reduction in token consumption […] $20 or more in savings per day" (08:50): it is from TestSprite, part of the
  sponsored segment.
- "It never skips anything because the playbook has a specific order" (31:40): the order of a playbook is prompt, and the
  stages are reported by the agent itself.

## 8. What it brings to the owner, what overlaps and what clashes

### 8.1 What it brings (ordered by value)

1. **Autonomy per repo with Trial mode.** Off (default) -> Trial (evaluates and records "would have merged" or the reasons,
   without acting) -> Auto; they recommend spending some time in Trial and reading the decisions before activating Auto
   (`operations.md:120`). It is a measurable control before trusting, and it fits "there is no trust without having seen it fail".
2. **Evidence tied to the exact SHA of the head.** A `factory-verify` that records the SHA, the clean tree and the exit
   codes; the decision only accepts evidence of the current head, with the commands of the registered recipe, and sends to a human
   any PR that edits the recipe, the CI workflows or the scripts that the checks run
   (`lib/trusted-checks.ts`, `operations.md:139-140`). It directly attacks the owner's weak points "says done without being so" and
   "weak tests / test edited to pass" (2.3, rows 5 and 7).
3. **The label `review` and entry by label as a human gate.** the owner decides what enters (`factory`) and what is never
   merged by itself (`review`), with a reason that no confidence of the agent overrides (`lib/merge-decision.ts:169`). It is the
   cheapest way of "features always through me" without a classifier.
4. **Ambiguity -> concrete question, asynchronous, and resume with the answer as the specification** (`factory.md:16,30-37`),
   with hibernation while it waits. Its resume protocol ("build that option and nothing the reporter did not ask
   for") is copyable as it is. The owner is not a bottleneck in clear work and only sees what his decision needs.
5. **Watch main after merging and revert by itself only if it goes red; merge with a pinned SHA** (`operations.md:127,130`).
6. **The "patches" method over pstack's playbooks** (`factory.md:60-74`): it keeps the original text by quoting the
   anchor phrase and changes only what is necessary, in line with "what we steal, verbatim" (discuss, principios).
7. **Mandatory red test with a separate commit** (`factory.md:65-66`): it already matches what the owner decided.

### 8.2 What overlaps

Linear as a channel (decision already taken, project `forge` of the team `danitrrga-code`), worktrees per job, pstack's
playbooks, "never block the human on what is reversible", the test seen to fail before the fix, tool evidence
instead of the agent's claim, an event log per stage (equivalent to what the owner wants to read
from the transcripts), and the retry limit before giving up.

### 8.3 What clashes with the owner's rules

- **Features and structural changes always through the owner:** the factory does not distinguish them (see 0). The agent's confidence is
  the only content gate, and on 2026-10-29 the author removed the gates by size, protected paths and major
  dependency bumps (`ee22770`). It is the opposite direction to "a mechanical check before text" (discuss
  2.7). Hamel Husain (in 2.7) puts the precision of automatic reviewers at 77-83 %.
- **Irreversible actions with his yes:** auto-merge to main is a persistent action and, if the repo deploys from main
  (weak point no. 9 of his table, "589 commits to production"), it is a deployment. The factory has no consent window
  nor concept of deployment; the later protection is the revert after red main, which only detects what the
  checks cover. Moreover `full-access` and "full-autonomy grant" (`factory.md:15`) rely on the prompt so as not to
  push to main.
- **A single writer per file and documents inside the repo:** the state lives in Postgres (Neon) with Realtime and an
  outbox on disk, not in files of the repo nor regenerable; there is only one "owner" per function (the runner is the only piece that
  touches T3, git and GitHub, `README.md:15`) and that does fit. What does **not** fit: the owner wants plain text in the repo
  (`.md` for what he reads) and deducible state that is regenerable.
- **Small prompts and lean hooks:** ~8,340 words at the start against his criterion that workflow prompts be small (discuss, principios); the factory's hooks only
  report (this does match "hooks lean").
- **Linux, not macOS:** the runner is a macOS LaunchAgent with a hardware UUID (`README.md:32`). It does not run on the owner's
  machine without rewriting it.
- **Infrastructure weight:** Neon + Vercel + Modal + Linear + GitHub App + Slack + T3 Code, ~15,800 lines of code. It is a
  product, not a workflow.
- **A single model for the thread:** Opus 5.5 by default for everything, with the cost that the owner already measures (83 % of spend on
  subagents, 2.1).
- **Review:** whoever reviews is the same agent that writes, plus Bugbot and CI; there is no independent reviewer nor ponytail nor
  pre-mortem nor security review (3 reviews of the discuss).
- **License:** no `LICENSE`: only ideas, no copyable code.

### 8.4 What it does not solve for the owner's case

Bugs that nobody has written: user reports, CI failures on main that already existed, monitoring errors. For
"bugs without going through me" to be real, a ticket producer that is not the factory would be needed. His own weekly cycle
already turns approved proposals into Linear issues (discuss 2.5): it would be the first candidate, although they are changes to the
harness, that is, structural and through the owner.

## 9. Risks, summarized

1. It merges features and structural changes on the agent's word alone.
2. Auto-merge to main without a consent window or modeled deployment.
3. Key rules only in the prompt (do not push to main, do not ask) with `full-access`.
4. Evidence of success almost null: toy demo, sponsorship, nine-day project, no license.
5. Cost and weight: a good part of the load is infrastructure foreign to the owner (macOS, Neon, Vercel, Modal).
