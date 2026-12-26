# Council, round 1: which shape

Three guests, each alone, with the same brief: the facts of `context-*.md`, four shapes, the philosophy, no preference of ours. Asked: what is over-built, what breaks, what
would you delete. Claude Opus 5.6 and Claude Sonnet (read-only, with the engine to check against), Gemini 4 Neon high (`agy`, plan mode, from the brief alone; its first run gave nothing
because it asked for a command, the second answered). No GPT seat.

## The shapes

- **A** one bot, one project file, by hand.
- **B** one project stands for many folders (`~/.orca/bots/*`).
- **C** the common part moves to the user settings, a project holds only what differs.
- **D** Plasma sits in front of `claude` and passes `--settings`.

## What each said

| | Chose | Its strongest point |
|---|---|---|
| Opus | B without a pattern: `~/.orca/bots` is a real project with one field that says its setup goes into each child folder | `resolve_project` already finds that project from a bot's folder, and a bot with its own file already wins; only the write destination is missing |
| Sonnet | B, narrow: one trailing `/*`, expanded at load | "a bot is a project that nobody has to type"; the user settings turn every exception into an issue |
| Gemini | C, plus the fix of A | C covers any future app and the first chat, and gives the guard one home as for Antigravity |

All three: worktrees are a different problem with the same symptom (a worktree belongs to a project that exists, and lives for one chat). All three refuse D, a layer or registry of bots, anything that
knows Orca inside the engine, a watcher for new bots, and servers for bots (`orca bot tools` is their home). All three: skill trimming is not a security measure.

## Taken

- **B in Opus's form.** It is the owner's own picture ("treating another directory as the bots directory"), it adds one field and no second mechanism, and it is the only shape that can carry the write-deny rules, which
  a user-scope rule cannot (a deny cannot be lifted for the projects that are exempt).
- **Worktrees apart:** the file has to be there before the chat starts, so it goes in through `.worktreeinclude`, on Windows only.
- **cache-tax is a question of its own**, about the user settings, and needs no shape (measured: on in the user settings it reaches the first chat of a bot folder and of a worktree, and a project's own `false` wins).
- No servers, no Codex links and no system document for the bots project; that also avoids the clash on `.agents/skills`.

## Turned down, and why

- **C as the whole answer.** It was the orchestrator's own choice before the guests answered. It changes every project to help a few folders, cannot carry the deny rules, and one bad edit would stop every chat on the computer.
- **The pattern `*`.** Several readers open the project files themselves and would take it literally.
- **The guard in every folder.** It refuses ordinary work (another shell, `git config`) in folders that never asked for Plasma. Gemini called it right; Opus and Sonnet called it wrong, with code.
- **Gemini's "cut the worktree part until shown needed".** The owner has met it already.

## Claims checked

| Claim | Result |
|---|---|
| Plugin `false` in a project beats `true` in the user settings (Gemini: decisive, unproven) | held, trial with Claude Code 2.1.357 |
| `user_settings` replaces a plain key whole, so `enabledPlugins` there would drop the person's other plugins (Opus) | held, `plasma/hooks.py` `write_user_settings` |
| A hook whose script is missing blocks the call (Sonnet) | held, exit 2 |
| A worktree copy can carry secrets (all) | possible in general; no project of this setup has one in its settings today |
| `.worktreeinclude` is honoured by Orca when git ignores it, and before the agent starts (all: test first) | **not checked**; the first task of the work |
| Orca leaves a bot's `.claude/settings.local.json` alone | from its source only; **not checked** over days |
