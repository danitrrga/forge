"""User-scope hooks and defaults: ~/.claude/settings.json and ~/.codex/hooks.json.

Every hook forge owns is one USER_HOOKS row, written for Claude Code and, when config/forge.json's
`codex_harness` is true (lib.codex_harness: Codex configured like Claude Code), for Codex from the same
table. The plain defaults (`model` and the like) and the env keys sit beside the rows in one load and
one write of settings.json. With `codex_harness` off, the default, Codex gets no hook from forge (it is
a reviewer, not an orchestrator): write_codex_hooks only takes out the entries forge wrote there. These
files are shared by every session on the machine, so only a run whose scope includes the user files
writes them (lib.context's `globals`)."""
import os
import shlex
import sys

from forge import lib, owned, sysutil

ROOT = lib.ROOT
HOME = lib.HOME
USER_SETTINGS = os.path.join(HOME, ".claude", "settings.json")
CODEX_HOOKS = os.path.join(lib.CODEX_HOME, "hooks.json")
HOOK_DIR = os.path.join(ROOT, "hooks")
SYNC_DIR = os.path.join(ROOT, "scripts", "sync")
HINDSIGHT_DIST = os.path.join(HOME, ".hindsight", "coding-agents", "dist")
CLAUDE, CODEX = "claude", "codex"
BOTH = (CLAUDE, CODEX)

# Every user-scope hook forge's code owns, in one table (config/forge.json's
# `user_hooks` rows follow it, see _split):
#   (event, command, timeout, marker, matcher, targets)
# `targets` says where forge writes the command: CODEX in it is written into ~/.codex/hooks.json only
# while `codex_harness` is true, and with it false names an entry write_codex_hooks takes out of that file
# (see codex_commands).
# `marker` is the substring that says an entry is ours; reconcile() keeps exactly one
# entry per row per event and never touches one without its marker (herdr's, a plugin's).
#
# WHY USER SCOPE, for all of them: hooks in ~/.claude/settings.json fire in EVERY session
# whatever the project dir, and hook arrays concatenate across scopes, so one entry covers
# every project without editing each project individually, and a gate cannot be dodged by opening a
# repo that lacks it. Emitting them from the generator makes the wiring reproducible on
# a fresh machine and survive SessionStart regeneration. Every command is an ABSOLUTE
# interpreter + path (relative paths break when cwd differs). Scripts that only matter in one
# project self-gate inside the script. forge's own rows go through lib.hook_command: on Windows each is an exec form (the
# interpreter running forge, the script and its arguments, forward slashes), which Claude Code starts without a shell; an
# unquoted shell line with a space in a path it cannot start, and lets the call through (docs/harness-facts.md).
#
# WHY ~/.codex/hooks.json GETS NONE BY DEFAULT: a Codex used as a reviewer, not as an orchestrator, should
# not be configured like Claude Code. `codex_harness` (config/forge.json, only read with the codex
# integration on) is the switch: true mirrors the rows that list CODEX into the file, false (the default)
# writes none and write_codex_hooks removes exactly those commands, whether the row is on or off, and
# nothing else.
def _node_hook(script):
    """The identity of the hook that runs `script` with node. Without node (a stock Windows has none) the row is not written
    (missing_tool), and the shell line stands in as the identity of a row nobody writes: lib.hook_command refuses a program no
    absolute PATH folder holds."""
    try:
        return lib.hook_command("node", script)
    except FileNotFoundError:
        return lib.hook_command("node", script, windows=False)


_CODE_ROWS = [
    # Prompt-injection guard: the read scanner is forge's own (derived from GSD's, MIT, see NOTICE) and a core row.
    # Scanning files read into agent context catches prompt injection from untrusted repositories or
    # third-party docs via a deterministic hook rather than a prose rule (which can be overridden by
    # the injected text itself). It is ADVISORY (additionalContext, never block, exit 0 on any internal
    # error): a guard that can deadlock the workflow gets disabled on a false positive, and then guards
    # nothing. The marker carries "hooks/" so it does not match GSD's own gsd-read-injection-scanner.js
    # entry, which GSD's installer may have written into ~/.claude/settings.json (reconcile matches by marker).
    ("PostToolUse", _node_hook(HOOK_DIR + "/read-injection-scanner.js"), 10,
     "hooks/read-injection-scanner.js", "Read", BOTH),

    # The consent window (hooks/guard_tool_use.py --consent): a push to a production branch, a command or an MCP
    # tool that acts on production waits for the user's yes in a window of its own. User scope because it must hold
    # in every session whatever the project and the rest of the guard (`--project`) is not wired there; the mode
    # runs only the consent rules, so a project with command_guard runs both entries without a second window.
    # The timeout is the hook's cap, above the adapter's own (config/gateway.json consent.timeout_s, which the hook
    # enforces): a person is waited for, and the adapter is killed before the hook is. `onFailure: "block"` (ROW_ON_FAILURE)
    # makes a hook that hangs, breaks or has no Python deny, not allow (measured: without it a timed-out PreToolUse
    # hook lets the call through). Written only with integrations.consent true (ROW_INTEGRATION); with it off
    # reconcile() takes the entry out by exact command, and forge sync never reads gateway.json, so a broken
    # gateway.json cannot stop that rollback.
    ("PreToolUse", lib.hook_command("python3", HOOK_DIR + "/guard_tool_use.py", "--consent"), 300,
     "guard_tool_use.py --consent", "Bash|mcp__.*", (CLAUDE,)),

    # Session sync. A session brings its OWN project's generated config up to date and nothing
    # else; a forge session also updates the user-scope files (forge/lib.py context). Scoping
    # sync to the current project avoids running parallel generators that rewrite unrelated
    # projects and hot-reload other running sessions. Silent unless it wrote something, never
    # fails the session.
    # On Windows the row is exec form (lib.hook_command): no shell, so no fallback line, and the interpreter is the one running forge.
    ("SessionStart", lib.hook_command("python3", ROOT + "/bin/forge", "session-start", shell_tail="|| printf '%s\\n' "
                                      "'{\"systemMessage\": \"forge session-start could not run (is python3 on PATH?)\"}'"),
     lib.SESSION_START_TIMEOUT,
     "forge session-start", "startup", (CLAUDE,)),

    # Memory health gate. Sweeps configured projects quickly on SessionStart so a broken memory
    # store surfaces in whichever project is opened, not only in forge. --hook: silent when
    # healthy, always exits 0 so a broken store never blocks a session, and keeps the known
    # backlog (config/memory-known-empty.json) quiet so recurring warnings do not become noise.
    # Marker without the flag, so a changed flag is repaired.
    ("SessionStart", lib.hook_command("python3", SYNC_DIR + "/memory_doctor.py", "--hook"), 15,
     "memory_doctor.py", None, (CLAUDE,)),

    # Hindsight coding-agents: exactly two hooks, never the package's SessionStart one (see
    # HOOK_WARDS). Asserted with their exact commands so a half-removed or relocated wiring
    # self-heals. The two Claude rows are _PROJECT_CODE_ROWS below. The two Codex ones below are written
    # only with `codex_harness` true; with it false they are what write_codex_hooks takes out of
    # ~/.codex/hooks.json.
    ("UserPromptSubmit", 'node "%s/codex-hook.js"' % HINDSIGHT_DIST, 30,
     "coding-agents", None, (CODEX,)),
    ("Stop", 'node "%s/codex-stop-hook.js"' % HINDSIGHT_DIST, 60,
     "coding-agents", None, (CODEX,)),
]

# Rows written per project, never at user scope: one project uses one memory system, so a memory
# system's Claude hooks go only into the .claude/settings.local.json of a project that uses it (SCOPES),
# through skills.write_settings_local, which owns them by exact command there. Hindsight's: its `servers`
# holds hindsight-coding-agents. At user scope the Hindsight ones fired on every prompt of every project and
# only Hindsight's own config made them inert outside its projects. config/forge.json's `user_hooks` rows
# with `"scope": "hindsight"` join them (_config_rows). Every one of them is also an OFF_HOOKS row, so
# reconcile() takes forge's old user-scope entry out by its exact command. Each item is (row, scope).
_PROJECT_CODE_ROWS = [
    (("UserPromptSubmit", 'node "%s/claude-hook.js"' % HINDSIGHT_DIST, 30,
      "coding-agents", None, (CLAUDE,)), "hindsight"),
    (("Stop", 'node "%s/claude-stop-hook.js"' % HINDSIGHT_DIST, 60,
      "coding-agents", None, (CLAUDE,)), "hindsight"),
]
# A project scope's name (a `user_hooks` row's `scope`, and the integration that gates it) -> whether
# a project is in it.
SCOPES = {"hindsight": lambda prof: "hindsight-coding-agents" in (prof.get("servers") or [])}

# Scopes that no longer exist (MemPalace's). A `user_hooks` row that still names one is refused while it is on, and does nothing
# while it is `"on": false`: a machine's forge.json may hold such a row from when the scope was valid.
RETIRED_SCOPES = ("mempalace",)

# The integration (lib.INTEGRATIONS) each gated row belongs to, by marker. A row whose integration
# is off is not written, and reconcile() takes out the entries whose command EQUALS the row's, never
# by marker: `coding-agents` is also what Hindsight's own installer writes, and one a person
# installed themselves stays. HOOK_WARDS, by marker, is for retired rows only.
#
# A value is one integration, or a tuple of them when the row serves several: written while any is on.
ROW_INTEGRATION = {"coding-agents": "hindsight", "memory_doctor.py": "hindsight",
                   "guard_tool_use.py --consent": "consent"}
# marker -> the `onFailure` value of the row's entries. reconcile() writes it and compares it, so an entry that is
# right but for it is repaired and not kept for ever; a row not listed is compared as before (command, timeout, matcher).
ROW_ON_FAILURE = {"guard_tool_use.py --consent": "block"}
# marker -> the program a core row's command starts. With it not on PATH the row is not written and reconcile() takes out the
# entry holding exactly its command (a hook that cannot start); `forge doctor`'s integrations row names it. A stock Windows or
# macOS has no `node`.
ROW_NEEDS = {"hooks/read-injection-scanner.js": "node"}


def missing_tool(marker):
    """The program the row with this marker needs and PATH lacks, or None."""
    tool = ROW_NEEDS.get(marker)
    return tool if tool and not sysutil.find_program(tool) else None


def missing_need(need):
    """`need` (a `user_hooks` row's or a doctor_extra row's `needs`: a program name, or a path with `~` or `<ROOT>`) when this
    machine lacks it, else None. A path (a separator in it) must exist; a name must be in an absolute PATH folder
    (sysutil.find_program). Lane B's own `~`/`<ROOT>` expansion: lib.expand (lane A) replaces it on merge."""
    word = need.replace("<ROOT>", ROOT)
    word = os.path.expanduser(word) if word.startswith("~") else word
    if "/" in word or "\\" in word:
        return None if os.path.exists(word) else need
    return None if sysutil.find_program(word) else need


def _integrations(marker):
    """The integrations a row with this marker belongs to, as a tuple (empty: a core row)."""
    names = ROW_INTEGRATION.get(marker, ())
    return (names,) if isinstance(names, str) else tuple(names)


def claim_integrations(c):
    """The integrations the row behind hook claim `c` belongs to (see _integrations), () for any other claim."""
    at = c.get("at") if c.get("kind") == "hook" else None
    if not (isinstance(at, list) and len(at) == 3 and isinstance(at[2], str)):
        return ()
    text = lib.hook_text(lib.hook_fields(at[2]))  # an exec form's identity is JSON: its words, joined
    return next((_integrations(m) for m in ROW_INTEGRATION if m in text), ())


def _owner(marker):
    """Whose ownership claim a row's entry is: the first of its integrations that is on, else the first, else core."""
    names = _integrations(marker)
    return next((n for n in names if lib.on(n)), names[0] if names else "core")


def _row_on(marker):
    """Whether forge's own row with this marker is written."""
    names = _integrations(marker)
    return (not names or any(lib.on(n) for n in names)) and not missing_tool(marker)


def _expand(command):
    """A `user_hooks` command with `<ROOT>` expanded. On Windows a command naming `<ROOT>` becomes an exec form (lib.hook_command):
    the checkout's path may hold a space, and Claude Code lets a call through when it cannot start an unquoted shell line. On POSIX
    when ROOT itself holds whitespace or shell-special characters, each word is expanded and shell-quoted so paths stay one
    argument. A command that does not split as a plain word list (a shell operator, an open quote) is expanded in place, as
    everywhere else."""
    if "<ROOT>" not in command:
        return command
    if not sysutil.WINDOWS and not any(c.isspace() or c in "'\"$" for c in ROOT):
        return command.replace("<ROOT>", ROOT)
    try:  # split as Windows quotes, so `<ROOT>\\hooks\\x.py` keeps its backslashes, then the quotes taken off
        words = [w[1:-1] if len(w) > 1 and w[0] == w[-1] and w[0] in "\"'" else w for w in shlex.split(command, posix=False)]
    except ValueError:
        words = None
    if not words or any(w in ("||", "&&", "|", ";", ">", "<", "&") for w in words):
        return command.replace("<ROOT>", ROOT)
    expanded = [w.replace("<ROOT>", ROOT) for w in words]
    if sysutil.WINDOWS:
        try:
            return lib.hook_command(*expanded)
        except FileNotFoundError:
            # Never a bare name: Windows would start a program of that name from the current directory.
            sys.exit("forge: a `user_hooks` command in config/forge.json starts `%s`, which no absolute PATH folder holds as an .exe or "
                     ".com -- install it, or write its full path in the command" % expanded[0])
    return " ".join(shlex.quote(w.replace("\\", "/")) for w in expanded)


def _split_codex_words(cmd):
    """Unquoted argv words for Codex hook command `cmd`, or None if it holds shell operators or cannot be split."""
    parts = lib.hook_parts(cmd)
    if parts is not None:
        return [p.replace("\\", "/") for p in parts]
    if not isinstance(cmd, str):
        return None
    use_win_split = "\\" in cmd and "'\"'\"'" not in cmd
    try:
        raw = shlex.split(cmd, posix=not use_win_split)
    except ValueError:
        return None
    if use_win_split:
        words = [w[1:-1] if len(w) > 1 and w[0] == w[-1] and w[0] in "\"'" else w for w in raw]
    else:
        words = raw
    if not words or any(w in ("||", "&&", "|", ";", ">", "<", "&") for w in words):
        return None
    return [w.replace("\\", "/") for w in words]


def _quote_ps(word):
    """Single-quote one already-unquoted word for PowerShell (`'` escaped as `''`): immune to spaces, `$`, `"`, and backticks."""
    return "'%s'" % word.replace("'", "''")


def codex_hook_fields(cmd):
    """Codex `~/.codex/hooks.json` command fields: `command` (POSIX shell string) and `commandWindows` (PowerShell
    call-operator form `& 'exe' 'arg'...` with single-quoted arguments, escaping `'` as `''`, immune to spaces, `$`,
    `"`, and `'`; never Claude's `args` exec form)."""
    parts = lib.hook_parts(cmd)
    words = _split_codex_words(cmd)
    if words is None:
        return {"command": cmd, "commandWindows": cmd}
    if parts is None and "\\" not in cmd:
        posix_cmd = cmd
    else:
        posix_cmd = " ".join(shlex.quote(w) for w in words)
    win_cmd = "& " + " ".join(_quote_ps(w) for w in words)
    return {"command": posix_cmd, "commandWindows": win_cmd}


def _entry_fields(cmd, agent):
    """The command fields written into a hook entry for `agent`: Claude keeps lib.hook_fields (exec form on Windows,
    shell line on POSIX); Codex uses `command` + `commandWindows`."""
    return codex_hook_fields(cmd) if agent == CODEX else lib.hook_fields(cmd)


def _agent_line(cmd, agent):
    """The `lib.hook_line` identity of `cmd` as rendered for `agent`."""
    return codex_hook_fields(cmd)["command"] if agent == CODEX else cmd


def _config_rows(scopes=None, needs=None):
    """config/forge.json's `user_hooks` as (table row, on) pairs, `<ROOT>` expanded; `on` is False
    for "on": false, and for a row whose optional `needs` (a program, or a path, missing_need) this
    machine lacks: one shared file then keeps a row for the machine that has it, and another takes
    out only the entry forge wrote (by exact command). A row that is not an object with the five keys is an exit 1 with a "!"
    line: a half-read row would write a hook that cannot start. `scopes`, a list, gets each row's
    optional `scope`, in order: None for a user-scope row, or a SCOPES name for one written per
    project instead (`"scope": "hindsight"`: only into the settings.local.json of the projects that
    use Hindsight, see _PROJECT_CODE_ROWS). A scoped row is Claude's alone: forge writes no
    per-project Codex hooks. `needs`, a list, gets for each row what it needs and lacks here, or None."""
    rows = []
    for i, r in enumerate(lib.settings().get("user_hooks") or []):
        bad = None
        if not isinstance(r, dict):
            bad = "is not an object"
        else:
            for key, kind in (("event", str), ("command", str), ("timeout", int), ("marker", str)):
                if not isinstance(r.get(key), kind) or isinstance(r.get(key), bool):
                    bad = "has no %s %s" % (key, "number" if kind is int else "string")
                    break
            if bad is None and not (r.get("matcher") is None or isinstance(r["matcher"], str)):
                bad = "has a matcher that is neither a string nor null"
            if bad is None and not (isinstance(r.get("agents"), list) and r["agents"] and set(r["agents"]) <= set(BOTH)):
                bad = "has agents that are not a non-empty list of %s" % " and ".join(BOTH)
            retired = isinstance(r.get("scope"), str) and r["scope"] in RETIRED_SCOPES
            if bad is None and retired and r.get("on") is not False:
                bad = "has the scope %r, which was retired: remove the row from user_hooks" % r["scope"]
            elif bad is None and retired:
                r = dict(r, scope=None)        # disabled: it does nothing, and reconcile() takes its old entry out by command
            if bad is None and r.get("scope") is not None and not (isinstance(r["scope"], str) and r["scope"] in SCOPES):
                bad = "has a scope that is not one of %s" % ", ".join(SCOPES)
            if bad is None and r.get("scope") is not None and r["agents"] != [CLAUDE]:
                bad = 'has a scope and agents other than ["%s"]: codex has no per-project hooks' % CLAUDE
            if bad is None and r.get("needs") is not None and not (isinstance(r["needs"], str) and r["needs"].strip()):
                bad = "has a needs that is not a program name or a path"
        if bad:
            sys.exit("! config/forge.json user_hooks[%d] %s" % (i, bad))
        lacks = missing_need(r["needs"].strip()) if r.get("needs") is not None else None
        try:
            command = _expand(r["command"])
        except SystemExit:
            if not lacks:
                raise
            command = r["command"].replace("<ROOT>", ROOT)  # not written here: only its old entry is taken out, by this command
        rows.append(((r["event"], command, r["timeout"], r["marker"],
                      r["matcher"], tuple(r["agents"])), r.get("on") is not False and not lacks))
        if scopes is not None:
            scopes.append(r.get("scope"))
        if needs is not None:
            needs.append(lacks)
    return rows


def _split():
    """(rows to write, rows to take out, project rows): the code's rows, then config/forge.json's
    `user_hooks`, each in its own order; the rows of an off integration and the `"on": false` ones go
    to the second list. The third holds (row, scope, on) for every row written per project, on or
    off; each of those is in the second list too."""
    live, off, project = [], [], []
    for row in _CODE_ROWS:
        (live if _row_on(row[3]) else off).append(row)
        names = _integrations(row[3])
        if names and not any(lib.on(n) for n in names) and any(lib.switched_on(n) for n in names):
            OFF_WHY[row[1]] = "Linux-only for now, off on %s" % sys.platform
    for row, scope in _PROJECT_CODE_ROWS:
        project.append((row, scope, _row_on(row[3])))
    scopes, needs = [], []
    for (row, on), scope, lacks in zip(_config_rows(scopes, needs), scopes, needs):
        if lacks:
            OFF_WHY[row[1]] = "needs %s, not on this machine" % lacks
        if scope:
            project.append((row, scope, on and lib.on(scope)))
        else:
            (live if on else off).append(row)
    off += [row for row, _, _ in project]
    # An off row never takes out what a live row writes with the same command.
    written = {row[1] for row in live}
    return live, [row for row in off if row[1] not in written], project


# Every row written at user scope, every row whose entries reconcile() takes out of the user-scope
# files by exact command, and the rows written per project instead (project_hooks). OFF_WHY: command -> why an off row is off,
# for a reason other than config/forge.json (this OS, a missing `needs`); reconcile's note says it.
OFF_WHY = {}
USER_HOOKS, OFF_HOOKS, PROJECT_ROWS = _split()
_PER_PROJECT = {row[1] for row, _, _ in PROJECT_ROWS}


def project_hooks(prof):
    """The rows skills.write_settings_local owns in this project's settings.local.json, as
    (event, command, timeout, marker, matcher, wanted, owner): `wanted` when the row is on and the
    project is in its scope, `owner` the integration the row's ownership claim belongs to (its scope: each
    memory system's rows are its own, so `forge uninstall --integration N` takes N's and no other's). One
    not wanted is taken out of the file by its exact command."""
    return [(event, cmd, timeout, marker, matcher, on and SCOPES[scope](prof), scope)
            for (event, cmd, timeout, marker, matcher, _), scope, on in PROJECT_ROWS]

# Hooks removed from EVERY event on every run. The hindsight package installs a third hook,
# SessionStart, which writes `deferInitialReflect` into the session cache whenever the bank has
# no knowledge pages -- and an unseeded bank has none by design (manageBankConfig false). With it,
# the first prompt of every session receives no memory injection, breaking single-exchange sessions.
# It is warded rather than deleted once because `npx @vectorize-io/hindsight-coding-agents install
# claude-code` is also how the package updates, and it re-merges all three hooks without a word.
#
# reap_claude_mem_worker.py: the claude-mem schema audit fired on every SessionStart until claude-mem
# was retired. Warded, not just dropped from USER_HOOKS,
# because reconcile() never touches an entry no row owns -- a dropped row would leave the
# old entry firing forever against a script that no longer exists.
#
# CODEX is warded only while `codex_harness` is true (write_codex_hooks): the Codex package's own
# SessionStart entry has the same flaw, and the claude-mem audit fired there too. With it false forge
# takes out nothing it did not write, by exact command.
HOOK_WARDS = {CLAUDE: ("claude-sessionstart-hook.js", "reap_claude_mem_worker.py"),
              CODEX: ("codex-sessionstart-hook.js", "reap_claude_mem_worker.py")}

# Files no Claude session should read, as native permission rules (settings.json permissions.deny),
# so the refusal comes from the harness and not from a hook that can be skipped. Unioned in order
# after whatever deny rules are already there, so one added by hand survives. A Read rule
# refuses Edit, Grep and `cat` of the same path too;
# the generators are unaffected, they read these files as subprocesses. `//` is an absolute path,
# `~/` is HOME, and `*` does not cross a slash.
# ~/.hindsight/ is three rules and not Read(~/.hindsight/*): the single rule also refuses
# files under subdirectories ("File is in a directory that is denied by your permission
# settings."), which would block coding-agents/ and coding-agents-logs/. These three refuse the
# top-level files (the .json and its .bak, the .token, the .env) and leave subdirectories readable.
# ~/.hindsight/profiles/ holds the daemon's coding-agent.env and its .bak-* copies: a fourth rule takes
# those, and its lock, log and metadata files stay readable.
#
# An absolute path is written the way each platform's Claude Code matches it. On Linux and macOS that is `/`
# plus the path, which gives `//srv/a/forge/...`. On native Windows it is `//<drive letter, lower-case>/<rest,
# forward slashes>` (`C:\src\a\forge` -> `//c/src/a/forge`, Claude Code's documented normalisation). Measured on
# native Windows with Claude Code 2.1.335 (docs/harness-facts.md): `//c/...`, `//C/...`, `C:\...` and `C:/...` all
# refuse the file and match without regard to case; `/c/...` (the MSYS form) and `/C:\...` (what `"/%s" % path`
# gives) refuse nothing. sysutil.rule_path writes the one form for both lists here and forge/sync.py's forge_deny.
# `~/` is %USERPROFILE% there, so those rules need no change. secret_deny() takes the platform as a parameter, so
# both forms are tested on Linux.
#
# ~/.claude/.credentials.json is Claude Code's own OAuth store (the login tokens); `~/.claude.json*` does not
# reach it, being a sibling of the directory and not a file in it.


def secret_deny(root, windows=False, agy=False):
    """SECRET_DENY for the checkout at `root`, on Windows (`windows` true) or elsewhere. Pure: nothing is read from
    the machine. The two rules derived from `root` are written in sysutil.rule_path's form for the platform, and Windows
    adds WINDOWS_STORES after the rest, so the Linux and macOS list is what it always was. ValueError for a root that
    form cannot name (a Windows path with no drive letter, a relative one): a rule that refuses nothing is worse than none.
    `agy` (the integration is on) adds agy's two MCP configs, which hold resolved secrets like `.mcp.json` does."""
    base = sysutil.rule_path(root, windows).rstrip("/")
    return [
        "Read(%s/credentials/**)" % base,
        "Read(%s/config/secrets*)" % base,
        "Read(~/.claude.json*)",
        "Read(~/.claude/.credentials.json)",
        "Read(~/.hindsight/*.json*)",
        "Read(~/.hindsight/*.token)",
        "Read(~/.hindsight/*.env)",
        "Read(~/.hindsight/profiles/*.env*)",
        "Read(//**/.mcp.json)",
        "Read(//**/.codex/config.toml)",
        # Common user-level credential stores (npm, gh, git, Vercel, Supabase, AWS, kube, docker,
        # and the default private SSH key paths). The SSH keys are named explicitly rather than
        # `id_*`: a glob would refuse id_*.pub too, and known_hosts and config stay readable.
        # Several of these files do not exist on every machine; a rule for an absent file refuses nothing.
        "Read(~/.npmrc)",
        "Read(~/.config/gh/hosts.yml)",
        "Read(~/.git-credentials)",
        "Read(~/.local/share/com.vercel.cli/**)",
        "Read(~/.vercel/auth.json)",
        "Read(~/.supabase/access-token)",
        "Read(~/.aws/credentials)",
        "Read(~/.aws/config)",
        "Read(~/.kube/config)",
        "Read(~/.docker/config.json)",
        "Read(~/.ssh/id_rsa)",
        "Read(~/.ssh/id_ed25519)",
        "Read(~/.ssh/id_ecdsa)",
        "Read(~/.ssh/id_dsa)",
    ] + (AGY_STORES if agy else []) + (WINDOWS_STORES if windows else [])


# agy's MCP configs with the servers' resolved secrets: the project's and the global one (forge/adapters/agy.py). Only while the agy
# integration is on, so the default list, and every dry-run, stay as they were.
AGY_STORES = ["Read(//**/.agents/mcp_config.json)", "Read(~/.gemini/config/mcp_config.json)"]


# The same CLIs' stores where Windows keeps them, under %APPDATA% (`~/` is %USERPROFILE%; the default APPDATA is
# ~/AppData/Roaming): the GitHub CLI's login and Vercel's store folder. Rendered for Windows only.
WINDOWS_STORES = [
    "Read(~/AppData/Roaming/GitHub CLI/hosts.yml)",
    "Read(~/AppData/Roaming/com.vercel.cli/**)",
]


def _secret_deny_soft(root, windows, agy=False):
    """(rules, error): secret_deny(root), or, for a root the rule form cannot name (a ')' in the path ends a rule early), the
    list without its two root rules and a one-line `!` message naming the path and the fix. Import must never crash."""
    try:
        return secret_deny(root, windows, agy), None
    except ValueError as e:
        rest = secret_deny("/x", False)[2:]  # the rules that do not name the checkout
        rest += (AGY_STORES if agy else []) + (WINDOWS_STORES if windows else [])
        return rest, ("! secret deny: the checkout %s cannot be named in a deny rule (%s), so its credentials/ and config/secrets* "
                      "are not denied to Read -- move the checkout to a path without it" % (root, e))


_soft = _secret_deny_soft(os.path.realpath(ROOT), os.name == "nt", lib.on("agy"))  # resolved, as sync.forge_deny resolves it
SECRET_DENY = _soft[0]
SECRET_DENY_ERROR = _soft[1]  # a `!` line when the checkout's path cannot be named in a rule, else None


def deny_secret_files(s):
    """Union SECRET_DENY into s["permissions"]["deny"]; returns (notes, warnings). A `permissions`
    that is not an object, or a `deny` that is not a list, is left as it is with a "!" line, the way
    `env` is."""
    perms = s.setdefault("permissions", {})
    if not isinstance(perms, dict):
        return [], ["! permissions is not an object, left alone"]
    deny = perms.setdefault("deny", [])
    if not isinstance(deny, list):
        return [], ["! permissions.deny is not a list, left alone"]
    added = [r for r in SECRET_DENY if r not in deny]
    deny.extend(added)
    return (["permissions.deny +%d (secret files)" % len(added)] if added else []), ([SECRET_DENY_ERROR] if SECRET_DENY_ERROR else [])


def prune_deny(s, prev, now):
    """Take out of s["permissions"]["deny"] each rule forge claimed last run (`prev`) and no longer declares
    (`now`), while the file still holds it as forge wrote it; returns one note, or none. Called only when
    deny_secret_files found `permissions.deny` a list. A rule forge stopped declaring stayed for good, its
    claim forgotten with the next record (found in an attack round); one forge never claimed is the user's."""
    deny = s["permissions"]["deny"]
    gone = [c["at"][2] for c in owned.stale(prev, now) if c["kind"] == "item" and len(c["at"]) == 3
            and c["at"][:2] == ["permissions", "deny"] and c["at"][2] in deny and owned.removable(c, c["at"][2])]
    if not gone:
        return []
    deny[:] = [r for r in deny if r not in gone]
    if not deny:
        del s["permissions"]["deny"]
        if not s["permissions"]:
            del s["permissions"]
    return ["dropped %d permissions.deny rule(s) (forge stopped declaring them)" % len(gone)]


def _hook_list(g):
    return g.get("hooks") if isinstance(g, dict) and isinstance(g.get("hooks"), list) else None


def _well_formed(h):
    """A hook entry reconcile can read: an object whose command, when it has one, is a string."""
    return isinstance(h, dict) and isinstance(h.get("command", ""), str)


def strip_if(hooks, event, groups, ours):
    """Take out of `groups` (hooks[event]) every well-formed entry for which `ours(group, entry)` holds and
    return how many went. A group that only this emptied goes with them, and so does the event key
    when that left it with no group: a list that was empty before, an empty group that was already
    there and a malformed part are not forge's to change, so nothing of them is touched. `hooks` is
    the caller's copy of doc["hooks"] and the caller iterates over a snapshot of it."""
    removed, emptied = 0, []
    for g in groups:
        hl = _hook_list(g)
        if hl is None:
            continue
        kept = [h for h in hl if not (_well_formed(h) and ours(g, h))]
        if len(kept) == len(hl):
            continue
        removed += len(hl) - len(kept)
        g["hooks"] = kept
        if not kept:
            emptied.append(id(g))
    if emptied:
        groups[:] = [g for g in groups if id(g) not in emptied]
    if removed and not groups:
        del hooks[event]
    return removed


def _strip(hooks, event, groups, ours):
    """strip_if for an `ours` that judges the entry's identity alone (lib.hook_line: the command, and an exec form's args)."""
    return strip_if(hooks, event, groups, lambda g, h: ours(lib.hook_line(h) or ""))


def reconcile(doc, agent):
    """Make doc["hooks"] carry exactly one conforming entry per USER_HOOKS row for `agent`.

    Per row and event: an entry is OURS when its command contains the row's marker. The first
    one whose command, timeout, group matcher and `onFailure` (ROW_ON_FAILURE) all match is kept untouched and every other
    one of ours is dropped (a relocated script, a changed timeout, a duplicate); with none
    conforming, all of ours go and one fresh group is appended. Entries without a marker are
    never touched. Returns one note per change; no notes means the document is unchanged.

    Strict matching prevents two failure modes. An exact command under the WRONG matcher, or with a
    superseded timeout, must count as stale: comparing commands only inside groups whose matcher
    already matched leaves a wrong-matcher copy in place and appends a second one on every run.
    And a hand-edited or foreign file can hold a non-list event or non-dict entries; `.setdefault(event, [])`
    does not replace a non-list value, so iterating a dict's keys crashes the whole run. Malformed
    parts of the events we own are dropped instead: losing an unreadable array beats a traceback
    that leaves every later hook unwired."""
    notes = []
    hooks = doc.get("hooks")
    if not isinstance(hooks, dict):
        if hooks is not None:
            notes.append("hooks reset (was not an object)")
        hooks = doc["hooks"] = {}

    for mark in HOOK_WARDS[agent]:
        for event, groups in list(hooks.items()):
            if not isinstance(groups, list):
                continue
            # A malformed entry carries no mark: not ours, so left here (the pass below drops it
            # from the events we own).
            removed = strip_if(hooks, event, groups, lambda g, h, mark=mark: mark in lib.hook_text(h))
            if removed:
                notes.append("warded off %d %s (%s)" % (removed, mark, event))

    # Rows that are off (an integration switched off, a user_hooks row with "on": false): the entries
    # holding exactly the row's command go, whatever their matcher, timeout or event. Never by
    # marker -- see ROW_INTEGRATION.
    for _, cmd, _, marker, _, targets in OFF_HOOKS:
        if agent not in targets:
            continue
        match_cmds = {_agent_line(cmd, agent), cmd} if agent == CODEX else {cmd}
        for event, groups in list(hooks.items()):
            if not isinstance(groups, list):
                continue
            removed = _strip(hooks, event, groups, lambda c, mc=match_cmds: c in mc)
            if removed:
                notes.append("dropped %d %s (%s: %s)" % (removed, marker, event, "written per project"
                                                         if cmd in _PER_PROJECT else OFF_WHY.get(cmd, "off in config/forge.json")))

    # A marker's entries belong to this agent's rows with that marker. One on an event where none of
    # those rows lives is a row that was deleted or moved: the pass below only visits events that
    # still have a row, so without this it would fire forever.
    own = {}
    for event, _, _, marker, _, targets in USER_HOOKS:
        if agent in targets:
            own.setdefault(marker, set()).add(event)
    for event, groups in list(hooks.items()):
        if not isinstance(groups, list):
            continue
        for marker, events in own.items():
            if event in events:
                continue
            removed = strip_if(hooks, event, groups, lambda g, h, marker=marker: marker in lib.hook_text(h))
            if removed:
                notes.append("dropped %d %s (%s: no row on this event)" % (removed, marker, event))

    for event, cmd, timeout, marker, matcher, targets in USER_HOOKS:
        if agent not in targets:
            continue
        groups = hooks.get(event)
        malformed = 0
        if not isinstance(groups, list):
            malformed = int(groups is not None)
            groups = hooks[event] = []
        for g in groups:
            hl = _hook_list(g)
            if hl is not None:
                g["hooks"] = [h for h in hl if _well_formed(h)]
                malformed += len(hl) - len(g["hooks"])
        before = len(groups)
        groups[:] = [g for g in groups if _hook_list(g)]
        malformed += before - len(groups)

        want_fields = _entry_fields(cmd, agent)
        want_line = _agent_line(cmd, agent)
        keep, drop = None, 0
        for g in groups:
            for h in list(g["hooks"]):
                line = lib.hook_line(h)
                if marker not in lib.hook_text(h):
                    continue
                if (keep is None and line == want_line and h.get("timeout") == timeout
                        and g.get("matcher") == matcher
                        and (agent != CODEX or h.get("commandWindows") == want_fields.get("commandWindows"))
                        and (marker not in ROW_ON_FAILURE or h.get("onFailure") == ROW_ON_FAILURE[marker])):
                    keep = h
                    continue
                g["hooks"].remove(h)
                drop += 1
        groups[:] = [g for g in groups if g["hooks"]]

        label = "%s %s%s" % (event, marker, " [%s]" % matcher if matcher else "")
        if keep is None:
            entry = dict({"type": "command"}, **want_fields, timeout=timeout)
            if marker in ROW_ON_FAILURE:
                entry["onFailure"] = ROW_ON_FAILURE[marker]
            grupo = {"hooks": [entry]}
            if matcher:
                grupo["matcher"] = matcher
            groups.append(grupo)
            notes.append("%s %s" % ("repaired" if drop else "appended", label))
        elif drop:
            notes.append("dropped %d stale %s" % (drop, label))
        if malformed:
            notes.append("dropped %d malformed or empty part(s) of %s" % (malformed, event))
    return notes


def reconcile_owned(doc, agent, file):
    """reconcile(doc, agent), then the ownership record's part (forge/owned.py) for `file`: returns
    (notes, warnings, claims). `claims` is one hook claim per row for `agent`, at [event, matcher, command],
    owner `core` or the row's integration, over the entry reconcile left in place. A claim the previous
    run recorded and no row wants now (the row was deleted from the code) loses its entry when that is
    still exactly what forge wrote; an edited one stays and is named in `warnings`, as is a record that
    cannot be read. An entry forge never claimed is never touched, and with no previous record nothing is
    taken out. The caller records `claims` once the file is written."""
    notes = reconcile(doc, agent)
    prev, warn = owned.previous(file)
    warnings = [warn.strip()] if warn else []
    now = []
    for event, cmd, _, marker, matcher, targets in USER_HOOKS:
        want_line = _agent_line(cmd, agent) if agent in targets else None
        found = owned.hooks_with(doc, event, want_line, matcher) if want_line is not None else []
        if found:  # reconcile left exactly the conforming one
            now.append(owned.claim("hook", [event, matcher, want_line], found[0], _owner(marker)))
    hooks = doc["hooks"]
    for c in owned.stale(prev, now):
        if c["kind"] != "hook" or len(c["at"]) != 3:
            continue
        event, matcher, cmd = c["at"]
        if not owned.hooks_with(doc, event, cmd, matcher):
            continue
        removed = strip_if(hooks, event, hooks[event], lambda g, h: g.get("matcher") == matcher
                           and lib.hook_line(h) == cmd and owned.removable(c, h))
        if removed:
            notes.append("dropped %d %s (%s: its row is gone)" % (removed, cmd, event))
        if owned.hooks_with(doc, event, cmd, matcher):
            warnings.append("! %s: %s [%s] was edited, left in place" % (lib.short(file), cmd, event))
    return notes, warnings, now


def _commit(ctx, path, doc, notes, current, warnings=()):
    """Write `doc` once if anything changed, and return the status line for `path`, then one
    "!" line per warning (a value in a shape left alone). A warning alone writes nothing; its
    own line is what forge/cli.py's CHANGED shows at session start, and it exits the run 1
    (forge/sync.py agent_config's rule)."""
    short = lib.short(path)
    if not notes:
        line = "   %s -> %s (already current)" % (short, current)
    else:
        if ctx.apply:
            # An existing file keeps its mode and its .bak gets the same one: ~/.claude/settings.json can hold an
            # env token and was widened from 0600 to the umask default (found in an attack round). A new file
            # is written at the umask default as before.
            lib.write_json(path, doc, mode="keep" if os.path.exists(path) else None, backup=True)
        line = "   %s%s -> %s" % ("" if ctx.apply else "would write ", short, "; ".join(notes))
    return "\n".join([line] + ["   " + w for w in warnings])


def _not_run(what, integration):
    """The status line of a writer whose integration is off: in config/forge.json, or on this OS (lib.LINUX_ONLY_INTEGRATIONS)."""
    if lib.switched_on(integration):
        return "   %s -> NOT RUN, NOT ARMED: %s is Linux-only for now, off on %s" % (what, integration, sys.platform)
    return "   %s -> NOT RUN, NOT ARMED: %s is off in config/forge.json" % (what, integration)


def write_user_settings(ctx):
    """Everything forge owns in ~/.claude/settings.json, in one load and one write.

    Hooks come from USER_HOOKS and the plain keys and env from config/forge.json's `user_settings`.
    lib.read_owned() preserves every other key (enabledPlugins, theme, extraKnownMarketplaces,
    statusLine...).

    MODEL DEFAULTS. Plain model defaults and flags such as CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1
    (to avoid uncached full-transcript consults) live in config/forge.json's `user_settings`, so
    user scope reaches every project.

    MEM_NO_AUTO_ADOPT=1. From v3.13 claude-mem-lite writes a slug-scoped managed block into each
    project's own CLAUDE.md -- a committed file -- on EVERY SessionStart, plus a detail file under
    .claude/. Because forge manages project instruction files across repositories, that conflicts
    with the generator. Setting this variable at user scope suppresses auto-adoption everywhere,
    including directories forge does not manage.

    ENABLE_CLAUDEAI_MCP_SERVERS=false. Without this flag, every cloud connector enabled on the
    claude.ai account loads into every project regardless of project configuration, injecting extra
    tools and instructions into context. It is honoured from user-scope `env` and cannot be
    overridden from a project's settings.local.json, so it is configured at user scope."""
    s = lib.read_owned(USER_SETTINGS)
    wanted = lib.settings().get("user_settings")
    wanted = wanted if isinstance(wanted, dict) else {}
    plain = [(k, v) for k, v in wanted.items() if k != "env"]
    notes = []
    for k, v in plain:
        if s.get(k) != v:
            notes.append("%s %s -> %s" % (k, s.get(k), v))
            s[k] = v
    key_claims = [owned.claim("key", [k], v, "core") for k, v in plain]  # what is written below is claimed with it
    warnings = []
    if isinstance(wanted.get("env"), dict) and wanted["env"]:
        env = s.setdefault("env", {})
        if not isinstance(env, dict):  # hand-edited into a shape Claude Code rejects too: not ours to fix
            warnings.append("! env is not an object, left alone")
        else:
            for k, v in wanted["env"].items():
                if env.get(k) != v:
                    notes.append("env %s=%s" % (k, v))
                    env[k] = v
                key_claims.append(owned.claim("key", ["env", k], v, "core"))
    hook_notes, hook_warnings, claims = reconcile_owned(s, CLAUDE, USER_SETTINGS)
    notes += hook_notes
    warnings += hook_warnings
    deny_notes, deny_warnings = deny_secret_files(s)
    notes += deny_notes
    if not deny_warnings:  # a permissions or deny of the wrong shape was left alone: nothing of ours is in it
        key_claims += [owned.claim("item", ["permissions", "deny", r], r, "core") for r in SECRET_DENY]
        notes += prune_deny(s, owned.previous(USER_SETTINGS)[0], key_claims)
    n = sum(1 for row in USER_HOOKS if CLAUDE in row[5])
    current = ["%s=%s" % kv for kv in plain] + [
        "%d hooks" % n,
        "%s warded off" % ", ".join(HOOK_WARDS[CLAUDE]), "%d secret-read deny rules" % len(SECRET_DENY)]
    line = _commit(ctx, USER_SETTINGS, s, notes, ", ".join(current), warnings + deny_warnings)
    owned.record(USER_SETTINGS, claims + key_claims, ctx.apply)
    return line


def codex_commands():
    """The commands forge ever wrote into ~/.codex/hooks.json: every row of the code's table and every
    `user_hooks` row of config/forge.json that lists codex, whether the row is on or off (both the rendered
    Codex `command` and any legacy exec-form identity)."""
    rows = list(_CODE_ROWS) + [row for row, _ in _config_rows()]
    out = set()
    for row in rows:
        if CODEX in row[5]:
            out.add(_agent_line(row[1], CODEX))
            out.add(row[1])
    return out


def drop_codex_entries(doc):
    """Take out of doc["hooks"] every entry whose command EQUALS one of codex_commands(), whatever its
    matcher, timeout or event; returns one note per event changed. A group or an event left empty by it
    goes too. Everything else stays as it is: a foreign entry (one that only shares a script name
    included), a malformed part, another key."""
    notes = []
    hooks = doc.get("hooks")
    if not isinstance(hooks, dict):
        return notes
    ours = codex_commands()
    for event, groups in list(hooks.items()):
        if not isinstance(groups, list):
            continue
        removed = _strip(hooks, event, groups, lambda c: c in ours)
        if removed:
            notes.append("dropped %d forge hook(s) (%s)" % (removed, event))
    return notes


def write_codex_hooks(ctx):
    """~/.codex/hooks.json, by config/forge.json's `codex_harness` (lib.codex_harness).

    True: Codex is configured like Claude Code, the USER_HOOKS rows that list CODEX are mirrored into
    the file (reconcile) and HOOK_WARDS[CODEX] is taken out. False, the default: no row is written and
    the entries forge wrote there are taken out (drop_codex_entries), the rest left as it is; a file that
    is absent stays absent, and one with no entry of forge's is not rewritten. Codex off (integrations.codex):
    the switch is not read, the file is not read or written, and the line says so."""
    if not lib.on("codex"):
        return _not_run(lib.short(CODEX_HOOKS), "codex")
    s = lib.read_owned(CODEX_HOOKS)
    if lib.codex_harness():
        n = sum(1 for row in USER_HOOKS if CODEX in row[5])
        notes, warnings, claims = reconcile_owned(s, CODEX, CODEX_HOOKS)
        line = _commit(ctx, CODEX_HOOKS, s, notes, "%d hooks, %s warded off" % (n, ", ".join(HOOK_WARDS[CODEX])), warnings)
        owned.record(CODEX_HOOKS, claims, ctx.apply)
        return line
    line = _commit(ctx, CODEX_HOOKS, s, drop_codex_entries(s), "no hook of forge's")
    if owned.previous(CODEX_HOOKS)[0]:  # the entries those claims name are out: an empty record, never a first one
        owned.record(CODEX_HOOKS, [], ctx.apply)
    return line
