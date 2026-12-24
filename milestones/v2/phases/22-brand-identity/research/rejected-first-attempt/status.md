# Status: 22-brand-identity

**Rejected by the owner on 2026-12-22: "horrible design lets start from the beggining". The owner starts over in a new session and leads it. Line and Heat are not continued; everything below describes the rejected attempt.**

Stage: discuss, with the council's look rounds running inside it. Nothing is approved. Running again.

## Done
- Round 0, inspiration: `research/inspiration.md` (20 references, typefaces, palettes, one card idea per direction).
- Frame on `feat/brand-identity` (not pushed): the look switch, a forge and an fwx page per look with real content, the anvil as data, a capture script outside the repository, every value of the look as a variable.
- `feat/design-base` is merged up to b3561d77 (plan rail, activity list and inbox card included).

- Look Heat, round 1: theme and both pages (0b995ee0, d11e546d, 5bd7fb42). Looked at by the lead: it holds; failure is too quiet. The council has not judged it.
  Its own builder calls weak: the anvil is small and faint on a phone, failure may be too quiet, and the sample list shows seven hot things where three is the limit.
- `feat/design-base` is merged up to b620e288 (pieces read the tokens, `data-tone` on every piece with a tone, board card demos fixed). Check and tests pass on the merged branch.
- 21st.dev: the index is complete (18,872 rows, one per sitemap address; 189 pages answer with an error and are marked). A script made a shortlist of about 570 for eight page sections, with contact sheets of their previews.

## Known
- The fonts of a look stay untracked in the worktree while looks compete; the lint refuses font files, and the guard is not changed for it. The chosen look's fonts are added as npm packages, as the base does with its own.

## Now
`feat/brand-identity` is not pushed until the owner has chosen the home of the design system and approved the identity; the same holds for this folder.
Line and Heat are ready for the owner on every piece and both pages, open side by side in a background tab, with the 21st.dev selection in another. The next step is the owner's: pick one, or a mix. Hallmark has left; its files stay on the branch until then.

## Resume here
At rest: nothing starts until the owner has picked. Two Orca terminals in the brand-identity workspace serve what the owner looks at: "Look server 5190" (`npm run dev -- --port 5190 --strictPort` in `design-base/`) and "Choice pages 5191" (the comparison at `/`, the component selection at `/components/`). The comparison must be opened from that address: opened as a file, Orca shows its frames black.

1. The owner picks Line, Heat or a mix, and components from the selection page. Component picks go to the coordinator, who has them rebuilt as pieces of the suite.
2. Then the picked look only: entrance and scroll motion (none yet; the pages stand still apart from the strike and the running step), the small mark, the fonts as npm packages, the tokens, the one short document, and removal of the other looks.
3. To ask with the pick: the anvil in characters or as a solid shape (one judge calls the characters terminal-like; the owner chose them earlier); one signal colour for both products or one each.
4. 21st.dev, not started: background, text and scroll motion. The index (7 MB) and the selection page stay out of this public repository.

## Rounds
- Round 1, three looks, seats Claude Opus and Claude Sonnet, blind to makers and to each other; no other model family took part. Both ranked Line, Hallmark, Heat. Line: recognised from one card, but lists are over-lined and the signal colour is used for too much. Hallmark: clearest states, but the cut-out initials break words. Heat: its idea shrinks to a thin edge on a card. All: the character anvil cannot be read when small.
- Round 2, three looks with their changes and the finer anvil, two new blind seats (Claude Opus, Claude Sonnet); no other model family yet. Both rank Line, Heat, Hallmark, and both call every look better than before. Line is the only one where the identity also explains the product. Heat moved from last to second: its bar now marks every card, but it is too heavy and pink says two things. Hallmark leaves: the clearest state icons and the best grid, but anonymous.
- Round 3, Line and Heat, one blind seat of another model family (Gemini 4 Neon). Line first (27 of 30), Heat second (20 of 30). So three model families and five blind verdicts agree on Line. Small fixes from this round are in: Line's type scale, open card and phone details; Heat's warm white, lighter titles and failure states. These last fixes were looked at by the lead only.
