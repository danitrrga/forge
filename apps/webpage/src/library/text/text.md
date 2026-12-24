Plasma is a command-line program that keeps those settings in one place on your computer, a folder called your *stack*. You edit a setting once, and `plasma` writes the files your agent reads in each project.

## Keep a skill to some projects

By default, Claude Code sees every linked skill in every project. Plasma wrote the choice of one project to `~/code/blog/.claude/settings.local.json`, and the agent sees it at the next start. Per-project hiding works fully in Claude Code; see [Coding agents](/docs/what-plasma-is/).

- **System**: Linux x64 or Windows 11 x64. macOS is not supported yet.
- **Git**: Git for Windows on Windows 11, because Plasma also uses Git Bash.
- **Python 3.11.4 or newer**: needed to unpack plugins.

### A typo in `skills_keep` hides a skill

A misspelled name passes `plasma sync` with `OK.`. Run `plasma doctor` with no project name to find it, then fix the project file:

1. Open `~/stack/config/projects/blog.claude.json`.
2. Correct the name in `skills_keep`.
3. Run `plasma sync blog --apply`.
