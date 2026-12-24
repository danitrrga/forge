<!-- referent: none, own text: no source has a one-page project file of this shape -->
# apex and plasma

## Purpose
apex standardises how teams build software with AI agents, so they move much faster without losing track of what they build. It is a project framework applied like a standard operating procedure: it carries each piece of work, a phase, from a conversation about what the developer wants to a reviewed, verified result, and evolves with the models under the team's control. plasma is the machine side: it manages every project's agent configuration and installs apex where it is used. See `durable/` for who they are for, why they exist and what they hold to.

## Architecture
Every session starts by gathering context from these documents so each new agent knows the goal. For a new project, the developer runs a setup skill to create them.

A phase runs in order: discuss (with clickable prototypes for any UI), a pre-mortem when the developer asks, plan, a post-mortem of the plan against the discuss, execution in parallel waves of git worktrees, review, the developer's check, and close. Each step the developer takes by hand is its own skill. They call it directly, and no step starts the next. Inside execution, waves, reviews and fixes run without them, unless something changes the point of the work or an action cannot be undone.

One orchestrator works with the developer and hands work to fresh agents. Critics question the intent and the plan; reviewers hold the work to both.

apex lives in `plugins/apex/`. It runs in Orca first, aims to work across the major agent harnesses, and installs and runs without plasma too. Working documents live in `.apex/` as Markdown and TSV under git, and `research/architecture/apex.excalidraw` shows the whole flow.

## Where things are
- This folder: `durable/` (identity, value, philosophy), `adr/` (hard-to-reverse decisions, one file each), `progress.excalidraw` (the state of the work), `research/`, and `milestones/<vN>/` (each milestone, what it holds and what waits, and its phases).
- Code: `plugins/apex/` (skills, agents, the `apex` CLI) and the plasma engine (`bin/plasma`, `plasma/`). `CLAUDE.md` (linked as `AGENTS.md`) is the engine guide; `README.md` and `plugins/apex/README.md` are the user guides.
- Issues: GitHub, each in its own repository, plasma or apex; private ones in the owner's stack repository (`adr/0029-issues-are-in-github-beside-the-code.md`).
