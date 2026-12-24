# Installing claude-mem-lite on the Windows machine, without model calls

The owner's choice: install it with its automatic model calls off, once the machine has memory free. Every claim about the plugin was read in its source at the pinned commit; nothing was run yet. About ten minutes.

- Version: 6.37.1, commit `c6a43b43e9da67dc06b21acceae4f46a305e0236` of `sdsrss/claude-mem-lite`. The version used before was 6.30.1: same hooks and database schema, a weaker filter for secrets.
- Memory: one process per open session, about 100 MB each (an estimate).
- The projects' stores are already on this machine and were last written on 23 November. The install does not touch them until the first session.

## Before

1. The coordinator says the lanes are done. Close every Claude Code session but the one that installs: a session that starts between steps 3 and 4 would find the plugin without its packages, and its self-repair downloads the newest release and writes into the user settings.
2. Copy `~/.claude/settings.json` and one store (`~/.forge/data/memory-lite/forge/`) to a scratch folder.

## Install

3. Set the switches first, in `env` of `~/.claude/settings.json`, with the file tools. forge keeps keys it did not write. They go on this machine only: in the stack's `user_settings.env` they would also switch the calls off on the Linux machine, which the owner was not asked about.

   | Setting | What it stops |
   |---|---|
   | `CLAUDE_MEM_SKIP_EPISODE_LLM=1` | the call for each batch of tool calls |
   | `CLAUDE_MEM_SKIP_SUMMARY=1` | the summary after each prompt |
   | `CLAUDE_MEM_SKIP_OPTIMIZE=1` | up to 20 calls a day for each project |
   | `CLAUDE_MEM_SKIP_SAVE_ENRICH=1` | the call after each save |
   | `CLAUDE_MEM_AUTO_DEEP=0` | the call on a weak search |

   Already set by the stack: `CLAUDE_MEM_SKIP_UPDATE=1`, `MEM_NO_AUTO_ADOPT=1`, `MEM_QUIET_HOOKS=1`, `MEM_NO_ADOPT_HINT=1`, `CLAUDE_MEM_BASH_RECALL=off`, and `CLAUDE_MEM_DIR` for each project.

4. In one go, in Git Bash:

   ```sh
   claude plugin marketplace add sdsrss/claude-mem-lite@c6a43b43e9da67dc06b21acceae4f46a305e0236
   claude plugin install claude-mem-lite@sdsrss
   cd ~/.claude/plugins/cache/sdsrss/claude-mem-lite/6.37.1 && npm ci --omit=dev --ignore-scripts --no-audit --no-fund
   ls node_modules/better-sqlite3
   ```

   The marketplace's own checkout must be at that commit: `git -C ~/.claude/plugins/marketplaces/sdsrss rev-parse HEAD`.

5. `claude plugin disable claude-mem-lite@sdsrss --scope user`. The install turns it on for every folder; the nine projects that want it turn it on themselves. Check in one of them that it still loads.

## Proof

6. **No model call.** The plugin starts the model through the program that `CLAUDE_CODE_PATH` names. Make a stand-in that appends one line to a file and exits 1, and start a session of the forge project with that variable set and with `CLAUDE_MEM_DIR` on a copy of the store. Give it a prompt that edits a scratch file and runs a failing command, then a second prompt, a save and a weak search, and end the session. The stand-in's file must not exist.
   **Control:** the same session with `CLAUDE_MEM_SKIP_EPISODE_LLM` and `CLAUDE_MEM_SKIP_SUMMARY` taken out must write to that file. Without this the first result proves nothing. The stand-in keeps the control free.
   No `ANTHROPIC_API_KEY` or `OPENROUTER_API_KEY` may be set in the session: the plugin would then call the network and not the program.
7. **A memory is saved and found again.** In a session of the forge project, save a memory with an invented word through the plugin's save tool. In a second, new session, search for the word. Then delete that memory.
8. **Nothing else changed.** Compare `~/.claude/settings.json` with the copy: only the switches, the marketplace and the plugin may differ, and there is no new hook and no new MCP server for all projects. No project's `git status` changed.
9. **What it uses.** With three sessions open, read the memory of its processes in the task list, and check that they are gone after the sessions end.
10. `forge doctor` for the nine projects. Then the pull request with the session-start line may be merged: it names a missing plugin, and no plugin is missing any more.

## Undo

`claude plugin uninstall claude-mem-lite@sdsrss`, `claude plugin marketplace remove sdsrss`, and take the five switches out. The stores stay.
