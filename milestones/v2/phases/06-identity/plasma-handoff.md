# Handoff: from forge to Plasma

For the session in which the owner decides the concept of Plasma, the rename and the logo. He leads: propose, show, change quickly; he picks.

## His words
- "let's rename the whole product instead of Forge, which is a really common name. Let's rename it to Plasma so we can explore many more different types of logo, different textures, and much more richness than just an anvil."
- "I'll open the new session in which I'll decide and do the whole concept of Plasma, renaming everything, and also doing the logo."
- "I want you to please finish with the design system that will be the same."

## What is settled: do not reopen
- The look (D39, D43 to D51, D53, D56, D59, D63, D64 in `context.md`; no accent colour), as built in `design-system/`: commit "feat(design-system)" on the branch `feat/identity-from-zero`, workspace `identity-from-zero`. Pushed, no pull request.
- The name in the pages is one line: `PRODUCT` and `FLOW` in `design-system/build.py`. Tried with another name: nothing of the old one is left in the page.
- The anvil and every logo made from it are dropped (D60).

## What he taught us about logos
- Rejected: a dense mass of squares ("way too thick"), outline icons, letters, stripes, pixels ("i didnt like any of the ones you created to be honest").
- The method he asked for: "go to the realistic approach for the logo and then abstract back. We dont want to be restricted to geometric forms". Four routes from a realistic object followed it (light, engraving, ink, grain). He dropped the anvil before judging them.
- He wants texture and richness, and something that "has to call you".
- Roles he chose (D55): Sonnet agents explore, Opus agents build, critics check before he sees it. Show him the steps early, not only a finished logo.

## Open, for him to decide
1. **Does fwx keep its name**, or does it become part of Plasma? He spoke of "the whole product"; fwx was not mentioned.
2. **How deep does the rename go?** Only the name people see, or also the command `forge`, the folder `~/.forge`, the `FORGE_` settings and the repository.

## The size of a full rename (counted on 2026-12-22)
- 264 tracked files name forge, in about 7,700 lines, half of the files tests. 93 files name `~/.forge`; 27 name `forge-plugin.json`, which every plugin has.
- fwx's own repository names forge in 53 files.
- What breaks if done in one go: existing installs (the folder, the hook rows in Claude Code's settings that point at this checkout, `core.hooksPath`), the review gate (pinned by repository and commit), plugins that ship a `forge-plugin.json`, and the links to the repository. It needs its own phase, with a way for an existing install to move over.

## Also open, not part of the rename
- **PR 520** was closed without merging on 2026-12-22, on his word: "close pull request 520 but keep its branch". `feat/design-base` holds 22 React components that could be dressed in this look one day.
- **`feat/brand-identity`**, the first attempt he rejected, was removed on 2026-12-22 with its workspace, by the admin bot, on his word: "Yes, delete it". Its last commit was `7b1fde5a`, which git keeps for a while.
- The fwx side panel has its own chat; whether it follows this look is not decided. Decision pages, chat messages and consent windows are not designed yet.

## Where things are
- Boards, in `../22-brand-identity/board/` (ignored by git, on this PC only): `design-system.excalidraw`, `references.excalidraw`, `logo.excalidraw` (the four routes), the measured references in `measured/`, the logo sources in `logo-sources/`, what he sent in `sent/`.
- This repository refuses images and fonts, SVG included, unless they are pinned in the engine's own list. A logo will need that: it is a change to a guard, so his to approve.
- `feat/identity-from-zero` is on GitHub since 2026-12-22, on his word, with no pull request. He approves every push: the repository is public.

## Added on 2026-12-22: both names are open
- The owner's answers: which name, "I decide it in the design session"; does fwx keep its name, "we will investigate which name we want"; other users, "No, only me".
- So this session looks for a name for the product **and** for its workflow (fwx today), as a pair that sounds like one family.
- When he has decided, send both names in his words to the bot "forge & fwx admin", which runs the rename. Renaming fwx too is a bigger job: `.apex/` is in every project that uses it.
