<!-- referent: none, own text: no source has a project identity document -->
# Identity

## What it is
apex is a standard way for teams to build software with AI agents. Every piece of work follows the same defined process, so a team uses agents to build far more, far faster, and still knows what was built, why, and that it was checked. In each phase, apex aligns agents with the developer at the start, prototypes and plans with them, then executes and reviews on its own. The developer checks the result and says what is wrong; agents iterate until they meet those requirements. It should feel stable and fast: the developer watches the work move in Orca and comes back to results.

apex is built to evolve. Every part is the team's own code and text, open to read and change. An improvement loop proposes changes from real work and from each new model, and the developer approves them, so the system improves with the models instead of falling behind them.

plasma is the machine side. From one checkout, it sets up, keeps current and diagnoses every project's agent configuration (MCP servers, skills, hooks, permissions, per-project profiles, the consent window) and installs apex where it is used.

## Who it is for
Developers and teams, from a few people to large ones, building with coding agents who want fast, consistent software that is secure, well structured, intentional and good-looking, without losing track of decisions, checks and what was built. Its author is its first user, on their own projects, and publishes it so others can install it, adapt it with their own agents and contribute back.

## What it is not
- Not an agent, a model or a harness. It runs inside the ones developers already use.
- Not a replacement for Orca or the agent harness. It uses their workers, browser, panels and subagents instead of rebuilding them.
- Not a pipeline that turns issues into code with nobody watching.
- Not a bureaucracy of scripts that police agents.
- Not an issue tracker or a backlog. Issues live in the project's tracker; `.apex/` holds the durable documents, decisions and phases.
- Not a home for every project's code. plasma owns a project's agent configuration (and may change its CI and `.gitignore`), never its application code or its own documents.
- Not tied to one operating system. Integrations such as the consent window are switches others can replace.
- Not the author's personal setup. The workflow's opinions are fixed; everything outside them is configurable by people and their agents. The author's own skills and rules live in a separate plugin others can copy and adapt.
