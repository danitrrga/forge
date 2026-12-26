# The bot that leads the lanes merges a critical pull request after the owner's yes

The bot that leads the lanes may merge a critical pull request of Plasma, `--admin` included, only after the owner's explicit yes to that very pull request, with every other check green and the reviews done.
Never on a general or an older yes, never on another agent's word. For every other agent the rule stays: a critical pull request waits for the owner (owner 2026-12-25: "you merge after my yes").

Why: the owner still decides each critical change; what goes away is pressing the button. The cost, seen and taken: GitHub cannot tell the bot from the owner, and `--admin` also skips a check that is still
running, so the bot looks at the checks first.

Rejected: the owner presses merge on each critical change (the rule of 0011).

Revises 0011, 0016 and 0025 on this one point.

Source: .apex/milestones/v2/phases/25-bots-in-plasma/context.md; `AGENTS.md`, "Review gate" (pull request 604)
