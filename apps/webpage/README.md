# The website of Plasma

The page and the docs of https://plasma.danitrrga.com. It needs Node 22.18 or later, pnpm and, for the checks, an installed Chrome; nothing of it is part of the engine, and no engine test needs it. Run the commands in this folder.

Astro and TypeScript. The page is plain HTML when it arrives; the only scripts are the ones that move something.

```sh
pnpm install
pnpm dev       # http://localhost:4321, reloads when a file is saved
pnpm build     # checks the types, then writes dist/: the page and the docs under /docs
pnpm docs-check   # tries the built docs in Chrome; node tools/docs-check.mjs dist --shots DIR takes pictures
node tools/library-check.mjs   # every part of the library: contrast, names, widths, touch, keyboard; --shots DIR, --break all
node tools/compare.mjs shots/base shots 1440 820 390   # two sets of pictures from tools/shot.mjs, pixel by pixel
sh tools/publish.sh   # builds, checks and puts the site online (Vercel, project plasma); only from master; --dry stops before that
```

- `src/pages/index.astro` is the page: one line for each section.
- `src/components/` are the parts, of this page and of the docs. Their props are typed.
- `src/scripts/` is what moves: the background, the conversation, the small plasma in blue rows, the core.
- `src/design-system/system.css` has the values and the look of every shared part. `src/styles/page.css` is what this page adds to it.
- http://localhost:4321/library shows every part with its states, wide and as on a phone. Only `pnpm dev` has it; it is in `src/library/`.
- Add `?still` to the address to see everything in its finished state.
- The first picture is the whole first screen: `src/components/FirstState.astro` and the classes from second 0 (`src/story.ts`) set it, and the scripts only go on from there.
- The first picture is finished, plasma included, and nothing is added to it: `src/components/Early.astro` lets the graphics card prepare the formula (`src/scripts/shader.ts`) from the first bytes, `src/scripts/main.ts` draws everything in view while the page is unseen and then shows it. Before it there is only the dark page colour; `src/components/LetIn.astro` brings the stylesheet (`src/styles/all.css`). A stylesheet imported in a component goes to the head and makes the start white again.

Tools for the start, against the built page (`node tools/serve.mjs`, port 4340):

- `node tools/start-check.mjs` fails when the start is white, comes in parts, jumps or gets heavy.
- `node tools/first.mjs 1440-slow 3 new=http://localhost:4340/` films the start and fails when anything but the plasma's movement and the demo changes after the first picture (also `1440-normal`, `390-slow`, `390-normal`).
- `node tools/load.mjs URL NAME` films the loading and measures it; `node tools/turns.mjs` does it for two builds in turns.
- `node tools/same.mjs` compares the finished page and the running demo with the live one, pixel by pixel.

## The docs

The text is plain Markdown in `src/content/docs/plasma/`. `src/site.ts` says what the site is and has its menu. The build says which pages of the menu are not written and which links lead to no page; with `DOCS_COMPLETE=1` it fails instead.

- `src/docs/` is what works, for every look: the pages (`pages.ts`), the addresses (`routes/`, `integration.ts`), the search and the rest of the behaviour (`behaviour.ts`, `search.ts`).
- `src/docs/look/` is how a page is arranged: `Page.astro` gets its data (its `Props`), `docs.css` says where the parts stand. Another look replaces these. The parts come from `src/components/`, their look from `system.css`.
- A page is a menu, one column of text, "On this page" where there is room, and the footer: the band of plasma (`band.ts`, where the site has `band`) and the links (`look/Foot.astro`). `/docs/` shows the first page. Nothing opens over the page but the search and, on a small screen, the menu.
- `src/docs/look/text.ts` turns the blocks of the Markdown into the parts. Its rules stand at the top of the file: which block is a command, output, a line for the agent's chat, a file, a warning.

The logos of the three agents on the page are not in the repository: `astro.config.ts` copies them from the package `@lobehub/icons-static-svg` into `public/agents/`.

The behaviour finds its elements by these names, so a look has to have them:

| Name | What it is |
|---|---|
| `#docs-main` | the main part, where the skip link leads |
| `[data-text]` | the text of the page |
| `[data-on-page]` | each list of links to the headings; the one in view gets `aria-current` |
| `#docs-menu` | may be missing: the menu, a `popover` that a `popovertarget` button opens on a small screen |
| `[data-search]` | each button that opens the search; `/` and Ctrl K do too |
| `#docs-search` | may be missing: the search, a `dialog` with an `input`, `[role=status]`, `[data-results]`, `[data-close]` and a `template` of one result with an `a`, `[data-title]`, `[data-page]` and `[data-words]` |
| `[data-copy]` | a box with a `code` and the `button` that copies it; it has `data-copied` for a moment afterwards |
| `[data-link]` | the link in a heading; a click copies its address |
| `[data-systems]` | a box with a `[role=tab]` and a `[data-system]` for each system |
| `.band` | may be missing: the canvas for the band of plasma |
| `#docs-said` | the hidden status line that says "Copied" |
| `[data-wide]` | what scrolls sideways inside itself, next to every `pre` of a `.code`; it gets `data-more` with the sides where it goes on |

The place where a heading stops under the bar is `scroll-padding-top` of the page.

### Borrowed by another site

The docs here are made to be used by a second site in a repository of its own, which takes this folder as a package at one commit. It brings `src/site.ts` (the `Site` of `src/docs/sites.ts`), `src/content.config.ts` (`docsCollection` of `src/docs/collection.ts`), its Markdown, its `public/` files and, if it has pictures of its own, `src/pictures.ts`. So the shared code reads nothing about Plasma: what differs between sites is a field of `Site` or a file of the site.

It also brings its own `package.json`, with `playwright-core` if it runs `tools/docs-check.mjs`, and its own `astro.config.ts`. A site without `front` still needs a `src/pages/index.astro`: the logo in the top bar leads to `/`.
