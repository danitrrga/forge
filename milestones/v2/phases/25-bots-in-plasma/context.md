# Context: 25-bots-in-plasma

## Intent
Every place where one of the owner's agents works gets the setup it belongs to, with one idea and no second system: *a setup goes to every folder where its agents start*. A project's setup goes to its worktrees; the bots' setup goes to every bot's folder.

The owner: "I'm using Orca bots and they don't receive the config from Forge at all by default because they are not running in the Forge directory, right? Also I want the home chat to receive those and all the kids and childs of that chat that are running now should be inheriting as well. [...] I want to start building something in Forge to support this kind of config: treating another directory as the bots directory, where they get executed as part of the project as well. [...] I want simplicity and I want it to feel unified, not just like 500 patches sitting in the same directory. I want unification, coherence. I'm thinking long term as well." (Forge is Plasma's old name.) Later: "I also saw that the agents that the bot spawns, they don't receive the Catcher Tax plugin as well" (cache-tax).

## What success means
- A Claude Code chat of a bot (Home, another chat, an automation, a worker in the bot's folder) has the bots' setup (guard, cache-tax, hands off Plasma's own folders), without anybody doing anything for a new bot.
- An agent that starts in a new worktree of a project has that project's setup when it starts, on every system (Linux and macOS by Claude Code's documentation; a project's nested repositories of `repos` have no settings file of their own and stay as they are).
- A bot can still have a setup of its own, by the rule that already exists (the deepest project wins).
- Nothing that Orca writes in a bot's folder is changed, and uninstall leaves the folder as Orca made it.
- A user without a bots file sees nothing of the bots part. The engine does not know the word Orca for it; `.worktreeinclude` is a file Claude Code reads too, for the worktrees it makes itself.

## Decisions
- Bots have a type of config of their own, one file for all of them, and no bot is assigned to a project now; it may come later. Owner: "Build it without the assignment; you merge after my yes". Rejected: assigning each bot to a project now (his own first idea, "Asign a bot to a projevt and have a different type that is config For a bot. give me feedback"); one plain project for all bots; settings that every chat on the computer reads; adding each bot by hand.
- The bot that leads the lanes may merge a critical pull request after the owner's explicit yes to that very pull request (never a general or an older yes, never another agent's), with every other check green and the reviews done; for every other agent the rule stays. A lasting rule: he was shown that it changes the written one, and chose it. Owner: "you merge after my yes". Rejected: the owner presses merge on each critical change.
- cache-tax is on for the bots and for the chats that lead work in the projects he chooses, not on the whole computer. Owner: "Bots and orquestrators of the projects u choose". Rejected: every chat on the computer.
- A bot does not edit Plasma or the stack itself, the one that leads work included. Owner: "No, only through an agent and a pull request". Rejected: one named bot may.
- Every bot runs with full access; only dangerous commands are stopped. Owner: "i dont want that, i want full access for the agent, annd only have a guard for dangerous commands (like a normal agent dont you think so)" (after he tried the asking mode on one bot; it replaces his first answer, that only that bot asks). Rejected: a bot that asks before everything.

## Assumptions
- The size: this phase, in one part (the worktrees are one small task and share the files of the bots; one pull request needs one review and one yes); the owner asked for "an Apex phase", so the sizing was not asked again.
- The form: one file, `"type": "bots"`, on the folder that holds the bots. What stands in it goes to every folder directly below. The folders are the list; nobody keeps one.
- The bots' setup takes nothing from any project: no right, environment, secret, memory, server, skill choice or rule about a repository, and never the exemption of Plasma's own project.
- cache-tax is on for every bot, with the field that only adds (`plugins`); a keep list would switch off the bots' other plugins and most of their skills. The common tables (allow rules, environment, skills, plugins) and the `extras` rows do not reach a bots file: today they reach every project file, so this is work.
- A bots file is written by the Claude settings writer alone: the server step would set each folder's servers to an empty list. So is the system document's step, which has to skip it. The marketplace step still runs, once. Doctor and uninstall learn the folders below; uninstall takes the guard entry out of each, in all its cases.
- The dangerous commands are a short `permissions.deny` list in the bots file of this machine, not in the engine. Refused, not asked: in a full-access chat Orca answers Claude Code's question with yes by itself, so an `ask` rule stops nothing there (tried in Orca, `research/trials.md`). No new rule in the guard. The list reads words and stops accidents, not every way to do the same.
- What a single bot does with a tool of its own is set where that bot lives, not in this phase. Nothing is built for it.
- A folder below that belongs to another project (its own project file) is skipped, and so is a link; a group chat's folder is a folder like the others. `worktree_guard` and every field about a repository is refused in a bots file.
- A bot loses Claude Code's PowerShell tool on Windows, as every managed project does, since the guard does not read it; Bash stays.
- Plasma's building folder is not the installed engine, so the generated deny rules do not cover it: the bots file of this machine names it in its own `permissions.deny`. The example and the guide say so.
- Doctor checks each folder below and says how many it looked at.
- A chat that is open when the setup arrives gets the guard at once, and cache-tax when its Claude Code starts again, resumed or new (tried, `research/trials.md`). In the very first chat of a new bot folder the guard comes a moment after the start: the plan measures it with the real session-start hook in a toy world.
- A worker that a bot starts in a project's worktree gets the project's setup, not the bot's.
- What cache-tax does in a bot's folder is its own behaviour and is not changed here. For the projects nothing is built: they have it already.
- A bot on another agent program than Claude Code gets nothing from a bots file; the guide says so.
- A bot that leads work does not write the documents in `.apex/` of Plasma's checkout with the file tools: an agent that starts in that checkout does.
- The merge exception is a change of its own. It was planned as one commit of this phase's pull request (criterion C5) and became a pull request apart, #604, so that the owner could say yes or no to it alone; he said yes. ADR 0032 has the text, and 0011, 0016 and 0025 point to it.
- MCP servers of bots stay with Orca (`orca bot tools`), their one home; a bots file lists none.
- The skill list of bots is not trimmed for tokens: it costs the same either way (`research/trials.md`).
- Worktrees: sync keeps a `.worktreeinclude` line for `.claude/settings.local.json` in each project's main checkout, on Windows only, kept out of git; Orca copies the file into each new worktree before the agent starts (proven with Orca 1.4.313, `research/trials.md`). A `.worktreeinclude` that git tracks or that a person wrote is not changed without need: at most one line of Plasma's own, claimed and taken out at uninstall; one that git tracks is left alone and doctor says what line it lacks. A worktree that already exists is not touched, and a copy is not refreshed later: a worker lives for hours, and its next one has the setup.
- The bots file for this machine is a pull request of its own in the owner's private stack repository; the engine ships the type, its checks, the guide and an example with neutral names. That file lands only after this change is merged and the installed engine updated: an older engine reads it as an ordinary project, writes nothing below and stays green.
- Everything is tested in a toy world and in a scratch bots folder. The real bots folders get the setup only from the installed version, after the merge.
- What the pull request, the commits and the comments say is what the change adds, nothing about one machine.
- Not built: a pattern over folders, a list of bots that somebody keeps complete, a file per bot, a watcher for new bots, a launcher in front of claude, support for other apps now (the idea holds for them: any folder of agents can have such a file).

## Surfaces
- `security`: hooks, permission rules and the guard reach new folders.

## Approved UI
none: no screen in this phase.

## Research
- `research/claim-check.md`: each claim of this file against the code, every place that states the merge rule, and what each step of the engine does with a bots file. The planner reads it first.
- `research/trials.md`: which settings a chat loads, by the folder it starts in, and what a file written at the start gives.
- `research/council-1.md`: three guests on four shapes, what was taken and turned down.
- `research/council-2.md`: the same three on the shape that came out of the owner's answer.
- `research/context-area-map.md`: how the engine treats a project's folder, and every reader of `project_path`.
- `research/context-orca-and-claude.md`: where Orca starts each kind of chat, what it writes, what Claude Code loads.
- `research/context-decisions-history.md`: the decisions and issues that bind the area.
