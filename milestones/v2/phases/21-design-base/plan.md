---
{
  "size": {"tag": "normal", "parts": 2, "agents": 1},
  "criteria": [
    {"id": "C1", "text": "One command opens a gallery that shows every piece built so far in each state it needs, light and dark, at full width and at 350 and 220 px, on neutral sample data, and an edit to a file shows without a manual reload.", "measure": "`npm start` in `design-base/` opens it; walk each piece through both themes and the three widths; change one class in a piece and one value in `src/tokens.css` and see both appear. `npm --prefix design-base run build` exits 0."},
    {"id": "C2", "text": "The owner changes the look in one file: a new value for a token reaches every piece, and one accent token moves every accent shade in light and dark.", "measure": "`npm --prefix design-base run check` exits 0 with the number of files it read, and exits 1 naming file and line when a literal is planted in a piece. Set the accent token to a green, the base radius to 0, the durations `fast`, `base`, `slow` and `loop` to 2 s and the move spring softer: fills, ring and accent text turn green in both themes, no corner stays round except the full circles and pills, and CSS and JS animations slow down."},
    {"id": "C3", "text": "The pieces look like one suite made from marshal's screens and behave as his do: keyboard, focus ring, reduced motion, narrow widths.", "measure": "Screenshots of the gallery, light and dark, read beside marshal's `docs/images/{board,list,inbox,spend,health,hero}` and beside each other; a walk with the keyboard only and one with reduced motion emulated; the owner's review of the gallery at the end of each part."},
    {"id": "C4", "text": "Every piece meets the seven conditions of `design-base/README.md`, no two pieces do the same job, and a later piece is added with one component file and one demo file.", "measure": "The check refuses a component without a demo, without a source header, or with an import outside the suite's list; a reviewer reads each piece against conditions 3, 4 and 5, which no script can judge."},
    {"id": "C5", "text": "The folder can live in a public repository beside the engine: every source and licence is recorded, nothing personal is in it, and the engine's own checks stay green.", "measure": "NOTICE has an entry for coss, marshal-factory-v2 and devl.dev; `python3 bin/forge lint --all`, `python3 tests/test_gitattributes.py`, `python3 tests/test_publish.py` and `python3 tests/test_tags_catalogue.py` exit 0; `git diff --stat origin/master` shows only `design-base/`, `NOTICE` and `.apex/`."}
  ],
  "tasks": [
    {"id": "T1", "part": 1, "subphase": "21.1-first-gallery", "type": "feature", "wave": 1, "files": ["design-base/", "NOTICE"], "depends_on": [], "tests": [{"run": "npm --prefix design-base install --no-audit --no-fund && npm --prefix design-base run check && npm --prefix design-base run test && npm --prefix design-base run build", "measures": "types, the suite check, the list-key logic and a build of the gallery", "red": "a piece with a planted `text-[11px]`: the check exits 1 and prints the file, the line and `text size: text-[11px]`"}], "size": "big", "ui": false, "review": "blocking"},
    {"id": "T2", "part": 2, "subphase": "21.2-remaining-pieces", "type": "feature", "wave": 2, "files": ["design-base/src/"], "depends_on": ["T1"], "tests": [{"run": "npm --prefix design-base install --no-audit --no-fund && npm --prefix design-base run check && npm --prefix design-base run test && npm --prefix design-base run build", "measures": "types, the suite check and a build of the gallery with every piece", "red": "a demo file removed: the check exits 1 and names the component that has no demo"}], "size": "big", "ui": false}
  ],
  "not_built": [
    {"what": "The command palette and the charts (line, split bar, sparkline, history bars)", "why": "No page asks for them yet: the first forge and fwx pages need the plan rail, then the activity list, then the inbox card. The first page that needs one brings it; what to copy and how is under `## Later`."},
    {"what": "Tabs, StatusMark, StageBadge, marshal's team activity feed, his other two rolling numbers, and coss `empty`", "why": "Each does a job another piece of the suite does (see `## One piece per job`). One comes back if a page needs something the kept piece cannot do."},
    {"what": "dialog, card, tooltip, popover, menu, select, checkbox, switch, sheet, alert, toast, table, field and the shortcut sheet", "why": "No piece of this phase uses them. The first page that does brings its coss file, a demo and nothing else."},
    {"what": "Automated screenshot comparison and tests of looks", "why": "The look is about to change on purpose, and the owner judges it in the gallery. A regression he finds late would change this."},
    {"what": "Package publishing and any wiring to fwx's sidebar", "why": "Where the base lives and whether the sidebar adopts it are the owner's to decide. The semantic tokens keep both open."},
    {"what": "A contrast check of the accent the owner picks", "why": "The shades derive with marshal's margins for the blue. A very light accent could fall under 4.5:1; worth a check only if he picks one."}
  ],
  "later": [
    {"what": "A CI job in `.github/workflows/checks.yml` that runs the design base's check, tests and build, and an npm entry in dependabot", "why": "Both files are gate files whose change only the owner merges, which would hold back the first gallery. Until then the checks run in the tasks and the review."},
    {"what": "A row for `design-base/` in the Layout of `AGENTS.md`", "why": "It waits for the owner to say where the base finally lives; its own README is enough until then."},
    {"what": "Picks from 21st.dev", "why": "They come through the coordinator. Each is one component file and one demo file, plus its NOTICE entry when the source is new."}
  ]
}
---

## Goal
Give the owner one suite of components to build forge's and fwx's look on. Today every surface has a look of its own and marshal's components cannot be used as they are: they are tied to his app and carry their own sizes, colours and timings. At the end he opens one page, sees every piece in every state, and changes the look of all of them from one file.

## Approach
Part 1 (T1) carries out the decisions "the base comes before the other adoptions" and "the look starts from marshal's components": the tokens, the rules of the suite, the gallery, the primitives and the light composites. He sees that before the rest exists. Part 2 (T2) adds the plan rail, the activity list and the inbox card to the same pattern, one after the other. The decision "every adopted component is reworked into one suite" is fixed in the first task of part 1, so every later piece starts from it.

**Tokens, two shapes.** (a) One CSS file holds the raw values and Tailwind reads them; JS animations read the same variables. (b) One TypeScript object generates the CSS. (a) is chosen: it is marshal's shape, Vite reloads it in place, and a consumer maps its variables onto it without a build. `src/tokens.css` is the only owner of a value; `src/lib/motion.ts` and `src/lib/tones.ts` only name what is in it.

**Not marked as UI tasks.** `ui` is false although the work is visual: a task marked `ui` tells its executor to stop unless `## Approved UI` names an HTML page or a waiver, and here the reference is marshal's screenshots, by the owner's word. The tasks carry the comparison themselves, and part 1 blocks on the owner's review.

**Gaps filled, for the post-mortem to check.**
- The context lists a status pill for version 0. It is the Badge, in its outline look with a dot, and not a component of its own.
- Nearby sizes and timings are merged into steps (below), so a few texts and animations differ slightly from marshal's. That is what one suite asks for.
- A piece that is rewritten rather than edited says `referent:` in its header, not `copied-from:` (`AGENTS.md`, rule 8).
- Blue stays: it is marshal's placeholder, whatever `.impeccable.md` says of forge's own visuals.
- Security: the pages have no server, no input that leaves the browser and no secret.

## The pattern of the suite
The first task writes it in `design-base/README.md`, under the seven conditions; every later piece follows it.
- **Emphasis and meaning are two props.** `variant`: `default`, `secondary`, `outline`, and `ghost` or `link` for a Button. `tone`: `neutral`, `primary`, `info`, `success`, `warning`, `destructive`, the token names. Marshal's `error`, `muted` and `secondary` tones and coss's `destructive-outline` go.
- **Sizes** are `sm`, `default`, `lg` (plus coss's `icon` sizes on Button).
- **Same word, same thing:** `label`, `title`, `icon` (a lucide component), `action` (a node), `loading`, `disabled`, `selected`, `href`, `onOpen`, `className`. Never `busy`, `pending` or `dot` as a class name.
- **Content is ready to print.** Ages, durations and money arrive as text; a piece formats nothing and knows no stage or job type.
- **Collections** (list, column, chart, activity) take `loading` (skeleton rows) and `placeholder` (an EmptyPane, for empty or error).

## One piece per job
| Job | Stays | Goes |
|---|---|---|
| a small label with a state | Badge, with `tone`, `dot` and `loading` | StatusMark, StageBadge, the inbox's age and reason tints as markup of their own |
| choose one of a few views | SegmentedControl, with the arrow keys of Base UI's toggle group | Tabs, which the charts used only to switch the metric |
| what happened, in order | the run's activity list | the team feed: an entry with no duration and no details is a plain line of the same list |
| a figure with its label | Stat and StatsStrip | the plan rail's and the split card's own lists |
| a number that changes | Roll | the counters inside the run view and the build bars |
| nothing here, or it failed | EmptyPane, with `tone` | coss `empty` |
| open and close | Collapsible, one chevron and one motion | the three hand-written folds of the list, the activity details and the plan rail |
| work in progress | Spinner inside a piece, one pulsing dot in the activity list | the other two pulses |

## Size
Normal, two parts, as the pre-mortem set. Part 1 has two tasks and part 2 has one; the palette and the charts wait for a page that needs them.
