# How the top practitioners improve agentic coding systems from their own usage: everything except YouTube

Research date: 2026-11-01. Scope: discuss.md sections 1, 2.3, 2.5 (weekly review of transcripts and produced work, cheap flaggers, a strong critical verifier, proposals grouped by development phase, human approval, effect check a week later, revert). Not repeated: `self-improvement.md` and `self-improvement-2.md` (Hermes, Compound Engineering, LangSmith Engine, ECC, the retro skills, Factory Signals, Replit, Arize, GEPA, Letta, ACE, Cursor Bugbot learned rules, the April postmortem as an item in its own right, SkillsBench, Docent). Where I touch one of those it is to add something they did not have.

## 0. Method and limits

- Search by WebSearch and Firecrawl, pages read by WebFetch or Firecrawl. WebFetch answers through a small summarising model, so every quotation below is **as that tool returned it**, not re-checked against the page by eye. Each source carries a read level: **P** = primary page fetched and read (in the part stated), **S** = secondary only, **A** = abstract only.
- No repository was cloned: every kept source is a web page or a paper, and the two repositories I considered (obra/superpowers, HumanLayer) were already covered in `session-workflows.md` and `plan-parts/humanlayer.md`.
- Not reachable: X/Twitter (no usable fetch path), Reddit (Firecrawl refuses the site, WebFetch refuses `old.reddit.com`, the JSON endpoint returned the HTML shell). Everything from those two comes from search snippets and is classed as noise or unverified in section 2.
- `claude.com/blog/lessons-from-building-claude-code-how-we-use-skills` redirected to `claude.dev`, a domain I cannot tie to Anthropic, so I did not follow it; the Thariq item rests on a GitHub mirror (S).
- Models named in the sources (Opus 4.6/4.7/4.8, Sonnet 5, GPT-5.2 to 5.6) are as the sources state them.

## 1. Where the 1 % publish, and what was worth the time

Ranked by useful findings per page read.

| Place | Verdict | What it gave |
|---|---|---|
| Vendor engineering blogs written by the people running the loop: Cursor, LangChain (Vivek Trivedy), OpenAI (Ryan Lopopolo), Anthropic engineering | **Best.** Only place with mechanism plus numbers plus what was dropped | Cursor weekly automation; LangChain trace-analyzer skill and holdout recipe; OpenAI golden principles and garbage collection; Anthropic eval and postmortem process |
| arXiv, 2026 papers on harness evolution and on real-session failures (AHE, Meta-Harness, Tang et al., Gloaguen et al.) | **Best for method and honest negative results.** The only sources that report precision of their own predictions | falsifiable edits, rollback, raw traces beat summaries, a failure taxonomy from 20,574 real sessions |
| Hamel Husain and Shreya Shankar (hamel.dev, parlance-labs.com) | **Best for the "look at the data" half**: open coding, counting, how much automation can find | Independent comparison of six automated reviewers against human labels |
| Personal blogs of people who maintain tools (Hashimoto, Ronacher, Willison, Huntley) | **Good for principle, thin on measurement.** Hashimoto and Ronacher are the most useful; Willison's agentic-engineering guide has no chapter on reviewing sessions | "fix it so it never recurs"; harness built for an older model breaks on a newer one |
| Practitioner write-ups on martinfowler.com (Böckeler), HumanLayer | **Good as vocabulary and as "what we threw away"**; no measurement | guides vs sensors; "thrown away many more hooks than we use" |
| Latent Space (podcast transcript of Lopopolo, AIEWF 2026 recap) | **Useful once** for one detail (session logs of the whole team analysed by daily agent loops); the recap has no content on traces | |
| Conference recaps | **Low.** The recap I read names speakers and slogans, nothing measured | |
| Reddit (r/ClaudeAI, r/ClaudeCode) | **Noise for this question.** Recurrent claim: "rules in CLAUDE.md ignored, hooks enforce" with upvotes (one thread "542" votes) but no method, no counts; could not open any thread | |
| Hacker News Show HN of session-analytics tools (ctx, Rudel, ZeroShot, Session Intelligence) | **Noise.** Each is the author selling or showing their tool; none reports an effect | |
| X/Twitter | **Not reachable.** Boris Cherny and Thariq threads reach me only through third-party mirrors | |

Pattern: the useful material comes from people who run a loop on **their own product's traces with a number attached** (Cursor, LangChain, AHE authors, Hamel). The "how I use Claude Code" genre (threads, newsletters, listicles) is mostly description of setups and says nothing about whether a change helped.

## 2. Sources kept

Order: closest to the owner's design first.

### 2.1 Cursor, "Continually improving our agent harness"

- **URL / date / read:** https://cursor.com/blog/continually-improving-agent-harness, 2026-04-30, P.
- **Who:** Stefan Heule and Jediah Katz, Cursor engineers; Cursor ships a widely used agent IDE and tunes the harness on its own live traffic. Counts as expert: builds and ships it.
- **Mechanism:** (1) Offline CursorBench for a standard read over time. (2) Online A/B of harness variants on real usage: latency, token efficiency, tool-call count, cache-hit rate. (3) **Keep Rate**: "what fraction of those remain in the user's codebase after fixed intervals of time". (4) LLM-judged satisfaction: "we use a language model to read the user's responses to the agent's initial output"; a user pasting a stack trace is "a reliable signal that it didn't" do the job. (5) Tool errors: "Any unknown error represents a bug in the harness"; alert when an unknown-error rate exceeds a fixed threshold; **expected errors are classified by cause** (`InvalidArguments`, `UnexpectedEnvironment`, `ProviderError`, `UserAborted`, `Timeout`) with baselines per tool and per model. (6) "We also run a weekly Automation equipped with a skill that teaches the model how to search through our logs", surfaces new or spiking issues, creates or updates tickets; cloud agents "kick off fixes for many issues at once"; they call it a "software factory" for the harness.
- **Evidence:** one sprint "drove unexpected tool call errors down by an order of magnitude". No figures for Keep Rate, satisfaction, thresholds.
- **Dropped ideas (the revert record):** a pricier summarisation model "made a negligible difference ... not worth the higher cost"; summarising at model switch "can lose important details", so one model per conversation.
- **Supports the owner:** a weekly automation over logs that files tickets (his Linear channel) and leaves fixing to agents; the user's reaction to the agent's output as a quality signal (his "my corrections are the most important signal"); cheap metrics beside it because satisfaction does not capture everything.
- **Qualifies:** the cause classification is a ready model for the verifier's triage: unknown or harness-owned, expected and cause-labelled, user-owned (`UserAborted`), provider-owned. That is how "non-deterministic, cannot change" gets a defined bucket. Keep Rate needs traffic the owner does not have; the analogue is his own revert/PR-closed signal, which he already weights low.
- **Outdated?** No; 6 months old, from the same model generation as today.

### 2.2 LangChain (Vivek Trivedy): trace analyzer and "Better Harness"

- **URLs / dates / read:** https://www.langchain.com/blog/improving-deep-agents-with-harness-engineering, 2026-02-17, P. https://www.langchain.com/blog/better-harness-a-recipe-for-harness-hill-climbing-with-evals, 2026-04-08, P (no numeric holdout table in the page; a secondary write-up quotes numbers I could not confirm).
- **Who:** LangChain engineer on Deep Agents, an open coding-agent harness with public Terminal Bench 2.0 results. Vendor with a product to sell (LangSmith), but the post gives the method and the failures.
- **Mechanism:** Trace Analyzer as an Agent Skill: "Fetch experiment traces from LangSmith", "Spawn parallel error analysis agents → main agent synthesizes findings + suggestions", "Aggregate feedback and make targeted changes to the harness"; "works similarly to boosting which focuses on mistakes from previous runs"; "A human can be pretty helpful in Step 3 (though not required)". Result with the model fixed: Terminal Bench 2.0 52.8 to 66.5. Changes were a verify-before-exit checklist middleware, loop detection, a time-budget injection, a reasoning "sandwich". Better Harness adds: source and tag evals, split per category into optimisation and **holdout** sets, baseline, optimise, validate on holdout, **human review**; "Mining traces for eval material is the leverage" move; "We don't think our eval suite should grow monotonically"; instructions overfit to the optimisation set "don't hurt generalization, they end up being a waste of tokens" and human review catches them.
- **Evidence and its limits:** one benchmark, no repeated runs, the first post reports no held-out split ("Changes that overfit to a task are bad for generalization and can lead to regressions in other Tasks"). A Claude Opus 4.6 run scored 59.6 because they "didn't run the same Improvement Loop with Claude": the gains are model-specific.
- **Supports the owner:** this is his structure (parallel cheap analysers, one synthesiser, optional human at the change step) running on a real system; failure classes it found (reasoning errors, not following instructions, missing verification, timeouts) overlap his rows 4, 5, 7, 14.
- **Contradicts or qualifies:** their loop is closed on a benchmark with ground truth; the owner's has no ground truth for most failures, which is why his verifier layer matters more than theirs. "Guardrails will almost surely dissolve over time" is a direct instruction to give every added rule an expiry check.
- **Outdated?** Model era gpt-5.2-codex; the method is not model-bound, the specific middleware may be.

### 2.3 AHE: Agentic Harness Engineering (Lin et al.)

- **URL / date / read:** https://arxiv.org/abs/2604.25850, submitted 2026-04-28, v4 2026-05-18; abstract and HTML up to character 100000 of 144715 (P for method; the per-round appendix unread).
- **Who:** academic authors; code released. Counts as expert only as a peer-reviewed-style source; it is a prototype and says so ("a controlled research prototype rather than a fully mature autonomous self-improvement system").
- **Mechanism:** harness components are files, one logical edit per git commit (rollback at file level). **Each edit carries a manifest entry**: failure evidence, root cause, targeted fix, and a **predicted impact in two parts, expected fixes and at-risk regressions**. Next round an Attribute step intersects the prediction with the observed per-task deltas and yields a per-edit verdict; ineffective edits are reverted. Raw traces are condensed into per-task reports plus one overview, with the raw traces kept so claims can be checked. The editor may write only in the harness workspace (verifier, tracer, model config read-only), which blocks "disabling the verifier, swapping the model, or raising the reasoning budget".
- **Evidence:** Terminal-Bench 2 pass@1 69.7 to 77.0 in ten iterations (human Codex-CLI harness 71.9; on the hard tier AHE 53.3 vs Codex 56.7, i.e. behind). Transfer to SWE-bench-verified with 12 % fewer tokens and +2.3 to +10.1 points on five other model bases. **Prediction quality of the loop itself, mean of 9 rounds:** fixes precision 33.7 % (random 6.5 %), recall 51.4 %; **regressions precision 11.8 %, recall 11.1 %** (random 5.6 %, 5.4 %): "can justify why an edit should help, but it cannot reliably name the tasks the same edit is about to break". Ablation, one component into the seed: memory 75.3, tools 73.0, middleware 71.9, **system prompt 67.4, the only one below the seed's 69.7**; the authors conclude factual structure transfers across models and prose strategy does not.
- **Supports the owner:** (a) the "a week later, keep or revert" step has a published design: write the predicted effect before the change, compare after. (b) His wish for "operating principles" in prose is the weakest component in the only controlled ablation I found.
- **Contradicts or qualifies:** the effect check ran on 89 tasks times several traces per round; the owner's week of one person's sessions is far smaller (section 3.6). The system's own regression prediction is near-blind, so "predicted no regression" must not be trusted.
- **Outdated?** No (2026-05).

### 2.4 Meta-Harness (Lee, Nair, Zhang, Lee, Khattab, Finn)

- **URL / date / read:** https://arxiv.org/abs/2603.28052, 2026-03-30, A (abstract) plus the secondary commentary found in search (S) for the next two claims.
- **Who:** includes Omar Khattab (DSPy) and Chelsea Finn.
- **Mechanism:** a coding-agent proposer reads source code, scores and **raw execution traces of all earlier candidates through a filesystem** (grep, cat), instead of receiving a summary.
- **Evidence:** abstract: beats a state-of-the-art context manager by 7.7 points with 4x fewer context tokens; +4.7 on 200 IMO-level problems across five held-out models; beats hand-engineered baselines on TerminalBench-2. Commentary (S, unverified against the paper): scores alone, or scores plus LLM summaries, gave mediocre results, and full raw traces were the ingredient that unlocked the gains; the proposer never sees test-set results.
- **Supports the owner:** "the register is the transcript itself" (discuss section 1) and "the Sonnet reviewer follows the thread across transcripts" over a Haiku summary store. If the commentary is right, the saved Haiku flags should point into transcripts, not replace them.
- **Outdated?** No.

### 2.5 Lilian Weng, "Harness Engineering for Self-Improvement"

- **URL / date / read:** https://lilianweng.github.io/posts/2026-07-04-harness/, 2026-07-04, P (long survey read through a summariser; the quotes below are what it returned).
- **Who:** long-time OpenAI researcher (2026 news reports her moving between OpenAI and Thinking Machines), author of widely read agent and reward-hacking surveys; this is a survey, not her own experiment.
- **Mechanism worth taking:** accept a candidate only "if they have no regression on both held-in and held-out data" (Self-Harness); rejected candidates "are logged without changing the active harness"; "Humans should move up the stack, not be removed from the loop"; "human review at decision points that matter"; "cluster failures into verifier-grounded failure patterns"; open problem: "Many research claims do not have a fast and precise verifier"; "if it comes from benchmark scores, it may exploit benchmark artifacts"; models "declare victory when signals are still noise".
- **Supports the owner:** human at decision points; logging rejected proposals (his "what I reject does not become a rule" can sit beside a rejected-log so the same proposal is not rebuilt every week, my inference).
- **Qualifies:** survey says nothing about a one-user setting, and the verifier problem is named as unsolved.
- **Outdated?** No.

### 2.6 OpenAI, "Harness engineering: leveraging Codex in an agent-first world" and the Latent Space interview

- **URLs / dates / read:** https://openai.com/index/harness-engineering/, 2026-02-11, P (whole page). https://www.latent.space/p/harness-eng, interview posted 7 April (2026), P for the first 100000 of 116729 characters.
- **Who:** Ryan Lopopolo, OpenAI; his team shipped about a million lines in five months with no hand-written code. It is a vendor describing its own product team, so the throughput figures (1,500 PRs, 3.5 per engineer per day) are self-reported.
- **Mechanism:** "When the agent struggles, we treat it as a signal: identify what is missing—tools, guardrails, documentation—and feed it back into the repository, always by having Codex itself write the fix." "When documentation falls short, we promote the rule into code" (custom lints whose **error messages carry remediation instructions** into the agent's context). `AGENTS.md` is "the table of contents", about 100 lines, because the one-big-file version "failed in predictable ways": crowds out the task; "When everything is 'important,' nothing is"; "rots instantly"; cannot be verified mechanically. **Garbage collection:** the team spent every Friday (20 % of the week) on "AI slop", then encoded "golden principles" (mechanical, opinionated rules) and run recurring background agents that scan for deviations, update quality grades and open small refactor PRs, mostly reviewable "in under a minute" and automerged. A doc-gardening agent opens fix-up PRs for stale docs. Interview: "we have, I think, six skills"; the whole team's session logs go to blob storage, with "running agent loops over them every day to figure out where as a team can we do better"; taste is fed back from review comments and user-visible bugs.
- **Evidence:** self-reported only; the post states "should not be assumed to generalize without similar investment". No measurement of any single rule's effect.
- **Supports the owner:** daily/weekly agent over team session logs; failure turned into the **cheapest enforceable form** (lint with a remediation message, then docs) before prose; a short map instead of a rule manual; recurring cleanup separate from feature work.
- **Contradicts:** minimal merge gates and "corrections are cheap, waiting is expensive" belong to a high-throughput team with agent-to-agent review and are the opposite of the owner's per-change approval; do not import. Also "never edit by hand": the fix is written by the agent, which matches his "agents do the work, I approve".
- **Outdated?** Opus-4.x/GPT-5.x era; the entropy point is not model-bound.

### 2.7 Anthropic engineering: evals, noise, harness design, postmortem

- **Read:** all P (via summariser).
- **Demystifying evals for AI agents**, 2026-01-09 (Grace, Hadfield, Olivares, De Jonghe), https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents. "You won't know if your graders are working well unless you read the transcripts and grades from many trials"; "sample transcripts to read weekly"; "20-50 simple tasks drawn from real failures is a great start"; capability evals "graduate" to a regression suite; saturation; pass@k vs pass^k for non-determinism; "no single evaluation layer catches every issue".
- **Quantifying infrastructure noise in agentic coding evals**, 2026-02-05 (Gian Segato), https://www.anthropic.com/engineering/infrastructure-noise. 6-point gap on Terminal-Bench 2.0 between the most and least resourced setup (p < 0.01); "leaderboard differences below 3 percentage points deserve skepticism" until the configuration is matched; run at multiple times and on multiple days.
- **Harness design for long-running apps**, 2026-03-24 (Prithvi Rajasekaran), https://www.anthropic.com/engineering/harness-design-long-running-apps. Tuning the skeptic: "read the evaluator's logs, find examples where its judgment diverged from mine", then edit its prompt, "several rounds"; "Out of the box, Claude is a poor QA agent"; "agents reliably skew positive when grading their own work"; "every component in a harness encodes an assumption about what the model can't do on its own ... worth stress testing"; with Opus 4.6 the author began by "removing the sprint construct entirely". Cost record: 20 min and $9 solo vs 6 h and $200 for the full harness.
- **An update on recent Claude Code quality reports**, 2026-04-23, https://www.anthropic.com/research/april-23-postmortem. A system-prompt verbosity line passed "multiple weeks of internal testing and no regressions" on the evals they ran, then a "broader set of evaluations" showed a 3 % drop for Opus 4.6 and 4.7; live April 16, reverted April 20. Commitments: per-model evals for every system-prompt change, "ablations to understand the impact of each line", soak periods, gradual rollout. Users' `/feedback` and reproducible examples found the problems.
- **Who:** the Claude Code and Anthropic Labs engineers; first-party about their own product.
- **Supports the owner:** the critical-verifier step is calibrated by comparing its verdicts to the owner's, which is what Rajasekaran did; transcripts are read weekly; a few dozen real failures are enough to start his "daily-work benchmark".
- **Qualifies:** the postmortem is the strongest published case that "it looked fine for weeks" is not evidence; the revert came from a broader suite, not from the usual signals. For the owner it argues for a standing regression set that is **wider than the area the change targets**.
- **Outdated?** No.

### 2.8 Hamel Husain (with Shreya Shankar, Antaripa Saha, Isaac Flath): error analysis and its automation

- **URLs / dates / read:** https://hamel.dev/blog/posts/field-guide/index.html, 2025-03-24, P. https://parlance-labs.com/blog/posts/auto-evals.html, 2026-07-11, P. https://hamel.dev/blog/posts/claude-auto-evals/index.html, 2026-09-30, P. https://hamel.dev/blog/posts/evals-skills/index.html, 2026-03-02 (modified 2026-08-31), P.
- **Who:** consultant and teacher of the AI-evals course; has worked with 30+ production teams; the method is the one most others copy. Sells a course, so discount adjectives, not the data.
- **Mechanism:** error analysis in three steps: open-code each trace with a note on the first upstream failure, cluster notes into named failure modes (an LLM may draft, a human checks), count with a pivot table. Example in the field guide: "just three issues accounted for over 60% of all problems". "Generic metrics are worse than useless" because they give "a false sense of measurement"; binary pass/fail with a written critique; one judge per failure mode ("too many things bundled into this evaluator"). The skills repo packages it (`error-discovery`, `eval-audit`, `validate-evaluator`, `build-review-interface`).
- **The automation test (2026-07-11):** 100 traces from a production apartment-leasing AI, human-labelled, then six automated reviewers asked to find the errors with labels masked. Recall / precision: Braintrust Loop 87.2 / 79.1; Arize Alyx 74.4 / 91.0; LangSmith chat agent 79.5 / 77.5; Codex (GPT-5.5 High) 84.6 / 82.8; Factory Droid (GPT-5.5 High) 84.6 / 83.3; **Claude Code (Opus 4.8) 79.5 / 77.4**. "Fully automated approaches always failed to catch interactions that 'looked correct' but fell short of providing a great user experience." Conclusion: "stay in the loop instead of completely outsourcing evals to AI".
- **Anthropic's own eval plugin, 2026-09-30:** he "held off": it asked for an eval before data had been read, bundled four failures into one evaluator, made them label in chat instead of building an annotation app.
- **Supports the owner:** the Haiku-plus-verifier design is justified by these numbers: even frontier coding agents flag with 77-83 % precision, so 17-23 % of flags are wrong without a verifier, and 15-25 % of failures are missed. His rows 5 and 6 ("said done", "green but wrong") are exactly the "looked correct" class that automation missed. His proposal for a Haiku lane without a list (2.3, "what would have bothered the owner?") is open coding; Hamel says the categories must come from the data, not from a prior list.
- **Contradicts or qualifies:** his 17-point starting list is an a-priori list; Hamel's advice is to start from open notes and let the list fall out, then keep the list as the counting scheme. Count and rank by frequency (his "analytics first, quantified list"): supported. One owner of the coding, not a committee: matches the owner being the only reader.
- **Caveat:** the test is on a product's conversation traces, not coding sessions; and the "human labels" were one team's.
- **Outdated?** The field guide is 2025-03 but the 2026-07 test reaffirms it; model names in the test are current.

### 2.9 Tang et al., "How Coding Agents Fail Their Users" (20,574 real sessions)

- **URL / date / read:** https://arxiv.org/abs/2605.29442, 2026-05-28, v2 2026-08-31; abstract and HTML up to character 100000 of 109381 (P).
- **Who:** an HCI and SE group (Toby Li, Collin McMillan and others), observational study.
- **Mechanism:** misalignment defined as a breakdown "made visible through developer pushback"; GPT-5.4 at temperature 0 read whole sessions (29,896 candidate episodes), a second pass kept 16,118 (53.9 %); two experts checked 200: precision 0.93; label agreement between humans 0.78, judge 0.82 vs adjudicated gold, **cause axis only 0.65 and 0.72**.
- **Forms (share of episodes, multi-label):** Developer Constraint Violation 38.33 %; Misread Developer Intent 26.95 %; Inaccurate Self-Reporting 22.58 %; Faulty Implementation 17.82 %; Wrong Project Diagnosis 11.56 %; Self-Initiated Overreach 10.20 %; Operational Execution Error 2.87 %. Causes: Instruction-Following Failure 36.49 %, "Cannot Determine" 26.85 %, Underspecified Instruction 15.36 %, Premature Action 11.11 %, Scope Overreach 9.47 %, Context Loss 4.30 %. 90.50 % of episodes cost effort and trust, not irreversible damage; 91.49 % of visible resolutions needed explicit user correction; rates fall overall but constraint violations and inaccurate self-reporting **grow as a share**.
- **Supports the owner:** an independent, large-sample list that overlaps his rows: his 1 (misunderstands me) is S2, 4 (skips the system) and 8, 9 are S3 and S4, 5 and 6 are S7 and S5. Pushback as the detection signal is his "my corrections are the signal". It shows the signal misses what the user did not push back on (episodes need a later message), which is why he adds the produced-work check.
- **Qualifies:** the top form is violating a constraint the developer stated (38 %), cause "instruction-following failure" 36 %: the biggest class is the agent not following instructions it was given, which more instructions do not obviously fix (see 2.10, 2.11). Even the paper's best axis (cause) has 0.65 human agreement, so a Haiku flag of "why" is weak and the verifier should judge the symptom, not the cause.
- **Outdated?** No.

### 2.10 Gloaguen et al., "Evaluating AGENTS.md" (ETH Zurich, SRI)

- **URL / date / read:** https://arxiv.org/abs/2602.11988, 2026-02-12, via search summary (S) of the abstract; the HumanLayer post (2.11) also quotes it.
- **Who:** Vechev's group (ETH), the SWE-bench-adjacent academic lab for code agents; also an ICLR 2026 listing.
- **Finding (as summarised):** across several agents and models, context files "tend to reduce task success rates compared to providing no repository context, while also increasing inference cost by over 20 %"; LLM-generated files cost 0.5-2 % success, developer-written ones gave about 4 %; agents obey them and explore more (more testing, more traversal); repository overviews "are not helpful"; recommendation: describe only minimal requirements.
- **Bearing:** the strongest evidence against letting an automated loop write harness text; every rule is a cost whether or not it helps. Backs "what I reject does not become a rule automatically".
- **Outdated?** Before the 2026 summer models; direction repeated by HumanLayer (2.11) and OpenAI (2.6).

### 2.11 HumanLayer, "Skill Issue: Harness Engineering for Coding Agents"

- **URL / date / read:** https://humanlayer.dev/blog/skill-issue-harness-engineering-for-coding-agents, 2026-03-12, P (via summariser).
- **Who:** Dex Horthy's company (RPI / QRSPI workflow, already in `plan-parts/humanlayer.md`); the post is by Kyle.
- **Mechanism:** "Starting simple and adding configuration only when the agent actually failed"; they "don't go looking for problems to solve preemptively"; "Designing, testing, iterating — and throwing away things that didn't help"; "thrown away many more hooks than we actually use today". Did not work: "Trying to design the ideal harness configuration upfront", "Installing dozens of skills and MCP servers 'just in case'", running a 5-minute test suite at the end of every session. Did work: sub-agents as a "context firewall"; verification that is context-efficient ("success is silent, and only failures produce verbose output"); a `CLAUDE.md` "under 60 lines". "We were blowing through our instruction budget before the agent even started working."
- **Evidence:** none quantitative ("The article doesn't describe formal metrics").
- **Supports the owner:** failure-triggered additions only; deletion as a normal outcome of a review; the "silent success" rule for any new check he adds.
- **Outdated?** No; but note it predates, and does not test, the model generation after Opus 4.7.

### 2.12 Böckeler (Thoughtworks) on martinfowler.com, "Harness engineering for coding agent users"

- **URL / date / read:** https://martinfowler.com/articles/harness-engineering.html, 2026-04-02 (short memo 2026-02-17 per a secondary source), P.
- **Who:** Thoughtworks distinguished engineer who writes the long-form, hands-on series on coding agents; a practitioner-analyst, not a vendor.
- **Mechanism:** **guides** (feedforward: AGENTS.md, skills) and **sensors** (feedback: linters, tests, review agents), each computational or inferential; "Whenever an issue happens multiple times, the feedforward and feedback controls should be improved"; "keep quality left"; "an ongoing engineering practice, not a one-time configuration".
- **Admitted gaps (useful because rare):** "We need a way to evaluate harness coverage and quality similar to what code coverage and mutation testing do for tests"; "If sensors never fire, is that a sign of high quality or inadequate detection mechanisms?"; the article "does not describe a method for evaluating the harness itself".
- **Bearing:** names the missing thing in the owner's design too: a check of whether the weekly loop's own detectors are blind. His rule "a check proved able to fail" is the same idea applied to checks; nobody has published it for the improvement loop itself.
- **Outdated?** No.

### 2.13 Hashimoto, Huntley: the shortest statements of the principle

- **Hashimoto, "My AI Adoption Journey"**, https://mitchellh.com/writing/my-ai-adoption-journey, 2026-02-05, P. Founder of HashiCorp and author of Ghostty; builds and ships with agents. "anytime you find an agent makes a mistake, you take the time to engineer a solution" so it never repeats; "Each line in that file is based on a bad agent behavior, and it almost completely resolved them all"; also the mirror image, tools "for agents to be able to verify they're doing a Good Thing". He also says "Due to the rapid pace of innovation in models, I have to constantly revisit my priors", and is explicit that he does not run agents "for the sake of running agents". Evidence is personal; no measurement.
- **Huntley, "the loop"**, https://ghuntley.com/loop/, 2026-01-17, P: "When you see a failure domain – put on your engineering hat and resolve the problem so it never happens again." Secondary summaries add "justify each loop investment by a real, recurring, recent failure"; the page itself does not say it (S).
- **Bearing:** both are the "per-failure fix" school: proven for one maintainer, and exactly what 2.6, 2.10 and 2.11 warn becomes bloat when done at volume. The owner's grouping into phase blocks and his recurrence filter are the correction; neither author offers one.

### 2.14 Ronacher, "Better Models: Worse Tools"; Yegge via Willison; Bowne-Anderson; the 11-systems study

- **Ronacher**, https://lucumr.pocoo.org/2026/7/4/better-models-worse-tools/, 2026-07-04, P. Maintainer of Flask, Pi harness contributor. A bug in Pi's edit tool: newer Claude models add invented fields to nested `edits[]` arguments; "tool schemas are not neutral"; models adapt strongly to the schema they were post-trained on; "Fighting that prior is probably futile". He reproduced it from other people's transcripts and tested variants (stripping thinking blocks halved the failure rate; strict tool invocation eliminated it in his runs) and says it "moved my priors". **Bearing:** a harness piece can become wrong on a new model, and the way to find out is transcripts across users plus a controlled variant; also a concrete case where the cure is a stronger guarantee (constraint) not another instruction.
- **Ronacher, "The Coming Loop"**, https://lucumr.pocoo.org/2026/6/23/the-coming-loop/, 2026-06-23, P. Opinion on harness loops: "If each iteration adds another small defense, the system slowly becomes less understandable while appearing more robust." No evidence; kept for the sentence only.
- **Yegge**, via https://simonwillison.net/2026/Aug/4/steve-yegge/, 2026-08-04, P (a two-line quote). Author of Gas Town and Beads: "Gas Town fell apart at the seams with Opus 4.7" ("just two more things" tic); it worked through 4.6. One data point that an elaborate orchestration layer can be undone by a model revision it does not control. A sketch of "non-deterministic or model-owned, cannot be fixed in the harness".
- **Bowne-Anderson**, https://hugobowne.substack.com/p/stop-overengineering-your-agent-harness, 2026-07-21, P. Podcast host and consultant, essay with a workshop to sell, no controlled comparison. Useful for one rule: "every component in a harness encodes an assumption about something the model cannot do on its own" (also Anthropic 2.7), so **re-check each component when a new model ships**; he cites Amp removing plan mode and Manus re-architected five times in a year (his claims, unchecked).
- **11-systems source study** (Barbaste et al., Wavestone), https://arxiv.org/abs/2609.00006, 2026-07-15, A (abstract plus headings only; the body sections on per-model prompts were beyond the portion I could read). Abstract: "behavioral policy migrates from prompt prose to configuration" and convergence turned into imitation. A secondary write-up claims Codex's newest prompts dropped the no-commit and anti-gold-plating rules; unverified.

### 2.15 Thariq (Anthropic), "How we use skills" (via mirror)

- **URL / date / read:** mirror https://raw.githubusercontent.com/shanraisshan/claude-code-best-practice/main/tips/claude-thariq-tips-17-mar-26.md, 2026-03-17, S.
- **Who:** Anthropic Claude Code engineer; the mirror's fidelity is unverified.
- **Mechanism:** "use a PreToolUse hook that lets you log skill usage within the company" to see which skills are "undertriggering compared to expectations"; "The highest-signal content in any skill is the Gotchas section"; skills improved "because people kept adding to them as Claude hit new edge cases"; "Curation before release is important to avoid redundant skills". No pruning guidance.
- **Bearing:** a cheap, deterministic effect check that needs no LLM: did the skill that was changed fire more or less than before.

### 2.16 Partial or weaker, kept for one fact

- **Cognition (Devin) docs, "Session Insights" and "Devin Expert"**, https://docs.devin.ai/product-guides/session-insights, undated, P by search excerpt only. Product docs, not a method post. Analyses completed sessions, flags sessions with excessive compute as unhealthy, proposes configuration or Knowledge changes, and "knowledge suggestions" that a human can **review and dismiss**. Confirms the proposal-queue with dismissal pattern in a shipped product; says nothing about effect.
- **Boris Cherny's team (Anthropic): `@claude` on a PR adds the rule to CLAUDE.md**, S only (dev-blog mirrors of a January 2026 thread and a February 2026 podcast; no primary page). Reported: the file is edited "multiple times a week". The mirrors disagree on details; this is the same human-reviewed per-failure route as Hashimoto's, with the PR as the approval gate.
- **Latent Space AIEWF 2026 recap**, https://latent.space/p/aiewf26trends, 2026-07-14, P. No traces content. Two lines used: skills "need upkeep" (Garry Tan: companies "hire engineers whose job it is to maintain those skills") and "writing fewer and smaller skills" (Matt Pocock, per the recap's wording).

## 3. What the sources say, by the six practices asked about

### 3.1 Reviewing transcripts and traces periodically

- Cursor: weekly automation with a log-search skill, tickets out (2.1). OpenAI: daily agent loops over the whole team's session logs stored in blob storage (2.6). Anthropic: "sample transcripts to read weekly" (2.7). LangChain: a trace-analyzer skill run on each experiment (2.2). No source other than those runs the review on a fixed weekly cadence with a minimum session count; none says what the minimum should be. The owner's "fewer than 5 sessions: skip and accumulate" has no counterpart or contradiction.
- **Raw access beats summaries:** AHE keeps raw traces behind its reports so claims "can be checked"; Meta-Harness commentary says summaries underperformed raw traces (S).
- **Review the first upstream failure, not every symptom** (Hamel, via course notes in search results only, S; the primary field guide does not state it).

### 3.2 Turning failures into changes without bloating the harness

- **Order of preference, stated or implied by five sources:** a deterministic guard (lint with a remediation message, hook, tool schema constraint, test) before a doc line before a prose rule. OpenAI: "we promote the rule into code". Ronacher: stronger guarantee instead of more instruction. AHE ablation: tools, middleware and memory gain; the system prompt alone lost 2.3 points. Böckeler: computational sensors are the left-shifted ones.
- **Prose rules are the costly default:** ETH study (context files cut success, +20 % cost), HumanLayer (60-line file, instruction budget), OpenAI (the one-big-file failure list), LangChain (overfit instructions "a waste of tokens").
- **Rules have an expiry:** Anthropic and Bowne-Anderson ("every component encodes an assumption"), LangChain ("guardrails will almost surely dissolve"), Anthropic removing the sprint construct on a new model, Yegge's break on Opus 4.7, Ronacher's tool schema. Nobody publishes an automated expiry check; the practice reported is manual re-check at each model release.
- **Only after a failure happened:** HumanLayer, Hashimoto, Böckeler ("multiple times"). OpenAI adds a periodic garbage-collection pass instead of a rule review.
- **Gotchas over instructions** for skills (Thariq mirror).

### 3.3 Grouping findings

- Frequency grouping: Hamel's pivot table (three failure modes, over 60 %). Cause grouping: Cursor's error classes; Tang et al.'s symptom and cause axes. Component grouping: AHE's seven component types (system prompt, tool description, tool implementation, middleware, skill, sub-agent config, memory), one commit per edit. Böckeler's guide/sensor times computational/inferential grid.
- **Grouping by phase of the development process, as the owner wants for his approval blocks: not found in any source.** The closest is OpenAI's repository layout by concern and AHE's component files. Inference: grouping by phase is the owner's own design; the sources' groupings (frequency, cause, component) are what can be attached to each block as labels.

### 3.4 Deciding what is worth changing, and what cannot be fixed

- Recurrence: Böckeler "multiple times"; Cursor's alert-on-threshold and baselines per tool and model; Huntley's recurrence rule is S only.
- Cost vs gain: Cursor dropped the pricier summariser after the A/B showed "negligible" gain; Anthropic reports the cost multiple of its harness (20x for the full harness on one task).
- **Not-ours buckets:** Cursor's `UserAborted`, `ProviderError`, `Timeout`; Tang et al.'s own "Cannot Determine" is 26.85 % of causes: more than a quarter of episodes cannot be attributed even by an LLM judge with 0.72 accuracy on that axis. Yegge and Ronacher: model-revision behaviour. Anthropic: non-determinism handled by pass^k and by "differences below 3 points deserve skepticism".
- **Hamel's decision-model post (2026-10-20, P)** ties the threshold to business consequence ("The right tradeoff depends on your business goals") and does not weigh cost against frequency; nothing published gives an ROI formula for harness changes.

### 3.5 Approval

- Every kept source that ships changes uses a human gate or a reviewable PR: LangChain Step 3, AHE "controlled research prototype", Weng "human review at decision points that matter", Cursor tickets then cloud-agent fixes, OpenAI automerge only for rules a human already encoded (the garbage-collection PRs enforce an approved principle; they do not invent one), Devin knowledge suggestions "review and dismiss". No source reports the approval load on the human. Reported failure of write-only queues is in `self-improvement-2.md` section 4; I found nothing new.

### 3.6 Measuring whether a change helped, and reverting

- **Benchmarks with ground truth:** LangChain holdout split, AHE per-edit prediction vs next-round deltas, Self-Harness "no regression on held-in and held-out".
- **Production outcomes:** Cursor Keep Rate and satisfaction; online A/B.
- **A deterministic proxy:** skill-trigger logging (Thariq mirror); tool-error rates (Cursor).
- **Reverts on record:** Anthropic verbosity line (4 days); Cursor's summariser; AHE rollback by file.
- **Why a week of one person's usage is weak (my reading of the numbers above, not a claim any source makes about single users):** Anthropic: infra alone moves a coding score by 6 points and differences under 3 points need scepticism; the postmortem change passed weeks of internal checks and showed a 3 % drop only on a wider suite; AHE's own regression prediction has 11.8 % precision; the owner's `benchmark-choice.md` already puts a 10-point difference at about 400 runs per variant. So for most changes the week-later check can confirm that **the targeted symptom stopped appearing** (a predicted, specific signal, as in AHE's manifest) but cannot show that quality did not fall elsewhere; that needs the wider standing set Anthropic now runs for every prompt change.
- **Overfitting:** LangChain and Weng both name it; the guards are a holdout set the optimiser never sees and a human who reads for overfit instructions.

## 4. What supports or contradicts the design, in one list

Supports:
1. Cheap parallel flaggers feeding one synthesiser, human at the change step: LangChain (2.2) and Cursor (2.1) run it.
2. A verifier layer is needed: automated reviewers show 77-83 % precision and miss 15-25 % (2.8); AHE's regression prediction is near-blind (2.3).
3. User pushback is the main detection signal and also incomplete (Tang et al., Cursor); the produced-work contrast is the right complement.
4. Fixes belong in the cheapest enforceable form; prose rules are the weakest and costliest (2.3, 2.6, 2.10, 2.11).
5. Weekly effect check with a prediction written beforehand (AHE manifest); revert is normal (Anthropic, Cursor).
6. Quantified ranking of weak points by frequency (Hamel).

Contradicts or qualifies:
1. The a-priori list of 17 weak points is a hypothesis; sources start from open notes and keep a list for counting. The owner's own "second lane without a list" is the supported part.
2. "Operating principles that improve over time" in prose: the only controlled ablation shows prose is the weakest component (AHE) and generated context files lower success (ETH). Few principles, each with a removal test, or encode as lint, hook or test.
3. A one-week effect check on one user's sessions cannot detect small regressions (3.6).
4. The loop's biggest class of real failure (violating a stated constraint, 38 %; instruction-following failure, 36 %) is not obviously cured by more instructions; deterministic guards are.
5. OpenAI's throughput-first merge posture and Cursor's Keep Rate need volumes and conditions the owner does not have.
6. The sources do not offer a way to detect when the loop's own detectors are blind (Böckeler names it; nobody solves it).

## 5. Rejected, and why

| Source | Reason |
|---|---|
| Reddit threads on "rules to hooks" (r/ClaudeAI 1rz2oo3 and the threads it is cited by), "Opus 4.7 doesn't follow instructions" | Could not open any; snippets only; votes without method or counts. The idea (enforce with hooks) is covered better by OpenAI, Ronacher and Böckeler |
| Hacker News Show HNs: ctx, Rudel, ZeroShot, Session Intelligence, "Coding agent spots your AI practices" | Author's own tool; no effect reported |
| `amp-analysis-casestudy.vercel.app` (4,656 "amp threads") | Anonymous, authorship and affiliation unverified, self-corrected miscount; its numbers ("66.7 % vs 41.8 %") not used |
| Vercel, "AGENTS.md outperforms skills" (Jan 2026) | A real eval, but one framework's docs and one task set; says skills went unused unless the file told the agent to use them. Relevant to skill routing, not to the review loop; not read beyond the search summary |
| METR 2026 productivity follow-up | Only secondary write-ups reached me, with disagreeing figures; METR itself reportedly calls the new number unreliable. Tangential |
| obra/superpowers `writing-skills` (pressure-test a skill with subagents before shipping) | Only third-party mirrors reached me; method plausible (test skill against rationalisations), no effect data. Left to `session-workflows.md` territory |
| Willison, Agentic Engineering Patterns | Read the chapter list: no chapter on reviewing sessions or evals; the "compound engineering loop" subsection could not be opened (404); credit goes to Every, already covered |
| Ronacher, "The Coming Loop" as evidence | Opinion without data; one sentence kept in 2.14 |
| Latent Space AIEWF recap (as evidence) | Slogans and names; one line kept |
| Hamel, "How to use decision models for evals" (2026-10-20) | About threshold choice for LLM-judge replacements on product traces; little for coding sessions |
| Armin/Yegge/Huntley as a group for "how to measure" | Strong on principle, none reports an effect measurement; kept only for what they actually state |
| Secondary summaries about Lopopolo, Cherny, 11-systems rule removal | Used only where marked S; not relied on |
| Not examined | Cognition/Factory/Amp first-party blog posts on their own review loops: searches returned product docs only, so I cannot say there is none; Sourcegraph/Amp's own posts and Steve Yegge's Medium posts were not read; X threads unreachable |

## 6. Not found

- An external team that runs a weekly transcript review of a coding agent with a **stronger-model verifier per flag and a one-week effect check**: still not found (agrees with `self-improvement-2.md` section 5). Closest in structure: Cursor (weekly automation, tickets, A/B), AHE (prediction then verdict), LangChain (parallel analysers then synthesis, human at the change).
- Any source that groups proposals by development phase.
- Any independent measurement of whether per-failure rule additions to a `CLAUDE.md`/`AGENTS.md` improve outcomes over time; the controlled evidence (ETH) points the other way for generated files and is silent on the human-curated single-failure kind.
- A method for testing the improvement loop's own detectors (Böckeler names the gap).
- A published minimum number of sessions for a review to be worth running.
