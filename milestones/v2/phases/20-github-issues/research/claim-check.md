# Claim check of context.md, and what it does not mention

Read at fwx `9f6ce5e` and forge `7a66142f`, both master; context.md as of 22:38 on 2026-12-21, with the Linear key decision. `F:` is fwx, `G:` forge, `S:` the stack.
A claim that is a goal or a choice is not listed; the facts under it are.

## What success means

- fwx holds a tracker client today, and nothing else in its library talks to Linear: **holds**. F:lib/fwx/linear.py (645 lines), F:lib/fwx/commands/linear.py (242); importers F:lib/fwx/commands/discuss.py:24, F:lib/fwx/commands/tags.py:49.
- Workers file issues today: **holds**. F:agents/executor.md:43, F:data/executor-brief.md:12, F:lib/fwx/execute/brief.py:220-228.
- A project with no Linear project still runs, with its findings in the part report: **holds**. F:lib/fwx/execute/report.py:112-114, F:lib/fwx/execute/facts.py:58.
- "Less code than before in both repositories": **unproven**. fwx loses 887 lines of client and command and 1,579 of tests (F:tests/test_linear.py, F:tests/test_linear_cli.py). forge gains a lint mode, its tests and an ADR; its balance was not counted.
- The move is a list, and nothing is created before the owner's go: a goal, but "Issues of forge and fwx live in GitHub" is **false at the close** until he gives it: 69 open in Linear, 5 open in forge's GitHub, 0 in fwx's.

## Decisions

- The key "stays as it is until the phase is done": **contradicted by the second assumption**, which deletes the key's row in F:forge-plugin.json:15-17. That row is the only source of the variable: G:forge/plugins.py:498-509 adds it from the manifest, and G:forge/skills.py:601 writes `env` from the result, so the next sync leaves it out of every project with fwx.

## Assumptions

- forge took about 40 GitHub issues in three days, 36 closed: **holds**, now 42 with 37 closed; 39 were opened on one day (`gh issue list --state all`).
- The open Linear issues all sit in Backlog: **holds**, 69 of 69 (`fwx linear list --open --json`).
- Private issues are few: **unproven**. Nobody classified the 69.
- `gh search issues --owner <owner> --state open` covers all repositories: **holds** (run: 45 results in 4 repositories). Saved views cover several repositories: **holds**, https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/viewing-all-of-your-issues-and-pull-requests
- The files, routes, keys, rules and setup step named for deletion exist: **holds**. F:lib/fwx/routes.py:44-52,104,107; F:lib/fwx/config.py:57,67,467-487; F:permissions.json:6,14; F:forge-plugin.json:11-17; F:data/linear/.
- They can be deleted as they are: **false**. F:lib/fwx/commands/tags.py:284,321,356-362,382 takes `SEV` and `severity()` from the client (F:lib/fwx/linear.py:58,132) for the GitHub labels of a PR, so both must move first.
- The reviewer's shape has no filing: **holds**, but it still requires `issue: null`. F:agents/reviewer.md:30, F:agents/security-reviewer.md:15, F:lib/fwx/execute/report.py:47,104-105.
- Items of an attempt that did not merge do not reach the part report: **holds**. F:lib/fwx/execute/integrate.py:717,730-733.
- "They only survive because the executor files them": **false as worded**. Each released worker's report is kept in the run's folder (F:lib/fwx/execute/run.py:192-218), and the next attempt is told to read it (F:lib/fwx/execute/brief.py:55). What is missing is a line that shows them to the session.
- The commit-message mode of `forge lint` skips lines that start with `#`: **holds**. G:forge/publish.py:321-322.
- Today the lint passes with no private list: **holds**. G:forge/publish.py:176-177,396.
- "2 of forge's 42 public issues fail the lint today": **false now**. 0 of 42 fail (title, body and comments, `#` lines made visible; a planted address was caught). Both were edited on 2026-12-21, so it was true that day.
- "The project's own check" exists: **holds for forge, false for fwx**. No personal-data check is named in F:.github/, F:CONTRIBUTING.md, F:AGENTS.md or F:docs/agent-guide.md. forge's lint reads any file from the installed checkout.
- A word-matching hook has known ways round it: **holds**. G:hooks/test_guard_tool_use.py:531 (`KNOWN_GAPS`).
- The stack repository is private and takes issues; forge and fwx are public and take them: **holds** (`gh repo view`).
- `--issue` takes `VIT-42` only today, and the folder number is the key's: **holds**. F:lib/fwx/state.py:43,702,733; F:lib/fwx/commands/state.py:190-193.
- The `filed:` entry takes only `LETTERS-NUMBER` today: **holds**. F:lib/fwx/execute/facts.py:32.
- Team mode contacts no tracker: **holds**. F:lib/fwx/state.py:242-272. "Reads only the number": **false in detail**, the whole key is written in the `author` row (F:lib/fwx/state.py:745).
- `gh issue list` without a label does not go through search: **holds**. cli/cli v2.106.0, pkg/cmd/issue/list/list.go:235. A search text, milestone or type sends it there too.
- `gh issue close --duplicate-of` exists: **holds** (`gh issue close --help`, 2.106.0).
- The catalogue's severity and area labels are already on GitHub: **holds for forge, false for fwx**, which has only GitHub's defaults and two of Dependabot's (`gh label list`).
- Titles carry `[v2/14]` or `[to place]` today: **holds in Linear** (46 of 69 start with a bracket, 34 of them `[to place]`), **false on GitHub** (0 of 42).
- No prompt reads the waiting list of `fwx discuss --json`: **holds** for that field. F:skills/recap/SKILL.md:20 reads the same list through `fwx linear list --waiting`.
- "Nothing sets those labels": **false for `factory`**. F:skills/factory-issue/SKILL.md:20 sets it, and the assumption on that skill keeps it. No code or prompt was found that sets the others.
- `linear_project` or `linear_key` left in a file can be accepted and ignored: **holds**. fwx merges unknown keys (F:lib/fwx/config.py:210-217); a project file's unknown fields pass (G:forge/lib.py, `project_error`). A team's shared file is refused for any field outside `SHARED_FIELDS` (G:forge/lib.py:591-592), so `linear_project` must stay in that tuple (:470).
- "Other projects are not changed": **false in effect**. They lose `fwx linear`, its two permission rules and the variable at the next sync. One other project names a `linear_project`.
- A session there "files them with whatever its own instructions name": **unproven**. Their instructions were not read.
- `factory-issue` and the factory's return keep working on `gh issue create --label factory`: **false as things stand**. No repository of the two has a `factory` label, and the return breaks in three places (next section). That gh refuses a missing label was not tried.
- No UI: **holds**. The sidebar shows nothing from Linear (below).

## The sidebar and its open pull request 18

- Master's F:orca/src/worker.ts:49-55 runs `fwx session`, `fwx phase list` and `fwx wave list`. No `waiting`, no `linear_project`.
- The pull request runs only `fwx panel`. Its diff has no `linear_project`, no `LINEAR_API_KEY`, no `fwx linear` and no call of `fwx discuss`. Its `waiting` is the state of a worker. Nothing this phase deletes is read there.
- It shares files with this phase: F:lib/fwx/routes.py, F:docs/agent-guide.md (it adds a section right after "waits in Linear", :520), F:NOTICE (near :19-20), F:AGENTS.md and F:lib/fwx/commands/wave.py. Text conflicts, no conflict of meaning.

## Touched and not mentioned in context.md

Permissions
- Five project files of the stack deny `gh issue create`; forge's, fwx's and the stack's do not. The reason is written in G:.apex/durable/command-guard-design.md:38-40 ("Issues go in Linear").
- The two rules to delete exist because the auto-mode classifier refused filing as an external write (F:permissions.json:6-19). No rule and no bench row covers `gh issue create`, `comment` or `close`, so whether the session may file unattended is unproven. G:scripts/bench/auto_mode_actions.tsv:9-11 holds the Linear rows.

Who merges
- F:forge-plugin.json and F:lib/fwx/core/tags.py have a critical floor (F:.github/tags.json), and so has G:forge/lib.py (G:.github/tags.json). A pull request that changes one waits for the owner.

Commands
- `fwx tags sync` and `fwx tags label --issue` have a Linear half: F:lib/fwx/commands/tags.py:297-335,390-403.
- `fwx wave close --issue KEY` passes the key to it, and refuses `#42` and `owner/repo#42`: F:lib/fwx/commands/wave.py:105,255; F:lib/fwx/execute/close.py:319.
- The pre-mortem's brief prints `fwx linear list --open --json`: F:lib/fwx/plan_step.py:204, F:agents/pre-mortem.md:19.
- The conflict resolver and the fixers are told to file too, not only the executor: F:lib/fwx/execute/brief.py:226-228,268,302-306.
- An unfiled item is printed as `none filed` or `no Linear`: F:lib/fwx/execute/facts.py:58, F:templates/phase/report.md:15.

The factory's return
- It uses the key as a slug (F:skills/execute/references/factory-return.md:9); `#42` is not one (F:lib/fwx/state.py:44).
- It says no command reads an issue and points at the Linear server (same line).
- `Fixes <KEY>` (F:skills/execute/references/closing.md:13) goes in a pull request against the factory branch. GitHub ignores closing keywords when the target is not the default branch: https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue

Public places other than an issue
- The part report becomes the body of a public pull request, with every `outside` item (F:skills/execute/references/closing.md:9, F:templates/phase/report.md:15), and `filed:` rows go into a public `audit.tsv`. Gate 2 speaks of issues only.
- An edited GitHub issue keeps its earlier text in the edit history until that revision is deleted. A leak is not undone by an edit.
- 50 of the 69 open Linear issues hit the lint; without its date patterns, 8 do. The issue mode has to say whether dates count (`--docs` already leaves them out).

Rules and ADRs
- G:.apex/adr/0013 is in force and says "No GitHub issues opened by agents". It needs a successor that keeps "an issue is never deleted".
- G:.apex/adr/0014 tells other projects' agents to file forge problems in Linear, and S:config/AGENT-SYSTEM.md:345 repeats it to every project.
- F:playbooks/principles.md:37,39 (rule 12), F:playbooks/orchestrating.md:10 (rule 5), F:docs/session-rubric.md:29 ("it is filed").

Documents
- forge: README.md:44,58,62,130,200-202,256; docs/agent-guide.md:212; .apex/project.md:19; .apex/durable/config-architecture.md:686-724; examples/forge.json:105; .apex/research/architecture/fwx.spec.json:366,597,604,611 and its drawing.
- fwx: docs/agent-guide.md:18,24,103,136,147,230,242-244,414,520,574-582,589-590,688; NOTICE:19-20,144.
- stack: config/AGENT-SYSTEM.md:281-282,307; config/forge.json:335 (`linear.labels`); config/mcp-registry.json:217-230 (three Linear servers); fwx's project file, whose `linear_project` is `forge`; the new-project skill, references/environment-catalog.md:43.

forge code and tests
- G:forge/new.py:809-825 has a section titled Linear that runs the setup step and matches the text "LINEAR_API_KEY is not set". Tests: G:tests/test_new.py:43,290,328,349,441,529-541; G:tests/test_framework_tags_row.py:68-78,278-285; G:tests/test_framework_sync.py; G:tests/test_framework_permissions.py:182-285; G:tests/test_plugins.py:737; the fixture G:tests/fixtures/toy-fwx/forge-plugin.json:12.

Other open phases, heals and pull requests
- Heal v2/02: its verdict 1 has the nightly run open and close a GitHub issue by itself (research/verdicts.md, row 1). That is a filer that is not a session, against Gates 1 and 4. Its what-to-delete.md:35 leaves `tags sync` to this phase, and its rows 2 to 4 edit the same briefs and prompts.
- Heal v2/01 (forge) and fwx's own heal 01 work from lists of Linear keys and are closing them now. The second one leaves Linear and issue keys to this phase.
- Phase 02: context.md:7,11,18,46 rests on Linear issues, on two sources of keys in the part report, and on `fwx linear new`.
- Phase 06: its research plans panel data from Linear (research/panel-data.md:15,59-60). Phase 07: its research is written on Linear intake.
- milestone.md:24 puts a docs phase after this one, so that the docs describe GitHub issues from the start.
- forge pull request 512 changes forge/lib.py, forge/plugins.py (the docstring that names `linear_project`) and examples/forge.json.
- Linear DTC-184 asks for one set of tags on issues, plans and pull requests; it overlaps Gate 5.

## Unproven

- Whether PowerShell passes `--issue #42` or reads it as a comment: not tried.
- Whether the classifier allows `gh issue create`: not tried, it would be a write.
- What other projects' instructions say about filing: not read.
- fwx's tests without the client: nothing was deleted or run.
- The 69 Linear issues were counted and linted by script, not read.
