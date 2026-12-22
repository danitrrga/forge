# Design state: what is decided, rejected and open about forge's and fwx's visual identity

Extraction only; nothing here proposes a design. Paths are relative to `~/dev/Projects/forge`. `design/` is not tracked by the engine git (`git log` on `design/system` returns nothing; it lives in the private data history), so line numbers below are of the working copy on 2026-11-26.

## The key question: what "not designed" means now that the owner works in Orca

What the sources say, side by side:

- `design/system/README.md:40` "Orca chat bar and Session panel, web page, verdict page restyle | not designed". `design/system/DESIGN.md:7` scopes the language to three terminal surfaces: the forge CLI, the forge bar inside Claude Code, and the output fwx prints into a transcript. Every designed component (`design/system/components/`) is text drawn in a terminal.
- `design/system/decisions.md:42` and `:87` ("The forge CLI and the forge plugin inside Claude Code are two separate products"; "fwx data inside the forge CLI" rejected, "it belongs to the fwx plugin"). "The forge plugin inside Claude Code" is the one-line bar under Claude Code's input (`surfaces.md:9`, `components/status-line.md`). The rule it protects: the CLI shows no fwx data (`surfaces.md:19`); the bar shows no model, context, branch or quota (`surfaces.md:20`).
- The surface that exists today in Orca is `plugins/fwx/orca/` (manifest `plugins/fwx/orca/orca-plugin.json`): a status bar chip at the bottom of the window (text `fwx`, icon `hammer`) and an HTML sidebar panel "Session" (`plugins/fwx/orca/panel.html`, 100 lines). The panel colours come from Orca's own variables (`--orca-background`, `--orca-primary`, `--orca-muted-foreground`, ... `panel.html:10-29`), not from forge's tokens.
- `surfaces.md:30` says `forge.ui.render_html.tokens_css()` writes the roles as CSS custom properties "for the Orca panels, the verdict page and the web page". The Orca panel does not read them (see Contradictions).
- The Orca chat bar (a bar beside the model picker with project, phase, progress, a profile chip, a drop-up, `surfaces.md:11`) is described in the design docs as a surface, but the plugin interface cannot place anything in or beside the chat: measured on Orca 1.4.258 and 1.4.261 (`framework-discuss/research/orca-plugin-api.md`, `framework-discuss/research/orca-chat-chip.md`, summarised in the DTC-60 and DTC-50 comments, `framework-discuss/execution/runs/translation/linear/before/DTC-60.md`). Two open Orca requests: `stablyai/orca#29155`, `#37615`. A comment was posted on #29155 on 2026-11-17 with the owner's yes. A contributor there proposes that Orca run the user's `statusLine.command` in native chat tabs; the DTC-60 comment says that if it lands "the bar inside the chat can come from the status line (fwx already has `fwx statusline`) with no plugin interface at all".
- The owner's expectation, DTC-50 comment 2026-11-17: the chip belongs "in the bar of the Orca chat, where he types, not in the status bar at the very bottom"; he also wants to "improve how the chip looks".

Reading of the sources, kept to what they state:

1. "Not designed" covers the GUI surfaces only (Orca chip, Orca Session panel, Orca chat bar, web page, verdict page). The terminal language (tokens, rail, lowercase, one pink accent, shapes before words) was designed for terminals and is not claimed anywhere to carry over to an HTML panel. The docs promise only that the GUI surfaces "share the tokens but are designed separately" (`DESIGN.md:8`).
2. The forge CLI / "forge plugin in Claude Code" split in `decisions.md` was written for the terminal, where the owner ran Claude Code. The docs do not say what the split means inside Orca. Facts bearing on it: the forge bar is a Claude Code statusLine and Orca chat tabs do not run it (that is what #29155 asks for); the Orca surface that does exist is fwx's, not forge's; the Orca chat bar row in `surfaces.md:11` carries both fwx data (phase, milestones, agents) and a forge item (the profile chip), which the split would otherwise keep in two products.
3. Nothing decided names an owner for the profile chip in Orca (forge or fwx).

### Where fwx's identity sits relative to forge's

- Palette: same. DTC-27 (owner, 2026-11-03, after seeing fwx's terminal mock-ups): "always following the colour palette and style of Forge ... we will find our own style, our own personality of style" and "more eye-catching, much prettier". Source: `framework-discuss/execution/runs/translation/linear/before/DTC-27.md` (Spanish original; paraphrase of his words is a translation). DTC-50 (2026-11-15): "the current forge palette stays ... polished, more modern, in some cases simpler"; his words "I want the colour palette to stay as it is, I really love it as it is now". D183 and D188 (`framework-discuss/decisions.tsv`): "the current palette stays in the meantime".
- Product: one product, two tools. D59 (`framework-discuss/decisions.tsv`): "forge and fwx are one product with two tools and two command lines", fwx inside `plugins/fwx`, Apache-2.0. `design/system/surfaces.md:22`: "fwx is a plugin of forge".
- Personality: wanted to be its own and "more vistoso" than the forge-terminal language, but built later ("when the system works stably", DTC-27, Backlog). No document says "sub-brand". No fwx name treatment, mark or logo is decided: the anvil is forge's (`logo.md`); the bar and the agent block both use the glyph `⬢` (`forge/ui/tokens.json:73,84`; `components/status-line.md`, `components/agent-events.md`), and the agent block labels it `fwx`.
- Method DTC-27 prescribes: the `/design-taste` sequence (contract, five families on one page, three down to one, live settings bar), "never in one go"; it goes with DTC-26 (consent window on Omarchy, same kind of work, Backlog: "not before all framework phases are finished").
- The first real design pass belongs to DTC-27 per `framework-discuss/owner-queue.md` item 1: "the implementation belongs to DTC-27 (fwx's own visual style, Backlog) and whatever phase the two of them open"; design work "starts only with him".

## Decided (source)

Terminal language (`design/system/decisions.md`, "Decided" table unless stated; the owner chose these in rounds 1-10 of `framework-discuss/execution/runs/design-phase/wide/`):
- Structure is one rail (`┌ │ └`, a diamond per step), no boxes. Frames and corner details only on the web page.
- Header: an icon, `forge CLI`, version, tagline; the mark is an anvil, plain ASCII, 18 x 5, blush default / pink / white tiers; exact colours kept in the art; tagline names no agent (`DESIGN.md:§2`, `logo.md`, `forge/ui/anvil.json`).
- Palette: the README images' ground, ink, greys and pink; one accent (pink); no colour per agent type; no gradients on text.
- Lowercase everywhere, no all-caps; names from config shown as written.
- Cursor row is a bright band, no arrow; toggles `◼`/`◻`; nested members one small triangle; flat meter for counts, ramp meter (ten slanted cells, dim to full pink) for fractions.
- Problems: an icon on the broken row and a one-line band at the bottom, bands stacked, blank line between. Yellow means refused and nothing else; frozen and out of date are white on a neutral band; icons are font glyphs, never emoji.
- The Claude Code bar: one adaptive line, forge facts only, narrows by dropping fields. The forge CLI and the forge bar are separate from fwx data.
- Home screen and `forge list` panel: recommended design accepted ("really good").
- Review-derived rules (`decisions.md`, second table): full meter only when complete; screens laid out at 60+ columns, status line down to 40; `ink` and `body` painted on a painted background; default theme `auto`; unknown agent drawn neutrally; control characters become spaces; the 16-colour mapping lives in the tokens.
- Contrast is a gate in `tests/test_ui.py` (4.5:1 text, 3:1 ramp). Tokens: dark ground `#0c080a`, accent `#f272b0`; light ground `#f6f2f4`, accent `#b0346f` (`forge/ui/tokens.json`).
- Design phase process (`design/system/process.md`; `CLAUDE.local.md` "Design"): no design work without the owner bringing inspiration first; a visual task runs the `/design-taste` sequence, never a one-shot; he curates `design/taste/`, an agent never adds an entry; "GUI over TUI for anything he looks at or lives in" (a dashboard, viewer or status surface is a page or an Orca panel, "never a full-screen terminal app"); at most one recommendation plus one alternative per question.
- Scheduling: D188 (supersedes D183): visual design is its own phase (plan numbering: "phase 10 Design", then "phase 11 Polish", one wave per surface). It covers forge's design profile, the Orca plugin look (DTC-60) and forge's style (DTC-50), with variants, never in one go. Every phase before it is built plain; the current palette stays meanwhile. DTC-58 (fwx's UI walk and prototyping system) is a different thing and parked until forge is "practically finished" (D171).
- fwx's existing terminal style (`plugins/fwx/playbooks/style.md`, edited 2026-11-24 in `d9722f1`): one of the eight Claude Code colours per role family (talk pink, research cyan, critique yellow, plan purple, execute green, review red, UI blue, improve orange), pink reserved for what waits on the owner, labels `<role>:<id>`, stage banner `### fwx ▸ <STAGE>` in capitals, status symbols `✓ ✗ ⚠ ◆ ○`, `Units: 3/5 complete`. The doc says "No check enforces these; they are a convention". The owner liked it on 2026-11-03 (DTC-27: "I loved what you did for FWX").
- DTC-50 (brainstorm, Done 2026-11-25): "the current forge palette stays"; "fwx's Orca plugin today is a simple version 1 without forge's style; it is redesigned on top when the style exists" (D153); components to come from coss ui, with the `magic` (21st.dev) MCP; the owner would hand over references for the web pages forge offers (DTC-42, forge web page, waits for the design profile). Starting point named in the issue: `framework-discuss/execution/runs/fwx-orca-plugin/design/forge-patterns.md` (12 patterns forge already uses). See "Unproven" for the closing comment.

## Rejected (and why)

From `design/system/decisions.md`, "Rejected":
- Block-letter wordmark spelling "forge": "horrible"; the name is plain text.
- Heavy-corner frames for terminal screens: corners are for the web page only.
- Squares as nested selection marks (Codex style): "dirty".
- Braille meter and thick full-block meter: too dotted / too thick.
- All-caps labels and the long header "skills kept of 50": aggressive, too long.
- A banner at the top for alerts: the owner wants them at the bottom, stacked.
- Clockwise reload arrow and quarter circle for out of date: disliked.
- Yellow for out of date; emoji as icons; `‣ ✕ ❄` (not in the terminal font).
- One colour per kind of agent: "too colourful for a minimal brand".
- fwx data inside the forge CLI; a richer bar with model/context/quota/branch (redundant, too dense).

From `design/system/logo.md`: braille and block art; stock footage; any hue but pink and white; a mostly-white logo; blanket push to white for the turning version; a shaded white layer (not kept); a base too faint in the bottom row (refused until strengthened); sizes 48 x 12, 32 x 10, 28 x 8, 20 x 6 each "too big and too tall".

From the decision log: D183/D188 rejected "redesigning the Orca panel as a separate line before having the style" and "units that wait on the design session". D175/DTC-50 comment: a chip in the chat bar via the plugin interface is not possible today (a fact, not a taste rejection).

## Open

`design/system/decisions.md` "Open" and "Recommended, not yet confirmed", plus other sources:
- Orca surfaces (chat bar with profile chip and drop-up; Session panel; chip look), web page, verdict page restyle: not designed. Owner wants the chip in the chat bar; feasibility depends on Orca (#29155, #37615).
- The light theme against real screens (tokens complete, `DESIGN.md:§3`).
- Startup animation for the header; a larger hero size for the web page; the horn at 5 rows (`logo.md`).
- How a band is dismissed; whether a row's icon clears when the cursor leaves it.
- A user-facing setting for people without a Nerd Font (`ascii`); `forge` with no arguments (home screen is a proposal); a `forge config` screen beyond the skills selector.
- Where an agent's task name comes from (the `SubagentStart` hook sees only type and id); whether Claude Code shows a message that hook prints.
- Recommended, owner did not answer: `@design` instead of `profile design` in the bar; agent events (one dot per line, shape names kind, colour only for state; the grouping of fourteen agents into build / plan / check / read); error colour `#ff7b5c`; derived yellow, green and greys; `unicode` as default glyph set with `nerd` opt-in; two contrast fixes to the first palette (hints `dim`, first ramp tint `#a14c78`).
- fwx's own look: everything under DTC-27 (what "own personality, within forge's palette" is; terminal announcements, panels, status bar and widget, review and weekly pages). The fwx identity document (`plugins/fwx/templates/durable/identity.md`) is a blank template, not a brand statement.
- Migrating existing screens onto `forge/ui`: `forge config`, `forge list`, home screen "not started" (`design/system/README.md:39`, `process.md` last section). Confirmed in code: nothing outside `forge/ui` imports it (grep of `forge/*.py` and `bin/forge`).
- Owner-queue item 1 (`framework-discuss/owner-queue.md`): "settle with the orchestrator what he decided in the visual style session so that it is really implemented". Which decisions that session produced is not written in any file I could read (see Unproven).
- Tools the owner named for the style session, not shown as done: coss ui skill, the `magic` MCP connection, the owner's references for the pages forge offers.

## Taste library summary (`design/taste/INDEX.md`, 27 entries, generated; nothing added or judged here)

- `high-end-visual-design` (13 entries): AIVERA, Anime.js, Ciaoenergy, Igloo Inc., Lama Lama, Mintlify, Mont Fort, Oryzo, Primeintellect, Shopify Winter2026, Supaste, UN real estate, Zero University. Marketing-page aesthetics around one hero material.
- `industrial-brutalist-ui` (4): ASCII-Magic, SSTR, THE LINE, Typesafe/.ai.
- `minimalist-ui` (6): Deep Tech SaaS, IZANAMI, Linear, Oqoqo, Retail Demand Forecasting SaaS, Tao Tajima portfolio.
- `unfiled` (4): Carbon, Geist, Primer, Radix; the notes say they are "regression test" entries for the capture tool, not the owner's picks.
- Owner's own "saved for" words (only on 8 entries; the rest carry none): Anime.js "the architect design is really clean, strong borders, nice scroll animation"; Oryzo "excellent scroll animation, engaging multiple animations, nice design layout. They care about details"; Zero University "really nice scroll animation, and color palette, nice branded video"; THE LINE "bold anime like, catchy and well structured"; Typesafe/.ai "combines the visual style of TUI interfaces with references to Cassette Futurism ... makes very good use of space ... a feeling of visual density and constant activity ... The pink as the main colour ... integrated consistently across the whole experience and is clearly adopted as the brand colour".
- All 27 entries are web pages or shots; none is a terminal, an Orca panel or a status bar. The families' own summaries are in `design/taste/families/*.md`.
- The owner's saves are marked `unfiled` only for the four reference systems; the other 23 carry a family. The index says they were screenshotted from the live page.

## Contradictions and stale items

1. **Orca panel does not use forge tokens.** `surfaces.md:30` says the Orca panels read `tokens_css()` values; `plugins/fwx/orca/panel.html` uses only `--orca-*` variables. Cross-check `forge/ui/render_html.py` for who calls `tokens_css()` was not done.
2. **fwx style vs forge language, three clashes.** (a) `plugins/fwx/playbooks/style.md` colours by role family, eight colours; `decisions.md` rejects "one colour per kind of agent" and `agent-events.md` says colour is never used for the kind. (b) `style.md` reserves pink for the talk family (waits on owner); in forge pink is the single brand accent, used for step markers, selection and meters. (c) `style.md` banner `### fwx ▸ EXECUTING` is in capitals; `DESIGN.md` principle 4 and the decisions log forbid all-caps. The owner liked style.md first (2026-11-03, DTC-27) and rejected capitals and per-kind colour later (rounds 9-10, before 2026-11-20). Nothing says which wins for fwx's transcript output.
3. **Role counts.** `design/system/components/agent-events.md` and `decisions.md` group "fwx's fourteen agents"; `style.md` (after `d9722f1`, 2026-11-24) says all 22 roles of `ROLES`. The kind-by-shape grouping is also a different family split (build / plan / check / read) from style.md's eight families.
4. **"Plugin" means two things.** `decisions.md:42` calls the Claude Code bar "the forge plugin"; `surfaces.md:22` says "fwx is a plugin of forge" and D59 says "one product with two tools". The separation rule "never put the data of one in another" depends on which reading is meant.
5. **Chat bar listed as a surface but not buildable today.** `surfaces.md:11` specifies the Orca chat bar (data sources included); the plugin interface has no chat contribution point (research and DTC-60). The doc does not mention this limit.
6. **"Phase 10" is two different things.** `framework-discuss/owner-queue.md` item 1 and `HANDOFF-NEW-SESSION.md:94` say "phase-10 visual-style decisions", following D188's plan numbering (10 Design, 11 Polish). In `.apex/milestones/v1/phases/` folder 10 is `10-nested-repos` (shipped as PR 254), and `11-fwx-identity` is this phase. D188's numbering and the folder numbering do not match; `.apex/milestones/v1/MILESTONE.md` lists "11 polish" in its Scope too.
7. **Design status table lags.** `design/system/README.md` (Status) still says "not designed" for the Orca surfaces and the web page and "no existing screen uses them yet"; the code confirms the second. `README.md` says "the inspiration board: `inspo.excalidraw` at the repository root": that file is not in the forge root (found only at `~/dev/Projects/personal-web/inspo.excalidraw` and `.apex/milestones/v1/phases/08-steering/research/inspo.excalidraw`).
8. **Banner tagline stale.** `surfaces.md` (README images row): "the banner still carries the old two-agent tagline"; the decided tagline names no agent.
9. **D183 is superseded by D188 but still cited.** `framework-discuss/plan/4.4-profiles-daily-use.md:63` and `PROGRESS.md` cite DTC-27 as "for the future, no date"; the owner-queue now makes DTC-27 the home for implementation.
10. **`design/system/DESIGN.md` §11** says the largest open items include "the logo in the engine"; `logo.md` says it is done (`forge/ui/anvil.json`).
11. **Taste library fit.** The design process says to use `/design-taste` "find mode" for new components; the library holds only web-page references, so a terminal or Orca-panel component finds nothing close except Typesafe/.ai and ASCII-Magic.

## Files read

`design/system/README.md`, `DESIGN.md`, `surfaces.md`, `decisions.md`, `process.md`, `logo.md`, `tokens.md` (first 60 lines), `components/README.md`, `components/agent-events.md` (first 40 lines), `components/status-line.md` (first 25 lines); `forge/ui/tokens.json` (theme roles via Python, no file dump); `design/taste/INDEX.md` (headings and "saved for" lines), `README.md` (first 60 lines), the first 14 lines of each `families/*.md`, `entries/ascii-magic.md` (head); `framework-discuss/owner-queue.md` (80 lines), `framework-discuss/decisions.tsv` (rows D183, D188, D59, D26, D128, D179, D196 by grep, D171, D153-D156/D175/D180/D182 not present as rows); `plugins/fwx/playbooks/style.md`, `plugins/fwx/templates/durable/identity.md` (30 lines), `plugins/fwx/README.md` (30 lines), `plugins/fwx/orca/orca-plugin.json` (25 lines), `plugins/fwx/orca/panel.html` (grep of colour lines); `framework-discuss/execution/runs/translation/linear/before/DTC-26.md`, `DTC-27.md`, `DTC-50.md`, `DTC-55.md`, `DTC-58.md`, `DTC-60.md`; `framework-discuss/execution/PROGRESS.md` and `plan/HANDOFF-NEW-SESSION.md` (grep lines); `.apex/milestones/v1/MILESTONE.md` (head); `docs/archive/visuals-proposal/claude-design-prompt.md` (30 lines); `framework-discuss/research/visual-review.md` (20 lines). `git log` for `design/system`, `forge/ui/tokens.json`, `plugins/fwx/orca`, `plugins/fwx/playbooks/style.md`, `design/taste`.

## Unproven

- Could not look at Linear through the `linear-forge` tools: they are not among the tools I have. DTC-27, DTC-26, DTC-50 and DTC-55 are read from the local snapshots `framework-discuss/execution/runs/translation/linear/before/*.md`, taken 2026-11-17 18:32. **NOT checked: DTC-50's closing comment of 2026-11-25** (what the owner decided in the visual style session), any change to DTC-27 after the 17th, and the current state of DTC-55. `framework-discuss/execution/runs/translation/linear/after/` holds the same snapshot translated, also dated 11-17.
- I found no written record of what the owner decided in "the visual style session" that owner-queue item 1 refers to ("brainstorm is done by him, DTC-50 closed 2026-11-25"). `design/system/` has no decision dated after 2026-11-21 (its log has no dates; the last commit touching `forge/ui` is 2026-11-20). `design/system/` is not tracked by the engine git, so the history of its edits was not read.
- The `framework-discuss/research/visual-surfaces/measurements.md`, `fwx-displays-inventory.md`, `orca-chat-chip.md`, `orca-plugin-api.md` and `execution/runs/fwx-orca-plugin/design/forge-patterns.md` were not opened; their content above comes from the Linear snapshots and `PROGRESS.md`.
- Whether Orca has changed since 1.4.261 (the chat bar limit) and whether `stablyai/orca#29155` moved: not checked on the web.
- Whether `forge/ui/render_html.py` is used by the Orca panel or any page: not checked (point 1 of Contradictions rests on `panel.html` alone).
- Whether the owner's `inspo.excalidraw` (personal-web copy) holds forge references: not opened.
- Decisions rows D153, D154, D156, D175, D180, D182 are cited in `PROGRESS.md` and merged into D183 "in private history"; the rows themselves are not in the current `framework-discuss/decisions.tsv`, so their exact wording was not read.
- `design/taste/INDEX.md` entry counts (27 in 3 families + unfiled) come from its header and headings; entry images and full entry files were not read.
- The phase's own `context.md` and `decisions.tsv` are empty templates; nothing in them was settled yet.
