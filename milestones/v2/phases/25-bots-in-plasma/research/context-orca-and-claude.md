# Orca chats and Claude Code: what loads in which folder

Read with Orca 1.4.313 installed (latest release: 1.4.322) and Claude Code 2.1.357.
Source prefixes: `orca:` is `https://github.com/stablyai/orca/blob/v1.4.313/src/`, `odoc:` is `https://orca.dev/docs/`, `cc:` is `https://code.claude.com/docs/en/`, `ccl:` is `https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md`.

## The facts that decide where a setup can go

1. Orca starts every Claude chat with the setting sources `user`, `project` and `local`, in the chat's own folder (`orca:main/claude/structured/launch/claude-discovery-options.ts:6`, `claude-structured-launch-resolution.ts`). A bot's chats start in the bot's folder, so `<bot>/.claude/settings.json` and `<bot>/.claude/settings.local.json` are the project files of those chats.
2. Claude Code reads hooks and the other `.claude/settings.json` keys from the working directory's `.claude/` "with no parent-directory fallback" (`cc:permissions`, "Where output styles, hooks, and local settings load from"). A settings file in `~/.orca/bots/` reaches no bot.
3. In a linked worktree the platform decides. On Linux and macOS `.claude/settings.local.json` is the one at the main checkout's root. On native Windows it is the worktree's own (`cc:settings`, "Where Claude Code keeps the local file in a git repository"). A new worktree has none, because the file is ignored by git.
4. Orca can copy ignored files into each new worktree (`.worktreeinclude`) and run a setup script for each new worktree. It has neither for a new bot: none was found (searched below).

## Components

### Each kind of chat

| Chat | Starts in | Agent program | Permission mode | MCP servers |
|---|---|---|---|---|
| Bot, Home chat | the bot's folder, `~/.orca/bots/<bot>/` | the bot's agent; the picker in the Home chat changes it and the bot's default (`odoc:bots`) | the bot's own setting, else Orca's chat default, which ships as Full access (`odoc:bots/security`; `orca:shared/settings/default-native-chat-settings.ts:22`) | see "MCP servers of a bot" |
| Bot, other chats | same folder | the bot's agent when the chat was opened; an existing chat keeps its agent (`odoc:bots`) | same; an open chat keeps the mode it started with, except Home chats, which follow a change on the bot's page (`orca:main/bots/bot-home-permission-sync.ts`) | same |
| Bot automation | same folder, "with its folder, memory, connectors"; a new chat for each run by default, `--runs-in chat` or `chat:<id>` continues one (`orca skills get orca-cli --reference automations`) | the bot's, or `--agent` with `--runs-in new` | same (one function opens all of them: `orca:main/bots/bot-chat-session.ts:268`) | same |
| Bot, look around | same folder | the bot's | read-only: Orca decides each tool call in a PreToolUse hook (`orca:main/claude/claude-structured-read-only-options.ts`) | its config's servers load; the hook decides the calls |
| Bot, memory tidy-up | same folder | the bot's | no tools, `strictMcpConfig`, `disableAllHooks` (same file) | none |
| Project automation | `--repo`: a new worktree for each run; `--workspace`: an existing one | `--provider` | Orca's setting for that agent | as a worker in that folder |
| Worker, `--worktree current` from a bot | the bot's folder | `--agent` | "the user's own setting for new agent tabs; there is no flag for it" (`orca orchestration worker-start --help`) | see the note below |
| Worker, `--worktree new-child` or `new-top-level` | a new git worktree, on this machine `~/orca/workspaces/<project>/<name>/` | `--agent` | same | what its agent loads in that folder, plus Orca's host list |
| Helper (Claude subagent) of any of these | the parent's current working directory; its own worktree with `isolation: worktree` (`cc:sub-agents`) | inside the parent's process | inherits the parent's permission rules | inherits the parent's MCP tools |

- Bots are told to give code work to a worker in a new worktree and never to put a checkout or a worktree inside their own folder (`orca:main/bots/bot-preamble.ts:109`, `:119`; `odoc:bots/security`, "Workers stay in their own workspace"). A folder project cannot have a new worktree: `new-child` and `new-top-level` make git worktrees only (`orca skills get orchestration --reference placement-and-remote`).
- **Note, worker in a bot's folder.** Orca finds "the bot of a chat" by the chat's workspace, `lookup.byHome(workspaceId)` (`orca:main/bots/bot-structured-session-wiring.ts:117`), and the bot's instructions the same way (`bot-preamble.ts`, `botSessionPreamble`). By that code a worker opened as a chat in the bot's folder gets the bot's instructions and tools. An agent opened in a terminal gets the host list as a non-bot (`orca:main/mcp-servers/terminal/terminal-mcp-launch.ts:97`).
- **Full access** is started as `--dangerously-skip-permissions`. The other modes set the permission mode explicitly, over the settings' `defaultMode` (`orca:main/claude/structured/launch/claude-structured-permission-options.ts`). Since Claude Code 2.1.257, `bypassPermissions` in a project or local file is ignored (`ccl:` 2.1.257).

### MCP servers of a bot

A Claude bot gets three groups:

1. **What Claude Code loads by itself in that folder**: user servers of `~/.claude.json`, the local ones under `projects["<bot folder>"].mcpServers`, the folder's `.mcp.json`, and plugins. Orca's own code lists these as "the servers Claude already loads in `cwd`" (`orca:main/bots/bot-tools-claude.ts:60`). No Orca switch turns them off: `strictMcpConfig` is set only for the tidy-up.
2. **The bot's own tools**: `<bot>/.orca/bot-tools.json`, passed at launch as extra MCP config, "never written to the owner's config" (`bot-tools-claude.ts:1`).
3. **Orca's host list**, only with "Your MCP servers" on.

**"Your MCP servers: off"** is about group 3 only. The list is the one in Orca's Settings > MCP servers, kept in Orca's data folder as `mcp-servers/.orca/bot-tools.json` (`orca:main/mcp-servers/mcp-host-list-folder.ts`), and not `~/.claude.json`. It is off by default, turning it off "revokes host server access immediately", and the bot's own tools stay (`odoc:agents/mcp-servers`, "In a repository and for bots"). Only a person can change it in Orca; the `orca` command of an agent is refused (`orca:main/runtime/rpc/methods/bots-tools-host-mcp.ts`). Every chat that is not a bot's gets the host list without a switch, filtered by agent and by workspace (`orca:main/mcp-servers/session-mcp-launch.ts:83`). With the same name, the agent's own server wins over the host list's (`claude-structured-launch-resolution.ts`, `deliverHostMcpServers`).

`orca bot tools --bot <bot>` prints groups 2 and 3, and from group 1 the user servers and the plugins enabled in the user settings (`readClaudeInheritedTools`, `bot-tools-claude.ts`). It does not print local servers or `.mcp.json`.

**Shape of `bot-tools.json`** (keys only):

```
{ "servers": [ { "name", "command", "args": [], "env"? }
             | { "name", "url", "transport"?, "headers"?, "credential"? } ] }
```

`credential` is the id of a saved value kept outside the bot's folder (`orca:shared/bot-tools.ts`). A change to the file is picked up at the chat's next turn (`session-mcp-launch.ts`, `sessionLaunchToolsChanged`).

### Files in a bot's folder

| File | Who writes it, and when |
|---|---|
| `AGENTS.md`, `CLAUDE.md`, `bot.json` | Orca, "rewrites them whenever they differ": when the bot is created, and when its record is saved (name, agent, picture, Home chat) (`orca:main/bots/bot-home.ts:138-209`, `bot-controller.ts`, `bot-controller-store.ts`, `bot-avatar-revision.ts`). `CLAUDE.md` is the one line `@AGENTS.md`; the text of `AGENTS.md` is fixed |
| `SOUL.md`, `MEMORY.md` | Orca, only when missing. After that the bot, the owner and the nightly tidy-up |
| `memory/` | the folder by Orca, the content by the bot |
| `skills/`, and the links `.claude/skills` and `.agents/skills` to it | checked at each chat start (`bot-own-skills.ts`, `bot-own-skills-turn-sync.ts`). A `.claude/skills` that already holds real files gets one link per skill instead. For Antigravity on Windows `.agents/skills` holds copies |
| `.orca/bot-tools.json` | `orca bot tools add` and `rm`, or Bot settings > Tools |
| `.claude/settings.json`, `.claude/settings.local.json` | **not Orca**: a search for `.claude/settings` in `orca:main/bots/` matched nothing. Claude Code writes the local one itself for a standing approval (`cc:settings`) |

- `bot.json` keys: `id`, `name`, `agent`, `avatar`, `members`, optional picture keys, `skillProjects`. The permission mode, `hostMcpServers` and `projectId` are in Orca's own record, not in the folder (`orca:shared/bots/bot-record-schemas.ts:179-233`).
- Renaming a bot does not rename its folder (seen on this machine; `bot-controller.ts` updates only the workspace's name). A taken name gets `-2` (`bot-home-workspace.ts`, `reserveFolder`).
- Group chats have a folder too, `~/.orca/bots/group-<name>/`, without a `bot.json` (`bot-home-workspace.ts`).

### A bot tied to a project

Orca has two links between a bot and a project. Neither changes the folder the chat starts in, and none of the code read passes the project's `.claude/settings*.json`:

- `skillProjects`: the project's `.agents/skills` and `.claude/skills` are linked into one folder per bot in Orca's data, passed to Claude as an additional directory that "holds no project settings, plugins or commands" (`orca:main/bots/bot-skill-projects.ts`, `claude-discovery-options.ts`).
- `projectId` (a bound project): adds its skills, its environment variables, a "Bound Project" block in the instructions, and uses the project's workspace key to filter Orca's host list (`orca:main/bots/bot-project-session-context.ts`, `bot-project-runtime-env.ts`).

### What Orca runs or copies for a new worktree

| Mechanism | Where it is set | What it does |
|---|---|---|
| Setup script | `scripts.setup` in the repository's `orca.yaml` (read from the **new worktree**), or a local script in Settings > Repository | Runs once per new worktree, in a Setup terminal, with `ORCA_ROOT_PATH` (main checkout) and `ORCA_WORKTREE_PATH`. `.cmd` syntax on native Windows, Bash elsewhere. A script from `orca.yaml` goes through Orca's command approval; a local one does not |
| `setupAgentStartupPolicy: wait-for-setup` | `orca.yaml` or the repository's settings | The agent starts only after setup succeeds. Without it, setup runs beside the agent (`worker-start --help`) |
| `.worktreeinclude` | root of the **main checkout** | Copies the listed files that exist and are ignored by git. One path per line; an existing destination is kept; at most 2 GiB |
| `worktree.sharedDirectories` | `orca.yaml` of the main checkout | Links ignored directories (a junction on Windows): an edit changes the main checkout's |
| Worktree Shared Paths | Settings > Repository, personal (`symlinkPaths` on the repository's record) | Links files or directories; APFS clone on macOS |

Source: `odoc:model/orca-yaml`. Notes:

- Worker starts run setup unless the project turns it off; "current and existing worktrees never rerun setup" (`worker-start --help`). An automation with no saved choice **skips** setup (`automations create --help`).
- Copies and links are made while the worktree is created, apart from setup (`orca:main/runtime/workspaces/creation/runtime-local-worktree-materialization.ts:219-272`).
- Patterns in `.worktreeinclude` came with Orca 1.4.322 (release notes, pull request 78925). 1.4.313 was released before them; the current docs describe patterns.
- Folder workspaces, a bot's folder included, "do not create a Git checkout or run these copy/share steps" (`odoc:model/orca-yaml`).
- Orca records folder trust in Claude's config, for the folder and for its git root (`orca:main/agent-launch/trust/execution-host-workspace-trust.ts`).
- With several Claude accounts, Orca starts Claude with that account's `CLAUDE_CONFIG_DIR` and copies the shared part of the global config into it (`claude-structured-launch-resolution.ts`; `orca:main/claude-accounts/profiles/setup/claude-profile-provisioning.ts`).
- On this machine none of the 14 registered projects has a setup script in Orca's settings (`orca repo list --json`, counted), and plasma's checkout has no `orca.yaml` and no `.worktreeinclude`.

### Claude Code: which files, by folder

User settings (`~/.claude/settings.json`) and managed settings apply in every row.

| Session starts in | `.claude/settings.json` | `.claude/settings.local.json` | MCP |
|---|---|---|---|
| (a) a plain folder, no git | that folder's | that folder's | `projects["<folder>"]` in `~/.claude.json`, and its `.mcp.json` |
| (b) a subfolder of a repository | **the subfolder's only**, never the root's | Linux and macOS: the repository root's, plus one left in the subfolder. Windows: the subfolder's | a local server is held by the entry of the repository root (`ccl:` 2.1.311) |
| (c) a linked worktree | the worktree's own, so the committed version | Linux and macOS: the **main checkout's root**, plus one in the starting folder. Windows: the **worktree's own** | Windows, since 2.1.339: "the main checkout's trust, auto memory and MCP servers" |

Sources: `cc:settings` ("Where Claude Code keeps the local file in a git repository"), `cc:permissions` (section named above), `cc:worktrees` ("What worktrees share with the main checkout"). The root rule has other exceptions: outside git, when the repository root is the home folder, and when the root, `.git` or `.claude` is not owned by the user.

**Did it change between 2.1.280 and 2.1.357?** The move to the repository root came earlier, in 2.1.211. A search of the changelog for `settings.local`, `worktree`, `main checkout` and `repository root` found no entry in that range that changes where the file is read. Related entries in the range:

- 2.1.325: `-p` and SDK runs in a worktree mounted into a container apply the local file's allow rules only once the folder is trusted.
- 2.1.339: Windows worktrees use the main checkout's trust, memory and MCP servers; "servers you added in a worktree must be added again".
- 2.1.347: with `CLAUDE_CONFIG_DIR` set, the instructions of `~/.claude` stop loading.
- 2.1.349: a project's `enabledPlugins` no longer loads plugins that are not installed, when its `extraKnownMarketplaces` are set up. Skills load from trusted `additionalDirectories` of the local file.

**What does look at parent folders**: `CLAUDE.md` in every folder above (`cc:memory`), and skills, agents and commands up to the repository root, or up to the worktree's root in a worktree (`cc:skills`, `cc:sub-agents`). If a worktree has no `.claude/skills`, the main checkout's are used (2.1.277).

**Plugins in a worktree**: one installed at project scope from the main checkout loads "when the worktree's `.claude/settings.json` file enables them" (`cc:worktrees`).

### Claude Code: other ways to give settings

| Way | Applies by folder? |
|---|---|
| `claude --settings <file or JSON>` | By launch: one session, above the user, project and local files, below managed (`cc:settings`) |
| `CLAUDE_CONFIG_DIR` | By launch: moves settings, history and plugins. Ignored in project and local settings (`cc:env-vars`) |
| Managed settings: `/etc/claude-code/`, `/Library/Application Support/ClaudeCode/`, `C:\Program Files\ClaudeCode\`, each with `managed-settings.d/*.json` merged in | No, the whole machine (`cc:managed-settings`) |
| Conditional user settings | None found: `cc:settings` and `cc:managed-settings` were read for a key that applies by path. A permission rule can name a path; a hook gets `cwd` in its input (`cc:worktrees`) |
| `.worktreeinclude` | Claude Code reads the same file, with `.gitignore` syntax, but only for worktrees **it** creates (`cc:worktrees`) |
| `WorktreeCreate` hook | Replaces how Claude Code creates a worktree; `.worktreeinclude` is then not processed (`cc:worktrees`) |

**Reload in a running session** (`cc:settings`, "When edits take effect"):

- Applied without a restart: most keys, `permissions` and `hooks` included, in user, project, local and managed files. A project settings file created during the session loads too, even when `.claude/` is new.
- Read only at start: `model`, `effortLevel`, `modelSettings`, some managed keys.
- Plugins: a change made outside the `/plugin` panel needs `/reload-plugins` or a new session (`cc:plugins/loading`). Since 2.1.339 open sessions load newly installed plugins on their own.
- `skillOverrides`: not in the list of start-only keys, and its own entry says nothing about timing.

### Other apps with a folder of agents

`orca bot import sources` names OpenClaw, Hermes and OpenBot.

- **OpenClaw**: `~/.openclaw/workspace`, or `workspace-<agent>` beside it, is the agent's default working directory (https://docs.openclaw.ai/concepts/agent-workspace). It can run turns through Claude Code, but on its managed turns "Claude settings, instruction files, auto-memory, hooks, plugins ... are excluded" (https://docs.openclaw.ai/gateway/cli-backends).
- **Hermes**: `~/.hermes`, and `~/.hermes/profiles/<name>/` for each further agent (`orca skills get orca-cli --reference bot-import`). It runs its own agent loop, not Claude Code (https://hermesagent.com/docs/developer-guide/architecture).
- **OpenBot**: `~/OpenBot/Agents/<id>/`, with `AGENTS.md` or `CLAUDE.md` and `.claude/skills/` (same Orca reference). It runs the installed Codex or Claude Code, and each agent has its own workspace (https://github.com/nightly-labs/openbot, README).

## Flow

1. **A bot is created.** Orca reserves `~/.orca/bots/<name>/`, writes the files above and registers it as a folder workspace (`bot-home-workspace.ts`, `makeBotsHome`). No user script runs in the code read.
2. **A bot's chat starts** (Home, other or automation). Orca syncs the skill links, reads `bot-tools.json`, adds the host list if the switch is on, and starts Claude in the bot's folder with the three setting sources, the permission mode and the extra MCP servers. Claude then reads the user settings, `<bot>/.claude/settings*.json`, `~/.claude.json` and `CLAUDE.md`.
3. **The bot starts a worker for code.** Orca creates the worktree, links and copies the ignored files, starts setup (beside the agent, or before it with `wait-for-setup`) and starts the agent in the worktree.
4. **The worker starts helpers.** They run inside its Claude process, in its folder, with its rules and servers.

## Files read

- Orca commands: `orca skills get orca-cli --reference bots | automations | bot-import`, `orca skills get orchestration` and its references `placement-and-remote` and `low-level-topology`; `--help` of `bot`, `bot tools`, `bot tools add`, `bot create`, `bot import sources`, `worktree`, `worktree create`, `repo`, `repo set`, `repo show`, `orchestration worker-start`, `automations create`, `vm`; `orca bot list`, `orca bot tools`, `orca repo list`, `orca worktree list` (shapes and counts only).
- Orca docs: `bots`, `bots/security`, `bots/import`, `model/worktrees`, `model/orca-yaml`, `agents/mcp-servers`, `agents/hooks-memory`, `cli/orchestration` (the last two filtered by keyword), and the notes of the last 40 releases, filtered by keyword.
- Orca source at v1.4.313: the files cited above.
- Bots' folders on this machine: names of files, `CLAUDE.md`, `AGENTS.md`, and the keys of `bot.json` and `bot-tools.json`.
- Claude Code docs: `settings` and `worktrees` whole; `permissions`, `managed-settings`, `mcp`, `skills`, `memory`, `sub-agents`, `plugins/loading`, `settings-reference`, `env-vars` filtered by keyword; the changelog, filtered by keyword.
- OpenClaw, Hermes and OpenBot pages named above, filtered by keyword.

## Limits

- **In**: a folder's `.claude/settings.json`, `.claude/settings.local.json`, `.mcp.json`; `~/.claude.json` by folder; `orca.yaml` and `.worktreeinclude` of a repository; Orca's settings per repository and per bot.
- **Out**: Orca rewrites `AGENTS.md`, `CLAUDE.md` and `bot.json` of a bot, so nothing added to them lasts.
- Orca on this machine is a Windows app. A bot or project on a WSL or Linux host follows the Linux row of the Claude Code table.

## Unproven

- Nothing was run to confirm which settings file a session loads. The table by folder comes from the docs and the changelog. The Windows exception matters most here and can be checked with `/status` in a worktree.
- MCP servers of a linked worktree on Linux and macOS: the 2.1.339 entry speaks of Windows (and of VS Code); no page read states the rule for the other platforms.
- Whether a worker in a bot's own folder really gets the bot's tools and instructions: read in the code, not seen running.
- Whether `skillOverrides` and `enabledPlugins` edited by hand in a local file reach a running session.
- Plugins enabled only in `settings.local.json`, in a worktree on Windows: the docs name only the worktree's `.claude/settings.json`.
- "No setup step for a new bot" rests on reading `bot-home.ts` and `bot-home-workspace.ts` and on the docs. Orca plugins, which can react to workspace events, were not looked at.
- OpenBot: that Claude Code's working directory is the agent's folder is not stated on the page read.
- The import reference (`~/.hermes`, `~/OpenBot/Agents`) describes those apps from Orca's side; neither app was installed or opened.
