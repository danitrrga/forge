# Inspiration sources of the factory

Angle: the outside sources the owner says the factory draws on ("a lot of inspiration and code from marshalls factory, poteto and other people we found"). Extraction only, from what the repo recorded; web checks marked `[web]` were run on 2026-11-23 with read-only `gh api` calls.

Factory parts as the plans name them: intake and plan = 5.1, container = 5.2a, tick and PR = 5.2b, entry = 5.3 (`framework-discuss/plan/5.1-autonomous-intake-plan.md:1`, `5.2a-container.md:1`, `5.2b-tick-pr.md:1`, `5.3-factory-entry.md:1`). The owner's own list of sources for the factory: marshal-factory and zazencodes, "I like marshal-factory more; from zazencodes take a good idea if there is one" (`framework-discuss/discuss.md:588-589`, Spanish original).

## Components

Each source: what it is, pin, what forge took or planned, factory part.

### 1. marshal-factory (Jan Marshal) — the main source

- **What:** a Linear-driven software factory on Claude Code + pstack: label `factory`, runner, verify, deterministic merge decision, three fix rounds, watchdog, revert (`framework-discuss/research/marshal-factory.md:60-203`). Repo `https://github.com/ski043/marshal-factory`, pinned commit `999ad209598517a4c826073b5a0edc2a4097a4fa` (2026-10-31, merge of PR 75) (`marshal-factory.md:29-31`; `plugins/fwx/NOTICE:6`). `[web]` the repo has no licence (`license: null`), is not archived, and its newest commit is still the pinned one.
- **Licence position:** the repo has no `LICENSE` (`marshal-factory.md:49-50`); the owner decided to take the code anyway, "the author gave me permission", recorded in NOTICE as "used with the author's permission" (`discuss.md:613`, `:967`; `plugins/fwx/NOTICE:6-7`). "No need to worry about licences of anything, same as with marshall" (`discuss.md:1021`).
- **Owner's rules for using it:** "Marshal's code is taken", not copied whole, only the parts, commands and inspiration that serve (`discuss.md:613`); "marshal only works on macOS but we have to extract the ideas it implements, its code architecture and way of thinking" (`discuss.md:1018`); port to Python, pure decision code with tests and a negative control per rule, Linear brought forward before Trial mode (`discuss.md:870-871`, item 57).
- **Port order planned** (marshal-code-review §6): transition table + merge decision + evidence + trusted edits + globs first, then `factory-verify`, then GitHub facts + Trial, then single merge path, then watch/revert/watchdog/stop/cleanup, then Linear glue, then playbooks (`research/marshal-code-review.md:738-790`). Per-module verdicts COPY / ADAPT / INSPIRATION / DISCARD at `marshal-code-review.md:30-117`. Never taken: Slack, panel, Neon, Vercel, Modal, T3, macOS (`marshal-code-review.md:788`).
- **Already built in `plugins/fwx` (copied-from headers, ported to Python):**
  - `lib/fwx/core/keys.py` from `lib/factory.ts:7-37`; attempt branch is `factory-<key>`, not marshal's `factory/<key>` (`keys.py:1-2`) — job key / branch, used by all factory parts.
  - `lib/fwx/core/globs.py` from `lib/globs.ts` (`globs.py:1`).
  - `lib/fwx/core/trusted.py` from `lib/trusted-checks.ts` (`trusted.py:1`) — PR that edits what its checks trust goes to a person; tick/PR.
  - `lib/fwx/core/evidence.py` from `lib/evidence.ts:96-139,211-232` (`evidence.py:1-2`) and `lib/fwx/core/verify.py` from `hooks/verify.ts`, `lib/evidence.ts`, `lib/recipe.ts` (`verify.py:1`) — evidence tied to the head SHA; tick/PR.
  - `lib/fwx/core/decide.py` from `lib/merge-decision.ts`: 19 rules, the first 12 are marshal's, in marshal's order; `major-bump` and `max-size` not taken; `default_protected_paths` is marshal's list from `ee22770^` (`decide.py:1-43`) — merge decision; tick/PR.
  - `lib/fwx/core/gh.py` from `lib/github/pulls.ts` (`upsertComment`); check-state table is the plan's, not marshal's (`gh.py:1-2`).
  - `lib/fwx/linear.py` from `lib/linear.ts` (`linear.py:3`) and `tests/test_linear.py` from `scripts/linear-regressions.ts` (`test_linear.py:3`) — Linear client; entry/intake/tick.
  - Tests port marshal's regression scripts (`tests/test_keys.py:2`, `test_decide.py:4`, `test_evidence.py:4`, `test_trusted.py:4`, `test_verify.py:4`, `test_stages.py:5`); `tests/test_single_writer.py:5` takes the idea of `merge-service.ts` plus its ESLint rule "one module may merge", the check being fwx's own.
  - Text: `playbooks/execute.md:2` takes three "Standing rules" of `playbooks/factory.md`; `agents/executor.md:7,12` takes line 18 of `playbooks/factory.md` and reads lines 43-47 and 65; `workflows/execute.js:2` reads `playbooks/factory.md` for three fix rounds then `failed` and the conflict resolver. List in `plugins/fwx/NOTICE:8-25`.
- **Planned in the factory plans (not built):**
  - Intake 5.1: marshal's Triage section is the referent of the classifier (`5.3-factory-entry.md:221`, `referent: ski043/marshal-factory playbooks/factory.md:23-29 @999ad20`); marshal's triage separates only bug from feature and has no size gate; size was a merge gate removed in `ee22770` (`5.1-autonomous-intake-plan.md:111`). `waiting` and the question-to-the-author flow are discarded: the factory does not ask (`5.1-autonomous-intake-plan.md:124`).
  - Container 5.2a: `watchdog.py` ports `lib/watchdog.ts` with an injected clock; 30/30 min nudge and fail are marshal's values (`5.2a-container.md:97`; `discuss.md:717`); the 14 cases of `watchdog-regressions.ts` are adapted as the control (`5.2a-container.md` U4 Control). `report_stage` MCP discarded (`5.2a-container.md:159`).
  - Tick/PR 5.2b: `conflict` handling from `lib/conflicts.ts` and the "Merge conflicts" section of `playbooks/factory.md` (`5.2b-tick-pr.md:59`); cleanup ported from `lib/cleanup.ts` (`5.2b-tick-pr.md:66`); PR body "Assumptions I made" is marshal's title (`5.2b-tick-pr.md:47`); the cap of 3 rounds is one counter per job, marshal counted 3 on the same failure or wave (`discuss.md:741`); labels `factory-review`, `factory-failed`, `needs-owner` instead of Linear states, own Linear client adapted from marshal's 325 lines (`discuss.md:753`). Discarded: merging, merge identity, single merge path, verified stop, `factory-salvage/`, 60-minute watch with revert (kept as a conditional branch for after Trial), marshal's canary (`5.2b-tick-pr.md:152`; `discuss.md:697`).
  - Entry 5.3: the Orca automation's prompt has marshal's `launchMessage` in `runner/ops.ts:629-660` "only as a referent" (`5.3-factory-entry.md:345-346`). Trial mode Off/Trial/Auto per repo is taken as "fusiona a su rama" / "solo propone", default Trial (`discuss.md:607`; marshal-factory.md:356-358 lists it as the top item it brings).
- **Owner's stated reasons it does not fit as is:** macOS-only runner, Neon/Vercel/Modal/Slack weight, merges features on the agent's word, state in a database not in repo files (`marshal-factory.md:382-407`).

### 2. pstack (Lauren Tan, "poteto") — the main referent for text and layers

- **What:** a Cursor plugin by poteto (Lauren Tan) with `poteto-mode` playbooks and principle skills. Root file `pstack.md:1` points to poteto's video ("WATCH THIS VIDEO FIRST"), `pstack.md:5` to `https://github.com/cursor/plugins/blob/main/pstack` and `pstack.md:7-8` to the Claude Code port `https://github.com/michael-denyer/pstack-claude`.
- **Pin:** the port at commit `36885ea631d2afd9482cf9333cc4bbc829b3b02d` (MIT) (`research/00-anexo-gsd-pstack-expertos.md:339-343`; `plugins/fwx/NOTICE:50,119`); upstream `cursor/plugins` pinned by the port's `tools/upstream.json` at `e73df471cd4bd918367e99f3dd9c51bd53ddf5f0` (`00-anexo-gsd-pstack-expertos.md:347`). The owner's source for the layers is Lauren Tan's talk, `https://www.youtube.com/watch?v=ONeM6YDmvqA` (`discuss.md:956`). `[web]` the port exists, MIT, newest commit `f3b4ac4` (2026-11-23); `cursor/plugins` has `pstack/LICENSE`.
- **Owner's rules:** most prompt, workflow and skill text comes from a behaving referent, "above all pstack", and every text names its referent (`discuss.md:954`); guides copied from pstack verbatim where no change is needed, owned and iterated by forge, not tied to a version (`discuss.md:1019`); "if pstack has it" decides whether an unsure thing is touched (`decisions.tsv` D164 in `framework-discuss/decisions.tsv`, line 20); the "inverted pyramid" (code, static checks, rules and bot review, skills, style guide) as the order of fixes (`discuss.md:956`, `:1002`).
- **Taken, by file** (headers; line-by-line list `plugins/fwx/NOTICE:50-82,119-123`):
  - `plugins/fwx/data/executor-brief.md:1`: nine brief fields, TIMEBOX and FORBIDDEN from `orchestrate.md:40-53` — execution brief (used by tick-launched sessions too).
  - `agents/executor.md:8,11`, `agents/reviewer.md`, `agents/review-verifier.md`, `agents/pre-mortem.md`, `agents/planner.md`, `agents/post-mortem.md`, `agents/skill-proposer.md:7`, `agents/demo.md:7`: single lines copied word for word.
  - `playbooks/execute.md:3-6`, `playbooks/session.md:1-3`, `playbooks/ui-walk.md:2`, `skills/session/SKILL.md:7-8`, `skills/session/references/closing.md:1`, `skills/session/references/factory-return.md:1`: shape only (pickup, orchestrate, worktree-cleanup, bug-fix, opening-a-pr, shipping).
  - `lib/fwx/plan.py:3`, `lib/fwx/plan_form.py:3`: `check-plan.mjs` logic reimplemented; `lib/fwx/state.py` cell cleanup from `show-me-your-work/scripts/log.sh`.
  - `workflows/execute.js:1`: orchestrate.md brief per worker, verifier overrides self-report.
- **Factory parts:** `playbooks/execute.md`, `workflows/execute.js`, `executor-brief.md` and the executor/reviewer agents are what the factory's orchestrator session runs inside the job (5.1/5.2 reuse `execute`; `5.2b-tick-pr.md:79,82`). pstack's `session-start-context.md:4-10` is cited as the only size threshold it has, which the 5.1 plan declined (`5.1-autonomous-intake-plan.md:111`).
- **Marshal builds on pstack:** marshal-factory's `playbooks/factory.md` begins `extends: bug-fix, feature, opening-a-pr, babysit` and patches pstack playbooks, pinned at pstack-claude `614d2f9791ddf73e0654c9be5a42c5a48d8f5ba0` (`marshal-factory.md:249-262`).
- Not used: pstack's `watch-pr` and `orch` script internals were not read (`00-anexo-gsd-pstack-expertos.md:347-352`).

### 3. Matt Pocock — `mattpocock/skills` and `mattpocock/sandcastle`

- **`mattpocock/skills`** (MIT): commits `49dd158` and `4ae2317ddb22` (`plugins/fwx/NOTICE:47,106`). `[web]` MIT, 331k stars.
  - Copied: three ADR criteria of `skills/engineering/domain-modeling/SKILL.md` into `agents/decisions.md:7`; lines 8, 26, 28 of `skills/productivity/grilling/SKILL.md` into `skills/discuss/references/rounds.md:1` ("recommended answer" dropped: owner takes no recommendations, `NOTICE:106-110`).
  - Referent only: `skills/engineering/to-tickets/SKILL.md` for `skills/factory-issue/SKILL.md:6` (hands work to the factory as Linear issues; entry route "from his discuss") and for the planned `findings` skill (`5.3-factory-entry.md:199`); `skills/productivity/handoff/SKILL.md @4ae2317` for `agents/state.md:6`.
  - Factory part: entry (what the discuss sends; `findings` to Linear).
- **`mattpocock/sandcastle`** (MIT), commit `3b7aa7990dd0985139a6f667fcb62c35f2b38ba2` (2026-11-02) (`research/sandcastle.md:3`, `:180-182`). `[web]` MIT, commit exists, not archived.
  - Container 5.2a: the factory's Dockerfile is "copied verbatim from sandcastle's (`.sandcastle/Dockerfile` @`3b7aa79`)" with four marked changes, `copied-from` header and a NOTICE line (`5.2a-container.md:116`); the protected git control files are the five of sandcastle's `src/protectGitMounts.ts` (`5.2a-container.md:155`); sandcastle's `--dangerously-skip-permissions` is not taken, the factory keeps `--permission-mode auto` and the denial list (`5.2a-container.md:155`; `sandcastle.md:160-162`).
  - Decided: "Docker, decided": factory jobs in their own container, sessions with the owner without Docker, "sandcastle's Pocock Dockerfile as base" (`discuss.md:1025`; `framework-discuss/decisions.tsv` D165, line 21). The sandcastle report first ruled Docker out, then `research/docker-consent.md:3,9` corrected that.
  - Proposed in the sandcastle report, status not confirmed: untrusted-issue-text sentence for intake and classifier (§3.6), worktree resume rule and lock (§3.8), ledger of leftovers (§3.7), `forge new` (`sandcastle.md:56-76`).
  - README states "his sandcastle was studied for running agents in containers" (`README.md:139`). No `copied-from` header for sandcastle exists in any file yet (grep for `sandcastle` outside `framework-discuss/` matched only `README.md:139`).

### 4. zazencodes (Alex Galea) — ideas only

- **What:** `zazencodes/zazencodes-season-3`, V1 (video) and V2 (scripts), commit `11a3b07c96b500345441babea9dd43ec6ccdac3b` (2026-10-31); V2 is GPLv3, V1 and root have no licence (`research/zazencodes-factory.md:31-32,186-187`). `[web]` GPL-3.0 on the repo, not archived.
- **Rule:** "From zazencodes (GPLv3), only ideas" (`framework-discuss/plan/00-division.md:738`).
- **What the plans took:** intake with `RISK low|medium|high` and surfaces as the source for the intake's type/risk (`5.1-autonomous-intake-plan.md:111`); NEEDS-INFO and RESCOPED explicitly discarded (`5.1-autonomous-intake-plan.md:124-125`). Report's own list of what it would bring (script as sole state writer, deterministic gate, intake ACCEPT/NEEDS-INFO/REJECT, risk table, small resumable orchestrator): `zazencodes-factory.md:279-288`.
- Factory part: intake (5.1).

### 5. Every — compound-engineering-plugin

- `https://github.com/EveryInc/compound-engineering-plugin`, MIT, commits `3449230` and `3449230705a5` (`plugins/fwx/NOTICE:36,93`). `[web]` MIT, active.
- Copied into the discuss, not the factory: `agents/decisions.md` ("settlement test"), `agents/planner.md` (lines 46-57 of `ce-plan/references/structure.md`), `agents/post-mortem.md`, `agents/researcher.md` (the "Extraction only" sentence, the one this agent's prompt uses), `skills/discuss/references/rounds.md` and `playback.md` (`NOTICE:36-45,93-104`; `skills/discuss/SKILL.md:6`).
- Factory part: indirect (the planner and post-mortem the intake's mini plan reuses, `5.1-autonomous-intake-plan.md:111`).

### 6. Others found

- **HumanLayer** `humanlayer/humanlayer`, commit `316e74ef9af0`, Apache-2.0: two sentences of `apps/riptide-rpi-claude-plugin/skills/create-prd/SKILL.md` line 16 into `skills/discuss/references/rounds.md` (`NOTICE:112-117`). Discuss only.
- **open-gsd/gsd-core** commit `35f5a452239b897b8d6352c973e1e4efd683370f` (v1.18.0, MIT): phrases for pre-mortem, planner, post-mortem (`NOTICE:84-91`). Not the factory.
- **get-shit-done-cc**: `hooks/read-injection-scanner.js` copy (`NOTICE` root `:15-20`). Not the factory.
- **TechGardenCode/naive-user** (`4d13d78e82b50acdef21377226552dd3f3e8b47a`), **vercel-labs/agent-browser** (`5868f7c05020e047c00e68e4abf9253cce864f41`), **OneRedOak/claude-code-workflows** (`29a34c725313c7621f426f838ed31cf482473fb4`): UI walk only (`plugins/fwx/NOTICE:125-135`).
- **Elon Musk's five-step algorithm**: weekly improvement, not the factory (`README.md:140-141`).
- **`t3dotgg/tstack`**: the repo root file `tstack-check skills.md` holds only its URL (line 1); no NOTICE entry, no referent header, no mention in the factory plans (grep of `tstack` found only that file name). `[web]` MIT, active.
- **Wider survey of harnesses** (Cherny, OpenAI Symphony, Anthropic long-running, Cursor, Stripe Minions, Spotify Honk, Ramp Inspect, Factory Missions, Huntley's Ralph loop, Hashimoto, Willison, Osmani): ranked list in `research/00-anexo-gsd-pstack-expertos.md:672-834`; Symphony, Honk, Inspect, Minions are background-agent factories but the annex says the code of these was not inspected (`00-anexo-gsd-pstack-expertos.md:5-8`). No factory file cites them. Ralph loop explicitly discarded for the factory (`research/sandcastle.md:138`).

## Flow

How the sources feed the factory chain, in the order a job moves (plans in `framework-discuss/plan/`):

1. **Entry (5.3):** Orca automation precheck every 15 min, classifier labels `factory`, Dependabot rule, `findings` skill. Sources: marshal (triage section as classifier referent, `launchMessage` as prompt referent, label `factory` as the opt-in, `5.3-factory-entry.md:221,345`), Pocock's to-tickets (`:199`), sandcastle's untrusted-text rule (proposed, `sandcastle.md` §3.6).
2. **Intake and plan (5.1):** `fwx factory next` reads disk, intake agent classifies, `factory-orchestrator` writes a mini plan with post-mortem and no pre-mortem. Sources: pstack (inverted pyramid, check-plan), marshal (triage, closed list `ee22770^` rubric), zazencodes (risk + surfaces); marshal `waiting` and zazencodes NEEDS-INFO discarded (`5.1-autonomous-intake-plan.md:4,111,124-125`).
3. **Container and session (5.2a):** `claude -p --permission-mode auto` in a Docker container, watchdog, stops, claim. Sources: sandcastle (Dockerfile, git mounts), marshal (`watchdog.ts`, 30/30 min, `factory-<KEY>` branch) (`5.2a-container.md:97,116,155`).
4. **Execute inside the job:** the `execute` workflow with executor, reviewer, verifier. Sources: pstack (brief, verifier overrides self-report), marshal playbook (three fix rounds, standing rules) (`workflows/execute.js:1-2`).
5. **Tick and PR (5.2b):** push and PR from the host, babysit, `fwx decide`, handover, cleanup. Sources: marshal (`decide`, `trusted`, `evidence`, `verify`, `conflicts.ts`, `cleanup.ts`, PR assumptions section) (`5.2b-tick-pr.md:47,59,66`); Trial never merges (`framework-discuss/decisions.tsv` D165).

## Files read

- `~/dev/Projects/forge/.apex/milestones/v1/phases/01-factory/context.md`, `decisions.tsv` (empty template and header only)
- `~/dev/Projects/forge/pstack.md`, `tstack-check skills.md`, `NOTICE`, `README.md:120-160`, `plugins/fwx/NOTICE`
- `framework-discuss/research/marshal-factory.md` (all), `marshal-code-review.md` (lines 1-117, 738-790), `zazencodes-factory.md` (1-70, 182-195, 277-317), `sandcastle.md` (1-60, 86-182), `00-anexo-gsd-pstack-expertos.md` (1-40, 335-395, 672-834), `docker-consent.md` (grep), `prior-forge/executor-pstack-marshal.md` (1-8), `plan-parts/pocock-featuredev.md`, `humanlayer.md`, `pstack-gsd.md` (heads)
- `framework-discuss/discuss.md` (grep, 586-616, 868-900, 950-968), `framework-discuss/decisions.tsv` (grep, rows 18-21), `framework-discuss/plan/5.1-autonomous-intake-plan.md`, `5.2a-container.md`, `5.2b-tick-pr.md`, `5.3-factory-entry.md` (selected lines), `00-division.md` (grep)
- `framework-discuss/execution/PROGRESS.md` (grep), `plugins/fwx/skills/factory-issue/SKILL.md:1-12`, `plugins/fwx/data/executor-brief.md:1-3`
- Headers from a grep of `referent:` and `copied-from:` over `plugins/fwx` (the files named above)
- `[web]` `gh api repos/<owner>/<repo>` for ski043/marshal-factory, michael-denyer/pstack-claude, cursor/plugins, mattpocock/sandcastle, mattpocock/skills, EveryInc/compound-engineering-plugin, zazencodes/zazencodes-season-3, t3dotgg/tstack; commit lookups for the marshal, pstack-claude and sandcastle pins

## Limits

- The factory parts 5.1, 5.2a, 5.2b, 5.3 are plans, not code: `plugins/fwx/lib/fwx/factory/` does not exist (`ls` failed), `playbooks/` holds no `factory.md`, and README lists "the factory's unattended runner" as "Planned, not built" (`README.md`, "What exists today"). The built factory-adjacent code is `lib/fwx/core/*`, `lib/fwx/linear.py` and `skills/factory-issue`.
- Marshal's decision and verify core are the one place where code, not just ideas, crosses over (Python ports); everything else from marshal is text or planned ports.
- Mismatch to fix, in an engine file: the repo-root `NOTICE:44` names marshal commit `999ad209498517a4c826073b5a0edc2a4097a4fa`; the pinned commit everywhere else (`plugins/fwx/NOTICE:6`, `marshal-factory.md:30`, `marshal-code-review.md:3`, all `copied-from` headers) is `999ad209598517a4c826073b5a0edc2a4097a4fa`. `[web]` GitHub resolves the `...59...` hash and returns HTTP 422 "No commit found" for the `...49...` hash, so the root NOTICE has a typo (digit 10: `4` for `5`).
- Licences as the owner recorded them: marshal none (permission), pstack-claude MIT, zazencodes V2 GPLv3 (ideas only), Pocock MIT, Every MIT, HumanLayer Apache-2.0.

## Unproven

- Could not look at `/tmp/harness-src`, `/tmp/pstack-src`, `/tmp/sandcastle`: the directories do not exist now. The reports cite them as the clones they read; every `path:line` into marshal, pstack, sandcastle and zazencodes above is taken from those reports and from fwx headers, not re-checked against the repos.
- Did not open the marshal video or any transcript. The owner's quote "a lot of inspiration and code from marshalls factory, poteto and other people we found" is from the dispatch brief, not found verbatim in the repo; the closest recorded sentences are `discuss.md:1021` ("no need to worry about licences ... same as with marshall") and the 8.1 line "the inspiration and the parts we take from other people" (`discuss.md:960`).
- Whether the owner's "poteto" means only pstack or also other work of Lauren Tan: the repo ties poteto to pstack only (`pstack.md:1`, `discuss.md:956`, `poteto-mode` paths in headers). Not confirmed otherwise.
- "Other people we found": the repo lists those in section 6; whether it is the full set the owner means, not confirmed. `tstack` (t3dotgg) is a candidate that was saved but never researched or cited.
- `sandcastle.md` proposals (§3.6 untrusted text, §3.7 ledger, §3.8 worktree lock, `forge new`, `fwx init`): whether each was accepted into a plan unit not confirmed; the intake and entry plans were not grepped for `untrusted` after the report, and `5.1`/`5.3` plans show no such sentence in the lines read.
- Whether `plugins/fwx/NOTICE` already lists sandcastle: it does not (read in full; no sandcastle entry). The 5.2a plan says the Dockerfile unit adds the line (`5.2a-container.md:116`), so it is not yet due.
- `framework-discuss/plan/5.*.md` were read in selected ranges only, not whole; a source named in an unread range may be missing here.
- `research/marshal-code-review.md` verdict table was read for lines 30-117 only; sections 3.1-3.11 and 5 (the per-file text verdicts) and 8 (open decisions) were not read.
- Current build status of factory pieces beyond `ls plugins/fwx/lib/fwx` and README: `execution/PROGRESS.md` was only grepped for "factory".
