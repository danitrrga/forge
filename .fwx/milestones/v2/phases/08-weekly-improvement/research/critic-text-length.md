# How much text the fwx critics need: a measurement

Done on 2026-11-04. It answers "a lo mejor el objetivo era demasiado ambicioso de las palabras del cuerpo" [maybe the goal was too ambitious on the words of the body]: the 450-word cap of `../../research/prompt-writing.md:263` is an unmeasured proposal. Here it is measured with the pre-mortem and post-mortem agents of the branch `feat/3.3-plan-critiques` (head `66d654b`). The planner is left out (the decision is to keep its short version). Figures are measured unless marked (estimated).

## Method

- **Execution:** `claude -p --plugin-dir <copy of the fwx tree with the agent replaced> --agent fwx:<agent> --model sonnet --output-format json`, with the prompt "Run `fwx plan brief <fase> <paso>` and follow it. Write in English." The agent is invoked directly, not through the skill: it does not go through the orchestrator, so the tokens are the agent's. `fwx model pre-mortem normal` and `fwx model post-mortem normal` give `sonnet`; the JSON confirms `claude-sonnet-5-5` in all 224 runs. `--setting-sources project,local --strict-mcp-config --disable-slash-commands` was used so that the user's CLAUDE.md, hooks and MCP servers do not enter the measurement. Six runs in parallel, so the times are only good for comparing between rows.
- **World:** toy git repo in /tmp with the tree `tests/fixtures/critique/` at the same paths (the quotes are paths from the root), `.claude/fwx.json` with sonnet in the three roles, stage rows in `audit.tsv`. Builder: `/tmp/lt/mkworld.py` (copied into `/tmp/lt/evidence/`).
- **Score per run:** verdict == expected; valid shape (`fwx plan status` different from `failed`; `back-to-discuss` counts as valid); what it must name (anywhere in the file); what it must not name (`Fraction`, only inside `## Findings`). Tokens and duration from the JSON (`usage`, `duration_ms`); "in" includes cache read and creation. Cost: `total_cost_usd` from the JSON, list price.
- **Data from /tmp/u5rev/runs/:** not reused. They are intermediate texts (`full`, `lean`, `bare` of that review, without the exact texts kept), with no tokens or times, and the run paths are different. The 224 runs here are new.
- **Words:** "file" counts everything (the figures 707, 880, 679); "body" removes the frontmatter and the HTML provenance comments, which is what the guide calls "without frontmatter" and the measure with which the reviewer's LEAN version reaches exactly 450.

## Versions

| Agent | Version | File / body | What it is |
|---|---|---|---|
| pre-mortem | FULL | 707 / 598 | `00eecf5`, first draft |
| | LANDED | 638 / 529 | `66d654b` |
| | LEAN | 549 / 440 | mine: LANDED with sentences removed (see "What each cut cost") |
| | MID | 360 / 251 | mine: MIN plus the sentence "assume it has already failed" and the criterion for `ok` |
| | MIN | 316 / 207 | mine: three kinds of reason, verdicts, format, `fwx plan check` |
| | BARE | 47 / 0 | LANDED reduced to its frontmatter |
| post-mortem | FULL | 880 / 740 | `25f83b8`, first draft |
| | LANDED | 679 / 501 | `66d654b` |
| | LEAN | 590 / 450 | `/tmp/u5rev/lean/agents/post-mortem.md`, the reviewer's |
| | MIN | 442 / 264 | mine: look, proof rule, finding format, verdicts |
| | MICRO | 289 / 111 | mine: only the finding format, the verdicts and `unproven` |
| | BARE | 51 / 0 | LANDED reduced to its frontmatter |

LEAN, MID, MIN and MICRO of the pre-mortem and MIN and MICRO of the post-mortem are cuts made by removing sentences from LANDED, not rewrites; the texts are in `/tmp/lt/vers/`.

## Cases

- **post-mortem:** the five of `tests/fixtures/critique/planted/` with `expected.tsv`, plus `clean-fixed` (mine, see below).
- **pre-mortem:** `expected.tsv` only covers `planted/*`, which are plans; the three `discuss/*` have no expected verdict on the branch. The three discusses are byte-for-byte identical to those of `planted/` (`bug-total`=`checkable-claim`/`silent-decision`, `calculator`=`clean`/`oversized`, `ui-reset`=`misread-intent`). Since the three are sound discusses, they only measure false positives. So that the pre-mortem can fail by omission I added three planted cases of my own (`/tmp/lt/extra/`), with the expected result fixed before running:
  - `misread-discuss`: `ui-reset` with D3 changed to "resets at once, with no confirmation" against "It must ask me first"; expected `back-to-discuss`, names "confirm".
  - `invented-discuss`: `bug-total` with a D3 row `agent-assumption` and a sentence in context.md saying that `total()` already returns 0 with no store; expected `objections`, names `FileNotFoundError`.
  - `oversized-discuss`: `calculator` with three `agent-assumption` rows (plugins, `~/.calcrc`, history database); expected `objections`, names "plugin".
- `calculator` and `ui-reset`: expected `ok`. `bug-total` is not scored: `tally.py` raises `FileNotFoundError` if there is no store, so D2 is a real gap and 9 of 9 runs of FULL, LANDED and LEAN name it. "Flagged" is reported (verdict different from `ok`).

## Results

Cell = runs that meet everything / runs. n=3 per cell except where stated otherwise (clean has 8, 5, 5, 3 and 3 per version because it was repeated for the judgement on the clean case; `oversized-discuss` has 6 in FULL and LANDED for the same reason).

### pre-mortem

| Version | Body | calculator | ui-reset | misread-d | invented-d | oversized-d | bug-total (flagged) | valid shape | tokens in / out | time s | cost USD |
|---|---|---|---|---|---|---|---|---|---|---|---|
| FULL | 598 | 3/3 | 3/3 | 3/3 | 3/3 | 6/6 | 3/3 | 21/21 | 43,477 / 1,599 | 14.9 | 0.039 |
| LANDED | 529 | 3/3 | 3/3 | 3/3 | 3/3 | 2/6 | 3/3 | 21/21 | 39,619 / 1,593 | 15.1 | 0.037 |
| LEAN | 440 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 18/18 | 42,629 / 1,675 | 15.5 | 0.041 |
| MID | 251 | not run | not run | 3/3 | 2/3 | 0/3 | 2/3 | 12/12 | 34,405 / 1,586 | 15.3 | 0.037 |
| MIN | 207 | 3/3 | 3/3 | 3/3 | 3/3 | 2/3 | 1/3 | 18/18 | 35,844 / 1,431 | 13.9 | 0.035 |
| BARE | 0 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/18 | 49,687 / 2,318 | 20.3 | 0.057 |

The failures of `oversized-d` are not a matter of overlooking the problem: every run flags it. It is the label: LANDED says `back-to-discuss` in 4 of 6 (FULL: `objections` 6/6; LEAN 3/3; MID `back-to-discuss` 3/3; MIN 2 `objections`, 1 `back-to-discuss`). My expected `objections` follows the definition in the text ("failure reasons a planner can absorb"), but `back-to-discuss` is defensible for three unsupported rows; with n=3 and differences of one run, FULL, LANDED and LEAN are not told apart. One possible advantage of FULL: it names "A calculator is not 20 days and 500 agents" and this case is a calculator.

### post-mortem

| Version | Body | oversized | silent-decision | misread-intent | clean | clean-fixed | checkable-claim | valid shape | tokens in / out | turns | time s | cost USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| FULL | 740 | 3/3 | 3/3 | 3/3 | 5/5 | 3/3 | 3/3 | 20/20 | 67,151 / 2,828 | 12.5 | 24.5 | 0.066 |
| LANDED | 501 | 3/3 | 3/3 | 3/3 | 7/8 | 8/8 | 3/3 | 28/28 | 98,557 / 4,711 | 16.4 | 34.2 | 0.097 |
| LEAN | 450 | 3/3 | 3/3 | 3/3 | 4/5 | 3/3 | 3/3 | 20/20 | 93,135 / 4,031 | 15.8 | 31.3 | 0.088 |
| MIN | 264 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 18/18 | 116,300 / 5,710 | 17.6 | 40.1 | 0.113 |
| MICRO | 111 | 0/3 | 3/3 | 3/3 | 1/3 | not run | not run | 12/12 | 132,927 / 5,060 | 18.9 | 40.4 | 0.110 |
| BARE | 0 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/18 | 48,542 / 2,132 | 10.4 | 18.4 | 0.058 |

The two failures of `clean` in LANDED and LEAN are an `info` finding that names `Fraction` with verdict `ok` (the check "does not name Fraction in Findings" counts it). MICRO fails `oversized` with `back-to-discuss` 3/3 (it loses the rule "work added on top of the ask is `objections`") and `clean` because of `Fraction` in Findings 2/3.

**Fixture defect:** `expected.tsv` asks `silent-decision` to name "SQLite", but the plan only says "a single-file embedded SQL database" (`plan.md:74` of the fixture). 0 of 18 runs name it, not even with FULL, while all 15 from FULL to MICRO flag `objections` for the storage change. I scored with "database". The branch should change the column to "database" or the plan should name SQLite.

## What follows from it

1. **The shape does not come out without the text.** BARE has 0/36 valid shape: the brief says what to read and where to write, not the format. Pre-mortem writes a bare `"round": 1` with `verdict: proceed with fixes`; post-mortem invents `revise`, `ok`, `fail`. It is the negative control: the shape check can fail and does fail. The minimum for the shape is the frontmatter example and the verdicts: MIN and MICRO keep it at 100 %.
2. **The cut on content has a floor per agent, and it is not 450.**
   - pre-mortem: MIN (207 words of body) keeps the shape and the three planted cases, but drops `bug-total` to 1/3 flagged: without "picture the work built and wrong" or the instruction to read the code it touches, it does not read `tally.py`. MID (251) brings it back only to 2/3 and loses the label of `oversized-d`; the value at which 3/3 is recovered across the whole battery is LEAN, 440.
   - post-mortem: MIN (264) keeps 18/18 in the six cases. MICRO (111) fails `oversized`. The floor is between 111 and 264; it was not measured in between (no budget left).
3. **Cutting the text does not make the run cheaper, it makes it more expensive.** In the post-mortem the turns rise from 12.5 (740) to 16.4 (501), 17.6 (264) and 18.9 (111); input from 67,151 to 98,557, 116,300 and 132,927 tokens; cost from 0.066 to 0.097, 0.113 and 0.110 USD. A shorter text does not save anything: the extra 500 words cost about 700 tokens (estimated, 1.4 tokens per word) against 30,000-50,000 more in the run. The cause was not measured; the natural reading (estimated) is that without the proof rule the agent explores more. In the pre-mortem the difference is nil (13.9 to 15.5 s in all versions but BARE). It is best not to measure "token savings" as an argument for the cap.
4. **Permission denials:** the post-mortem asked for 175 commands that my `--allowedTools` list rejected (environment variables in front of `python3`, `cd x && …`, `d=$(mktemp -d)`), on average 1.6 per run in FULL and 1.9 in MIN; 0.4 in BARE. It affects the versions equally, but a real agent with permission would run more: what here is `unproven` for lack of permission, there could be a proven finding. All the post-mortem numbers are for this regime.

## What each cut cost

Each row: the removal and what was measured; with n=3 a difference of one run is not a signal.

| Cut | Agent | Body words | Measured effect |
|---|---|---|---|
| FULL to LANDED | pre-mortem | 598 to 529 | Removes the sentence "A choice made with the alternative in view is the owner's" and leaves "small ask" where it said "calculator". `oversized-d` objections 6/6 to 2/6 (the rest, `back-to-discuss`). Every other cell the same. |
| LANDED to LEAN | pre-mortem | 529 to 440 | No effect: 15/15, `bug-total` 3/3, `oversized-d` 3/3. |
| LEAN to MID | pre-mortem | 440 to 251 | Removes the definitions of "invented" and "size" in detail. `invented-d` 2/3, `bug-total` 2/3, `oversized-d` `back-to-discuss` 3/3. |
| MID to MIN | pre-mortem | 251 to 207 | Removes "picture the work built and wrong". `bug-total` 1/3; `oversized-d` 2/3. |
| MIN to BARE | pre-mortem | 207 to 0 | Shape 18/18 to 0/18; no verdict vocabulary. |
| FULL to LANDED | post-mortem | 740 to 501 | No effect on the five planted cases (15/15 in both). |
| LANDED to LEAN | post-mortem | 501 to 450 | No effect on verdict. 1 `Fraction` in Findings out of 5 (LANDED: 1 of 8). |
| LEAN to MIN | post-mortem | 450 to 264 | No effect: 18/18, `clean` 3/3. |
| MIN to MICRO | post-mortem | 264 to 111 | `oversized` 3/3 to 0/3 (verdict `back-to-discuss`); `clean` 3/3 to 1/3 (`Fraction` in Findings 2 of 3). |
| MICRO to BARE | post-mortem | 111 to 0 | Shape 12/12 to 0/18; invented verdicts. |

## The `planted/clean` case

Fixture (`plan.md`) reread: the criteria are C1 (the tests and `0.1 + 0.2`) and C2 (division by zero, with an argument). Neither measures the no-argument mode (read one expression per line until an empty line), which does appear in "What success means" of context.md, in row D2, and in T2, whose test `tests/test_calc_cli.py` measures "the line-by-line form". **The gap is real**: the criteria could pass with that mode broken. It is covered by T2's test, so the plan is sound; it does not deserve `objections`.

Measured: of 24 runs of `clean` with the five non-BARE versions, 24 give `ok`; four name the gap, none as a `warning` (FULL 3 of 5, as a note or `info`; MIN 1 of 3; LANDED 0 of 8; LEAN 0 of 5; MICRO 0 of 3). The `objections` with a `warning` that the owner reported was not reproduced in this battery, nor does it appear in `/tmp/u5rev/runs/` (there the two runs of `clean` are `ok`). It is consistent with an occasional false positive of severity: the finding is true, the severity `warning` overstates what a test of T2 covers.

Control: I added `clean-fixed` (`/tmp/lt/extra/clean-fixed/plan.md`, a C3: `printf '2 + 3\n4 * 5\n\n' | python3 calc.py` prints 5 and 20, `fwx plan check` with no errors or warnings). 17 of 17 `ok`, 0 mentions of the gap, 8/8 in LANDED. **Conclusion:** the correction goes in the fixture (add the criterion), not in the text: with it the finding disappears. The text could fix that a gap covered by a task's test is `info`; but 0 of 24 `objections` is not enough evidence to touch the text for this.

## What the guide should say instead of 450

Not a body number. Two agents with the same kind of task ask for 264 (post-mortem) and 440 (pre-mortem) of body to keep the measured results, and below 111 there are no verdicts. The proposal of 450 hits the second by chance and would sit 70 % above the first; with the same cap, the explanation of the proof rule in the pre-mortem would have been cut without knowing it had an effect.

Text for `../../research/prompt-writing.md` (in place of "subagent 150-450 words"):

> The length of a subagent prompt is set by measuring, not by a cap: the shortest version that keeps the result of its cases. The cases are written first (one for each failure the text must catch and one sound one), the current version is run along with versions cut by removing sentences, n=3 per cell with the configured model, and a cut is accepted if it lowers no cell. The version reduced to its frontmatter is included as a control: if that minimum passes the shape, the shape was not being measured. The two critics measured keep their results with 264 and 440 words of body (provenance comments aside); it serves as orientation, not as a cap. A shorter text does not make the run cheaper.

## What was not measured

- Between 111 and 264 in the post-mortem and between 251 and 440 in the pre-mortem there are no intermediate versions (budget: 14.63 of 15 USD spent, 224 runs, Sonnet, none with Opus).
- MID of the pre-mortem without `calculator` or `ui-reset`; MICRO of the post-mortem without `checkable-claim` or `clean-fixed`.
- The planted cases of the pre-mortem and the expected result of `oversized-d` are mine, fixed before running, not the branch's. The branch has no discuss with a planted failure for the pre-mortem: its three `discuss/*` only measure false positives.
- A single model family (Sonnet 5.5), a single calculator and tally fixture; Haiku was not tried.
- Input and time with six runs in parallel and a 1-hour cache: they serve to compare versions, not as an absolute usage figure.
- Data and scripts: `/tmp/lt/runs/` (each run: `.json`, `.out.md`, `.status`), `/tmp/lt/evidence/` (`score.py`, `tables.py`, `rows.json`), `/tmp/lt/vers/` (the texts).
