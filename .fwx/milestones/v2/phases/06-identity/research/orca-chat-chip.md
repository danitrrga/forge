# Can an Orca plugin put a chip in or beside the chat composer? (Orca 1.4.261, host API 1.10)

Read 2026-11-17. Every claim is marked (seen) or (inferred). Baseline: `orca-plugin-api.md` (Orca 1.4.258, host API 1.6).

## Answer

No. In 1.4.261 no manifest key and no host call places anything in the chat composer or anywhere inside the chat view. The composer's model and permission selectors are drawn by Orca itself from what the agent reports. The plugin point that would have come closest, `sidebarCards`, is reserved, empty, and planned for the left sidebar, not the chat. Nothing for the composer is reserved or planned either. (seen, evidence below)

## Sources used

- Typings of the running version: `/tmp/.mount_Orca.AfHhMon/resources/plugins/types/*.d.ts` and `.../plugins/declarative/*.d.ts` (the mount the running process `orca-ide` pid 801959 and the `orca` shim point at; `orca --version` printed `1.4.261`). Line 2 of `orca-host.d.ts`: "Host API 1.10 types". (seen)
- A second mount, `/tmp/.mount_Orca.AJnJODd`, holds Host API 1.9 typings; it is an older install still mounted, not what runs. Its only diff to the current typings is the `agents.list` `workspaceId` param (below). (seen; "older install" inferred)
- Plugin reference docs of this Orca, `orca skills get orca-plugin-authoring` plus `--reference references/{manifest,host-api,events,recipes,components,cli,workflow,testing}.md`, copied to a scratch dir and searched (scratch dir deleted afterwards).
- Orca's own source on disk: `/tmp/.mount_Orca.AfHhMon/resources/app.asar.unpacked/out/{shared,main,renderer}` (the manifest schema in `shared/plugins/contributions/plugin-contribution-points.js`, the renderer chunks in `renderer/assets/`).
- GitHub, read-only with `gh api` / `gh search`: releases v1.4.259 and v1.4.261, repo `stablyai/orca` issues, and `docs/reference/plugin-{manifest,host-api,authoring,declarative-ui,isolated-frames}.md` at the default branch. Firecrawl could not be used (out of credits); no web page was scraped.

## 1. Contribution points and host calls: search and result

Manifest contribution points, from the schema source `shared/plugins/contributions/plugin-contribution-points.js:19-36` (seen): `panels, commands, events, hooks, languagePacks, keybindings, vmRecipes, themes, terminalThemes, iconThemes, fonts, syntaxes, customEditors, newFiles, settings, statusBarItems`. That is 16 points. The reserved six (must be empty arrays, same file `:42-49`): `agentHarnesses, skills, mcpServers, taskSources, connections, sidebarCards`. The planned shape of `sidebarCards` there: "Declarative left-sidebar cards with fixed layouts whose values a worker updates." (seen)

Searches for chat-like terms (`chat|composer|prompt bar|input bar|toolbar|session header|badge|pill|chip|footer|inline|banner|message`), case-insensitive:
- In the typings (`plugins/types`, `plugins/declarative`): 21 hits, none an extension point. They are `message` in error types and test kit, `Badge` and `Toolbar` as components inside a plugin's own components panel, and the Document-edit "banner" of custom editors. (seen)
- In the generated references (manifest, host-api, events, recipes, components, workflow, testing, cli, skill body): hits only for `Badge`, `Toolbar` (components), "banner" (custom-editor reload), "inline" (error text). No `composer`, no `chat` key. (seen)
- In upstream `docs/reference/plugin-*.md`: no `composer`, no `native chat`, no `chat tab`; `sidebarCards` appears only as reserved/left-sidebar. (seen)
- Positive control for these searches: the same greps find `statusBarItems` in `orca-host.d.ts` (2 lines), in `references/manifest.md`, in upstream `plugin-manifest.md` (1) and `plugin-host-api.md` (2), and in the manifest schema source. (seen)

The composer itself, `renderer/assets/NativeChatComposer-BGMqQn5q.js` (786 KB): its 17 lines mentioning "plugin" are all ProseMirror editor plugins plus one CLI argument parser for `plugins`; none reads an Orca plugin contribution (seen). Positive control: the same file does contain `permissions` / `permissionOwnAll`. The renderer chunks that do read Orca plugin contributions (grep `pluginKey`) are `App`, `StatusBar`, `PluginPanel`, `EditorPanel`, `Settings`, `AutomationsPage`, the custom-editor/theme/syntax/catalog chunks and a few others; no `NativeChat*` chunk is among them (seen). The `shared/native-chat/**` files that say "plugin" mean Claude Code plugins' skills and slash commands, except `native-chat-visual-shell.js`, which only reuses the plugin-panel colour tokens for agent-written visuals (seen).
Orca's own doc of the composer (`docs/site/content/docs/agents/native-chat.mdx:49`): "Use the **model** and options pills (thought level, mode, agent-specific session options) when the agent exposes them." Those pills come from the agent, not from a contribution list. (seen)

## 2. What changed since 1.4.258 (host API 1.6 to 1.10)

Releases: v1.4.259 (2026-11-14) and v1.4.261 (2026-11-16). No v1.4.260 release exists on GitHub (seen). From the release notes plus the typings:

- Manifest: no new contribution point. Not new but missing from the 1.4.258 report: `fonts` (since 1.4.253), `commands[].replaces` (since 1.4.248). Four new capability kinds, all since 1.4.259: `workspace:create`, `automation:read`, `automation:write`, `history:read`. (seen)
- Host API 1.7 (1.4.259): `project.list`, `terminal.list`, `terminal.focus`, `terminal.close`, `workspace.list` option `includeStatus`, `workspaceListId` on `workspace.created/removed/agent.status.changed` events. (seen)
- Host API 1.8 (1.4.259): `workspace.create`, `agent.resume`, `automation.list/create/update/delete`, `sessionId` on `agent.status.changed`. (seen)
- Host API 1.9 (1.4.259): `agent.listSessions` (past agent sessions, with title, message and token counts), `project.setHidden`, task titles in `agents.list`. (seen)
- Host API 1.10 (1.4.261): `agents.list({ workspaceId })`, so one worker can read any workspace's agents instead of only the focused one; `workspace.readContext` returns null when no workspace is focused (release note PR 42762). `plugin validate` now checks literal `host.call` names against the released Orca (PR 42662). (seen)
- Unchanged: status bar items (text, one of 56 icons, one of 5 tones, tooltip, one own command, max 8), panels in the right sidebar, hooks, the 5 events, the manifest key list for the chat (none).
- None of these touches the chat surface. The release notes' chat items (composer tooltip showing model and effort, plugin-skill chips in chat, Cursor in Chat, SQLite chat store) are Orca-internal; nothing plugin-facing. (seen)

## 3. Chat and plugins: what a plugin can and cannot see

- The docs still describe `agents.list` / `agent.status.changed` as agents "in a terminal pane" (`references/events.md`, `references/host-api.md`). Issue #37615 (open, 2026-11-03, "Let plugins see native chat sessions") reports that native-chat tabs appear in neither call, and asks to add chats, model, effort, session id and cwd; no maintainer comment on it. I did not run a chat against `agents.list` to re-prove this on 1.4.261, so for 1.4.261 it is documented, not measured. (seen for docs and issue; behaviour inferred)
- For the chip's data this matters little: fwx state comes from files the worker reads, and `workspace.readContext` (focused workspace id, name, branch) plus `workspace.list` (path, project) are enough to pick the project (inferred). It matters if the chip should follow the chat the user is looking at rather than the focused workspace.
- Mods (Claude Code plugins that draw a band above the prompt, panes, status line): Orca starts the chat as an SDK session with no surface attached, so they draw nothing. Issue #37646 (open) says the same, quotes Claude Code's own docs, and says the `AbovePrompt` band needs Claude Code to expose surfaces to SDK hosts; it is filed on the Claude Code side as anthropics/claude-code#106868 (I read the claim in #37646, not that issue). Comment in #37646: since 1.4.254 native chat hides `ui_status` frames instead of showing them (reported by a user, not re-tested). (seen as issue text; not re-tested)

## 4. Public requests that already exist

- #29155 "[Feature] Statusline, recap in Chat UI?" (open, label `enhancement`, 7 comments, last 2026-11-12). Comment 2026-10-25 proposes exactly "composer slots as a plugin contribution point": named slots above, inside and below the native composer, filled by plugins with sandboxed HTML. Comment 2026-11-10 by a contributor proposes a smaller first step instead: Orca runs the user's own Claude `statusLine` command and shows its output as one line under the composer, and says "The composer-slot plugin contribution point would be a larger, separate design." Both asked `@brennanb2025`; no maintainer answer in the thread as of 2026-11-17. (seen)
- No PR for either is merged: `gh search prs` found none; 1.4.261's composer has `statusline` only as a slash-command description string (`shared/native-chat/input/commands/native-chat-slash-commands.js:62`, and one hit in the composer chunk), no status line rendering. (seen)
- #26951 (status bar items and live panel messaging) is what shipped as `statusBarItems` and `panels.post`. (inferred from the matching features)
- #43424 (open, 2026-11-17): a plugin's name and icon on mail a plugin sends into a chat. A plugin can already write into a chat (`orca orchestration send --to orca_session_id:...`), shown as "Message from an agent". Not a placement surface. (seen)

## 5. Closest surfaces today

1. Status bar item (what the plugin does now). Window-wide, at the bottom, visible whichever tab is open, including a chat. Text, one icon from the fixed 56, one of 5 tones, tooltip text, click runs one of the plugin's own commands, `visible` toggle, max 8 per plugin; the worker is kept resident when items exist, so it may poll. No HTML, no progress bar glyph beyond what fits in the text (unicode block characters in `text` are inferred to work, not tried). (seen: manifest/typings)
2. A components panel in the right sidebar (`Progress`, `Badge`, `KeyValue`, `Text` with tone). Rich, live, with `plugin.request` / `panels.post`. It sits beside the chat only while its tab is the one open in the right sidebar; only one right-sidebar tab shows at a time. Sidebar width and whether the panel can be pinned open next to the chat: not found. (seen for the mechanism; width not found)
3. Inline visual (`::orca-visual{file=...}` in an agent reply, the `orca-native-chat:orca-chat-visuals` skill). It is inside the chat, but it is one-shot HTML written by the agent into a transcript message, not a plugin surface: nothing reaches `window.orca` or the worker, and it does not update after being shown. Not a persistent chip. (seen in the 1.4.258 report and `shared/native-chat/native-chat-visual-shell.js` CSP: `connect-src 'none'`; the "not updating" part is not re-tested)
4. Terminal-backed chat is a different view; not relevant to the SDK chat the owner uses.

## 6. Feature request text (not filed)

Title: Plugin contribution point for the native chat composer row.
What: `contributes.composerItems` (declarative, like `statusBarItems`): `{id, text?, icon?, tone?, tooltip?, command?}`, drawn as a small pill in the composer row next to the model and mode pills, updated by the worker with `statusBar.update`-style `composer.update({id, ...})`, scoped to the focused chat.
Why: a plugin that tracks a workflow phase (project, phase name, progress) has only the window-bottom status bar; Claude Code mods that draw above the prompt draw nothing in an SDK chat.
Smallest API: one new manifest array, one update call, same limits as `statusBarItems` (8 items, 56 icons, 5 tones, tooltip text); plus agents of kind chat returned by `agents.list` so the worker knows which chat is focused (#37615). Related: #29155, #37615, #37646.

## Not determined

- Whether `agents.list` / `agent.status.changed` include native chat sessions in 1.4.261 (docs and #37615 say no; not measured, because measuring needs a loaded plugin).
- Whether the right-sidebar panel can stay open next to the chat while the status bar shows its summary; its width limits.
- Whether a maintainer has seen #29155's slot proposal (no maintainer comment in the thread).
- What the mounted 1.4.259 and 1.4.260 builds shipped beyond the release notes; the only host-API 1.9 evidence is the older mount's typings.
