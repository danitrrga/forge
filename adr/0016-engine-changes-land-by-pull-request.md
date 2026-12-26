# Engine changes land by pull request; agents merge up to high

Engine changes land by PR on `master`; only the installed checkout writes. An agent merges a low, medium or high PR with `gh pr merge N --merge` once `Review gate` and `All checks` are green (owner 2026-12-05: "Yes, agent merges"); a critical or `review`-labelled PR is the owner's, never `--admin` (the bypass is his, only through a PR). With Gemini 4 Neon unavailable, Opus plus Sonnet are the council and the record says so.

Why: a PR runs CI and the review gate before anything reaches master; agents merge up to high so the owner is not the bottleneck.

Source: docs/decisions-in-force.md, "Engine changes land by PR on `master`" (recorded 2026-10-25), with AGENTS.local.md "Merging" (2026-12-05); moved here 2026-12-08, DTC-183

Revised by 0032 on one point: the bot that leads the lanes may merge a critical pull request after the owner's explicit yes to it.
