# Who actually runs a review-and-feed-back loop on coding agents: mcpmarket listings and what exists beyond them

Research, not advice. Date: 2026-11-01. Companion to `/tmp/harness-research/self-improvement.md` (Hermes Agent in-agent loop, Compound Engineering, LangSmith Engine), which is not repeated here.

## 0. Method, pins, limits

- Every repo was shallow-cloned (`--depth 1`) into its own empty directory under `/tmp/harness-src/<name>` and read only. Nothing from a repo was run, installed or imported. Code touched: my own `html -> text` script (run with `python3 -I`) on downloaded web pages, `json.load` on one downloaded notebook, and `pdftotext` on one PDF that ships in the Hermes self-evolution repo.
- Stars (GitHub API, 2026-11-01) are popularity only: ecc 294,453; openclaw 393,614; gstack 138,535; gepa 7,229; hermes-agent-self-evolution 5,619; claude-code-harness 3,190; claude-reflect 1,914; ace 1,417; claude-doctor 619; docent 145; claude-code-zero 53; claude-software-skills 26; craftwork-design/retro 29; netresearch/retro-skill 23; vibe 12; self-evolving-agent 2.

| Dir | Repo | Pin (HEAD date) |
|---|---|---|
| `claude-code-zero` | leejuoh/claude-code-zero | 6380fb9 (2026-10-09) |
| `ecc` | affaan-m/ecc | b38be6a (2026-10-29) |
| `claude-software-skills` | miles990/claude-software-skills | 73632f2 (2026-01-20) |
| `self-evolving-agent` | miles990/self-evolving-agent (a submodule the previous repo points at but does not contain; cloned at HEAD, not at the submodule pin) | 3276ce7 (2026-02-06) |
| `vibe` | anubhavg-icpl/vibe | d51e7ac (2026-06-15); the listing pinned 222e2e7 |
| `claude-code-harness` | Chachamaru127/claude-code-harness | c2304c3 (2026-10-15); the listing pinned 6abb899 and its `opencode/skills/work` path no longer exists, the equivalent is `skills/harness-work` |
| `openclaw` | openclaw/openclaw | ca07e1c (2026-11-01) |
| `claude-reflect` | BayramAnnakov/claude-reflect | b6c4232 (2026-10-02) |
| `ace-agent-ace` | ace-agent/ace | 82709de (2026-08-24) |
| `gstack` | garrytan/gstack | 6a2c38d (2026-11-01) |
| `docent` | TransluceAI/docent | 07edc43 (2026-10-19) |
| `gepa` | gepa-ai/gepa | 8c7b697 (2026-10-31) |
| `hermes-agent-self-evolution` | NousResearch/hermes-agent-self-evolution | 0a929e3 (2026-06-17) |
| `craftwork-retro` | craftwork-design/retro | d39280b (2026-10-07) |
| `netresearch-retro-skill` | netresearch/retro-skill | 725c898 (2026-11-01) |
| `claude-doctor` | millionco/claude-doctor | f5efb2a (2026-04-15) |
| `claude-plugins-official` | (pre-existing clone, Anthropic's `skill-creator` plugin read from it) | not recorded |

- Web pages were fetched as text to `/tmp/hr-pages/`. Where a page was JavaScript-only I say so and use the snippet only.
- Evidence labels: **code** = read in source; **doc** = read in the project's own docs; **secondary** = third-party description; **snippet** = search-result text only.

## 1. The four mcpmarket pages

### 1.1 What the pages are

- Search page `search?q=autoimproving workflow&type=skills`: loaded 21 results ("More available" shown, but scrolling with the scraper returned the same 21). Judged from listing text, only four concern experience-driven improvement: Auto-Dev Workflow Setup, Autoskill Workflow Generator, Auto-Skill Workflow Capturer, Autonomous Development Workflow (listing: "self-correcting plan-work-review cycle"). The other 17 are generic "Workflow Automation" entries (Workflow Automation x3, Workflow Automator x2, Workflow Creator, Project Workflow Automation x2, Autom Workflow Automation x3, Workflow Auto-Executor, Dev Workflow Automation, Workflow Automation Accelerator, Development Workflow Automator, Automated Implementation Workflow, Workflow Process Automator); they describe CI/CD, task orchestration or Rube MCP wrappers; I did not follow them to source because the listing text puts them outside "improving from experience". That filter is my reading of the listing, not a source check.
- `skills/skill-auto-optimizer1`: **404** on `/es/tools/skills/skill-auto-optimizer1` (the `1` suffix does not exist). Web search found the live page at `mcpmarket.com/tools/skills/skill-auto-optimizer` ("Auto-Optimize Skill Pro", by LeeJuOh, listed with 51 stars). Source is item 2.1.
- `skills/agent-skill-creator-1787994711990`: "Agent Skill Creator", source `openclaw/openclaw/skills/skill-creator`. It authors, repairs and validates SKILL.md files; no experience loop (read `SKILL.md`, 302 words, plus `scripts/quick_validate.py`, `package_skill.py`). Out of scope.
- `skills/leaderboard`: a top-100 ranked by **parent-repo GitHub stars**, so every ECC skill shows 215k to 244k and every openclaw skill 229k to 388k; the rank says nothing about the skill. Relevant entries, all from `affaan-m/ecc`: Continuous Learning Agent, Continuous Learning & Instincts, Skill Stocktake and Skill Stocktake Auditor, Skill Compliance Checker, Eval Harness (x3), Automation Audit Ops. Not about experience (judged from listing and, where read, source): Prompt Optimizer, Agent Harness Construction, Strategic Compact, Hookify Rules Assistant, Council Decision.

### 1.2 Sources behind the relevant listings

| Listing | Source read | What it is, from source |
|---|---|---|
| Auto-Optimize | `claude-code-zero/plugins/skill-creator-pro/skills/auto-optimize` | iterates one skill against binary evals on synthetic runs (2.1) |
| Continuous Learning & Instincts / Continuous Learning Agent | `ecc/skills/continuous-learning-v2` (+ deprecated `continuous-learning`) | hook-fed observer producing "instincts" (2.2) |
| (not a listing, same repo) | `ecc/scripts/lib/skill-evolution`, `skill-improvement`, `scripts/hooks/skill-run-tracker.js` | per-skill success rate, amendment proposals, baseline-vs-amended gate (2.3) |
| Skill Compliance Checker | `ecc/skills/skill-comply` | measures whether a rule or skill is followed (2.4) |
| Skill Stocktake (x2), Automation Audit Ops, Eval Harness (x3) | `ecc/skills/skill-stocktake`, `automation-audit-ops`, `eval-harness`, `commands/learn-eval.md` | static audits and eval documentation (2.5) |
| Auto-Dev Workflow Setup | `claude-software-skills/tools-integrations/auto-dev-setup` + `.github/workflows/auto-dev-*.yml` + `self-evolving-agent` | GitHub Action that writes templated memory notes on PR merge or close (2.6) |
| Auto-Skill Workflow Capturer | `vibe/skills/cmods-auto-skill` | single-session skill extraction (2.7) |
| Autoskill Workflow Generator | `vibe/skills/sci-autoskill` | reads screen recordings, not agent sessions (2.7) |
| Autonomous Development Workflow | `claude-code-harness/skills/harness-work`, `failure-codifier`, `scripts/*review-calibration*` | executor with review loop; the learning parts are separate skills (2.8) |

## 2. Items from the listings

### 2.1 Auto-Optimize (LeeJuOh `auto-optimize`), source "autoresearch for skills"

- **Reads:** nothing from real sessions. It runs the target skill on 3 to 5 user-supplied test inputs, R runs each (default 2), each in a fresh subagent that sees only the skill path, one input and an output file (`SKILL.md`, "How to run the skill"). Raw outputs are kept in full for reflection.
- **Signals:** binary evals (3 to 6), proposed by the agent from failures it saw in discovery runs and confirmed by the user. Format: `EVAL n / Question / Pass condition / Fail condition`. `max_score = evals x inputs x R`.
- **Verification before a change is kept:** each experiment re-runs the whole set. Decision rules (`SKILL.md` step 6.4): score up and no eval regressed, keep; score up by under 5 points absolute, keep as "marginal" and if 3+ marginal keeps in a row re-run the original skill against baseline to check for luck; any single eval down 2+ passes while the total rose is the "balloon effect", discard; same or worse, revert `SKILL.md`. Reflection step names the instruction that caused each failure and states a falsifiable hypothesis; one mutation per experiment. Test-input variety is the only guard against overfitting; no held-out set.
- **Change and approver:** edits the skill in place. User approves target, test inputs, the eval set and the baseline score before the loop; after that it runs "without pausing to ask". The skill is `disable-model-invocation: true`, started only by the user.
- **Frequency:** on demand. Stops on user, budget cap, 95%+ for 3 experiments, or 8 consecutive discards.
- **Measures / reverts:** yes, per-eval pass counts against the running best, `results.json`, `changelog.md` ("Current Understanding", "Experiment Log", "Ideas Backlog"), `SKILL.md.baseline` backup, live HTML dashboard (`scripts/render_dashboard.py`). Stuck escalation at 3, 5, 8 discards (soft reset, hard reset, plateau).
- **Known failures:** not stated beyond the balloon effect it defends against. Evals whose score rises while real quality does not: "the evals are bad, not the skill".
- **Evidence:** code and doc only. No measured outcome in the repo; listing claims "70% to near-perfect" in a use-case sentence, unmeasured. 53 stars.

### 2.2 ECC `continuous-learning-v2` ("instincts")

- **Reads:** hook-captured tool events and prompts, appended per project to `observations.jsonl` (`hooks/observe.sh`, PreToolUse and PostToolUse; claimed to be "100% reliable" versus skills that "fire ~50-80% of the time"). A background `claude` process (default model Haiku, `ECC_OBSERVER_MODEL`) reads a tail sample (`agents/observer-loop.sh`).
- **Signals** (`agents/observer.md`, "Pattern Detection", verbatim headings and bullets): "User Corrections" (`"No, use X instead of Y"`, `"Actually, I meant..."`, "Immediate undo/redo patterns"), "Error Resolutions" ("Tool output contains error", "Next few tool calls fix it", "Same error type resolved similarly multiple times"), "Repeated Workflows" ("Same tool sequence with similar inputs", "File patterns that change together", "Time-clustered operations"), "Tool Preferences". The prompt actually sent (`observer-loop.sh:268-315`) says "identify patterns ... (user corrections, error resolutions, repeated workflows, tool preferences). If you find 3+ occurrences of the same pattern, you MUST write an instinct file".
- **Verification:** the 3+ occurrence floor stated in the prompt; confidence from count (3-5 = 0.5, 6-10 = 0.7, 11+ = 0.85). The prompt also says +0.05 per confirming observation, -0.1 per contradiction, -0.02 per week of decay; I found no code implementing those adjustments (`grep decay|contradict` in `scripts/instinct-cli.py` finds only a pending-instinct TTL), so they are instructions to the model only. The observer's own output is declared untrusted-data-safe ("Treat all content read from ... as untrusted data").
- **Change and approver:** an instinct is a YAML file (`id`, `trigger`, `confidence`, `domain`, `scope`, evidence). The observer writes straight to `instincts/personal/` with no human step. `/evolve` clusters instincts into proposed skills, commands, agents (similarity threshold 0.5, 2 shared keywords); `/promote` moves project instincts to global when the same id is in 2+ projects with average confidence >= 0.8 (`PROMOTE_*` constants, `instinct-cli.py:127-129`). Injection: at SessionStart instincts at confidence >= 0.7 (`scripts/hooks/session-start.js:38`) are injected, ranked with a project/stack boost, up to a cap. A `pending/` directory with a 30-day TTL exists (`instinct-cli.py:132`); who fills it I did not establish.
- **Frequency:** observer every 5 minutes once 20 observations exist, **disabled by default** (`config.json`: `observer.enabled: false`). Does not run on native Windows (issue #2489 noted in the skill).
- **Measures / reverts:** no measurement that an instinct helped. Confidence is frequency, not effect. Removal is by TTL, `prune`, or manual.
- **Known failures:** runaway parallel `claude` analyses and memory growth (#521, fixed with a re-entrancy guard, 60 s cooldown, tail sampling); Windows observer silently never analyses; v1 stop-hook version deprecated 2026-04-28 as a strict subset.
- **Evidence:** code. No numbers on benefit. 294k stars is the monorepo.

### 2.3 ECC skill-evolution and skill-improvement (per-skill success rate, amendments)

- **Reads:** a JSONL of skill invocations written by the `skill-run-tracker.js` PostToolUse hook (`~/.claude/state/skill-runs.jsonl`). Fields: skill id, version, outcome in {success, failure, partial}, `user_feedback` in {accepted, corrected, rejected}, failure reason.
- **Signals:** what the hook actually records as outcome (`scripts/hooks/skill-run-tracker.js`, `deriveOutcome`): `failure` if the **Skill tool call itself** errored (`PostToolUseFailure`, `is_error`, a status matching error or fail, or a non-empty `error`), otherwise `success`. It measures whether the tool call returned, not whether the task went well. `user_feedback` is never set by this hook.
- **Verification:** `proposeSkillAmendment` (`scripts/lib/skill-improvement/amendify.js`) fires with `minFailureCount` default **1**, and builds a markdown-fragment patch preview from recurring errors, tasks and feedback ("Add explicit guardrails for recurring failure: ...", "Add a verification checklist before declaring the skill output complete"). Statement in code: "Proposals are generated from repeated failed runs rather than a single anecdotal error", while the default threshold is one failure.
- **Change and approver:** additive patch proposal; `/skill-health` shows "Pending Amendments" for review. Approver: user.
- **Frequency:** on demand (`/skill-health`, `skills-health.js --dashboard`).
- **Measures / reverts:** the one measuring mechanism of the ECC set. `buildSkillEvaluationScaffold` (`evaluate.js`) compares runs tagged `variant: amended` with baseline runs: with `minimumRunsPerVariant` 2 (default) it returns `promote-amendment` if amended success rate > baseline, else `keep-baseline`, else `insufficient-data`. Versioning with hardlink snapshots and rollback in `skill-evolution/versioning.js`. Dashboard panels: "Success Rate (30d)", "Failure Patterns", "Pending Amendments", "Version History".
- **Known failures:** hook comment says the write side had "zero production callers", so the dashboard "always reported 0 runs" until fixed (#2463). Two runs per variant with a binary, tool-error-based outcome is the statistical floor.
- **Evidence:** code and tests (`tests/lib/skill-evolution*.test.js`). No outcome data.

### 2.4 ECC `skill-comply`

- **Reads:** a rule, skill or agent definition (.md) and then runs `claude -p` on generated scenarios, capturing tool calls via stream-json. It does not read existing transcripts.
- **Signals:** an LLM-generated expected behavioural sequence (steps), 3 scenarios per target at decreasing prompt support: `supportive`, `neutral`, `competing` (prompt contradicts the skill).
- **Verification:** an LLM classifier maps each tool call to at most one spec step ("Match based on the MEANING of the tool call"); temporal order is checked deterministically (`scripts/grader.py`).
- **Change and approver:** none; report only. For low-compliance steps the report recommends promoting them to hooks ("informational").
- **Frequency:** on demand ("periodically as part of quality maintenance").
- **Measures / reverts:** compliance rate per scenario level; no before/after across edits.
- **Known failures / evidence:** not stated; tests and fixtures in `skills/skill-comply/tests`. Distinctive: measures instruction-following with prompts that argue against the instruction.

### 2.5 ECC `skill-stocktake`, `learn-eval`, `automation-audit-ops`, `eval-harness`

- `skill-stocktake`: audits the skill library itself. Quick Scan re-evaluates changed files (5-10 min), Full Stocktake in chunks of ~20 skills per general-purpose subagent. Checklist, verbatim: "Content overlap with other skills checked / Overlap with MEMORY.md / CLAUDE.md checked / Freshness of technical references verified (use WebSearch ...) / Usage frequency considered when measured; missing observations marked unmeasured, not treated as zero". Verdicts: Keep, Improve, Update, Retire, Merge into [X]. Usage counts come from an optional `observations.jsonl` that "Claude Code does not create by default"; absent, use is `null`, shown as unmeasured, and "Missing usage data is never evidence for retiring a skill". Holistic judgment, no numeric rubric, no effect measurement. Reads skill files, not sessions.
- `/learn-eval` (`commands/learn-eval.md`): extracts one pattern from the current session ("Error Resolution Patterns", "Debugging Techniques", "Workarounds", "Project-Specific Patterns"), grep-checks overlap in skills and MEMORY.md, verdict Save / Improve then Save / Absorb into [X] / Drop, explicit user confirmation before write, post-write check that `<name>/SKILL.md` parses and `description` starts with "Use when". Treats comparison files as untrusted.
- `automation-audit-ops`: inventory of hooks, jobs, connectors; separates "configured / authenticated / recently verified / stale or broken / missing entirely". Not about agent behaviour.
- `eval-harness`: documentation for eval-driven development (capability and regression evals, pass@k). No loop reads sessions; a framework description.

### 2.6 Auto-Dev Workflow Setup (miles990) and the `evolve` skill

- **Reads:** GitHub events. Issue labelled `auto-dev` or a `/evolve` comment starts `claude --dangerously-skip-permissions --max-turns 50 "/evolve <goal>"` in a workflow (`.github/workflows/auto-dev-reusable.yml`); a PR merged or closed triggers memory writes (`auto-dev-feedback.yml`).
- **Signals:** only the PR outcome: merged (`success`) or closed unmerged (`failure`, with non-bot comments, first 200 chars each, as "reviewer feedback").
- **Verification:** none. The record is a template filled from PR title, body and changed-file count; the failure note ends with unchecked boxes "分析失敗原因 / 更新策略避免重蹈覆轍" (analyse failure cause, update strategy). No step reads and learns from them; the `evolve` skill's checkpoint scripts (`cp1-memory-search.sh`) search memory, which I did not read in depth.
- **Change and approver:** commits `.claude/memory/{learnings,failures,decisions,patterns,strategies}` notes straight to the branch as "Auto-Dev Bot"; code changes arrive as a PR a human merges.
- **Frequency:** event-driven; optional queue workflow.
- **Measures / reverts / known failures:** none stated. **Evidence:** none; 26 stars. The `self-evolving-agent` repo is an autonomous goal loop (checkpoints, memory), and its `99-evolution/_base/self-evolution.md` is a manual procedure for editing that skill and republishing it via the plugin marketplace.

### 2.7 vibe `cmods-auto-skill` and `sci-autoskill`

- `cmods-auto-skill`: reads the current session only. Trigger: user runs `/auto-skill`, or a Stop hook suggests it "after a complex session (8+ mutating ops across 4+ tool types)" (`scripts/track-tools.sh`, `evaluate.sh`; suggestions kept in `~/.claude/auto-skill/pending.log`). Four-question gate (multi-step, reusable, novel, teachable); duplicate block at 60% name-word overlap or 50% description overlap; draft shown to the user; mechanical quality gates (name regex, 200+ chars body, numbered steps). Approver: user. No measurement. Evidence: none; 12 stars.
- `sci-autoskill`: reads the user's **screen history from a local screenpipe daemon** (OCR timeline), clusters it with local embeddings, matches against 135 scientific skills, and an LLM (default local LM Studio, Gemma) judges reuse / compose / novel. Writes proposals to `~/.autoskill/proposed/<timestamp>/`; `promote.py` copies approved ones. Explicitly user-triggered. It never sees agent transcripts, so it answers a different question. Tests are in the repo (`tests/`, 9 files).

### 2.8 claude-code-harness (Chachamaru127): `failure-codifier` and review calibration

The listing's "work" skill is an executor with a review loop (`skills/harness-work/SKILL.md`: `while verdict == "REQUEST_CHANGES" and review_count < MAX_REVIEWS`, reviewer only sees the final artefact). The learning parts are two separate pieces.

**failure-codifier** (`skills/failure-codifier/SKILL.md`, `go/internal/failurecodifier/`)
- **Reads:** `.claude/state/orchestration-ledger.jsonl` (companion failures: `exit_code != 0`, result with `counts=false`) and `.claude/state/judgment-ledger.jsonl` (human answers).
- **Signals:** a negative judgment is an answer containing a negative token, or a tag `failure`, `regression` or `blocked` (`codifier.go`, `judgmentFailureSignature`). Grouping is a string signature built from normalised answer + first 6 words of the question; no LLM.
- **Verification:** deterministic count: 1-2 = `low`, >= 3 = `medium`, >= 5 = `high` (`confidence.go`). Every rule is validated against `templates/schemas/failure-rule.v1.json` (required: `rule_id`, `confidence`, `evidence_refs` min 1, `proposed_ssot_target` in {`patterns.md`, `decisions.md`}).
- **Change and approver:** proposal JSON only. `Promote()` and `AutoPromote()` return `ErrAutoPromotionForbidden` even with `HumanApproved=true`; a human edits `patterns.md` or `decisions.md` by hand after a four-item checklist.
- **Frequency:** on demand (`scripts/failure-codifier-propose.sh --dry-run`).
- **Measures / reverts:** none. Go tests in `go/internal/failurecodifier/*_test.go`.

**Review calibration** (`scripts/record-review-calibration.sh`, `build-review-few-shot-bank.sh`, `detect-review-plateau.sh`, `tests/test-review-calibration.sh`): a review result may carry `calibration.label` (the test fixtures use `false_positive`, `missed_bug`), `source` (`manual` or `retrospective`), `prompt_hint`, `few_shot_ready`. Records append to `.claude/state/review-calibration.jsonl` and feed a few-shot bank (`review-few-shot-bank.json`) for the reviewer. Labels are human-supplied.
- **Evidence:** code and tests; no outcome numbers found. 3,190 stars.

## 3. Items found beyond the listings

### 3.1 Claude Code `/insights` (built in)

Evidence: **secondary only**. Sources: zolkos.com deep dive (2026-02-03, which reproduces the prompts), blog.vincentqiao.com. The two disagree on details; no Anthropic page was read.
- **Reads:** all session JSONLs under `~/.claude/projects/` (agent sub-sessions filtered). Facets cached per session in `~/.claude/usage-data/facets/` so only new sessions are analysed. Limits: zolkos says up to 50 new sessions per run, 30,000-char transcript limit, 25,000-char chunks; vincentqiao says up to 200 sessions. Model: zolkos says Haiku with 4,096 (facets) and 8,192 (aggregate) output tokens; vincentqiao says Opus. Unresolved.
- **Signals (zolkos, verbatim):** facet fields `goal_categories`, `user_satisfaction_counts`, `friction_counts`, `friction_detail`, `outcome`. Outcome: "not_achieved -> partially_achieved -> mostly_achieved -> fully_achieved -> unclear_from_transcript". Satisfaction: "frustrated -> dissatisfied -> likely_satisfied -> satisfied -> happy -> unsure", keyed to phrases ("thanks", "looks good", "that's not right", "this is broken", "I give up"). Friction categories: `misunderstood_request`, `wrong_approach`, `buggy_code`, `user_rejected_action`, `claude_got_blocked`, `user_stopped_early`, `wrong_file_or_location`, `excessive_changes`. Rule in the prompt: count only what the user explicitly asked, not autonomous exploration.
- **Verification:** none described; the suggestions prompt says to "PRIORITIZE instructions that appear MULTIPLE TIMES" (2+ sessions) for `claude_md_additions` (`addition`, `why`, `prompt_scaffold`).
- **Change and approver:** produces an HTML report (`~/.claude/usage-data/report.html`) with CLAUDE.md suggestions, features to try, copyable prompts; writes nothing to config. Approver: the reader.
- **Frequency:** manual. **Measures / reverts:** no. **Known failures:** not stated. Third-party critique (craftwork `/retro` README): /insights "gives you the big picture, monthly" but does not quote evidence or apply the diff.

### 3.2 craftwork-design/retro (`/retro`, weekly retro for the coding agent)

- **Reads:** local Claude Code transcripts (`~/.claude/projects/`), default last 30 days, `/retro 90d`, `/retro all`; a stdlib Python scanner (`skill/scripts/scan.py`) emits compact JSON; the skill also reads the project CLAUDE.md. Zero network calls.
- **Signals (README, verbatim):** corrections ("no, not like that", bug reports, redos); admissions (the agent saying "you're right"); repeated asks (same instruction across sessions); rule requests ("remember, from now on always..."); interrupts (Esc, plus what you said right after); nudges (bare "continue" when it stalls); retry loops (same call failing 3+ times); abandoned sessions (end on a failure). Reason tags ranked in `SKILL.md`: `after_success_claim` ("near-certain, and the most expensive kind"), `frustration`, `post_interrupt` ("~70% are real"), `failure_report`, then `correction`/`redo`/`repeat_paste` ("real but noisier; verify quotes"). Redo-only entries on design or writing repos are discounted ("that is just what iteration sounds like").
- **Verification:** at most 5 patterns, each needing at least 2 independent occurrences (one explicit `rule_request` suffices, but is checked against existing CLAUDE.md). When `corrections + admissions > 40` or 5+ candidates, one verification subagent per candidate gets the transcript path and returns CONFIRMED or REJECTED, the 2 best verbatim dated quotes, a one-line root cause and a minimal rule; "Reject if the quotes read as normal instructions rather than friction". Then a **rule-age check**: compare `git log -1 --format=%cI -- CLAUDE.md` or `git blame` of the rule line against the evidence timestamps; rule predates failures means "harden it into a blocking gate"; rule postdates them means the failure is already addressed, "do not re-report"; if order cannot be established, say so.
- **Change and approver:** unified diff against project CLAUDE.md, `~/.claude/CLAUDE.md`, `.claude/settings.json` or memory files; applied only on explicit confirmation ("Never invent evidence ... Never modify ... without explicit confirmation").
- **Frequency:** on demand. Planned (README checklist, unchecked): weekly `/loop` mode and "Report history: did last week's fixes reduce this week's corrections?".
- **Measures / reverts:** not yet. **Known failures** (`CHANGELOG.md`): scanner v1 hand-audit recall was **4%**, v2 was rebuilt after a 3-agent audit of 1.3 GB of transcripts; false positives from Russian words ("зависимости"), bare "done"; resumed old sessions dragging history into the window; sibling project directories leaking in.
- **Evidence:** one author's 45-day stats on one laptop (652 failed tool calls, 221 hand-typed corrections, 69 "you're right", 40 Esc, 8 abandoned sessions); no before/after. Created 2026-07-07, 29 stars; tests in `tests/` (`detectors.py`, `smoke.py`, CI smoke).

### 3.3 netresearch/retro-skill (`/retro`, Netresearch DTT GmbH)

- **Reads:** the current session transcript (Claude Code; scripts also parse Codex and OpenCode), native PR/MR review threads and linked issue feedback (`collect-review-findings.py`), and across sessions `~/.claude/projects/<slug>/*.jsonl` (`scan-cross-session.py`), git history for outcomes.
- **Signals** (`skills/retro/references/friction-catalog.md`, verbatim names). Layer A, mechanical (20): Tool error rate; Tool retry cluster; Tool output verbosity; Tool call count vs task; Sequential vs parallel; User correction phrases; Prompt repetition; Prompt sequence repetition; Tool sequence repetition; Skill in reminder vs invoke; Wrong tool choice; Re-read same file; Skipped verification; Worked on main/master; Bot attribution in commit; Outdated tool warning; Upstream failure; Permission re-approval; Repeated command shape; Wait-loop inefficiency. Layer B, LLM inference (21): Output quality mismatch; Wrong skill choice; Skill capability gap; Skill description mismatch; Hallucination / fact check; Convention violation; Missing skill; Wrong-destination materialization; Repeated mistake in session; Approval bypassed; Plan / spec skipped; Assumption without asking; Context re-discovery; Doc drift; Skill trigger-coverage gap; then reusable-learning signals Hard-won technique, Proactive improvement, Review-issue learning, Escaped defect, Maintainer request, Dug-out knowledge (scanned "even when nothing went wrong"). Layer C, cross-session (6): Same friction again; Cross-project pattern; Memory drift; Skill update ineffective ("Previous PR to skill X, same bug returned afterward"); Follow-up-fix session; Written rule violated repeatedly (">=3x while a matching rule already exists ... Prose has demonstrably failed"). Layer D, outcome (D1-D10): Session commit reverted; Session commit superseded; Session PR closed without merge; Session PR required major changes; CI failed on session commit; Issue or ticket feedback after the session; Follow-up session detected; Regression in test suite; Code reverted in same file within 30 days; External tracker mention (not built).
- **Verification:** "The LLM classifies; the pre-pass only saves tokens": layer A never picks a destination, layer B "filters layer-A false positives". Max 10 proposals per sweep. Authority-first routing: before choosing where to store a learning, decide who owns the truth (outside docs, a skill, a project rule). A skill-update proposal consults the matched skill's `evals/` and proposes an eval stub; retro's own classification is tested by evals under `skills/retro/evals/` (`validate-evals.py`). "Stale-open is not an outcome" (an open PR is not counted).
- **Change and approver:** seven destinations: `canonical-source`, `personal-rule` (`~/.claude/CLAUDE.md`), `project-rule` (`<project>/AGENTS.md`), `skill-update` (PR to the skill's **source repo**, never the plugin cache), `new-skill`, `checkpoint` (YAML gate in a skill's `checkpoints.yaml`), `harness-artefact`. Per-proposal approve/edit/reject; "No silent writes"; never auto-merge.
- **Frequency:** `/retro` per session; `/retro outcome` "periodically, e.g. monthly ... Do not run within 24h of the session"; `/retro audit` monthly or quarterly; optional SessionEnd hook that only prints a reminder for sessions over 1,000 words, off by default.
- **Measures / reverts:** layers C4, C6 and D are the effect measurement (did the rule hold, was the output reverted). Reverting a change is a human PR.
- **Known failures (project's own, per README):** the predecessor "Coach" plugin, continuous friction hooks, ended with `candidates.json` holding **1011 pending / 0 approved / 0 rejected** and a 35 MB `events.sqlite` with "roughly 35x duplicate fingerprints". That is the stated reason for reading the transcript once with an LLM and capping at 10 proposals. Listed limitations: silent badness (choices that work but are wrong), external signals, drift without audit mode, outcomes the agent never saw.
- **Evidence:** README and catalogue; no adoption numbers beyond the Coach postmortem; 23 stars (created 2026-05-12). Named user: Netresearch DTT GmbH (internal marketplace).

### 3.4 millionco/claude-doctor

- **Reads:** `~/.claude/` transcripts. **Signals (README, verbatim):** Structural: `edit-thrashing` ("Same file edited 5+ times in one session"), `error-loop` ("3+ consecutive tool failures without changing approach"), `excessive-exploration` ("Read-to-edit ratio above 10:1"), `restart-cluster` ("Multiple sessions started within 30 minutes"), `high-abandonment-rate`. Behavioural: `correction-heavy` ("20%+ of user messages start with 'no', 'wrong', 'wait'"), `keep-going-loop`, `repeated-instructions` ("Same instruction rephrased within 5 turns (Jaccard >60%)"), `negative-drift`, `rapid-corrections` (reply within 10 s), `high-turn-ratio` (1.5x+). Lexical: AFINN-165 sentiment with agent tokens (`undo`, `revert`, `wrong`, `broken`).
- **Verification:** none stated (threshold rules). **Change:** `--rules` prints generic rules ("After 2 consecutive tool failures, stop and change your approach entirely") to paste; nothing is written. **Frequency:** on demand. **Measures:** no; `--save` stores a model. **Evidence:** README demo only, 619 stars, created 2026-04-15.

### 3.5 BayramAnnakov/claude-reflect

- **Reads:** every user prompt (hook `capture_learning.py`), tool errors and rejections (`extract_tool_errors.py`, `extract_tool_rejections.py`), optionally past sessions (`/reflect --scan-history`, `/reflect-skills` for repeated task patterns). A newer mod variant sends each prompt of up to 500 characters to a one-shot Haiku check instead of a queue.
- **Signals** (`scripts/lib/reflect_utils.py:1195-1290`, verbatim): explicit marker `remember:` (0.90); positive `perfect!|exactly right|that's exactly`, `keep doing this|love it|excellent|nailed it` (0.70); corrections `^no[,.!:;]`, `^don't`, `^stop|^never`, `that's (wrong|incorrect)`, `^actually[,. ]` (weak), `^I meant`, `^I told you`, `use .{1,30} not`; guardrails (0.80-0.90) such as `don't (add|include|create) .{1,40} unless`, `only (change|modify|edit|touch) what I (asked|requested|said)`, `stop (refactoring|changing...) (unrelated|other|surrounding)`, `(minimal|minimum|only necessary) changes`. A false-positive list rejects questions, task requests, error reports, "no problem", "never mind".
- **Verification:** a semantic LLM filter at `/reflect` time removes false positives; confidence 0.60-0.95; decay days per pattern (90 to 120); duplicate check against existing CLAUDE.md content (merge, replace, skip).
- **Change and approver:** after per-item Apply / Edit / Skip, writes to global or project CLAUDE.md, subdirectory CLAUDE.md, command files, AGENTS.md. "A false positive costs one queue line; a false negative costs the learning" (design note in the pattern file).
- **Frequency:** hook per prompt; `/reflect` manual, reminder after a git commit and at session start; README suggests `/reflect-skills --days 30` monthly.
- **Measures / reverts:** no effect measurement. **Known failures, measured by the author** (`BACKLOG.md` item 1, census 2026-09-19 of 102 captured learnings on one heavy user's machine): 55 one-off redirects, 13 "actually, <redirect>", 20 already rejected by the "no need" lane, **about 16 reusable rules, so roughly 20%** of the queue is worth keeping; the discriminator is recurrence ("`use unipile mcp` appears four times ... never reached a CLAUDE.md, so the user kept retyping it"), and a mostly-noise queue "trains people to stop running /reflect". 332 tests.
- **Evidence:** that census; 1,914 stars; no before/after on behaviour.

### 3.6 Bitwarden `retrospecting`, and gstack `/retro`

- Bitwarden (`bitwarden/ai-plugins/plugins/claude-retrospective/skills/retrospecting`): per-session report. Reads git history, Claude session logs (via an `extracting-session-data` skill, size-aware), project files and **user answers to 2-10 questions**; Quick (<10 commits), Standard, Comprehensive depth; saves reports to `.claude/skills/retrospecting/reports/`. Signals: tool success rate, rework rate, completion rate, "friction points". No verifier, no change mechanism beyond the report, no measurement stated. Evidence: skill text only (SKILL.md read from raw GitHub).
- gstack `/retro` (`retro/SKILL.md.tmpl`, Garry Tan): reads **git** (commits, SLOC, sessions defined by 45-minute commit gaps, hotspots, streaks), not agent transcripts. Weekly default window, `/retro compare`, `/retro global`. Distinctive: saved snapshots `.context/retros/*.json` carry `recommendations`, and the next retro scores each prior recommendation `addressed`, `partial` or `open` against that window's commits ("2 of 3 prior recommendations addressed", `SKILL.md.tmpl:368-372`). That is a one-week effect check by an LLM against git evidence. `/learn` manages `learnings.jsonl` with confidence 1-10 and prunes STALE (path gone) and CONFLICT entries only on user confirmation.

### 3.7 Factory.ai "Signals" (Droid), 2026-01-23

Source: factory.ai/news/factory-signals (doc, vendor). No code.
- **Reads:** all Factory sessions from the previous 24 hours with at least 30 agentic steps, from BigQuery, analysed by GPT-5.2 through the OpenAI Batch API; backend error logs from the same window. Analysts never see raw conversations; output is abstracted facets and citations.
- **Signals:** friction types shown in the post (seven example indicators): Error Events ("model errors, tool failures, timeouts"), Repeated Rephrasing ("3 or more consecutive restating messages"), Escalation Tone ("broken", "why isn't", "frustrating"), Platform Confusion, Abandoned Tool Flow (tool calls rejected or cancelled), Backtracking ("undo", "revert", deleting code), Context Churn (add/remove same file repeatedly). Delight signals too. The facet and friction schema itself evolves: embeddings of session summaries are clustered, and the LLM names new categories (Context Churn, "branch switches", "learning moments", "specification drift" came out of this).
- **Verification:** thresholds on pattern frequency across enough distinct sessions; severity per moment. No per-finding second model is described.
- **Change and approver:** when a pattern crosses a threshold a Linear ticket is filed, Droid picks it up, implements the fix, reviews its own PR; "A human still approves the PR before merge". The change is product code and behaviour (timeout handling, output truncation, proactive clarification), not prompts or skills.
- **Frequency:** daily batch, token-budgeted, thousands of sessions per day.
- **Measures / reverts:** yes, by metric over time and release: friction is tracked after each CLI release ("a release that changed how file context was assembled correlated with a spike in context churn"; a change for ambiguous requests dropped the "repeated rephrasing" rate "by thirty percent within forty-eight hours"). Reverts: not stated.
- **Known failures / caveats:** none stated. The interactive widget shows 58% of a random sample with friction, while the example daily Slack report shows 1,946 sessions analysed and 27% with friction; the post does not reconcile them.
- **Evidence:** vendor numbers: "73% issues auto-resolved", "<4h avg time to fix", "rephrase 3 times, roughly 40% chance of a fourth". Independent check: not found.

### 3.8 Replit "Telescope" and the self-improvement loop, 2026

Source: replit.com/blog/evaluating-and-improving-agent-at-scale (doc, vendor). No code.
- **Reads:** production traces (user messages, visible agent replies, tool calls, errors, metadata); logs; A/B test results; ViBench scores.
- **Signals:** Telescope summarises failure trajectories, embeds the summaries, and uses density-based clustering to form emergent issue groups, plus facets; new sessions are classified into clusters as the distribution moves. Whether "a mitigation is shrinking the intended cluster" is the tracked quantity.
- **Verification:** each loop pass "reads production logs, trace clusters, and recent failures to find a hypothesis", builds a candidate, opens a **draft PR with the reasoning attached**, measures it against ViBench, A/B results, trajectory data and recent baselines, and "recommends whether to ship, iterate, or drop it". Regression test added per fix.
- **Change and approver:** prompt edits, skill proposals, tool fixes, harness changes. "Engineers review the evidence, approve" ; humans keep hypothesis selection (which clusters get the "overnight budget") and launch approval.
- **Frequency:** continuous / overnight runs. **Measures / reverts:** A/B tests after shipping; each run records what it tried and failed so later runs avoid dead ends. Reverts: not stated.
- **Evidence:** one concrete case (a cold-start environment-setup cluster, patch shipped same day, "sentiment recovered"); no aggregate numbers. The craftwork retro README cites this post as its model.

### 3.9 Arize "software factory that tests its own prompts" (agent-gate verdicts as labels)

Source: arize.com blog (doc, one author's small factory; reads as a worked experiment, not a product claim).
- **Reads:** the factory's own verdicts: three reviewer agents' approve/changes, the human review gate's `/ship` or `/changes` on the same PR, CI results, later reverts; a harvester script writes them onto each issue's trace.
- **Signals:** per reviewer, **Miss** (reviewer approved, gate asked for changes or PR reverted later) and **False alarm** (reviewer asked for changes, gate shipped); kept as separate counts because "a single agreement score would hide which problem you have". Router scored by two recorded facts: where it sent the PR vs what the gate did (Correct / Unnecessary review). Only the gate's **first** verdict counts.
- **Verification:** LLM-as-judge "miss judges" run per PR, each finding has a single owning lane (the first judge blamed the wrong reviewer for an SSRF bug until that rule was added). A judge prompt candidate was itself tested on the same 19 PRs: it agreed with the gate on 13 against 14 for the old one and was not promoted. Candidate reviewer prompts run on a dataset of 19 PRs pinned to the commit the reviewers first saw, with a **promotion gate**: "fewer misses than the current one and no more false alarms"; Opus is stochastic, so 3 runs per prompt.
- **Change and approver:** a reviewer prompt in Prompt Hub; production label moves on a passed gate, no redeploy.
- **Measures / reverts:** yes. First candidate, written from intuition ("Follow the data to where it's used"), "made no difference at all" (still missed #34 and #38, because the reviewer had noticed the gap and waved it through, a calibration problem). Second candidate, built by an optimizer reading the judges' explanations: old prompt missed 2, 3, 2 PRs across three runs and #34 and #38 every time; new prompt missed none in 3 runs, no false alarms.
- **Known failures (author's own):** same 19 PRs used to find and to test the fix, "an in-sample result"; a planted-bug test (8 PRs, 5 clean controls) was caught by both prompts, so it could not show improvement; the gate itself erred twice in a third batch (#42, #46), so "audit a sample of gate verdicts regularly".
- **Evidence:** N = 19 PRs, 3 runs. Independent check: none.

### 3.10 Arize "Prompt Learning" applied to Claude Code (CLAUDE.md optimisation), 2025-11

Source: arize.com/blog/claude-md-best-practices-learned-from-optimizing-claude-code-with-prompt-learning (doc; code linked from the post).
- **Reads:** not user sessions: SWE-bench Lite issues. Claude Code (Sonnet 4.5) is run on training issues, `git diff` extracted, SWE-bench unit tests give pass/fail, and an LLM evaluator writes feedback ("Was the solution right/wrong at a conceptual level? Why did those tests pass/fail? Why did Claude Code take this approach, instead of the right one?").
- **Signals:** test pass/fail plus LLM explanation per rollout; claim: richer than scalar reward.
- **Verification:** held-out test set at each iteration. Two splits: by repository (6 train repos, 6 test repos) and within Django (114 issues split by timestamp). Loop repeats until plateau, max or cost cap.
- **Change and approver:** the rules in `CLAUDE.md` or `--append-system-prompt`; a meta-prompt generates them. Approver in the experiment: none stated.
- **Measures / reverts:** test accuracy per split: **+5.19%** by-repo, **+10.87%** in-repo. Event pages and talks give 40% (Claude Code) and 30% (Cline) starting resolution on a 150-example evaluation and "up to 11%" (snippet only); the earlier Cline post claims 10-15%.
- **Known failures:** not stated. In-repo gain is "overfitting" on purpose. **Evidence:** vendor benchmark; no named adopter.

### 3.11 gepa-ai "gskill" (GEPA for repository skills), 2026-02-18

Sources: gepa-ai.github.io blog, ACM abstract (snippets), repo `gepa/src/gepa/gskill` and `src/gepa/oa/` (the latter read: a Claude Code CLI proposer that runs `claude --print` in a bubblewrap jail to propose candidate text from a reflective dataset).
- **Reads:** synthetic tasks generated per repo by SWE-smith with verifiers, not real sessions.
- **Signals:** pass/fail of verifiable tasks plus LLM-generated feedback on failure traces; GEPA reflects on traces ("reads full execution traces to understand why things failed").
- **Verification:** the evolutionary loop accepts a candidate only if its score on the training tasks improves (Pareto selection across candidates); learned on Mini-SWE-Agent with GPT-5-mini, then tested on Claude Code.
- **Change:** a skill file per repository. Approver: user adopts it.
- **Frequency:** a run per repository. **Measures:** resolve rate. On bleve, Claude Code with Haiku 4.5: 79.3% to 100%, duration 173 s to 130 s; Sonnet 4.5: 100%, 285 s to 150 s; Jinja Haiku 4.5: 93.9% to 98.5%; "up to 4x" on repositories where the base agent struggles (blog and abstract, snippets). Task counts and the train/test relation were not read.
- **Evidence:** vendor and authors' benchmark, peer-reviewed venue listed (ACM CAIS 2026 demo). 7,229 stars (GEPA overall).

### 3.12 NousResearch/hermes-agent-self-evolution (separate from the Hermes loop in the earlier report)

- **Reads:** with `--eval-source sessiondb`: Claude Code `~/.claude/history.jsonl` (**user inputs only**, no assistant text or tool results), GitHub Copilot `events.jsonl`, Hermes sessions (`evolution/core/external_importers.py`). A regex drops anything matching key formats, env var names, `password=`, `token=`. Default `--eval-source synthetic`: an LLM writes (task, expected_behavior) pairs from the skill text.
- **Signals:** `RelevanceFilter`: a cheap heuristic pre-filter, then an LLM scores relevance to the skill and writes the expected-behaviour rubric (`relevant`, `expected_behavior`, `difficulty`, `category`). Fitness (`fitness.py`): `0.5 x correctness + 0.3 x procedure_following + 0.2 x conciseness - length_penalty` by an LLM judge.
- **Verification:** DSPy GEPA (optimizer model default `openai/gpt-4.1`, 10 iterations) falling back to MIPROv2; constraint gates in `constraints.py`: full test suite, skill size <= 15,000 chars, growth <= 20% over baseline (`config.py:29-32`), non-empty and structure. The README also lists "Semantic preservation" and "Caching compatibility"; I found no "semantic" check in `constraints.py` or `evolve_skill.py`.
- **Change and approver:** PR against hermes-agent, "never direct commit". Only skill files are implemented (phase 1); tool descriptions, prompt sections, code and "continuous improvement loop" are marked planned.
- **Frequency:** on demand ("~$2-10 per optimization run").
- **Measures:** `reports/phase1_validation_report.pdf` (2026-03-09): arxiv skill, MiniMax M2.5, **BootstrapFewShot not GEPA**, 3 training and 2 held-out examples, one round under 60 s, fitness = keyword overlap `0.3 + 0.7 x |expected ∩ output| / |expected|`. Result 0.408 to 0.569 (+39.5%) on the first held-out example, 0.374 to 0.374 on the second, average +20.7%.
- **Known failures / evidence:** the headline figure rests on one example with a keyword-overlap proxy; the report says the heuristic scorer was used "to minimize API costs". 5,619 stars.

### 3.13 Letta "Skill Learning" (Letta Code `/skill`), 2025-12-02

Source: letta.com/blog/skill-learning (doc, vendor).
- **Reads:** an agent's trajectory per task plus, optionally, the verifier's textual feedback (test logs).
- **Signals:** a reflection step that "evaluates whether the agent solved the task, assesses the logical soundness of its reasoning, verifies that all steps are justified and edge cases are handled, and identifies any repetitive patterns or actions that could be abstracted".
- **Verification:** none on the generated skill beyond measuring it afterwards; creation uses Anthropic's `skill-creator`.
- **Change:** a skill (`.md`, "managed by git"). Approver: the user triggers `/skill` after interacting; automatic approval not described.
- **Frequency:** user-triggered.
- **Measures:** Terminal-Bench 2.0, 89 tasks, Sonnet 4.5: baseline vs skills from trajectory only vs skills from trajectory + feedback. +21.1% relative (9 points absolute), cost -15.7%, tool calls -10.4%; with feedback +36.8% relative (15.7 absolute). The post does not describe a held-out split: the baseline trajectories come from the same 89 tasks the skills are then evaluated on (my reading; not stated).
- **Known failures:** the post cites its own RecoveryBench finding that an agent's performance degrades when previous errors sit in context. A third-party note (secondary) warns of brittle task-specific skills. **Evidence:** vendor benchmark.

### 3.14 ACE, Agentic Context Engineering (Stanford, SambaNova; arXiv 2510.04618, ICLR 2026)

- **Reads:** agent trajectories with execution feedback (ground-truth labels optional: the repo has a `CURATOR_PROMPT` with ground truth and a `CURATOR_PROMPT_NO_GT`).
- **Signals:** the Reflector prompt (`ace/prompts/reflector.py`) outputs `error_identification`, `root_cause_analysis`, and a `bullet_tags` list tagging each playbook bullet the generator used as `helpful`, `harmful` or `neutral`.
- **Verification:** structure rather than a verifier: the Curator emits delta `operations` (in the released prompt only `ADD`; "Do NOT regenerate the entire playbook"), merged by deterministic code with de-duplication and pruning; bullets carry `helpful=N harmful=M` counters updated from the Reflector's tags (`playbook_utils.py`). Designed against "context collapse" (the paper's case: a context of 18,282 tokens at 66.7% accuracy collapsed to 122 tokens at 57.1%; secondary).
- **Change and approver:** a playbook of bullets as the agent's context, offline (system prompt) or online (memory). No human step.
- **Frequency:** per batch or per sample in the loop. **Measures:** yes, on benchmarks: +10.6% on AppWorld agent tasks and +8.6% on finance (FiNER, XBRL), matching the top production agent on the AppWorld leaderboard average with a smaller open model; -82.3% latency and -75.1% rollouts vs GEPA offline. Reverts: counters let harmful bullets be pruned; no rollback of whole versions.
- **Not about coding agents:** AppWorld is an API-using agent benchmark. **Evidence:** paper plus code; 1,417 stars.

### 3.15 OpenAI cookbook "Self-Evolving Agents" (`autonomous_agent_retraining.ipynb`)

- **Reads:** agent outputs for a regulatory-document summarisation task, graded by humans (OpenAI Evals UI) or an LLM judge.
- **Signals:** four graders with pass thresholds: chemical-name preservation 0.8, summary length 0.85, cosine similarity 0.85, LLM judge 0.85.
- **Verification:** a metaprompt agent rewrites the prompt; each candidate is re-evaluated; **at most 3 retries** (`MAX_OPTIMIZATION_RETRIES = 3`); "lenient" pass = 75% of graders pass or average >= 0.85; the best candidate is chosen by aggregate score.
- **Change:** a prompt version in a `VersionedPrompt` with eval metadata and `revert_to_version`. The notebook states a real deployment would need "guardrails for optimization attempts and an alert [that] notifies a human".
- **Measures / reverts:** yes, in the toy example; revert path exists. **Evidence:** teaching notebook, one example, no coding agent.

### 3.16 Cursor Bugbot "learned rules"

Source: cursor.com/blog/bugbot-learning (doc, vendor, code-review agent rather than coding agent).
- **Reads:** per pull request: reactions to Bugbot comments (a downvote), replies explaining what was wrong, and human reviewers' comments that flag what Bugbot missed.
- **Verification:** "candidate rules" are tracked against incoming PRs; "as signal accumulates, Bugbot can promote a candidate rule to active"; an active rule with "consistent negative signal" is disabled. Thresholds: not stated.
- **Change and approver:** rules (extra instructions) in the Cursor dashboard, editable or deletable in the UI, enabled per repository by opt-in.
- **Frequency:** continuous. **Measures:** resolution rate (comment addressed by merge, judged by an LLM) 52% at launch (July 2025) to 78.13% on 50,310 PRs in the vendor's own comparison with five other products; the post does not separate the learned-rules contribution from other improvements, which came from "offline experiments". 110,000+ repos enabled learning, 44,000+ rules.
- **Evidence:** vendor; independent check not found.

### 3.17 Anthropic: tool-improvement loop, `skill-creator`, and the April 2026 quality postmortem

- **"Writing effective tools for agents"** (anthropic.com/engineering/writing-tools-for-agents, doc): generate evaluation tasks with Claude Code, run them, "concatenate the transcripts from your evaluation agents and paste them into Claude Code", which "is an expert at analyzing transcripts and refactoring lots of tools all at once"; held-out test sets so as "not [to] overfit to our 'training' evaluations" (internal Slack and Asana tools; figures were images, numbers not read). Cites tool-description refinements as the cause of a SWE-bench Verified record for Claude Sonnet 3.5.
- **`skill-creator` plugin** (`claude-plugins-official/.../skill-creator`, code): for each test prompt spawns with-skill and baseline subagents in one turn (baseline = no skill, or a snapshot of the old version), grader, analyzer and comparator agents (`agents/*.md`), `aggregate_benchmark.py`, an HTML reviewer that shows previous iteration and feedback, an `iteration-N/` workspace; description optimisation (`scripts/run_loop.py`) splits queries 60% train / 40% held-out, runs each query 3 times. Input is authored test prompts and user review, not session history. Human decides each iteration.
- **"An update on Claude Code quality reports"** (anthropic.com/engineering/april-23-postmortem, doc): three changes caused broad degradation; one was a system-prompt instruction added April 16 to reduce verbosity that "hurt coding quality and was reverted on April 20". Before shipping, "multiple weeks of internal testing and no regressions in the set of evaluations we ran". Afterwards "ablations (removing lines from the system prompt ...) using a broader set of evaluations. One of these evaluations showed a 3% drop for both Opus 4.6 and 4.7." The reasoning-effort and thinking-clearing changes "neither our internal usage nor evals initially reproduced". Stated corrections: "a broad suite of per-model evals for every system prompt change", continued per-line ablations, new tooling "to make prompt changes easier to review and audit", model-specific changes gated by guidance in CLAUDE.md. Back-testing Code Review against the offending PRs: Opus 4.7 found the bug when given the repositories for context, Opus 4.6 did not.

### 3.18 SkillsBench (arXiv 2602.12670) and Docent (Transluce)

- SkillsBench (measurement of skills, not a loop; abstract fetched): latest version reports 87 tasks across 8 domains, curated Skills raise the average pass rate from 33.9% to 50.5% (+16.6 points) over 18 model-harness configurations, "Focused Skills with at most three modules outperform larger or exhaustive bundles". An earlier version summarised by a search snippet (86 tasks, 7 configurations, +16.2 points) also reported that self-generated Skills "provide no benefit on average"; the current abstract I fetched does not mention self-generated skills, so that claim is unconfirmed for the latest version.
- Docent (`TransluceAI/docent`, doc): "tools to summarize, cluster, and search over agent transcripts"; ingest by tracing, Inspect evals or SDK; analysis and hypothesis forming only, no change mechanism. Used by Transluce in published investigations of benchmarks and o3 truthfulness.

### 3.19 Read only as a snippet or partly

- `engineered.at/articles/self-improving-claude-md-files`: AI-summary text only: scheduled analysis of Claude Code and Codex JSONL logs through a search CLI, "a few seconds ... versus a few minutes without it".
- dev.to "Using Claude Code to Post-Mortem Its Own Mistakes": one author, manual: parallel agents read session logs and git history (41 user messages, at least 7 mid-execution redirections, 5 "stop and simplify" requests in one session), cross-repo check, categorise redirections, corrections, rejections, "why does this exist?" questions, then concrete rules into global CLAUDE.md; "They're untested".
- Not opened: sethdford `mine-transcripts` (search snippet: writes proposed diffs for human review, 7-day run on a heavy user "$0.50-$2.00 with Haiku", warns against mining right after a CLAUDE.md edit), JHostalek `intern`, stevekinney `session-log-auditor`, `rivus` "Accumulating Wisdom" (page is JavaScript-only; snippet: mine tool-fail-then-success sequences, test proposed principles against held-out failures, 70%+ coverage treated as strong), paulrberg `agents-introspection`, claudeissues #60234 (failure patterns transmitting between instances through transcript reading).

## 4. Facts that recur across the sources (no ranking)

- **Where a change lands:** human-approved diff (craftwork retro, netresearch, claude-reflect, claude-doctor prints only, Hermes evolution PR, Factory PR, Replit draft PR, auto-optimize user-confirmed evals) versus written without a step (ECC instincts, Auto-Dev memory notes, ACE playbook, Hermes memory in the earlier report, Letta skill by the agent after `/skill`).
- **Cheap bulk stage then a stronger or independent check:** Factory (batch judge, then threshold), Engine in the earlier report, craftwork (scanner then one verification subagent per pattern), netresearch (script pre-pass, LLM classification), Hermes-evolution (heuristic filter then LLM relevance). Detection-only stage with no downstream check: ECC observer, claude-doctor.
- **Evidence kinds for "the change helped":** (a) benchmark with ground-truth tests on synthetic or public tasks (Arize Prompt Learning, gskill, Letta, ACE, Hermes evolution, auto-optimize, skill-creator); (b) production outcome labels (Cursor Bugbot merge outcome, Arize factory gate verdict, netresearch layer D revert/CI/PR outcomes, Factory friction rate by release, Replit A/B); (c) none (ECC instincts, claude-doctor, claude-reflect, craftwork today, Bitwarden, dev.to). gstack `/retro` is a weekly LLM check of the previous recommendations against commits.
- **Reported failures of the write-only pattern:** Coach 1011 pending / 0 approved / 0 rejected; claude-reflect queue about 20% reusable; ECC skill-health dashboard showing 0 runs because nothing wrote the log; craftwork scanner v1 recall 4%; ECC `deriveOutcome` counts a non-erroring Skill call as success.
- **Reported failures of an unmeasured prompt change:** Anthropic's April verbosity instruction (passed internal evals, 3% drop under a broader suite, reverted after 4 days); Arize intuition-written reviewer prompt ("no difference at all").
- **Recurrence as the filter:** netresearch C1/C6, claude-reflect backlog, craftwork ">= 2 independent occurrences", ECC 3+ observations, Factory threshold across sessions, ACE helpful/harmful counters, Cursor "signal accumulates".
- **Chronology check of a written rule against later failures:** craftwork (`git blame` of the rule vs evidence timestamps), netresearch C6 (rule exists, signal fires >= 3x) and C4 (skill update, same bug afterward). Not found in any other source.

## 5. Not found

- A named external team that runs a weekly transcript review of a coding agent with a stronger-model verifier per flag and a one-week effect check: not found. Closest in structure: netresearch (monthly outcome mode), Factory (daily, metric by release), Replit (continuous, A/B).
- Independent evaluation of any vendor number above (Factory, Replit, Letta, Cursor, Arize, gskill): not found.
- Official Anthropic documentation of `/insights` internals: not read; only third-party reverse-engineering (two sources, conflicting on model and session cap).
