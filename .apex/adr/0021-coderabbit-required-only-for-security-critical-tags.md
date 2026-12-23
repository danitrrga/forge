# CodeRabbit is a required check only for the most security-critical tags

CodeRabbit becomes a required check only for the most security-critical tags of the tag catalogue (to be built); everywhere else it is optional, asked for with `@coderabbitai review` on the PR (decided 2026-12-08, Linear DTC-179).

Replaces: (2026-11-24 and 2026-11-25) a PR on a security path kept the CodeRabbit gate: GitHub blocked its merge until CodeRabbit approved, and the owner chose to keep that; (2026-12-05, heal 02) the `Review gate` replaced that approval gate and CodeRabbit became optional, never a required check.

Source: docs/decisions-in-force.md, "Gemini 4 Neon reviews" (its CodeRabbit sentence), updated by Linear DTC-179 (2026-12-08); moved here 2026-12-08, DTC-183
