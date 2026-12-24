---
{
  "size": {"tag": "normal", "parts": 1, "agents": 1},
  "criteria": [
    {"id": "C1", "text": "The gallery also shows the plan rail with stats, the activity list and the inbox card, each in every state it needs, light and dark, at full width, 350 and 220 px.", "measure": "Walk each piece in both themes and the three widths; `npm --prefix design-base run build` exits 0."},
    {"id": "C2", "text": "The new pieces are of the same suite: same props and tones, no literal, no second way to do a job the suite already does.", "measure": "`npm --prefix design-base run check` exits 0; `git diff` of the part shows no change to `src/tokens.css`, `src/lib/tones.ts` or an existing component; a reviewer reads each piece against the seven conditions of `design-base/README.md`."},
    {"id": "C3", "text": "They look like marshal's run and inbox screens and work from the keyboard: an activity row unfolds, the inbox card answers to its keys.", "measure": "Screenshots read beside marshal's `docs/images/{hero,inbox}-*.png`; a keyboard-only walk of each and one with reduced motion emulated; `npm --prefix design-base run test` exits 0."}
  ],
  "tasks": [
    {"id": "T1", "part": 2, "type": "feature", "wave": 1, "files": ["design-base/src/pieces/plan-rail.tsx", "design-base/src/pieces/plan-rail.demo.tsx", "design-base/src/pieces/activity-list.tsx", "design-base/src/pieces/activity-list.demo.tsx", "design-base/src/pieces/inbox-card.tsx", "design-base/src/pieces/inbox-card.demo.tsx"], "depends_on": [], "tests": [{"run": "npm --prefix design-base install --no-audit --no-fund && npm --prefix design-base run check && npm --prefix design-base run build", "measures": "types, no literal, a demo and a header for each piece, only the suite's imports, and a gallery that builds with them", "red": "`text-white` left in the plan rail's step mark as marshal has it: exit 1 with its file, line and `colour: text-white`"}], "size": "big", "ui": false}
  ],
  "not_built": [
    {"what": "The command palette and the charts (line, split bar, sparkline, history bars)", "why": "No page asks for them yet: the first forge and fwx pages need the plan rail, then the activity list, then the inbox card. The first page that needs one brings it; what to copy and how is under `## Later`."},
    {"what": "The run header, the trace strip, tool receipts drawn per tool, screenshots and turn spend of marshal's run view", "why": "They read his event model. An entry takes any node as its details, so a page can put them there."},
    {"what": "The inbox queue around the card: the chips, the moves between items, the inbox-zero scene", "why": "The context asks for the one-decision card. The queue belongs to the page that has a queue."},
    {"what": "The sortable spend table", "why": "Only its sparkline is asked for; a table comes with the first page that needs one."}
  ],
  "later": []
}
---

## Goal
Add the pieces that show a run and a decision, made to the pattern the first gallery fixed, in the order the first pages need them.

## Approach
One task, three pieces in this order: plan rail, activity list, inbox card. Commit each one as soon as it is done, with its demo, so a page can use it without waiting for the next. The gallery finds the demos by itself. Start from what the owner said of part 1.

Sources, traps, the pattern and the pieces that stay are in `../21.1-first-gallery/plan.md` and `../plan.md`. These sources are bigger than what is wanted: they are full of marshal's job model, live updates and server actions. Write the props first, as plain data, then bring over the markup, the classes and the motion. A piece rewritten that way has a `referent:` header; the seven conditions are in `design-base/README.md`.

A missing token, or a change an existing piece needs, is not made here: the tokens file belongs to the identity work once part 1 is done. Ask, naming the value and where it is used.

### T1: plan rail, activity list, inbox card
- `plan-rail`, from `run-replay.tsx` (Plan, StepNode): steps with title, detail text and state (pending, running, waiting, done, done earlier, skipped, stopped, failed), the progress line, the folded form at narrow widths, and a StatsStrip in its row layout, with Roll, as its foot.
- `activity-list`, from `activity.tsx` (Line, Expandable, Box, Waterfall, Tool) and `working-out-loud.tsx`: an entry has a time text, an icon, a tone, a title and, when given, a second line, a bar, a duration text and details that unfold. The current-work line with the pulse sits on top of a live list. It is also the suite's feed, so its demo shows a plain "who did what" list too. Loading and empty as in `list`.
- `inbox-card`, from `inbox-request.tsx` (Frame, ActionButton) and the tints of `inbox-meta`: icon, reason, title, age, body, meta line, and a footer with Later and the actions. An action has a label, a key, a variant and `loading`. States: a question with choices and an answer box, a review, a failure, sending, an error under the actions. Y, N and J work only for the card whose keys are on, and never while someone types.

Done when each of the three meets conditions 1 to 7, and the rail with the list and the card have been read beside marshal's `hero` and `inbox` images in both themes, with each difference left named in the report.

## Later
The command palette and the charts, when a page asks for them:
- `command` and its internal `_autocomplete`, from coss. `command-palette`, from `palette.tsx` and `items.ts`: groups of items with label, icon or dot, side text and keywords, given as props with `onRun`; it opens with the shortcut of `src/lib/shortcuts.ts`, returns the focus where it was, and says so when nothing matches. `rank.ts` and its test are word for word except the import line.
- `src/pieces/charts/`: `line-chart` (from `spend-chart.tsx`, with the SegmentedControl for the metric and its pointer, touch and arrow reading), `split-bar` (from `spend-split-card.tsx`), `sparkline` (from `spend-table.tsx`) and `history-bars` (from `build-bars.tsx`). They take points with a label, a value and its text; colours come from the chart and tone tokens. Four charts, four jobs: a trend, a share, a trend inside a row, a history of outcomes. What the pointer reading needs from `scrub.ts` goes in an internal file of that folder. Each has loading, no data, one point and a missing value.

Each is done when it meets conditions 1 to 7, and the charts when they have been read beside marshal's `spend` and `health` images in both themes, with each difference left named in the report. No image of his shows the palette open: it is judged against his classes in `palette.tsx` and beside the other pieces.
