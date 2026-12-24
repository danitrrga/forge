# Repo harness: stop hook, doc links, doc index, archive banner, cost labels

Read on 2026-12-21. "Theirs" is marshal-factory-v2 at `641b310`, "ours" is forge and the fwx repository (paths under `fwx:`).
Session counts come from about 1,350 Claude Code transcripts of the two repositories on one machine (a transcript copied into two folders counts once).

## 1. Stop hook

**Theirs.** `.claude/settings.json` has one `Stop` row, timeout 180 s, running `.claude/hooks/check-on-stop.sh`:
- Exits 0 at once when no `*.ts, *.tsx, *.js, *.mjs` file differs from HEAD and none is untracked. It looks at **uncommitted** work only: an agent
  that commits before it stops is never checked.
- Otherwise `bun run typecheck && bun run lint`. No tests. On a failure: last 60 log lines to stderr, exit 2, which sends the agent back.
- No loop guard of its own. A comment says a repeated block still runs and "the harness caps consecutive blocks". Claude Code's reference
  confirms a cap of 8, reset by each tool call (https://code.claude.com/docs/en/hooks, "Stop input").
- `Stop` fires at the end of **every turn**, not of the session; subagents fire `SubagentStop`, which theirs does not hook (same page).

**Ours today.** `githooks/pre-commit`, `commit-msg` and `pre-push` run `forge lint`, which is the personal-data check, not a code lint. No code
linter or type checker runs anywhere (`checks.yml` and `githooks/ci-local` name no pyflakes, ruff or flake8). Tests run in CI on the PR.

**Failed pull-request runs of the `CI` workflow.** They exist: forge 141 (2026-10-28 to 12-21, beside 897 green), fwx 3 (beside 38 green).
Read: forge's newest 60 (12-13 to 12-21) and fwx's 3, on 22 branches; 27 of the 63 are one branch (phase 14).
Cost of each: the run took a median of 3 min (6 to 8 since 12-19); from its start to the branch's next green run, a median of 17.5 min, at most 171.

| What a hook of under 30 s would run | Runs of 63 it would have turned green |
|---|---|
| `forge lint` as it is | 0 |
| plus the test files that were touched or share a touched module's name, when they take 30 s or less in CI | 0 proven; in at most 7 it would have shown part of a red that had other causes |
| plus the static scan `scripts/dev/posix_calls.py --all` (1.4 s here) | 10, and 1 more beside an infrastructure failure |
| plus fwx's `test_rounds.py` and `test_stages.py` (2 to 3 s each) on every change | 2, and part of a third |

- **Why the touched tests give 0.** The quick ones that were red were red only on the runner, as their fix commits say: `cdf925b4` "red on Linux CI ...
  green on Windows" and `7e27f027` "GitHub's runner prints none" (49960766082, 49961559769, 49962387131), `90e37ffa` a depth-1 clone (50483119271),
  `63cba8ac` `/toy` not writable (50073967124), `a06ac7e8` "no longer depend on the machine" (49681781621). 50396758548 is a `ctypes` name imported
  only on Windows. The other touched ones take 39 to 157 s (`test_wave_review` 74, `test_new` 75, `test_publish` 81).
- The at most 7: 49831368459, 49863615751, 49889942278, 49900288415, 49903316083, 50523837113, 50530643695.
- **The one repeated, cheap failure** is `test_posix_calls.py`, "the real tree passes with its baseline": 49261475422, 49265369471 (one branch);
  49299316312, 49300312305, 49301307621 (one); 49906349098, 49908966561 (one); 50309055674, 50311562755, 50312979485, 50314439958 (one). Four
  branches, pushed 2 to 4 times each with the same line still red; 3 to 42 min to the next green. The whole test takes 68 s on this Windows
  machine and 6 s in CI; the scan alone 1.4 s. Neither the git hooks nor `AGENTS.md` names it.
- `test_rounds` and `test_stages` ("lib/ never names the audit file"): 49263153484, 50886287053, and part of 49437068448.
- A pyflakes-style lint would have caught 1: 50840616887, `NameError: name 'skip' is not defined`.
- Not code: 49898767375 (a Docker pull and zizmor), 41817610574 (exit 77 read as a failure).
- Agents commit and push inside one turn, so a hook with their condition (diff against HEAD) would have been silent for these runs.

**Against ADR 0012** ("Do not add a hook for an idea that a script or a rule in a workflow can carry"): the only check with cases behind it is
one script, which a commit or push hook or a line in a brief can also run. With their early exit a turn with no code change costs two git
commands (0.6 s here), every turn, in every session.

## 2. Doc links

Scan of every tracked `.md`, code fences removed, forge 179 files and fwx 58.

| | relative links | broken | repo paths in backticks | unresolved |
|---|---|---|---|---|
| forge | 10 | **1** | 951 | 445 |
| fwx | 17 | 0 | 56 | 1 |

**Really broken**
- `.apex/durable/memory-health-gate.md:22`, link to `../config/memory-known-empty.json`: broken since the file was published there (`94ac7f47`, 12-20).
- Five backtick paths to a document that now lives in `.apex/durable/`: `config-architecture.md:100`, `config-architecture.md:748`,
  `modes-design.md:406`, `modes-design.md:626`, `toolchain-design.md:276` (all in `.apex/durable/`, all saying `docs/<name>.md`).
- `.apex/project.md:17` names `tree.excalidraw`; the file there is `progress.excalidraw`.
- Outside git, so no test over tracked files can see them: the machine's private instruction file, loaded in every session, cites
  `docs/verifying-a-change.md` and `docs/config-architecture.md` (both moved to `.apex/durable/`) and `scripts/dev/gate.py` (gone); the
  generated `.claude/AGENT-SYSTEM.md:394` cites `docs/config-architecture.md`.

**False alarms or deliberate** (the rest of the 446): 328 in `.apex/milestones` and `.apex/research`, mostly paths of other repositories or of plans;
94 in `.apex/durable` less the five above, mostly designs citing deleted files, many marked "(in the data history)"; 6 in ADRs that
name what they replaced; 16 in benchmark tasks (toy repositories); `docs/harness-facts.md:198` (a plugin schema path); `fwx:skills/factory-issue/SKILL.md:13`
(`data/mechanical.tsv`, "not written yet" in the same line). In `AGENTS.md`, `README.md`, `CONTRIBUTING.md` and `docs/`, no real broken path.

**Tests that cover a part**
- `tests/test_agent_guide.py`: each FAIL line's `docs/agent-guide.md#...` anchor exists; `AGENTS.md` names the guide. No general link check.
- `tests/test_stale_fwx_refs.py`: `scripts/...` paths cited by `AGENTS.md`, `README.md`, `githooks/ci-local` and the scripts of `scripts/dev` and
  `scripts/maintenance` are tracked.
- fwx's `test_plan_form.py:193`: a plan's cited file exists.
- **We had a wider one and deleted it.** `plugins/fwx/tests/test_session_text.py:223`, "every plugin path a text cites is a file", caught 3 dead
  references in PR 299 (`456749fe`). It went on 2026-12-07 with 43 test files in `6490a68e`: "prose and wording checks ... that fail for reasons
  unrelated to what forge or fwx does for a user".

**A link-only test.** Theirs is about 25 lines for the links, plus a backtick check over two files only (`AGENTS.md`, `docs/conventions.md`). In our
Python about 20 lines plus a control. Today it would look at 27 links and report 1. **Would it have caught a past link that someone hit? No case
found.** The dead paths agents did try to open were backtick paths: `docs/AGENT-SYSTEM.md`, moved, was tried in 4 sessions between 12-02 and
12-08, each time inside a longer command that went on. PR 299's were backtick paths too.

## 3. "Read | When" index

**Theirs**: `AGENTS.md:61-75`, nine rows (document, when to read it), "Do not read them all up front".

**Ours**: `AGENTS.md` has "Layout" (folders), "Where things go" (where a new piece of code belongs) and pointers in the text: line 7 (the guide: setting up or
a doctor FAIL), line 89 (an ADR: the one that matches). `fwx:AGENTS.md:5` says "read the section you need, not the file". The engine's `docs/` has three documents.
- No pointer: `docs/harness-facts.md` (24 KB) is named by none of `AGENTS.md`, `README.md`, `CONTRIBUTING.md` or the guide. The seven designs in
  `.apex/durable` (270 KB) are named by none of them either.
- **Needless reading, no evidence**: `docs/agent-guide.md` (44 and 54 KB) was opened with the Read tool 12 times in 9 transcripts, 9 of them
  a part. The large designs: 1 partial read. What agents read most are the contexts and plans of the phase in hand.
- **Missing a document, weak evidence**: the moved `docs/AGENT-SYSTEM.md` above, which is a wrong path, not a missing index.
- It would **add** to a file already at 16.7 KB and loaded in every session: no present text does the same job, so nothing is replaced. ADR 0018
  says of `docs/` "there is no index", a decision it records on purpose.

## 4. "Do not follow as instructions" banner

**Theirs**: `docs/archive/README.md:3` and the last row of the index.

**No case found of an agent carrying out a closed or archived plan.** Searched: the main chats of the transcripts for old, stale, outdated, superseded,
archived, obsolete or closed plan, design, brief, context or spec (11 passages), and the issues, PRs and commit messages of both repositories. The nearest two:
- 2026-12-02: an outside reviewer read an outdated design document and reported a false finding; it was rejected in that round. A design, not a closed plan.
- 2026-12-08: the plan of the open phase 03 was stale; the orchestrator saw it before running and planned again. A banner on closed plans does not touch it.

Closed phases have mostly left the tree: the folders in `.apex/milestones/v2/phases` say "not started", "paused" or are open. Of the designs in
`.apex/durable`, `modes-design.md` and `toolchain-design.md` say their state at the top.

## 5. Cost labels

**What `fwx:lib/fwx/execute/cost.py` prints** (`block`, line 490, at most 8 lines):
- `:498` `cost: total $X (Claude API list price, tokens as the transcripts say), wall ...`: **the only line with the label**.
- `:100` (`figure`) `<model> <n> tok $X`, in the orchestrator, subagents and workers lines; `:449` the cache rewrites. No label, but always under `:498`.
- Gemini seats: "not priced: no token data". A model of no known family: `no price for <model>`, never $0.

**Where it shows**: the terminal of `wave close` and `wave cost` (`fwx:lib/fwx/commands/wave.py:303,333`), so the chat that reads it. As JSON (`wave cost --json`,
and `research/cost.json`) the key is `usd`, with no label. Not in the part report template and not written to a PR body by code.

**Is the label carried?** Not once an agent retells it: of 32 chat lines with a dollar figure (5 sessions), 2 stand in a message that says what the price is.
Others read like spending: "Spend so far is $3.95", "Cost so far: $40.85", "phase 17's bill". PR 416's body says "total $83.42" with no label. `fwx:docs/agent-guide.md:630`
says "what a phase cost". The code never knows whether a run was on a subscription. **It can be misread; no case of anyone misreading it was found.**

**Theirs**: a turn records its credential; a subscription turn has no price at all ("never reads as a dollar amount, and never as $0", `docs/architecture.md:575`;
`turnSpendUsd`, `packages/db/src/spend.ts`) and shows tokens or "not metered". Adopting that would leave our comparison of phases without its unit.

**Pricing by family.** The runs in `.git/fwx/runs` (90) have 363 Claude worktrees, all with transcripts: `claude-sonnet-5-5` (7,763 calls) and
`claude-opus-5-5` (2,543), nothing else. All sessions of the two repositories add `claude-opus-5-6` (727), `claude-sonnet-5-6` (71) and `claude-haiku-5-5` (385).
- Against the official table (https://platform.claude.com/docs/en/about-claude/pricing): Opus 5.5 and 5.6 are both 4 / 20 / 0.20, Sonnet 5.5 and 5.6 both
  2 / 10 / 0.10. `PRICE` (`cost.py:35`) is right for them.
- **One real mispricing, tiny**: Haiku 5.5 costs five times more when the prompt is over 100,000 tokens, which `price` (`:85`) ignores. 120 of the 385 calls:
  $1.18 where the list says $3.17, beside about $2,950 for everything else.
- Would be wrong, but never used here: Opus 5 and 4.x (5 / 25), Sonnet 4.6 (3 / 15), Haiku 4.5 (1 / 5), Fable 5 and 5.1 (10 / 50).

## Unproven
- Run 50852983030: could not look at its log ("log not found"), and its job list now shows no failed job. It counts in the 63 and in no row.
- The 81 older failed forge runs were counted, not read. Before 12-20 the forge runs include fwx's suite.
- "Would have been caught" is judged from the log, the changed files and the fix commit; no old head was run again. Test times are CI's, from passing runs.
- Whether agents ran the touched tests before these pushes: not measured (some commit messages say so).
- Reads through the shell (`cat`, `sed`) are not in the counts of section 3; the banner search would miss a case nobody put in words.
