---
{"verdict": "objections", "size_tag": "normal", "parts": 2, "round": 1}
---
## Verdict
objections: the shape (one bots file, settings written into each folder below, worktrees through `.worktreeinclude`) holds. Three points need a word from the owner before the plan (the merge rule, the agents running now, what cache-tax gives a bot), and four need a check or a clearer line.

## Failure reasons
To confirm with the owner:

- **One yes became a standing rule.** "you merge after my yes" was said about building this phase ("Build it without the assignment; you merge after my yes"), and the decision makes it a permanent right of the bot that leads the lanes, for every critical pull request. The intent does not ask for it and no assumption says what is built for it. It reverses ADR 0011 ("the owner always merges it", "the per-session delegation is over"). It also cannot be carried out as things are: `Review gate` stays pending on a critical pull request, and the way past it, `gh pr merge --admin`, is denied (`AGENTS.md`, Review gate). Ask whether it covers this phase's pull request only. If it is a standing rule, it is a change of the gate and of the ADR, outside this phase / evidence: Decisions, second line.
- **The agents that run now are left out.** The owner asked that "all the kids and childs of that chat that are running now should be inheriting as well". The assumption says "A worktree that already exists is not touched", so every worker already running in a worktree on Windows stays without a setup. Confirm that, or add one copy into the existing worktrees that have no file / evidence: Intent, first quote, against the Worktrees assumption.
- **cache-tax on for a bot does almost nothing today.** In a bot's folder it does less by itself than in an orchestrator's chat (ADR 0028). The phase can pass its first success line and the owner sees no difference. Tell him, and ask what he expects in a bot's chat; keeping it warm is a change in cache-tax itself, and ADR 0028 rejected warming every chat / evidence: Decisions, third line; Success, first line.

For the planner to settle or check first:

- **"The projects he chooses" are not named, and the choice may already be made.** The owner's shared list, `common_plugins`, already gives cache-tax to every project that has `plugins_keep`, and cache-tax itself keeps warm only orchestrator chats and chats Orca dispatched. So this half of the decision needs either nothing, or a list of projects to switch off. Plan no work for it until the owner names a project / evidence: Decisions, third line; `_apply_common_plugins` in `plasma/skills.py`.
- **The bot that leads work loses the phase documents too.** The deny rule covers the whole engine checkout, `.apex/` included (`plasma_deny` in `plasma/sync.py`). Those documents are edited in place there, with no pull request, and a linked worktree has no `.apex/` (`AGENTS.md`). "Only through an agent and a pull request" does not fit them: a bot that leads a phase of Plasma could no longer write its `context.md` or `status.md`. Say in the plan who writes them (an agent started in the main checkout, which has Plasma's own setup), and tell the owner / evidence: Decisions, fourth line.
- **The one bot that should ask may not ask at all.** The decision rests on Orca's own setting, and `research/council-2.md` marks "Orca's own per-bot setting makes chats and automations ask" as not checked. Check it on one chat and one automation, including what an automation does when nobody answers. The proven fallback is `disableBypassPermissionsMode` in the folder's file (`research/trials.md`) / evidence: Decisions, fifth line; the assumption "Nothing is built for it".
- **The success lines promise more than the assumptions give.** They say "A chat of a bot (Home, another chat, ...) has the bots' setup". Two cases are missing. (a) A bot can run on another agent program than Claude Code, and "written by the Claude settings writer alone" gives that chat nothing from the bots file: write "Claude Code" in the success line and in the guide, or have doctor say it. (b) cache-tax arrives "in its next chat", but Home, the chat the owner named, goes on for ever: the trial opened a new chat, not a resumed one. Check that a resumed Home chat loads the plugin / evidence: Success, first line; `research/trials.md`, section 2.

## Size
normal, 2 parts: the bots folder (the type and its checks, the writer, doctor, uninstall, guide and example) and the worktrees. The standing merge rule asks for more than the intent needs.

## Unproven
- Linux and macOS worktrees read the main checkout's file: from Claude Code's documentation only, not run. "On every system" in the success criteria rests on it.
- Whether Orca leaves a bot's `.claude/settings.local.json` alone over days: read from its source only (`research/council-1.md`).
- Private issues in the owner's stack repository were not read. Plasma's open issues were: none repeats this phase.
