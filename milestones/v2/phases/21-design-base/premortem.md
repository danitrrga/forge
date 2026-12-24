---
{"verdict": "objections", "size_tag": "normal", "parts": 2, "round": 1}
---
## Verdict
objections: the phase is the right one, but nothing says which pieces come first, two success criteria are false for the code being copied, and its first consumer is described wrongly.

## Failure reasons
1. **The first version comes late.** "A first version is in front of the owner early" has no decision or assumption saying what is in it, while the first criterion asks for "every piece in every state that matters". The composites are not a quick copy: `run-replay.tsx` (757 lines), `activity.tsx` (672) and `inbox-request.tsx` (594) import marshal's core package, live model, server actions and job controls, so "cut down to plain props" is a rewrite. / evidence: the "early" line and the "Composites are copied" assumption, against the imports of those files at 641b310a.
   Plan: part 1 is the tokens file, the gallery and the primitives, plus the light composites (`empty-pane` 20 lines, `status-pill` 24, `board-card` 139, `jobs-list` 147). The owner sees it, then part 2 does the rest. Only the primitives a piece uses are needed.
2. **"Changing a token there changes every piece" is false if the files are copied as they are.** The coss primitives hold fixed durations (`duration-200` 13 times) and a few fixed radii and text sizes; the listed composites hold `text-[11px]` 14 times and many motion durations written in the code. The owner would change motion or type in the tokens file and see part of the page ignore it. / evidence: the tokens criterion, against a search of both sets of files.
   Plan: make moving these values to tokens an explicit task with a search that fails on a leftover. An edited file is no longer word for word, so its header is `referent:` and not `copied-from:` (`AGENTS.md`, rule 8).
3. **The dependency criterion is false.** "React, Tailwind 4, Base UI, motion and lucide only" leaves out `class-variance-authority` (6 primitives), `cn` (all 32), the `tw-animate-css` and `shadcn/tailwind.css` imports of marshal's `globals.css`, and the Geist fonts. The phase's own research lists `cn` and Geist as dependencies. / evidence: that criterion, against the imports.
   Plan: read it as its second half, "no router, no server, no data layer", and list the small styling packages kept.
4. **The sidebar cannot "import them as source" as written, and it already has its own look.** It lives in another repository (fwx, PR 18, open), so a folder in forge's repository reaches it only by a copy or a package, and publishing is left out. It takes its colours from Orca's `--orca-*` variables. The owner disliked its first build ("i hate these views they are super basic and hav eno design identity") and chose "Rail". / evidence: the dependency criterion's last sentence, against `01-orca-sidebar/context.md` in fwx.
   Plan: do not change or wait for the sidebar. Keep every colour behind a semantic token, so a consumer can map `--orca-*` onto it, and have the gallery show the pieces at 350 and 220 px, the sidebar's default and minimum widths. Ask the owner later whether the sidebar adopts the base.
5. **The blue accent contradicts a recorded verdict.** `.impeccable.md` lists "blue" as an anti-reference for forge's own visuals and says the brand colour "is not blue". The assumption keeps marshal's blue as the starting point, and an agent that loads that file may recolour the base or argue with it. / evidence: the "identity is not chosen here" assumption.
   Plan: tell the executors that blue is marshal's placeholder in this phase. Marshal sets it in several tokens (`--primary`, `--ring`, `--primary-text`, light and dark), so derive them from one accent token: the owner's first change is then one line. Mention it when showing the gallery.

## Size
normal, 2 parts: the first gallery, then the remaining composites. The owner's words need no more than that. The heavy pieces (inbox card, charts, command palette, plan rail with the activity list) are the ones to delay if part 1 grows.

Value: worth doing now. The owner ordered it first. `06-identity` is paused and designs fwx's Orca surfaces, not a component base, and no open issue asks for the same thing.

## Unproven
- The owner's quotes in `context.md` were passed on by the coordinator (`audit.tsv`); the original messages were not read.
- The licence dates and commits of coss and devl were not checked again online. Checked locally: marshal's 32 coss files differ from the saved coss copies only in import lines.
- Orca's panel widths and theme variables come from `06-identity/research/orca-surfaces.md` (Orca 1.4.273), not from the Orca installed today.
