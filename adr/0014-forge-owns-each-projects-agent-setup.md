# forge owns each project's agent setup, never its code

forge is responsible for every project's agent setup (its profile, skills, workflows, tools and harness) and keeps it up to date, Project-P included (it moves to the new framework last, and nothing may break). forge never changes a project's own application code. A project's agents never write in forge: they lack its context and tools, so a problem with forge is fixed through the `forge` CLI or filed as an issue in forge's GitHub repository, with nothing personal in it; an agent that may not open one tells the owner.

Replaces: the Project-P line "gets a note in its `docs/`, never a forge write".

Source: docs/decisions-in-force.md, "forge and the projects it serves" (decided 2026-11-02; moved here 2026-12-08, DTC-183)
