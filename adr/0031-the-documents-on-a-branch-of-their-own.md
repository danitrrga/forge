# The documents of plasma and apex are on a branch of their own

The working documents of plasma and of apex (plans, decisions, research) are kept "On a public branch of their own" (owner,
2026-12-24). In each of the two repositories the branch is `apex-docs`, on origin, and the default branch tracks nothing under
`.apex/`. In the main checkout `.apex/` is a git worktree of that branch: `apex docs branch` sets it up and `apex docs commit` publishes
to it, with no pull request.

Why: 0001 turned such a branch down for one reason, that apex refused it beside a protected default branch. It does not refuse it any
more. Meanwhile documents were saved on a local default branch that nobody can push, and they piled up there.

What stays: the engine has one public history, now without the documents; the owner's setup is the stack, a private repository; the
documents keep their dates; the personal-data check runs before every push, and on `apex-docs` it lets a bare date through and nothing
else. plasma's `.apex/AGENTS.local.md` (the setup of one machine) is still in no history: the `.gitignore` of both branches names it.

Supersedes [0001](0001-one-public-history.md) on where the documents are; its other decisions hold.

Rejected: the documents on the default branch, each change by pull request (what 0001 decided); a private place for them, since the
branch is public by choice.

Source: the owner's answer of 2026-12-24.
