# Which main benchmark for the forge agent framework: SWE-bench or something else

Research report, 2026-11-01. Facts first, ranking at the end (section 7). Nothing in the repo was modified. Items I could not confirm from a primary source are marked UNVERIFIED. Raw data pulled during the work is in `/tmp/harness-research/dl/` (untrusted downloads, read only with `python3 -I`); the power check is `/tmp/harness-research/power_sim.py`.

## 0. Short version

- SWE-bench measures the model plus a scaffold on one well-specified issue with hidden tests. It has no human, no discuss phase, no multi-phase work and no parallel executors to exercise. The owner's own data already says the same about small tasks: no wrapper beat bare Sonnet on quality in about 580 runs, and bare Sonnet scored 18/18 on a 1.4k-line, 11-hidden-requirement scenario.
- Verified is the wrong member of the family: OpenAI stopped reporting it on 2026-02-23 citing contamination and flawed tests, and swebench.com's leaderboard data has no entry after 2026-02-26. Anthropic's own Sonnet 5.5 announcement (2026-09-28) reports no SWE-bench number at all.
- A useful A/B needs about 400 runs per arm to see a 10-point change and about 1,570 per arm to see 5 points (section 3). That is roughly $800-1,600 per arm at 10 points and $3-6k per arm at 5 points, API-equivalent, for a Claude Code run on SWE-style tasks (section 3). Not a Sunday-leftovers budget.
- Running Claude Code itself on the subscription login is possible through Harbor (`CLAUDE_FORCE_OAUTH` + `CLAUDE_CODE_OAUTH_TOKEN`). The simulated-user and judge parts of the interesting benchmarks need an API key.
- Only one thing measures his definition of the goal (a PR acceptable in this project, from a short prompt, with hidden requirements findable in the repo): tasks replayed from his own repos. `bench-capture` is built for that and has produced zero tasks.

## 1. What already exists in forge (read first)

From `docs/harness-benchmark.md` (2026-10-29), `docs/harness-decision-brief.md`, `benchmarks/skill-bench/README.md`:

- skill-bench: 62 tasks on disk (PR #68 would cut to 24), each with an executable oracle, ideal/alt/naive patches, validated. Each run is an isolated `claude -p` under the subscription login (`--sandbox none` needed because the project-n hook blocks every prompt inside bubblewrap). Arms are skills or config overlays (CLAUDE.md, hooks, agents). Model id, CLI version and arm hashes are recorded; mixed-model reports are refused.
- Measured: baseline 58 tasks, k=3, 174 runs, about $15, pass 0.914 (about $0.09 per run); only 9 tasks can still fail. A/A on 9 hard tasks: 3 of 9 tasks moved a full step, mean +0.037, CI [-0.074, +0.148]. First real A/B (CLAUDE.md vs bare, 9 tasks, k=3): pass 13/27 each, cost ratio 1.17 [1.11, 1.22].
- Power (his arithmetic, p about 0.5, 80% power, two-sided 5%): 9 tasks at k=3 sees about 38 points; 40 tasks at k=4 about 16; 60 tasks at k=5 about 12.
- Long scenarios: `benchmarks/harness-decision/ledger-01` (24 files, 1,420 lines, 19 checks, 11 hidden requirements found only in the repo): bare 18/18, $0.61, 173 s. Upstream GSD arm: invalid run (background planner subagent outlived `claude -p`), $2.31. Toy task through upstream GSD: $1.81, 336 s.
- GSD subagents cost about $1.7k over 239 spawns in 30 days (API-equivalent). This is the only anchor I have for how much he spends; I could not find a published token cap for subscription plans.
- `docs/harness-benchmark.md` section 7: no `.bench` directory existed under `~/dev` on 2026-10-29. Re-checked today: still none (`find ~/dev -maxdepth 4 -name .bench` returns nothing).

### The private skill `bench-capture`

`skills/bench-capture/SKILL.md` plus `scripts/capture.py` (104 lines). It turns one finished hard task in a project into a benchmark task stored in that project's `.bench/tasks/<id>/`.

- Trigger: after a hard task (a bug that took several tries, a risky or irreversible operation, a security/build/release fix, a repo convention the agent first got wrong), or when asked. It captures only tasks that "earned it": first attempt wrong or rejected, needed system-specific knowledge, risky operation, or root cause far from symptom. Easy tasks are skipped.
- Inputs: `base` commit (state handed to the agent), `fix` commit (accepted result), the prompt in the owner's voice with no hint of the cause, checks as `ID:fail|pass:COMMAND`, hidden test files via `--tests`, an optional `--naive-patch` only when a real rejected attempt exists, a concept from `concepts.json`, optional `--setup` (install).
- Output: `task.json` (source kind `project`, base commit, setup, checks), `ideal/solution.patch` (the fix without the test files), `naive/solution.patch`, `overlay/` (hidden tests, copied in only after the agent finishes, so a correct fix that did not add that exact test is not failed). It then runs `validate`: declared fail checks fail at base, pass checks pass, ideal passes all, naive fails at least one. Not run: the benchmark itself.
- Safety: reads the ideal patch for secrets; if the profile says `writes_tracked_files: false`, the tasks go in `.git/info/exclude`.
- Limits stated in the skill: a task that needed a human product decision is not checkable; only capturable part is kept. Runs under a minute per task.
- Structural note: a skill-bench project task (base commit + fail-to-pass and pass-to-pass checks + hidden test overlay) is the same shape as a SWE-bench instance (base_commit, FAIL_TO_PASS, PASS_TO_PASS, test_patch). Importing public SWE-style tasks into it is conceptually direct; the missing piece is a per-task execution environment (section 2.3).

## 2. The benchmark landscape

### 2.1 Table

Dates are the date of the source I read. "Sonnet-class" means the best Claude Sonnet row I could find; rows for other models are given only for scale. Aggregator pages (benchlm, datalearner, codesota and similar) conflicted with primary sources repeatedly, so only primary sources are used for numbers below, except where marked.

| Benchmark | Tasks | One task | Languages | Grading | Contamination | Best Sonnet-class score found | Infra |
|---|---|---|---|---|---|---|---|
| SWE-bench Full | 2,294 (HF) | GitHub issue + repo at base commit, produce patch | Python, 12 repos | FAIL_TO_PASS + PASS_TO_PASS tests | Public repos, same as Verified | Board top 52.62 (Sonar agent + Opus 4.5, 2025-12-19); last board entry overall 2026-02-26 | Docker; README: 120 GB disk, 16 GB RAM, 8 cores |
| SWE-bench Lite | 300 | subset of Full | Python | same | same | 60.33 (ExpeRepair + Claude 4 Sonnet, 2025-06-25) | same |
| SWE-bench Verified | 500 | human-filtered subset of Full | Python, 12 repos; django 231, sympy 75, sphinx 44, matplotlib 34, scikit-learn 32 | same | OpenAI 2026-02-23: every frontier model tested could reproduce the human fix; of 138 problems o3 failed, tests were flawed or mismatched to the description. OpenAI stopped reporting it and recommends Pro. (OpenAI claim; its own analysis, not independently verified; page returned 403 to my fetch, read via search summary) | mini-SWE-agent, Claude 4.5 Sonnet (high): 71.4%, $329 per 500 = $0.66 per task (2026-02-17). Board top 79.2% (Opus 4.5 scaffolds, 2025-12). Red Hat Harbor + Claude Code, Sonnet 4.6: 79.6% (repo table, score links to Anthropic's announcement) | same |
| SWE-bench Multimodal | 480 test (v2 fully open 2026-09-01) + 100 dev | issue with screenshots, JS front-end repos | JS/TS | tests | public | board top 35.98 (2025-11-17); Sonnet-class 34.43 (OpenHands-Versa, Sonnet 4, 2025-05-28) | same |
| SWE-bench Multilingual | 300, 42 repos | as Verified | several languages (9 per my recollection of the dataset card, UNVERIFIED) | tests | public | mini-SWE-agent, Claude 4.5 Sonnet 67.0% (2026-02-13); board top 72.7% (Gemini 3 Flash) | same |
| SWE-bench Pro (Scale) | 1,865 total in 41 repos: public 731 (HF `v1`; HF `test` split now 642, `hard` 51), held-out 858, private/commercial 276 from 18 startup repos | issue rewritten by humans into a problem statement + requirements + interface; avg gold patch 107 lines over 4.1 files | public test split: Go 256, Python 237, JS 145, TS 4; 11 repos (ansible 82, openlibrary 82, flipt 78, qutebrowser 73, teleport 68, vuls 58, protonmail 55, element-web 52, navidrome 52, NodeBB 38, tutanota 4) | F2P + P2P, tests human-verified for flakiness | GPL-style copyleft public repos plus private proprietary ones; held-out and private never published. A legal deterrent, not an audit; I found no independent contamination study | Scale board (scraped 2026-11-01): claude-4-5-Sonnet 43.60 +/-3.6, claude-4-Sonnet 42.70; top Muse Spark 1.1 61.50 (mini-SWE-agent, 250 turns, uncapped cost). Private set at launch: Opus 4.1 17.8% vs 22.7% public. Red Hat Harbor + Claude Code on the 96 ansible tasks: Sonnet 4.6 50.0%, $184. Aggregators claim "Sonnet 5.5 81.3%"; Anthropic's announcement does not report Pro and the Scale board has no Sonnet 5.x row, so treat as UNVERIFIED | Docker per task (Modal in LHAW); Harbor adapter `swebenchpro` |
| SWE-bench Live | Python: grows by 50 verified issues per month (`lite` and `verified` splits frozen; the 2025 paper counted 1,890 tasks / 223 repos); MultiLang 1,077 tasks / 431 repos / 8 languages (2026-08-21); Windows 66 | as Verified, issues created after 2024 | Python; C/C++, C#, Java, TS/JS, Go, Rust; PowerShell | F2P + P2P | Fresh by construction; protocol: the agent may see only `problem_statement`, no `FAIL_TO_PASS`/`test_patch`, prompts and skills may hold only general or per-repo instructions, raw trajectories required for leaderboard submission | leaderboard numbers not retrieved (UNVERIFIED) | Docker per task; RepoLaunch builds environments automatically |
| SWE-rebench (Nebius) | Rolling window: 111 problems / 65 repos for 2026-05-15 to 2026-07-01; dataset 21,000+ Python tasks | fresh GitHub PR tasks, 5 runs per problem | Python | tests | fresh window, labs score only post-cutoff tasks | Sonnet 5 [high] 56.8% +/-0.94, $1.43 per problem; Claude Code (agent) 60.4%, $3.39 per problem (model not stated); top Fable 5 [high] 64.5% (leaderboard as of 2026-07-01 update) | run by Nebius; dataset usable for your own slice |
| SWE-Lancer (OpenAI) | 1,400+ Upwork tasks, about $1M payouts | IC tasks (a $50 bug fix to a $32k feature) graded by end-to-end tests; manager tasks pick the best of competing proposals, compared with the original hiring manager's choice | web/mobile | E2E tests verified three times; manager choice match | public task text | not retrieved (UNVERIFIED); abstract says frontier models failed most tasks (v4, 2025-05-29) | Harbor adapter `swelancer`; repo page unreachable, details UNVERIFIED |
| Terminal-Bench 4.0 | 66 tasks (4.0 removed 8, fixed 19-20; 2.1 had 89) | a terminal task in a container with a verifier; flat 8-hour agent timeout | mixed | verifier scripts | benchmark GUID and "never in training corpora" notice | Leaderboard: Sonnet 5.5 (max) via Claude Code 61.8% +/-2.9, 19.4B tokens, $7.3k (release 2026-09-28); Sonnet 5 12.4%. Anthropic reports 70.6% at peak effort (vendor) | Harbor, `claude-code` agent; some tasks need GPUs (Modal/Daytona) |
| DeepSWE (Datacurve) | 113 tasks / 91 repos (as of 2026-06-29) | original long-horizon tasks written from scratch, about 5.5x more code than Pro | TS, Go, Python, JS, Rust | hand-written behavioural verifier, binary | written fresh | no Sonnet row in the source I read (Fable 5 70%, Opus 4.8 59%) | leaderboard uses mini-SWE-agent; runnability for outsiders UNVERIFIED |
| FrontierCode (Cognition) | 150 tasks / 36 OSS repos (1.1: Main 100, Extended 150; a 2.0 with 132 private tasks reported by an aggregator) | built by 20+ maintainers, 40+ hours each, on their own repos | mixed | six dimensions: behavioural correctness, regression safety, mechanical cleanliness, test correctness, scope, code quality; a failed blocker scores zero; LLM judge on rubric criteria in Artificial Analysis runs | private tasks | Anthropic reports Sonnet 5.5 52.1% on Main at xhigh (vendor, via Vellum summary); Opus 4.8 Extended 51.8% | not runnable by outsiders as far as I found (availability not stated) |
| CursorBench | not stated; versions 3.x/4.0 | real sessions from Cursor's engineers, short prompts, ground truth linked via "Cursor Blame" | mixed | agentic graders | internal repos; one training leak admitted for a Grok model | Sonnet 5.5 55.5% (vendor-reported) | private |
| FeatBench | 157 tasks / 27 repos | feature implementation from a natural-language requirement ("vibe coding") | Python | tests | refreshed periodically | not retrieved | Harbor adapters `featbench` and `featurebench` exist |

Other Harbor adapters worth knowing (from the adapters directory, 85 listed): `multi-swe-bench`, `swebench_multilingual`, `swegym`, `swesmith`, `swtbench`, `tau3-bench`, `theagentcompany`, `cooperbench`, `aider_polyglot`, `gso`.

### 2.2 What the table says about Sonnet-class numbers

- Scores depend more on scaffold than the tables suggest: the same Sonnet generation sits at 43.6% (Scale, SWE-agent/mini) and 50.0% (Red Hat, Claude Code, ansible subset only) on Pro, and at 71.4% vs 79.6% on Verified. These come from different task subsets and runners, so they are not comparable; they only show that any absolute number from a leaderboard does not transfer to his setup. Only his own before/after matters.
- Anthropic stopped putting SWE-bench in the Sonnet 5.5 announcement and reports Terminal-Bench 4.0, FrontierCode 1.1, CursorBench 4.0, GDPval-AA, OSWorld (summary read through WebFetch and the Vellum recap; the Anthropic page is the source of "no SWE-bench numbers").
- Community signal: the headline SWE-bench Verified board is frozen (last entry 2026-02-26 in `swe-bench.github.io/data/leaderboards.json`), and the replacement metrics are either private (FrontierCode, CursorBench), fresh-window (SWE-rebench, SWE-bench-Live) or very expensive (Terminal-Bench 4.0).

### 2.3 Running one of these through Claude Code itself

Existing harnesses:

- **Harbor** (`harbor-framework/harbor`, from the Terminal-Bench team; official harness of Terminal-Bench). Agents include `claude-code`, OpenHands, Codex CLI, mini-SWE-agent. Datasets via adapters: SWE-bench Verified (500 tasks, `swebench-verified`; the adapter's own parity table shows terminus-2 with claude-sonnet-4-5: 70.0 original vs 68.6 Harbor; openhands with claude-sonnet-4: 66.8 vs 67.0), SWE-bench Pro (`swebenchpro`), Multilingual, SWE-Lancer, tau3-bench and others. Local Docker by default; Daytona, Modal and others for scale; `--n-concurrent 4` in the local example. The README's Terminal-Bench 4.0 example is `harbor run -d terminal-bench/terminal-bench@4.0.0 -e modal -a claude-code -m anthropic/claude-sonnet-5 -k 5`.
- **Claude Code authentication in Harbor** (read from `src/harbor/agents/installed/claude_code.py`): default is `ANTHROPIC_API_KEY`. `CLAUDE_FORCE_OAUTH=<truthy>` drops the API key and uses `CLAUDE_CODE_OAUTH_TOKEN`, so the subscription is usable. It never reads or copies `~/.claude/.credentials.json`. It runs `claude --verbose --output-format=stream-json ... --print`, default permission mode `bypassPermissions`, sets `IS_SANDBOX=1`, copies a skills directory into `$CLAUDE_CONFIG_DIR/skills/`, writes MCP servers into `.claude.json`, accepts a settings JSON via `--settings`. No explicit hook handling: hooks inside the settings JSON would probably pass through (inference). Whether a project-scope `CLAUDE.md` and `.claude/` in the task checkout are honoured, and whether GSD slash commands run, is UNVERIFIED and has to be spiked.
- **Other harnesses**: mini-SWE-agent and SWE-agent (bash loop, API via litellm; not the Claude Code CLI, no subscription path found), the official `swebench` CLI (`swebench infer ... -m <model>` with mini-SWE-agent, `swebench eval` for grading, 120 GB disk / 16 GB RAM / 8 cores recommended), `sb-cli` (AWS grading), OpenHands benchmarks. Inspect and podman are not installed on his machine (his doc); Docker 29.9.2 is.
- **His own skill-bench**: no SWE adapter, but its project-task format matches. It runs `claude -p` under the subscription login with config arms. What it lacks is a per-task Docker environment for the agent: today the agent works in a `git archive` of the base commit on the host, with `setup` commands run once.

Subscription and policy facts (primary sources):

- Anthropic's help article 15036540, update 2026-10-07: Agent SDK and `claude -p` usage signed in with the Claude plan still draws from subscription limits; the June 15 plan to move it to a separate monthly credit was paused. Third-party blogs written in May still describe the split as happening; the help page is the authority. Re-read it before each large run.
- Monthly API credits (help article 17154008, 2026-10-07): Max 5x $100, Max 20x $200, Team up to $500 pooled; cover the API, Agent SDK, Managed Agents and playground, not Claude Code; do not roll over; need a linked Console organization. These can pay a user simulator or LLM judge through an API key without touching the subscription.
- `code.claude.com/docs/en/legal-and-compliance`: OAuth is for subscription purchasers' ordinary use; an end user may sign in to the unmodified Claude Code binary with their own subscription, including on a platform that hosts it; advertised limits "assume ordinary, individual usage of Claude Code and the Agent SDK". A 17-hour parallel batch under one login is not prohibited by that text but is the case "ordinary individual usage" is least likely to cover. Practical risk is hitting the 5-hour and weekly windows, not a policy breach. I could not find any published token figure for those windows.
- Needs an API key: any LLM simulator or judge (tau3-bench needs `OPENAI_API_KEY` for its user simulator by default, parity runs used gpt-5.2; LHAW needs `LLM_API_KEY`), mini-SWE-agent via litellm, Docker-hosted frameworks that do not use the `claude-code` agent. The SWE-bench grading harness itself needs none.

### 2.4 Wall time and token cost per task

No source gave a clean Harbor + Claude Code + Sonnet time-per-task figure. What exists:

| Anchor | Figure | Source quality |
|---|---|---|
| mini-SWE-agent, Claude 4.5 Sonnet (high), Verified | $0.66 per task | primary (`leaderboards.json`) |
| Claude Code, Sonnet 4.6, Pro ansible subset (96 tasks) | $184 total = $1.92 per task | Red Hat repo table, method not explained |
| Claude Code, Opus 4.8, Verified (500) | $395 = $0.79 per task | same repo; seems low next to the Pro row, UNVERIFIED |
| Claude Code row on SWE-rebench | $3.39 per problem (model not stated) vs $1.43 for Sonnet 5 [high] in Nebius's scaffold | primary leaderboard, 2026-07-01 |
| Harness overhead | tool schemas and system prompt: Claude Code 16,581 tokens per turn, OpenCode 7,025, mini-SWE-agent 829; cost per task varied up to 3x across harnesses on Verified with no accuracy gain beyond 2 points | secondary (aiweekly summary of a VentureBeat story on a Shandong University study, 2026-10-24), UNVERIFIED |
| Time | Harbor SWE-bench guide says 10-30 minutes per instance (search snippet, page now 410); Red Hat Opus 4.6 on its own set: mean agent time 354 s | secondary |
| Terminal-Bench 4.0, Sonnet 5.5 (max) Claude Code | $7.3k for 19.4B tokens on the leaderboard run; if 5 trials of 66 tasks this is about $22 per trial (trial count not stated, inference) | primary for the totals |
| His own | bare Sonnet ledger-01 $0.61, 173 s; upstream GSD $2.31 on that scenario; toy task through GSD $1.81, 336 s | his docs |

His framework (discuss, plan, pre-mortem, parallel executors, review) will cost more per task than bare Claude Code. His own GSD-to-bare cost ratio on ledger-01 was 3.8x (from an invalid run, so a floor on what a complete GSD run costs); a config-only arm was 1.17x. I use $2 per run (bare to light framework) and $4 per run (full framework) below. That is an assumption, not a measurement.

## 3. Statistical power for a SWE-style A/B

Formula from `docs/harness-benchmark.md` section 4: paired per-task difference, variance 2p(1-p)/k, SE = sd/sqrt(N), minimum detectable effect (80% power, 5% two-sided) about 2.8 SE. It depends on N x k (task count times runs per task per arm).

Control: I simulated it (`/tmp/harness-research/power_sim.py`). Tasks get per-trial pass probability p_i from a Beta distribution, arm B = arm A + delta clipped to [0,1], t-test on per-task differences of trial means, 400 repetitions.

| Task mix | mean p(1-p) | kN per arm for 10 pts | kN per arm for 5 pts |
|---|---|---|---|
| all tasks at p=0.5 (his worst case) | 0.25 | about 390 (sim at 400: power 0.81) | about 1,570 (sim at 1,500: 0.81) |
| mid-band, Beta(4,4) | 0.22 | about 345 (sim at 400: 0.87) | about 1,380 (sim at 1,500: 0.81) |
| bimodal, Beta(0.6,0.4), mean 0.6 | 0.12 | about 190 analytic, but sim at 200: 0.61, at 400: 0.89 | about 750 analytic, but sim at 1,500: 0.92 |

The simulation agrees with the analytic formula for the first two rows. The third row misses the analytic figure because of a ceiling effect: tasks already near p=1 cannot gain a uniform +10 points, so the realised mean shift is smaller. Real SWE-bench task pools look like the bimodal row (many tasks almost always pass, many almost never), which means the "easy" tasks add cost and no power. His own calibration idea (keep tasks with historical pass rate 30-70%) is the right lever.

Reading it for concrete subset sizes (kN per arm):

| Design | Runs per arm | Detectable at 80% power | Cost per arm at $2 / $4 per run | Agent time per arm at 10 / 25 min per run, 4 parallel |
|---|---|---|---|---|
| 50 tasks x k=2 (cheap screen) | 100 | about 14-20 pts | $200 / $400 | 4 h / 10 h |
| 100 tasks x k=4 or 200 x k=2 | 400 | about 7-10 pts (the 10-point target) | $800 / $1,600 | 17 h / 42 h |
| 200 tasks x k=4 | 800 | about 5-7 pts | $1,600 / $3,200 | 33 h / 83 h |
| 300 tasks x k=5 | 1,500 | about 3.5-5 pts (the 5-point target) | $3,000 / $6,000 | 63 h / 156 h |

A first A/B needs both arms; later runs need only the new arm if the baseline arm is stored and the model id and CLI version are unchanged (skill-bench already refuses mixed model ids). Concurrency on his machine: 16 cores, 30 GB RAM of which about 12 GB available now, 187 GB free disk; the full SWE-bench image set is recommended at 120 GB, so pull only the chosen tasks' images. His own brief records memory dropping under 100 MB with the benchmark at 2.8 GB, so 4 parallel Docker runs is the realistic ceiling, not 8.

Independent corroboration of how small the signal is (secondary source, UNVERIFIED): ten reruns of the same configuration on about 447 Verified tasks gave score spreads of 2.2 to 6.0 points; on the 45 hardest tasks, swapping harness changed which problems were solved about as often as rerunning the identical setup (13%). So a single full-set Sunday run, one arm each side, cannot resolve a 5-point change.

What a Sunday leftover can buy: I cannot convert API-equivalent dollars to subscription capacity. His 30-day GSD subagent spend (about $1.7k) suggests a 400-run, $800-1,600 arm is roughly half to one month of heavy use. A weekly run of that size is unlikely; a small weekly canary plus a large run after major changes is the realistic split.

## 4. What SWE-bench-style tasks can and cannot tell him about his framework

What they can show: whether the framework as a whole made ordinary engineering worse (a regression guard), with an external anchor and tasks he did not write; cost and turn overhead per resolved task (overhead tokens are near-deterministic in his data: within-task cost CV 0.04); pass^k consistency if k is at least 3.

What they cannot, with the evidence:

1. **Discuss phase.** Every SWE-style task is one problem statement and one autonomous rollout. SWE-bench-Live's protocol says so outright (agent sees only `problem_statement`, single rollout). `claude -p` has no human. The discuss phase either gets skipped or the agent answers its own questions, so the part he most wants measured never runs. Verified was filtered to well-specified issues; Pro goes further by rewriting each issue into a problem statement plus requirements brief plus interface, which makes it more specified, not less (Scale methodology).
2. **Intent alignment.** The grader is hidden tests derived from the merged PR. It checks behaviour, and Pro's pass-to-pass tests catch regressions. It does not check scope, convention fit, helper reuse or product judgement. FrontierCode and CursorBench exist because tests alone did not capture "would a maintainer merge this": FrontierCode scores scope and code quality, and the same model scores far lower there than on test-only suites (51.8% Extended vs 69.8% Pro-ansible for Opus 4.8, different task sets, so directional only).
3. **Multi-phase work and parallel executors.** SWE-bench Pro's average gold patch is 107 lines across 4.1 files, Verified is smaller. Bare Sonnet already clears a 1.4k-line feature in his scenario. Planning, phase files, pre-mortems and executor fan-out earn their cost only where one context cannot hold the work; none of these benchmarks is built to cross that line. DeepSWE (about 5.5x the code of Pro) and Terminal-Bench 4.0 are the closest on size, and neither is repo-PR work with an owner.
4. **Prior evidence that harness changes barely move SWE scores:** his 580-run result; AGENTbench (context files, no gain, +20% cost); the Shandong and Berkeley HarnessTax studies above (secondary). Expect a SWE-style benchmark to say "no change in pass rate, higher cost" for most harness changes, which is a legitimate result but not an alignment measurement.
5. **Contamination and drift.** Verified is compromised by OpenAI's account. Pro's public set is legally GPL but still public. Fresh sets (SWE-bench-Live, SWE-rebench) change every month, so a week-to-week comparison requires freezing a slice yourself and using only tasks created after the model's training cutoff.

### Benchmarks and methods that do measure intent with a simulated user

- **Ambig-SWE** (arXiv 2502.13069, ICLR 2026): underspecified variant of Verified with an interactive simulated user; interaction recovered the information, up to 74% improvement over non-interactive; models were poor at detecting that an instruction was underspecified.
- **LHAW** (Scale AI, arXiv 2602.10525, v1 2026-02-11): a pipeline that removes information along Goals, Constraints, Inputs and Context at set severities and labels each variant outcome-critical, divergent or benign by running trials. Released 285 variants from TheAgentCompany, SWE-Bench Pro and MCP-Atlas; the repo ships 100 SWE-Bench Pro variants over 75 tasks. The simulated user is an LLM reached through an MCP `ask_user` tool; metrics are Ask% (share of trials that ask), questions per trajectory and pass@3 gain per question. Code MIT, data CC BY 4.0. Its SWE-Bench Pro runs use a SWE-agent fork and Modal, not Claude Code, but an MCP tool is also something Claude Code can be given (`--mcp-config`), so the discuss phase could be wired to it. Needs `LLM_API_KEY` for the simulator (could be paid from the Max API credits).
- **Ask or Assume?** (arXiv 2603.26233, v3 2026-09-07): underspecified Verified variant, simulated user (GPT-5.1) that knows the full issue and answers only from it; a scaffold that separates underspecification detection from coding reached 69.40% resolve.
- **Dialogue SWE-Bench** (arXiv 2606.13995, 2026-06-12): persona-grounded user simulator, dialogue quality scored automatically; found dialogue skill is distinct from coding skill and stronger coders are not always stronger partners. Task count not on the abstract page.
- **ClarEval** (arXiv 2603.00187): clarification skill of code agents, penalises redundant questions (details unread, only the search summary).
- **tau-bench family** in Harbor as `tau3-bench`: 375 tasks (airline 50, retail 114, telecom 114, banking_knowledge 97), LLM user simulator, pass^k reported, binary reward. A customer-service domain, not code; relevant as a method for pass^k with a simulated user, and Harbor already supports Claude-based agents on it. The agentic benchmark checklist (arXiv 2507.02825) notes a trivial agent passed 38% of tau-bench tasks, so a no-op control is mandatory.
- **How his harness would score intent without a judge** (his own sections 6 and 8): hidden-requirement pass rate (requirements findable only in repo docs or ADRs), and for single-prompt runs "found the requirement in the repo or stated its assumption".

## 5. Building a benchmark from his own repos: options and prior art

Prior art for "tasks from real work with a hidden oracle":

| Work | How tasks are made | Take-away for him |
|---|---|---|
| SWE-bench collect pipeline | scrape PRs that touch tests; F2P/P2P from running tests; README says support for questions about creating instances is temporarily paused | the format he already mirrors; do not rely on upstream support |
| SWE-bench-Live + RepoLaunch (arXiv 2603.05026, NeurIPS 2026 poster) | an LLM agent builds a runnable container for any repo and commit; one commit per repo is built and other commits are checked out from that image; README claims at least 98% success with 82% lower LM cost and 78% lower image storage on 856 issues from 93 repos | removes the per-repo environment bottleneck, which is the blocker for running agent work inside Docker |
| SWE-smith (about 52k instances, 250+ environments, Ubuntu + Docker) | synthesises bugs by breaking tests in a repo environment, then writes issue text | cheap volume, but synthetic bug-fix, not feature or intent work; useful for filler tasks, not for the owner-intent tier |
| SWE-rebench (21,000+ Python tasks, Nebius) | continuous scrape and filtering | a source of fresh slices; Python only |
| CursorBench | real engineer sessions; "Cursor Blame" links committed code to the agent request that produced it, so prompt and ground truth are paired automatically; prompts deliberately short | the closest analogue to his goal: his Claude Code transcripts plus git history already pair "what I typed" with "what I merged" |
| FrontierCode | maintainers build tasks on repos they maintain, 40+ hours each, six-dimension grading with blocker criteria, private | the grading design to copy (scope, conventions, regression, test quality), not the authoring cost |
| DeepSWE | tasks written from scratch with hand-written behavioural verifiers | what "original tasks" cost; 113 tasks |
| LHAW | programmatic removal of requirements from a well-specified task, validated by agent trials | a recipe that turns each captured task into an underspecified variant without new authoring |
| his `bench-capture` | one finished hard task to one validated project task | built, unused (zero tasks) |

Practical routes, cheapest first:

1. Capture by hand with `bench-capture` as hard tasks finish. Cost per task is small; the supply is slow and biased to what went wrong, which is the right bias (hard, system-specific). Risk: the skill's trigger is human-judgment-based and nothing has fired in the repo's history.
2. Mine the merge history automatically: a script lists merged PRs with tests in his projects, builds an environment (RepoLaunch-style or the project's `setup`), and drafts a candidate task (base, fix, tests as overlay). He keeps only those where Sonnet bare fails or is inconsistent (his own gates G1-G4) and writes the owner-voice prompt. This is the CursorBench pairing done offline. Needs care: his work is unit tests and Python plus whatever each project uses; many of his repos may lack fail-to-pass tests.
3. Make the hidden-requirement tier from `ledger-01`'s design: short prompt, requirements only in the repo's docs, scored per requirement. Then apply LHAW's removal recipe to produce an ask-or-assume variant.
4. Add the FrontierCode-style non-test checks he already lists (diff touches only allowed paths, an existing helper reused, dependency direction) so scope and convention are scored deterministically.
5. Prefer a rolling refresh: tasks from the last N weeks only, so the set cannot be memorised and the model cutoff is always before the task.

## 6. Options considered, with fit reasons

Fit means: does it measure what he said he wants (real multi-step work, alignment to owner intent inside his harness), does it run through Claude Code on the subscription, is a 10-point change detectable at a cost he can pay.

| Option | Measures his goal? | Claude Code + subscription | Cost of a 10-pt-capable arm (400 runs) | Main problem |
|---|---|---|---|---|
| A. SWE-bench Verified (his proposal) via Harbor `claude-code` | No: well-specified, no human, Python, contaminated, board frozen | Yes (OAuth token) | about $800-1,600 | measures the model; OpenAI retired it; harness effects near noise |
| B. SWE-bench Pro subset (stratified, or the 51 `hard`) via Harbor | Partly: bigger patches, 4 languages, requirements and interface given (so less intent) | Yes | about $800-1,600 | still no discuss phase; public set |
| C. LHAW-style underspecified Pro variants with `ask_user` simulator | Yes for the discuss phase and "ask or assume" | Feasible through MCP, needs porting and an API key for the simulator | 75 tasks x 2 arms x k=3 is about 450 runs | small base set; scaffold is not Claude Code; unspiked |
| D. SWE-bench-Live MultiLang or SWE-rebench fresh slice, frozen after the cutoff | No (same limits as B), but low contamination | Yes via Harbor-style container | same as B | slices change monthly; comparability needs a frozen slice |
| E. Terminal-Bench 4.0 via Harbor | Partly (multi-step, long) | Yes, official `claude-code` agent | too high: Sonnet 5.5 max leaderboard run $7.3k / 19.4B tokens | not repo-PR work; GPU tasks; not about owner intent |
| F. DeepSWE / FrontierCode | Closest public analogues (size; merge-worthiness) | FrontierCode private; DeepSWE runnability UNVERIFIED | n/a | cannot rely on access |
| G. Own-repo replay: `bench-capture` plus merge-history mining, hidden requirements, scope and convention checks | Yes, by construction | Yes, already runs under the subscription | about $0.1-2 per run (his baseline $0.09) so 400 runs is $40-800 | the supply of tasks (none yet) and per-task environment for non-trivial repos |
| H. SWE-Lancer | Partly (manager tasks choose proposals: a weak intent proxy) | via Harbor adapter | unknown | details UNVERIFIED |

## 7. Ranking by fit

1. **Own-repo replay (option G), extended with short owner-voice prompts, hidden requirements findable only in repo docs, scope and convention checks, and, later, a simulated user for the discuss phase.** The only option whose construct is his construct. It runs in the harness he already has (subscription login, config arms, cumulative cost, noise reporting). Cost per run is one to two orders of magnitude below SWE-style runs, so the 400-run, 10-point arm is $40-800 instead of $800-1,600 and a 5-point arm becomes affordable. The risk is supply: zero tasks exist, so the first deliverable is a mining script and a first batch of 30-60 tasks selected to sit in the 30-70% pass band.
2. **LHAW-style underspecified variants on SWE-bench Pro, and a Pro subset run through Harbor `claude-code` as the external regression check.** This is the nearest public benchmark that exercises the discuss phase (the simulated user, the ask-or-assume decision, the removal recipe) and Pro gives bigger, multi-file, multi-language tasks with F2P and P2P tests. Caveats: the public Pro set is public; the LHAW scaffold and simulator must be ported to `claude -p` with an MCP tool (unspiked); no result for Claude Code on it exists, so a pilot of about 20 tasks is needed before spending $800+.
3. **A frozen fresh slice (SWE-bench-Live MultiLang or SWE-rebench, tasks created after Sonnet's cutoff) through Harbor `claude-code`, as a small recurring canary.** Fresh data is the only public answer to the contamination that sank Verified, and it keeps a "did I get worse at ordinary engineering" signal. It does not test his framework's distinguishing features, so it stays a guard, not the main benchmark. Size it for cost, not for effects: 100 tasks x k=2 detects only about 14-20 points, which is catastrophic loss, nothing finer.

Not recommended as the main benchmark: Verified, Lite, Full (contaminated, frozen, Python-only); Multimodal (front-end screenshots); Terminal-Bench 4.0 (cost, wrong construct). SWE-Lancer needs a closer read before it can be ranked.

## 8. Open items before committing to anything

- Spike Harbor with the `claude-code` agent and `CLAUDE_FORCE_OAUTH=1` on 3 tasks: does a project `CLAUDE.md`, `.claude/` directory and hook load inside the task container, does a GSD flow survive `claude -p`, what is the real per-task wall time and cost for Sonnet. Replaces every estimate in section 2.4.
- Read the current limits behaviour of the subscription over a multi-hour parallel run on his plan; no token figure is published that I could find.
- Confirm SWE-bench-Live and SWE-Lancer leaderboard numbers and Terminal-Bench 4.0 trial count (not retrieved).
- Confirm whether FrontierCode or DeepSWE can be run by outsiders.
- Decide the first decision rule before the first run (his doc section 9): cost ratio and non-inferiority margin.

## 9. Sources

- forge: `docs/harness-benchmark.md`, `docs/harness-decision-brief.md`, `benchmarks/skill-bench/README.md`, `skills/bench-capture/SKILL.md`, `skills/bench-capture/scripts/capture.py`.
- SWE-bench leaderboards data: `https://raw.githubusercontent.com/SWE-bench/swe-bench.github.io/master/data/leaderboards.json` (read 2026-11-01); `https://www.swebench.com/verified.html`; `https://github.com/SWE-bench/SWE-bench` (README, Multimodal v2 news 2026-09-01); HF datasets-server statistics for `SWE-bench/SWE-bench_Verified`, `_Multilingual`, `SWE-bench/SWE-bench`, `_Lite`, `_Multimodal`, `ScaleAI/SWE-bench_Pro`.
- OpenAI, "Why we no longer evaluate SWE-bench Verified", 2026-02-23: `https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/` (via search summaries; direct fetch 403).
- SWE-bench Pro: `https://labs.scale.com/leaderboard/swe_bench_pro_public` (scraped 2026-11-01), arXiv 2509.16941, `https://scaleapi.github.io/SWE-bench_Pro-os`.
- SWE-bench-Live: `https://github.com/microsoft/SWE-bench-Live` (news to 2026-09-25), arXiv 2505.23419 (paper abstract not re-fetched; counts from the README and search).
- SWE-rebench: `https://swe-rebench.com/` (window 2026-05-15 to 2026-07-01), arXiv 2505.20411.
- Terminal-Bench: `https://www.tbench.ai/leaderboard/terminal-bench/4.0`, `https://www.tbench.ai/news/terminal-bench-4-0`, `https://www.tbench.ai/docs/run-terminal-bench-2-1` (page content now 4.0 text).
- Anthropic Sonnet 5.5 announcement `https://www.anthropic.com/news/claude-sonnet-5-5` (released 2026-09-28 per the page) and Vellum recap `https://www.vellum.ai/blog/claude-sonnet-5-5-benchmarks-explained`.
- Harbor: `https://github.com/harbor-framework/harbor`, `src/harbor/agents/installed/claude_code.py`, `adapters/swebench`, `adapters/tau3-bench`, adapters directory.
- Red Hat coding agent bench: `https://github.com/redhat-et/coding_agent_bench`.
- FrontierCode / DeepSWE: `https://capitalandcompute.net/blog/deepswe-vs-frontiercode/` (secondary), Cognition post `https://cognition.com/blog/frontier-code` (not fetched), CursorBench `https://cursor.com/blog/cursorbench`.
- Underspecification: arXiv 2502.13069 (Ambig-SWE), 2602.10525 and `https://github.com/scaleapi/lhaw` (LHAW), 2603.26233, 2606.13995, 2603.00187.
- SWE-smith `https://github.com/SWE-bench/SWE-smith`; HAL SWE-bench Verified Mini `https://hal.cs.princeton.edu/swebench_verified_mini` (50 random tasks; no correlation figure given).
- Subscription and policy: `https://support.claude.com/en/articles/15036540` (update 2026-10-07), `https://support.claude.com/en/articles/17154008` (API credits, via search), `https://code.claude.com/docs/en/legal-and-compliance`.
- Harness-cost study (secondary): `https://aiweekly.co/alerts/shandong-study-fancier-coding-harnesses-triple-cost-not-accuracy` (2026-10-24).
- Power check: `/tmp/harness-research/power_sim.py`. A uniform-delta simulation flatters real power, because real harness effects differ by task; treat the kN figures as lower bounds.
