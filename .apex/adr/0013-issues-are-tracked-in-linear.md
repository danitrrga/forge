# Issues are tracked in Linear, not locally

Replaced by [0029](0029-issues-are-in-github-beside-the-code.md): issues are in GitHub. What follows is the record of the old decision.

A project that needs a backlog (Forge, Project-P, Project-A) keeps it in Linear, one Linear project per GitHub repo, named after the repo (one exception, the owner's on 2026-11-03: the `fwx` repo has no project of its own; its issues go in `forge` with the label `fwx`), all in the team `danitrrga-code` (key DTC; created 2026-10-31: `forge`, `project-p`, `project-a`). No GitHub issues opened by agents, no GSD backlog items (`999.N`), no local tracker files. Linear syncs to GitHub itself, so nothing mirrors issues by script. Agents run one project at a time, so no file maps repos to Linear projects.

Agents reach Linear through the MCP server `linear-forge` (`mcp__linear-forge__*`), configured for **forge only** (2026-10-31); Project-P and Project-A get their own `linear-<project>` entry when he says so. An agent in a project without one says so when it needs to file or read an issue and does not fall back to a local list. Linear's URL cannot be pinned to a team, so the grant is the whole workspace: stay in the Linear project named after the repo. Not done yet: each project's own `CLAUDE.md` saying this, and deleting the `backlog.mjs` script left in Project-A's repository (its Linear issue DTC-59; the add-on, the `SessionStart` row and the default in `skills/new-project` are gone).

The orchestrator manages the issues itself (the owner, 2026-11-25: "you are responsible for them [...] you manage everything you are the orchestrator"): it closes, splits, edits and marks duplicates without asking him, and an issue an agent finished is closed once he has been told it is done and working; an issue is never deleted, and a project is never deleted or archived.

Replaces: the `backlog.mjs` decision, one script per project (`scripts/backlog/backlog.mjs`, from `kit.py addon --with backlog`), never a `forge` subcommand and never an LLM.

Source: docs/decisions-in-force.md, "Issues are tracked in Linear, not locally" (decided 2026-10-31; moved here 2026-12-08, DTC-183)
