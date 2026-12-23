# Four measurements for the fwx visual layer

Measured 2026-11-14, read-only. Orca 1.4.258, Claude Code 2.1.322, ponytail 5.3.2. Nothing was modified, no session was started, nothing under `credentials/` or any token was read. `NOT RUN` marks what was not checked live.

## 1. Orca's own chat agent

**Answer.** The AI chat and the `--plugin-dir ...orca-agent-view` processes are two different things.

- The AI chat is an SDK-style stream-json session (this very session). It loads the user's plugins and mods. Anything drawn (AbovePrompt, status, toast) is expected to be invisible there, because the surface is null. That expectation comes from the typings and was not run live.
- `orca-agent-view` is loaded only by plain `claude` processes in Orca terminal panes. Those are ordinary terminal sessions with `surface: 'terminal'`.

**Evidence.**
- The chat process (pid 106058, `ps`/`/proc/106058/cmdline`):
  `claude --output-format stream-json --input-format stream-json ... --setting-sources=user,project,local --add-dir=.../agent-session-attachments --add-dir=.../chat-scratch/<id> --plugin-dir=/tmp/.mount_Orca.ALnIalh/resources/native-chat-visuals --dangerously-skip-permissions --settings {"fastMode":false}`.
  - Env names (`/proc/106058/environ`, names only): `CLAUDE_CODE_ENTRYPOINT=orca`, `CLAUDE_AGENT_SDK_VERSION=0.3.318`, `ORCA_STRUCTURED_SESSION=1`, `ORCA_CHAT_SCRATCH_DIR`.
  - Its only `--plugin-dir` is `native-chat-visuals` (`.claude-plugin/plugin.json`: name `orca-native-chat`; only a skill, no hooks). It does not get `orca-agent-view`.
- Terminal-pane processes: pids 368277, 2863171, 3594009, `claude --plugin-dir ~/.config/orca/claude-agent-view/d533031cfe078329e8cb/orca-agent-view [--resume ...]`. Their env has `TERM_PROGRAM=Orca` and `ORCA_TERMINAL_HANDLE`, and no `CLAUDE_CODE_ENTRYPOINT`.
  - Plugin v0.2.0, `hooks/register.js`: the AbovePrompt hook acts only when `event.surface === 'terminal'` (line 60); `session.start` returns unless `event.isInteractive && event.surface === 'terminal'` and `ORCA_PANE_KEY` is set (line 76). It posts to Orca's loopback endpoint (line 23). It draws nothing itself.
- The chat loads user mods because `--setting-sources=user,project,local` reads the project's `enabledPlugins`. `~/dev/Projects/forge/.claude/settings.local.json` has `ponytail@ponytail`, `cache-tax@cache-tax`, `fwx@fwx`, `claude-mem-lite@sdsrss`, `tex-display`, `context7` set to true.
- ponytail ran in the chat, with a control. Transcript `~/.claude/projects/-home-danitrrga-dev-Projects-forge/cf9c1ca5-916f-4620-a633-f8324ea740f2.jsonl`:
  - The last Orca-entrypoint turn ended (`end_turn`) at 12:41:39.546Z.
  - `~/.config/ponytail/band/forge.csv` was rewritten at 12:41:39.87Z (`stat`: 13:41:39.870 local), 330 ms later, with the row of this session (`cf9c1ca5-...,31.80,32,...`).
  - Only ponytail's `turn.complete` hook writes that file (`hooks/band/register.tsx:282,147`).
  - Control: before this resume the same session was `entrypoint: cli`; 5 prompts have `entrypoint: orca` and 27 `cli`, and the row's `turns` is 32, so the Orca turns are counted in a row that was written after an Orca turn.
- Skills and MCP of the plugins in this chat's own listing: `ponytail:*`, `fwx:*`, `claude-mem-lite:*`, the `plugin-authoring` MCP server.
- cache-tax: loaded, weaker proof. The transcript has the engine notice `cache-tax: its classic.SessionStart hook was skipped` at the Orca resume (row at 12:30:06Z, `entrypoint: orca`; it also appears at the `cli` start). No notice is logged at the 13:30 restart of the process. Its store file `~/.claude/plugins/store/cache-tax_cache-tax-3c652ec63c97.json` has no key for this session (it writes keys only on keepwarm or a refused cold send), so there is no effect to point at.
- `e.surface` a mod sees: `SessionStartInput.surface` is "null for a `-p` run or the SDK, which draw nowhere yet" (`/tmp/claude-1000/bundled-skills/2.1.322/<hash>/plugin-authoring/types/claude-code.d.ts:12794-12797`, `<hash>` = `df1785ceaa3a4ffa63816a91f7f43ad2`); `$.session.surfaces()` is "Empty in a plain -p run" (`:2967`); `isInteractive` false for the SDK (`:12798-12802`). Valid surfaces are `terminal`, `desktop`, `mobile`, `vscode` (`:4060-4126`). Orca's bundle (`out/main/index.js`) contains no `session.attach` registration, so Orca does not attach as a surface.

**NOT RUN: what is drawn in Orca's chat UI.** Nothing was drawn or looked at. The live check below needs the coordinator, because it writes a mod under `~/.claude/dev-mods/`:
1. In the Orca chat (it runs with `--dangerously-skip-permissions`, so the first mod write turns hot-reload on), ask the agent to write a mod with `turn.complete` that does `$.fs.write('/tmp/probe-orca.json', JSON.stringify({surfaces: await $.session.surfaces(), cost: (await $.session.usage()).cost}))`, `$.ui.status('PROBE status')` and `$.ui.toast('PROBE toast', {timeoutMs: 20000})`.
2. Send one more message. Read `/tmp/probe-orca.json` (expected `surfaces: []`) and take a screenshot of the chat during the 20 s to see whether either string appears.

## 2. Claude Code desktop app: do `$.ui.status` and `$.ui.toast` draw?

**NOT RUN.** The desktop app is installed (`pacman -Qi claude-desktop`: 4.29.0-1; `/usr/bin/claude-desktop`) and has been used (`~/.config/Claude/` exists; one desktop-origin transcript, `-home-danitrrga-dev-Projects-project-L/9b3d93d3-6227-4a02-8174-a37a0f576802.jsonl`, 2026-11-05, 246 rows with `entrypoint: claude-desktop`, no mod output in it). It is not running now (`hyprctl clients -j`: no Claude class). I did not launch it: driving the Code tab means starting a session in the user's logged-in account. The typings and docs do not say per surface (`d.ts:2503`, `:2550`), and the `desktop` element table is the only per-surface statement.

Manual check, in a Code-tab session of the desktop app:
1. Ask Claude in that session: "write a mod with the plugin-authoring skill: on `turn.complete`, `$.fs.write('/tmp/probe-desktop.json', JSON.stringify({s: await $.session.surfaces()}))`, `$.ui.status('PROBE status')`, `$.ui.toast('PROBE toast', {timeoutMs: 20000})`, then `return next(e)`". Accept "Turn on the mods Claude writes in this session?".
2. Send one more message. `/tmp/probe-desktop.json` proves the hook ran and names the surface (expected `["desktop"]`).
3. Look for "PROBE status" under the prompt and "PROBE toast" over the transcript's top right corner. Either one missing means that call does not draw in the desktop app.

## 3. Session cost source

**Answer.** The band's figures come from `$.session.usage()` and `turn.complete`. A mod of our own can read the same numbers every turn and write them to a file. Ponytail already writes such a file, per project.

**Footer decoded** (`~/.claude/plugins/cache/ponytail/ponytail/5.3.2/hooks/band/register.tsx`, `AbovePrompt` hook at line 339, compact row at 374-399):
- `off` is the level button (`● ${b.level}`).
- `$13.97` is `b.spent` = `usage.cost?.usd` from `$.session.usage()` (`register.tsx:290,323`), documented as "what the session has cost so far, as /cost totals it" (`d.ts:12844`), type `SessionCost = {usd}` (`d.ts:12037`). The plain call "costs nothing" (`d.ts:2985`).
- `last $0.28` is the difference between this and the previous `usage.cost.usd`, kept in `turnCosts` (`register.tsx:315-325`; a lower value means the engine restarted its ledger, then the value itself is the turn).
- `25m` is the sum of `e.durationMs` of `turn.complete` (`register.tsx:327`).
- **`60% reuse` is code reuse, not prompt-cache reuse.** It is `reused / (reused + created)` of function definitions in the added lines of Edit and Write calls, found by `git grep` (`register.tsx:264-272,348`; `metrics.ts:299-300`; shown only from 3 definitions). Decision D144 says "reutilización" (reuse) next to cost: if cache reuse is meant, the band does not carry it. The cache numbers are in `turn.complete` `e.usage` (`TurnUsage`, with `cache_read_input_tokens`, `d.ts:6882`) and in cache-tax, and ponytail only accumulates them (`addTokens`, `register.tsx:326`) into the details view.
- `5 duplicate?` is `b.dupes.length`; `Review/Audit/Board/Details` are buttons.

**Can our own mod read it each turn.** Yes, with the same two calls ponytail uses and no more: `on('turn.complete', ...)` then `await $.session.usage()` (`{startedAt, context, rateLimits, cost?}`) and `e.usage` for tokens (skip `e.agentId !== undefined`, as `register.tsx:283` does). It writes with `$.fs.write(file, text)`, which ponytail uses outside the project for its ledger (`register.tsx:147`), and the hook runs in the Orca chat too (fact 1). Caveats:
- `cost` is optional, "absent only where the host keeps no cost ledger" (`d.ts:12844`). Whether the Orca SDK session fills it was not checked, so the first file the mod writes should record `cost?.usd ?? null`; the probe in fact 1 reads it.
- `turn.complete` of an aborted or errored turn has no `usage`.

**No mod needed for a first version.** `~/.config/ponytail/band/<project>.csv` already holds per session, rewritten every turn (`register.tsx:147`; `forge.csv` was written 13:41 today): `key,started,project,name,cost_usd,turns,agent_minutes,tokens_total,tokens_output,reuse_pct,reused,new,callers_open,tests,level,model` (`metrics.ts:280`). It has no last-turn cost and no cache split, and it exists only for projects where `ponytail@ponytail` is enabled (it is `false` in the user-scope `~/.claude/settings.json`, `true` in forge's project file).

## 4. Orca plugin worker environment

**Answer.** `fwx` is on the PATH the worker gets, so a bare `fwx` runs. The worker's working directory is `$HOME`, so `fwx` commands that depend on the project directory do not find the project there. The worker should read a file the mod or `fwx` writes, and call `fwx` only by absolute path with an explicit `cwd`.

**Evidence.**
- Worker spawn, Orca bundle `out/main/index.js` (inside `/tmp/.mount_Orca.ALnIalh/resources/app.asar`, read with a throwaway script that only read it): `Fn.fork(i, [], {env: lli(), execArgv: [], serialization: 'advanced', stdio: [...]})`. `lli(e = process.env)` copies only `PATH, HOME, USERPROFILE, LANG, LC_ALL, LC_CTYPE, TZ, TMPDIR, TEMP, TMP` plus Windows names and sets `ELECTRON_RUN_AS_NODE=1`. So the worker's `PATH` is Orca's own `process.env.PATH`, unchanged. Timeouts from the same code: ready 10 s (`readyTimeoutMs ?? 1e4`), invoke 30 s, event 300 s. The research note listed the ready timeout as not found: it is 10 s.
- Orca's main process (pid 22478, started 13:21): `/proc/22478/environ` is not readable by the user, so its PATH was read from two of its direct child processes that inherit it (pid 23317 `session-scanner-service-entry.js`, pid 23660 `parcel-watcher-process-entry.js`; both `ppid 22478`). Both have `~/.local/bin` (entry 45), `~/.local/share/mise/shims`, `/usr/local/bin`, and the AppImage mount `/tmp/.mount_Orca.ALnIalh` on their PATH. This assumes Orca does not alter the env it hands those children. Orca's cwd: `readlink /proc/22478/cwd` = `~`, so the worker's cwd is `$HOME`.
- `command -v fwx` = `~/.local/bin/fwx`, a symlink to `~/dev/Projects/forge/plugins/fwx/bin/fwx` (`readlink`), shebang `#!/usr/bin/env python3`, and `python3` resolves in that PATH to `~/.local/share/mise/installs/python/3.15.1/bin/python3`.
- Control with the scrubbed environment: `cd / && env -i PATH=<PATH of pid 23317> HOME=~ LANG=en_GB.UTF-8 TMPDIR=/tmp sh -c 'command -v fwx; fwx --help'` printed `~/.local/bin/fwx` and the usage text, exit 0. `fwx session --json` with the same env from `~/dev/Projects/forge` printed the JSON, and from `/` (no project) exited 2.
- NOT RUN: a real worker calling `fwx`. No worker of ours exists (`~/.config/orca/plugins/` holds `stablyai.orca-excalidraw` and the lock file), so this section rests on Orca's code and processes. The check is `child_process.execFileSync('fwx', ['--help'])` in a worker with `orca.log`, read with `orca plugin logs <key>`).
