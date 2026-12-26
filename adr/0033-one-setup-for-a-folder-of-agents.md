# One bots file gives its setup to every folder below it

Bots have a type of config of their own, `"type": "bots"`, one file for all of them, and no bot is assigned to a project. What stands in it goes into each folder directly below its path, a new bot's included: the
folders on the disk are the list, and nobody keeps one. It takes nothing from any project, and a folder with a project file of its own is left to that file (owner 2026-12-25: "Build it without the assignment").

Why: a setup goes to every folder where its agents start, and a bot's chat starts in the bot's folder, where Claude Code reads no settings of a parent. A list of bots would have to be kept complete and goes stale.

Rejected: assigning each bot to a project now (it may come later); one plain project for all bots; settings that every chat on the computer reads; adding each bot by hand.

Source: .apex/milestones/v2/phases/25-bots-in-plasma/context.md, `research/council-1.md` and `council-2.md` (pull request 603)
