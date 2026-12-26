# Trials: which settings a real Claude Code loads, by where the chat starts

Claude Code 2.1.357 on native Windows, headless (`claude -p`), in a toy home (`CLAUDE_CONFIG_DIR`) against a fake model on localhost. The settings file held two hooks, an
environment value, a skill switched off and a plugin. What a hook logged and what the request to the model contained say what was loaded.

## 1. Where the file has to be

| The chat starts in | The project's local settings load |
|---|---|
| the main checkout | yes (control) |
| a subfolder of it | no |
| a linked worktree, outside or inside the checkout | no |
| a linked worktree with its own copy of the file | yes |
| a folder whose parent has the settings (`bots/<bot>`, file in `bots/`) | no |
| a plain folder with its own file | yes |
| a worktree, started with `--settings <the main checkout's file>` | yes |

On Linux and macOS a worktree reads the main checkout's file, by Claude Code's documentation (settings page, "Where Claude Code keeps the local file in a git repository"); not run here.
`durable/config-architecture.md` says so without naming the system.

## 2. A file written while the chat starts

A SessionStart hook in the user settings wrote the file (a bot folder and a worktree, the same result in both):

| | the chat that is starting | the next chat in that folder |
|---|---|---|
| hooks, environment | from about one second later (the first of three tool calls ran without the hook) | yes |
| plugins, skills switched off | no | yes |

## 3. On in the user settings

A plugin and a hook in the user settings are there in the first chat of a bot folder and of a worktree. A project whose own file says `false` for the plugin does not get it.

## 4. The skill list

Read from real transcripts, sizes only: the list a chat loads is about 30,000 characters (some 7,400 tokens) with 83 skills and with 180. So trimming a bot's skills saves no
tokens; what changes is how much of each description is left.

## Not run

`/reload-plugins` in an open chat, Linux and macOS.

## Can one bot be made to ask, and can a project's rules be lent to a bot?

Claude Code 2.1.357, Windows, toy home, a fake model that asks for one command that writes a file. Each chat was started with full access, once as a mode and once with `--dangerously-skip-permissions`.

| In the folder's `settings.local.json` | The command |
|---|---|
| nothing (control) | ran |
| `permissions.defaultMode: "default"` | ran |
| `permissions.disableBypassPermissionsMode: "disable"` | did not run: the chat starts, and asks |
| an `ask` rule for it | did not run |
| a `deny` rule for it | did not run |

| The other folder, with a `CLAUDE.md` and a skill | Its rules | Its skill |
|---|---|---|
| in `permissions.additionalDirectories` | not loaded | not loaded |
| the same, with `CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD=1` | not loaded | not loaded |
| `--add-dir` (control) | not loaded | loaded |
| `--add-dir`, with that variable (control) | loaded | loaded |

The documentation agrees: outside a git repository a listed folder's skills load only through `--add-dir`. A bot's folder is no repository, so a project's instructions cannot be lent to a bot by settings.
How Orca treats the question in a chat with full access: the next section but one.

## Does Orca put the settings file in a new worktree before the agent starts?

Yes. Orca 1.4.313, Windows, a throwaway repository. Its main checkout held `.claude/settings.local.json` and a `.worktreeinclude` with that one line, both kept out of git by `.git/info/exclude`.
`orca worktree create --agent claude --prompt ...` made the worktree with the file in it, and the hooks in it ran for `SessionStart`, `UserPromptSubmit` and `PreToolUse` of the very first chat, with the file's `env` set. `git status` in the worktree
stayed clean.

## Does a chat that goes on for ever get the plugin?

Yes, when it is started again. A chat was opened in a folder with no settings, the file was written, and the same chat was resumed (`--continue`): the file's hooks and the plugin's own hooks ran. The marketplace has to be registered
beforehand (`claude plugin marketplace add`); without that no chat loads the plugin, the control included.

## Dangerous commands in a full-access chat of Orca: ask or refuse?

Orca 1.4.313, Claude Code 2.1.357, Windows, a throwaway repository with the list in its settings file, three commands: make a folder, make a file, `rm -rf` the folder.

| Where | `ask` rule | `deny` rule |
|---|---|---|
| a chat (Orca's own chat view, full access) | **the folder was deleted, nobody was asked** | refused, the other two ran, the agent said so |
| an automation of a project (it runs in a terminal) | it waits for an answer, and Orca lists it as "waiting on a permission prompt"; it waited three minutes, until somebody said yes, and then ran it | not run |

So the first trial above, with `claude -p`, does not hold for Orca's chats: there the question goes to Orca, which says yes for a full-access chat.

What a list of 24 `deny` rules stops, tried with 45 commands in a toy home:

- **Stopped:** `rm` with `-r` in any order or place (`-rf`, `-fr`, `-r -f`, `-R`, `--recursive`, after `&&`, `;`, `xargs`, `/bin/rm`, in `$( )`, in `bash -c '...'`), `find -delete`; `git push` with `--force`, `-f`, `--force-with-lease` or `+branch`; `git reset --hard`; `git clean -f`;
  the same three with `git -C folder`; `curl` or `wget` into `bash` or `sh`, `bash <(curl ...)`; `mkfs`, `format`, `diskpart`.
- **The rest:** a list of words stops accidents, not every way to do the same. What it does not see is noted beside the list itself.
- **Let through, as it should:** `rm` of one file, a plain push, `git status`, `git clean -n`, a script of one's own, a commit message with `-f` in it.
