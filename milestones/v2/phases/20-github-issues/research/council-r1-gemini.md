# Second opinion on the five gates

Asked: Gemini 4 Neon at high effort, in plan mode (read-only), one round, without seeing the lead's view. It read the three `context-*.md` files, the philosophy, ADR 0013, `playbooks/principles.md`, `forge/publish.py` and `hooks/guard_tool_use.py`.

**Same answer as the lead's.** Move, and delete the client instead of rebuilding it. Only the session files issues. forge and fwx issues each in their own repository, private ones in the stack. `42`, `#42` and `VIT-42` as keys. No markers. No client and no wrapper in fwx. `linear_project` stays accepted.

**Taken from it.** No phase label on issues (nothing reads one). Items of attempts that did not merge must reach the session. Triage the backlog; do not copy it over in bulk.

**Not taken.**
- A hook that blocks `gh issue` in worktrees and lints it on public repositories. It matches words, `gh api` and scripts pass it, and the check has not been tried yet.
- `gitleaks` over the text. The lint's lists are what the two real cases needed.
- Deleting `skills/factory-issue`. The factory is a paused phase of the owner; the pre-mortem may say otherwise.
- Draft security advisories for unfixed weaknesses. The private stack repository serves; private vulnerability reporting for outsiders is a repository setting, proposed to the owner.

**Its three-month risks.** A leak by a path the check does not see; defects left unfiled in part reports; a wrapper over `gh` growing back.
