<!-- referent: none, own text: no source has a value proposition document -->
# Value

## Problem
AI agents write far more code than a team can follow. Without a common process, every developer and every agent works differently, and the team loses track of what it is building. Agents rarely build exactly what the developer means: they over-engineer, solve problems that do not exist and drift from the goal as a project grows and sessions compact.

Supervising every turn is slow. Stepping away lets plans run away, checks pass broken work and irreversible actions run unasked. Around the agents, skills, hooks, servers and memory sprawl across projects, fill every context and fail silently. The speed AI promises is lost, and nobody can trust what was built without checking all of it.

## Who has it
Teams and developers building real products with coding agents. Today they choose among three options. A bare coding agent is fast, with no structure for multi-phase work and no built-in review, security or UI checks. Heavy frameworks such as GSD and BMAD bury the work in documents, process and tokens. The best kits (pstack, marshal-factory) are tied to one editor or a hosted stack, heavy to load whole, or turn issues into code with nobody watching.

## Why this and not the alternatives
- **One standard for the whole team.** Every developer and every agent follows the same discuss, plan, execution and review on the same documents, so any piece of work reads the same and anyone can pick it up.
- **Alignment first.** The discuss draws out what the developer wants, looks for blind spots, points out what is missing or where the reasoning is wrong, and reads it back before planning. The developer decides UI on clickable prototypes. Execution then runs without them.
- **Every piece is reviewed.** Behaviour changes carry tests seen failing first and a reviewer holding the work to its goal. Security review, design skills with a browser walk against approved prototypes, and a second model's counsel join whenever the change calls for them. Nothing reaches the developer unreviewed, and they review results, not diffs.
- **It keeps track.** Disk and Orca hold where each piece of work stands, what was decided and what was checked, with its result.
- **It gets better with the models.** Instead of a framework tuned for last year's models, the team owns and controls every part, and an improvement loop proposes, from real work and each new model, the changes the developer approves.
- **One machine-side setup.** plasma keeps every project's agent configuration and diagnostics in one place, so configuration does not drift or fail silently.
- **Speed and cost.** Agents run in parallel wherever work does not overlap, with short prompts and the cheapest model that does the job. The floor: never worse than a bare coding agent.
- **A proven core.** apex builds on the best existing work (pstack, Every's compound engineering, Matt Pocock's skills, marshal-factory's ideas), taking only the pieces it needs, word for word when taking text. Together with plasma, it adds only what none of them has: the UI walk, the verdict pages (decisions the developer answers on a page), the consent window and the front in Orca.
