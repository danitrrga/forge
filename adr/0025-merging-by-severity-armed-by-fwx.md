# Merging follows the severity, through GitHub's auto-merge armed by fwx as the owner

In every repository whose own forge settings say `default_branch_protected: true`, a PR merges by itself once `Review gate` and the
required checks pass, unless its severity is at or above the repository's `owner_merges` (critical by default, medium in a
production repository), in which case the owner merges it. fwx arms GitHub's auto-merge as the owner's own login (`fwx tags arm`, run
by `wave close` and by an agent for a PR it opened or reviewed) and never arms a PR the owner must merge; the gate's status alone
decides. Owner, 2026-12-12 (phase 15 D1, D9): "critical is the only one that doesnt merge automaticly after checks pass"; "Your
login, via agents". This revises 0004 on one point: fwx now starts the merge of a PR that does not need the owner.

Rejected: an agent merging by hand on green (the practice before); a GitHub App or a stored token arming every PR from the workflow.

Source: .apex/milestones/v2/phases/15-pr-guard/context.md D1, D5, D9

Revised by 0032 on one point: the bot that leads the lanes may merge a critical pull request after the owner's explicit yes to it.
