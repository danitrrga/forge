# Docs audit: what forge's and fwx's public documentation lacks for a newcomer

Angle: identify gaps only, no documentation written. Scope: public docs only (forge `README.md`, `AGENTS.md`, `CONTRIBUTING.md`,
tracked `docs/`, `examples/`; fwx `README.md`, `CONTRIBUTING.md`, `AGENTS.md`, `docs/`, `skills/`, `playbooks/`).

Notation. `[B]` = forge at `origin/fwx/v2-14-one-package` (read with `git show`), which is how the docs will be after 14.5 merges;
`[M]` = forge `master`; `fwx/` = `~/dev/Projects/forge/plugins/fwx` at master (9f6ce5e). Each gap is marked
**(code)** when checked against code or a command's output, **(read)** when only read in the docs.

## Branch fixes already (judged as after the merge)

- An installer and a real Quickstart (`[B] README.md:149-208`, `[B] install.sh`); `[M] README.md:148-195` was a manual clone.
- `docs/agent-guide.md` (new, 437 lines): one section per command and per doctor row, and each doctor FAIL line points at its section
  (`[B] docs/agent-guide.md:3-7`, enforced by `tests/test_agent_guide.py` per `[B] AGENTS.md:180-181`). This is the de facto troubleshooting
  reference.
- `CONTRIBUTING.md` exists (`[B] CONTRIBUTING.md`); on master `README.md` linked one that was not there (`git ls-files CONTRIBUTING.md` empty on master).
- The stack renamed to `~/stack` everywhere it is described (`[B] forge/lib.py:24`); `[M] bin/forge -h` still says "the two homes (~/forge stack ...)".
- Hindsight memory documented (`[B] README.md:137-138`, `[B] docs/agent-guide.md:77-80, 303-309`).
- Commit with plain git, `forge commit` gone (`[B] AGENTS.md` Committing; no `commit` parser in `[B] forge/cli.py:2856-3068`).

## 1. A newcomer's path

### forge

| Step | Covered by today ([B]) | Gap |
|---|---|---|
| Find it, decide it is for them | `README.md:1-37` (what, why), `:502-505` (Not a fit?) | The first install line is at `:149`, after ~110 lines of fwx philosophy, status and borrowings (`:39-147`). Requirements are at `:479-485`, near the end, and incomplete (below). |
| Install | `README.md:149-184`, `agent-guide.md:229-232`, `install.sh` | `forge plugin add <owner>/fwx` (`README.md:162,179`, `install.sh` last lines, `agent-guide.md:231`) never names the owner; no forge doc links fwx's repository (only github.com links: `README.md:7, 505`). |
| First project | `README.md:186-196, 244-262`, `agent-guide.md:234-235` | Adopting a project sets up the GitHub PR guard and review gate by default (`forge/cli.py:3039`, `--no-guard` is the opt-out; `README.md:261-262`), but no user-facing doc explains what the gate then demands of every PR (the explanation lives in contributor `AGENTS.md` and fwx `docs/agent-guide.md` §5). No filled example of a project file (`examples/project.claude.json` is empty fields plus one 2,000-character `_doc` string). |
| First session | `README.md:15-16, 309-311` (SessionStart sync), `agent-guide.md:42` ("restart the session") | Nothing says what the person sees in the first session or what `.claude/AGENT-SYSTEM.md` is for. `install.sh` and `agent-guide.md:231` say next is `forge start @<profile>`, but `forge init` makes no profile (`[B] forge/cli.py:2741-2786`, `cmd_init`, has no profile step) **(code)**. |
| Secrets | `README.md:198-201, 377-378`, `agent-guide.md:100-102` | It says "put your Linear key in `~/.forge/credentials/secrets.json`", but not who writes it or how: the agent the README tells to do the setup (`:151`) is read-denied on `credentials/**` (`[B] forge/hooks.py` secret deny, `agent-guide.md:100-101`) and K4 refuses shell writes there (`README.md:183-184`). |
| First phase with fwx | `README.md:39-147` (philosophy, status), `:147` "fwx's own README has the command list" | No link and no steps. The one instruction is wrong: "`framework: true` in its project file" (`README.md:33-35, 42-44`), which the code refuses with `framework: true is not read any more: list the plugin instead, plugins: ["fwx"]` (`[B] forge/lib.py:633-634`) **(code)**. |
| When it breaks | `forge doctor` + `agent-guide.md` §9 (every row, cause, fix) | Good for an agent. A human has no troubleshooting or FAQ page; `README.md:450-455` covers only SKIP/FAIL wording and one row. |
| Update / uninstall | `README.md:223-234, 487-500`, `agent-guide.md:243` | Two procedures disagree (see Scattered). |

### fwx

| Step | Covered by today | Gap |
|---|---|---|
| Find it, decide | `fwx/README.md:1-28` | No "what you need": the prerequisites are spread out and incomplete (see Missing). |
| Install | `fwx/README.md:60-71` | The by-hand install omits that `worktree.baseRef` must be `"head"` before the first `fwx wave run`, otherwise `wave new` refuses (`fwx/docs/agent-guide.md:108-110`). |
| Configure | `fwx/README.md:47-58`, guide §3 | Fine for keys. Missing: by default the high/critical council seat runs on Antigravity (`fwx/lib/fwx/config.py:50, 63`: `agents: {"council": "antigravity"}`, a Gemini model) **(code)**; only `guide:129` mentions it, with no word on needing agy or how to run Claude-only. |
| First phase | `fwx/README.md:43-45` (skill names), `playbooks/stage-commands.md:18-24` (an agent playbook) | No walkthrough: type `discuss` → (gather-context, wayfinder run inside it) → `premortem` → the stop → `execute` → part reports → close → PR → review gate → merge; nor what each stop asks of you, how to resume, cancel or go back. The README diagram (`fwx/README.md:10`, `docs/workflow-tree.svg`, last changed 2026-11-12) is stale (see Wrong). |
| When it breaks | guide §8 recipes (`fwx/docs/agent-guide.md:659-689`), exit codes `:86-89` | Agent-facing only; the README has no pointer to recovery. |
| Contributing | `CONTRIBUTING.md`, `AGENTS.md` | No command runs the whole suite locally (CI loops over `tests/test_*.py`, `.github/workflows/checks.yml:40-60`); `fwx test` points to `forge test fwx`, which forge refuses (Wrong, below). |

## 2. Gaps

### Missing

- **Enabling fwx in a project, from forge's side**: no forge doc says `plugins: ["fwx"]` or `forge project add --plugin fwx` is the switch (only `fwx/docs/agent-guide.md:661`, `examples/forge.json` `_doc`). **(code)**: `[B] forge/lib.py:633-634`.
- **What Orca is**: there is no link or definition in either repo (grep for an Orca URL: none). It is required for `fwx wave run` (`fwx/README.md:70`), assumed by `[B] README.md:151` ("Claude Code, in Orca") and `:317-321` ("Move to Orca"). **(read)**
- **Complete prerequisites**: `[B] README.md:479-485` lists Python, git, claude, codex, node. It leaves out `orca` (`:172`, Windows step only), `gh` (`forge guard`, `forge prune` `:468`, fwx's CI gate `fwx/docs/agent-guide.md:151-155`), `mise` (the installer fetches it), Linear (optional? see Hard), Antigravity plus Gemini for the default council (`fwx/lib/fwx/config.py:63`) and `agent-browser` 0.43.0 for the UI walk (`fwx/docs/agent-guide.md:224`). `fwx/README.md:69-71` names only Python, git, Git for Windows and Orca. **(code for council; read for the rest)**
- **The review gate for a user**: what severity means, who reviews, why a PR sits pending, what an "owner merges" PR is. It appears only in contributor `AGENTS.md` and `fwx/docs/agent-guide.md:365-405`, yet `forge project add` arms it by default (`[B] forge/cli.py:3039`). **(code)**
- **Setting up the gate without forge**: `fwx/docs/agent-guide.md:385-386` says "a repository guarded by the setup tool calls this workflow" but gives no by-hand recipe for the caller workflow, ruleset or Actions policy. **(read)**
- **Memory as a concept**: the README never says what memory is for, or that once one project has a backend, every project without one FAILs (`[B] scripts/sync/memory_doctor.py:264-283`). Only `agent-guide.md:304` says it. **(code)**
- **Project fields with no public doc at all**: `claude_md_excludes`, `mcpjson_approved`, `mcpjson_disabled`, `memory_lite_store`, `ui_image` are in `PROJECT_FIELDS` (`[B] forge/lib.py:398-483`) and in none of README, agent-guide, `examples/project.claude.json` or the fwx guide. 43 fields exist; the README sends readers to the source (`README.md:301-302`). **(code)**
- **The `agy` (Antigravity) integration row**: the Integrations table (`[B] README.md:329-332`) has `codex` and `consent` only, though `:31` lists three switches. **(read)**
- **forge commands in the README's command list**: `forge import` and `forge export` exist (`[B] forge/cli.py:3051, 3062`) and have guide sections (`agent-guide.md:215-220`) but are missing from `README.md:421-448`. **(code)** All 26 subcommands have a guide section, `session-start` included.
- **fwx commands**: every object of `fwx --help` has a `### fwx <object>` section (`fwx/docs/agent-guide.md:488-657`), so none is missing. Every skill is named in guide `:35`. The README lists 8 of 9 skills (`factory-issue` is typed-only, by design per `:38`). **(code: ran `fwx --help`)**
- **A doc nothing links**: `fwx/docs/session-rubric.md` is not linked from README, AGENTS, CONTRIBUTING, the guide, skills or playbooks (grep). **(read)**

### Wrong or stale

- `framework: true` turns fwx on: `[B] README.md:33-35, 42-44`. The code refuses it (`[B] forge/lib.py:633-634`), and `examples/forge.json` `_doc` says to list the plugin. **(code)**
- fwx guide, shared file: "a shared `framework: true` fills `LINEAR_API_KEY` ... and brings fwx's permission rules" (`fwx/docs/agent-guide.md:240-244`), and `framework` is listed as a shared field. Code: `SHARED_FIELDS` keeps `framework` "only so that a shared `framework: true` is read and refused" (`[B] forge/lib.py:467-469, 633`). **(code)**
- Ownership record path: `[B] README.md:490` says `~/.local/state/forge/owned.json`; the code uses `~/.forge/state/owned.json` (`[B] forge/lib.py:25-26`, `forge/owned.py:72`); `agent-guide.md:39` is right. **(code)**
- `forge update engine` (`[B] docs/agent-guide.md:13`): the engine answers to the name `forge` (`[B] forge/update.py:15-18, 51`, `ENGINE = "forge"`). **(code, not run)**
- `fwx test` prints `now 'forge test fwx'` (`fwx/lib/fwx/routes.py:93`). `forge test fwx` prints "fwx's suite lives in fwx's own repository, run it there". It is a dead loop. `fwx/docs/agent-guide.md:30, 485` repeat "run ... by the setup tool's runner" and `'forge test fwx'`. **(code: ran both)**
- fwx guide names forge's doctor rows `fwx ignore`, `fwx fields`, `fwx tags` (`fwx/docs/agent-guide.md:11`); forge names them `framework ignore/fields/tags` (`[B] forge/cli.py:1866-1870`). **(code)**
- fwx guide `config/projects/<name>.json` (`fwx/docs/agent-guide.md:197`): the file is `<name>.claude.json` (`[B] forge/lib.py:164`). **(code)**
- `forge commit` runs the `.apex/` naming rule (`fwx/docs/agent-guide.md:69`, also `fwx/lib/fwx/execute/close.py:32` comment). After the merge, forge has no `commit` command. **(code)**
- "No real session has closed yet" (`[B] README.md:59-61, 136`): 15 phase `audit.tsv` files in this checkout's `.apex/` record a `closed` stage. **(code: grep of audit logs)**
- "What exists today" lists discuss, premortem and execute only (`[B] README.md:132-136`). heal, wayfinder, gather-context, recap and catch-up exist (`fwx/skills/`). **(code)**
- A dangling sentence: "That is the full workflow, every step and every exit. An interactive version is coming." (`[B] README.md:48`). The diagram it refers to was removed (commit 6a93012e, "README ... point at fwx's own repository"). **(code: git log -S)**
- fwx README diagram (`fwx/docs/workflow-tree.svg`): its labels show "Session profile (planned)" (profiles are built: `[B] README.md:266-294`), "PR: you merge" (low/medium/high PRs are armed and GitHub merges them: `fwx/docs/agent-guide.md:374-379`), a large factory lane (paused: `fwx/docs/agent-guide.md:38`), and no heal, wayfinder, premortem or execute. **(read: SVG text labels only)**
- `install.sh` next steps and `agent-guide.md:231`: `forge start @<profile>` right after install, when no profile exists yet (above). **(code)**
- `examples/forge.json:2` `_doc` points readers to "docs/portable-design.md section 4" in "the data history", which is not a public file (`git ls-tree` of `[B] docs`: only agent-guide, harness-facts, harness-support). **(code)**
- Banner alt text still says `~/forge` (`[B] README.md:3`); the image itself was not looked at. **(read)**
- A public skill cites this repo's own history: "as phase 19 had 19.1 and 19.2" (`fwx/skills/wayfinder/SKILL.md:30`). **(read)**

### Hard (assumes what a newcomer cannot know)

- **Undefined fwx terms**:
  - "wave": no definition in the fwx README or guide (grep: 0). It appears in `fwx/README.md:3` and in the `fwx wave` commands.
  - "parcel": `fwx/docs/agent-guide.md:372, 587-593`, shown only by its output form.
  - "tramo": Spanish, `:424-425`, plus agents `ui-walker`, `ui-verifier`.
  - "plane" (`session|factory`): `:443, 627`.
  - "seat": `:393, 471`.
  - "council": `:129, 378`, also a model role in `config.py:27-28`.
  - "the stop", "freeze", "round", "needs-owner", "owner" (a single male owner, "his", throughout the skills and playbooks).
  - "cache-tax": `fwx/playbooks/orchestrating.md:12`, an outside tool named as if known.
  - phase, part and subphase are defined (`fwx/docs/agent-guide.md:7-9, 64`); heal is defined (`:546-548`).
- **Undefined forge terms**: "K4" (`[B] README.md:395-397`, a test id used as a name); "GSD" (`:45, 127`, no link); "stack" is defined late (`:154, 232`); "frozen", "trim", "common skills", "set" vs "group" (`forge config` says `set:` for groups, `agent-guide.md:159`); "NOT RUN, NOT ARMED" is explained (`README.md:450-452`).
- **Linear**: the forge Quickstart tells you to add a Linear key (`[B] README.md:198-201`); fwx's README never mentions Linear. Whether fwx works without it is only implied (`fwx/skills/execute/SKILL.md:19`: "No `linear_project` or no key: say so"). `forge-plugin.json` runs `fwx linear project ensure` as a setup step. **(read)**
- **Who the reader is**: `[B] README.md:151` says "the agent you already have ... installs forge", while the rest addresses a person. `agent-guide.md` is for agents. Nothing says which doc a person reads and which they hand to their agent. **(read)**
- `README.md` sentences up to 400+ characters (for example `:308`, `:331`, `:437`, `:439`) carry reference detail in the user guide. **(read)**

### Scattered (one thing in several places that disagree)

- **Turning fwx on**: `README.md:33-35, 42-44` (`framework: true`) vs `examples/forge.json` `_doc` and `fwx/docs/agent-guide.md:661` (`plugins: ["fwx"]`) vs `fwx/docs/agent-guide.md:240-244` (shared `framework: true` works).
- **Updating**: `README.md:223-230` (git pull + skills + sync + doctor) vs `agent-guide.md:243` (`forge update --apply`, "the engine and the pins") vs `README.md:444` (`forge update` described as toolchain-only) vs `agent-guide.md:13` (`forge update engine`).
- **fwx's install line**: `<owner>/fwx` (`[B] README.md:162, 179`; `install.sh`), `OWNER/fwx` (`agent-guide.md:231`), `danitrrga/fwx` (`fwx/README.md:62`).
- **Orca as a requirement**: in the Windows steps only (`README.md:172`), in `fwx/README.md:70`, absent from `README.md:157-164` (Linux) and `:479-485` (Requirements).
- **Principles in four places, in different numbers and words**: `[B] README.md:72-114` (9 opinions), `fwx/README.md:14-25` (5), `fwx/CONTRIBUTING.md:6-27` (7), `fwx/playbooks/principles.md` (40 lines).
- **The review-gate table and record rules, twice**: forge `AGENTS.md` (Branches and CI) and `fwx/docs/agent-guide.md:365-405`. forge's copy says "Claude + Gemini 4 Neon", fwx's says "two model families". The engine "holds no code of it" (`AGENTS.md` Layout).
- **`forge project add` flags**: `README.md:244, 423` omit `--no-command-guard`, which `README.md:397`, `agent-guide.md:206` and `cli.py:3040` have.
- **The full command list, twice**: `README.md:421-448` and `agent-guide.md` §7. They already differ: import and export are missing from the README.

## 3. Missing in kind, ranked by friction removed

1. **A first-phase walkthrough for fwx** (what you type, what you see at each stop, what is asked of you, how to resume, cancel or go back, and what happens to the PR). This is the step with no human doc at all: today it is skill runbooks written for the orchestrator plus a stale diagram, and it is where the product's value lives.
2. **A complete "what you need" block in each README** (Orca, gh, GitHub, Linear optional or not, Antigravity/Gemini or the Claude-only fallback, Developer Mode, mise, agent-browser). Hidden prerequisites fail late: the council at close, the gate on the first PR.
3. **A glossary** (both repos' terms: stack, machine folder, engine, plugin, profile, group/set, trim, frozen, guard/K4, review gate, severity/parcel, phase/part/subphase, milestone, heal, wave, round, seat/council, plane, stop, orchestrator/worker, owner, NOT RUN NOT ARMED). Every doc already leans on these words; one page fixes the most sentences.
4. **A concepts page with one diagram** (two homes + engine + plugins → generators → generated files per harness; where fwx plugs in; what the gate guards). The diagram helps most here. The private architecture board (`.apex/research/architecture/overview.spec.json`, sections "The big picture", "What forge does", "The fwx workflow") already has this shape; `docs/assets/fig-sync.png` covers only the sync half.
5. **A filled example project file** (servers, skills_keep, plugins `["fwx"]`, checks, protected_paths, memory), beside the empty template, with a field table generated from `PROJECT_FIELDS` the way `harness-support.md` is generated.
6. **Human troubleshooting** for fwx (a pending gate, a refused stage, a cut run, used-up rounds). The content exists for agents (`fwx/docs/agent-guide.md:659-689`); it needs a pointer and plain words. forge's doctor + guide §9 already covers forge.
7. **An FAQ**: least needed once 1-6 exist ("do I need Orca/Linear/Gemini?", "can I use fwx without forge?", "why did my PR not merge?").

## 4. Proposed smallest set

forge repo:
- `README.md`, slimmed: what it is and for whom, the complete requirements, install, first project, the next step (link to fwx's first-phase doc), links to concepts and the guide.
- `docs/concepts.md`: the two homes, the data flow, plugins, profiles, the guards and review gate as a user meets them, memory, one diagram, and the glossary of forge terms.
- `docs/agent-guide.md`: kept as the reference. It gains a project-field table (test-enforced like the commands) and the fixes above.
- `examples/project.example.json`: a filled project file with fwx on.

fwx repo:
- `README.md`, slimmed: what it is, what you need, install, one link to the walkthrough, with the diagram redrawn or removed.
- `docs/first-phase.md`: the walkthrough from `discuss` to a merged PR, with the stops, resume, cancel, and the gate from a user's side.
- `docs/glossary.md`: fwx's terms, linked from the README, the guide and the forge concepts page.
- `docs/agent-guide.md`: kept as the reference, with the stale names fixed.

What existing docs should stop carrying:
- forge `README.md`:
  - "The opinions behind it" and "Borrowed on purpose" (`:72-128`), which are fwx's and already in fwx's README, CONTRIBUTING and `playbooks/principles.md`.
  - The built/parked/planned status (`:50-52, 59-61, 130-145`), which goes stale (it already has).
  - The full command block (`:419-448`), a duplicate of guide §7 and `--help` that is already incomplete.
  - The security deep dive (`:385-417`), which belongs in guide §6, leaving a short summary and a link.
  - skill-bench (`:346-369`), which belongs in `benchmarks/skill-bench/README.md`.
  - The dangling `:48`.
- forge `AGENTS.md`: the review-gate table and record rules, which are fwx's (point to fwx's guide §5).
- `examples/forge.json` `_doc`: the pointer to a private doc. Its key-by-key prose would fit a reference section better than a one-line JSON string.
- fwx `README.md`: the stale workflow tree.
- fwx `docs/agent-guide.md`: the "`forge test fwx`", "`forge commit`", "`fwx ignore/fields/tags`" and shared-`framework` claims.

## Files read

- forge `[B]`: `README.md`, `docs/agent-guide.md`, `AGENTS.md` (diff), `CONTRIBUTING.md`, `examples/forge.json` (diff), `examples/profile-def.json` (diff), `examples/AGENT-SYSTEM.md` (diff), `examples/project.claude.json`, `install.sh` (tail), `docs/harness-support.md` (head), `docs/harness-facts.md` (head).
- forge code `[B]`: `forge/cli.py` (parsers 2856-3068, doctor rows 1866-1870, 1338, `cmd_init` 2741-2786), `forge/lib.py` (24-26, 164-176, 398-483, 467-469, 633-634), `forge/update.py` (15-18, 51, 407-413), `forge/owned.py` (9, 72), `forge/hooks.py` (secret deny 340-432), `scripts/sync/memory_doctor.py` (38-47, 262-285).
- forge `[M]`: `README.md` (structure, Quickstart 148-200), the output of `python bin/forge -h`, `git ls-files docs examples`, `git log -S workflow-tree -- README.md`.
- fwx: `README.md`, `CONTRIBUTING.md`, `AGENTS.md`, `docs/agent-guide.md`, `docs/session-rubric.md` (head), `docs/workflow-tree.svg` (text labels), the `SKILL.md` of discuss, premortem, execute, gather-context, wayfinder and heal, the heads of catch-up, recap and factory-issue, `playbooks/orchestrating.md`, `playbooks/stage-commands.md`, `forge-plugin.json`, `lib/fwx/config.py` (27-29, 50, 63), `lib/fwx/routes.py:93`, `lib/fwx/state.py:693-750`, `.github/workflows/checks.yml:36-60`, the output of `fwx --help`, `fwx test` and `forge test fwx`.
- `.apex/research/architecture/overview.spec.json` (section titles only); `.apex/milestones/*/phases/*/audit.tsv` (grep for `closed`).

## Limits

- Input: the public docs of both repos and the phase branch's docs. Output: this file only.
- Where this angle meets others: the look (style, websites) is out of scope. The private docs (`AGENTS.local.md`, the untracked `docs/`, `.apex/`) were not judged as docs; `.apex/` audit logs were read only to test one public claim.
- The proposals in §3-4 were asked for. They are not extraction.

## Unproven

- Could not run `install.sh`, `install.ps1`, `forge init`, `forge project add` or `fwx phase new`: each writes outside the repo. Their behaviour is read from code only.
- `forge update engine` failing is read from `update.py`, not run.
- Not checked: whether an agent can write `credentials/secrets.json` at all. Claude Code needing a Read before an Edit is harness behaviour, not tested. Which `Edit` denies cover `~/.forge/credentials` was not traced through `one()` in `forge/hooks.py`.
- Not checked: whether a by-hand `claude plugin install fwx@fwx` puts the `fwx` command on PATH for the skills.
- Not checked: what `forge project add` does to a repository with no GitHub origin when the guard is on by default.
- Images were not viewed: the banner, `fig-*.png` and `workflow-tree.svg` were judged by alt text and SVG text labels only.
- Not read: the bodies of `fwx/agents/*.md`, `fwx/templates/*`, `fwx/skills/*/references/*`, `fwx/playbooks/principles.md`, `fwx/playbooks/style.md`, `fwx/data/linear/templates/*`, the full `docs/harness-facts.md`, `benchmarks/skill-bench/README.md`, `[B] docs/assets/src/transcript.json`, `examples/new-handoff.md`, `examples/templates/*`.
- The completeness of doctor-row sections rests on `tests/test_agent_guide.py` as described in `[B] AGENTS.md:180-181`; the test was not run.
- The CI behaviour claimed in `[B] README.md:517-519` (`select_suites.py`) was not checked.
