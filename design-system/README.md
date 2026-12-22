# Design system

After a clone, run `python tools/fonts.py` once: the repository keeps no binary files, so the two fonts are downloaded and checked. Then open `index.html`: every part, working. No server.

**The rule:** the page is square, the app inside it is soft. Buttons, cards, fields and frames have square corners. A panel that shows the product has corners of 10px, and what is inside it 6px.

## Change the name
`PRODUCT` and `FLOW` at the top of `build.py`, then `python build.py`. Every page, command and drawing follows. There is no logo yet: the name is set in Geist wherever one would go (`.word`).

## Files
| File | What it holds |
|---|---|
| `system.css` | The values (`:root`, and `.light`) and every part |
| `parts.js` | Copy, tabs, questions, switches; starts the backgrounds |
| `field.js` | The background made of characters, dots or diamonds |
| `build.py` | Writes `index.html` |
| `fonts/` | Geist and Geist Mono (SIL Open Font License), put there by `tools/fonts.py` |
| `tools/check.mjs` | Contrast, names, widths, motion and controls at 1440, 820 and 390. Exit 1 on a problem, 77 when Playwright is missing |
| `tools/shoot.mjs` | A picture of every part, in `shots/` |
| `tools/board.py` | Draws the pictures on an Excalidraw board and keeps every mark made on it by hand |
| `tools/measure.mjs` | Reads the sizes, colours and parts of a public page: `node tools/measure.mjs NAME URL` |

After a change: `python build.py`, then `node tools/check.mjs`.

## The values
- **Colour:** near-black, white, two greys. No accent colour: what is happening now is the brightest thing in view. Green, yellow and red are states: done, needs you, failed. A state always has a sign as well as its colour.
- **Type:** Geist at regular weight with tight spacing: 68, 40, 24, 18, 16, 13. Geist Mono for commands, ids and labels inside drawings. Capitals only inside drawings.
- **Pointing at something** is felt more than seen: one small step of grey, never a colour.
- **Lines, not shadows.** 1px, white at 9%, or 20% when it must be seen. One shadow exists: a panel lying over another.
- **Space:** 4, 8, 12, 16, 24, 32, 48, 64, 96.
- **Drawings:** thin lines with right angles, small squares where they meet, and one square that moves.

## The background
```html
<div data-field-area>
  <canvas data-field="text" data-quiet=".words" aria-hidden="true"></canvas>
  <div class="words">…</div>
</div>
```
`data-field` is `text`, `dot` or `diamond`. `data-quiet` names what must stay readable: nothing is drawn behind it. The marks near the pointer lift very slightly. It stops when it is off screen, and stands still for a reader who asked for less motion. `text` draws folds: a slow surface lit from one side, so there is always something beside the words. `dot` and `diamond` draw soft clouds with empty space between them. To draw another picture, pass a function that gives the brightness of a place: `field(canvas, {tone: (x, y, t) => 0 to 1})`.

## Where each part comes from
Measured on the live pages, then redrawn to one standard. No code or image of theirs is here.

| Part | Learned from |
|---|---|
| Square buttons, app window, dotted background | Paradev |
| Card grid, two-tone titles, workflow window | Linear |
| Module card | Oqoqo |
| Drawings, steps | Prime Intellect |
| Job card, states | Marshal Factory |
| Characters as a background | Resend |

## Not here yet
A logo, a menu for small screens (the links are hidden under 900px), dialogs, notices, and the screens of the workflow itself.
