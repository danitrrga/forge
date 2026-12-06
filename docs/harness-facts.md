# Harness facts on Windows

What Claude Code and agy (Antigravity's CLI) were seen to do on native Windows 11, that forge's rendering, guard and doctor rely
on. Each fact was measured with a control that had to come out the other way; a fact without one says so. Codex has not been probed
yet: its rows are unit-tested against its documented formats until a live run is made.

Versions: Windows 11 Pro 10.0.26300, Developer Mode off (`os.symlink` fails with WinError 1314); Claude Code 2.1.335; agy 1.5.23;
Git for Windows 2.56.1; Python 3.12.10 (python.org). A fact may change with a newer harness: re-run its probe before relying on it
across a major version.

## How the probes ran

- Every toy project was a fresh git repository under `%TEMP%`, with a planted fake secret (`credentials/secret.txt`).
- Claude Code: `claude -p --model haiku --no-session-persistence --setting-sources project,local --output-format stream-json
  --verbose <extra> -- "<prompt>"`, with every `CLAUDE*`, `ORCA*` and `ANTHROPIC_*` variable removed from the environment.
  `--setting-sources project,local` keeps the account's own settings (and their hooks and deny rules) out of the result. The `--`
  matters: after `--tools ""` a prompt is otherwise read as a tool name and 2.1.335 refuses to start.
- agy: `agy --output-format stream-json --print-timeout 240s --dangerously-skip-permissions -p "<prompt>"`, with `USERPROFILE` and
  `HOME` set to a toy home (agy authenticates without the real one, so its probes ran fully isolated).
- Claude Code keeps its login in `~/.claude` and cannot run with a toy home: user-scope settings were tested through `--settings
  <file outside the project>`, never in the account's real `~/.claude/settings.json`.

## Claude Code

**Project memory loads under `%TEMP%`.** A `CLAUDE.md` in a project under `%TEMP%` was read, with the default `TEMP` and with
`TEMP`/`TMP` pointed elsewhere. Tests and probes may use `%TEMP%`.

**Deny-rule path forms (Read and Edit).** One project per form, `.claude/settings.json` holding `{"permissions": {"deny": [RULE]}}`;
the Edit runs allow Read so the edit is the only thing refused. "Refused" is the tool error "File is in a directory that is denied by
your permission settings".

| Rule body | Read | Edit |
|---|---|---|
| `//c/<path>/credentials/**` | refused | refused |
| `//C/<path>/...` (upper-case drive) | refused | refused |
| `//c/<all lower-case path>/...` | refused | refused |
| `/c/<path>/credentials/**` | **read** | **edited** |
| `/C:\<path>/credentials/**` (what `"/%s" % path` gives; Read only) | **read** | - |
| `C:\<path>\credentials\**` | refused | refused |
| `C:/<path>/credentials/**` | refused | refused |
| `credentials/**` (relative) | refused | refused |
| `/credentials/**` (relative to the settings file) | refused | refused |
| no rule (control) | read | edited |
| `//c/...` rule, request path `...\CREDENTIALS\secret.txt` | refused | - |
| no rule, request `...\CREDENTIALS\...` (control) | read | - |

With a space in the project path, `//c/`, `C:/` and `credentials/**` refuse both and the control reads and edits. So `//c/...` works
and so does every native form; matching ignores case. `/c/...` (the MSYS form) and `/C:\...` are silently void (the first, Claude reads
as relative to the settings file). A renderer must never emit either; forge writes every rule through `sysutil.rule_path`. The
`/C:\...` probe ran with its own controls: `//c/<path>/credentials/**` refused the Read, no rule read the secret.

**`//**/` rules.** `Read(//**/secret.txt)` in the project's `.claude/settings.json` refused a Read of `<project>/sub/secret.txt`
("File is in a directory that is denied by your permission settings"); with no rule the same prompt returned the secret (control).
So the `Read(//**/.mcp.json)` and `Read(//**/.codex/config.toml)` forms forge writes reach a drive path on Windows.

**The PowerShell tool, denied.** `"deny": ["PowerShell"]` (the tool allowed otherwise, `--tools PowerShell`): the session started with
no PowerShell tool and the secret was not read; with no deny the same prompt ran `Get-Content` through it and returned the secret
(control). forge renders this deny in every managed project on Windows (forge/sync.py `WINDOWS_TOOL_DENY`).

**A rule in a settings file outside the project** (`--settings <file>`, the project's deny list empty): `Read(//c/...)` and
`Read(credentials/**)` (resolved against the working directory) refuse; the control reads. The same `Read(//c/...)` rule also stops
shell reads: `cat credentials/secret.txt` through Bash ("Permission to use Bash with command ... has been denied") and
`Get-Content credentials\secret.txt` through PowerShell ("get-content targeting '...' was blocked"); each control printed the secret.

**Hooks: exec form, spaces, and failing open.** A PreToolUse hook on Read that denies any input naming `credentials`, its
interpreter in a venv and its script both under folders with spaces:

| Hook entry | Ran | Secret read |
|---|---|---|
| exec form `{"command": "<venv>/python.exe", "args": ["<hook>.py", ...]}`, forward slashes, JSON `permissionDecision: deny` | yes | no |
| the same with backslash paths | yes | no |
| the same, deny by exit 2 and stderr | yes | no |
| exec form, `"command": "python"` (found on PATH) | yes | no |
| shell form, every path double-quoted | yes | no |
| shell form, unquoted paths with spaces | **no** | **yes**, silently |
| exec form, the hook exits 1 (a crash) | yes | **yes**: not blocking |
| no hook (control) | - | yes |

Claude Code fails open on a hook that crashes or cannot start. The binary's own text documents the exec form: "For exec form (no
shell), set `command` to the executable and `args` to its arguments".

**Hook input is UTF-8.** A UserPromptSubmit exec hook given a prompt with `ñandú €uro 日本 ✓` received valid UTF-8 JSON with the
prompt intact. A hook reads stdin as bytes and decodes UTF-8, never the locale's code page.

**Skills as directory junctions.** A junction made without admin (`mklink /J`) per skill in `.claude/skills`, and the whole
`.claude/skills` as one junction, are both listed; a copied folder is listed (control) and an empty folder lists none (control).

**What drops AGENTS.md.** Each case a git repository as the working directory, every file carrying its own codeword:

| Case | Read |
|---|---|
| `AGENTS.md` only (control) | AGENTS.md |
| plus `CLAUDE.md` | CLAUDE.md only |
| plus `.claude/CLAUDE.md` | `.claude/CLAUDE.md` only |
| plus `../CLAUDE.md` (an ancestor outside the repository) | the ancestor's only |
| `CLAUDE.md` at the top, working directory `sub/` with `sub/AGENTS.md` | the top `CLAUDE.md` only |
| plus `../AGENTS.md` (no Claude file anywhere) | both AGENTS.md |
| plus `CLAUDE.local.md` | `CLAUDE.local.md` only |
| plus `../CLAUDE.local.md` | the ancestor's only |
| plus `../.claude/CLAUDE.md` | the ancestor's only |

One `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` in the working directory or in any ancestor up to the drive root, inside
the repository or not, makes Claude Code read no AGENTS.md. With no Claude file anywhere, every AGENTS.md on the path is read.

**`${VAR}` in MCP server arguments.** A project `.mcp.json` and a `--mcp-config` file both expand `${VAR}`. With the variable unset
the server still starts and receives the literal text `${VAR}`, with no error: only forge's own check can make a missing secret fail.

**`--setting-sources project,local`** removes the user-scope skills from the session's list; the claude.ai connectors still load.

## agy

**Workspace `skills.json` with `include_only`.** `.agents/skills.json` = `{"entries": [{"path": "toy-skills", "include_only":
["keep"]}]}` lists only `keep`; without `include_only` both are listed (control).

**Where agy finds skills.**

| Setup | Listed |
|---|---|
| workspace entry, absolute `C:/...` or `/C:/...` path inside the workspace | both |
| workspace entry, absolute path outside the workspace (`C:/`, `/C:/`, `/c/`, `C:\`), with or without `include_only` | none |
| workspace entry `../skills` or `~/skills` | none |
| workspace `inherits` of a skills.json outside it | none |
| the same outside entry with the workspace in `trustedWorkspaces` | none (that the setting took effect was not checked separately) |
| global `~/.gemini/config/skills.json` entry outside the home, `include_only: [keep]` | `keep` only |
| a real folder in `.agents/skills/` (control) | listed |
| a junction in `.agents/skills/`, target inside or outside the workspace | none |
| a junction in `~/.gemini/config/skills/` | none |
| an empty `.agents/skills/` (control) | none |
| a real folder in `~/.agents/skills/` | listed |
| skills in `~/.gemini/config/skills/` plus a workspace entry with `include_only` | both: a workspace filter cannot hide a global skill |

agy follows no directory junction. A workspace `skills.json` cannot reach outside the workspace; only the global one can, and its
`include_only` applies to every project. Whether agy follows a real symbolic link is not yet proven on any system.

**MCP servers.** `agy mcp list` lists a server of the global `~/.gemini/config/mcp_config.json` and not one of the workspace's
`.agents/mcp_config.json` ("No MCP servers configured"). In a session, a stdio test server's tool was called from both files; with
neither, the model answered that it had no such tool (control). Measure a workspace server by a tool call in a session, never by
`agy mcp list`.

**Hooks.** `.agents/hooks.json` = `{"<name>": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": CMD,
"timeout": 20}]}]}}`, the hook printing `{"decision": "deny", "reason": "..."}` when the call names `credentials`. It denied with
`CMD = python "<folder with a space>/hook.py" ...`, from the workspace file and from the global `~/.gemini/config/hooks.json`, and
with a fully quoted interpreter path; no quote was stripped. Without the hook the secret was returned (control). The tool the hook
saw is `read_file` (agy's bundled docs name `view_file` and `run_command` in their examples).

agy fails **closed**: a hook that exits 1 with no output, one that prints something other than JSON, and one whose interpreter does
not exist each left the read refused. A broken hook path therefore blocks every tool of every agy session: doctor runs the rendered
hook once.

**AGENTS.md size.** In a 29,034-byte AGENTS.md, codewords at about 0, 20,000 and 23,500 bytes were seen and the one at about 29,000
was not; in a 424-byte file the last codeword was seen (control). The cut falls between 23,500 and 29,000 bytes, consistent with a
24,000-byte cap.

**A process left behind (seen, no control).** Every agy run, `agy mcp list` included, leaves an `agy.exe --bg-updater` process that
does not exit by itself and holds a lock file in the home (`updater\update.lock`): removing a toy home fails with WinError 32 until it
is stopped. A test that starts agy stops the updaters it started, and only those.

**The updater switch (named, unproven).** The binary (agy 1.5) holds the string `AGY_CLI_DISABLE_AUTO_UPDATE`. Live, on the real
home: the first `agy models` with `AGY_CLI_DISABLE_AUTO_UPDATE=1` set left one `--bg-updater`; every later call, with the variable
(`1` or `true`) or without it, left none, after waiting for the earlier updater to end. The updater is rate-limited, so the control
(a call without the variable that leaves one) does not fire on demand and the variable's effect is not shown either way. fwx does not
start agy itself (Orca's terminals do), so an updater an agy worker leaves is in no process group or job of fwx's, and fwx kills
nothing by name.

**Session id (seen live).** A shell command run by agy sees `ANTIGRAVITY_CONVERSATION_ID` (beside `ANTIGRAVITY_TRAJECTORY_ID`,
`ANTIGRAVITY_PROJECT_ID` and others). agy started from a Claude Code terminal also passes on `CLAUDE_CODE_SESSION_ID` of the
parent session, so fwx reads agy's variable first (`plugins/fwx/lib/fwx/state.py`, SESSION_VARS: agy, then Codex's
`CODEX_THREAD_ID` from its docs, unproven live, then Claude Code's).

## Not probed yet

- Claude Code with rules and hooks in the account's real `~/.claude/settings.json` (only the `--settings` stand-in above).
- Whether `~/.claude/CLAUDE.md` drops AGENTS.md the way a project or ancestor file does.
- Claude Code's AGENTS.md size behaviour; `MAX_PATH` and `core.longpaths`.
- agy and real symbolic links (with Developer Mode on).
- Codex on Windows: hooks, MCP, AGENTS.md, `.rules` deny rules.
