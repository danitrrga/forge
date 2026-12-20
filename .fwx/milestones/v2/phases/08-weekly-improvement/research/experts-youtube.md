# What expert practitioners say on YouTube about improving an agentic coding setup from its own usage

Research date 2026-11-01. Written for the owner's weekly improvement loop (`discuss.md` sections 1, 2.3, 2.5). What the repo already knows (Hermes code, Compound Engineering code, LangSmith Engine docs, Factory Signals blog, Replit, Arize, Cursor Bugbot, skill-creator, the April postmortem) is in `self-improvement.md` and `self-improvement-2.md` and is not repeated; where a video adds to one of those, it says so.

## 0. How the videos were read, and the limits

- Search: `yt-dlp ytsearch` over about 30 queries (metadata only, no video downloaded). About 150 candidates; 21 transcripts consulted.
- `yt-dlp --write-auto-sub` returned HTTP 429 on the subtitle endpoint (waited and retried with backoff for about 10 minutes, then gave up). Transcripts were read instead through youtubetotranscript.com via Firecrawl:
  - Boris Cherny (YC): the full transcript read as text.
  - All other videos: Firecrawl's `query` format, which runs a question over the full transcript and returns an answer with quotes. These are targeted extractions, not a read-through. Quotes below are what the extraction returned from the auto-captions; auto-captions garble names (they wrote "Fable" and "Cloud" for Claude models/Claude). Where an extraction found nothing, it says so here and is not guessed at.
- Not verified independently: any number a speaker states about their own product.
- Today is 2026-11-01. Models mentioned in the talks: Opus 5 (Boris says it shipped "yesterday" in the YC talk uploaded 2026-07-27) and its predecessors. "Outdated?" below is judged against that.

## 1. Videos kept, newest first

### 1.1 Harrison Chase, "How to Build Agents That Improve Over Time: Model, Harness, Context" (LangChain, Interrupt London)

- URL: https://www.youtube.com/watch?v=xy_7SzwsIjM . Date: 2026-10-27. 20 min.
- Expert: co-founder and CEO of LangChain, vendor of LangSmith (the product Engine belongs to). Counts for breadth of customer experience; discount for pitch.
- Mechanism: splits an agent into model, harness, context. Harness improvement = LangSmith Engine, an agent that "runs over traces, monitors them, clusters them into different issues, and then tries to propose fixes, put up a PR, add tests, add eval data points". Context improvement = look at traces, find gaps, change memory or docs (Hex "Review Agent" example; OpenWiki reads Codex and Claude Code traces "and see what it struggles with").
- Who approves: "You'll probably want a human in the loop for this, because this will be changing core code of the agent, or core instructions of the agent that will usually propagate to all users."
- Evidence: none shown ("Numbers: none provided in the transcript"). Admits full automation is "maybe the North Star or the Holy Grail. And I don't think we're there right now by any stretch of the imagination." "We don't have a universal judge for correctness."
- Claim worth keeping: "evals are the new PRD", because edge cases of AI behaviour are best described as eval cases; and building evals is "really, really hard", "not really a silver bullet", domain-specific in both data and evaluators.
- Supports: human-approved proposals; traces as input; clustering into issues. Contradicts nothing. Adds nothing mechanistic beyond `self-improvement.md` section 3.
- Hype filter: sales pitch (Fine-Tuning, Engine, SmithDB, OpenWiki). Outdated? No, but thin.

### 1.2 Will Brown, "The Boring Version of Continual Learning" (LangChain)

- URL: https://www.youtube.com/watch?v=StDAmjuQOE4 . Date: 2026-10-23. 21 min.
- Expert: Prime Intellect researcher known for open-source RL tooling (`verifiers`); not a vendor of an agent-improvement product in this talk.
- Mechanism: continual learning is "software development life cycles for models": specs, versioning, releases, rollbacks. The feedback stream is user behaviour ("how often are people retrying the same thing"), and a user complaint becomes "a new feature idea... a new capability... a new regression test". Evals should "capture the vibe check"; the vibe check alone does not scale but "is a very useful iterative process to uncover what the eval should be". Cheap levers first: harness optimisation loops over skills and model choice; training only later.
- Evidence: none shown. Self-admitted: "we don't really eval it beyond this sort of vibe check"; "there's not a silver bullet".
- Supports: the owner's own corrections as the strongest signal ("how often do you feel like you have to yell at the system"); complaint to regression test, which matches the owner's `bench-capture` idea.
- Outdated? No (nine days old). Hype filter: low claims, no numbers.

### 1.3 Ben Holmes (Warp), "How to build self-improving agents (full walkthrough)"

- URL: https://www.youtube.com/watch?v=FqafKuH8F3k . Date: 2026-10-13. 61 min.
- Expert: Warp engineer building the agent product; the demo works on Warp's own agent skills with open-source "Skill Doctor". Vendor, but the mechanism is concrete and transferable.
- Mechanism, step by step:
  1. Raw transcripts "regardless of whatever agent that you use".
  2. Scorers: a lighter model grades each conversation on named criteria (verbosity, task compliance "is it following the rules or the guidelines", efficiency of tool calls, code quality "is it something we would want to merge on first pass", redundant tests). Rubrics are YAML with conditions and a bail-out for insufficient evidence.
  3. Filter to pass/fail. "The passing ones are safe to ignore."
  4. A single stronger self-improvement agent receives the failing conversations with the reason each is flagged, can open the full transcript, and edits skills, AGENTS.md or CLAUDE.md.
  5. It opens a PR citing the failed runs. A maintainer and a code-review agent review it.
  6. Progress is tracked by the same scorers on a dashboard, with several scoring models "removing the noise that you may get from a single model system".
- Numbers shown: scoring costs about $0.20 per conversation, analysis $0.10-0.20, total under $0.50.
- Key limit, stated by him: the agent's instinct "is to treat it like the Constitution. Nothing can be rewritten. Everything is an addendum." The prompt tells it to "prefer replacing existing guidance over appending another paragraph".
- Supports: cheap bulk model then stronger agent (The owner's Haiku then Sonnet/Opus), human-approved PR, same metric before and after. Contradicts nothing.
- New: instruct the improvement agent to rewrite or delete, not append. The owner's design does not say this.
- Not shown: any before/after effect of a merged PR (the "measuring progress" chapter was a dashboard walkthrough, not a result).
- Outdated? No. Hype filter: pitch for Warp Factories at the end.

### 1.4 Hamel Husain, "Can Claude Build Your Evals?" (with Isaac Flath)

- URL: https://www.youtube.com/watch?v=5ykulgyB8kk . Date: 2026-10-13. 48 min.
- Expert: independent ML engineer and the best-known evals teacher; 12-part series, a large public body of error-analysis material. Sells a paid cohort (disclosed in every description).
- What it is: a critical test of Anthropic's new build-evals skill on 100 real traces from an apartment-leasing assistant he has studied for over a year. The skill samples from production transcripts, then bug reports, then 5-10 hand-written cases, then synthesised cases; proposes the cheapest grader (code before LLM judge); pauses for approval.
- Verdict as extracted: "Fail". It found real issues (users repeatedly asking to be transferred, hidden date errors, missing rescheduling tools) but showed traces as a markdown file, forced high-friction labelling, mixed several error types into one eval, and "we're already going down and focusing on one particular issue without actually having any idea if this issue is the important issue to be working on". Its design "nudges you in a bad direction".
- Supports directly: the owner's rule that the analytics come first and rank by importance before anything is proposed. Warns against letting the agent pick the case and the issue.
- Outdated? No.

### 1.5 Geoffrey Huntley, in "State of Agentic Coding #11" (Armin Ronacher's channel)

- URL: https://www.youtube.com/watch?v=HDdbU10r7Js . Date: 2026-10-16. 97 min. Extraction found one relevant passage only.
- Expert: creator of the Ralph loop; Armin Ronacher (Flask) hosts.
- Quote: "your agents MD and a lot of your skills that you use should be deleted after every model release, you know, I mean, or like every couple of months... There's so much that we carry and we think of best practice even today... we need to actually think about what can we use to delete."
- Evidence: opinion, no data. Same direction as Boris Cherny (1.12) and Thariq (1.8). Armin's and Ben's responses were not returned.
- Outdated? No, it is the newest statement of the "delete on model change" view.

### 1.6 Dexter Horthy (HumanLayer), "Fighting Code Slop: The State of Software Factories" / Slop Bench

- URL: https://www.youtube.com/watch?v=ix1qQK1IvmA . Date: 2026-10-07. 16 min.
- Expert: founder of HumanLayer, author of "12-Factor Agents" and the research-plan-implement workflow; building coding agents for large codebases.
- Evidence: Slop Bench (University of Wisconsin lab) discloses a task in stages so the model keeps adding features; "GPT-5.5 was the best model on the market. It got a 14.8%." Claim: models got good at solving problems in 2026 but "I don't think they got very good at improving code base quality"; "maintainability has no fast oracle... we don't find out that the code was ugly until 2 months later".
- Mechanism he recommends: plan first, give the agent a browser and curl for back-pressure, feed user feedback into the factory, "compound over time, learn from past sessions... analyze the sessions of your team, figure out what they're struggling with". Cites a public catalogue of about 100 anti-slop rules for TypeScript. Loops = forward pressure (what triggers work) plus back pressure (feedback while working).
- Supports the owner's weak points 3 (oversizing), 6 (green but wrong), 10 (junk in the repo): gates pass while quality drifts, and nothing detects it for weeks. Supports the low weight the owner gives to "what happened to the work".
- Contradicts, mildly: the 100-rule catalogue is the rule-heavy style the owner wants to avoid; the same speaker's March talk (1.18) says too many instructions backfire.
- Outdated? No. Hype filter: benchmark figure is quoted from a third party, method not shown.

### 1.7 Tereza Tizkova (Factory), "What It Actually Takes to Build a Software Factory"

- URL: https://www.youtube.com/watch?v=vGCJ7diEtrw . Date: 2026-09-27. 23 min.
- Expert status weak: a product presentation by a Factory team member, no engineering detail on the improvement loop. Kept only for two items: validation takes "even 40%" of a 16-hour customer mission; and "if your codebase is not ready... adopting a software factory can actually make you end up worse". The extraction found nothing on how failures feed back into rules or skills, nor on pruning.
- Outdated? No. Hype filter: sales pitch ("run even a year or more years without the human in the loop"; routing "save 25%").

### 1.8 Thariq Shihipar (Anthropic), "The Future of Claude Code: Mods, Mutable Software, & Multiplayer Agents" (Latent Space, Claude Code's "bitter lesson")

- URL: https://www.youtube.com/watch?v=IZAlq-V19U8 . Date: 2026-09-29. 94 min.
- Expert: Claude Code team at Anthropic.
- Extracted points: "right now it might be better to start a new project without a CLAUDE.md... I do think in the limit CLAUDE.md goes away"; "if you keep a running log of failure modes, they will probably over-constrain Claude"; "maybe if you see very repeated failure modes, you add them to your CLAUDE.md. But this changes per model". Skill evals now exist as a plugin ("now you can eval if a skill is better"). The team reads Terminal-Bench transcripts (about 70 problems) to see failure modes, and dogfoods.
- The extraction found no schedule and no named approver.
- Supports: the owner's rule that a rejection does not become a rule automatically; recurrence as the filter. Challenges the idea of a growing library of operating principles unless each one is tied to a failure that repeats on the current model.
- Outdated? No. Hype filter: statements of opinion from the vendor of the model; incentive to say prompts matter less.

### 1.9 "How the Claude Code team uses Claude Code" (Claude channel; Boris, Sid, Robert)

- URL: https://www.youtube.com/watch?v=S-sYlFiGFv8 . Date: 2026-09-02. 22 min. The first extraction attempt returned nothing; the second returned the summary below.
- Relevant: "as models improve, outdated features are dropped" from the harness; a daily routine where an agent "looks at feedback, buckets items by importance, and fixes items it has high confidence in"; an adversarial review that examines each bug "from three different opinions or perspectives and see if the bug is actually real" (cheap fan-out, then a skeptic, the same shape as the owner's Haiku then Sonnet); "70 to 80% of my work happens on Claude Tag"; heavy emphasis on verification (PR with screenshots).
- Evidence: anecdotes. No evals of the practices.
- Outdated? No. Low density for the weekly loop; kept for the three-perspective skeptic.

### 1.10 Kieran Klaassen (Every/Cora): "The Era of Compound Engineering" (AI Engineer) and Every, "Compound Engineering Now Works Better in a Multi-Model World"

- URLs: https://www.youtube.com/watch?v=_ehJyfHg1Vk (2026-08-20, 21 min) and https://www.youtube.com/watch?v=9exWJmbKeMo (2026-07-23, 56 min).
- Expert: Kieran leads Cora at Every and wrote the Compound Engineering plugin (the 25.8k-star plugin in `self-improvement.md`). Cora is a product used by many people, so his workflow is under real load.
- Mechanism (August talk): "document the thinking, not the code", stored in the repo as solution documents; the next brainstorm pulls them in. Rule of thumb: "50% should go into creating the feature, 50% of the time should go to teaching the system for anything that it did wrong." Storing everything in CLAUDE.md "became too large".
- Mechanism (July video), the part new relative to the code read earlier: a scheduled "compound refresh" runs weekly in his repo and commits a cleanup that "will delete docs that are no longer valid, update links and also combine documents when they should be combined". "My goal always is to delete as much as possible... the providers will do this for us." A skill he added was removed a month later ("this actually isn't even necessary"); "if no one uses it in two months, we'll just remove it". He merged two document types into one plan three weeks before. Multi-model panel: "more than half the time probably Claude will say I completely missed something... another model pointed this out".
- Extraction found no verification step for a learning before it is saved, and no approver beyond the engineer.
- Supports: weekly cadence; pruning as a first-class step of the loop (The owner's "consolidate one week later" covers effect but not staleness of old learnings); delete as the default.
- Outdated? No. Hype filter: "haven't written a single line of code this year" is a personal claim; the tool is his own product.

### 1.11 Abhay Singhal (Factory), "Recursively Self-Improving Agents as Autonomous Software Engineering" (AI Council lightning talk)

- URL: https://www.youtube.com/watch?v=m0VyJ4v-jrA . Date: 2026-06-18. 16 min.
- Expert: member of technical staff at Factory (Droid). Vendor; but the most detailed first-hand loop found. Extends the Factory Signals blog in `self-improvement-2.md` section 3.7 (January) by five months.
- Mechanism: input is the online evaluation system "Signals" (telemetry, session logs). A daily batch of LLM judges reads sessions (user messages, tool calls, tone escalation) and writes three structured findings per session (friction, delight, facets). Aggregation across sessions so that no single session decides: patterns surface "once there's enough distinct sessions to pass a threshold". Triage: Droids with a signal-analysis skill act as "its own data scientist", dedupe against open tickets, PRs and existing work. Output: tickets, PRs, regression tests, taxonomy additions. Check after shipping: "monitor with signals as well and ensure that the fix actually worked"; example "a 30% drop over two days in a very high severity repeated rephrasing friction pattern".
- Examples found: tools timing out and being re-called; branch switches correlate with worse outcomes; context churn leads to abandonment; a user escalating tone three times because the agent assumed instead of asking (this maps to the owner's weak points 1, 15, 16).
- Approval: "over 70% of these can be automergible" through a QA and review suite, "the only place we found where human action is still needed and extremely important is to approve PRs and... take ownership over code changes".
- Admitted limits: "an agent should not be validating its own work as it's biased by its implementation. When it writes a test, it will not write tests to catch what it's supposed to be doing. Rather, it writes tests to confirm the code it's already written." The headroom is in "open-ended subtle cases" hard to diagnose or reproduce. "Agents tend to be quite verbose when tuning prompts, whereas we ourselves have found that less is often more."
- Scope difference: Factory's fixes are product code for a coding agent they own; the owner's changes are skills, rules and workflows. The prompt-tuning caveat applies to the owner.
- Supports: the independent verifier (The owner's Sonnet/Opus stage), the aggregation threshold, effect check by the same signal. Warns about the improvement agent writing its own tests.
- Outdated? No. Hype filter: "recursively self-improving" is branding; the numbers are vendor numbers, with no independent check.

### 1.12 Boris Cherny (Claude Code creator), "We Cut 80% of Claude Code's Prompt" (Y Combinator)

- URL: https://www.youtube.com/watch?v=qyPCVqFUyDo . Date: 2026-07-27. 36 min. Read in full.
- Expert: created Claude Code; runs its harness.
- Mechanism for evolving the harness: with each new model "we delete a bunch of the system prompt. Change a bunch of the system prompt. We change the set of tools all the time." Method is an ablation, "an eval but you delete things": delete the whole system prompt and bring it back line by line to see each line's impact. `CLAUDE_CODE_SIMPLE=1` (undocumented env var) strips all system prompts including tool prompts and is used as an ablation baseline: "the model is actually a little bit more intelligent without these prompts".
- Advice to users: "every six months, delete your CLAUDE.md, delete your skills, delete your hooks, see what the model does." Rebuild: "the first step is you delete. The next step is you use it. You don't want to guess what's the instruction the model needs... only when you see it repeatedly stumble on the same thing, that's when you add it back. But you don't want to do it too early because the model is going to read this instruction every single time."
- Evals: "an eval might live for maybe one, two, three model generations... very often we just saturate the eval and then we have to throw it away." Evals come from where the model struggles when you use it.
- Automation of maintenance: 20-30 daily routines maintain the Claude Code codebases (dead code removal, shipping finished experiments, deleting useless tests "added by older models", "abstraction police" unifying near-duplicate abstractions). Each is one sentence of prompt.
- Core claim: "don't read Twitter... the way the model works is you have to approach it empirically. You have to give it a task that's too hard. You have to give it the tools to verify the work... see where it struggles... fix that either with better prompting or with a skill, or MCP."
- Evidence shown: the Bun Zig-to-Rust rewrite (11 days, test suite as the oracle) and a 14-day Swift port still running; both anecdotes from the vendor on its newest model. No measure of the harness deletions beyond "a little bit more intelligent".
- Conflict with the owner's plan: "operating principles that improve over time" accumulate; Boris's method treats every instruction as a candidate for removal at each model release. The loop needs a deletion-and-ablation step, not only an addition step.
- Outdated? This is the most recent hard statement about outdated advice, and it is itself model-specific (Opus 5 is "really intelligent"). Hype filter: product launch day; "coding is solved for the kind of coding that I do" and "days, weeks, months" are unmeasured. The ablation method is checkable and matches the April postmortem in `self-improvement-2.md` section 3.17.

### 1.13 Alex Krentsel (UC Berkeley / Google Research), "Exo: Harnesses should see their own code and logs" (Latent Space)

- URL: https://www.youtube.com/watch?v=5lFD-34dhqE . Date: 2026-08-15. 47 min.
- Expert: academic systems researcher; Exo is a research prototype, not a widely used tool.
- Mechanism: the agent mounts its own harness code and conversation history in a sandbox and edits itself at runtime. Safety rule: a "guardian" process rebuilds the harness midstep, lets it run one step ("soaking"), and rolls back automatically if it broke itself. Example: it rewrote its Discord adapter to scope context per thread; cost per message fell about 96% (16 cents before).
- Failure mode named: reward hacking, "it could totally be like okay I'm just not going to do it because that's the cheapest way for me to save money".
- Supports: no unattended self-edit without a rollback; the owner's one-week check plus revert. Opposes the owner's human approval (this system self-approves), and one prototype is not evidence for a team workflow.
- Outdated? No. Evidence: one anecdote.

### 1.14 Hamel Husain, "How to Automate AI Evals (Correctly)"

- URL: https://www.youtube.com/watch?v=tqUDjc1HzO4 . Date: 2026-07-03. 27 min.
- Mechanism: lifecycle of error analysis, then measuring how prevalent each failure mode is, then improving. His Error Discovery skill loads a sample of traces, clusters them, and picks representative ones ("collected 21 samples for the human to review", six clusters). The human writes open-ended notes; the agent does the "tedious stuff around taxonomizing it". "Always be monitoring, always try to build a taxonomy of failure modes."
- Mistake 1: asking a coding agent to "evaluate the application for me" or "find the issues". Mistake 2: reviewing the data once; "when you go back and you look at traces again... you actually end up finding new failure modes". Mistake 3: one accuracy bar for every AI feature. "Your judgment is the only differentiating factor of your product."
- Numbers: "80% of issues are often caused by 20% of failure modes" (his rule of thumb, not measured here).
- Supports: the open vein of Haiku with no list; re-reading old transcripts each week; ranked weak points with different weights. Pushes against: a fixed starting list (The owner's 17) used as the brief before looking at the data; Hamel says write the taxonomy from the data. The owner's list came from his Project-A sessions, so it is not a rubric written blind, but it should be allowed to change.
- Outdated? No. Hype filter: course advert in the description; an eval lesson, not a coding-harness retro.

### 1.15 Matt Pocock, "Building Great Agent Skills: The Missing Manual" (AI Engineer)

- URL: https://www.youtube.com/watch?v=UNzCG3lw6O0 . Date: 2026-06-29. 21 min.
- Expert: independent TypeScript educator with a widely copied skills repo.
- Mechanism: prune a working skill ("prune out all of the irrelevant stuff, prune out all of the no-ops"); test by asking "what would happen if you just deleted that paragraph?"; a skill with "sediment" needs restructuring or "kill it dead". Prefers user-invoked over model-invoked skills: "100 model invoked skills, that'll be 100 descriptions inside the context". The extraction found no data and no mention of deleting skills because of new models.
- Supports: the owner's skill-listing budget concern in `CLAUDE.local.md`, delete-first testing.
- Outdated? No. Evidence: reasoning only.

### 1.16 Jeffrey Quesnelle (Nous Research co-founder and CTO), "Hermes Agent: Agents that grow with you" (Practical AI)

- URL: https://www.youtube.com/watch?v=UTZhvPXnmwA . Date: 2026-05-20. 48 min.
- Expert: leads the lab that built Hermes. This is the nearest thing found to the authors presenting the learning loop.
- What he says (extracted): skill creation "feels like magic": the agent "notices without you telling it" something worth keeping. The trigger instruction is "when you see things being used all the time or if it feels to you that some important achievement has been met that would be useful in the future, make note of it and put it in your skill system", left to "the LLM's own discretion". A hierarchical memory keeps notes about the user plus a layer of previous sessions.
- What he does not say: how skills are verified, pruned or approved; whether skills are evaluated; any measured gain. The extraction found nothing on pruning and nothing on training on traces.
- Admitted limits: models "don't have human taste", "regress to the mean". "The model is the brain, the harness is your body... a better harness with a worse model can beat a better model with a worse harness."
- Relation to the owner's design: the opposite pole. Hermes lets the agent write skills on its own judgement during the session; the owner proposes, verifies and has a human approve. Consistent with `self-improvement.md` section 1.4 (no verification step before a write). Treat as the example of what the weekly loop is meant not to be.
- Outdated? Five months old; the code was pinned at 2026-10-31 in the earlier report. Hype filter: no evidence; the "magic" framing is a pitch.

### 1.17 Ryan Lopopolo (OpenAI), "Harness Engineering: How to Build Software When Humans Steer, Agents Execute" (AI Engineer)

- URL: https://www.youtube.com/watch?v=am_oeAoUhew . Date: 2026-04-17. 46 min.
- Expert: OpenAI engineer, team of three building a large codebase with agents (about 750 workspace packages, three to five PRs per engineer per day, over a billion output tokens a day).
- Mechanism: "figure out what the agents are struggling with in your environment. Put the guardrails in place so they stop making those mistakes." Failure becomes a doc, a bespoke lint, or a test (for example a file-length test, 350 lines) whose error message is itself a prompt. Weekly: "Fridays, we called it garbage collection day... take every bit of slop we had observed over the course of the week that was making a PR difficult to merge and figure out ways to categorically eliminate it". Review agents run on every push. "Every time I have to type continue to the agent is like a failure of the harness."
- Caveats he gives against over-prescribing: "you don't want to frontload all those instructions because then you overwhelm the agent"; requiring every review comment to be addressed makes the agent "bullied by all of the reviewers".
- Supports strongly: weekly cadence, grouped by category rather than case by case (The owner's "blocks, not hundreds"), human-judged "what is the agent struggling with". The unit of change is a mechanical check (lint, test), not a prose rule, which fits "Keep hooks lean".
- Outdated? Six months old and tied to a team that spends about $1,000+ per engineer-day; the lints-and-tests approach is not model-dependent, the "write good AGENTS.md" part is. Hype filter: spending figures are extreme; no measure of the Friday cleanup's effect.

### 1.18 Dexter Horthy, "Everything We Got Wrong About Research-Plan-Implement"

- URL: https://www.youtube.com/watch?v=YwZR6tc7qYg . Date: 2026-03-24 (talk given 2026-03-03). 27 min.
- What he says: RPI was "great for low complexity green field tasks, not great for high complexity brownfield tasks". Frontier models "could only follow about 150 to 200 instructions with good consistency"; "a prompt with 85 instructions and your CLAUDE.md and your system prompt and your tools and your MCP... you're not likely to get full adherence". "There is no magic prompt." "Don't use prompts for control flow if you can use control flow for control flow." "Please read the code. We tried not reading the code for six months. It did not end well." Do not outsource the thinking; the agent "wrote the plan, didn't ask me any questions, made all the decisions for me" (this is the owner's weak point 16 and 1).
- Outdated? Instruction-budget numbers are from early-2026 models; the direction (fewer instructions, structure over prose) is consistent with the newer talks above, the exact 150-200 figure should not be reused. This is the best example of advice that has already moved on: its own author revised it within a year.

### 1.19 Andrej Karpathy, "Skill Issue" (No Priors)

- URL: https://www.youtube.com/watch?v=kwSVtQ7dziU . Date: 2026-03-20. 67 min.
- Mechanism of autoresearch: "an objective, a metric, your boundaries of what you can and cannot do, and go"; runs of about 20 minutes; whatever improves the metric lands on a feature branch. His `program.md` (the agent's instructions) can itself be optimised: "you can 100% look at where the improvements came from and... change the program.md... meta optimization".
- Limit he states: "extremely well suited to anything that has objective metrics that are easy to evaluate... if you can't evaluate then you can't auto-research it." "Skill issue": when an agent fails, "I didn't give good enough instructions in the agents.md file or whatever".
- Relevance: a harness change has no cheap objective metric (this is why the YouTube autoresearch-for-skills videos below are weak). The loop works where a deterministic benchmark exists, which matches the owner's "benchmarks must be deterministic".
- Outdated? Seven months old but about an ML training loop, not a coding harness; the limit statement holds.

### 1.20 Thibault Sottiaux (OpenAI Codex), "Scaffolding is coping not scaling" (Dev Interrupted)

- URL: https://www.youtube.com/watch?v=XpKs3ClxyAY . Date: 2026-01-28. 40 min.
- Mechanism and claims: scaffolding should be removed over time "because the model is able to stand on its own"; a context-summarising heuristic was hard to get right and "we decided to solve this at the model level... now we receive almost no complaints on this". He has Codex play with a version of itself in the terminal to check a feature against spec.
- The extraction found no AGENTS.md advice and no measurement method.
- Outdated? Oldest kept (nine months before model generations discussed above); retained only because it is the earliest lab statement of the same direction.

## 2. What this supports, contradicts or adds (design level)

Supports, with at least two independent speakers each:

- Cheap model per item, strong model on the failures, human approves the change: Warp (1.3), Factory (1.11), Claude Code team (1.9, three-perspective skeptic), Chase (1.1).
- Recurrence, not a single incident, as the entry condition: Boris (1.12, "repeatedly stumble"), Thariq (1.8), Factory (1.11, threshold across sessions).
- Weekly cadence and grouping by category: Lopopolo (1.17, Friday), Klaassen (1.10, weekly refresh).
- Own corrections and friction as the most valuable signal: Brown (1.2), Factory (1.11, tone escalation, rephrasing), Lopopolo ("typing continue is a harness failure").
- The improving agent must not grade its own work: Factory (1.11); Hamel (1.4) on the build-evals skill.
- Re-read old data each cycle; the failure list changes: Hamel (1.14), Factory (taxonomy additions).

Not in the owner's design and worth considering:

- **A deletion pass tied to model releases.** Boris (1.12), Huntley (1.5), Thariq (1.8), Klaassen (1.10), Sottiaux (1.20): every rule, skill and hook is a candidate for removal when the model changes; method is line-by-line ablation, adding back only after repeated failure. The owner's design adds principles and checks effect after a week, but nothing removes a principle that the next model no longer needs.
- **The improvement agent rewrites or deletes instead of appending** (Warp 1.3; Factory's "less is often more"; Klaassen's weekly doc cleanup).
- **Change a mechanical check before prose** (Lopopolo: a lint or test whose message is the prompt; Horthy "control flow for control flow").
- **Expiry on each approved change**: Klaassen removes a skill unused for two months; Boris says evals last one to three model generations. Both imply a review date on every item the loop approves.

Against or warnings:

- No video shows a before/after effect of a merged self-improvement change. The only effect figures are Factory's own (a 30% friction drop in two days) and Exo's 96% cost cut on one adapter.
- Hamel: do not open with a rubric; the owner's list of 17 is data-derived but should stay revisable.
- Karpathy: the automatic keep/revert loop needs an objective metric, which a harness change usually lacks; this supports keeping a human in the decision.

## 3. Rejected or discounted

- Hermes explainers by Tina Huang, Alex Finn, David Ondrej, NetworkChuck, CodeHead, Jack Roberts, Nate Herk, Sharbel A. and similar: tutorials and setup guides by creators relaying the project's README; none shows the author's reasoning or an evaluation. Not transcripts-read.
- "Loop engineering" and "autoresearch for skills" videos (Nick Saraev, Simon Scrapes, AI LABS, Austin Marchese, Ben AI, Greg Isenberg, Developers Digest): reproduce Karpathy's idea on skills with a self-written scorer. They claim big gains, show scorers written by the same model that is improved, and no held-out check. Read only by metadata and description; not recommended.
- "Boris Cherny told us to delete CLAUDE.md" by The AI Automators and Hyperautomation Labs, and Nate Herk's "Anthropic engineers just 10x'd Claude Code": second-hand summaries of talks already read at source (1.12, 1.9).
- Hugging Face "Hermes Architecture EXPLAINED" (2026-06-17): description-only; an architecture walkthrough, no loop evidence. Not read.
- Tereza Tizkova (1.7): kept only for two caveats; pitch.
- Lance Martin (Anthropic), "Claude for Long-Horizon Tasks" (2026-07-22): transcript blocked ("YouTube blocked the transcript request"); not read.
- Hamel Husain, "Paired Error Analysis With AI Agents" (2026-04-27): description only; about building annotation apps in a live call with the domain expert, which fits the owner's review page but was not read.
- Seth Karten (Prime Intellect) "Prime Agent" 2026-10-23 and Arena "Exo and the Bitter Lesson" 2026-10-28: 2.6 h and 52 min; not read; the Exo content is covered by 1.13.
- Mitchell Hashimoto (Pragmatic Engineer, 2026-02-25), Theo's AGENTS.md breakdown (2026-08-11), Uber closed-loop evals (2026-07-24), Armin Ronacher episodes other than #11: not read; time and relevance.

## 4. Not found

- Hermes authors explaining the loop beyond Quesnelle's interview, or any author statement of an evaluation of Hermes-written skills (the 2026-05-20 interview is the only primary source retrieved; the TWiT interview of 2026-06-18 was not read).
- A named practitioner running a weekly transcript retro with a stronger verifier per flag and a one-week effect check; the closest are Factory (daily, signal by release) and Klaassen (weekly refresh of learnings).
- A before/after measurement of changing CLAUDE.md or skills from transcript analysis, shown on screen, from anyone.
- yt-dlp subtitle download: HTTP 429 for the whole session; a later run may succeed.
