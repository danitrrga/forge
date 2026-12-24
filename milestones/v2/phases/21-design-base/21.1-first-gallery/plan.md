---
{
  "size": {"tag": "normal", "parts": 1, "agents": 1},
  "criteria": [
    {"id": "C1", "text": "`npm start` opens the gallery with the primitives and the light composites, each in every state it needs, light and dark, at full width, 350 and 220 px, and it reloads by itself.", "measure": "Open it, walk each piece in both themes and the three widths, edit a piece and the tokens file and see both appear; `npm --prefix design-base run build` exits 0."},
    {"id": "C2", "text": "Every value of a piece comes from `src/tokens.css`, and one accent token moves every accent shade.", "measure": "`npm --prefix design-base run check` exits 0 and says how many files it read; with a planted literal it exits 1 naming it. Accent set to a green: no blue is left in either theme."},
    {"id": "C3", "text": "Board card, column and list read as marshal's board and list at a glance, and lists move with J, K and the arrows.", "measure": "Screenshots read beside marshal's `docs/images/board-*.png` and `list-*.png`; a keyboard-only walk; `npm --prefix design-base run test` exits 0."},
    {"id": "C4", "text": "The rules of the suite are written before the second task starts, and every piece of this part meets the seven conditions.", "measure": "`design-base/README.md` holds the seven conditions, the pattern and how to add a piece, in about one screen; each task's report goes through the seven for each piece it made."},
    {"id": "C5", "text": "The sources are recorded and the engine's checks stay green with the new folder.", "measure": "NOTICE has the three entries; `python3 bin/forge lint --all`, `python3 tests/test_gitattributes.py`, `python3 tests/test_publish.py` and `python3 tests/test_tags_catalogue.py` exit 0."}
  ],
  "tasks": [
    {
      "id": "T1",
      "part": 1,
      "type": "feature",
      "wave": 1,
      "files": [
        "design-base/README.md",
        "design-base/package.json",
        "design-base/package-lock.json",
        "design-base/tsconfig.json",
        "design-base/vite.config.ts",
        "design-base/index.html",
        "design-base/.gitignore",
        "design-base/scripts/check-suite.mjs",
        "design-base/src/",
        "NOTICE"
      ],
      "depends_on": [],
      "tests": [
        {"run": "npm --prefix design-base install --no-audit --no-fund && npm --prefix design-base run check", "measures": "types, then the suite check: literals, imports, demos and source headers, with the number of files read", "red": "`text-[11px]` and `duration-200` planted in `src/ui/badge.tsx`: exit 1, printing the file and line of each with `text size: text-[11px]` and `motion: duration-200`"},
        {"run": "npm --prefix design-base install --no-audit --no-fund && npm --prefix design-base run build", "measures": "the gallery builds with every demo it finds", "red": "a demo that imports a component that does not exist: the build exits 1 and names the import it could not resolve"}
      ],
      "size": "big",
      "ui": false
    },
    {
      "id": "T2",
      "part": 1,
      "type": "feature",
      "wave": 2,
      "files": [
        "design-base/src/pieces/",
        "design-base/src/lib/use-list-keys.ts",
        "design-base/src/lib/list-keys-reducer.test.ts",
        "design-base/src/lib/shortcuts.ts"
      ],
      "depends_on": ["T1"],
      "tests": [
        {"run": "npm --prefix design-base install --no-audit --no-fund && npm --prefix design-base run test -- list-keys-reducer", "measures": "how the active row moves: first press, both ends, a list that changes under it", "red": "a reducer that wraps round at the end: `steps one item and stops at both ends` fails, expected 'a' to be 'c'"},
        {"run": "npm --prefix design-base install --no-audit --no-fund && npm --prefix design-base run check", "measures": "the new pieces hold no literal, have a demo and a header, and import only what the suite allows", "red": "`text-[13px]` left in the list row as marshal has it: exit 1 with its file, line and `text size: text-[13px]`"}
      ],
      "size": "normal",
      "ui": false,
      "review": "blocking"
    }
  ],
  "not_built": [
    {"what": "marshal's DOM tests of the list keys (`use-list-keys.test.tsx`)", "why": "They need a fake browser and a testing library. The reducer's tests cover the logic and the walk covers the rest; a broken key found in use would bring them."},
    {"what": "The `tw-animate-css` and `shadcn` packages", "why": "Searched: no kept coss or marshal file uses a class of either. `shadcn` is a whole command-line tool."}
  ],
  "later": []
}
---

## Goal
Put a first version in front of the owner soon: the tokens, the rules of the suite, the basic controls and marshal's board and list, in a page where he can start changing the look.

## Approach
T1 makes everything later pieces stand on. T2 makes the first composites on it and is the one the owner's review waits on, because part 2 builds on both.

**Where to read.** Marshal at 641b310a: `%LOCALAPPDATA%/Temp/marshal-v2-src/src/apps/web/src` (screenshots in `docs/images` at the root of that checkout). coss at 30e2d2bc, one file each: `%LOCALAPPDATA%/Temp/marshal-v2-notes/lead/coss`. Both read-only, and neither path is ever written in a committed file. If the folder is gone, take the same commit from GitHub. Which file each piece comes from: `../research/sources-and-licences.md`. The pattern and the pieces that stay: `## The pattern of the suite` and `## One piece per job` in `../plan.md`.

**Traps, both tasks.**
- `forge lint` refuses image and font files, email addresses, home paths and, on this machine, plain ISO dates. So no screenshot, favicon or SVG file is committed, fonts come from npm, and sample data says "3h ago".
- `useListKeys` listens on the window: with several lists on a page, one key press moves them all. A demo turns the keys on in one state only.
- Popups render in `body`, and tokens derived in `:root` keep the light values inside a nested `.dark`. The theme class goes on `<html>`, never on a frame.
- Tailwind's `sm:` follows the window, not a box. A narrow width is an iframe of the same page, or it does not show what a 350 px panel shows.
- Screenshots go to the task's scratch folder. Compare by eye at the same width; the sample data differs, so it is the look that must match, not the pixels.

### T1: tokens, suite rules, gallery and primitives
Start with `design-base/README.md`: one short page with the seven conditions of `../context.md`, the pattern, and how to add a piece (one `<name>.tsx`, one `<name>.demo.tsx`, a NOTICE entry when the source is new).

- **Tokens.** `src/tokens.css` starts from marshal's `globals.css`; drop the groups no piece uses (sidebar, scenery, syntax, toast). It holds raw values in `:root` and `.dark`, mapped through `@theme inline`. Declare each scale the pieces use, so nothing falls back on Tailwind's defaults unseen:
  - accent: one `--brand`. Everything else is a mix of it. For the blue, 88% with white holds white text in dark (4.55:1) and 60% serves as accent text; light keeps marshal's 90% with black.
  - text: Tailwind's `xs` to `xl` plus `3xs` (10 px), `2xs` (11 px) and `row` (13 px).
  - spacing: the one `--spacing` base. Border: one width, also used where coss subtracts `1px` from a radius or a padding.
  - radius: marshal's scale plus the small steps now written by hand (`.25rem`, 3 px, 2 px).
  - shadow: `raised`, `floating`, `overlay`, and `edge` for coss's inner hairline, which changes side in dark.
  - motion: `fast` (150 ms), `base` (200), `slow` (300), `loop` (1.4 s) and `arrival` (2.4 s), the two eases, and the two springs marshal uses. Round his other values to the nearest step.
  - Read the sources of part 2 for literals too: its two tasks run side by side and may not edit this file.
- **`src/lib/`.** `utils.ts` builds `cn` with `createCn` from `cn/config` and the names above: plain `cn` keeps both of `duration-fast duration-slow` and both of two named shadows. `motion.ts` reads the variables when an animation starts, without a cache. `tones.ts` is the one map from tone to dot, text and tint classes.
- **Primitives**, `src/ui/`, from coss: button, badge, spinner, kbd, segmented-control, input, textarea, scroll-area, skeleton. Bring their variants and tones to the pattern. The segmented control works as a Base UI toggle group, so arrows move in it.
- **Gallery**, `src/gallery/`: finds `src/**/*.demo.tsx` with `import.meta.glob`. A demo exports a title, a group and named states. The address holds piece, theme and width, so a view can be reopened and captured. The gallery's own page uses the suite's tokens and pieces.
- **Check**, `scripts/check-suite.mjs`, run by `npm run check` after `tsc --noEmit`. It reads every `.ts` and `.tsx` under `src/` and refuses: a literal colour (hex, a colour function, a Tailwind palette class, `black`, `white`), text size, radius, shadow, spacing, border width, duration, ease or spring; an import outside React, Base UI, motion, lucide, `class-variance-authority`, `cn`, the fonts and the suite; a component in `src/ui/` or `src/pieces/` with no demo or no source header (a file whose name starts with `_` is internal to another and needs no demo). Allowed: an alpha on a token (`bg-primary/8`), zero, percentages, `ch`, `fr`, `currentColor`, `transparent`, `black` inside a mask, and a chart's own geometry. It first runs its rules on a few planted lines and fails if one gets through, and it fails when it read no file.
- **Packages**, the versions marshal pins: `@base-ui/react` 1.9.0, `class-variance-authority` 0.7.1, `cn` 0.5.2, `lucide-react` 1.79.0, `motion` 14.12.0, `react` and `react-dom` 19.3.1, `tailwindcss` 4.3.5. Then `@tailwindcss/vite` 4.3.5, `vite` 8.4.5, `@vitejs/plugin-react` 6.3.1, `vitest` 5.1.2, `typescript`, and Geist and Geist Mono from `@fontsource-variable` (the `geist` package is made for Next). `npm start` installs, then opens the gallery. `design-base/.gitignore` covers the build output.
- **NOTICE** gets coss, marshal-factory-v2 and devl.dev with commit, copyright line and what was taken, in the form of its other entries, including the composites that come later, so no later task edits it.

Done when each primitive meets conditions 1 to 7: it shows hover, focus, active, disabled, loading and error where it has them, in both themes and the three widths.

### T2: the light composites
In `src/pieces/`, each with its demo, from marshal's files cut down to plain props:
- `empty-pane`, with `tone` for an error and `action` for the way out.
- `board-card` and `board-column`: key, title, status as a Badge, checks count, pull request link, age, meta text; selected, just arrived, loading, empty.
- `list`: groups that fold, rows with key, icon, title, Badge, agent and age; active, selected, live, loading, empty.
- `stat` (Stat and StatsStrip) and `roll`, which part 2 uses in the plan rail and the charts. The strip has two layouts: marshal's hairline grid, and rows with the label left and the value right, as at the foot of the plan rail in `hero-*.png`.
- `kbd-hint`, on `src/lib/shortcuts.ts`: marshal's key names, labels and `pressedKey`, with groups for list, inbox, chart and palette only. Part 2 reads it and does not edit it.
- `src/lib/use-list-keys.ts` and its reducer test, word for word except the test's import line, which becomes vitest.

Links are plain `href` and `onOpen`: a plain click calls `onOpen`, a modified click stays the browser's. The demo of the board shows three columns together, and the list demo a full list, so the pieces are seen as marshal's screens show them.

Done when each piece meets conditions 1 to 7, and the board and the list, light and dark, have been read beside marshal's images with each difference left named in the report.
