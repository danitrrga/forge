# ZazenCodes "software factory": the workflow tree of a factory of one skill, eight agents and three scripts

Report of 2026-11-01 for `discuss.md` (2.5, "Software factory").

## 0. The essentials before the detail

- **There is no Linear in this source.** `grep -ril linear` over the two folders of the repo gives 0 files and the transcript gives 0
  occurrences. The queue is `factory/backlog.md` in v1 and the GitHub issues with the label `factory` in v2. In section 2.4
  I give the states that do exist and, separately and marked as my proposal, how they would map to Linear.
- **The video shows v1; what is interesting for the owner is in v2.** v1 (commit 2026-10-02, five days before the video) has
  not a single script: the whole state machine is prose of a `SKILL.md` that the model executes. v2 (commits 2026-10-21 and 2026-10-31,
  after the video), linked from the README of v1 (`V1/README.md:3-5`), moves the state to scripts that reject illegal transitions. The video of v2
  exists (`youtube.com/watch?v=AsvzMlLyQ38`, "I Built the Simplest Software Factory (You Can Copy It)", seen only as a title in a
  search engine) and **I have neither watched nor transcribed it**: everything about v2 comes from the code and from `DESIGN.md`.
- **There is no bug path.** A bug is just one more issue. Neither the agents nor the scripts nor `DESIGN.md` mention reproducing, red test, revert or
  rollback (`grep -i 'reproduc|regression|failing test|bug|revert|rollback'` over `.claude/`, `factory/bin/`, `DESIGN.md`, `README.md`: no results). Nor
  does it distinguish feature from bug or from structural change, and it receives no CI or monitoring failures: the human (or a collaborator with label permission) writes each issue.
  The owner's "bugs without going through me, features with me" has to be added; the factory does not bring it.
- **Measurement: none of value.** The only thing quantified is the costs of two toy jobs (0.13 $ and 0.03 $, all the agents in
  Haiku, repo of a calculator; `V2/examples/jobs/*/job.json`).
- **In the video, 0 of 4 jobs were merged by themselves without human help** (detail in 5.2). The author himself comments on it (~21:07).

## 1. Sources, method and limits

- **Video:** "Build Your Own AI Software Factory with Claude Code", channel ZazenCodes, uploaded on **2026-10-07**, 28:02 (1682 s), sponsored by
  Anthropic (~00:00, "Thank you to Anthropic for sponsoring today's video"). 308,124 views and 23.1 K subscribers according to today's `yt-dlp --dump-json`.
- **Transcript:** `framework-discuss/archive/research/zazencodes-factory-transcript.txt` (72 blocks of ~20 s, mark = start of the block, so I cite `~mm:ss`).
  `yt-dlp` gave HTTP 429 (vtt and json3, and two more times after waiting 30 s); it came from youtubetotranscript.com with Firecrawl, from the `data-start`
  of the HTML. YouTube automatic subtitles, errors uncorrected. Last block 27:22 of 28:02. **I did not watch the video**: the mind map and the dashboard I know only from what he says and from `factory/dashboard.html` (only `grep`, 600 lines).
- **Repo:** `https://github.com/zazencodes/zazencodes-season-3`, cloned in `/tmp/harness-src/zazencodes-season-3`, **commit
  `11a3b07c96b500345441babea9dd43ec6ccdac3b`** (2026-10-31). I read `src/software-factory-claude-code` whole (except `dashboard.html`, the example jobs only
  those of interest) and, because it is referenced, `src/software-factory-claude-code-v2` (skill, 8 agents, `bin/job`, `bin/gate`, `bin/route`, `config.json`, `checks.sh`,
  `README`, `DESIGN`, `INSTALL`, `BUILD_PROMPT`, example jobs). Shallow clone at the start, `git fetch --unshallow` afterwards to date commits.
- **Nothing was run, installed or imported.** That a script "rejects" something is a reading of the code, not proof that it does.
- Citations: `V1` = `src/software-factory-claude-code`, `V2` = `src/software-factory-claude-code-v2`, at that SHA. `path:line`.

## 2. The workflow tree

Legend: `[model]` who executes; `[script]` deterministic code; `[HUMAN]` where it intervenes; `↻ n` loop to node n.

### 2.1 V1, what the video shows (the model does everything)

```
INPUT: the human writes a command in a Claude Code session                          V1/README:54-61, video ~08:00
├─ /factory <feature>   [session = orchestrator; Opus 5.5 high in the demo ~04:13; Sonnet 5.5 low also ~18:04]
│   1. Create job: atomic mkdir of the number, slug, job.json stage=spec                       V1 SKILL:103-110
│   2. git worktree add -b factory/<id> main + setup of AGENTS.md                           SKILL:111-117
│        └ if the setup fails: stop and warn [HUMAN informed]
│   3. spec-writer [opus] -> spec.md                                                        SKILL:118-120, spec-writer.md:5
│   4. builder [opus], named builder-<id>, port 5100+10n -> commits + build.md         SKILL:121-123, 97-99, builder.md:5
│   5. Build check: 1st line of build.md                                                    SKILL:125-130
│        ├─ STATUS: BLOCKED -> NEEDS HUMAN
│        └─ STATUS: READY  -> 6
│   6. Review round N: 4 reviewers IN PARALLEL in a single message                       SKILL:132-144
│        security [opus] · ux [sonnet] · ui [sonnet] · code [sonnet]   (ux/ui/security use agent-browser)
│        WAIT FOR ALL: the round ends when the 4 files exist; the orchestrator copies each verdict to job.json
│        └ reviewer with no file or invalid 1st line: stop and warn [HUMAN]
│        decision (SKILL:145-154):
│        ├─ all PASS -> 7
│        ├─ any CHANGES and resumes remain -> builder resumed with SendMessage -> ↻ 5   (MAX_RESUMES = 2: max. 3 rounds, SKILL:33-34)
│        └─ any CHANGES and none remain -> the orchestrator writes decision.md "ESCALATE" itself -> NEEDS HUMAN
│   7. approver [opus] -> decision.md (1st line APPROVE | ESCALATE)                         SKILL:156-162, approver.md:29-47
│        ├─ APPROVE  -> 8   (no human: "APPROVE means ... merges ... with no human looking", approver.md:10-11)
│        └─ ESCALATE -> NEEDS HUMAN. It escalates if it touches money/access/identity, deploy/CI, migrations/email/prod/dependencies, or a product assumption (approver.md:39-47)
│   8. Merge [orchestrator, bash] in the main checkout                                   SKILL:164-183
│        precondition: clean git status (except backlog.md) and branch main
│        ├─ not met -> NEEDS HUMAN ("approved but main busy")
│        ├─ git merge --no-ff + worktree remove + branch -d -> stage=merged. "Never push."
│        └─ the merge fails -> git merge --abort -> NEEDS HUMAN
│   NEEDS HUMAN: the branch and the worktree stay; the orchestrator cites decision.md          SKILL:185-189
│        [HUMAN] chooses one:
│        ├─ /factory approve <id> -> Merge (8) directly, without re-verifying                SKILL:201-203
│        └─ /factory rework <id> <nota> -> rework-k.md verbatim, NEW builder, new MAX_RESUMES -> ↻ 5   SKILL:205-215
├─ /factory next        reads backlog.md, claims the first "- [ ]" with an exact Edit (race between sessions) -> /factory <item>   SKILL:191-199
└─ Parallel: one session per feature, each with its own worktree and its own branch; the state lives in the main checkout   SKILL:40-54; video ~16:16-20:44
```

Reading notes:
- `SKILL.md:8-11` says that the orchestrator "never writes ... decisions" and `SKILL.md:151-154` orders it to write `decision.md`. A minor internal contradiction.
- The video mentions a precondition "clean working tree" (~10:39) that the published `SKILL.md` no longer has as step 0; today's skill only requires it in Merge.

### 2.2 V2, issue to PR (the state is moved by a script)

```
INPUT: open GitHub issue with the label `factory` (it can only be labeled with triage/write permission)   V2/SKILL:205-206, DESIGN:19
├─ /factory <feature> -> gh issue create --label factory (the agent creates the issue) -> /factory issue <n>      SKILL:184-192
├─ /factory issue <n> -> job create <n> (rejects an issue without the label or closed) or resumes the existing job      SKILL:178-182, job:491-499
└─ /factory run [HUMAN starts it; nothing runs by itself or on a schedule, DESIGN:47-52]                          SKILL:154-167
    [script] job queue: per issue -> new | resume | wait | skip                                              job:518-551
    starts resume first, then new by issue no., up to `concurrency` = 3 (config.json:2)
    each job that finishes frees a slot for the next; at the end: job summary + list of what waits for humans

    for each job (a single orchestrator for all, DESIGN:53-59):
    I. INTAKE [fable; tools Read,Grep,Glob,Write: NO shell]                                                intake.md:1-6, SKILL:99-106
       issue.md = the issue quoted as DATA, never in the prompt                                              job:178-203, SKILL:207-208
       ├─ ACCEPT (maybe RESCOPED; RISK low|medium|high; SURFACES ui,security|none)                          intake.md:28-48
       │    [script] route: risk+surfaces -> {builder, reviewers} according to config.json                         route:35-45, config.json:11-19
       │    [script] advance spec: comments on the issue, git fetch, git worktree add -b factory/<id> origin/main  job:359-375
       ├─ NEEDS-INFO -> comments questions + label factory:needs-info; job parked                       job:368-369
       │    [HUMAN = issue author] answers; the next `queue` detects it by MARKER -> resume        job:206-215, 534-537
       │    advance intake: intake.md -> intake-k.md, redoes issue.md, removes label -> ↻ I                 job:377-382
       └─ REJECT -> comments why, removes `factory`, stage=rejected (terminal; retry = delete the job)  job:370-371, 541-542
    II. SPEC [opus] -> spec.md ("Don't stop to ask"; intake's Scope is binding)                       spec-writer.md:5, 24-26, 64-66
        advance build requires spec.md and opens round 1                                                        job:384-386
    III. BUILD [sonnet; opus if risk=high; the model comes from job.json]                                       config.json:11-14, SKILL:70-73
        the builder runs checks.sh, commit, push of its branch, and in round 1 opens a draft PR "Closes #n"   builder.md:58-89
        a builder stop hook re-runs checks.sh once as a warning (the gate decides)                  builder.md:6-11, gate:85-100
        ├─ STATUS: BLOCKED -> advance needs-human (decision.md ESCALATE written by the script)               job:404-407
        └─ STATUS: READY -> advance gate requires: clean tree, commits on top of origin/base, push equal to origin, ONE open PR   job:388-402
              └ if advance rejects: the builder is resumed once with the rejection; if it rejects again, stop and warn [HUMAN]   SKILL:116-118
    IV. GATE [script, no model]: checks.sh OF THE MAIN CHECKOUT inside the worktree + `protected_paths`   gate:41-82
        -> round-N/checks.md ("GATE: PASS|FAIL", COMMIT: sha)
        ├─ PASS -> advance review (requires the sha of the current HEAD)                                             job:409-417
        └─ FAIL -> builder resumed with the log -> ↻ III; in round `round_limit` (3) -> needs-human       job:418-427, SKILL:121-128
           (no reviewer is launched on a build that fails)
    V. REVIEW [routed, parallel, WAIT FOR ALL]: code [haiku|sonnet] always; +ux [sonnet] +ui [haiku] if `ui`; +security [opus] if `security`   config.json:11-19, SKILL:130-135
        the reviewers do not re-run the suite (the gate did); they look at diff, scope, weakened tests          reviewer-code.md:22-27, 51-52
        ├─ all PASS -> advance approve
        └─ any CHANGES -> advance build -> ↻ III (or needs-human in the last round)                         job:429-443
    VI. APPROVE [opus] -> decision.md                                                                        approver.md:13-17, 37-55
        ├─ APPROVE -> [script] job merge, WITHOUT A HUMAN:                                                         job:554-589
        │     merge origin/base into the branch (conflict -> abort -> needs-human) -> gate --merge (FAIL -> needs-human)
        │     -> push -> PR to "ready" -> `gh pr merge --merge` -> deletes remote branch -> stage=merged -> removes worktree
        │     └ if `gh pr merge` fails (e.g. branch protection): needs-human with the error                   job:579-585
        └─ ESCALATE -> advance needs-human: PR to "ready", decision as a comment on the PR, label factory:needs-human   job:464-472
    VII. NEEDS-HUMAN [HUMAN]:
        ├─ merges the PR on GitHub = approves; the next `queue` marks it merged                           job:521-524, 453-455
        ├─ comments on the PR and /factory rework <n>: job rework picks up ONLY the operator's comments after decision.md
        │     -> rework-k.md -> new round with a new round budget (round_limit = round + 3) -> ↻ III   job:592-623, 453-462
        └─ does nothing: the job stays in `wait`
    CRASH of the session or compaction: a new /factory run resumes each job by its stage                     SKILL:169-176, DESIGN:104-107
```

### 2.3 Paths by type of work

| Work | Path in the factory |
|---|---|
| **Feature** | It is the use case by design (video ~08:00-14:13; backlog `V1/factory/backlog.md`). There is no gate of its own: the approver decides it by content (money, access, deploy, dependencies, product assumption). A low-risk feature without UI merges by itself (`V2/examples/jobs/001-add-a-subtract-function`). |
| **Bug** | The same lane. No reproducing first, no red test, no revert (0 mentions). The only nearby things: `reviewer-code.md:51-52` ("no existing test was weakened") and the protected-paths gate. |
| **Structural change / refactor** | No lane. Intake downgrades it to "a small PR" (`intake.md:12-14, 30-33`) and its risk (`high` = data, money, auth, migrations, concurrency, hard to undo, `intake.md:43-45`) only raises the builder's model to Opus (`config.json:14`); it does not force a human. Only the approver stops it, if it touches the escalation list. |
| **CI failure** | Nonexistent. The "CI" is `checks.sh` locally (`gate`); the factory does not read GitHub's checks unless `gh pr merge` fails because of them (inferred from `job:579-585`). A previously broken CI is not an input. |
| **Vague request** | Intake: ACCEPT with the obvious reading, or NEEDS-INFO with the minimum questions, in the issue and before the spec (`intake.md:30-36`). |
| **Huge request** | Intake accepts a first slice and leaves out the rest (`RESCOPED: yes`); example 003: "scientific calculator" -> 3 functions (`V2/examples/jobs/003-*/intake.md`). |
| **Malicious request** | REJECT (example 005: a crypto miner in the browser, `V2/examples/jobs/005-*/intake.md`, 17 s, 0 $). |
| **Impossible builder** | BLOCKED -> needs-human with the section `## Blocked` (`builder.md:117-120`, `job:404-407`). |
| **Main moved or conflict** | `job merge` syncs with the base and passes the gate again; conflict = needs-human (`job:570-578`). In V1, local merge only if main is clean (`V1 SKILL:164-172`). |

A failure in example 003 shows a design gap: intake asked for the tests in `tests/test_calc.py`, which is in `protected_paths`; the gate gave FAIL in round 1
(`round-1/checks.md`: "Protected paths - M tests/test_calc.py", although `checks.sh` exited with 0), round 2 asked a human (`round-2/review-code.md`) and the job ran out in
round 3: three rounds spent on a contradiction that intake could not see (`intake.md` does not mention `protected_paths`; only the spec-writer knows it, `spec-writer.md:76-78`).

### 2.4 States and how an issue moves

**There is no Linear.** Real states of V2 (`job:40-52`, `DESIGN.md:41-43`): `intake, needs-info, spec, build, gate, review, approve, merging, needs-human, merged, rejected`. `merged` and `rejected` are terminal; `needs-info` and `needs-human` are waiting states (`job:51-52`).
Legal transitions: `TRANSITIONS` (`job:40-50`). What they touch outside `job.json`:

| Moment | Job state | GitHub | Citation |
|---|---|---|---|
| Human labels the issue | (no job) `new` in `queue` | label `factory` | `job:526-533` |
| `job create` | intake | local `issue.md` | `job:504-515` |
| ACCEPT | spec | comment "### Factory intake: ACCEPT (risk ..., surfaces ...)" | `job:362-367` |
| NEEDS-INFO | needs-info | comment + label `factory:needs-info` | `job:368-369` |
| Author replies | intake again | removes `factory:needs-info` | `job:377-382` |
| REJECT | rejected | comment + removes `factory` | `job:370-371` |
| Builder opens PR | build -> gate | draft PR "Closes #n" (the model does it) | `builder.md:86-89` |
| ESCALATE or failure | needs-human | PR "ready", comment, label `factory:needs-human` | `job:464-472` |
| `job rework` | build | removes `factory:needs-human` | `job:453-462` |
| APPROVE | merging -> merged | `gh pr merge` closes the issue through "Closes #n" | `job:579-589` |

**My proposal, not the source's: map to Linear.** The team `danitrrga-code` has six states (today's query to `list_issue_statuses`): Backlog, Todo, In Progress, Done, Duplicate, Canceled. **There is no "In Review"**,
so the waits would be carried with labels (as V2 does with `factory:needs-info` and `factory:needs-human`):

| Factory V2 | Linear (proposal) |
|---|---|
| new issue, label `factory` | Todo + label |
| intake, spec, build, gate, review, approve, merging | In Progress |
| needs-info, needs-human | In Progress + label `needs-info` / `needs-human` (or create "In Review" if the owner wants) |
| merged | Done |
| rejected | Canceled (with the intake comment) |
For a script like `bin/job` to touch Linear an API key is needed: the MCP server `linear-forge` only lives inside a Claude session. It is a tension with the decision in force (the agents reach Linear through MCP) that would have to be resolved.

## 3. Author, credibility, date

- **Alexander "Alex" Galea**, ZazenCodes: "AI Engineer, M.Sc." (`zazencodes.com/training`), M.Sc. in Physics, "over 10 years of development experience" (Skool) or "9+ years" (LinkedIn); the two texts do not agree. LinkedIn: "30k subscribers, 3M+ views" (today's yt-dlp gives 23.1 K; I have not reconciled the difference).
- **Credible as a builder who teaches, not as a researcher of the harness.** In favor: the repo exists, it is small and readable, v2 incorporates concrete criticisms from commenters (`V2/DESIGN.md:130-142`: "Asked for by @Robin-ox2mz ..."), the author admits the failures on camera (~21:07, ~21:54) and puts the cost as the "elephant in the room" (~26:14). Against: **clear commercial incentive** (Anthropic sponsorship, newsletter, paid Skool community, training for companies, a separate commercial license for v2, `V2/README.md:169-174`), zero measurements, a demo on his own website ("real ugly project", ~04:58) and on a toy calculator.
- **Date:** video 2026-10-07. Repo: v1 commit 2026-10-02 (`7f8a22b`), v2 2026-10-21 (`d623a3e`), skill and agents of v2 added 2026-10-31 (`11a3b07`, "Add missing ...").
- **License:** V2 is GPLv3 (`V2/LICENSE`); neither the root of the repo nor V1 carry a `LICENSE`. Copying code from V2 obliges GPLv3 on what is derived; the ideas are free.

## 4. Triggers and scheduling

- **V1:** manual. `/factory <feature>`, `/factory next` (queue `backlog.md`), `/factory approve`, `/factory rework` (`V1 README:54-61`).
- **V2:** manual. `/factory run` empties the queue of labeled issues; "Nothing runs in GitHub Actions or on a schedule: the factory runs on your machine, on your Claude plan, when you start it" (`DESIGN.md:47-52`), because an issue cannot start a Claude Code session by itself. A job in `needs-info` is only resumed on the next `/factory run` (`job:534-537`).
- **Suggested but not built** (video ~24:17-25:26): GitHub or Slack issues as input, Sentry to bring in production bugs, infrastructure metrics (CPU, memory) and "keep watching things" after the deployment to undo a feature that breaks something ("we can undo it as part of the software factory"). It is exactly what is missing for "bugs without me", and the author does not implement it.
- Compatible with the owner's mechanism: `/loop` or a scheduled routine of `/schedule` could launch `/factory run`; it is my idea, the source does not prove it.

## 5. How a fix is verified and how it lands

### 5.1 V1
- Verification: the builder runs the validation commands that `AGENTS.md` names and looks at the page with `agent-browser` (`builder.md:43-58`); the code reviewer runs them again (`reviewer-code.md:30-34`); security/ux/ui look at the diff and the pages. **All of it is model opinions and commands that the agent itself decides to run**: nothing deterministic ensures that they were executed. The approver "spot-check at least one criterion yourself" (`approver.md:33-34`).
- Lands: `git merge --no-ff` in the local main checkout, never push (`SKILL:174-183`). The human deploys it (V1 does not deploy).

### 5.2 What happened in the video with four real jobs (his production website)
| Job | Result | Citation |
|---|---|---|
| "Obsidian course pages should not be paywalled" | ESCALATE (access/payment, the prompt asks for it: "anything with billing ... course access", ~07:37); he approved it with `/factory approve` | ~12:37-14:13 |
| Reading time on the blog | ESCALATE: it edits a prerender script and invalidates the blog's cache ("this is actually legit") | ~21:30 |
| 404 page (Sonnet low orchestrator) | APPROVE, but **the merge failed**: main dirty because of `backlog.md` itself; it was fixed live with Sonnet to exempt `backlog.md` (`V1 SKILL:167-170`) | ~21:54-22:19 |
| Copy button on code blocks | it could not merge because of the changes just made; it asked him for a commit and a manual merge ("Opus got me") | ~22:42 |
- The author, ~21:07: "I have a feeling we're going to need to lax the guard rails. I think like all of these things Claude is going to figure out some reason to get me to look at them."
- **Discrepancy to point out:** `V1/README.md:102-103` states that the 404 "the approver merged it to `main` on its own", and the video shows that same job failing its automatic merge. I do not know whether the example in the repo is a later repetition or whether he merged it with `approve`; the `job.json` only says `merged`.

### 5.3 V2
- **Verification in layers:** (1) the builder runs `checks.sh` and a stop hook repeats it once (a warning, `gate:85-100`); (2) `bin/gate` runs `checks.sh` **of the main checkout** inside the worktree, so that the branch does not edit the judge (`DESIGN.md:81-86`), and fails if the branch modifies or deletes a file of `protected_paths` (`gate:41-53`); (3) `advance review` only accepts a `checks.md` whose `COMMIT` is the current HEAD (`job:413-414`); (4) routed reviewers, without repeating the suite (`DESIGN.md:90-91`); (5) the approver, gate again after syncing with the base (`job:570-578`).
- **Lands:** one PR per issue; `job merge` -> `gh pr merge --merge` (`config.json:5`); it only pushes `factory/*` branches and never deploys (`DESIGN.md:118-128`). The human approves by **merging the PR** on GitHub (`README.md:63`).
- **Outside the factory:** nothing watches main after merging or reverts (0 mentions of revert); it is an idea of the video (~25:26), not code.

## 6. Guards against breaking things

| Guard | Where | Who imposes it |
|---|---|---|
| Only issues with the label `factory`; labeling requires triage/write | `V2/SKILL:205-206`, `job:498-499` | GitHub (permissions) + script |
| The text of the issue arrives as quoted data, only comments of the author and of the operator | `job:178-203`, `intake.md:18-21` | prompt (+ intake without shell, `intake.md:4`) |
| Legal transitions, files that justify them (1st line of `build.md`, push, single PR, clean tree) | `job:40-50, 352-480` | script |
| Deterministic gate per commit; judge outside the reach of the branch; `protected_paths` | `gate:41-82` | script |
| Maximum of rounds (3), fresh after rework | `config.json:3`, `job:420-443, 460` | script |
| Only `factory/*` branches; merge only via `job merge`; does not deploy | `DESIGN.md:122-126`, `SKILL:209-210` | **prompt** (nothing keeps an agent with Bash from pushing another branch) |
| One file per agent, "never edit code" in reviewers and approver | each `agents/*.md:8-11` | **prompt**: all of them have `Write` and `Bash` in `tools:` |
| Approver escalation (money, access, deploy, dependencies, product assumptions) | `approver.md:45-55` | **prompt**, with no mechanical list of paths |
| Isolation: worktree per job, ports `5100+10n`, agent-browser session per job | `V2/SKILL:86-92`, `builder.md:70-76` | convention + git |
| In the video, `bypass permissions` switched on (~04:13) | | no permissions net |

Gaps I see (my inference, not proven): the risk is rated by a model (intake) and it decides how many reviewers there are (`route`): a badly placed `low` leaves a single Haiku reviewer plus the approver. `protected_paths` by default only covers `factory/checks.sh` and `factory/config.json` (`config.json:20-23`); the tests have to be added by hand in the installation (`INSTALL.md:73-77`). A new test with weak assertions is not detected, nor a change in the scripts that `checks.sh` runs.

## 7. State and where it lives

- **V1:** `factory/jobs/<id>/` with `job.json`, `spec.md`, `build.md`, `round-N/review-*.md`, `decision.md`, `rework-k.md`; `factory/backlog.md` (queue). **Gitignored and local**: "these things are transient and they'll be deleted if you were to reclone the repo ... I would just throw them into cloud storage somewhere" (~15:21-15:44). The `job.json` is written by the orchestrator (model) rewriting the whole file (`V1 SKILL:64, 89`).
- **V2:** same tree plus `issue.md`, `intake.md`, `round-N/checks.md|log`, `merge-checks.md` (`V2/SKILL:46-62`), also gitignored and "local to the machine running the factory" (`DESIGN.md:22`). `bin/job` is the **only writer** of `job.json`, with `flock` per job and atomic write by rename (`job:101-119`). The derived fields (verdicts, gate, cost) are regenerated from the files with `sync` (`job:290-313`).
- **Cost per job:** it sums the tokens of the transcripts of the subagents whose first prompt contains `Job folder: <ruta>` (`job:246-284`); the author warns that the transcript format is not a documented interface (`DESIGN.md:108-117`) and that the orchestrator's tokens are not attributed.
- **Outside the local disk, something stays on GitHub:** comments of intake, decision and PR (`job:367, 464-472`).
- **The orchestrator reads nothing more than the 1st line of each file** (`head -1`) so that its context lasts the whole batch, and the agents answer with one line (`V2/SKILL:64-66`).

## 8. Prompt sizes and what the code imposes against what it leaves to the model

Words (`wc -w`):

| Piece | V1 | V2 |
|---|---|---|
| Orchestrator skill | 1,470 (221 lines) | 1,543 (211 lines) |
| Agents | 3,194 in 7 (398-670 each) | 4,403 in 8 (452-875; builder 875, intake 583) |
| **Text the model reads** (skill + agents) | **4,664** | **5,946** |
| Scripts | 0 | `bin/job` 2,744 (687 lines), `gate` 492, `route` 202, `checks.sh` 108, `config.json` 125 |
| Documentation and build prompt | README 716, BUILD_PROMPT 540 | README 1,009, DESIGN 1,349, INSTALL 897, BUILD_PROMPT 926 |
| Dashboard | 2,778 (600 lines) | 3,166 (656 lines) |

Each subagent loads its file (398-875 words) plus the `AGENTS.md` or `CLAUDE.md` of the repo, which is where everything specific to the project lives (`V1/README:69-72`, `V2/INSTALL.md:422-427`).

**Imposed by script or hook:**
- V1: **nothing**. There is only Claude Code's structure (`tools:` and `model:` of each agent) and the atomicity of `mkdir` and `git`.
- V2: state machine and transitions, existence and format of files, verdict of the 1st line (`job:310-311`), round limit, gate and protected paths, routing by risk (`route`), comments and labels on GitHub, sync-gate-push-merge, cost. A single hook (`gate --hook`, in the builder's frontmatter, not in the user configuration).

**Left to the model:** the decision of intake and its risk, the spec, the code, each review verdict, the approver's decision, opening the draft PR, following the steps of the skill (in V1 everything, in V2 only the order), respecting "write a single file" and "do not push another branch", and the defense against injection in the issue text.

## 9. The author's recommendations (verbatim) and what was measured

Recommendations, with the timestamp of the block (English exactly as it comes out of the automatic subtitles):
1. On building your own: "this is your own very simple skill for your own software factory and you know exactly how it works right and when you want to change it you know how you can change it" (~19:36-19:58).
2. Against following what is fashionable: "people are just totally missing the point ... with just you know following big things and starring everything on on GitHub and thinking they have to keep up ... Really what you have to do is understand the core concepts" (~19:58-20:22).
3. On the orchestrator's model: "we want a really smart model to be the orchestrator and then some of the sub agents can use lower models, faster models" (~18:52). It is an intuition, not a measurement.
4. On state: "we probably don't want all of this stuff committed to git" (~15:21), because it dirties the fuzzy search.
5. On cost: "it's going to cost more money. There's no way around it. Anytime we're using sub agents ... the agent has to pass context back and forth. So, the question is, is this token cost worth it for quality?" (~26:36). Nuance: everything came out of his plan, "I'm not using API tokens".
6. In the README of V2: "Start with `concurrency: 1` and read every PR until you trust it" (`V2/README.md:152-153`) and "Don't escalate to be safe: the human should get a real decision to make" (`approver.md:16-17`).

**Measured:** nothing about quality, merge rate without a human, revert or cost of a real project. The only numeric things are the three example jobs of V2 (time and API-equivalent cost, `job.json`): 001 in 2 min 10 s and 0.13 $; 003 in 3 min 13 s and 0.03 $; 005 rejected in 17 s and 0 $. With all the agents in Haiku on a calculator (`V2/README.md:137-138`): **it is not extrapolated.**

**Hype to discount:** "I'm actually blown away. This is how I want to develop features now" (~12:37); "This is the future we're going to. This is the future we're already in. Wow. I kind of got goosebumps" (~25:51); "this is absolutely what I'm going to do" (~27:00); "actual productivity" claimed while looking at three agents (~20:22) with no comparison at all. In the same video, the approver escalated or the merge failed in all four cases (5.2).

## 10. What it brings to the owner, what overlaps and what clashes

### 10.1 What it would bring (by value)

1. **The script as the only writer of the state, which rejects illegal transitions and regenerates what is derived** (`job:40-50, 290-313, 352-480`). It fits the convention that the owner said he likes from pstack (one writer per file, what can be deduced is regenerated). V1 proves the opposite: the same design without a script depends on the model following the prose.
2. **Deterministic gate before any reviewer, tied to the commit, with the judge in the main checkout and protected paths** (`gate:41-82`, `job:413-414`). It attacks weak points 5 (says done without being so), 6 and 7 (test edited to pass) of `discuss.md` 2.3. An improvement that the owner would make: that an edited protected path **escalates on the spot** instead of spending three rounds (example 003, 2.3).
3. **Intake at the gate with ACCEPT / NEEDS-INFO / REJECT, rescoping, risk and surfaces**, and the questions **before** the spec, in the issue itself (`intake.md`, `DESIGN.md:60-65`). With one more column (my proposal) it serves as a classifier of type `bug | feature | estructural | chore`, and a script that only lets bug and chore reach the automatic merge.
4. **Table risk -> models and reviewers in `config.json`** (`config.json:11-19`, `route`): it answers the open question of `discuss.md` 2.4 ("where the model recommendation per type of task lives"): in a file that changes without touching a prompt (`DESIGN.md:66-80`). Pending measurement whether the risk rated by the model is reliable.
5. **Orchestrator with small and resumable context:** agents that answer in one line, the detail in files, resuming by `stage` after a crash or compaction (`V2/SKILL:64-66, 169-176`). Useful for the 83 % of spend on subagents and the ~63,000 startup tokens that `forge metrics` measured (2.1).
6. **Concrete answer to "how the agents run (worktrees)"** (`discuss.md` 2.5): sibling worktree `../<repo>-factory/<job-id>`, ports `5100+10n`, `--session <job>-<rol>` in `agent-browser` (which the owner already chose), merge with `gh pr merge` and not local, because the local one failed on camera with a dirty main (`DESIGN.md:93-98`).
7. **The approver that never escalates "just in case" and, when it escalates, poses the concrete decision with the files to look at** (`approver.md:13-17, 60-71`): it is the owner's "I only see what my decision needs".
8. **Cost per job from the transcripts** (`job:246-284`): parallel to `forge metrics`, with the fragility that the author acknowledges.

### 10.2 What overlaps

Linear/GitHub issue as a gate with a label, worktrees per job, writing tests first and not editing them (reviewer-code looks at it, does not require it), `agent-browser`, "plain text in files per job", a single writer, reviewers per lens (security, UX, UI, code), pre-mortem absent (there is no agent that attacks the spec), maximum rounds, "the human decides what is irreversible". **With marshal-factory** (`research/marshal-factory.md`, written by another agent): both are a single lane with no type of work, neither Sentry nor CI as input, nor a ticket author other than the human; both have a gate by evidence tied to the commit and an "if it touches the checks recipe, human" (zazen: `protected_paths` **fails** the gate and spends rounds; marshal: sends to a human). Differences: marshal is a product with Neon+Vercel+Modal+Slack (~15,800 lines) and state in a database, with Trial mode per repo (Off/Trial/Auto) that this source does not have; zazen is a skill, eight agents and three local scripts, with state in files. **This source is the closest to the owner's rule of text files and small prompts, and the one that adapts best to Linux** (it does not depend on macOS or on external infrastructure).

### 10.3 What clashes with the owner's rules

- **"Features and structural changes always through me":** it clashes head-on. The factory builds features by design and merges them if the approver finds them good; neither intake nor `route` separate types. What exists is the approver's escalation list (by content, not by type) and intake's risk (which only changes the model). To comply it is necessary to add: type decided by the owner (human label or intake field) and a script that enforces it, not a paragraph of prompt.
- **"Irreversible actions with my yes":** `job merge` does push, `gh pr merge` and deletion of the remote branch and of the worktree (`job:474-476, 579-587`) **without a consent window**; if main deploys through CI, it is a deployment. "Never deploys" and "push only `factory/*`" are in the prompt, not imposed. The README recommends `concurrency: 1` and reading every PR (`README.md:152-153`), which is the opposite of the owner not being the bottleneck. Consent would have to be put before `gh pr merge` for whatever is not a low-risk bug, or an "only open PR" mode in the style of Trial.
- **"Documents go inside the repo":** it clashes. The state is local and gitignored on purpose (~15:21; `DESIGN.md:22`); it is lost on recloning. The owner's alternative (job folder in the repo or in a state branch) has the cost that the author cites: noise in the search.
- **Linear, not GitHub issues opened by agents** (`CLAUDE.local.md`, decision in force): `/factory <feature>` creates the issue with `gh issue create` (`V2/SKILL:184-192`); and the whole of V2 (`job`) speaks `gh`. The issues layer would have to be replaced; see the script against MCP tension (2.4).
- **"Small workflow prompts":** 5,946 words of model text in V2 (4,664 in V1) plus 3,600 of scripts; smaller than marshal (~8,340, according to its report), larger than what the owner wants for a single workflow. The 687-line `bin/job` is a component to maintain.
- **Costs:** V1 uses Opus in four of seven agents (`spec-writer, builder, security, approver`); V2 avoids it with routing and puts **Fable** in intake, which "can bill to usage credits" (`README.md:154-155`). The owner already measures the spend on subagents.
- **Lean hooks and their merge rule:** a single hook in an agent's frontmatter, not in `~/.claude/settings.json`; compatible with "keep hooks lean" and it does not fall under the PR rule for `hooks/` or user settings. Pending to check whether an agent's frontmatter hook survives when the agent comes from a plugin (in `discuss.md` 2.5: plugin hooks do not reach subagents).
- **License:** GPLv3 in V2; the code cannot be copied into a public framework with another license.

### 10.4 What it does not solve for the owner

Who produces the bug tickets (broken CI, user reports, production errors): the human. The first natural producer would be his own weekly improvement cycle (Linear issues of approved proposals), but those are structural changes and go through him. Nor is there monitoring after the merge or a revert.

## 11. Risks

1. **It merges by itself** features, structural ones and changes that the approver (a model) does not escalate; the escalation list is prose.
2. **Auto-merge to main without consent**, with deletion of branches and worktrees; if main deploys, it is production.
3. **Risk and type are set by a model** and they decide reviewers and models; a badly placed `low` leaves a single Haiku reviewer.
4. **Too many escalations or failed merges** (four of four in the video): the factory may end up the opposite of what is wanted (that the owner be the bottleneck) or be loosened blindly.
5. **Local-only gate:** it does not read GitHub's CI nor protect against new weak tests; `protected_paths` depends on hand-maintained lists.
6. **Local state with no copy**, and cost per job dependent on an undocumented transcript format.
7. **Null evidence** of quality: not a single measurement on a real project.
