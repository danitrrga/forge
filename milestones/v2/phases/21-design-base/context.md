# Context: 21-design-base

## Intent
The owner wants one base of components to build forge's and fwx's look on. He asked that the agents "are prioritizing creating this design system base (in which I will basically build on and improve the whole look of Forge)", and that the brand identity be "heavily inspired also by the Marshall factory components that we took from him so I would like to build from that". So the base starts neutral, with marshal-factory-v2's look, and he changes the look by changing tokens.

## What success means
- One command starts a gallery page in the browser. It shows every piece built so far in the states that matter, light and dark, on realistic neutral sample data, also at 350 and 220 px wide, and it reloads by itself when a file changes.
- Colour, type, spacing, radius, border and motion live in one tokens file. Changing a token there changes every piece: a search finds no literal colour, radius, text size or duration left in a piece. The accent is one token, and every accent shade derives from it.
- The pieces look and behave as marshal's do: keyboard, focus ring, reduced motion, narrow widths.
- The pieces need no router, no server and no data layer. Dependencies: React, Tailwind 4, Base UI, motion, lucide, the small styling packages the copied files use (`class-variance-authority`, `cn`, `tw-animate-css` if a kept piece needs it) and the Geist fonts. Every colour sits behind a semantic token, so a consumer such as the sidebar can map its own variables onto it.
- One short page in the base, `design-base/README.md`, says when a component is in the suite, and every piece meets it:
  1. every value (colour, type, spacing, radius, border, shadow, motion) comes from the shared tokens;
  2. it is built on Base UI and the coss primitives, with lucide icons, and brings no second library for a job the suite already does;
  3. its name, props, variants and sizes follow the pattern of the others;
  4. it has every state it needs: hover, focus, active, disabled, loading, empty, error; keyboard use, reduced motion, phone width, light and dark;
  5. it is in the gallery beside its neighbours and looks made by the same hand;
  6. its content comes in as props;
  7. its source and licence are recorded.
  Two components never do the same job, and one that loses what makes it good once fitted in is dropped.
- Every copied file says where it came from, and NOTICE lists each source with its licence.
- A first version is in front of the owner early, before it is complete.

## Decisions
- The base comes before the other adoptions from marshal-factory-v2. Owner: "make sure that the agents that are working on the Marshall Factory thingy are prioritizing creating this design system base (in which I will basically build on and improve the whole look of Forge)".
- The look starts from marshal's components. Owner: "heavily inspired also by the Marshall factory components that we took from him so I would like to build from that".
- Every adopted component is reworked into one suite before a page uses it, and pages use only the suite. Owner: "important that they tweak them to fit them with the rest of compoennts, we have to standarize them to make them part of a suite of polished components that can be reused".

## Assumptions
- One folder, `design-base/`, at the root of the engine's repository, on one branch and one worktree named `design-base`; the engine is not changed. Where it finally lives is the owner's to decide later.
- Vite serves the gallery (live reload); the pieces are plain TSX source, not a published package.
- The identity (palette, type, logo, voice) is not chosen here. Neutral greys, one blue accent and Geist are marshal's, kept as the starting point.
- Composites are copied from marshal's adapted versions and cut down to plain props; the parts that read marshal's own data types are replaced by props.
- Primitives are copied from `cosscom/ui` at `30e2d2bc4fdfa71087dd9d14cb309323023e7fd2` (MIT since 890a79a5), never from marshal's or devl's `ui/` folder.
- Version 0 is part 1: tokens, gallery, the primitives a piece uses, and the light composites (empty state, status pill, board card and column, list row, segmented control). Part 2, in this order: plan rail with stats, activity list, one-decision inbox card. The command palette and the charts wait until a page asks for them. (The identity work's reading of what the first forge and fwx pages need; the owner has not confirmed it.) The owner sees part 1 before part 2 starts being reviewed.
- An edited copy says so in its header: `copied-from: <repo> <path> @<commit>, with: <the changes>`.
- Blue is marshal's placeholder accent. `.impeccable.md` lists blue as an anti-reference for forge's own visuals; nobody recolours the base for that reason in this phase, the owner chooses.
- The sidebar (fwx, another repository, its own look) is neither changed nor waited for.
- Left out until something needs it: diff review, job header, sheet, date pickers, documentation site, package publishing, visual regression tests.

- From commit b40190bd on, `src/tokens.css`, `src/lib/tones.ts` and `src/themes/` are written by the identity work (lane 5) only; the pieces and the gallery's build by this phase. The identity work commits on its own branch, `feat/brand-identity`, and merges this one in; this phase takes its token commits over by cherry-pick.
- A theme restyles the pieces by overriding tokens only, shape and motion included. What it cannot reach yet is listed for the identity work; it names the variables, this phase connects the pieces to them.

## Surfaces
- ui

## Approved UI
The reference for each piece is marshal's own screen, named by the owner as what to build from ("I would like to build from that"): `docs/images/{board,inbox,list,home,spend,health,hero}-{light,dark}.png` of `ski043/marshal-factory-v2` at 641b310a. The gallery this phase builds is the page on which he settles the look afterwards, so no separate prototype precedes it.

## Research
- `research/sources-and-licences.md`: what may be copied from where, and which marshal file each composite comes from.
