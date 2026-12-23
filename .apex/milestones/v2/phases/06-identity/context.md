# Context: 06-identity

**Status: discuss paused, not frozen.** The owner stopped it after four panel rounds and two logo rounds because it was not
converging, to focus first on the agentic workflow working and tested for a multi-person hackathon. It resumes in a fresh
discuss (no date set). Nothing here is signed off; no plan exists.

## Intent
Settle fwx's visual and design identity in Orca and how the owner interacts with Orca and the framework, deliberately:
"i feel like lately development has been done in a direction i didnt control that much ... i want it way much more
deliberate", "has to be a really intuitive experience". Every surface gets an exact prototype he approves before any plan,
so execution has "a clear end goal" (D3).

## What success means
The owner approves a prototype of each surface in scope (D4), starting with the Orca side panel, then the logo, decision
pages, chat conventions, wave-run messages and consent windows; those approved figures become the plan's success criteria.

## Decisions
- **D1** (2026-11-26, agent-assumption): The phase is UI by nature: it settles what the owner sees in Orca and how he uses fwx. Rationale: every surface in scope (Orca panel, status bar, chat output, pages) is something a person sees or uses.
- **D2** (2026-11-26, agent-assumption): No design is made before the owner brings his inspiration; agents only inventory what exists. Rationale: CLAUDE.local.md, Design: no design work starts without him.
- **D3** (2026-11-26, chosen): Full process; every surface gets an exact prototype approved by the owner before planning, and the approved prototypes are the success criteria of execution. Owner: "i really want to set everything up first i want to have exact prototypes of everything so in execution theres a clear end goal". Rejected: design-only session with building in a later phase.
- **D4** (2026-11-26, chosen): Scope: every surface the owner meets running fwx in Orca (session panel, status-bar chip, chat conventions, wave-run status mail, verdict/review pages, consent windows); the forge CLI migration onto forge/ui stays out. Rationale: where his sense of control is won or lost; the CLI migration is forge work already designed. Rejected: b: include CLI migration; c: panel and status bar only.
- **D5** (2026-11-26, chosen, superseded by D20): fwx and forge share one style: minimal and clean, forge's palette and language (design/system/) adapted to each surface; no separate fwx personality layer. Owner: "fwx style and forges is the same, i want to keep it minimal and clean"; "the style is simple, really similar to forges". Rejected: fwx identity of its own; DTC-27's 'more eye-catching' framing.
- **D6** (2026-11-26, chosen): Interaction model first (what he sees, where, when he is asked), then the look built on it. Rationale: visual choices depend on what each surface must say. Rejected: look first; both together per surface.
- **D7** (2026-11-26, chosen, superseded by D19): Inspiration is forge's existing design system; the work experiments with adapting it to each Orca surface rather than collecting new references. Owner: "they are pretty much what i have for forge, lets experiment with the different surfaces". Rejected: new taste-library entries first.
- **D8** (2026-11-26, chosen): Execution runs supervised: a one-screen report and the owner's go before each part. Rationale: the owner wants the work more deliberate. Rejected: only discuss and plan sign-off.
- **D9** (2026-11-26, agent-assumption): Prototypes are HTML built from forge/ui/tokens.json with real fwx content; the pick for an Orca panel or chip is then loaded live in Orca from a dev copy so what he approves is what ships. Rationale: 'exact' prototypes: a static mockup with stand-in colours or data would not be the end goal.
- **D10** (2026-11-26, chosen): The Orca right-sidebar panel is the one home of fwx in Orca; a chat-bar item comes only when Orca ships plugin composer items (stablyai/orca PR 48817). Owner: "sidepanel is goated", "we will wait for orca to let us add it ... to really make it central". Rejected: chat as home; status-bar chip as summary.
- **D11** (2026-11-26, chosen): Remove the fwx chip from Orca's bottom status bar. Owner: "its not really readable and anticlimatic". Rejected: restyle the chip.
- **D12** (2026-11-26, chosen): No waiting-for-you list: requests to the owner stay where they arise (chat, pages, consent windows); the panel does not manage requests. Owner: "thats just organic behaviour"; the panel must have a clear focus, not become AI slop. Rejected: a: one waiting list in the panel.
- **D13** (2026-11-26, chosen): The panel shows: the project's status, the current milestone in focus with each phase's status, the current phase's stage and which part runs, and each executing part as its own live component with progress bars; past milestones reachable through light, organic navigation with no search bar. Rationale: owner's Q3 answer; progress components after his board picks.
- **D14** (2026-11-26, chosen): Prototypes start with the side panel from the owner's 'Traces / Span' board pick in forge's palette; then decision pages, chat conventions, wave-run messages and consent windows. Rationale: the panel carries the interaction model and has his clearest reference. Rejected: one wide page across all surfaces.
- **D15** (2026-11-26, chosen): The panel's one job: show where this project stands in its milestone and what is moving now; within it the panel is deep and data-dense at a glance, and lets the owner navigate the phase structure (milestone, phases, parts). Owner: "make it really deep and cool looking ... display a lot of data at a glance"; today's panel is "really simple and poor". Rejected: a minimal summary panel.
- **D16** (2026-11-26, chosen, superseded by D24): The plan is not shown in the side panel; a decisions view may be; links to plan or decision files are left for the owner to ask for later. Owner: "doesnt make sense to see the plan in a side panel is way too narrow"; "decisions would be nice"; "ill ask later if i want the links".
- **D17** (2026-11-26, chosen): Project status includes master's CI and open pull requests, shown not as a status line but as dynamic visual components that adapt to the situation and surface what matters, after the owner's board picks. Owner: "i dont want a status line, i want literally dynamic components that adapt to the situation". Rejected: a: position only; a one-line status.
- **D18** (2026-11-26, approved): Every prototype round uses the full design stack: design-taste's sequence (wide, narrow, one built, interaction layer, tweaks bar) with slop.md, craft.md and redesign.md; impeccable; ui-typography; dataviz for every data mark; design/interior components; forge's design/system and forge/ui tokens; choices put on design.py verdict pages. Owner: "make sure we are using the full stack of design skills and tools we have".
- **D19** (2026-11-26, chosen, supersedes D7): The visual reference is the owner's board images (Traces/Span, Roadmap/Projects health, Contracts, CRM panel), followed closely; forge's design system contributes its palette only. Owner on round 1 of prototypes: "they are all horrible, i really need them to look to the inspo excalidraw file". Rejected: forge's terminal design language adapted to the panel (demo/1, all four variants).
- **D20** (2026-11-26, chosen, supersedes D5, superseded by D23): fwx's Orca surfaces are a GUI, not a terminal: shadcn-style components (cards, badges, segmented controls, tabs, key-value tables) with curated improvements and creative data display like the board images; forge's palette; none of the terminal idioms (block or slanted-cell meters, rails, all-mono text). Owner: "they are not in a terminal anymore, no need to use those blocks of progress bar"; "I need a shadcn style with some improvements and creativity in how to display the data, just like the images"; "a really curated look". Rejected: forge's terminal language on the panel.
- **D21** (2026-11-26, chosen, superseded by D27, source: `{"demo/2-gemini":{"pick":"b"},"demo/2":{"pick":"c"}}`): Round 2 pick: Gemini's b (Roadmap and Projects-health led) is the base for round 3; Claude's c contributes only its idea of one detail card per phase, which must become an overview of all phases at once. Rationale: owner's verdicts on demo/2-gemini and demo/2: b "liked this one a bit more"; c liked but "not a fan of having to switch between the phases"; Claude's round "really bad".
- **D22** (2026-11-26, chosen, superseded by D30): Branding: the panel carries forge's chosen anvil (forge/ui/anvil.json, the 18x5 side view) as a small logo, converted to SVG. Owner: "im missing much more branding of forge, i want an anvil ascii as the logo (small, the one we already chosed, can be traduced to an svg)".
- **D23** (2026-11-26, chosen, supersedes D20): fwx's Orca surfaces are a GUI with shadcn-style components and creative data display, in a very minimal palette: black, white and greys, forge's pink accent used sparingly, and status colour kept minimal as in Linear and shadcn; none of the terminal idioms. Owner: "a much more minimal aesthetic, like not many colours, only black white grey and forges accent colour, not too much, just a little ... some colour to display like status ... really minimal like linear, and shadcn".
- **D24** (2026-11-26, chosen, supersedes D16): No decisions view and no plan in the side panel. Owner: "i dont like at all having the decisions there, i think it doesnt fit the concept".
- **D25** (2026-11-26, chosen): The panel opens on an overview of the whole milestone at once (every phase's status visible without switching); interacting with a phase reveals its parts and waves. Owner: "I would like a general view at the top to see everything"; "being able to see the waves inside when i interact". Rejected: a detail card stepped phase by phase.
- **D26** (2026-11-26, chosen): A running part shows tasks, completion, and the agents spawned counted by type (executor, reviewer, UI walk, ...); no durations or timings; agents are aggregated, not one repetitive row each; the view is dynamic and distinctive. Owner: "i dont need to know how much time its taking ... I only care about tasks, completion, the amount of agents spawned and their type"; "agents were a bit too repetitive"; "I want dynamism". Rejected: worker spans with durations; a histogram of durations.
- **D27** (2026-11-26, chosen, supersedes D21): No round-2 variant is a base: Gemini's b was the best of round 2 but not what the owner wants; round 3 starts from his notes (D22-D26) and the board images, not from any earlier variant. Owner: "i didnt pick gemini b because i really liked it, it was the best option, but not something i would like".
- **D28** (2026-11-26, chosen, superseded by D34, source: `{"demo/3":{"pick":"c"}}`): Round 3 pick: Gemini's c (phase tiles with completion rings, agent stacks by type) as the direction to push further; the top of the panel becomes a two-row kanban of phases with quick data and completion rings or arcs; Linear as inspiration; no unnecessary text; original use of the board's graphic styles. Owner: "experiment more and really try to be original adopting the styles of the inspo ... Maybe in the first two rows having a kanban with quick data nicely layed out ... with completiong rings (or arcs to play a bit more). Inspiration from linear, avoid innecesary text we want it minimal cool and curated".
- **D29** (2026-11-26, chosen): Each round waits for both lanes: round 4 starts only after Claude's round 3 is shown, so the owner gives crossed feedback on both before the next round. Owner: "we have to wait to give crossed feedback on what works and on what we would like to profundize". Rejected: starting round 4 from Gemini's round 3 alone.
- **D30** (2026-11-26, chosen, supersedes D22): forge's current anvil logo (forge/ui/anvil.json, the 18x5 side view) is rejected; the panel's branding waits for a new logo. Owner: "i dont like forges logo i think its pretty bad. the anvil looks streched horrizontally and its really boring". Rejected: the 18x5 ASCII anvil chosen in the 2026-11-20 design session.
- **D31** (2026-11-26, chosen): forge's new logo stays ASCII but is a new composition, at higher resolution and animated. Owner chose b: "higher resolution and animated pls". Rejected: a: a drawn SVG anvil; c: a different mark.
- **D32** (2026-11-26, chosen): The logo is designed now, inside this phase, from the past design phase's material (design/system/logo.md, design/system/anvil/, the design-phase ASCII logo research). Owner: "we can do it now with the info of past design phase". Rejected: a separate phase later.
- **D33** (2026-11-26, chosen): Logo rounds are validated by two harsh critics, Gemini 4 Neon and Sonnet, judging against the aesthetic the owner set; the owner sees only the result of the iteration. Owner: "to validate dont come to me, ask gemini and sonnet what do they think for the aesthetic we want, make them be really critic".
- **D34** (2026-11-26, chosen, supersedes D28, source: `{"demo/3":{"pick":"c"},"demo/3-claude":{"pick":"c"}}`): The top of the panel is a bento grid (not a kanban): rectangular and square boxes laid out and layered with care, each expressing one datum graphically (e.g. a phase's percentage as a progress arc inside a square box). Owner: "im sorry i was saying kanban when i was trying to say bento all of this time"; "rectangular and squared boxes layered nicely ... display different data nicely in a really graphical way". Rejected: a kanban of phase columns.
- **D35** (2026-11-26, chosen): Hierarchy by importance: completed phases take far less space than the current and the not-yet-done ones; all past phases stay visible, compactly. Owner: "compelted phases span lesssssss space than current and undone, thtas how it should be done"; "Hierarchy to more important elements".
- **D36** (2026-11-26, chosen): Each lane gathers outside inspiration for bento and data display (beyond the owner's board) and shows what it took; the panel must feel dynamic, not static. Owner: "really make sure they grab inspo from out there"; round 3 was "really static and not good to visualize".
- **D37** (2026-11-26, chosen): Clarity over flash: every datum stays clear and carries a short text label; graphics add meaning to text, never replace it; no flashy execution. Owner on Claude's round 4: "way too flashy with the execution everything has to stay clear and add some text"; "truly horrible". Rejected: data shown as unlabelled rings, glyphs and fills (demo/4-claude).
- **D38** (2026-11-26, chosen): The new logo reuses the existing anvil model and its renders (design-phase anvil/render, design/system/anvil); the work iterates only on style and presentation (view, framing, ASCII resolution, glyphs, colour, animation, small mark), never on geometry. Owner: "We had a model for the anvil already no need to recreate the geometry ... we could just experiment and iterate more with styles and presentations". Rejected: a rebuilt procedural anvil model (logo rounds 1-2).
- **From phase 09 (2026-12-09, approved):** how fwx's agents look in Orca moves here from phase 09's D1 (2026-11-26: fwx agents look like Claude subagents, with no entry in Orca's sidebar). It stands against ADR 0007 (every wave worker visible in Orca), so this phase settles the two. Owner, 2026-12-09, in phase 09's discuss: "Q23 D1a". Rejected: building it in phase 09.

## Surfaces
ui

## Approved UI
None yet. Nothing was approved; see "Where the discuss stopped".

## Research
- `research/surfaces.md` (+ `surfaces-*.png`): every surface the owner meets today, and which follow forge's design system.
- `research/design-state.md`: what forge's design system decided, rejected and left open; the taste library's contents.
- `research/journey.md`: the owner's path through a phase today: 11 places to look, 5 to act in, where control was lost.
- `research/orca-surfaces.md`: what Orca 1.4.273 lets a plugin draw (no chat-bar item yet; stablyai/orca PR 48817 would add one).
- `research/panel-data.md`, `research/panel-sample.json`: what data fwx can feed the panel, its gaps, and a real snapshot.

## Where the discuss stopped

Decisions in force are the entries in `## Decisions` above that no later entry supersedes (D5, D7, D16, D20, D21, D22, D28 are
superseded). The direction they add up to: the right-sidebar panel is fwx's one home in Orca; a bento grid at the top,
the current phase largest and completed phases compact; tasks, completion and agents by type, no timings; shadcn and
Linear restraint in black, white, greys and a little forge pink; clarity first, every datum with a short text label; no
decisions, plan, requests or status-bar chip. Logo: ASCII, animated, higher resolution, built from the existing anvil
model's renders, iterating only on style and presentation (D30-D33, D38).

Panel rounds, all rejected (his verdicts are rows D19-D37 and the `pick`/`note` quoted in the round briefs):

| round | folders | what it taught |
|---|---|---|
| 1 | `demo/1/`, `demo/1-gemini/` | forge's terminal language on a GUI panel is wrong ("horrible") |
| 2 | `demo/2/`, `demo/2-gemini/` | following the board images helps; Gemini's b was "the best option, but not something i would like" |
| 3 | `demo/3-first-judged/` (screenshots), `demo/3/`, `demo/3-claude/` | Gemini's first c (tiles with rings) was closest; too static; hierarchy and use of space wrong |
| 4 | `demo/4/` (Gemini, not yet judged), `demo/4-claude/` | Claude's bento was "way too flashy ... *truly horrible*": rings everywhere, unlabelled glyphs, pink everywhere, empty boxes |

Briefs: `demo/round2-brief.md` (with a pixel-level description of the board images), `demo/round3-brief.md`, `demo/round4-brief.md` (the owner's verbatim notes are inside). The owner's board
(`../08-steering/research/inspo.excalidraw`, extracted as `demo/1/ref-*.png`) stays the craft reference.

Logo: rounds `demo/logo/1/` and `demo/logo/2/` (with `critique-gemini.md`, `critique-sonnet.md` each) rebuilt the anvil
geometry, which was wrong (D38); round 3 (`demo/logo/3/`) stopped unfinished. Brief and critic spec:
`demo/logo-brief.md`, `demo/logo-critic-spec.md`.

## For the next discuss
- **Requirement (owner, 2026-12-08):** a good way to display the heal sessions' history (heals 01-05 stay as history, DTC-185); how it is integrated is for this phase to settle. Material: the heal strip of `.apex/research/work-tree.excalidraw` and of the progress board.
- **Requirement (owner, 2026-11-26):** the status messages `fwx wave run` sends to the orchestrator's chat must look right in
  Orca. Today a wave line shows as a raw row with a "?" icon, the run id as its title (`fwx run 01.1-agent-context-56a196a-1`) and
  the bracketed part name (`research/wave-status-message-2026-11-26.png`).
- **Requirement (owner, 2026-11-26):** a running part must not show in the orchestrator's chat as a Claude Code background shell
  task. Today `fwx wave run` appears there as the Bash row "Run part 2 of phase 01 with fwx wave", with a spinner and "working",
  for the whole run (`research/wave-run-background-task-2026-11-26.png`). His words: "this is not how it should work". What
  replaces it is for this discuss to settle.
- Open first: Gemini's panel round 4 (`demo/4/index.html`) was never shown to the owner.
- Ask the owner what he pictures before any new round; consider settling the panel's content and layout as a wireframe
  (no styling) before any visual round, since every round mixed the two and none converged.
- Run the logo from the existing renders only (`framework-discuss/execution/runs/design-phase/anvil/render/`,
  `design/system/anvil/`), changing only style and presentation.
- `.impeccable.md` (forge root) now has a design context for fwx's Orca surfaces; every builder reads it.
- Process lessons from this discuss: a brief that asks for "creative" and "dynamic" without "clarity first" produced
  decoration; a Gemini worker that is sent a second message while working reopens on it and may rebuild a folder already
  judged (give each round its own folder and send one message per task); each page names its lane in its title; both
  lanes finish before the owner judges (D29).
- Not designed yet: decision pages, chat conventions, wave-run messages, consent windows. Data gaps for the build:
  `research/panel-data.md` (the panel's worker has no bound session, `listing_json` drops worker `started`/`model`, no
  failed-check names).
