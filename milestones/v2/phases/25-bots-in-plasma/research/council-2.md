# Council, round 2: the shape after the owner's answers

The same three guests, each alone: Claude Opus and Claude Sonnet (read-only, with the engine), Gemini 4 Neon high (from the brief alone). It was openly a review of our proposal: one file for bots, a `bots` map
that assigns each bot to a project, a table of what a bot takes from its project, and a line `asks` for the bot that asks first.

## What each said

| | Verdict | Its strongest point |
|---|---|---|
| Opus | holds, with cuts | the assignment may keep one meaning, "also refuses what the project refuses"; the server step would empty each bot folder's servers |
| Sonnet | not as written | `plugins_keep` is a keep list: it would switch off the bots' other plugins and their skills |
| Gemini | write to every folder, no assignment yet | "the guard's list: yes" and "protected paths: no" are the same thing, so the table contradicted itself |

All three: one file, not a file per bot and not a list in each project; no plugin choice from the project; the assignment gives little today.

## Is it the "registry of bots" that round 1 refused?

All three say: a small one. Round 1's reason was that a list has to be kept complete and goes stale. Here the folders are the list: a bot that nobody wrote down has the whole shared setup. A stale name costs that bot a few refusals and
doctor names it. The owner asked for the assignment, so what is left of it is one word per bot with one meaning.

## Taken

- `plugins` (it only adds) instead of `plugins_keep`; no common tables for a bots file; only the settings writer runs for it; doctor and uninstall look in the folders below.
- The type is said (`"type": "bots"`): with the map alone as the sign, a misspelt field would leave an ordinary project and every bot without a guard, in silence.
- The guard's own list is not taken from the project: its relative paths would point into the bot's folder. The plugin choice is not taken: in a keep list, "switched off" and "never mentioned" look the same.
- `asks` is not built (Opus, Gemini). Orca has the setting per bot, and two switches can disagree.
- "No project yet" is no warning (Opus, Gemini).

## Turned down, and why

- **No assignment (Gemini, Sonnet).** They would put the few refusals in the shared part. Checked: it does not work for all. Some projects refuse a command that the bot that leads work needs. The owner asked for it, it costs one word per bot, and he decides with their view beside it.
- **`asks` in Plasma's file (Sonnet).** It works in Claude Code (see `trials.md`), and stays the fallback if Orca's own setting does not hold.
- **"A new bot runs without a guard until somebody syncs" (Gemini).** Not so: the session-start hook that already runs in every chat writes the file, about a second after the first chat starts. That first second stays open.

## Claims checked

| Claim | Result |
|---|---|
| `plugins_keep` switches trimming on, and the common skills become the list (Opus, Sonnet) | held, `plasma/skills.py:483`, `:1302` |
| A listed plugin only adds when there is no keep list | held, `plasma/skills.py:530-545` |
| The server step sets a folder's servers to exactly the listed ones (Opus) | held, `plasma/mcp.py:1086-1092` |
| Doctor and uninstall read one settings file, at `project_path` (Opus, Sonnet) | held, `plasma/cli.py:635`, `plasma/uninstall.py:446`, `:478` |
| The guard's relative paths follow the session's folder (Opus, Sonnet) | held, `hooks/guard_tool_use.py:1270` |
| A permission key other than a list is never taken out (Opus, Sonnet) | held, `plasma/skills.py:764-766` |
| Projects rarely refuse different things (Gemini, a guess) | wrong: 8 of 21 projects have refusals of their own, of four kinds |
| Orca's own per-bot setting makes chats and automations ask | **not checked**: to be seen once on the bot itself |
