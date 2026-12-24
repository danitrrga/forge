# Whole project and its decisions: replacing Linear with GitHub issues

Read on 2026-12-21. forge at `ab9514ce`, fwx (`plugins/fwx`) at `9f6ce5e`, stack at `6b20362`. Paths are relative to the repository named.
Sections 1 to 4 are extraction. Section 5 and the lines marked "Reading:" are arguments the brief asked for, not decisions.

## 1. Where "Linear" is a rule

### Must change: forge repository

| Where | What it says | Change |
|---|---|---|
| `.apex/adr/0013-issues-are-tracked-in-linear.md:1,3,5` | issues in Linear, one project per repo, fwx's inside `forge`; "No GitHub issues opened by agents"; reached through `linear-forge` | superseded by a new ADR. Line 7 (the orchestrator manages issues itself, never deletes one) does not depend on the tracker and has to survive |
| `.apex/adr/0014-forge-owns-each-projects-agent-setup.md:3` | a forge problem is "filed as an issue in the `forge` project in Linear" | yes, one clause |
| `.apex/project.md:19` | "Issues: Linear, project `forge` (label `fwx`...)" | yes |
| `.apex/durable/command-guard-design.md:37-40` | `gh issue create` is a native deny in "every guarded project's file"; "Issues go in Linear" | yes, with the deny rules (stack table) |
| `.apex/durable/config-architecture.md:686,699,702,706,724` | how `LINEAR_API_KEY` and `linear.labels` are written | yes, if the fields go |
| `.apex/AGENTS.local.md:15` (private, git-ignored) | "Issues are tracked in Linear (ADR 0013)", `linear-forge` or `fwx linear` | yes, by hand on each machine |
| `README.md:44,58-62,130,200-204,256` | Linear labels, the factory "takes a Linear issue", the Linear client, "Put your Linear key in ...", the Linear section of the plan | yes |
| `docs/agent-guide.md:212` | the `forge project add` plan lists "Linear" | yes |
| `examples/forge.json:105` | `"linear": {"labels": {}}` | yes, if the table goes |
| Code that prints or carries the rule: `forge/cli.py:5,3109,3113`, `forge/new.py:5,17,809-825`, `forge/lib.py:429-433,470,652-656`, `forge/plugins.py:329-342,350,385`, `scripts/bench/auto_mode_actions.tsv:9-11`, `scripts/bench/auto_mode.py:11`, `scripts/bench/measure_login.py:49` | fields, section title, bench rows | yes; the code angle has the detail |

No change needed: `AGENTS.md:113` already says "an issue in the project's tracker (or a line in its report when there is none)" and never names Linear.
`.apex/adr/0021:3,7` and the `Source: ... DTC-NNN` lines of ADRs 0011-0021 cite where a decision came from. `.apex/research/docs-audit.md` and `.apex/research/architecture/fwx.*` are working material for the docs phase that follows this one.

### Must change: fwx repository

| Where | What it says |
|---|---|
| `playbooks/orchestrating.md:6` (rule 1), `:10` (rule 5) | a Linear issue is data; every defect ends as "a fix, a Linear issue or a line of the part report" |
| `playbooks/principles.md:37-39` (rule 12) | its enforcement text: a Linear that cannot be reached gives `issue: null` and `issue_error` |
| `agents/executor.md:43,71`, `agents/pre-mortem.md:19` | the executor files defects; the pre-mortem runs `fwx linear list --open --json` |
| `data/executor-brief.md:12,37` | `fwx linear new --template general`; `issue: <Linear key>` |
| `skills/execute/SKILL.md:19` | "issues live in Linear"; "do not keep a local list" |
| `skills/execute/references/closing.md:9,13`, `executing.md:9`, `factory-return.md:3,9`, `part-report.md:6` | `Fixes <KEY>`, `fwx linear close`, `fwx linear comment --kind result`, filing large defects |
| `skills/discuss/SKILL.md:15`, `skills/factory-issue/SKILL.md:3,20,24`, `skills/recap/SKILL.md:20` | what Linear can answer is looked up; the factory's issues; the open-issues sweep (it already names `gh issue list` beside `fwx linear list`) |
| `templates/phase/report.md:15` | "its Linear key ... (`none filed` or `no Linear`)" |
| `docs/agent-guide.md:18,24,103,136,147,230,242-244,414,520,574-582,589-590,688` | commands, keys, team rule 1, shared file |
| `forge-plugin.json:12,16`, `permissions.json:6,14` | setup command `fwx linear project ensure`, `LINEAR_API_KEY`, two measured allow rules |
| Printed text in code: `lib/fwx/routes.py:44-58,69`, `execute/brief.py:224-227`, `execute/report.py:107-128`, `execute/facts.py:56-58`, `plan_step.py:204`, `commands/discuss.py:67-95`, `commands/tags.py:25-31,298-401` | |

`AGENTS.md` rule 8 already says "an issue in the tracker"; `CONTRIBUTING.md:42` already says "Open an issue" and never names Linear.
`NOTICE:19-20` records a copy: it changes only if `linear.py` is deleted.

### Must change: stack repository

| Where | What |
|---|---|
| `config/AGENT-SYSTEM.md:281-282,307,345` | `env.LINEAR_API_KEY`, `linear.labels`, "file an issue in the `forge` project in Linear" (an invariant that other projects' agents follow) |
| `config/mcp-registry.json` | `linear-forge`, and also `linear-Project-E` and `linear-Project-L`: three entries, not one |
| `config/forge.json:335` (`plugin_settings.fwx.linear`) | `{"labels": {"needs-owner": "needs-<owner>"}}` |
| `config/projects/forge.claude.json:47`, `fwx.claude.json:66`, `Project-B.claude.json:74` | server `linear-forge`; `linear_project: "forge"`; `linear_project: "Project-B"` |
| `Bash(gh issue create:*)` in `permissions.deny`: `Project-K:98`, `Project-E:125`, `Project-N:102`, `Project-L:69`, `Project-Q:103` | **these block GitHub filing in five projects.** The other 15 files (forge and fwx included) do not have the rule, although `command-guard-design.md:37-40` says every guarded project does |

`skills/forge/new-project/SKILL.md:181` and `references/environment-catalog.md:43` only offer Linear as an account server for a new project. That stays true for a project that chooses it. No other stack skill has a Linear rule: the remaining hits are "linear" as easing or geometry.

### Memory-like instructions (the owner's auto-memory, outside git)

`the auto-memory folder of the project`: `deferred-work-to-linear-by-phase`, `linear-free-limit-archive`, `linear-only-in-forge-session`, `engine-changes-wait-for-phase`, `authority-only-my-phase`, with their lines in `MEMORY.md` (21, 25, 32, 35, 41). They load in every forge session, so they would keep telling sessions to file in Linear after the move. The first three would be rewritten or deleted; the last two need one word.

### Stays as history

Files that contain the word (`git grep -il '\blinear\b'`): phase 02 8, phase 06 6 (CSS `linear-gradient` included), phase 07 12, phase 08 5. The plans in 07 and 08 describe unbuilt work written for Linear and would be re-read when those phases open.
`DTC-` keys: 39 fwx files hold 99 lines (49 distinct keys), and 20 forge test files plus a few engine files hold more. They are provenance comments. They stop resolving for anyone without the Linear workspace, which is already true for every public reader.

## 2. Tracker-dependent work: built, running or planned

| Piece | State | What it needs from the tracker |
|---|---|---|
| Factory (phase 07) | **Planned, not built.** `README.md:58-62` says "Planned; the pieces around it are built". `lib/fwx/factory/` does not exist, there is no `.apex/factory/` job in either repository, and `context.md` of 07 is the empty template. Paused by `milestone.md:13` and `philosophy.md:23` | `factory` (entry), `factory-review`, `factory-failed`, `needs-owner`, `mini-plan`, `full-plan`; comments with marks `fwx:claimed`, `fwx:handover`, `fwx:failed`, `fwx:needs-owner` (`plan-5.2b-tick-pr.md:165`); issue state type `backlog` or `unstarted` to claim (`plan-5.2a-container.md:105`); assignee; own comments told apart from the owner's |
| Label table `data/linear/labels.tsv` | Built. Its seven labels are the six above plus `review`. `factory-review` and `factory-failed` are written by nobody ("set_by factory"); `mini-plan` and `full-plan` appear in no code outside the table | flat labels |
| `fwx discuss` "waiting for the owner" | **Built and running** (`commands/discuss.py:67-96`): lists issues with `needs-owner`, `factory-review` or `factory-failed`, grouped by `updatedAt`. With the factory off, only a hand-set `needs-owner` can appear | label filter and `updatedAt` |
| `skills/factory-issue` | Built, with no consumer: `data/mechanical.tsv` is "not written yet" (`SKILL.md`, step 2) | label `factory`, idempotent create |
| Session filing (`fwx linear new`), executors' `outside`, `wave close --issue`, `tags label --issue`, `tags sync` | **Built and running** | create, comment, close with a reason, duplicate, `sev:*` and `phase:*` labels |
| `needs-owner` as a run result (`execute/run.py`, `data/stages.json`) | Built and running, but it is a **run state and exit code 3**, not a tracker label | nothing |
| `review` label on a PR (`gate/review_gate.py:33`, `core/arm.py:36`) | Built and running on GitHub already | nothing new |
| Weekly improvement (phase 08) | Planned, paused. Approved proposals become issues (`plan-6.2-musk-improvement.md:5,209`), passed through a redactor that is not built (`plan-6.1-analytics.md:393`) | create, comment |
| "Marshal Factory v2" | An outside MIT project used as a source. Heal `v2/heal/02-marshal-v2-adoptions` reads it and excludes "the factory, its dashboard, a server". fwx's sidebar phase copies its look (commit `641b310a`) and records: "the factory waits for a Project-M that does not exist yet ... we dont need the factory yet" (`plugins/fwx/.apex/milestones/v1/phases/01-orca-sidebar/context.md:10`) | nothing today |
| Two open heals (`forge v2/heal/01`, `fwx v1/heal/01`) | Running today; their backlogs are lists of DTC keys. Both put issue keys and phase 20 out of scope | the open DTC issues must stay readable until they close |
| Heal 16, phases 09 and 14 | Not on disk: the public history starts at `94ac7f47`. Only the owner's memory, ADRs and fwx branch names (`danitrrga/heal16-*`) remain | see Unproven |

**Would plain GitHub labels serve it?** Yes, for every label above. The differences found:
- GitHub issues are only open or closed. The factory plan's `backlog|unstarted` filter and "In Progress" have no equivalent, so they would become open/closed plus a label. The zazencodes factory already works that way with `factory:needs-info` and `factory:needs-human` (`07-factory/research/zazencodes-factory.md`, state table).
- Linear refuses a second label of a group ("seen live", `linear.py` docstring). On GitHub, one `sev:` and one `phase:` per issue is only what the client enforces.
- Agents post as the owner on both. Telling comments apart by the `<!-- fwx:` mark (`linear.py`, `MARK`) works the same.
- forge's GitHub repository already has `sev:low..critical`, `area:*`, `review`, `duplicate` and `wontfix`. It has no `factory*`, `needs-owner` or `phase:*`. fwx's has only GitHub's defaults, `dependencies` and `github_actions`.

## 3. Projects with the fwx plugin

`plugins` holds `fwx` in 12 of the 20 project files: Project-K, Project-C, Project-E, forge, fwx, Project-R, Project-S, Project-M, Project-H, Project-O, Project-Q, Project-B. None sets `linear_key`.

**The absence of `linear_project` in a project file does not mean "no Linear".** `forge/plugins.py:350` fills it with the remote's name, so every generated `.claude/fwx.json` found on this laptop names a project (eight of the twelve; the other four are not here).

| Project | Explicit evidence | Generated on this laptop | GitHub issues |
|---|---|---|---|
| forge | server `linear-forge` | `linear_project: forge`, key in env | public, on, **42 issues (5 open)** |
| fwx | `linear_project: "forge"` | `forge`, key | public, on, 0 issues |
| Project-B | `linear_project: "Project-B"` | key | repository not found under the owner's name |
| Project-E | server `linear-Project-E`; `gh issue create` denied | default name, key | private, on |
| Project-K | `gh issue create` denied | default name, key | private, on |
| Project-O | none | default name, key | private, on |
| Project-C, Project-H | none | default name, key | private, **issues switched off** |
| Project-Q | `gh issue create` denied | not on this laptop | not found under the owner's name |
| Project-M | none | not on this laptop | not found under the owner's name |
| Project-R, Project-S | none | not on this laptop | not checked |
| Project-L (**no fwx**) | server `linear-Project-L`; `gh issue create` denied | no key | not found under the owner's name |

What stops for each fwx project when `fwx linear` goes: `fwx discuss`'s waiting list, the pre-mortem's open-issues check, executors' filing of `outside` defects, the closing's comment and close, `--issue` labels, and the setup step of `forge project add`. Each already has a "not armed" path: `not_run(...)` in `discuss.py:73-76`, `open issues not read:` in `pre-mortem.md:19`, `no Linear` in `facts.py:58`, `issue: null` in `report.py:112`, `NOT RUN, NOT ARMED` in `tags.py:301`. So a project loses filing, not runs.
Project-L loses nothing: it uses Linear through its own MCP server, not through fwx.

Reading, the cleanest path for a project that keeps Linear: its own `linear-<project>` server (Project-E and Project-L have one), with fwx treating it as a project with no fwx tracker, where unfixed defects go to the part report and the session files them with its own tools. That uses the "not armed" path that exists and needs no second client. Supporting both trackers in fwx means keeping the 645-line client, its 242-line command and 1,579 lines of tests beside the new code.

## 4. Team mode and issue keys

- ADR 0024 is only about where the documents live (`fwx-docs`). It says nothing about issue keys or trackers and does not change.
- The rule is `plugins/fwx/docs/agent-guide.md:230`: "A phase is made with the Linear issue key (`fwx phase new <slug> --issue <KEY>`, as `VIT-42`), which a number already taken refuses."
- Who: any member who makes a phase. `state.py:251-252` requires `--issue` when `project.team` is on; outside a team it is optional. `discuss/SKILL.md:18` and `wayfinder/SKILL.md:46` tell the session to ask the person for the key.
- The code never contacts a tracker. `state.py:43` checks `LETTERS-NUMBER`, `:733` takes the number as the folder number, `:745` writes the key in the `author` row. A Jira key passes today; `#42` or `42` does not.
- Why the number matters (`state.py:698-701`): "so that two people's phases never meet on one number". A GitHub issue number keeps that inside one repository. It shares its counter with pull requests (forge is at 511), and two repositories that share one `.apex/` could meet on a number.
- Reading: a bare `42` is safer to type than `#42`, because bash reads an unquoted word starting with `#` as a comment.
- **No project uses team mode now:** no stack project file sets `team` or `docs_branch`, and the shared files found on this laptop (stack, design) do not either.
- `linear_project` is a field a team's shared file may set (`forge/lib.py:470`, guide `:242`), so removing it can break a team file outside these repositories. Unknown fields: see Unproven.

## 5. The two cases

### Against the move
1. **A public issue cannot be fully taken back.** `philosophy.md:20` "Consent for what cannot be undone"; `:27` "A public engine, separate personal data". forge and fwx are public. Executors file with nobody watching (`brief.py:222-227`), and `forge lint` has modes for files, commit ranges and commit messages, none for an issue body. Linear is private, so today a leak there is harmless.
2. **It swaps one cost for another.** `philosophy.md:7` "Build nothing 'just in case'". Linear works today, and its 250 cap has a workaround (archiving completed issues). A `fwx issue` that copies every verb of `fwx linear` is the same size of code for the same result.
3. **One view of all projects is lost.** `philosophy.md:17` "One tool per job". Linear shows every project in one place; GitHub needs a query per repository or a Project board, and the machine's `gh` token has no `project` scope.
4. **It touches 12 projects for a problem seen mostly in one.** Two have issues switched off and three deny `gh issue create`.

### For a smaller version
1. **The rule is already broken, so doing nothing is not neutral.** ADR 0013 says "No GitHub issues opened by agents"; forge has 42, all under the owner's account and 39 of them opened on 2026-12-21. `philosophy.md:17` "One home for each thing": there are two homes now.
2. **Delete first.** `philosophy.md:9`. Four of the seven labels have no code that sets them, and the factory is paused (`:23`). `gh issue` already creates, lists, comments and closes. A small version deletes `fwx linear`, its key, setup step and labels, and adds no replacement object until a caller needs one.
3. **Keep the person at the public step.** `philosophy.md:20,24`. Executors only report `outside` (the shape exists); the orchestrator files after a personal-data check. That removes the leak path in Against 1 instead of guarding it. It narrows `principles.md` rule 12, which today has executors file.
4. **fwx is not a tracker.** `identity.md:19`: "Not an issue tracker or a backlog. Issues live in the project's tracker". A thin or absent client fits that line better than either full client.
5. **The owner has already set the order.** `milestone.md:24`: phase 20 comes first, then the docs phase, "so the docs describe GitHub issues from the start".

The deciding question between the two is Against 1: whether an agent may publish an issue on a public repository without a person or a lint in between.

## Files read
forge: `AGENTS.md`, `README.md` (parts), `.apex/project.md`, `.apex/AGENTS.local.md` (as loaded), `.apex/durable/philosophy.md`, `value.md` (first part), `identity.md` (grep), `command-guard-design.md` and `config-architecture.md` (parts), ADRs 0013, 0018, 0023, 0024 whole, 0014 and 0021 by grep, `milestones/v2/milestone.md`, phase 20 `context.md`, phase 07 research by grep (`plans-vs-master.md`, `plan-5.1`, `5.2a`, `5.2b`, `zazencodes-factory.md`), phase 08 by grep, both v2 heals' `plan.md` and `status.md`, `forge/plugins.py:325-390`, `forge/new.py:800-840`, `.github/ISSUE_TEMPLATE/ticket.yml`.
fwx: `forge-plugin.json`, `permissions.json` (rules), `data/linear/labels.tsv`, `playbooks/principles.md`, `playbooks/orchestrating.md` rules 1-7, `skills/factory-issue/SKILL.md`, `skills/execute/references/factory-return.md`, `docs/agent-guide.md` (sections 3, 4 and the command entries), `lib/fwx/linear.py` (parts), `state.py:30-60,696-750`, `commands/discuss.py:40-100`, `execute/brief.py:218-232`, `.apex/` of fwx (sidebar context, heal plan).
stack: `config/AGENT-SYSTEM.md:275-350`, `config/mcp-registry.json` (Linear entries), `config/forge.json` (Linear and `gh` lines), all 20 project files (named keys only), `skills/forge/new-project/SKILL.md:176-186`.
GitHub, read only: issue, label and repository metadata of forge, fwx and stack; visibility of nine other names.

## Limits
Input: the owner's intent in `context.md`. Output: the documents and rules to change, for the discuss. The code of `fwx linear` and GitHub's API semantics belong to other angles and are only cited here. The eight generated project settings were read for the named keys only; no secret value was read or printed.

## Unproven
- could not look at heal 16, phase 09 or phase 14: their folders are not in forge's published history on this laptop, and `.forge-data.git` is not here. The two heal 16 files that phase 20's `context.md` cites (`council-r2-gemini-redteam.md`, `trace-t4-backlog-hygiene-and-linear.md`) are missing for the same reason.
- could not look at Linear itself: no issue was listed, so the number of open issues, the labels that exist there, the use of `needs-<owner>` and whether each project's Linear project exists are not checked. `context.md` says 93 open in `forge`.
- could not look at Project-B, Project-Q, Project-M and Project-L on GitHub: "Could not resolve to a Repository" under the owner's name. They may have another name or owner.
- Not checked: whether fwx or forge refuses, warns about or ignores a leftover `linear_project` or `linear` key after the field is removed.
- Not checked: whether any project's own documents or code tell its agents to use Linear (the brief said not to open them).
- Not checked: which of the 42 GitHub issues an agent opened and which the owner did; all carry his account.
- The workaround for the 250 cap rests on the owner's memory file `linear-free-limit-archive.md`, not on a run.
- The wording and line numbers of files that other lanes are editing now (fwx `AGENTS.md` on `fwx/v1-01-orca-sidebar`, forge `feat/project-plugin-settings`) may move.
