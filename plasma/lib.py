"""What every plasma component shares: where plasma is, the projects, reads and writes, the git
helpers, a run's scope and the write guard, one lock, one result format."""
import collections
import contextlib
import copy
import functools
import importlib.util
import ipaddress
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse

from . import adapters, sysutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.expanduser("~")
STACK = os.path.join(HOME, "stack")  # the person's own setup: config/ and skills/
MACHINE = os.path.join(HOME, ".plasma")  # plasma's engine, plugins, credentials, data, logs and state
STATE = os.path.join(MACHINE, "state")
LOCK = os.path.join(STATE, "sync.lock")
PROJECTS = os.path.join(STACK, "config", "projects")
# Codex's own convention for relocating ~/.codex. memory_doctor.py honoured it while the generator
# wrote ~/.codex/hooks.json regardless, so the two could read and write different files.
CODEX_HOME = os.environ.get("CODEX_HOME") or os.path.join(HOME, ".codex")
SETTINGS = os.path.join(STACK, "config", "plasma.json")
# The names `on()` accepts: what a stranger's plasma may switch off (.apex/durable/portable-design.md section 5): the optional harnesses of
# the adapter registry (plasma/adapters/), then the one that is not a harness. `consent` is the consent window
# (hooks/guard_tool_use.py --consent): absent counts as off, so adding it leaves the generated output unchanged until
# config/plasma.json turns it on.
try:
    INTEGRATIONS = adapters.integrations() + ("consent",)
except adapters.base.Refused as _e:
    sys.exit("! %s -- fix or remove the adapter file" % _e)
# The integrations the engine runs on Linux only for now (the README: they "stay Linux-only for now"): off Linux on() answers
# False for each whatever config/plasma.json says, so one shared file can keep them on for a Linux machine while another OS writes
# none of their rows, servers or config, and takes out only what plasma wrote (the off path of each). switched_on() is the file's word.
LINUX_ONLY_INTEGRATIONS = ("consent",)
# The registry servers an integration means: a project's `servers` entry of one is left out while the integration is off
# (mcp.runnable). None today; the table stays for the next integration that brings a server.
INTEGRATION_SERVERS = {}


def stack_dir(*parts):
    """A path inside the stack `~/stack` (config/, skills/), read from STACK at each call."""
    return os.path.join(STACK, *parts)


def world_dir():
    """The folder a toy world lives in: the one holding the checkout, or, when the engine is cloned inside the machine folder
    (`<home>/.plasma/engine`, the shape the install script and plugin zero make), the one holding the HOME that carries it."""
    engine = os.path.realpath(ROOT)
    if sysutil.is_inside(engine, os.path.realpath(MACHINE)):
        return os.path.dirname(os.path.realpath(HOME))
    return os.path.dirname(engine)


def machine_dir(*parts):
    """A path inside the machine folder `~/.plasma` (credentials/, data/, logs/, plugins/, state/), read from MACHINE at each call."""
    return os.path.join(MACHINE, *parts)


@functools.lru_cache(maxsize=None)
def _settings(path):
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        sys.exit("! config/plasma.json missing -- run bin/plasma init")
    except Exception as e:
        sys.exit("! config/plasma.json unreadable (%s)" % e)
    if not isinstance(doc, dict):
        sys.exit("! config/plasma.json unreadable (top level is %s, not an object)" % type(doc).__name__)
    table = doc.get("integrations")
    if isinstance(table, dict) and "hindsight" in table:
        sys.exit("! config/plasma.json: integrations.hindsight was removed, claude-mem-lite is the memory -- delete the key (a project that "
                 "wants Hindsight says so in its own `memory` field)")
    keep = doc.get("skill_keep")
    if isinstance(keep, dict) and "sets" in keep:
        sys.exit("! config/plasma.json: skill_keep.sets was removed, a set is a group folder of skills/ now (skills/<group>/<skill>/SKILL.md) "
                 "and `@group` in a skills list names it -- move each set's skills into a folder named for the set and delete the key")
    return doc


def settings():
    """config/plasma.json, the one data file the engine reads (.apex/durable/portable-design.md section 4),
    parsed once per path. Missing or unreadable is an exit 1 with a `!` line, never {}: an engine
    that read {} would switch every integration off and write from nothing. Each caller gets its own
    copy, so one that expands a table in place does not hand the next an expanded one. Not expanded
    here: `~`, `<ROOT>` and `@NAME` belong to the reader of the table that carries them."""
    return copy.deepcopy(_settings(SETTINGS))


settings.cache_clear = _settings.cache_clear


def switched_on(name):
    """Whether config/plasma.json switches the integration `name` on: the key is the JSON true, and anything else,
    absent included, is off. A name that is not in INTEGRATIONS is a ValueError, so a typo in a
    caller does not read as a quiet off."""
    if name not in INTEGRATIONS:
        raise ValueError("unknown integration %r (one of %s)" % (name, ", ".join(INTEGRATIONS)))
    table = settings().get("integrations")
    return isinstance(table, dict) and table.get(name) is True


def on(name):
    """Whether the integration `name` is on on this machine: switched on (switched_on) and, for one of
    LINUX_ONLY_INTEGRATIONS, this is Linux."""
    return switched_on(name) and (sysutil.LINUX or name not in LINUX_ONLY_INTEGRATIONS)


def common_skills_for(fn, skill_keep):
    """The common skills the project file `fn` (NAME.claude.json) keeps, read from a skill_keep table: skill_keep.common_skills
    less its common_opt_out row, none for a project in common_exclude. What skills.resolve_lists unions into a trimmed project,
    and what a project gets as its `skills_keep` when `plugins_keep` is written into a file that has none (an empty allowlist
    with trimming on would switch every global skill off, see skills.write_settings_local)."""
    if fn in (skill_keep.get("common_exclude") or []):
        return []
    out = (skill_keep.get("common_opt_out") or {}).get(fn) or []
    return [n for n in (skill_keep.get("common_skills") or []) if n not in out]


def codex_harness():
    """Whether Codex is configured like Claude Code: the integration `codex` is on AND the key
    `codex_harness` is the JSON true (anything else, absent included, is off). On, plasma writes its hook
    rows into ~/.codex/hooks.json and each project's MCP servers into .codex/config.toml; off, it writes
    neither and takes out only what it wrote itself. The key is not read while codex is off."""
    return on("codex") and settings().get("codex_harness") is True


def projects(skipped=None, raw=False):
    """{project name: its file's contents} for every config/projects/*.claude.json. A directory that is
    there but cannot be listed raises: glob swallowed the PermissionError and answered "no projects".
    One that is not there has none (a toy checkout, e.g. test_rotate_secret.py's).

    A project that cannot be read or is not a JSON object is left out: every caller calls .get on
    each project, and one `null` file raised AttributeError in may_write and resolve_project, so
    in every session start. Left out is not silent: each one is appended to `skipped` as
    (file name, reason), which session start shows, and the generator names it too ('! could not
    read'). So is one with a field of the wrong type (project_error): a `project_path` of 5 raised
    TypeError in resolve_project's realpath, in every session start too.

    A project with a `shared` field (a path inside its checkout) also gets the allowed fields of that file (shared_fields), read at every
    call, so an edit of the shared file shows at the next sync; `raw` leaves them out, as it leaves `~` unexpanded.

    A project's `plugins` (plasma/plugins.py) bring their skills, rules and directories into its lists after the shared file and before
    `<ROOT>` is expanded, so every reader sees the same ones; `raw` leaves them out too.

    Each project comes back resolved (resolved(): `~` and `<ROOT>` as this machine's paths). `raw` gives the files as
    written, for a writer of config/projects: what it writes back must keep the tokens, never this machine's paths."""
    out = {}
    try:
        names = sorted(os.listdir(PROJECTS))
    except FileNotFoundError:
        names = []
    for n in names:
        if n.endswith(".claude.json"):
            try:
                prof = read_owned(os.path.join(PROJECTS, n))
                why = project_error(prof)
                merged = prof
                if why is None:
                    from plasma import skills  # here, not at the top: plasma/skills.py imports this module
                    merged, why = with_shared(prof) if raw else skills.merged(prof, n)
                    why = why or project_error(merged)
            except Unreadable as e:
                why = e.reason
            if why is None:
                out[n[:-len(".claude.json")]] = prof if raw else skills.expand_keep(resolved(_with_plugins(merged)))
            elif skipped is not None:
                skipped.append((n, why))
    return out


# The data in config/ is shared by every machine, so it names a path under the home folder `~/...` and one under this checkout
# `<ROOT>/...`, never as one machine spells it. expand() reads a value for this machine, portable() writes a path back in that form.
def home_paths(path):
    """`path` and, when it is a symlink or sits behind one, its real path: the names a rule has to cover, since a tool may reach the
    folder by either (`~/stack` a link to a stack kept elsewhere)."""
    own = os.path.abspath(path)
    return list(dict.fromkeys([own, os.path.realpath(own)]))


ROOT_TOKEN = "<ROOT>"
STACK_TOKEN = "<STACK>"  # the person's own setup, ~/stack (config/, skills/): where a user hook or a rule names a file of it
TOKENS = (ROOT_TOKEN, STACK_TOKEN)
# A token names its folder only where the end of the value or a separator follows it: `<ROOT>xyz` would be a sibling folder of
# the checkout, so a value holding one is left as written (and refused where a path must be absolute, as the guards refuse it).
_ROOT_SIBLING = re.compile("(?:%s)" % "|".join(map(re.escape, TOKENS)) + r"[^/\\\s)'\":*;&|<>]")  # a shell operator ends the word too


def has_token(text):
    """Whether `text` names a path token (`<ROOT>` or `<STACK>`)."""
    return any(t in text for t in TOKENS)


def replace_tokens(text, root=None, stack=None):
    """`text` with each token replaced by its folder (`root`, None the checkout; `stack`, None ~/stack), as it is written. No guard: expand()
    and expand_command() decide whether a token is one."""
    return text.replace(ROOT_TOKEN, ROOT if root is None else root).replace(STACK_TOKEN, STACK if stack is None else stack)
# The permission rules whose body is a path: Claude Code reads `/x` there relative to the settings file and wants `//x` for an
# absolute one (sysutil.rule_path), so `<ROOT>` is never expanded into one; project_error refuses it, naming the absolute form.
PATH_RULE = re.compile(r"^(Read|Edit|Write|MultiEdit|NotebookEdit)\(")


def _home_word(value):
    return value == "~" or value.startswith("~/") or (sysutil.WINDOWS and value.startswith("~\\"))


def expand(value):
    """A value of the shared data as this machine reads it: a leading `~` (alone, `~/...`) is HOME and `<ROOT>` is this checkout.
    A value that starts with either is a path, and comes back normalised (os.path.normpath: this system's separators); one that names
    `<ROOT>` further in (a permission rule, `Bash(python3 <ROOT>/x.py:*)`) has it replaced in place, in forward slashes. Anything
    else, a value that is not a string included, comes back as it is, so data written with absolute paths reads exactly as it did:
    `~name/...` (no other user's home is read) and a `<ROOT>` followed by a name (_ROOT_SIBLING) too. Applied on read only: what it
    returns is never written into config/."""
    if not isinstance(value, str):
        return value
    if _home_word(value):
        return os.path.normpath(HOME + value[1:])
    if not has_token(value) or _ROOT_SIBLING.search(value):
        return value
    for token, folder in ((ROOT_TOKEN, ROOT), (STACK_TOKEN, STACK)):
        if value.startswith(token):
            rest = value[len(token):]
            if rest and rest[0] not in "/\\":  # `<ROOT>;x`: a sibling folder, left as written as the guards leave it (S1)
                return value
            return os.path.normpath(folder + replace_tokens(rest, ROOT.replace("\\", "/"), STACK.replace("\\", "/")))
    return replace_tokens(value, ROOT.replace("\\", "/"), STACK.replace("\\", "/"))


def portable(path):
    """The form a writer of config/ gives the absolute `path`: under this checkout `<ROOT>/...`, else under HOME `~/...` (the
    checkout first: it is usually under HOME), forward slashes after the token; any other path as it is. expand() of it is the
    same folder again."""
    real = os.path.realpath(path)
    for base, token in ((ROOT, ROOT_TOKEN), (HOME, "~")):
        base = os.path.realpath(base)
        try:
            inside = sysutil.is_inside(real, base)
        except ValueError:
            return path
        if inside:
            rel = os.path.relpath(real, base)
            return token if rel == "." else token + "/" + rel.replace("\\", "/")
    return path


def expand_command(command, root=None, stack=None):
    """A hook command with `<ROOT>` and `<STACK>` expanded (`root`, None is this checkout; `stack`, None is ~/stack). On Windows a command naming `<ROOT>` becomes an exec
    form (hook_command): the checkout's path may hold a space, and Claude Code lets a call through when it cannot start an unquoted
    shell line; FileNotFoundError when its program is on no absolute PATH folder. On POSIX, when the root holds whitespace or
    shell-special characters, each word is expanded and shell-quoted so paths stay one argument. A command that does not split as a
    plain word list (a shell operator, an open quote) is expanded in place, as everywhere else. Once split, a `~` or `~/...` word is
    HOME too: no shell reads it any more (an exec form, a quoted word)."""
    root = ROOT if root is None else root
    stack = STACK if stack is None else stack
    if not has_token(command) or _ROOT_SIBLING.search(command):  # `<ROOT>-evil/x.py` is no checkout path: as written (expand)
        return command
    if not sysutil.WINDOWS and not any(c.isspace() or c in "'\"$" for f in (root, stack) for c in f):
        return replace_tokens(command, root, stack)
    try:  # split as Windows quotes, so `<ROOT>\\hooks\\x.py` keeps its backslashes, then the quotes taken off
        words = [w[1:-1] if len(w) > 1 and w[0] == w[-1] and w[0] in "\"'" else w for w in shlex.split(command, posix=False)]
    except ValueError:
        words = None
    if not words or any(w in ("||", "&&", "|", ";", ">", "<", "&") for w in words):
        return replace_tokens(command, root, stack)
    expanded = [HOME + w[1:] if _home_word(w) else replace_tokens(w, root, stack) for w in words]
    if sysutil.WINDOWS:
        return hook_command(*expanded)
    return " ".join(shlex.quote(w.replace("\\", "/")) for w in expanded)


def _hook_words(h):
    """(program, words) of a project hook entry that names `<ROOT>`, else None: its exec form's command and args, or its shell
    line's words (None too for a line that does not split)."""
    if not (isinstance(h, dict) and isinstance(h.get("command"), str) and has_token(h["command"] + str(h.get("args")))):
        return None
    if isinstance(h.get("args"), list):
        return [h["command"]] + [a for a in h["args"] if isinstance(a, str)]
    try:
        words = [w.strip("\"'") for w in shlex.split(h["command"], posix=False)]
    except ValueError:
        return None
    return words or None


def _hook_program_error(hooks):
    """Why a project's `hooks` cannot be written on this machine, or None. On Windows a hook naming `<ROOT>` is written in exec form,
    and its program must be the interpreter (`python3`), an absolute path or a program on an absolute PATH folder: a bare name would
    be started from the current folder (hooks._expand refuses the same in user_hooks)."""
    if not sysutil.WINDOWS or not isinstance(hooks, dict):
        return None
    for groups in hooks.values():
        for g in groups if isinstance(groups, list) else []:
            for h in g.get("hooks") if isinstance(g, dict) and isinstance(g.get("hooks"), list) else []:
                words = _hook_words(h)
                prog = words[0] if words else None
                if prog and prog != "python3" and sysutil.find_program(replace_tokens(prog)) is None:
                    return ("hooks: `%s` is on no absolute PATH folder, and Windows would start a bare name from the current folder -- "
                            "install it, or write its full path in the command" % prog)
    return None


def _resolved_hooks(hooks):
    """A project's `hooks` ({event: [group]}) with each entry that names `<ROOT>` expanded as config/plasma.json's user_hooks are
    (expand_command), its fields as hook_fields gives them: an exec form (`command` and `args`) on Windows, its program resolved
    there, never a bare name. One whose program cannot be found here is left as written, `<ROOT>` and all, for project_error to
    refuse (_hook_program_error). A shape it does not know is left as it is, for project_error and the merge to name."""
    out = {}
    for event, groups in hooks.items():
        if not isinstance(groups, list):
            out[event] = groups
            continue
        new_groups = []
        for g in groups:
            if not (isinstance(g, dict) and isinstance(g.get("hooks"), list)):
                new_groups.append(g)
                continue
            entries = []
            for h in g["hooks"]:
                if isinstance(h, dict) and isinstance(h.get("command"), str) and has_token(h["command"] + str(h.get("args"))):
                    try:
                        if isinstance(h.get("args"), list):
                            words = [expand(w) for w in [h["command"]] + h["args"]]
                            cmd = hook_command(*words) if sysutil.WINDOWS else json.dumps(words, ensure_ascii=False)
                        else:
                            cmd = expand_command(h["command"])
                    except FileNotFoundError:
                        entries.append(h)
                        continue
                    fields, kept = hook_fields(cmd), h
                    h = {}
                    for k, v in kept.items():  # the entry's own key order, `args` right after `command`
                        if k == "command":
                            h.update(fields)
                        elif k != "args":
                            h[k] = v
                entries.append(h)
            new_groups.append(dict(g, hooks=entries))
        out[event] = new_groups
    return out


def resolved(prof):
    """A copy of the project `prof` as this machine reads it (expand): `project_path`, the paths of
    `permissions.additionalDirectories`, the string values of `env`, `<ROOT>` in each `permissions.allow` rule that is not a path rule
    (PATH_RULE: project_error refuses one), and the commands of `hooks` (expand_command, as config/plasma.json's user_hooks are).
    `deny` and `ask` are not expanded either: project_error refuses `<ROOT>` there. A value of another type is left as it is, for
    project_error to name. Never written back: lib.projects(raw=True) is the files as written."""
    if not isinstance(prof, dict):
        return prof
    out = dict(prof)
    if "project_path" in out:
        out["project_path"] = expand(out["project_path"])
    if isinstance(out.get("env"), dict):
        out["env"] = {k: expand(v) for k, v in out["env"].items()}
    perms = out.get("permissions")
    if isinstance(perms, dict):
        perms = dict(perms)
        if isinstance(perms.get("allow"), list):
            perms["allow"] = [v if isinstance(v, str) and PATH_RULE.match(v) else expand(v) for v in perms["allow"]]
        if isinstance(perms.get("additionalDirectories"), list):
            perms["additionalDirectories"] = [expand(v) for v in perms["additionalDirectories"]]
        out["permissions"] = perms
    if isinstance(out.get("hooks"), dict):
        out["hooks"] = _resolved_hooks(out["hooks"])
    return out


def _rule_error(perms):
    """Why `permissions` carries a rule plasma cannot write on every machine, or None: `<ROOT>` in a deny or ask rule (a rule that
    matched nothing would let the call through) or in a path rule anywhere (Claude Code reads `/x` there relative to the settings
    file). Such a rule is written with the absolute path, `//abs/...` in a path rule."""
    if not isinstance(perms, dict):
        return None
    for key in ("allow", "deny", "ask"):
        for rule in perms.get(key) if isinstance(perms.get(key), list) else []:
            if isinstance(rule, str) and has_token(rule) and (key != "allow" or PATH_RULE.match(rule)):
                token = ROOT_TOKEN if ROOT_TOKEN in rule else STACK_TOKEN
                return ("permissions.%s rule %r names %s: a deny or ask rule, and a Read/Edit/Write rule anywhere, is written with "
                        "the absolute path (//abs/... in a path rule), never %s" % (key, rule, token, token))
    return None


# The type of every project field the generator reads, when the field is present: absent is each
# reader's own default, and null is never one. A pair is a container and the type of its items (a
# list) or of its values (an object); a frozenset is a choice of types. project_error checks a
# project against it once, so the components can trust what they .get(); a field plasma starts
# reading gets its row here.
PROJECT_FIELDS = {
    "project": str, "project_path": str,
    # "bots": the file is one setup for every folder directly below its project_path (setup_folders), not a project. It holds only BOTS_FIELDS.
    "type": str,
    "servers": (list, str), "skills_keep": (list, str), "plugins_keep": (list, str),
    # plasma's own plugins (folders of plugins/ with a plasma-plugin.json, plasma/plugins.py), not Claude Code's (plugins_keep): never a
    # field of the shared file, since a plugin brings permission rules.
    "plugins": (list, str),
    # {plugin name: table}, laid over the stack's `plugin_settings` table of that plugin (plugins.document). Not in SHARED_FIELDS: which
    # models run is each member's own choice.
    "plugin_settings": dict,
    "mcpjson_approved": (list, str), "mcpjson_disabled": (list, str),
    # Absolute paths or globs of the CLAUDE.md files this project must not load, written whole as `claudeMdExcludes` into its
    # settings.local.json: for a project nested in another one's folder, the file of the folder above (it has to be named: a
    # glob over the folder would match the project's own file too).
    "claude_md_excludes": (list, str),
    "env": (dict, str), "permissions": dict, "hooks": dict,
    "frozen": bool, "ui": bool, "writes_tracked_files": bool, "enableAllProjectMcpServers": bool, "command_guard": bool,
    "worktree_guard": frozenset({bool, dict}),
    "verdict_command": str,
    # The project whose claude-mem-lite store this one shares (plasma/memory.py lite_store_name checks it is a slug); null
    # is the key absent there, the one field where it is.
    "memory_lite_store": frozenset({str, type(None)}),
    # The project's Hindsight: {"backend": "hindsight", "url", "bank", "token": "${NAME}"?}, its keys in MEMORY_KEYS. A loopback url is a
    # Hindsight that runs on the machine that runs the project, any other a server; plasma/memory.py wires it where the client is staged.
    "memory": dict,
    # {"branches": [str], "commands": [str]}: what the consent window treats as production. The shape is the guard's
    # (production_error), asked from project_error so there is one definition.
    "production": dict,
    # The framework (2.2): `framework` is its level-1 switch, `factory` its mode, `factory_ui_bugs` sends mechanical UI
    # fixes to the factory, `checks` is the gate's recipe and `protected_paths` the globs that always go to a person.
    "framework": bool, "factory": str, "factory_ui_bugs": bool,
    # false: the project keeps its framework documents out of its git history on purpose, so plasma writes and checks no
    # ignore block there (plasma/ignoreblock.py) and takes out one it wrote earlier. Default true.
    "framework_ignore_block": bool,
    "checks": (list, str), "protected_paths": (list, str),
    # No effect: the value is checked and written nowhere; a shared file that still sets it is accepted.
    "linear_project": str,
    # The name of the secret in credentials/secrets.json that fills env.LINEAR_API_KEY in this project's sessions, when it is not
    # LINEAR_API_KEY (a project whose issues live in another Linear workspace than the owner's).
    "linear_key": str,
    # A path inside the project's checkout (relative, no ..) of a JSON file the team commits: its SHARED_FIELDS are the project's too.
    "shared": str,
    # Fields the apex plugin reads from .claude/apex.json (plasma/plugins.py writes them): `checks_quick` the
    # build commands `apex wave` runs, `default_branch_protected` where `.apex/` lives, `ui_image` the factory's UI image,
    # `app_run` how the UI walk starts and stops the app. The shapes of the two objects are in APP_RUN_FIELDS and UI_IMAGE_KEYS,
    # checked by _object_error.
    "checks_quick": (list, str), "default_branch_protected": bool, "ui_image": dict, "app_run": dict,
    # `wave_ci` turns on apex's CI after every wave (off by default: CI minutes cost money on a private repository).
    "wave_ci": bool,
    # Shell commands (e.g. ["npm ci"]) the framework runs inside each worktree it makes, before any check runs there: a
    # fresh worktree has none of the project's installed dependencies. `apex wave setup` runs them; each must name something.
    "worktree_setup": (list, str),
    # The seconds a check of the project may run before apex stops it (apex's own default is 1200): a project whose suite needs longer sets it.
    # A positive whole number of at most 7 days (apex's MAX_CHECK_TIMEOUT_S); project_error rejects a bool, which is an int in Python.
    "check_timeout_s": int,
    # The profiles a session of the project can run with (plasma/profiles.py): {"default": label, "offered": {name: row}}. Its shape
    # and its names are checked by profiles.shape_error, asked from project_error below.
    "profiles": dict,
    # The nested git repositories of a workspace project, {subproject: {"path": relative to the workspace, + the keys of REPO_LISTS}}:
    # apex works each in worktrees of its own repo. Each entry is checked by _repos_error.
    "repos": dict,
    # true: the project is worked by a team, which apex reads from project.team of .claude/apex.json (written only when true).
    "team": bool,
    # true: the project keeps its apex documents on their own branch (apex-docs), which apex reads from project.docs_branch of
    # .claude/apex.json (written only when true). It changes no tracked file: plasma's ignore block is the same either way.
    "docs_branch": bool,
}
# The list-of-strings keys a `repos` entry may carry besides `path`, the same fields the workspace itself has; one a repo leaves out is
# not written, so apex reads it as its default and never as the workspace's value.
REPO_LISTS = ("checks", "checks_quick", "worktree_setup", "protected_paths")
# What a shared file (a project's `shared` field) may set: the project's shape and its checks, never a hook, a permission, an
# environment variable, a plugin or an MCP server, which run or allow something on every member's machine (each member lists their own
# servers in their own project file). A `_` key is a note. `plugins` is honoured only for a plugin installed on this machine (plasma/plugins.py
# reads nothing of one that is not, and installs nothing). `framework` stays here only so that a shared `framework: true` is read and refused
# with the line that replaces it (project_error), as in a project file.
SHARED_FIELDS = ("framework", "factory", "factory_ui_bugs", "checks", "checks_quick", "worktree_setup", "protected_paths",
                 "linear_project", "check_timeout_s", "default_branch_protected", "skills_keep", "team", "docs_branch", "plugins")
# The names of the secrets that `linear_key` may point at: it is written into a `${NAME}` that settings.local.json resolves.
SECRET_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# The keys of the `app_run` object field: (key, type, required, may be empty). The type `float` stands for a positive finite number, int or
# float, never a bool. `url` is the base address the walk appends each screen's path to; `ready` is a text only the logged-in app shows,
# `ready_timeout_s` the seconds the walk waits for it; `login`, when set, is the command that signs a demo session in. No `container`:
# the walk runs in none.
APP_RUN_FIELDS = (("up", str, True, False), ("run", str, True, True), ("down", str, True, False), ("url", str, True, False),
                ("login", str, False, False), ("ready", str, False, False), ("ready_timeout_s", float, False, True))
# The keys of the `ui_image` object field: (key, type, required, may be empty). 00-division.md 3.4.
UI_IMAGE_KEYS = (("dockerfile", str, True, False), ("expect", str, True, False))
# The keys of the `memory` object field. `token` is the name of a secret in the form `${NAME}`, never a value (SECRET_REF).
MEMORY_KEYS = (("backend", str, True, False), ("url", str, True, False), ("bank", str, True, False), ("token", str, False, False))
SECRET_REF = re.compile(r"^\$\{\w+\}$")  # the form skills.write_settings_local resolves from credentials/secrets.json (mcp.VARRE)
# The values a string field may hold, checked after its type. Kept beside PROJECT_FIELDS and read only for a field
# that has a row there, so a field without its row is not checked at all.
PROJECT_CHOICES = {"factory": ("off", "trial"), "type": ("bots",)}
# What a bots file may hold. A list of what is allowed, so that a field added later is refused there until somebody decides.
BOTS_FIELDS = ("type", "project", "project_path", "command_guard", "plugins", "permissions", "frozen")
# The manifest keys of a plugin that writes about a repository or needs a secret: a bots file may not list one.
_BOTS_PLUGIN_KEYS = ("settings", "ignore", "worktrees", "env")
_TYPE_NAMES = {str: "string", bool: "boolean", list: "list", dict: "JSON object", float: "positive number", int: "positive whole number",
               type(None): "null"}


def is_bots(prof):
    """Whether `prof` is a bots file: one setup for every folder directly below its project_path."""
    return prof.get("type") == "bots"


def _bots_error(prof):
    """None when the bots file `prof` holds only what one may hold, else why not."""
    from plasma import plugins  # here, not at the top: plasma/plugins.py imports this module
    for field in PROJECT_FIELDS:
        if field in prof and field not in BOTS_FIELDS:
            return "%s: a bots file may not set it (it may set: %s)" % (field, ", ".join(BOTS_FIELDS))
    for name in prof.get("plugins", ()):
        spec, _ = plugins.load(name)
        asks = [k for k in _BOTS_PLUGIN_KEYS if spec and spec[k]]
        if asks:
            return "plugins: a bots file may not list %s, whose manifest has %s" % (name, ", ".join(asks))
    return None


def worktree_guard_on(prof):
    """Whether plasma wires the worktree guard for this project: `"worktree_guard": true`, or an
    object (its parameters, which hooks/worktree_guard.py reads) unless it says `"on": false`. An
    object with "on": false declares where the project's worktrees live without the guard."""
    v = prof.get("worktree_guard")
    return v is True or (isinstance(v, dict) and v.get("on", True) is True)


@functools.lru_cache(maxsize=None)
def _hook_check(field, script):
    """`<field>_error` of hooks/<script>, the one definition of a valid `field`: the hook reads the same field at run
    time. Loaded by path and not imported by name: hooks/ is not a package, and the module is read only when a project
    carries the field. A file that is missing or cannot be loaded makes every value of the field invalid with one error
    naming it (projects() then reports the project as skipped), never a traceback out of every projects() caller."""
    try:
        check = getattr(load_module("plasma_" + script[:-3], os.path.join(ROOT, "hooks", script)), field + "_error")
        if not callable(check):
            raise TypeError("%s_error is not a function" % field)
    except Exception as e:
        why = ("%s was not checked: hooks/%s could not be loaded (%s: %s) -- restore it (git checkout hooks/%s)"
               % (field, script, type(e).__name__, re.sub(r"\s+", " ", str(e))[:160], script))
        return lambda value: why
    return check


def _object_error(field, obj, keys):
    """None when the object `obj` of project field `field` has exactly the `keys` rows' shape, else why not."""
    known = {k for k, *_ in keys}
    for key, kind, required, may_be_empty in keys:
        if key not in obj:
            if required:
                return "%s.%s is missing" % (field, key)
            continue
        v = obj[key]
        if kind is float:
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
                return "%s.%s is not a %s" % (field, key, _TYPE_NAMES[kind])
            continue
        if not isinstance(v, kind):
            return "%s.%s is not a %s" % (field, key, _TYPE_NAMES[kind])
        if kind is str and not may_be_empty and not v.strip():
            return "%s.%s is empty" % (field, key)
    extra = sorted(set(obj) - known)
    if extra:
        return "%s.%s is not a key of %s (known: %s)" % (field, extra[0], field, ", ".join(sorted(known)))
    return None


def _repos_error(repos):
    """None when every entry of the project's `repos` is an object with a relative `path` that stays inside the workspace and only the
    REPO_LISTS keys besides, else why not, naming the field as `repos.<name>.<key>`."""
    for name, entry in repos.items():
        at = "repos.%s" % name
        if not isinstance(entry, dict):
            return "%s is not a JSON object" % at
        path = entry.get("path")
        if not isinstance(path, str) or not path.strip():
            return "%s.path is missing or not a string" % at
        if os.path.isabs(path) or ".." in path.replace("\\", "/").split("/"):
            return "%s.path is not a relative path without .." % at
        for key, v in entry.items():
            if key == "path":
                continue
            if key not in REPO_LISTS:
                return "%s.%s is not a key of a repos entry (known: path, %s)" % (at, key, ", ".join(REPO_LISTS))
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                return "%s.%s is not a list of strings" % (at, key)
            if any(not x.strip() for x in v):  # apex's config._strings refuses a blank entry in every one of these lists
                return "%s.%s has an empty entry" % (at, key)
    return None


def _this_computer(host):
    """Whether `host` of a URL is this computer's own address: `localhost`, 127.0.0.0/8 or `::1`."""
    try:
        return host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:  # a name
        return False


def shared_fields(prof):
    """(the SHARED_FIELDS that the file named by the project's `shared` field sets, None), or (None, why not): the path leaves the
    checkout, the file is missing, is not a JSON object, sets a field outside SHARED_FIELDS, or sets one the project file sets too (one
    home for each field). Read whole at every call, never cached."""
    rel = prof["shared"]
    if not rel.strip() or os.path.isabs(rel) or ".." in rel.replace("\\", "/").split("/"):
        return None, "shared %r is not a relative path inside the project without .." % rel
    base = os.path.realpath(expand(prof.get("project_path") or ""))
    path = os.path.realpath(os.path.join(base, rel))
    try:
        inside = sysutil.is_inside(path, base)
    except ValueError:  # a Windows alternate data stream: no answer is safe
        inside = False
    if not inside:
        return None, "shared %r leaves the project (a link out of it?)" % rel
    doc, err = json_or_error(path)
    if err is not None:
        return None, "the shared file %s cannot be read (%s)" % (rel, err)
    if not isinstance(doc, dict):
        return None, "the shared file %s is not a JSON object" % rel
    fields = {}
    for key, value in doc.items():
        if key.startswith("_"):
            continue
        if key == "servers":
            return None, ("the shared file %s sets servers, which it may not: each member lists the MCP servers in their own project "
                          "file (config/projects/NAME.claude.json), never in a file the team commits" % rel)
        if key not in SHARED_FIELDS:
            return None, "the shared file %s sets %s, which it may not (it may set: %s)" % (rel, key, ", ".join(SHARED_FIELDS))
        if key in prof and key != "plugins":  # the one field that adds up: a member lists plugins of their own beside the team's
            return None, "%s is set in the project file and in the shared file %s: it has one home, the shared file" % (key, rel)
        fields[key] = value
    return fields, None


def with_shared(prof):
    """(`prof` with the fields of its shared file added, None), or (`prof`, why not) when the shared file is refused (shared_fields).
    A project without `shared` comes back as it is, and so does one whose checkout is not on this machine (the file is not
    there to read: the callers' "not on this machine" path answers, as for a plain project). `prof` must have passed project_error:
    `shared` is then a string."""
    if "shared" not in prof or not os.path.isdir(expand(prof.get("project_path") or "")):
        return prof, None
    fields, why = shared_fields(prof)
    if why:
        return prof, why
    if isinstance(fields.get("plugins"), list) and all(isinstance(p, str) for p in fields["plugins"]):  # else project_error names it
        fields["plugins"] = list(dict.fromkeys(list(prof.get("plugins") or []) + fields["plugins"]))
    return {**prof, **fields}, None


def unknown_fields(prof):
    """One line naming the fields of `prof` that nothing reads, each with the closest known name, or None: a typo, or a field of a newer
    plasma, so never a refusal. A name that begins with `_` is a note, or a key the loader adds (skills.layered). A plugin the project
    lists brings fields too: its manifest's `env` says which one names the secret of a variable (plugins.with_env)."""
    from plasma import plugins, suggest
    specs = [plugins.load(n)[0] for n in prof.get("plugins") or []]
    known = set(PROJECT_FIELDS).union(*(spec["env"].values() for spec in specs if spec)) - {None}
    odd = sorted(f for f in prof if f not in known and not f.startswith("_"))
    if not odd:
        return None
    near = [(f, suggest.closest(f, known)) for f in odd]
    return "this plasma does not know the field %s: nothing reads it" % ", ".join(
        "%s (did you mean %s?)" % (f, n) if n else f for f, n in near)


def project_error(prof):
    """None when every PROJECT_FIELDS field `prof` carries has its type, else the first that does
    not, as "<field> is not a <type>"."""
    if not isinstance(prof, dict):
        return "the project is not a JSON object"
    for field, kind in PROJECT_FIELDS.items():
        if field not in prof:
            continue
        if isinstance(kind, frozenset):
            if not isinstance(prof[field], tuple(kind)):
                return "%s is not a %s" % (field, " or a ".join(sorted(_TYPE_NAMES[k] for k in kind)))
            continue
        kind, item = kind if isinstance(kind, tuple) else (kind, None)
        v = prof[field]
        if not isinstance(v, kind) or (item and not all(isinstance(x, item) for x in (
                v.values() if isinstance(v, dict) else v))):
            return "%s is not a %s%s" % (field, _TYPE_NAMES[kind], " of %ss" % _TYPE_NAMES[item] if item else "")
        if field in PROJECT_CHOICES and v not in PROJECT_CHOICES[field]:
            return "%s is not %s" % (field, " or ".join('"%s"' % c for c in PROJECT_CHOICES[field]))
    if is_bots(prof):
        why = _bots_error(prof)
        if why:
            return why
    if prof.get("framework") is True:  # a project file or a shared file
        return 'framework: true is not read any more: list the plugin instead, plugins: ["apex"]'
    if "plugins" in prof:
        from plasma import plugins  # here, not at the top: plasma/plugins.py imports this module
        why = plugins.list_error(prof["plugins"])
        if why:
            return why
    if "plugin_settings" in prof:
        from plasma import plugins
        why = plugins.overlay_error(prof["plugin_settings"])
        if why:
            return why
    if "production" in prof:
        why = _hook_check("production", "consent_guard.py")(prof["production"])
        if why:
            return why
    if "profiles" in prof:
        from plasma import profiles  # here, not at the top: plasma/profiles.py imports this module
        why = profiles.shape_error(prof["profiles"])
        if why:
            return why
    # The command is written into the project's CLAUDE.md as an instruction: an empty one names nothing.
    if "verdict_command" in prof and not prof["verdict_command"].strip():
        return "verdict_command is empty"
    # An empty name is a mistake in the file that sets it, though plasma writes the field nowhere.
    if "linear_project" in prof and not prof["linear_project"].strip():
        return "linear_project is empty"
    if "linear_key" in prof and not SECRET_NAME.match(prof["linear_key"]):
        return "linear_key %r is not the name of a secret (letters, digits and _)" % prof["linear_key"]
    if any(not c.strip() for c in prof.get("claude_md_excludes", ())):
        return "claude_md_excludes has an empty path"
    # Claude Code matches the patterns against absolute file paths: a relative or ~ entry silently matches nothing, and neither does
    # a single * (it does not cross /); a bare ** would hide the project's own file. So an entry starts with / or **/.
    for c in prof.get("claude_md_excludes", ()):
        if not c.startswith(("/", "**/")):
            return "claude_md_excludes entry %r is not absolute: it must start with / or **/" % c
    # The guards refuse a project_path that is not absolute after the expansion (`~name/x`, `<ROOT>x`, `rel/x`): so does every reader.
    pp = prof.get("project_path")
    if isinstance(pp, str) and pp and not os.path.isabs(expand(pp)):
        return "project_path %r is not absolute: write it absolute, ~/... or <ROOT>/..." % pp
    if "repos" in prof:
        why = _repos_error(prof["repos"])
        if why:
            return why
    if any(not c.strip() for c in prof.get("worktree_setup", ())):
        return "worktree_setup has an empty command"
    if "check_timeout_s" in prof and (isinstance(prof["check_timeout_s"], bool) or not 0 < prof["check_timeout_s"] <= 7 * 24 * 3600):
        return "check_timeout_s is not a positive whole number of seconds, at most 604800 (7 days)"
    for field, keys in (("app_run", APP_RUN_FIELDS), ("ui_image", UI_IMAGE_KEYS)):
        if field in prof:
            why = _object_error(field, prof[field], keys)
            if why:
                return why
    if "memory" in prof:
        mem = prof["memory"]
        why = _object_error("memory", mem, MEMORY_KEYS)
        if why:
            return why
        if mem["backend"] != "hindsight":
            return 'memory.backend is not "hindsight" (claude-mem-lite is `plugins_keep`, not a `memory` field)'
        try:
            parsed = urllib.parse.urlsplit(mem["url"])
        except ValueError:  # no message here repeats the address: it may hold a secret, and so may this error
            return "memory.url cannot be read as an address"
        if parsed.username is not None or parsed.password is not None:
            return "memory.url must not carry a username or password -- put the credential in memory.token (${NAME})"
        if "?" in mem["url"] or "#" in mem["url"]:
            return ("memory.url must not carry a query (?) or a fragment (#): plasma adds /health to it -- a credential goes in memory.token "
                    "(${NAME})")
        if not parsed.hostname or parsed.scheme != "https" and not (parsed.scheme == "http" and _this_computer(parsed.hostname)):
            return "memory.url is not an https:// address (http:// is only for this computer: localhost, 127.0.0.0/8 or ::1)"
        if "token" in mem and not SECRET_REF.match(mem["token"]):
            return "memory.token is not the name of a secret in the form ${NAME}"
    # The Dockerfile lives in config/factory-images/<project>/ of plasma: a name inside it, never a way out.
    if "ui_image" in prof:
        name = prof["ui_image"]["dockerfile"]
        if os.path.isabs(name) or ".." in name.replace("\\", "/").split("/"):
            return "ui_image.dockerfile is not a relative name without .."
    # What the hook would refuse makes it refuse every call in a worktree. A boolean needs no look, so the hook is not loaded for it, and
    # with `"on": false` it is not wired (an `on` that is no boolean is one of the things it refuses).
    params = prof.get("worktree_guard")
    if isinstance(params, dict) and params.get("on") is not False:
        why = _hook_check("worktree_guard", "worktree_guard.py")(params)
        if why:
            return why
    # A guard's command is `--project <project>` (skills.guard_command), and the hook reads the
    # project or guard config by that name: without it sync wrote `--project None`.
    for guard, on in (("command_guard", prof.get("command_guard") is True), ("worktree_guard", worktree_guard_on(prof))):
        if on and not prof.get("project"):
            return "project is missing, and %s is on (its command names the project)" % guard
    return _rule_error(prof.get("permissions")) or _hook_program_error(prof.get("hooks"))


def _with_plugins(prof):
    """`prof` with what the plugins it lists bring (plugins.merge) and the Hindsight server its `memory` field brings where the client is
    staged (memory.with_server), so every reader of `servers` sees it; it has passed project_error, so `plugins` is a list of names."""
    from plasma import memory, plugins  # here, not at the top: both import this module
    return memory.with_server(plugins.merge(prof, prof["plugins"]) if prof.get("plugins") else prof)


def short(path):
    """`path` with HOME written ~, the form every status line prints it in."""
    return path.replace(HOME, "~")


def dumps(data, ensure_ascii=False):
    """The JSON text plasma compares documents in, to tell whether there is anything to write: the
    bytes write_json writes by default (two-space indent, non-ASCII kept, no trailing newline)."""
    return json.dumps(data, ensure_ascii=ensure_ascii, indent=2)


class Unreadable(ValueError):
    """A file plasma merges into and rewrites whole, or must read to decide, could not be read: the
    caller leaves it alone. A ValueError, so may_write()'s `except (OSError, ValueError)` still
    refuses on one (no handler in the generator (plasma/sync.py and its components) catches ValueError broadly). Callers print
    their own line from .path and .reason: each wording is output, and the path appears once."""

    def __init__(self, path, reason):
        super().__init__("%s unreadable (%s)" % (path, reason))
        self.path, self.reason = path, reason


def read_json(path, default=None, quiet=False):
    """A source plasma reads and does not rewrite (the registry, a project): missing is `default`
    ({} when None), and so is one that cannot be read or parsed, after a warning line -- one bad
    source must not stop the run. `quiet` drops the line, for a caller that must print nothing
    (a doctor's --hook). Never for a file plasma merges into and writes back: that is read_owned."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default if default is not None else {}
    except Exception as e:
        if not quiet:
            print("  ! could not read %s: %s" % (path, e))
        return default if default is not None else {}


def read_text(path):
    """The text of `path`, newlines untranslated; None for a file that is not there; Unreadable for any
    other failure to read it (not UTF-8, a directory, no permission)."""
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            return fh.read()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as e:
        raise Unreadable(path, str(e)) from e


def read_owned(path, missing={}):
    """read_json for a file whose other keys belong to someone else (~/.claude.json, settings.json,
    ~/.codex/hooks.json, settings.local.json): missing is a copy of `missing` (callers mutate what
    they get, and the default is shared), anything else unreadable raises Unreadable, and the
    caller leaves the file alone. It used to be that a truncated ~/.claude.json came back from the
    lenient load() as {} and --apply wrote back only plasma's keys -- oauthAccount, trust and every
    other project's history gone, with a once-ever .bak long stale. A top level that is not an
    object is unreadable too: a null ~/.claude.json crashed the run, and a null hooks.json was
    replaced whole. The exception read_owned caught is the Unreadable's __cause__."""
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        return copy.copy(missing)
    except Exception as e:
        raise Unreadable(path, str(e)) from e
    if not isinstance(doc, dict):
        raise Unreadable(path, "top level is %s, not an object" % type(doc).__name__)
    return doc


def json_or_error(path):
    """(the parsed JSON of `path`, None), or (None, the OSError or ValueError that reading or parsing it raised:
    FileNotFoundError for a missing file; UnicodeDecodeError and JSONDecodeError are ValueErrors). Read as UTF-8, no shape
    check: each caller checks its own shape and words each failure its own way. Any other exception (a path of None) is
    the caller's bug and is raised."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh), None
    except (OSError, ValueError) as e:
        return None, e


def load_module(name, path):
    """The Python file `path` as a module called `name`, loaded by path: hooks/ and scripts/ are no packages. Every call
    runs the file afresh and nothing goes into sys.modules; a caller that wants one copy caches it."""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def unreadable_projects(skipped):
    """{project name: why} of the (file name, why) pairs projects() appended to `skipped`."""
    return {f[:-len(".claude.json")]: why for f, why in skipped}


def no_project(name, known, skipped):
    """Why `name` is none of the projects `known`: its file was left out (`skipped`, projects()), or there is none."""
    why = unreadable_projects(skipped).get(name)
    if why:
        return "config/projects/%s.claude.json: %s -- nothing done; fix the file and run this again" % (name, why)
    return "unknown project: %s (known: %s)" % (name or "(none given)", ", ".join(sorted(known)))


def hook_entries(doc):
    """Every hook a hooks.json manifest registers, as ([(event, group index, hook index, hook)],
    malformed). The indexes are positions in the ORIGINAL arrays -- Codex builds its trust key
    "<manifest>:<event>:<group>:<hook>" from them -- so a bad entry is skipped and counted, never
    filtered out first. A falsy `hooks`, event or group list is no entries; a value of the wrong
    type at any depth counts as one malformed entry and is not descended into. The caller decides
    what a nonzero count means (a doctor: the manifest is unreadable)."""
    out, bad = [], 0
    if not isinstance(doc, dict):
        return out, 1
    hooks = doc.get("hooks")
    if not hooks:
        return out, 0
    if not isinstance(hooks, dict):
        return out, 1
    for event, groups in hooks.items():
        if not groups:
            continue
        if not isinstance(groups, list):
            bad += 1
            continue
        for gi, group in enumerate(groups):
            if not isinstance(group, dict):
                bad += 1
                continue
            entries = group.get("hooks")
            if not entries:
                continue
            if not isinstance(entries, list):
                bad += 1
                continue
            for hi, hook in enumerate(entries):
                if isinstance(hook, dict):
                    out.append((event, gi, hi, hook))
                else:
                    bad += 1
    return out, bad


def record(what, path):
    """One line, `what` and `path`, appended to the file PLASMA_WRITE_LOG names, for a change plasma
    just made on disk: wrote, chmod, link, unlink, mkdir or rmtree. plasma session-start and
    plasma sync --apply set it for each step; session-start tells the user what the step wrote from it: it once guessed from
    the printed text, and a session start could rewrite a project's settings.local.json and say
    nothing. Nothing is printed, so every generator's output stays what it was. Unset, nothing
    happens. It never raises: the change it records has already been made.

    A path that is not UTF-8 (a file name Python surrogate-escaped) is written backslash-escaped,
    caf\\udce9 for the byte 0xe9: a display form, the original bytes not recoverable from it. Not
    surrogateescape: that writes the raw bytes back, and plasma/cli.py's cmd_session_start reads
    the log as strict UTF-8, so the crash would only move there. Until attack round 3 such a path
    raised UnicodeEncodeError here, after the write it recorded."""
    log = os.environ.get("PLASMA_WRITE_LOG")
    if log:
        try:
            with open(log, "a", encoding="utf-8", errors="backslashreplace") as fh:
                fh.write("%s %s\n" % (what, path))
        except OSError:
            pass


def chmod(path, mode):
    """os.chmod, recorded. On Windows, where os.chmod sets only the read-only bit, 0600 is sysutil.make_private (a protected ACL for
    the user alone)."""
    check_store_write(path)
    if sysutil.WINDOWS and mode == 0o600:
        sysutil.make_private(path)
    else:
        os.chmod(path, mode)
    record("chmod", path)


def mode_is(path, mode):
    """Whether `path` (followed) has `mode`. On Windows the one mode plasma sets is 0600, read as sysutil.is_private; any other
    mode is not one the system keeps, so it always holds."""
    if sysutil.WINDOWS:
        return mode != 0o600 or sysutil.is_private(os.path.realpath(path))
    return (os.stat(path).st_mode & 0o777) == mode


def readable_by_others(path):
    """Whether someone other than the user can read the file `path`: group or others bits on POSIX, any ACE for another
    account on Windows."""
    if sysutil.WINDOWS:
        return not sysutil.is_private(path)
    return bool(os.stat(path).st_mode & 0o077)


def symlink(target, link):
    """sysutil.symlink, recorded. A link that must never be briefly absent is replace_symlink's."""
    check_store_write(link, link=True)
    sysutil.symlink(target, link)
    record("link", os.path.abspath(link))


def unlink(path):
    """os.unlink, recorded (the link's own path, never where it pointed)."""
    check_store_write(path, link=True)
    os.unlink(path)
    record("unlink", os.path.abspath(path))


def makedirs(path):
    """os.makedirs(exist_ok=True), recorded when it made `path`: for a directory that is the change
    itself (a memory store, a staging tree). One made only to hold a file or link needs no line of
    its own; that file's line says it."""
    if not os.path.isdir(path):
        os.makedirs(path, exist_ok=True)
        record("mkdir", os.path.abspath(path))


def _create(path, mode):
    """A descriptor on a new `path` that has `mode` from its first byte (umask applied, as
    open() does). Creating the file at the umask default and chmodding it once it held the text
    left a secret-bearing temp file 644 in between. Any leftover at the name is removed first;
    O_EXCL never writes through a link planted there."""
    _remove(path)
    if sysutil.WINDOWS and mode == 0o600:
        return sysutil.create_private(path)
    return os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o666 if mode is None else mode)


def _replace(src, dst, tries=200, pause=0.025):
    """os.replace. Windows refuses a rename onto a file another process has open (PermissionError), and a second writer of `dst`
    has it open for a moment again and again, reading it before each of its writes: many short pauses, 5 s in all, find a free
    moment where a few growing ones can meet the reader every time."""
    for n in range(tries if sysutil.WINDOWS else 1):
        if n:
            time.sleep(pause)
        try:
            return os.replace(src, dst)
        except PermissionError as e:
            refused = e
    raise refused


def _put(tmp, text, mode, fsync, check):
    """`text` into a new `tmp` with `mode`, synced to disk when `fsync`, then shown to `check`."""
    with open(_create(tmp, mode), "w", encoding="utf-8", newline="") as fh:  # newline="": LF stays LF on Windows
        fh.write(text)
        if fsync:
            fh.flush()
            os.fsync(fh.fileno())
    if mode is not None and not sysutil.WINDOWS:
        os.chmod(tmp, mode)
    if check is not None:
        check(tmp)


def holds(path, text):
    """Whether `path` already holds `text`, byte for byte: newline="" keeps a CRLF file from
    reading as its LF text. A file that is missing, unreadable, a directory or not UTF-8 does not."""
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            return fh.read() == text
    except (OSError, UnicodeDecodeError):
        return False


# The account's real stores, as names under sysutil.real_home(): what plasma and the agent harnesses keep there (the machine folder, the
# stack, Claude Code, Gemini, Codex, the shared skills) and the two files toolchain.py writes (the mise config folder and the default
# python packages file). Never the whole home: the system temp folder lies inside it on Windows. Added to these are the places the
# environment names (WRITE_ENV: MISE_CONFIG_DIR, XDG_CONFIG_HOME's mise folder, the packages file, CODEX_HOME) that lie under the home,
# whatever HOME is (a suite under a toy HOME keeps the user's own MISE_CONFIG_DIR: set_home resets only PROFILE_VARS), except those
# inside the toy world while HOME is a toy one: a toy world's own places are no stores.
REAL_STORES = (".plasma", "stack", ".claude", ".claude.json", ".gemini", ".codex", ".agents", ".default-python-packages",
               os.path.join(".config", "mise"))
_store_cache = [None, ()]  # [(real home, HOME, the WRITE_ENV values), the canonical roots of its stores]
_installed_cache = {}  # settings.json -> ((inode, ctime_ns, mtime_ns, size), installed_root's answer): a changed file is read again


class StoreRefused(PermissionError):
    """check_store_write's refusal: a PermissionError a caller can tell from the file system's own (plasma launch says it as it is, not as
    a folder that has to be writable)."""


def _store_roots(real):
    """The stores' canonical spellings (sysutil.canonical), both as written and with links resolved: once per process while the real home,
    HOME and WRITE_ENV stay the same, so a write costs one canonical() of its target, not a realpath of every store."""
    key = (real, HOME, tuple(os.environ.get(v) for v in WRITE_ENV))
    if _store_cache[0] != key:
        places = [os.path.join(real, n) for n in REAL_STORES]
        xdg = os.environ.get("XDG_CONFIG_HOME")
        world = os.path.dirname(os.path.realpath(HOME))  # a toy HOME's world: exempt only if it does not hold the real home (may_write's rule)
        if sysutil.same(HOME, real) or sysutil.is_inside(real, world):
            world = None
        for extra in (os.environ.get("MISE_CONFIG_DIR"), os.path.join(xdg, "mise") if xdg else None,
                      os.environ.get("MISE_PYTHON_DEFAULT_PACKAGES_FILE"), os.environ.get("CODEX_HOME")):
            if (extra and os.path.isabs(extra) and sysutil.is_inside(extra, real)
                    and not (world and sysutil.is_inside(extra, world))):
                places.append(extra)
        roots = set()
        for place in places:
            for form in (os.path.abspath(place), os.path.realpath(place)):
                roots.add(sysutil.canonical(form))
        _store_cache[:] = [key, tuple(sorted(roots))]
    return _store_cache[1]


def _in_store(real, *paths):
    """Whether any of the absolute `paths` is a store or lies in one. A name Windows reads as an alternate data stream has no safe
    answer (canonical raises ValueError): it counts as inside."""
    roots = _store_roots(real)
    for path in paths:
        try:
            c = sysutil.canonical(path)
        except ValueError:
            return True
        if any(sysutil.is_inside(c, r, os.path) for r in roots):  # both already canonical: compared as written
            return True
    return False


def _installed_checkout(real):
    """installed_root(real), read again only when settings.json changed (its inode, ctime, mtime or size) or the checkout it named lost
    its bin/plasma: a write into a store asks on every call."""
    settings = os.path.join(real, ".claude", "settings.json")
    try:
        st = os.stat(settings)
        stamp = (st.st_ino, st.st_ctime_ns, st.st_mtime_ns, st.st_size)
    except OSError:
        stamp = None
    hit = _installed_cache.get(settings)
    if stamp is not None and hit and hit[0] == stamp and (hit[1] is None or os.path.isfile(os.path.join(hit[1], "bin", "plasma"))):
        return hit[1]
    installed = installed_root(real)  # raises where the file cannot be read: nothing is cached then
    if stamp is not None:
        _installed_cache[settings] = (stamp, installed)
    return installed


def check_store_write(path, link=False):
    """Raises StoreRefused (a PermissionError), naming `path`, when it lies in one of the account's real stores (REAL_STORES under sysutil.real_home())
    and this checkout is not the installed one: a linked worktree, a copy, or any checkout while settings.json names another or cannot be
    read. A machine with no install yet lets a plain checkout write (its first apply installs). Called by every function here that
    changes a file or a link (write_text, chmod, symlink, unlink, replace_symlink) and by the writers outside lib that do it by hand
    (skillpins, stack_io); it does not go through may_write, which 32 suites stub, so a test run from a worktree wrote into the real
    stores. A toy HOME is no real store: its files are elsewhere, and write as before.
    `path` counts as written where it is spelled (made absolute, `..` folded) and where it resolves: a link inside a store that points
    out is refused, and so is a path outside that lands in one. With `link` the last name is a link that is replaced or removed, not
    followed: its own place is checked, never its target.
    Where the guard is off: sysutil.real_home() is None (an account with no home on record), and under `unshare -rn`, where the uid is 0
    and real_home() is /root, so the stores it guards are /root's, not the host user's."""
    real = sysutil.real_home()
    if real is None:
        return
    lexical = os.path.abspath(path)
    resolved = (os.path.join(os.path.realpath(os.path.dirname(lexical)), os.path.basename(lexical)) if link
                else os.path.realpath(lexical))
    if not _in_store(real, lexical, resolved):
        return
    if git_dir(ROOT)[1]:
        why = "%s is a linked worktree" % ROOT
        try:
            installed = _installed_checkout(real)
        except (OSError, ValueError):
            installed = None  # the cure then names no path
    else:
        try:
            installed = _installed_checkout(real)
        except (OSError, ValueError) as e:
            raise StoreRefused("plasma: refusing to write %s, a real store of this account: cannot tell which checkout this machine "
                               "runs: %s -- nothing written; fix settings.json by hand" % (lexical, e))
        if installed is None or sysutil.same(installed, ROOT):
            return
        why = "%s is not the checkout this machine runs (%s)" % (ROOT, installed)
    raise StoreRefused("plasma: refusing to write %s, a real store of this account: %s -- nothing written; run it from the installed "
                       "checkout%s, or point HOME at a sandbox (tests/sandbox.py)" % (lexical, why, " (%s)" % installed if installed else ""))


def write_text(path, text, mode=None, backup=False, fsync=False, check=None):
    """`path` holds `text`, or keeps what it held: written to a temp file and renamed over it.
    Extracted from sync_agent_config.py's write_atomic() so the Codex TOML writer got
    the same crash/retry safety net as every JSON config, instead of the bare os.replace() it
    started with (an adversarial-testing haiku agent caught the gap: a cross-device or
    permission-denied os.replace() there left a `.tmp` file behind and crashed with no retry),
    and moved here in S1. The caller validates `text` (write_json
    does); this only makes the write itself atomic.

    `mode` is applied to the temp file BEFORE the swap, never to the live file afterwards:
    chmod-ing after os.replace() leaves a window, however short, where a file holding real
    tokens is readable by anyone on the machine. ~/.claude.json carries resolved secrets for every MCP server and
    was once 644 -- seven of the twenty-eight values in credentials/secrets.json
    appear in it in plain text. None is the umask default. "keep" is the target's own mode, 0600
    when there is no target (rotate_secret.py's rule for credentials/, which has no .bak).

    `backup` keeps a once-ever `path.bak` of the first content replaced, with the stricter mode.
    `fsync` syncs the temp file before the rename and the directory after it: old content or new
    survives a power cut, not an empty file (rotate_secret.py's secrets.json, whose loss makes
    every SessionStart generator exit 1). `check(tmp)` sees the written temp file before it is
    renamed into place, and raises to refuse it (a caller that validates the file before it
    goes live); the retries rename the same bytes without checking them again. Whatever raises, no
    temp file is left behind: until S1 a write that raised left `path.tmp.<pid>`."""
    # One policy for a `path` that is a symlink: its target is replaced and the link kept, as
    # scripts/tools/rotate_secret.py's own writer did before it came here. Replacing the link with
    # a regular file silently detaches, say, a dotfiles-managed ~/.claude.json from its
    # repository, and the target is the file the link says is meant. A secret-bearing file whose
    # link could be planted checks where it resolves before calling this (write_codex_project_mcp).
    check_store_write(path)
    path = os.path.realpath(path)
    if mode == "keep":
        try:
            mode = (0o600 if sysutil.is_private(path) else None) if sysutil.WINDOWS else os.stat(path).st_mode & 0o777
        except FileNotFoundError:
            mode = 0o600
    bak = path + ".bak"
    # A .bak that is itself a link is never copied to, chmodded or written through: its target is
    # someone else's file, and os.chmod follows links.
    bak_ours = backup and not os.path.islink(bak)
    if mode is not None and bak_ours and os.path.exists(bak) and (
            (mode == 0o600 and readable_by_others(bak)) if sysutil.WINDOWS else os.stat(bak).st_mode & 0o777 & ~mode):
        # A .bak made before its file was written with a mode (one was 644, holding a bearer). Checked before the unchanged-content return:
        # so was every project's .codex/config.toml.bak was 644 beside a current file.
        try:
            chmod(bak, mode)
        except OSError:
            pass
    # Unchanged content is not rewritten: most runs change nothing, and a rewrite still costs a
    # temp file, a rename and an mtime that tells every watcher the file moved. holds() is
    # byte-exact: with universal newlines a target holding b'a\r\nb' read as 'a\nb' and was never
    # rewritten to it, and CRLF text was rewritten on every run (attack round 3).
    if holds(path, text):
        try:
            if mode is None or mode_is(path, mode):
                return
        except OSError:
            pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if bak_ours and os.path.exists(path) and not os.path.exists(bak):
        # The once-ever backup of a secret-bearing file holds the same tokens. Found in use:
        # ~/.claude.json.bak was 644, because copyfile does not carry permissions.
        try:
            with open(path, "rb") as src, open(_create(bak, mode), "wb") as dst:
                shutil.copyfileobj(src, dst)
            if mode is not None and not sysutil.WINDOWS:
                os.chmod(bak, mode)
            record("wrote", bak)
            from plasma import owned  # lazily: owned imports lib
            owned.claim_backup(bak, True)  # write_text only runs for a real write; claim_backup asks may_write
        except Exception:
            pass
    # Suffixed with our own pid: two SessionStart runs racing on the same path (opening a second
    # editor window while the first is still starting up, e.g. VS Code and Antigravity together)
    # used to share one fixed ".tmp" name -- one process's os.replace() would rename the file out
    # from under the other's os.chmod(), which then raised FileNotFoundError. Reproduced
    # with two concurrent `claude` sessions.
    temps = ["%s.tmp.%d" % (path, os.getpid())]
    try:
        _put(temps[0], text, mode, fsync, check)
        for n in range(4):
            # WR-06: a replace that failed (e.g. cross-device) is tried again through a new temp in the SAME dir. NEVER re-open the
            # live file with "w" -- a crash mid-write truncates it and silently unwires whatever it guards (fail-OPEN) -- so the
            # last failure is LOUD rather than a partial file. A refusal on Windows has had its whole wait in _replace: it is the last.
            try:
                if n:
                    temps.append("%s.tmp%d.%d" % (path, n - 1, os.getpid()))
                    _put(temps[-1], text, mode, fsync, None)
                _replace(temps[-1], path)
                break
            except OSError as e:
                if n == 3 or (sysutil.WINDOWS and isinstance(e, PermissionError)):
                    raise OSError("write_text: could not atomically replace %s (no in-place write to "
                                  "avoid a truncated file that would unwire whatever it guards): %s" % (path, e))
                _remove(temps[-1])
    finally:
        for t in temps:  # the one renamed into place is already gone; the others are ours (pid)
            _remove(t)
    if fsync and not sysutil.WINDOWS:  # Windows opens no directory for fsync (PermissionError); NTFS journals the rename itself
        dfd = os.open(os.path.dirname(path), os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    record("wrote", path)


def write_json(path, data, mode=None, backup=False, newline=False, ensure_ascii=False, check=None):
    """`data` as JSON through write_text: by default the bytes sync_agent_config.py's write_atomic
    wrote (dumps' form); json.dumps raises on anything it cannot serialise, before anything touches
    disk. `newline` ends the file with one,
    `ensure_ascii` escapes non-ASCII, for writers whose files have always had that form."""
    text = dumps(data, ensure_ascii) + ("\n" if newline else "")
    write_text(path, text, mode=mode, backup=backup, check=check)


def replace_symlink(target, link):
    """`link` -> `target`, swapped in through a temp link `link.tmp.<pid>` and os.replace, so there
    is no moment when `link` is absent (sync_system_doc.py's AGENTS.md swap). The unlink-then-
    symlink pairs in relink_skills.py and the codex skill mirror lose the link when
    symlink() then fails, and since 781b620 relink keeps going past that. A leftover at the temp
    name is removed first; whatever raises, no temp link is left. A real directory at `link` is
    never replaced: os.replace refuses it."""
    check_store_write(link, link=True)
    tmp = "%s.tmp.%d" % (link, os.getpid())
    _remove(tmp)
    sysutil.symlink(target, tmp)
    try:
        try:
            os.replace(tmp, link)
        except (PermissionError, FileExistsError):
            # Windows renames nothing onto an existing directory link ("Access is denied", WinError 5, or "Cannot create a
            # file when that file already exists", WinError 183, DTC-174): there the old link goes first, so it is absent
            # for that moment. A real directory still refuses, as above.
            if not (sysutil.WINDOWS and os.path.islink(link)):
                raise
            os.unlink(link)
            os.replace(tmp, link)
    except BaseException:
        _remove(tmp)
        raise
    record("link", os.path.abspath(link))


def _remove(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def git_dir(path):
    """(the nearest .git above path, whether it is a linked worktree's .git file), or (None, False)."""
    d = os.path.abspath(path)
    while True:
        g = os.path.join(d, ".git")
        if os.path.exists(g):
            return g, os.path.isfile(g)
        if d == os.path.dirname(d):
            return None, False
        d = os.path.dirname(d)


def in_git_repo(path):
    """True when path sits inside a git working tree. Walks up rather than shelling out to git:
    this runs once per project on every SessionStart, and a subprocess per project to answer a
    question about a directory entry is not worth 18 forks."""
    return git_dir(path)[0] is not None


def git_ignores(path, rel):
    """True when git in `path` ignores `rel` (any pattern, not just a literal line)."""
    try:
        r = subprocess.run(["git", "-C", path, "check-ignore", "-q", "--", rel],
                           capture_output=True, text=True, timeout=20, env=git_env())
    except Exception:
        return False
    return r.returncode == 0


def git_tracks(path, sub):
    """True if git has ANY tracked file under <path>/<sub>: a generated directory (safe to
    ignore) told from one whose contents someone committed on purpose. Fails closed -- where git
    cannot answer, the answer is "tracked", and the caller touches nothing."""
    try:
        out = subprocess.run(["git", "-C", path, "ls-files", "--", sub],
                             capture_output=True, text=True, timeout=20, env=git_env())
    except Exception:
        return True
    if out.returncode != 0:
        return True
    return bool(out.stdout.strip())


def _read_gitignore(path):
    """<path>/.gitignore's text, or None when there is none. One that cannot be read (not UTF-8,
    a directory) raises Unreadable: whether an entry is ignored is then unknown, so the project
    gets nothing under it. It used to abort the run before the next project."""
    gi = os.path.join(path, ".gitignore")
    try:
        with open(gi, encoding="utf-8") as fh:
            return fh.read()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as e:
        raise Unreadable(gi, str(e)) from e


def _has_line(text, entry):
    return any(l.strip() in (entry, entry.rstrip("/")) for l in text.splitlines())


def gitignore_has(path, entry):
    """True when <path>/.gitignore already carries `entry` (or it without its trailing /). Checked
    before `git ls-files`, so the fork only happens in a project that still lacks the line (1 of 7
    when measured). A line in a .gitignore that is a symlink proves nothing: git does not read one
    (2.55: "warning: unable to access '.gitignore': Too many levels of symbolic links")."""
    if os.path.islink(os.path.join(path, ".gitignore")):
        return False
    cur = _read_gitignore(path)
    return cur is not None and _has_line(cur, entry)


def repo_owns_tracked_files(prof):
    """True when the project says plasma must never write a file git tracks in this project
    (`writes_tracked_files: false`). A project that opts out: its CLAUDE.md, AGENTS.md and
    .gitignore are versioned and owned by the repo, which must keep working without plasma.
    Plasma still writes the machine-local files the repo ignores."""
    return prof.get("writes_tracked_files") is False


# The variables that point git at a repository: a caller's (a git hook's) would aim every question plasma asks at the
# wrong one.
_REPO_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
              "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX", "GIT_CEILING_DIRECTORIES")


def git_env(**extra):
    """The environment for a git that is asked about a project: the caller's, without the variables that choose the
    repository (_REPO_VARS), plus `extra`."""
    env = {k: v for k, v in os.environ.items() if k not in _REPO_VARS}
    env.update(extra)
    return env


def _git_out(ppath, *args):
    """What `git -C ppath <args>` prints without its final newline, or None when git cannot answer."""
    try:
        r = subprocess.run(["git", "-C", ppath] + list(args), capture_output=True, text=True, timeout=20, env=git_env())
    except Exception:
        return None
    return r.stdout.rstrip("\n") if r.returncode == 0 else None


def exclude_site(ppath, entry):
    """(the repository's info/exclude file, the line that hides `entry` there) for the project at `ppath`,
    or None when git does not answer. `--git-common-dir` is the main repository's directory for a linked
    worktree too (`--git-path` resolves a link before this could see it), and `--show-prefix` is where
    ppath sits in the repository, so a project that is a directory of a larger repository does not hide
    `entry` in all of it."""
    common = _git_out(ppath, "rev-parse", "--path-format=absolute", "--git-common-dir")
    prefix = _git_out(ppath, "rev-parse", "--show-prefix")
    if not common or prefix is None:
        return None
    # normpath: git prints a Windows path with `/`, and the file is claimed (owned.json) under the one spelling the OS uses
    return os.path.normpath(os.path.join(common, "info", "exclude")), "/" + prefix + entry


def _exclude_entry(apply, ppath, entry):
    """Add `entry`, anchored to the project's directory, to the repository's info/exclude (git's
    per-clone ignore file, which no commit carries) for a project whose .gitignore the repo owns.
    Returns the summary suffix ("" when the line is already there), or None when it cannot be done:
    git does not answer (exclude_site), or the file is a link (write_text would replace its target) or is
    not UTF-8; the caller then refuses as it always did."""
    site = exclude_site(ppath, entry)
    if site is None:
        return None
    ex, line = site
    if os.path.islink(ex):
        return None
    try:
        with open(ex, encoding="utf-8") as fh:
            cur = fh.read()
    except FileNotFoundError:
        cur = None
    except (OSError, UnicodeDecodeError):
        return None
    if cur is not None and _has_line(cur, line):
        return ""
    if not apply:
        return " +exclude(would add %s)" % line
    new = cur or ""
    if new and not new.endswith("\n"):
        new += "\n"
    new += line + "\n"
    os.makedirs(os.path.dirname(ex), exist_ok=True)
    write_text(ex, new, mode="keep" if cur is not None else None)
    return " +exclude(created)" if cur is None else " +exclude"


def ensure_ignored(apply, ppath, entry, repo_owned):
    """Idempotently ensure <ppath>/.gitignore blocks `entry` before this generator ever
    writes a secret into it. Returns (whether git ignores `entry` once this has run, a short
    suffix for the summary line, "" if already present); a caller writes nothing under `entry`
    when the first is False. One boolean, because callers used to test the suffix for a prefix
    and the symlinked-.gitignore refusal did not carry it, so the resolved-secret config.toml
    was written un-ignored anyway (found in an attack round). Same shape as sync_system_doc.py's
    ensure_gitignore().

    Used for two directories the generator owns: .codex/ (carries real tokens) and
    .agents/ (the Codex skill links). Both are regenerated on every SessionStart, so
    neither belongs in a repo -- the dual-agent setup is one machine's setup, not
    something a teammate cloning the repo needs or should see in a diff.

    A directory under no git repository gets nothing. Every project was a checkout until the
    ~/dev one, which is a plain directory holding the other projects; writing a
    .gitignore there creates a file that no git will ever read, to hide a directory from a
    repository that does not exist."""
    if not in_git_repo(ppath):
        return True, " (no repo, no gitignore)"
    gi = os.path.join(ppath, ".gitignore")
    if repo_owned or os.path.islink(gi):
        # The repo owns its .gitignore. Its own ignore rules decide; when they do not cover the
        # generated path, a repo-owned project gets the line in .git/info/exclude (local, never
        # tracked: .apex/durable/portable-design.md section 5), and one that cannot get it is not written
        # at all rather than left to show up in git.
        # A .gitignore that is a symlink is never written through either (adversarial testing found it:
        # one pointing outside the project would edit a file elsewhere), and git
        # itself does not read one (2.55: "warning: unable to access '.gitignore': Too many
        # levels of symbolic links"), so only git's own answer counts.
        if gitignore_has(ppath, entry) or git_ignores(ppath, entry.rstrip("/")):
            return True, ""
        if repo_owned:
            added = _exclude_entry(apply, ppath, entry)
            if added is not None:
                return True, added
        why = (".gitignore is a symlink, which git does not read; it" if os.path.islink(gi)
               else "repo-owned .gitignore")
        return False, " !not-git-ignored(SKIPPED: %s does not ignore %s)" % (why, entry)
    cur = _read_gitignore(ppath)
    if cur is not None and _has_line(cur, entry):
        return True, ""
    if not apply:
        return True, " +gitignore(would add %s)" % entry
    new = cur or ""
    if new and not new.endswith("\n"):
        new += "\n"
    new += entry + "\n"
    # Atomic now; the mode is the one the old in-place write kept (the file's own, or the umask
    # default for a new one).
    write_text(gi, new, mode="keep" if os.path.exists(gi) else None)
    return True, " +gitignore(created)" if cur is None else " +gitignore"


def resolve_project(path, profs=None):
    """The project a session started in `path` belongs to, or None. `profs`: what projects() gave, for a caller that asks more than once.

    The deepest project whose project_path contains `path` wins (a project nested in another is its own, not
    the outer one). A linked worktree belongs to no project: a session there must not write the
    main checkout's config. Neither does an unregistered repository nested inside a project's
    directory, e.g. a new repo under ~/dev, which the catch-all `dev` project would otherwise
    claim. A folder directly below a bots folder is the bots file's also when it is a repository itself: an agent may keep its notes
    under git."""
    path = os.path.realpath(path)
    g, linked = git_dir(path)
    if linked:
        return None
    best, profs = None, projects() if profs is None else profs
    for name, prof in profs.items():
        pp = os.path.realpath(prof.get("project_path") or "/nonexistent")
        if sysutil.is_inside(path, pp) and (best is None or len(pp) > len(best[1])):
            best = (name, pp)
    if best is None:
        return None
    top = os.path.dirname(g) if g else ""
    if len(top) > len(best[1]) and not (is_bots(profs[best[0]]) and sysutil.same(os.path.dirname(top), best[1])):
        return None  # a repository of its own below the project's directory
    return best[0]


def setup_folders(prof, profs, skipped=()):
    """([the folders the setup of project file `prof` belongs in], [(folder left alone, why)]). A project's is its own folder. A bots
    file's are the real folders directly below its project_path, by name, where a session belongs to it (resolve_project, `profs` as
    there): the disk is the only list, and a project_path that is not on this machine has none. `skipped`, from the caller that writes:
    the project files projects() left out. Any of the folders may be one of theirs, so while there is one a folder that has a settings
    file is left alone; in one that has none nothing can be overwritten. Raises OSError when project_path cannot be listed."""
    base = prof["project_path"]
    if not is_bots(prof):
        return [base], []
    folders, left = [], []
    for path in (os.path.join(base, n) for n in (sorted(os.listdir(base)) if os.path.isdir(base) else ())):
        if not os.path.isdir(path):
            continue
        if sysutil.is_link(path):
            left.append((path, "a link"))
            continue
        owner = resolve_project(path, profs)
        if owner is None:
            left.append((path, "a linked worktree"))
        elif not (is_bots(profs[owner]) and profs[owner]["project_path"] == base):
            left.append((path, "the folder of %s" % owner))
        elif skipped and os.path.lexists(os.path.join(path, ".claude", "settings.local.json")):
            left.append((path, "it may be another project's"))
        else:
            folders.append(path)
    return folders, left


def left_alone(left):
    """The words a line ends with for the folders setup_folders left alone, each with its reason; "" for none."""
    return "".join("; %s left alone (%s)" % (os.path.basename(path), why) for path, why in left)


# A hook plasma writes has one identity (hook_line), a string: the shell line itself on Linux and macOS, and on Windows the exec
# form's program and arguments as a JSON list (`["C:/.../python.exe", "C:/my plasma/bin/plasma", "session-start"]`), whose parts
# hook_fields writes as `command` and `args`. A JSON list keeps each argument's bounds, so `["a b", "c"]` and `["a", "b c"]` are two
# hooks, and an exec form is never the shell line that names the same words. Claude Code runs an exec form without a shell, so a
# path with a space needs no quote, and an unquoted shell line it cannot start lets the call through (docs/harness-facts.md). Every
# place that finds plasma's own hooks (installed_root, uninstall, owned.hooks_with, hooks.reconcile, the project guards, doctor's
# guard rows) compares hook_line(entry) with that identity; a marker is searched in hook_text(entry).


def hook_command(program, *args, shell_tail="", windows=None, isolate=False):
    """The identity of the hook that runs `program` with `args`. Not on Windows: the shell line `program args... shell_tail`, each
    word quoted for the shell where it needs it (shlex.quote: a path with a space or a quote), as plasma always wrote it otherwise. On
    Windows (`windows` None is this host) the exec form: `python3` is the interpreter running plasma (sysutil.interpreter), any other
    program the one an absolute PATH folder holds (sysutil.program: never the current directory, which `shutil.which` searches first
    on Windows), every part with forward slashes, `shell_tail` (a shell's fallback) dropped. FileNotFoundError when no such program
    exists: a bare name would be resolved by Windows against the current directory. `isolate` puts `-P` after `python3` (the script's
    folder is not put on sys.path, so a `json.py` planted beside a hook cannot shadow the standard library): the callers that render
    plasma's own rows ask for it; the owner's rows (`user_hooks`, a project's `hooks`) do not, since a hook may import a module beside
    it. A program that is not `python3` gets none."""
    windows = sysutil.WINDOWS if windows is None else windows
    if isolate and program == "python3":
        args = ("-P",) + args
    if not windows:
        return " ".join(shlex.quote("%s" % a) for a in (program,) + args) + (" " + shell_tail if shell_tail else "")
    prog = sysutil.interpreter() if program == "python3" else sysutil.program(program)
    return json.dumps([("%s" % a).replace("\\", "/") for a in (prog,) + args], ensure_ascii=False)


def hook_parts(command):
    """The exec form's parts of the identity `command` ([program, args...]), or None for a shell line."""
    if not (isinstance(command, str) and command.startswith('["')):
        return None
    try:
        parts = json.loads(command)
    except ValueError:
        return None
    return parts if isinstance(parts, list) and parts and all(isinstance(p, str) for p in parts) else None


def hook_fields(command):
    """The fields of a hook entry for the identity `command`: `command` and `args` for an exec form, else `command` alone."""
    parts = hook_parts(command)
    return {"command": parts[0], "args": parts[1:]} if parts else {"command": command}


def hook_argv(command):
    """How to start the hook `command` from Python: (the exec form's parts, False), or (the shell line, True)."""
    parts = hook_parts(command)
    return (parts, False) if parts else (command, True)


def hook_line(entry):
    """A hook entry's identity: its `command` alone when it has no `args`, else [command, *args] as JSON (a non-list `args` as one
    element, so a malformed entry is never taken for another). None for an entry that is not an object with a string command."""
    if not isinstance(entry, dict) or not isinstance(entry.get("command"), str):
        return None
    args = entry.get("args")
    if args is None or args == []:
        return entry["command"]
    return json.dumps([entry["command"]] + (args if isinstance(args, list) else [args]), ensure_ascii=False, default=str)


def hook_text(entry):
    """An entry's words, joined by spaces, to search a marker in (never to compare): its command and its string args."""
    if not isinstance(entry, dict) or not isinstance(entry.get("command"), str):
        return ""
    args = entry.get("args")
    return " ".join([entry["command"]] + [a for a in (args if isinstance(args, list) else []) if isinstance(a, str)])


# The word of a hook command that is some checkout's bin/plasma, in either separator.
_PLASMA_BIN = re.compile(r"[/\\]bin[/\\]plasma$")


def session_start_roots(command, args=None, windows=None):
    """The checkouts a hook runs as `<checkout>/bin/plasma session-start`, or [] for any other command (`session-start-audit` is
    another). `command` is a shell command line, or with `args` (a list) the exec form's program. A shell line is split as its
    system quotes (shlex on POSIX; on Windows backslashes are a path's, and quotes are taken off), and since a path that holds a
    space may come unquoted (hooks.py renders ROOT as it is), each spelling the words allow is returned, longest first: the caller
    keeps the one whose bin/plasma exists. installed_root and uninstall share it. `windows` None is this host."""
    windows = sysutil.WINDOWS if windows is None else windows
    if isinstance(args, list):
        words = [command] + [a for a in args if isinstance(a, str)]
    else:
        try:
            words = shlex.split(command, posix=not windows)
        except ValueError:
            words = command.split()
        if windows:
            words = [w[1:-1] if len(w) > 1 and w[0] == w[-1] and w[0] in "\"'" else w for w in words]
    out = []
    for i in range(1, len(words)):
        if words[i] == "session-start" and _PLASMA_BIN.search(words[i - 1]):
            out += [_PLASMA_BIN.sub("", " ".join(words[j:i])) for j in range(i - 1, -1, -1)]
    return out


def _hook_commands(x):
    """(command, args) of every hook entry under `x`, whatever shape the hooks are in; a bare string is a command."""
    if isinstance(x, dict):
        if isinstance(x.get("command"), str):
            return [(x["command"], x.get("args"))]
        x = list(x.values())
    if isinstance(x, list):
        return [c for v in x for c in _hook_commands(v)]
    return [(x, None)] if isinstance(x, str) else []


def installed_root(home=None):
    """The plasma checkout this machine runs: the realpath of the one whose bin/plasma the
    SessionStart hook in ~/.claude/settings.json calls (plasma/hooks.py's USER_HOOKS row).
    `home` defaults to HOME; pass the uid's real home when HOME is a sandbox.
    None when there is no such checkout -- no settings.json, no plasma entry (a fresh machine, or
    the sandbox harness's toy HOME before its first apply, which is what installs the hook), or an
    entry whose bin/plasma is gone (plasma relocated; the new checkout's apply repoints the hook).

    A settings.json that is there but cannot be read or parsed, or that names two checkouts,
    raises ValueError or OSError: which checkout is installed is then unknown, and guessing either
    way lets a copy write. may_write() refuses, the installed checkout included, until the file is
    fixed by hand -- which costs nothing plasma could do anyway, since the generator already
    refuses to rewrite a settings.json it cannot parse (read_owned). A fresh machine is unaffected:
    it has no file, or one without the entry."""
    settings = os.path.join(HOME if home is None else home, ".claude", "settings.json")
    try:
        doc = read_owned(settings, missing=None)
    except Unreadable as e:  # each case keeps the text it had before read_owned
        if isinstance(e.__cause__, OSError):
            raise e.__cause__
        raise ValueError("%s is not valid JSON (%s)" % (settings, e.reason) if e.__cause__
                         else "%s is not a JSON object" % settings)
    if doc is None:
        return None

    roots = set()
    for command, args in _hook_commands(doc.get("hooks")):
        here = [r for r in session_start_roots(command, args) if r and os.path.isfile(os.path.join(r, "bin", "plasma"))]
        if here:
            roots.add(os.path.realpath(here[0]))
    roots = sorted(roots)
    if len(roots) > 1:
        raise ValueError("%s runs two checkouts: %s" % (settings, ", ".join(roots)))
    return roots[0] if roots else None


# The environment variables a write destination is taken from: toolchain.mise_file and pip_file (the mise
# config and python packages files) and CODEX_HOME (the Codex hooks and MCP files). A toy HOME that has
# one of them pointing outside its world writes nothing (may_write). Add a variable here when the engine
# starts deriving another write destination from one.
WRITE_ENV = ("MISE_CONFIG_DIR", "XDG_CONFIG_HOME", "MISE_PYTHON_DEFAULT_PACKAGES_FILE", "CODEX_HOME")


def may_write():
    """(whether this checkout may write, why not). On a machine where plasma is installed only the
    installed checkout writes: every generated file names the checkout that wrote it. A linked
    worktree never does -- relink_skills run from one repointed all 176 skill links at it.
    Nor does a plain copy: two copies in /tmp rewrote ~20 projects' CLAUDE.md
    pointers with their own path, and one registered a project in master.
    A toy HOME (one that is not the uid's own) writes a toy world only: its projects, and every
    variable of WRITE_ENV that is set, must lie under the HOME or beside the checkout, and the
    world beside the checkout must not contain the checkout the uid's real HOME runs."""
    if git_dir(ROOT)[1]:
        return False, "plasma: %s is a linked worktree -- nothing written; apply from the main checkout" % ROOT
    try:
        installed = installed_root()
    except (OSError, ValueError) as e:
        return False, ("plasma: cannot tell which checkout this machine runs: %s -- nothing written; "
                       "fix it by hand" % e)
    if installed not in (None, os.path.realpath(ROOT)):
        return False, ("plasma: %s is not the checkout this machine runs (%s) -- nothing written; apply from %s"
                       % (ROOT, installed, installed))
    # A toy HOME only writes a toy world. The incident's agents set HOME to a scratch dir, so no
    # settings.json named a checkout, while the copy's projects still named the real projects. The
    # sandbox harness keeps plasma/, home/ and projects/ side by side, which is the shape allowed.
    # (Under `unshare -r` the uid is 0, so the real HOME counts as a toy one there too.)
    # A uid with no passwd entry (a container, an unmapped namespace) has no real HOME to compare
    # with, so whether HOME is a toy one is unknown: refused, never the KeyError it raised before.
    real_home = sysutil.real_home()
    if real_home is None:
        return False, ("plasma: this account has no home on record, so whether HOME (%s) is a sandbox is unknown "
                       "-- nothing written" % HOME)
    # The account's own profile (real_home() reads it from the system, never from USERPROFILE) is written on Windows as elsewhere:
    # the Claude adapter renders it in a form Windows runs (exec-form hooks, //c/ deny rules, docs/harness-facts.md).
    if sysutil.canonical(os.path.realpath(HOME)) != sysutil.canonical(os.path.realpath(real_home)):
        world = world_dir()
        try:
            real_installed = installed_root(real_home)
        except PermissionError:
            # Under `unshare -rn`, uid 0 maps to /root (0700 host-owned -> EACCES; not traversable).
            # Only treat that unreachable real_home as "no installed checkout visible"; a readable
            # real_home whose settings.json itself is unreadable/corrupt still fails closed below.
            if os.access(real_home, os.X_OK):
                return False, ("plasma: HOME is a sandbox (%s) and cannot tell which checkout %s runs: "
                               "permission denied -- nothing written" % (HOME, real_home))
            real_installed = None
        except (OSError, ValueError) as e:
            return False, ("plasma: HOME is a sandbox (%s) and cannot tell which checkout %s runs: %s "
                           "-- nothing written" % (HOME, real_home, e))
        # Every comparison through sysutil: case-blind on Windows and macOS, whole components, False across drives.
        if real_installed and (sysutil.is_inside(real_installed, world) or sysutil.is_inside(world, real_installed)):
            return False, ("plasma: HOME is a sandbox (%s) but its world (%s) holds the checkout this machine "
                           "runs (%s) -- nothing written" % (HOME, world, real_installed))
        if sysutil.is_inside(real_home, world):
            return False, ("plasma: HOME is a sandbox (%s) but its world (%s) holds this account's home (%s) -- nothing written"
                           % (HOME, world, real_home))
        if sysutil.WINDOWS and not sysutil.is_inside(HOME, world):
            # A toy HOME on Windows lies in its world: a toy USERPROFILE elsewhere could name folders of the real profile
            # (C:\\Users\\<account>\\AppData\\...), which a toy run must never write.
            return False, ("plasma: HOME is a sandbox (%s) outside its world (%s) -- nothing written on Windows"
                           % (HOME, world))
        # Whole path components, in sysutil's one spelling (case and separators on Windows), False across drives.
        out = [n for n, p in projects().items()
               if p.get("project_path") and (sysutil.canonical(os.path.realpath(p["project_path"])) == sysutil.canonical(world)
                                             or not sysutil.is_inside(p["project_path"], world))]
        if out:
            return False, ("plasma: HOME is a sandbox (%s) but projects point outside it (%s) -- nothing written"
                           % (HOME, ", ".join(out[:3])))
        # The environment can point a write outside the world too: a toy HOME that kept the real
        # XDG_CONFIG_HOME had `plasma toolchain --fix` replace the real mise file. Whole path components:
        # /a/b is not inside /a/bc.
        inside = (os.path.realpath(HOME), world)
        for var in WRITE_ENV:
            val = os.environ.get(var)
            if val and not any(sysutil.is_inside(val, d) for d in inside):
                return False, ("plasma: HOME is a sandbox (%s) but %s points outside it (%s) -- nothing written"
                               % (HOME, var, val))
    else:
        # The account's own profile. No install is recorded yet, so the checkout that runs is the first one: a copy in the system
        # temp directory (a clone made to review, a scratch checkout) is not a place to install from, and its hooks would point
        # into a folder the system clears.
        # A HOME that itself lies in the temp directory is a throwaway profile (a test's), not the account's.
        temp = {os.path.realpath(d) for d in (tempfile.gettempdir(), "/tmp")}
        if (installed is None and any(sysutil.is_inside(ROOT, d) for d in temp)
                and not any(sysutil.is_inside(HOME, d) for d in temp)):
            return False, ("plasma: %s lies in the temp directory and no checkout is installed on this machine -- nothing written; "
                           "install from your main checkout" % ROOT)
        # Every hook on Windows is pinned to the Python that wrote it (sysutil.interpreter), and a virtualenv's is deleted with it.
        if sysutil.WINDOWS and sys.prefix != sys.base_prefix:
            return False, ("plasma: this Python (%s) is a virtualenv's and every hook would be pinned to it, so deleting the "
                           "virtualenv would leave every hook unable to start and every call unguarded -- nothing written; run "
                           "plasma with the Python you keep, not the virtualenv's (for instance `py -3 bin/plasma ...`)"
                           % sys.executable)
    return True, ""


def apply_allowed(applying):
    """`applying`, unless may_write() refuses: then the reason is printed and the run is a dry-run."""
    ok, why = may_write() if applying else (False, "")
    if why:
        print(why)
    return ok


def require_write():
    """Exit 1 with may_write()'s refusal, for a script whose apply must not fall through to a
    dry-run (apply_allowed downgrades to one instead)."""
    ok, why = may_write()
    if not ok:
        sys.exit(why)


# (project names to write, None meaning all; whether to write the user-scope files too).
# session_scope returns one, and context unpacks it into its Ctx.
Scope = collections.namedtuple("Scope", "only globals")


class Ctx(collections.namedtuple("Ctx", "apply only globals")):
    """One run's answer to "do I write, and what": `apply` is the flag already downgraded by the
    one may_write() call, `only` and `globals` are context's."""

    def wants(self, name):
        """Whether project `name` is in this run's scope."""
        return self.only is None or name in self.only


def _project_arg(argv):
    """(argv with --project=X split in two, the --project name or None). A missing or mistyped
    name exits: it used to scope the run to nobody and still print OK, which reads as proof that
    a sync ran. So does a second --project (index() took the first, argparse the last)."""
    argv = [p for a in argv for p in (a.split("=", 1) if a.startswith("--project=") else [a])]
    if argv.count("--project") > 1:
        sys.exit("plasma: --project given more than once")
    if "--project" not in argv:
        return argv, None
    i = argv.index("--project")
    name = argv[i + 1] if i + 1 < len(argv) and not argv[i + 1].startswith("--") else None
    skipped = []
    known = projects(skipped)
    if name not in known:
        sys.exit("plasma: " + no_project(name, known, skipped))
    return argv, name


def session_scope(name):
    """The Scope of a session whose project resolved to `name` (None: nobody's, so nothing): its
    own project, and in plasma's session the user-scope files too."""
    return Scope({name} if name else set(), name == "plasma")


def context(argv, flag="--apply"):
    """A generator's Ctx from its argv: applying is `flag` given, downgraded by the one may_write() call, which prints
    the refusal once. A refused apply writes nothing and looks at no project (the Ctx's only=set()).

    When a SessionStart hook runs a generator without --project/--all, the session's own project
    is the whole scope (session_scope): Claude Code sets CLAUDE_PROJECT_DIR for hooks only, never
    for a Bash command. It once happened that every plasma or sibling-project session start rewrote all 19
    projects -- hot-reloading another project's sessions -- and a session in a plasma worktree ran
    master's generators over all of them."""
    applying = flag in argv
    argv, name = _project_arg(argv)
    # Only the installed checkout writes, however it is run (may_write). Dry-runs stay allowed.
    if applying and not apply_allowed(True):
        return Ctx(False, set(), False)
    if name is not None:
        return Ctx(applying, {name}, False)
    session = os.environ.get("CLAUDE_PROJECT_DIR")
    if "--all" in argv or not session:
        return Ctx(applying, None, True)
    return Ctx(applying, *session_scope(resolve_project(session)))


# agent_config's exit rule: a line whose first non-space character is '!'.
BANG = re.compile(r"^\s*!")


class Rule:
    """The run's stdout, for agent_config's exit rule: every write passes straight through, and a
    finished line whose first non-space character is '!' sets `failed`."""

    def __init__(self, out):
        self.out, self.rest, self.failed = out, "", False

    def write(self, text):
        self.out.write(text)
        *done, self.rest = (self.rest + text).split("\n")
        self.failed = self.failed or any(BANG.match(l) for l in done)
        return len(text)

    def flush(self):
        self.out.flush()

    def __getattr__(self, name):
        return getattr(self.out, name)


# level is PASS, WARN or FAIL; a FAIL's detail ends with the command that fixes it.
Result = collections.namedtuple("Result", "level name detail")
NOT_ARMED = "NOT RUN, NOT ARMED: "  # a check that could not run or has nothing to look at: neither a PASS nor a FAIL


def not_here(prof):
    """Whether the project's folder (its project_path, as projects() expands it) is not on this machine: a project of the shared
    config that lives on another one. plasma sync writes nothing for it and no doctor row reads in it (plasma doctor's `projects
    here` row names it). A project with no project_path is not this case: its readers say so themselves."""
    pp = prof.get("project_path")
    return bool(pp) and not os.path.isdir(pp)


def not_here_result(row, name):
    """The doctor row `row`'s SKIP for project `name` when not_here: never a FAIL, since nothing of it is on this machine to read."""
    return Result("SKIP", row, NOT_ARMED + "%s is not on this machine (no folder at its project_path), so nothing in it was read" % name)


@contextlib.contextmanager
def lock(timeout=60):
    """One sync at a time on this machine, whichever checkout or session starts it. Claude Code
    runs a hook group's commands in parallel, which is how two generators came to race on the
    same files (the PID-suffixed temp files in write_text are the scar)."""
    with contextlib.ExitStack() as held:
        try:
            held.enter_context(sysutil.lock(LOCK, timeout))
        except TimeoutError:
            raise TimeoutError("another plasma sync still holds %s after %ds" % (LOCK, timeout)) from None
        yield


def run_low(argv, **kw):
    """subprocess.run(argv, **kw) at the lowest CPU priority (testgroup.low_argv, whose home is the runner; imported here, not at the
    top, so a toy root holding lib.py and sysutil.py alone still imports)."""
    from .testgroup import low_argv
    return subprocess.run(low_argv(argv), **kw)


def run(args, capture=False, env=None, low=False):
    """A plasma script, run with this interpreter from ROOT (and `env`, when given); low=True: run_low."""
    return (run_low if low else subprocess.run)([sys.executable] + args, cwd=ROOT, text=True,
                                                capture_output=capture, env=env)


# The exit code of a test that could not run (automake's "skipped"): shown as a WARN.
NOT_RUN = 77
# The `plasma session-start` hook's timeout in seconds: plasma.hooks writes it into the hook row and
# the session start's waits fit inside it, so the two cannot drift apart.
SESSION_START_TIMEOUT = 60


def report(results, before_summary=()):
    """One line per result, then `before_summary` (lines), then the summary line /gm and /sec-audit grep for. Exit 1 on a FAIL."""
    for r in results:
        print("%-4s  %-22s %s" % (r.level, r.name, r.detail))
    for line in before_summary:
        print(line)
    n = collections.Counter(r.level for r in results)
    print("SUMMARY: %d passed, %d warnings, %d failures" % (n["PASS"], n["WARN"], n["FAIL"]))
    return 1 if n["FAIL"] else 0
