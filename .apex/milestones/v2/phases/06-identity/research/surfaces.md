# Surfaces the owner sees or touches when he works with fwx in Orca (baseline, 2026-11-26)

Extraction only. `design/system/` means `design/system/DESIGN.md`, `surfaces.md`, `decisions.md`. Paths are relative to `~/dev/Projects/forge`.

Screenshots in this folder: `surfaces-session.png` (the real panel as Orca draws it now: the empty state), `surfaces-status-bar.png` (the real status bar: no fwx chip), `surfaces-session-live-run-approx.png` (the panel's real `panel.html` fed a snapshot built by the real `session.ts`, drawn in headless Chromium with stand-in `--orca-*` colours, so the colours are approximate and the structure is exact).

## 1. Orca status bar chip

- Files: `plugins/fwx/orca/orca-plugin.json` (item `session`, text `fwx`, icon `hammer`, command `open`), `plugins/fwx/orca/src/session.ts` (`chipText`, `tooltip`, `bar`), `plugins/fwx/orca/src/worker.ts:77-82` (`statusBar.update`, tone `accent` when a phase or a live run exists, else `neutral`; hidden when the workspace has no fwx project).
- Shows: `<project> · <phase> · <stage> · ▰▰▰▱▱▱▱▱` (8 cells, `session.ts:211`); `<project> · no phase` with no phase; with a live `fwx wave run` it takes over: `<project> · <part> · <step> (<open workers>/<workers>)` (`session.ts:218-225`). Sample from the real code: `forge · 10.2-sync · wave 2 (1/3)`. The profile segment is always null today (`profileOf` returns null, `session.ts:74`).
- Tooltip: one line joined by ` · `, Orca does not break lines: `Workflow 10.2-sync (wave 2) · Milestone v1 · ✓ 08-steering · ✓ 09-trim · ▶ 10-nested-repos (executing) · ○ 11-fwx-identity · Parts ✓1 ▶2 ○3 · Branch fwx/v1-10-nested-repos` (`session.ts:232-243`).
- Produced by: the plugin's trusted worker, which runs `fwx session --json`, `fwx phase list --json`, `fwx wave list --json` in the workspace in view on `workspace.changed` and every 5 s (`worker.ts:9,49-57,104,114`).
- Met: always visible while a workspace with `.claude/fwx.json` is in view; click runs `open`, which runs `orca-ide plugin open local.fwx-session --panel session` (`worker.ts:25-32`). Live at capture time: the chip is not in the bar (`surfaces-status-bar.png` shows only usage meters, Agent, updates, hosts), because the workspace in view has no fwx project or the worker could not read it (`orca plugin logs` shows `reading the workspace failed: plugin is not enabled with current consent` at 00:24 and two worker restarts).

## 2. Orca "Session" panel

- Files: `plugins/fwx/orca/panel.html` (one `<style>` block, DOM built by `render(s)`, `panel.html:8-98`), `src/protocol.ts` (`session.get` request, `session.changed` event).
- Shows, top to bottom: project name (15px, 600); a meta line with profile and branch; a 6px progress bar with a `<stage> · part N/M` label and a percentage; a `WORKFLOW` section only while a run is live (current part, its step, one row per planned task or extra worker with a `✓ ▶ ○ ✕` mark and a tag such as `executor · running`, `failed`, plus the last event line); then a `MILESTONE V1` section: every phase of the milestone with its stage, the current phase's parts beneath it as `Part N · <name>`. Empty state: `This workspace has no fwx session.` (`panel.html:55`, seen in `surfaces-session.png`: centred muted line on a black field).
- Look: Orca theme variables (`--orca-background`, `-foreground`, `-muted`, `-muted-foreground`, `-primary`, `-border`), `system-ui` 13px, section headings forced upper case by CSS (`text-transform: uppercase`, `panel.html:18`) so they read `WORKFLOW`, `MILESTONE V1`; marks `✓ ▶ ○ ✕` (`✕` is one of the glyphs `design/system/decisions.md` lists as "not in the terminal font"). The panel never uses `--forge-*` tokens.
- Produced by: the same worker (`orca.panels.post('session.changed', ...)`, `worker.ts:83`).
- Met: opens in the right sidebar by clicking the chip or the plugin's panel entry; he reads it, nothing in it is clickable (no handlers in `panel.html`).

## 3. Other Orca integration: what `fwx wave run` creates and sends

All in `plugins/fwx/lib/fwx/execute/orca.py` (every `orca` call) and `execute/run.py` (what is said). Commit `cee7329` (2026-11-26) is the last pass over how these render.

- **Orca run**: objective `fwx <part> (<run>)` (`run.py:773`), the container of the workers.
- **Run terminal (sender)**: if the run was started from an Orca terminal (`ORCA_TERMINAL_HANDLE`) it uses and never closes it; otherwise it creates one titled `fwx run <run>` in the phase worktree's workspace, in the background, and closes it at the end (`run.py:740-751`). `session/SKILL.md` step 5 forbids the session from opening a terminal for it ("a tab beside the owner's chat in the main checkout's workspace is what he rejected").
- **Worker cards**: one Orca worker per agent, `claude`, with `--task-title "<part> <unit> (<role>[, #<k>])"` (`run.py:445`), in its own worktree under `<main>/.claude/worktrees/`. The worker's spec is its agent file plus the base context (`run.py:408-425`). These are the cards he sees in Orca's agent list; he can answer a worker that waits on a prompt there (`run.py:22-23`).
- **Status mail to the orchestrator chat** (`--orchestrator orca_session_id:<uuid>`; the chat that started the run), type `status`, one card each (`run.py:341-402`, `finish` at `run.py:~845`):
  - after each wave: subject `[<part>] wave <n>/<N> merged`, body `<done>/<total> tasks -> <sha8>`;
  - at the end: subject `[<part>] run <R> <done|failed|needs-owner>`, body `<why>` + blank line + `Details: fwx wave --run <R> --json`;
  - a worker's question or escalation: subject `[<part> <unit> dispatch:<D>] <question on one line, 160 chars>`, body `The <type> of a worker of run <R> (...):`, the text, and the command that answers (`orca orchestration send --to dispatch:<D> --subject "Answer" --body "..."`).
  - A routine `worker_done` never reaches the chat (the run's inbox gets it).
- **Run stdout**: one plain line per step, flushed, no colour, no redraw (`run.py:77-80`, `note` calls): `run <R> started: <part>, branch <b>, <n> waves`; `worker <unit> started (<role>, <model>[, attempt k])`; `worker <unit> done` / `failed: <line>`; `wave <n> merged: <a>/<b> tasks, head <sha8>`; `gate started (final merge, then the checks)`; `gate passed|failed: <evidence line>`; `review started on <a>..<b>`; `review findings: <n> found, <n> to fix, next <x>`; last line `run <R> <done|failed|needs-owner>: <why>[ (<n> worktrees kept)]`, exit 0/1/3. It runs with `run_in_background`, so the owner does not watch this stream; the orchestrator relays (or he sees it only if he started the run in his own terminal).
- **State he can read**: `fwx wave list` (one line per run: `<run> part=<p> branch=<b> <state> pid=<n> <alive|dead> workers=<open>/<total> step=<s>`, `run.py:170-175`), `fwx wave list --json`, `fwx wave --run <R> --json`. Live data today: eight runs of `10-nested-repos`, six `failed`, one `active` with a dead pid, one `needs-owner`.
- Met: during every `fwx wave run` (step 5 and 6 of the session skill), in the chat as cards, in the agents list as workers, in the panel's Workflow section and the chip.

## 4. Text the orchestrator and skills print in chat

Where each convention lives and what is actually in force:

- **Stage banner**: `### fwx ▸ <STAGE>` with the stage name in capitals, announced at each stage (`skills/session/SKILL.md` rule 3). The only place outside `playbooks/style.md` that carries the banner. Other lines of `style.md` (`Units: 3/5 complete`, `◆ executor:u3 started (runs in a subagent, ...)`, `✓ executor:u3 done`, the closing `→ Reply "approved", or say what to change`) are in no skill, agent, hook or lib file (searched `skills agents lib playbooks tests hooks`); `style.md` says of itself "No check enforces these; they are a convention", and `session/SKILL.md` says "no agent reads a playbook".
- **Check** (`skills/discuss/SKILL.md` step 4): top of every reply, at most three lines (~50 words): what he understood; `Noted: ...` per decision; a bare yes read aloud (`I read your yes as b: ...`).
- **Rounds** (`skills/discuss/references/rounds.md`): `**Q1** - **<title>**: <body>`, options `a. <option>: <what it implies>`, `Recommended: <letter>, because <why>`, `---` between questions; he answers in one line (`1 b; 2 a (a note)`).
- **Playback** (`skills/discuss/references/playback.md`): prose `The problem`, `What we're building`, `Call outs` (flat bullets; every `agent-assumption` / `unexamined` row), in his language; revised until he confirms.
- **Session numbered questions** (`session/SKILL.md` rule 6): numbered, each option says what it implies, ends `Recommended: <n>, because <reason>`; after a part review the three options (good / implementation problem / intention misread).
- **One-line statuses**: the step 4 status line (size, parts, agents, branch), worktree clean-up line, `worktree setup: 1 command ran (log <path>)` (`SKILL.md:27`), `run <R> <status>: <why>`, `fwx wave setup` failure line `fwx wave setup: worktree setup failed: <command> (exit N, log <path>)`.
- **One-screen reports**: `templates/phase/report.md` (`# Report <n>: <phase>` with `Done`, `Assumptions`, `Outside`, `Evidence` (sha, command, exit code), `Handover`, `Diff`) saved as `report-<n>.md` by the session from the `state` agent's text (`skills/session/references/part-report.md`), pasted whole to the owner at the part review, then the `consider` findings, a `Noticed:` line and screenshots opened for him. `fwx report lint` errors (missing sha of the last evidence row) and warns on length. `templates/phase/state.md` (`Stage`, `Done`, `Next`, `Assumptions`, `Pointers`) is the resume file, written by the `state` agent; `fwx state lint`.
- **Phase close**: no conversation; a pull request with `## Why`, `## What changed`, `## Scope`, `## Verification` (`closing.md` step 1), one-line next-step suggestion.
- **Agent colour in the Claude Code transcript**: each `agents/*.md` has `color:`; the files read: demo pink, executor green, planner purple, pre-/post-mortem yellow, researcher cyan, reviewer / review-verifier / security-reviewer red, ui-walker / ui-verifier blue, skill-proposer and state orange (`playbooks/style.md` table assigns families; it also lists `state` under purple/plan, while `agents/state.md` says orange: they disagree). Labels `<role>:<id>` (`executor:u3`) apply to workflow `agent()` calls.
- **Workflow progress** (`workflows/ui-walk.js`): phase title `ui-walk`, `log()` lines `ui-walk: <what happened with counts>` (e.g. line 612, 708); the Claude Code workflow tree draws them.

## 5. The `fwx` CLI: human output and `--json`

- `bin/fwx` → `lib/fwx/routes.py` (the one table of names). `fwx --help` lists every object and verb, grouped in blocks, one line each, no colour.
- Human outputs read today: `fwx session` prints three `key: value` lines (`phase_dir`, `subproject`, `milestone`); `fwx phase list` prints `v1/10-nested-repos  phase-review  open` per phase and indented `08.1-executor` subphases; `fwx decision list` prints `D1  <timestamp>  agent-assumption  <text>` and `2 in force of 2 row(s)`; `fwx wave list` as in section 3.
- `--json` exists on `session`, `phase list`, `discuss`, `wave list`, `wave --run`, `verify`, `plan lint`, `linear list`, `project state`; the Orca worker reads three of them (`session`, `phase list`, `wave list`) and the discuss start JSON feeds the skill.
- `fwx statusline` (`lib/fwx/commands/statusline.py`) prints only the session's subproject (or `root`) and only when the project has subprojects; with none, an empty line (observed: empty output, exit 0). It is wired as a custom command widget of ccstatusline (`~/.config/ccstatusline/settings.json:64`; Claude Code's `statusLine` runs `ccstatusline`).
- No `fwx` file emits ANSI escapes or imports `forge.ui` (searched `lib`, `bin`, `hooks` for `\x1b`, `033[`, `import forge`, `from forge`: nothing).
- `fwx open` does not exist: `fwx open --help` answers `fwx: unknown command: open`, and `scripts/design/design.py:_show` calls `fwx open <page>`, so every verdict build falls to its fallback `Open it:\n  xdg-open <page>` line. The owner's instructions (global) and the discuss skill say the orchestrator opens pages in Orca's browser with the `orca-panels` skill (`orca tab create --url file:///... --worktree path:<root>` with no focus); nothing in fwx code does it.

## 6. Pages

- **Verdict page** (`design/verdict/`: `verdict.mjs` builder, `page.cjs`, `client.js`, `style.css`; entry `scripts/design/design.py verdict <dir> [--no-open]`, input `<dir>/decisions.json`): a static `index.html`, no server; the owner picks options, writes notes, presses `Copy answers` and pastes the JSON text (`{"v":2,...}`) into the chat. Item types: choice, table (keep/trim/drop marks, group, suggest), approve (with a `danger` script gate), rank, number, pin, read-only; figures are `html` iframes or images. Look: own CSS variables (`--bg --panel --ink --mute --line --accent --good --warn --bad --neu --info`, `light-dark()` with warm neutrals, accent green `#2f6b3f` / `#86d39d`, 4pt spacing, 8px radius, `system-ui`, optional compact density); no `--forge-*` variables (0 matches in `style.css` and `verdict.mjs`); one `text-transform:uppercase` (chat bubble author). Header with item dots, sticky; fixed-position banners. Met: whenever the discuss reaches a UI choice (demo step 7), the review of UI-walk fixes (`fwx review new` writes `review/decisions.json` for it; `ui-review.md`), and design/technical choices the orchestrator puts to him. `design/system/surfaces.md`: "exists, not restyled".
- **Demo figures**: `agents/demo.md` writes 2-5 self-contained HTML variants (`demo/<n>/a.html` ...) using the app's own tokens and content, plus `decisions.json`; they appear as `iframe` figures on the verdict page. No demo folder exists for this phase yet (none in `.apex/` of the main checkout; only test fixtures under `plugins/fwx/tests/fixtures/critique/`).
- **UI-walk screenshots and clips**: `fwx walk capture` (one capture per walked screen), `.webm` clips converted to animated WebP, joined to findings as before / after figures on the review page.
- **Orca-opened files**: reports, `.md` and `.excalidraw` open in Orca's editor, HTML/PNG/PDF in Orca's browser as background tabs (`skills/orca-panels/SKILL.md`, a global skill, not fwx's).
- **Other HTML**: `plugins/fwx/docs/workflow-tree.svg` and `.excalidraw` (documentation of the workflow, not a runtime surface); `forge.ui.gallery` (offline HTML of the terminal components, `forge/ui/gallery.py`). fwx generates no other HTML.

## 7. Consent windows

- `~/.local/bin/consent-run` (54 lines, bash, `gum confirm --default=false "Run exactly this?"`), opened by an agent in Omarchy's floating terminal: clears the screen, prints the title, `Why: ...`, `Script: <path> (sha256 <12>...)`, the script text with a `  | ` margin between two dashed rules, then the gum prompt (default No); after it `Finished with exit code N.` or `Declined. Nothing was run.`, then `Press Enter to close.`. Plain English, mixed case, no colour except gum's. Decisions go to `~/.local/state/consent-run.log` (`<time> approved|declined|finished-rc=N sha=<12> <path> | <title>`).
- `framework-discuss/execution/runs/night-1120/open_merge_window.sh N TITLE WHY DESC`: writes `p-merge-N.sh` (merge PR N with the owner's admin bypass only if the head has not moved and `All checks` passed), waits for CI, then launches that same `consent-run` window with the title and reason; the window text is the script's header comments (`# Merge forge's pull request N ... # What it does ... # If it goes wrong ...`). That is the only fwx-side consent flow found; `closing.md` step 1 says a deploy "is run only through the consent window". The last logged use is a merge of PR 242 on 2026-11-25 (`approved`, `finished-rc=0`).
- Met: a floating terminal on his current workspace, by design visible, when an agent needs sudo, a deploy or a merge.

## 8. forge's terminal UI library (`forge/ui/`) and who uses it

- What it is (`forge/ui/README.md`): `tokens.json` (colour roles for dark and light, three glyph sets nerd / unicode / ascii), pure components (`meter`, `step`, `rail`, `check_row`, `group`, `band`, `stack`, `keys`, `table`, `header`, `status_line`, `agent_block`), four screens (`home`, `project_list`, `selector`, `agent_events`), renderers to ANSI and HTML (`render_html.tokens_css` writes `--forge-*` custom properties "for the Orca panels, the verdict page and the web page"), the anvil mark, a gallery. Gated by `tests/test_ui.py`.
- Who calls it outside its own folder and tests: nobody. `grep` for `forge.ui` / `forge/ui` finds only `forge/ui/*`, `tests/test_ui.py`, `tests/test_publish.py` and `CLAUDE.md`; `design/system/README.md` says "no existing screen uses them yet" and "migrating `forge config`, `forge list` and the home screen onto them: not started".
- fwx outputs against it: Orca panel and chip (no `--forge-*`, no tokens.json), verdict page (own tokens), `fwx` CLI (no colour, no component), chat text (own conventions in `style.md` and the skills), agent transcript (`agent_block` exists, spec `design/system/components/agent-events.md`, nothing calls it), consent window (shell + gum).
- `design/system/surfaces.md` plans an "Orca chat bar" (beside the model picker, with a profile chip) as a separate surface; what exists is an Orca status-bar item, whose plugin API has `text`, `icon`, `tooltip`, `tone`.

## Table

| surface | where | consistent with design/system? |
|---|---|---|
| Status bar chip | Orca status bar, `plugins/fwx/orca` | no: `▰▱` bar and `·` separators are close to the terminal language, but Orca draws the text, hammer icon and tone itself; `surfaces.md` plans a different thing (chat bar with profile chip) and marks it "not designed" |
| Session panel | Orca right sidebar, `panel.html` | no: upper-case section headings (DESIGN rule 4 and the owner's "aggressive" rejection), Orca theme variables rather than `--forge-*`, `✕` mark listed as outside the font; marked "not designed" |
| Workflow section / worker cards / run terminal | Orca panel and Orca agents list, `execute/orca.py` | unknown: no design spec exists for them; `agent-events.md` (dot per kind, colour for state) is specified for the transcript block and is not used here |
| Status mail cards | orchestrator chat in Orca, `run.py` | unknown: text shape (`[part] ...`) is not in design/system; subjects and bodies were just rewritten (`cee7329`) |
| `fwx wave run` stdout lines | run terminal / background output | partly: plain lowercase lines without colour or glyphs, but no rail, no `forge.ui` component |
| Stage banner `### fwx ▸ EXECUTING` | chat (session skill) | no: capitals (DESIGN rule 4) and a `▸` outside the glyph tables (`‣` was refused as not in the font) |
| Check / rounds / playback / numbered questions | chat (discuss and session skills) | unknown: markdown conventions for prose, out of the terminal language's scope; `Recommended:` lines match DESIGN's "recommendation beats a list" |
| `style.md` symbols and `→ Reply` line | `plugins/fwx/playbooks/style.md` | no: `◆ ○ ✓ ✗ ⚠` as running/waiting kinds clash with `agent-events.md` (dot shape = kind, state = colour) and the family colours clash with "no colour per agent type"; also unreferenced |
| Agent colours in the transcript | `agents/*.md` `color:` | no: one colour per family (8 colours) is the "rainbow" DESIGN principle 1 rejects; `style.md` and `agents/state.md` disagree on `state` |
| `report-<n>.md` / `state.md` | `.apex/` files pasted in chat | unknown: markdown templates, no spec in design/system |
| `fwx` CLI human output, `--help` | terminal | no: no use of `forge.ui`, no rail, no colour; `fwx session` is bare `key: value` |
| `fwx statusline` | ccstatusline widget under Claude Code's input | partly: matches "one adaptive line" in role but shows only the subproject; the planned forge bar (profile, counts, phase) is not built |
| Verdict page | browser tab in Orca, `design/verdict/` | no: own green-accent palette and `light-dark()` neutrals, not the pink tokens; "exists, not restyled" |
| Demo figures | iframes in the verdict page, `agents/demo.md` | unknown: by design they use the target app's tokens, not forge's |
| Consent window | floating terminal, `consent-run` | unknown: no spec; plain mixed-case text and gum default style |
| `forge/ui` library | `forge/ui/` | yes (it is the system); used by no screen yet |

## Unproven

- Could not look at the live Session panel with data: the workspace in view has no fwx project, so `orca plugin shot --panel session` drew the empty state. A test copy with a stub snapshot could not be drawn by Orca: `orca plugin shot <dir>` needs the folder loaded as a dev plugin, and loading asks for an approval the owner had not given, so I loaded it, did not approve, and unloaded it (`orca plugin list` shows only the six earlier plugins). The `-approx` image uses stand-in colours, not Orca's real values for `--orca-*`.
- Side effect: after that load and unload, `local.fwx-session` showed `restarting` for a few seconds, then `running`; its log has a new `worker exited unexpectedly (code null); restart 2` line at 00:42:30.
- Could not look at the status-bar chip: `orca plugin shot --status-bar` drew the bar without it (workspace in view has no fwx project); `chipText` and `tooltip` samples are from the real `session.ts` run on made-up data, not from a live run.
- Could not look at the consent window as drawn: opening it launches a floating window on the owner's screen, so I read `consent-run` and `open_merge_window.sh` and the log, not a capture.
- Not looked at live: Orca worker cards, the agents list, a status-mail card and the run terminal during a real `fwx wave run` (no run is live now: `fwx wave list` shows none alive; I did not open Orca's agents UI). Their text is from the code.
- Not run: `fwx walk capture`, `fwx review new`, `design.py verdict` (they need a walk run or write files); the verdict page was read from its CSS and README, not drawn. Claude Code's own rendering of agent colours and of a workflow's `log()` lines was not seen.
- `framework-discuss/` (the plan, `tree.excalidraw`, earlier design rounds in `execution/runs/design-phase/wide/round*.html`) was not read, only `design/system/`.
- Whether the owner's Orca version shows the chip tone `accent` as a colour was not seen (no live chip).
- The agents' `color:` values were read from front matter; `style.md`'s table lists 22 roles but only 13 agent files exist, the rest were not checked against `lib/fwx/config.py` `ROLES`.
