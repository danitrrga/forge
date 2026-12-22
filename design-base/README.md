# Design base

One suite of React components to build pages on. `npm start` in this folder installs it and opens the gallery: every piece in
every state, light and dark, at full width, 350 and 220 px. It reloads by itself.

**To change the look, edit `src/tokens.css`.** `--brand` moves every accent shade, `--radius` every corner, `--space` every
padding, `--duration-*` every animation.

## When a component is in the suite

1. Every value (colour, type, spacing, radius, border, shadow, motion) comes from `src/tokens.css`.
2. It is built on Base UI and the coss primitives, with lucide icons. No second library does a job the suite already does.
3. Its name, props, variants and sizes follow the pattern below.
4. It has every state it needs: hover, focus, active, disabled, loading, empty, error; keyboard, reduced motion, phone width,
   light and dark.
5. It is in the gallery beside its neighbours and looks made by the same hand.
6. Its content comes in as props.
7. Its source and licence are recorded.

Two components never do the same job. One that loses what makes it good once it is fitted in is dropped.

## The pattern

- **Emphasis and meaning are two props.** `variant`: `default`, `secondary`, `outline`, and `ghost` or `link` for a Button.
  `tone`: `neutral`, `primary`, `info`, `success`, `warning`, `destructive`. With no tone, `default` is primary and the rest neutral.
- **Sizes** are `sm`, `default`, `lg`, plus the `icon` sizes of a Button.
- **Same word, same thing:** `label`, `title`, `icon` (a lucide component), `action` (a node), `loading`, `disabled`, `selected`,
  `href`, `onOpen`, `className`.
- **Content is ready to print.** Ages, durations and money arrive as text. A piece formats nothing and knows no page's own types.
- **Collections** take `loading` (skeleton rows) and `placeholder` (what shows when it is empty or failed).
- **What each motion token drives:** `fast` hover, focus, press and a thing leaving; `base` opening, closing and a thing arriving;
  `slow` a bar filling and the wait before a scrollbar hides; `loop` the spinner, the pulse and the skeleton; `arrival` the fading
  highlight of a thing that just moved. The spring `move` carries a thing to its new place, `settle` fills a bar over `slow`.
- **Every part a look can reach has a `data-slot`:** `<piece>` on the root (`<piece>-control` on the box around a field) and
  `<piece>-<part>` on a part. The same kind of part has the same last word everywhere, whatever its prop is called: a time is
  `age`, a figure is `value`, a second line is `meta` or `body`, a box is `header`, `content` or `footer`. A Badge, Button, Kbd or
  Skeleton inside a piece keeps its own slot.
- **`tone`, `size` and `variant` are attributes too:** the root carries `data-tone`, `data-size` and `data-variant` with the resolved
  value, defaults included. An icon in a tone carries `data-tone` as well, and so does any part whose tone is its own.
- **A strength written on a token, as the 40 of `bg-info/40`, is not a variable:** a look changes the token,
  not how strong a piece uses it.
- **Tones and motion have one owner each:** `src/lib/tones.ts` for a tone's classes, `src/lib/motion.ts` for animations in JS.

## Add a piece

1. `src/ui/<name>.tsx` for a primitive, `src/pieces/<name>.tsx` for a composite. The first line says where it came from:
   `copied-from: <repo> <path> @<commit>, with: <the changes>`, or `referent:` when it was rewritten.
2. `src/<ui or pieces>/<name>.demo.tsx`, which exports a title, a group and named states. The gallery finds it.
3. An entry in the repository's `NOTICE` when the source is new.
4. `npm run check`: types, then literals, imports, demos, headers and root slots. A new step of a scale goes in `src/tokens.css`, and its
   name in `src/lib/utils.ts`, or `cn` does not see that it conflicts with the others.

A file whose name starts with `_` is internal to another piece and needs no demo.
