---
{"verdict": "objections", "security_review": false, "round": 1}
---
## Verdict
objections: the plan builds what the owner asked and T1 can go on. Two small corrections, both cheapest while T1 of part 1 is still open: one folding primitive, and a motion measure that correct work would fail.

## Findings
- warning (changes T1) folding has no owner in the suite / evidence: `## One piece per job` in plan.md has no row for "open and close", yet three planned pieces do it: the list's groups (part 1 T2), the activity list's details and the plan rail's folded form (part 2 T1). Marshal writes each by hand and they differ: `jobs-list.tsx` 86-99 turns a right chevron by 90 degrees, `activity.tsx` 104-120 a down chevron by 180 and fades, `run-replay.tsx` 210-216 has a third. Copied as planned, that is one job done three ways, against conditions 2 and 3 and "Two components never do the same job"; part 2 may not change existing pieces, so it could not repair it. / owner: planner / hint: add `collapsible` to T1's primitives, from coss (on Base UI, 50 lines or so, already in the local coss folder), with one chevron and one motion; add the row to the table; the three pieces use it.
- warning (changes T1) criterion C2 of the phase would come out false on correct work / evidence: plan.md C2 says "Set [...] the base duration to 2 s: [...] CSS and JS animations slow down". `fast`, `base` and `slow` are separate values, by the plan's own list. In T1's files as they stand, the default transition reads `--duration-fast`, loops read `--duration-loop`, the segmented control uses `spring("move")`, which is set by stiffness and damping, and no piece reads `--duration-base`. So the owner would change "base" and see nothing move differently. / owner: planner / hint: reword the measure: set `fast`, `base`, `slow` and `loop` to 2 s, and lower the stiffness of the move spring. Say in one README line which token drives what. If one speed token is preferred instead, `src/lib/motion.ts` must resolve it: `getPropertyValue` returns a `calc()` as text and `parseFloat` gives NaN.
- info the owner can see a gallery before part 1 is complete / evidence: the only stop is on T2, while T1 alone already gives a page with tokens, themes, widths and primitives; `context.md` asks for a first version "early, before it is complete". / owner: planner / hint: when T1 is done, give the owner the command and let T2 go on without waiting for an answer. The blocking review stays on T2.
- info one named test is slow on this laptop / evidence: `python3 tests/test_publish.py` took 403 s here on a clone with the new lockfile, and passed. / owner: planner / hint: in C5, take it from the engine suite in the pull request's CI; run the other three locally.

## Criteria
- Phase C1: can fail; the walk, the live edit and the build are observable.
- Phase C2: the planted literal can fail, and so can accent and radius; the motion half needs the rewording above.
- Phase C3: judged by eye against named images and by the owner's review, which is right for a look. It has no number and does not need one.
- Phase C4: the script covers demo, header and imports; conditions 3, 4 and 5 rest on a reviewer, and the plan says so. The script cannot see two pieces doing one job, which is how folding got through.
- Phase C5: can fail; each command was run (see below).
- 21.1 C1 to C5: can fail. C2 there tests the accent only, so the motion problem is in the phase criterion alone.
- 21.2 C1 to C3: can fail. "No change to `src/tokens.css`" is checked by `git diff`.
- Would meeting them all solve the problem? Yes for "one base he can restyle from one file", once C2's motion half is measured on the tokens that drive it.

## Checked
- Sources: marshal's checkout is at 641b310a; every composite, helper and image the plan names is there, and so is every coss file.
- Packages: every pinned version exists on npm and the set installs together (npm 11, Node 26).
- Tailwind 4.3.5 builds `duration-fast`, `text-2xs`, `shadow-raised` and a radius step from theme names, so the token approach works. Plain `cn` does keep both of `duration-fast duration-slow`, as the plan says.
- Dark accent: 88% of the blue with white gives 4.55:1 under white text; 60% gives 5.65:1 on #242424. Both hold.
- Files to be copied word for word: `use-list-keys.ts`, `rank.ts` and their tests, put in a temporary copy of T1's work, pass its type check and suite check; 19 tests pass and the gallery builds.
- Engine checks, on a throwaway clone with a `design-base/` holding the package file and lockfile (and, for all but the publish test, a README and two source files): `forge lint --all` (private list included), `test_gitattributes.py`, `test_publish.py` and `test_tags_catalogue.py` all exit 0.
- T1's work was read while it was being written. Three gaps in the plan's text are already closed there: the check allows `vitest` in test files, the React types are installed, and the small radius steps derive from `--radius`, so radius 0 reaches them.
- unproven: how the pieces look beside marshal's screens, and the keyboard and reduced-motion walks. Nothing was opened in a browser (pointed at a line).
- unproven: the licence dates of coss and devl were not checked online (said so).

## Needs from the owner before executing
None.

## Not found wrong
- Intent and decisions: the base comes first, starts from marshal's look, and every piece is reworked into one suite before a page uses it. All three decisions are kept.
- The pre-mortem's five objections are answered in the plan: what comes first, literals moved to tokens, the dependency list, the sidebar left alone, one accent token.
- Size: normal, two parts, as the pre-mortem set. The suite check is the largest extra, and the owner's "one suite" and the "a search finds no literal" criterion ask for it.
- `copied-from: ..., with: <changes>` over an edited copy follows `context.md` and the practice in fwx; a rewritten piece says `referent:`.
- Part 2 waits for the owner's review of part 1. That is stricter than `context.md`, which only holds back its review, but the first gallery is not delayed by it and it avoids rework.
- Part 2's two tasks share no file, and the gallery finds demos by itself.
- Security: no server, no credentials, no data leaving the browser; `security_review` stays false.
- `ui: false` on visual tasks is explained, and the comparison with the images is in the tasks themselves.
