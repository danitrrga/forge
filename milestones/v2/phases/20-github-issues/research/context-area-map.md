# Area map: fwx with no tracker client

Read at fwx `9f6ce5e` and forge `ab9514ce`. Paths starting `F:` are in the fwx repository (`plugins/fwx`), `G:` in forge.
"Candidate" is the version under test: no tracker client in fwx, executors file nothing, agents run `gh issue` themselves.

## Verdict of the test

The candidate holds against the code. No code outside `linear.py`, `commands/linear.py`, `commands/discuss.py` and `commands/tags.py` imports the client. Five things do not follow from deletion alone:

1. `commands/tags.py` uses `linear.severity` and `linear.SEV` for its GitHub half, which stays (section 1.2).
2. A failed or retried attempt's `outside` items never reach the part report. Today the executor has already filed them; under the candidate only the run's files hold them (section 4.3).
3. `facts.py` looks up `filed: <where> - <KEY>` for the reviewers' items only, not the executors', and its regex does not read `#42` (sections 3 and 4).
4. forge must keep accepting `linear_project` in a team's shared file, where an unknown field is an error (section 5).
5. `gh issue create` has no replay protection and no personal-data check, and `danitrrga/forge` and `danitrrga/fwx` are both PUBLIC (`gh repo view`).

## 1. Callers

### 1.1 fwx code

| Where | What it does | Under the candidate |
|---|---|---|
| F:lib/fwx/linear.py (645 lines) | the client | deleted, after `severity` and `SEV` move |
| F:lib/fwx/commands/linear.py (242) | `fwx linear` | deleted |
| F:data/linear/labels.tsv (8), templates/general.md (23) | label policy, issue body | deleted; read only by linear.py:119,162 |
| F:lib/fwx/routes.py:44-52 | eight `linear` rows | deleted |
| F:lib/fwx/routes.py:104,107 | `LEADING` and `DEFAULTS`, whose only entry is `linear` | emptied or removed |
| F:lib/fwx/routes.py:176-180 | rows that need a flag; the only two are `linear list --waiting` and `--open` (:46-47) | no user left |
| F:bin/fwx:10,65 | two comments | reworded |
| F:lib/fwx/commands/discuss.py:24-96,145,158-164 | the `waiting` block | deleted (section 2) |
| F:lib/fwx/commands/tags.py:297-315,328-337 | Linear half of `tags sync` | deleted |
| F:lib/fwx/commands/tags.py:390-402 | Linear half of `tags label --issue` | deleted |
| F:lib/fwx/commands/tags.py:284,321,356-362,382 | `severity` and `SEV` on the GitHub half | needs a replacement (1.2) |
| F:lib/fwx/config.py:57,67,467-487 | `linear_project` and `linear` defaults, `_labels`, `label_to_linear`, `label_from_linear` | deleted; only linear.py and tests call the functions |
| F:lib/fwx/execute/report.py:85-157,270,292,456,458 | the `linear` flag of the `outside` rules | simplified (section 4) |
| F:lib/fwx/execute/facts.py:16-17,32,56-59,71,108-109 | keys in the part report | reworded, plus the change in section 4 |
| F:lib/fwx/execute/brief.py:219-228 | tells the fixer and the conflict resolver to run `fwx linear new` | reworded |
| F:lib/fwx/execute/prepare.py:590, close.py:206 | write `"linear"` into the run's context | deleted; no reader found in `lib`, `gate`, `bin` or `orca/src` |
| F:lib/fwx/execute/close.py:1,13,319; commands/wave.py:90,253-255,281; routes.py:58,74 | carry `--issue KEY` to `tags label` | deleted, or a GitHub label call if kept |
| F:lib/fwx/plan_step.py:204 | premortem brief names `fwx linear list --open --json` | replaced by `gh issue list` |
| F:lib/fwx/execute/integrate.py:717, review.py:18,365; layout.py:4; state.py:43; core/tags.py:22 | comments only | reworded |

### 1.2 Helpers used by code that stays

- `linear.severity(name)` (linear.py:132-137) and `linear.SEV` (:58): used only by F:commands/tags.py. `severity` folds case; it reads `SEVERITIES` and `rank` from `core/tags.py`.
- The gate does not use them. `core/tags.py:181` parses `sev:` itself, case-sensitive.
- Where they could go: `core/tags.py` is `area:gate`, critical in F:.github/tags.json; `commands/tags.py`, the only caller, matches no engine or gate glob there (unmatched is medium).
- `phase_label`, `comment_id`, `label_table`, `WAITING`, `known_phases`, `take_value`, `take_flag`: no caller that stays (`WAITING` goes with the `waiting` block).
- `core.tags.is_phase` and the `phase:` tag stay: `core/tags.py:183` accepts one as a label of a PR, independent of the client.

### 1.3 fwx prompts, docs and data

| Where | Under the candidate |
|---|---|
| F:agents/executor.md:43,71; data/executor-brief.md:12,37 | reworded: report the item, file nothing, no `issue` or `issue_error` |
| F:playbooks/principles.md:37,39 | reworded: rule 12 says "filed in the tracker before it returns" |
| F:skills/execute/SKILL.md:19 | needs a replacement: the one place that says how the orchestrator files |
| F:skills/execute/references/executing.md:9 | reworded: it says executors' items "carry their own key"; the session must file those too |
| F:skills/execute/references/closing.md:9,13 | reworded: `fwx linear close` and `comment`; `Fixes <KEY>` is already the form GitHub reads |
| F:skills/execute/references/part-report.md:6; templates/phase/report.md:15 | reworded |
| F:skills/execute/references/factory-return.md:9 | reworded: names the `linear-forge` tools |
| F:skills/factory-issue/SKILL.md:3,20,24 | replacement needed: relies on `fwx linear new`, the `factory` label and "run the same input again" |
| F:skills/recap/SKILL.md:20 | reworded: already names `gh issue list` beside `fwx linear list` |
| F:agents/pre-mortem.md:19 | replaced by `gh issue list`, with the same "open issues not read" line |
| F:agents/reviewer.md:30; skills/discuss/SKILL.md:15; playbooks/orchestrating.md:6,10 | one or two words each |
| F:docs/agent-guide.md:18,24,103,136,147,230,242,244,414,520,574-582,589-590,688 | section `### fwx linear` deleted, the rest reworded |
| F:permissions.json:5-20 | both allow rows (`fwx linear new`, `fwx linear comment`) deleted; a `gh issue` row needs a measured denial first (the file's own `_doc`) |
| F:forge-plugin.json:11-13,15-17 | `setup` and `env.LINEAR_API_KEY` deleted; this file is critical in F:.github/tags.json |
| F:NOTICE:19-20 | two credit lines deleted |

`F:AGENTS.md:34`, `F:skills/heal/SKILL.md:15`, `F:CONTRIBUTING.md:27` and `G:AGENTS.md:113` say "the tracker" or "an issue": no change needed.

### 1.4 fwx tests

- Deleted: `test_linear.py` (849), `test_linear_cli.py` (730).
- Edited: `test_discuss.py:56-112,129-177,244,254`; `test_tags_sync.py:62-112,124,172-198`; `test_tags_label.py:67-113,122,183-192`; `test_config.py:124,244-262,403,437`; `test_wave_report.py:54-57,258-316`; `test_wave_facts.py:24-26,56,88-95`; `test_wave_brief.py:419-420`; `test_wave_integrate.py:1448,1470`; `test_wave_prepare.py:229-231`; `test_plan_cli.py:261,495,509`; `test_agent_guide.py:195`.
- `test_discuss.py`, `test_tags_sync.py` and `test_tags_label.py` replace `linear.Client`, so they fail on import once the module goes.

### 1.5 forge

| Where | Under the candidate |
|---|---|
| G:forge/plugins.py:329-331,341-342,350,385 | `document()` stops writing `linear_project` and `linear` |
| G:forge/lib.py:429-433,470-471,652-656 | fields kept as tolerated, or removed with care (section 5) |
| G:forge/new.py:5,17,809-834 | section title and the `LINEAR_API_KEY is not set` branch |
| G:forge/cli.py:5,3109,3113 | help text |
| G:examples/forge.json:105-107 | `linear` table deleted |
| G:README.md:44,58,62,130,200-202,256; docs/agent-guide.md:212 | reworded |
| G:scripts/bench/auto_mode_actions.tsv:9-11 (O5-O7) | replaced by `gh issue` rows or deleted; auto_mode.py:11 is a comment |
| G:scripts/bench/measure_login.py:49 | can stay: it removes the key from a measured session |
| G:.apex/adr/0013 | superseded; it says "No GitHub issues opened by agents" |
| G:.apex/AGENTS.local.md:15 | reworded |

No benchmark task under `benchmarks/` matched `linear`. `hooks/worktree_guard.py`, `hooks/consent_guard.py` and `docs/harness-facts.md` match only the word "linear" (time, chains).

## 2. Behaviour lost

| Behaviour | Who consumes it today | Lost for real? |
|---|---|---|
| Idempotent create (linear.py:627-638) | F:skills/factory-issue/SKILL.md:24 relies on "already there"; a repeated executor or session call | Yes. `gh issue create` has no such option in `--help` (gh 2.106.0). With one filer, the check is reading the open issues first |
| Label policy (labels.tsv, linear.py:428-484) | Every label but `factory` is set by the factory or the autonomous discuss (labels.tsv:2-8) | Only for the unbuilt factory. F:skills/execute/SKILL.md:19 tells the session to use no labels |
| `waiting` in `fwx discuss --json` | No skill, playbook, agent or `orca/` file names the field; the readers of that command name `bound`, `ui`, `verdict_*`, `models`, `factory_ui_bugs` | No named reader. The text form prints it (discuss.py:158-164), and its labels come from the factory, or "factory or session" for `needs-owner` |
| Phase labels on issues (`list --phase`, `new --phase`) | commands/linear.py:4 says "its discuss and planning list them", but no skill or playbook runs `list --phase` or `--phase` on `new` | Not to any prompt. The owner's habit of tagging deferred work by phase is outside the repo |
| `tags label --issue` | F:closing.md:9, "add `--issue <KEY>` for a retaken job" | Only for a job retaken from the factory |
| `tags sync`, Linear half | No skill or playbook; docs/agent-guide.md:589 only | Not to any prompt |
| `project ensure` | F:forge-plugin.json `setup`, run by G:forge/new.py:810-834 on `forge project add` | Runs today. GitHub needs no equivalent: the repository is the project |
| Comment marks (`<!-- fwx:KIND -->`, `own`) | F:closing.md:13 posts `--kind result` for a retaken job; no code reads `own` outside linear.py:406 | Only for a retaken job. The mark on review records is separate (`core/record.py`) |
| Refusal to touch another project's issues (linear.py:304-309) | Every write | Yes. `gh` picks the repository of the current folder, or `-R` |
| Mandatory Context and Expected (linear.py:595-597) | `fwx linear new` | Yes, unless the prompt keeps it |
| List limit | linear.py:52 is 100 and warns when cut | `gh issue list` defaults to 30 (`--help`) and the caller must pass `--limit` |

The factory is unbuilt: G:README.md:58-62 describes it, `data/mechanical.tsv` is "not written yet" (F:factory-issue/SKILL.md:13), and G:`.apex/milestones/v2/phases/07-factory` is an open phase folder.

`gh issue close` has `--reason {completed|not planned|duplicate}` and `--duplicate-of`, so `fwx linear close` has a direct equivalent.

## 3. Issue-key grammar

| Parser | Pattern | `VIT-42` | `#42` | `42` |
|---|---|---|---|---|
| F:lib/fwx/state.py:43 `_ISSUE`, used at :702 and commands/state.py:190-193 | `[A-Z][A-Z0-9]*-[1-9][0-9]*` | yes | no | no |
| F:lib/fwx/state.py:733 | `int(issue.rsplit("-", 1)[1])` | 42 | IndexError | IndexError |
| F:lib/fwx/execute/report.py:49 `ISSUE` | `[A-Z][A-Z0-9]*-\d+` | yes | no | no |
| F:lib/fwx/execute/facts.py:32 `FILED` | `filed: (\S.*?) - ([A-Z][A-Z0-9]*-\d+)` | yes | no | no |
| F:lib/fwx/commands/wave.py:105,255 `_RUN_NAME` | `[A-Za-z0-9][A-Za-z0-9._-]*` | yes | no | yes |
| F:lib/fwx/state.py:44 `_SLUG` (factory-return.md:9 uses the key as slug) | `[a-z0-9]+(-[a-z0-9]+)*` | as `vit-42` | no | yes |

I ran these patterns inline. Two results matter:

- `FILED` does not just skip a `#42` entry. In `filed: src/a.py:3 - #42; filed: src/b.py:9 - DTC-7` it returns one match whose `where` is `src/a.py:3 - #42; filed: src/b.py:9`, so both items lose their key.
- In bash, `--issue #42` passes nothing: `#` starts a comment. The bare `42` must be accepted, or the user must quote.

What accepting GitHub numbers needs:

1. `state.py:43`: an optional prefix, such as `(?:[A-Z][A-Z0-9]*-|#)?[1-9][0-9]*`. This one constant serves both the command line and `new_phase`.
2. `state.py:733`: take the trailing digits instead of splitting on `-`.
3. `facts.py:32`: accept `#\d+` beside the letter key.
4. The messages at `state.py:252,272,703` and `commands/state.py:192,455`.
5. `test_state_cli.py:853` lists `"42"` as malformed: that case flips.
6. `report.py:49` goes away if executors never file. `wave.py:255` goes away with `--issue`.

`layout.py` parses no key: `:4` is a comment and `_exempt` (:36-41) lets any name under `factory/` keep its case.

**Folder numbers and order.** Nothing breaks when both kinds exist:

- The folder is `NN-slug` (state.py:735), with no key in it. Sorting is by integer tuple (`_num_key`, state.py:67). Inline, `07.5, 20, 42, 404, 510` came out in that order.
- The author row keeps the key as text after the name (state.py:745). Ownership compares only the first word, the email (state.py:200-201,227), so `#42` there is safe.
- `VIT-42` and `#42` both want folder 42. The second is refused as "taken" (state.py:736-741), as two Linear teams' keys are today.
- With no `--issue`, the next number is the highest plus one (state.py:626-629). After a phase numbered 512, the next is 513. GitHub counts issues and pull requests together, and forge is at 511.

**Where a Linear key must keep working.** `--issue` is required only with `project.team` (state.py:250-252); elsewhere it is optional. Team mode only takes the number from the key and never contacts Linear, so a team on Linear loses nothing if the letter form stays accepted. `test_team_scenario.py`, `test_state_cli.py`, `test_state.py`, `test_discuss.py` and `test_team_gate_paths.py` all use `VIT-n`. No project file in this machine's stack sets `team`.

## 4. The `outside` items

### 4.1 Shape and validation

- Shape: `{where: path:line, what, fix, size: small|large, issue}` (report.py:47,50), plus `issue_error` for an executor (:91).
- `item_problem` (report.py:85-115) checks it. For a reviewer `issue` must be null (:105). For an executor it must match `ISSUE` or be null. With `linear_project` set, null also needs `issue_error` (:112-114).
- An executor's bad item is kept and marked unreadable (`keep_outside`, :132-157). A reviewer's bad item rejects the whole report (review.py:240).
- `linear` is only whether `project.linear_project` is set (:456). forge fills that with the remote's name when the project file has none (plugins.py:350), so it is on for every project with a remote, key or no key.

### 4.2 What the part report prints

`fwx wave --part-dir D --facts` prints `where - what - fix [KEY]` (facts.py:56-59). KEY is the item's own `issue`, else the `filed:` entry of a stage row, else `none filed` or `no Linear`. The `filed` table goes only to the `to file` list (:109); `outside` is called without it (:108).

### 4.3 If executors never file

Simpler:
- `item_problem` loses `who`, `linear`, `issue_error` and the `ISSUE` pattern: executors and reviewers share one rule.
- `keep_outside` always writes `issue: null`; the `linear` argument goes from `_read`, `outside_problem` and `judge`.
- `facts._keyed` has one source of keys, the `filed:` row, for both lists. `no Linear` disappears.
- Executors no longer need an outside write: no `LINEAR_API_KEY`, no network.

Must be added or decided:
- `facts.py:108` must pass `filed`, or every filed executor item prints `none filed`.
- executing.md:9 files only the `file` list of `<n>-findings.json`. The step that reads and files the executors' items does not exist yet.
- `integrate._kept` counts `outside` only from a report whose result is `merge` (integrate.py:733). A `failed`, `question` or scope-breach attempt's items never reach the facts. A `retry` result carries the report in `last` (report.py:487), except that a scope breach replaces the report (report.py:472).
- Run state written before the change can hold an `issue` key. `facts` keeps printing it if `o.get("issue")` stays; dropping that hides old keys.
- An executor that still sends `issue: null` must not be marked unreadable, if `issue` leaves the shape: unknown fields are an error (:90-92).

## 5. The forge side

- **Project file.** Unknown fields are ignored: `project_error` walks `PROJECT_FIELDS`, not the file (lib.py:619-621; confirmed inline). `linear_project` and `linear_key` in a user's project file are harmless even if the rows go. While the rows stay, a wrong type or an empty value is an error (lib.py:653-656).
- **Shared file.** The strict one. A field outside `SHARED_FIELDS` refuses the whole file (lib.py:591-592). `linear_project` is in that list (:470); removing it breaks a team whose committed file still sets it. `linear_key` was never allowed there. Neither shared file found on this machine (`stack`, `design`) sets it.
- **`plugin_settings.fwx.linear` or `framework.linear`.** `document()` reads named tables (plugins.py:336-339), so a leftover `linear` table is ignored once line 341 goes. The owner's `forge.json` maps `needs-owner`.
- **`.claude/fwx.json`.** fwx merges unknown keys without complaint (config.py:210-217; confirmed inline), so an old generated file does not break a new fwx. An old fwx with a new forge sees no `linear_project` and reports `no Linear`.
- **`env`.** `with_env` and `_env_lines` (plugins.py:499-515) and `setup_env` (new.py:523-535) are generic. With `env` gone from the manifest, no project gets the key and the "NOT RUN, NOT ARMED" line stops. A project whose own `env` names `LINEAR_API_KEY` keeps it.
- **`setup`.** `plugins.setup_commands` and the section in new.py:809-834 are generic, but the title is "Linear" and one branch looks for the text `LINEAR_API_KEY is not set` (:822). With no setup command the section prints "none: no listed plugin has a setup command".
- **Tests that name it.** `test_new.py:43,290,328,349,441,529-541`; `test_framework_tags_row.py:68-77,278-285` (runs the real fwx, whose setup failure it expects); `test_framework_sync.py:73-127,319`; `test_framework_ignore_block.py:122,200-214`; `test_plugins.py:737` and `fixtures/toy-fwx/forge-plugin.json:12`; `test_lib.py:1058`; `test_forge_write_deny.py:513,529-535`; `test_framework_permissions.py:182,253-285`. The last two use Linear rules only as sample text.
- **Tag floors.** `forge/lib.py` is critical, `forge/plugins.py` and `forge/cli.py` high. Leaving `lib.py` untouched keeps the forge change out of critical for that file.

On this machine `linear_project` is set in two project files: `fwx` (value `forge`) and `Project-B`. MCP entries `linear-forge`, `linear-Project-E` and `linear-Project-L` are in the stack's registry and separate from fwx.

`gh issue` run inside `plugins/fwx` targets `danitrrga/fwx` (its origin), not `forge`, where fwx's issues are filed today. `danitrrga/fwx` returned no issues and has none of the `sev:` or `area:` labels; forge has both, and 5 open issues.

## 6. Deletion estimate

Whole-file counts are measured (`wc -l`). Edits are my estimate from the ranges above, not a diff.

| | Removed | Added |
|---|---|---|
| fwx code: whole files (`linear.py`, `commands/linear.py`) | 887 | 0 |
| fwx code: edits | about 200 | about 45 |
| fwx data and manifests (`data/linear/`, permissions, plugin manifest) | about 53 | about 2 |
| fwx tests: whole files | 1,579 | 0 |
| fwx tests: edits | about 220 | about 60 |
| fwx prompts and docs | about 40 | about 30 |
| forge code (with `lib.py` fields kept) | about 25 | about 10 |
| forge tests | about 40 | about 25 |
| forge docs, example, bench rows | about 20 | about 12 |

fwx comes to roughly 2,980 lines removed and 140 added; forge to 85 removed and 47 added. Of the fwx edits in code, `discuss.py` is the largest (about 80 lines), then `tags.py` (about 45).

## Files read

- fwx, whole: `lib/fwx/linear.py`, `commands/linear.py`, `commands/tags.py`, `commands/discuss.py`, `execute/facts.py`, `data/linear/*`, `data/executor-brief.md`, `forge-plugin.json`, `skills/factory-issue/SKILL.md`, `permissions.json` (long rows cut).
- fwx, in part: `state.py`, `commands/state.py`, `config.py`, `layout.py`, `routes.py`, `execute/{report,brief,integrate,close}.py`, `commands/wave.py`, `core/tags.py`, `docs/agent-guide.md`, `.github/tags.json`, and the matching lines of the agents, playbooks, skills and tests above.
- forge, in part: `forge/{lib,plugins,new}.py`, `examples/forge.json`, `scripts/bench/{auto_mode_actions.tsv,measure_login.py}`, `.apex/adr/0013`, `.github/tags.json`, `README.md`, the tests above.
- Stack: matching lines of `config/forge.json`, `config/mcp-registry.json`, `config/projects/*.json`.
- GitHub, read-only: visibility, labels and issues of the two repositories; `gh issue create|list|view|close --help`.

## Limits

- In: `project.linear_project`, `linear.labels`, `linear.team` from `.claude/fwx.json`, written by forge; `LINEAR_API_KEY` from the session's environment.
- Out: Linear's API, GitHub's label API (stays), the part report, the PR's labels (stay).
- The review gate does not touch any of this: no match for `linear` in `gate/`.

## Unproven

- No test suite was run and nothing was deleted: that the remaining tests pass afterwards is not proven.
- could not look at PowerShell's handling of `--issue #42`: the guard refused to start `powershell.exe`. Only bash was tried.
- could not look at which `fwx linear` verbs past sessions really ran: the guard refused the search command. "No reader" in section 2 means no prompt or code names it.
- Whether the auto-mode classifier allows `gh issue create`, `comment` or `close` without a rule: no row of `auto_mode_actions.tsv` covers it. forge's own guard is a separate layer, and its tests expect `gh issue create` to pass (`BASH_ALLOW`, `hooks/test_guard_tool_use.py:210,242,431`).
- Whether the `linear` key of the run context is read by anything outside `lib`, `gate`, `bin` and `orca/src`.
- `linear.team`: commands/linear.py:231 needs it, but the owner's `forge.json` table shows only `labels`, so `project ensure` would stop at "no Linear team". Not run.
- Whether `forge lint --message FILE` would serve to check an issue's text: it reads any file (publish.py:315-323), but I did not run it on one.
- could not look at shared files on other people's machines: a teammate's may set `linear_project`.
- The private or public content of the open Linear issues was not looked at; it is outside this angle.
