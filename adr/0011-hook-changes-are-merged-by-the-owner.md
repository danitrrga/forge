# A pull request that touches hooks is merged by the owner

A PR that touches `hooks/` or user-scope settings is critical and the owner always merges it (owner 2026-12-05: "Always me"); the per-session delegation is over.

Why: hooks and user-scope settings run in every session of every project on the machine; a wrong one is a security path, so its merge is never delegated.

Replaces: such a PR was merged by an autonomous session only when the owner had said so in that session; otherwise the owner merged it after project-P signed off.

Source: docs/decisions-in-force.md, "Hook changes" (recorded 2026-10-25, changed 2026-12-05; moved here 2026-12-08, DTC-183)

Revised by 0032 on one point: the bot that leads the lanes may merge a critical pull request after the owner's explicit yes to it.
