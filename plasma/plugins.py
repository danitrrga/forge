"""plasma plugins: a folder `<root>/plugins/<name>/` holding a `plasma-plugin.json`, switched on per project by listing its name in
the project's `plugins` field, or in its shared file's (honoured only for a plugin that is installed here: a pulled shared file
installs nothing, and a plugin it lists that this machine lacks is a doctor FAIL naming `plasma plugin add`).

The file says what switching the plugin on means: `skills` (kept on in a trimmed project that lists it), `scripts` (the files of the
plugin it may run, each a relative path to a file inside the plugin's real folder) and `instructions` (one paragraph for the system
document). plasma writes the permission rules itself, one `python3` and one `python` rule per script, and adds the plugin's folder to
additionalDirectories; the file cannot grant anything else, so a `permissions` key is refused. It is written by whoever merges into
the plugin's repository and lands in the settings of every project that lists it, so a file that names a script it does not ship is
refused whole, never trimmed.

The other keys: `harness` (the systems it is loaded in: `claude` makes the folder a directory marketplace, registered once on the
machine and turned on as `<name>@<name>` in each project that lists it), `permissions_file` (a file of the plugin in the schema of
permission_errors), `ignore` and `settings` (true: plasma writes `.claude/<name>.json` from a fixed context,
and the managed ignore block that keeps it out of git status), `setup` (commands `plasma project add` runs with `<PROJECT>` the project's
name) and `guide` (the plugin's agent guide, a path in the plugin) and `gate` (a plugin that provides the review gate every guarded repository calls:
a table of `workflow` (the reusable workflow), `script` (the gate script it runs), `catalogue` (the default tag catalogue) and `lib` (the
folder holding the packages the script imports), each a path in the plugin; `plasma guard` finds the provider by this section, never by a name). `<PLUGIN>` in a string is this plugin's folder, `<PLUGIN:other>`
another plugin's.

`catalogue` and `busy` are commands of the plugin (a list whose first word is a Python file of it), run in the folder of a project that lists it.
`catalogue` prints the tag catalogue the project reads, as JSON. `busy` prints one line for each run open in that project, with how to carry it on
or drop it, and nothing when there is none; an exit other than 0, or no exit within 30 seconds, is no answer. An update asks it first (`busy()`).

A plugin's folder is a link to what `plasma plugin add` made: with REPO a pin of REPO's archive (an `http:<name>` entry of
config/toolchain.json, its `headers` naming the key as `{{ env.VAR | default(value='') }}`), which plasma downloads and unpacks itself into
~/.plasma/data/plugins/<name>/<commit> (no mise: Windows' Smart App Control blocks an unsigned mise.exe, and a plugin needs nothing but the
Python plasma runs in); with `--edit PATH` a link to PATH. The key reaches the one download, as its bearer token, and nothing else: no file,
no output, no `os.environ` of plasma's."""
import collections
import contextlib
import copy
import http.client
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request

from plasma import lib, sysutil

FILE = "plasma-plugin.json"
TOKEN = "<PLUGIN>"
CROSS = re.compile(r"<PLUGIN:([a-z0-9][a-z0-9._-]*)>")
KEYS = ("skills", "scripts", "instructions", "harness", "permissions_file", "ignore", "settings", "setup", "guide", "worktrees", "env", "catalogue", "busy", "gate")
GATE_KEYS = ("workflow", "script", "catalogue", "lib")
HARNESSES = ("claude", "codex", "agy")
REPO = re.compile(r"^(?:https://github\.com/)?([A-Za-z0-9][A-Za-z0-9._-]*)/([A-Za-z0-9._-]+?)(?:\.git)?(?:@([0-9a-f]{40}))?$")
DEFAULT_KEY = "GITHUB_TOKEN"
KEY_CLASSES = "the `gh` login token (`gh auth token`) or a classic personal access token with the `repo` scope (never a fine-grained one)"
CALL_TIMEOUT, INSTALL_TIMEOUT = 60, 900
MAX_ARCHIVE = 512 * 2**20  # a plugin archive larger than this is refused, never unpacked
MAX_UNPACKED = 2 * 2**30  # nor one whose files add up to more than this
SHA = re.compile(r"^[0-9a-f]{40}$")
NAME = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
ENVVAR = re.compile(r"^[A-Z_][A-Z0-9_]*$")
SKILL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# What a script path may hold: no glob, no character of a rule's own syntax, no backslash.
ENTRY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")  # a command name a plugin's bin/ may hold
SCRIPT = re.compile(r"^[A-Za-z0-9._/-]+$")
PART = "framework"  # the part of the claims of apex's generated file and ignore block since before plugins: a new name would orphan every project's claim
INTEGRATIONS = ("consent", "notifications")  # the integrations a settings file reports; a name plasma has no switch for is false
PERMISSIONS_SCHEMA = 1
# The keys of a permissions file. One not here (and not `_`-prefixed, a comment) is refused: ignored, the rows it listed would not guard anything.
PERMISSION_KEYS = ("schema", "allow", "not_allowed", "owner_only")
# A command that runs whatever follows it: `Bash(<one of these>:*)` allows any program or package script.
RUNNERS = frozenset("""python python3 node nodejs deno bun ruby perl php lua bash sh zsh fish dash env sudo xargs eval exec
                       npm npx pnpm pnpx yarn pip pip3 pipx uv uvx poetry cargo gem bundle composer mise""".split())
RULE = re.compile(r"^([A-Za-z0-9_.*-]+)(?:\((.*)\))?$", re.S)
# The fields no one can fill in without looking at the project: which paths always go to a person and the quick build commands `apex wave` runs.
UNARMED_FIELDS = ("protected_paths", "checks_quick")


def name_error(name):
    """None when `name` is one lowercase name (the folder of `plugins/`), else why not. A `name@marketplace` is a Claude Code plugin."""
    if not isinstance(name, str) or not NAME.match(name):
        return "plugins entry %r is not one lowercase name (letters, digits, . _ -)" % (name,)
    return None


def list_error(names):
    """Why the `plugins` list of a project is refused, or None; an entry with `@` is named a Claude Code plugin."""
    for n in names:
        if isinstance(n, str) and "@" in n:
            return "plugins entry %r is a Claude Code plugin (name@marketplace): list it in plugins_keep; `plugins` holds the names of plasma's own" % n
        why = name_error(n)
        if why:
            return why
    return None


def folder(name):
    return os.path.join(lib.MACHINE, "plugins", name)


def installed():
    """The names of the folders of `plugins/` that hold a plasma-plugin.json, sorted."""
    try:
        names = os.listdir(os.path.join(lib.MACHINE, "plugins"))
    except FileNotFoundError:
        return []
    return sorted(n for n in names if NAME.match(n) and os.path.isfile(os.path.join(folder(n), FILE)))


def _script_error(name, rel):
    """None when `rel` is a relative path to a file inside the plugin's real folder, else why not."""
    return _path_error(os.path.realpath(folder(name)), rel, os.path.isfile, "the script %r is not a file inside the plugin's folder")


def _path_error(home, rel, exists, missing):
    """None when `rel` is a relative path (no glob, no `..`) to what `exists` accepts inside the real folder `home`, else why not."""
    if not isinstance(rel, str) or not SCRIPT.match(rel) or rel.startswith("/") or ".." in rel.split("/"):
        return "%r is not a relative path inside the plugin (no *, no .., no absolute path)" % (rel,)
    real = os.path.realpath(os.path.join(home, rel))
    if not sysutil.is_inside(real, home) or not exists(real):
        return missing % rel
    return None


def gate_error(gate, home):
    """None when `gate` is a valid `gate` section of the plugin whose real folder is `home`, else why not: a table of exactly GATE_KEYS,
    the workflow, the script and the catalogue each a file of the plugin, `lib` a folder of it."""
    if not isinstance(gate, dict) or sorted(gate) != sorted(GATE_KEYS):
        return "gate is not a table of %s" % ", ".join(GATE_KEYS)
    for key in GATE_KEYS:
        folder_key = key == "lib"
        why = _path_error(home, gate[key], os.path.isdir if folder_key else os.path.isfile,
                          "gate.%s %%r is not a %s inside the plugin's folder" % (key, "folder" if folder_key else "file"))
        if why:
            return "gate.%s: %s" % (key, why)
    return None


def _strings(v):
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def load(name):
    """(the plugin's file as a dict with every key present, None), or (None, why): the folder or the file is missing, it is not JSON
    or not an object, a field has the wrong type, it has a `permissions` key, or a script is not a file of the folder. `<PLUGIN>` is
    not yet replaced."""
    why = name_error(name)
    if why:
        return None, why
    if not os.path.isdir(folder(name)):
        return None, "no folder plugins/%s" % name
    try:
        text = lib.read_text(os.path.join(folder(name), FILE))
    except lib.Unreadable as e:
        return None, "plugins/%s/%s cannot be read (%s)" % (name, FILE, e.reason)
    if text is None:
        return None, "plugins/%s has no %s" % (name, FILE)
    try:
        doc = json.loads(text)
    except ValueError as e:
        return None, "plugins/%s/%s is not valid JSON (%s)" % (name, FILE, e)
    if not isinstance(doc, dict):
        return None, "plugins/%s/%s is not a JSON object" % (name, FILE)
    if "permissions" in doc:
        return None, "plugins/%s/%s: a plugin grants permissions by listing its `scripts`, not with `permissions`" % (name, FILE)
    unknown = sorted(k for k in doc if k not in KEYS and not k.startswith("_"))
    if unknown:
        return None, "plugins/%s/%s: unknown manifest key %s (the keys are %s)" % (name, FILE, ", ".join(unknown), ", ".join(KEYS))
    skills, scripts = doc.get("skills", []), doc.get("scripts", [])
    if not _strings(skills) or not all(SKILL.match(s) for s in skills):
        return None, "plugins/%s/%s: skills is not a list of skill names" % (name, FILE)
    if not _strings(scripts):
        return None, "plugins/%s/%s: scripts is not a list of strings" % (name, FILE)
    if not isinstance(doc.get("instructions", ""), str):
        return None, "plugins/%s/%s: instructions is not a string" % (name, FILE)
    harness, setup, guide = doc.get("harness", []), doc.get("setup", []), doc.get("guide", "")
    if not _strings(harness) or any(h not in HARNESSES for h in harness):
        return None, "plugins/%s/%s: harness is not a list of %s" % (name, FILE, ", ".join(HARNESSES))
    if not _strings(setup):
        return None, "plugins/%s/%s: setup is not a list of command strings" % (name, FILE)
    if not isinstance(guide, str) or (guide and not SCRIPT.match(guide)):
        return None, "plugins/%s/%s: guide is not a relative path in the plugin" % (name, FILE)
    if any(not isinstance(doc.get(k, False), bool) for k in ("ignore", "settings", "worktrees")):
        return None, "plugins/%s/%s: ignore, settings and worktrees are true or false" % (name, FILE)
    env = doc.get("env", {})
    if not isinstance(env, dict) or not all(isinstance(k, str) and ENVVAR.match(k) and isinstance(v, str) for k, v in env.items()):
        return None, "plugins/%s/%s: env is not a table of variable name to the project field that names its secret" % (name, FILE)
    for key in ("catalogue", "busy"):
        cmd = doc.get(key, [])
        if not _strings(cmd) or (cmd and (not SCRIPT.match(cmd[0]) or cmd[0].startswith("/") or ".." in cmd[0].split("/"))):
            return None, "plugins/%s/%s: %s is not a command whose first word is a relative path in the plugin" % (name, FILE, key)
    why = next(filter(None, (_script_error(name, r) for r in scripts)), None)
    if why:
        return None, "plugins/%s/%s: %s" % (name, FILE, why)
    rules, why = _permission_rules(name, doc.get("permissions_file"))
    if why:
        return None, "plugins/%s/%s: %s" % (name, FILE, why)
    gate = doc.get("gate")
    why = gate_error(gate, os.path.realpath(folder(name))) if gate is not None else None
    if why:
        return None, "plugins/%s/%s: %s" % (name, FILE, why)
    return {"skills": list(skills),
            "allow": ["Bash(%s %s/%s:*)" % (py, TOKEN, r) for r in scripts for py in ("python3", "python")] + rules,
            "additionalDirectories": [TOKEN] if scripts else [],
            "instructions": doc.get("instructions", ""), "harness": list(harness), "ignore": doc.get("ignore", False),
            "settings": doc.get("settings", False), "worktrees": doc.get("worktrees", False), "env": dict(env),
            "catalogue": list(doc.get("catalogue", [])), "busy": list(doc.get("busy", [])), "gate": dict(gate) if gate else None, "permissions_file": doc.get("permissions_file"), "setup": [cross(c, lambda n: lib.portable(folder(n))) for c in setup], "guide": guide}, None


def cross(text, where):
    """`text` with each `<PLUGIN:other>` written as `where("other")`, the form of that plugin's folder (`folder`, under the machine's plugins/)
    the text is kept in."""
    return CROSS.sub(lambda m: where(m.group(1)), text)


def _permission_rules(name, rel):
    """([the rules of the plugin's permissions file], None) or (None, why not). The file is read inside the plugin's folder and linted by
    permission_errors (a rule that is too broad is refused); the roles each row names are the
    plugin's own, so none is checked against a table of apex's."""
    if rel is None:
        return [], None
    why = _script_error(name, rel)
    if why:
        return None, why.replace("script", "permissions file")
    doc, err = lib.json_or_error(os.path.join(os.path.realpath(folder(name)), rel))
    if err is not None:
        return None, "the permissions file %s cannot be read (%s)" % (rel, err)
    roles = {r for row in (doc.get("allow") or [] if isinstance(doc, dict) else []) if isinstance(row, dict)
             for r in (row.get("roles") if isinstance(row.get("roles"), list) else [])}
    errs = permission_errors(doc, roles, [])
    if errs:
        return None, "the permissions file %s: %s" % (rel, "; ".join(errs))
    return [cross(r["rule"], lambda n: lib.portable(folder(n))) for r in doc["allow"]], None


def production_error(name, prof):
    """Why plugin `name`'s permissions file is refused for the project `prof`, or None: a rule that overlaps one of the project's
    `production.commands` (permission_errors) is the one lint that needs the project, so it runs per project and not in `load`."""
    spec, _ = load(name)
    commands = (prof.get("production") or {}).get("commands") if isinstance(prof.get("production"), dict) else None
    if not spec or not spec["permissions_file"] or not commands:
        return None
    doc, err = lib.json_or_error(os.path.join(os.path.realpath(folder(name)), spec["permissions_file"]))
    if err is not None or not isinstance(doc, dict):
        return None
    roles = {r for row in doc.get("allow") or [] if isinstance(row, dict)
             for r in (row.get("roles") if isinstance(row.get("roles"), list) else [])}
    errs = [e for e in permission_errors(doc, roles, commands) if "production command" in e]
    return "the permissions file %s: %s" % (spec["permissions_file"], "; ".join(errs)) if errs else None


def _union(*lists):
    return list(dict.fromkeys(x for items in lists for x in items))


def merge(prof, names):  # noqa: C901
    """A copy of `prof` with what each plugin of `names` brings: its skills in `skills_keep` of a project that trims skills (one with
    `skills_keep`, or `plugins_keep` that is not empty; adding the list to an untrimmed project would trim it), and its rules and
    directories in `permissions`, `<PLUGIN>` written as the plugin's folder (`folder`) in the home form (`~/.plasma/plugins/<name>`):
    the system document's paragraph shows the script that way, and Claude Code matches a Bash rule by the prefix of the typed
    command; a folder outside HOME keeps its absolute path. A plugin with no folder or that `load` refuses adds nothing. `~` is left for
    lib.resolved."""
    from plasma.system_doc import home_form  # here: a script that never merges (relink_skills.py) does not need system_doc
    out = dict(prof)
    trims = "skills_keep" in out or bool(out.get("plugins_keep"))
    for name in names:
        spec, _ = load(name)
        if spec is None or production_error(name, prof):
            continue
        here = home_form(folder(name))  # as sync_system_doc.py names it
        roots = [here]
        if trims and "*" not in out.get("skills_keep", []):
            out["skills_keep"] = _union(out.get("skills_keep", []), spec["skills"])
        if "claude" in spec["harness"] and out.get("plugins_keep"):
            from plasma import marketplace  # here: marketplace imports lib only, but relink_skills.py loads this module in a toy root
            mark, _ = marketplace.plugin_name(folder(name))
            if mark:
                out["plugins_keep"] = _union(out["plugins_keep"], ["%s@%s" % (mark, mark)])
        dirs = spec["additionalDirectories"] + ([os.path.realpath(lib.expand(out["project_path"]))] if spec["worktrees"] and out.get("project_path") else [])
        if spec["allow"] or dirs:
            perms = dict(out.get("permissions") or {})
            if spec["allow"]:
                perms["allow"] = _union(perms.get("allow", []), [r.replace(TOKEN, p) for r in spec["allow"] for p in roots])
            if dirs:
                perms["additionalDirectories"] = _union(perms.get("additionalDirectories", []), [d.replace(TOKEN, here) for d in dirs])
            out["permissions"] = perms
    return out


def local_refusal():
    """The `!` line for a non-empty `local_plugins` of config/plasma.json, which nothing reads any more; [] when it is empty or missing."""
    if not lib.settings().get("local_plugins"):
        return []
    return ["   ! local_plugins in config/plasma.json is not read any more: link a plugin folder of your own with `plasma plugin add NAME --edit PATH` "
            "(its plasma-plugin.json says `\"harness\": [\"claude\"]` for Claude Code to load it), then empty local_plugins"]


def setup_commands(name, project):
    """The `setup` commands of plugin `name` with `<PROJECT>` written as `project` (what `plasma project add` runs); [] for a plugin that
    cannot be read."""
    spec, _ = load(name)
    return [c.replace("<PROJECT>", project).replace(TOKEN, lib.portable(folder(name))) for c in spec["setup"]] if spec else []


def _default_branch(ppath):
    """origin/HEAD's branch; else the checkout's own; None where git cannot say (no repository, detached HEAD)."""
    ref = lib._git_out(ppath, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if ref:
        return ref.split("/", 1)[1] if "/" in ref else ref
    return lib._git_out(ppath, "symbolic-ref", "--short", "HEAD") or None


def _table(plugin):
    """The plugin's own table of config/plasma.json: `plugin_settings.<name>`, else the `framework` table, where apex's models, limits and
    paths were before plugins had one (a data migration moves it)."""
    settings = lib.settings()
    own = settings.get("plugin_settings")
    own = own.get(plugin) if isinstance(own, dict) else None
    legacy = settings.get("framework")
    return own if isinstance(own, dict) else legacy if isinstance(legacy, dict) else {}


def overlay_error(own, base=None, at="plugin_settings"):
    """None when a project's `plugin_settings` holds a table wherever the stack's tables hold one, else why not: document() drops a plain
    value there, and every role would go to the plugin's defaults without a word. A `_` key is a note."""
    base = {plugin: _table(plugin) for plugin in own} if base is None else base
    for key, value in own.items():
        if isinstance(base.get(key), dict) and not key.startswith("_"):
            here = "%s.%s" % (at, key)
            why = overlay_error(value, base[key], here) if isinstance(value, dict) else here + " is not a JSON object"
            if why:
                return why
    return None


def _over(base, own):
    """`own` without its notes (`_` keys) laid over `base` key by key, at every depth where both hold a table, as a new dict."""
    return {**base, **{k: _over(base[k] if isinstance(base.get(k), dict) else {}, v) if isinstance(v, dict) else v
                       for k, v in own.items() if not k.startswith("_")}}


# The keys of a plugin's table that document() passes on; `_unread` names any other.
PASSED_ON = ("models", "limits", "rounds", "critique_rounds_unattended", "agents", "paths")


def _section(prof, plugin):
    """The plugin's table with the project's `plugin_settings.<plugin>` over it."""
    return _over(_table(plugin), prof.get("plugin_settings", {}).get(plugin, {}))


def _unread(prof, plugin):
    """One line for the keys of the plugin's table that plasma passes on to no plugin, which would otherwise change nothing without a word.
    `plugin_source` is passed over: plasma once wrote it into every new plasma.json, so it is no slip of the person's."""
    odd = sorted(k for k in _section(prof, plugin) if k not in PASSED_ON + ("plugin_source",) and not k.startswith("_"))
    return ["   plugin %s -> its settings hold %s, which plasma does not pass on (it passes on %s)" % (plugin, ", ".join(odd), ", ".join(PASSED_ON))] if odd else []


def document(prof, plugin, name):
    """The text of .claude/<plugin>.json as a dict, the same fixed context for every plugin that asks for a settings file (schema 1:
    project, factory, models, limits, rounds, agents, integrations, paths): the project's fields (a field it lacks is the default),
    the plugin's table with the project's `plugin_settings.<plugin>` over it (a key both lack is left out, so the plugin's own defaults
    apply) and the integrations' switches. `name` is the project's file name, the project's name when the project has none."""
    ppath = prof["project_path"]
    section = _section(prof, plugin)

    def table(key):
        v = section.get(key)
        return copy.deepcopy(v) if isinstance(v, dict) else {}

    factory = {"ui_bugs": prof.get("factory_ui_bugs") is True}  # the one key apex reads of the table

    doc = {
        "schema": 1,
        "framework": True,
        "project": {
            "name": prof.get("project") or name,
            "main_checkout": os.path.realpath(ppath),
            "default_branch": _default_branch(ppath),
            "factory_branch": "factory",
            "checks": list(prof.get("checks") or []),
            "protected_paths": list(prof.get("protected_paths") or []),
            "production": copy.deepcopy(prof.get("production") or {"branches": [], "commands": []}),
            "verdict_command": prof.get("verdict_command"),
            "ui": prof.get("ui") is True,
            # Fields the later parts of the framework add to projects: the schema's defaults until a project has them.
            "checks_quick": list(prof.get("checks_quick") or []),
            "default_branch_protected": prof.get("default_branch_protected") is True,
            "ui_image": copy.deepcopy(prof.get("ui_image")),
        },
        "factory": factory,
        "models": table("models"),
        "limits": table("limits"),
    }
    if prof.get("worktree_setup"):  # written only when set: a project without it leaves the file as it was (apex reads the empty list)
        doc["project"]["worktree_setup"] = list(prof["worktree_setup"])
    if "app_run" in prof:  # likewise: only a project with a screen to walk names one
        doc["project"]["app_run"] = copy.deepcopy(prof["app_run"])
    if "check_timeout_s" in prof:  # likewise: without it the file is as it was and apex applies its default (1200 s)
        doc["project"]["check_timeout_s"] = prof["check_timeout_s"]
    if "wave_ci" in prof:  # likewise: without it the file is as it was and apex reads false (no CI between waves)
        doc["project"]["wave_ci"] = prof["wave_ci"]
    if prof.get("team") is True:  # likewise: only a team project names it
        doc["project"]["team"] = True
    if prof.get("docs_branch") is True:  # likewise: only a team project that keeps its documents on a branch of their own
        doc["project"]["docs_branch"] = True
    if prof.get("repos"):  # likewise: a workspace without nested repos leaves the file as it was
        doc["project"]["repos"] = {n: dict(r, default_branch=_default_branch(os.path.join(ppath, r["path"])))
                                   for n, r in prof["repos"].items()}
    for key in ("rounds", "critique_rounds_unattended", "agents"):
        if key in section:
            doc[key] = section[key]
    doc["integrations"] = {n: (lib.on(n) if n in lib.INTEGRATIONS else False) for n in INTEGRATIONS}
    doc["paths"] = {k: lib.expand(v) for k, v in table("paths").items()}  # `~` and `<ROOT>` as this machine's paths
    return doc


def _norm(rule):
    """The literal head of a rule, to compare prefixes: `Bash(git push origin apex/*)` -> `Bash(git push origin apex/`,
    `Bash(git:*)` -> `Bash(git`."""
    s = rule[:-1] if rule.endswith(")") else rule
    for tail in (":*", "*"):
        if s.endswith(tail):
            return s[:-len(tail)]
    return s


def _broad(rule):
    """Why `rule` is too broad (or not a rule), or None: a tool without specifier, a `*` or empty specifier (so `Agent`,
    `Monitor` and `Workflow` need a name), a bare MCP server, an interpreter or package manager followed only by a
    wildcard. A bare `mcp__<server>__<tool>` names one tool and is narrow."""
    m = RULE.match(rule)
    if not m:
        return "is not a permission rule (`Tool` or `Tool(specifier)`)"
    tool, spec = m.groups()
    if spec is None:
        if tool.startswith("mcp__") and tool.count("__") >= 2 and "*" not in tool:
            return None
        return "has no specifier, so it allows every use of %s" % tool
    if spec.strip() in ("", "*", ":*"):
        return "allows every use of %s: the specifier is empty or `*`" % tool
    if tool == "Bash":
        body = spec.strip()
        wild = body.endswith("*")
        body = _norm("Bash(" + body)[len("Bash("):].strip()
        if wild and body in RUNNERS:
            return "allows any `%s` command (an interpreter or package manager followed only by a wildcard)" % body
    return None


def permission_errors(doc, roles, production):
    """The errors of a permissions list, as text, [] when it is clean (3.6 Appendix C): `doc` is the parsed
    file, `roles` the keys of the roles its rows name, `production` the project's `production.commands`. Shape (schema 1,
    `allow` a list of rows with a `rule` string and non-empty `roles`), then per rule: too broad, overlapping an
    `owner_only` prefix or a production command (one is a prefix of the other), a role that
    is not in `roles`."""
    if not isinstance(doc, dict):
        return ["the list is not a JSON object"]
    errs = []
    if doc.get("schema") != PERMISSIONS_SCHEMA:
        errs.append("schema is %r, not %d" % (doc.get("schema"), PERMISSIONS_SCHEMA))
    if not isinstance(doc.get("allow"), list):
        return errs + ["allow is not a list"]
    for key in sorted(k for k in doc if k not in PERMISSION_KEYS and not str(k).startswith("_")):
        errs.append("unknown key %r (the keys are %s)" % (key, ", ".join(PERMISSION_KEYS)))
    for key in ("not_allowed", "owner_only"):
        if key in doc and not (isinstance(doc[key], list) and all(isinstance(r, dict) for r in doc[key])):
            errs.append("%s is not a list of objects" % key)
    prefixes = []
    if isinstance(doc.get("owner_only"), list):
        for r in doc["owner_only"]:
            if isinstance(r, dict) and isinstance(r.get("prefix"), str) and r["prefix"].strip():
                prefixes.append(r["prefix"])
            else:
                errs.append("an owner_only row has no `prefix` string")
    prefixes = list(dict.fromkeys(prefixes))
    for i, r in enumerate(doc["allow"]):
        rule = r.get("rule") if isinstance(r, dict) else None
        if not isinstance(rule, str) or not rule.strip():
            errs.append("allow[%d] has no `rule` string" % i)
            continue
        why = _broad(rule)
        if why:
            errs.append("`%s` %s" % (rule, why))
            continue
        head = _norm(rule)
        for pre in prefixes:
            if head.startswith(pre) or pre.startswith(head):
                errs.append("`%s` overlaps the owner_only prefix `%s`" % (rule, pre))
        if rule.startswith("Bash("):
            body = head[len("Bash("):]
            for cmd in production:
                if isinstance(cmd, str) and cmd and (body.startswith(cmd) or cmd.startswith(body)):
                    errs.append("`%s` overlaps the production command `%s` of the project" % (rule, cmd))
        have = r.get("roles")
        if not (isinstance(have, list) and have and all(isinstance(x, str) for x in have)):
            errs.append("`%s` has no `roles` (a non-empty list of roles)" % rule)
        else:
            for role in have:
                if role not in roles:
                    errs.append("`%s` names the role `%s`, which is not one of the plugin's roles" % (rule, role))
    return errs

# `plans` of a project: the Claude Code plugins it lists, as skills.settings_document turns each on (enabledPlugins and the marketplace
# declaration, owned claims) and as launch.py puts them in a profile's session. `worktrees`: the plugin makes linked worktrees, so
# worktree.baseRef is "head".
Plan = collections.namedtuple("Plan", "plugin name source worktrees")


def plans(prof):
    """The Plan of each plugin `prof` lists whose manifest says `claude` and whose folder is a directory marketplace."""
    from plasma import marketplace  # here: relink_skills.py loads this module in a toy root with lib alone
    out = []
    for n in prof.get("plugins") or []:
        spec, _ = load(n)
        mark, _ = marketplace.plugin_name(folder(n)) if spec and "claude" in spec["harness"] else (None, None)
        if mark:
            out.append(Plan("%s@%s" % (mark, mark), mark, {"source": "directory", "path": os.path.normpath(folder(n))}, spec["worktrees"]))
    return out


def refused(prof):
    """[(name, why)] of the plugins `prof` lists that are installed here and whose file `load` refuses."""
    return [(n, load(n)[1]) for n in prof.get("plugins") or [] if os.path.isdir(folder(n)) and load(n)[0] is None]


def with_env(prof, secrets):
    """`prof` with each variable a listed plugin's `env` names added to its env as `${<secret>}` when the store holds the secret (the
    project's own field named by the manifest, else the variable's own name; write_settings_local resolves it, as it does every
    `${NAME}`); `prof` itself with nothing to add."""
    add = {}
    for n in prof.get("plugins") or []:
        spec, _ = load(n)
        for var, field in (spec["env"] if spec else {}).items():
            secret = (prof.get(field) if field else None) or var
            if secrets.get(secret):
                add[var] = "${%s}" % secret
    return dict(prof, env=dict(prof.get("env") or {}, **add)) if add else prof


def _env_lines(spec, prof, secrets, n):
    return ["   plugin %s -> %s NOT RUN, NOT ARMED: %s is not in credentials/secrets.json (%s needs it)"
            % (n, var, (prof.get(field) if field else None) or var, n)
            for var, field in spec["env"].items() if not secrets.get((prof.get(field) if field else None) or var)]


TRACKED_FIX = "tracked by the repo: untrack it or set writes_tracked_files to true in the project file"


def tracked_generated(prof, file):
    """True when the project must never write a tracked file (`writes_tracked_files: false`) and git tracks `file` in it: the generated
    file a plugin writes (.claude/<plugin>.json holds this machine's paths) may have been committed from another machine, and an
    overwrite would dirty the repository. False where git cannot say anything (no repository)."""
    ppath = prof.get("project_path")
    return bool(lib.repo_owns_tracked_files(prof) and ppath and lib.in_git_repo(ppath)
                and lib.git_tracks(ppath, os.path.relpath(file, ppath).replace(os.sep, "/")))


def _write_file(ctx, prof, n, name, file):
    """The generated file and the ignore block that keeps it out of git status. Returns the lines to print."""
    from plasma import ignoreblock, owned  # here: relink_skills.py loads this module in a toy root with lib alone
    ppath = prof["project_path"]
    owner = prof.get("project") or name
    short = lib.short(file)
    spec, _ = load(n)
    block = []
    where = sysutil.leads_out(file, ppath) if spec["settings"] else None
    if where:
        return ["   ! plugin %s -> %s NOT written: it resolves to %s" % (n, short, lib.short(where))]
    if spec["ignore"]:
        if prof.get("framework_ignore_block") is False:  # kept out of this git on purpose: nothing to write, nothing to ask git
            ignored, block = True, ignoreblock.switched_off(ctx.apply, ppath, owner)
        else:
            try:
                ignored, block = ignoreblock.ensure(ctx.apply, ppath, n, lib.repo_owns_tracked_files(prof), owner)
            except lib.Unreadable as e:  # the project's .gitignore
                return ["   ! plugin %s -> %s NOT written: %s unreadable (%s)" % (n, short, lib.short(e.path), e.reason)]
        if not ignored:
            return block + ["   ! plugin %s -> %s NOT written: it is not known to be ignored" % (n, short)]
    if not spec["settings"]:
        return block
    if tracked_generated(prof, file):
        return block + ["   ! plugin %s -> %s NOT written: %s" % (n, short, TRACKED_FIX)]
    if os.path.islink(file):
        return block + ["   ! plugin %s -> %s NOT written: it is a link, which plasma never writes through" % (n, short)]
    doc = document(prof, n, name)
    text = lib.dumps(doc) + "\n"
    if lib.holds(file, text):
        state = "already current"
    else:
        state = ("updated" if os.path.exists(file) else "created") if ctx.apply else ("would update" if os.path.exists(file) else "would create")
        if ctx.apply:
            os.makedirs(os.path.dirname(file), exist_ok=True)
            lib.write_text(file, text)
    owned.record(file, [owned.claim("file", [], doc, owner)], ctx.apply, part=PART)
    return ["   plugin %s -> %s (%s)" % (n, short, state)] + _unread(prof, n) + block


def _drop_stale(ctx, ppath, keep):
    """Take out the generated files this project's earlier runs claimed (a `file` claim of part "framework" in <project>/.claude), except
    `keep`: those still wanted. Deleted while unchanged; one edited stays, named once, and its claim goes. Behind a `.claude`
    that leads out of the project it stays too, with its claim, so a later run or an uninstall still finds it."""
    from plasma import owned  # here: relink_skills.py loads this module in a toy root with lib alone
    out, claims = [], owned.load()[0]
    here = os.path.join(ppath, ".claude")
    away = sysutil.leads_out(here, ppath)
    for f in sorted(claims):
        mine = [c for c in claims[f] if c.get("part") == PART and c["kind"] == "file"]
        if os.path.dirname(f) != here or f in keep or not mine:
            continue
        found, value = owned.current(f, mine[0])
        if found and away:
            out.append("  ! plugin -> %s left in place: it resolves to %s" % (lib.short(f), lib.short(os.path.join(away, os.path.basename(f)))))
            continue
        if found and owned.removable(mine[0], value):
            out.append("   plugin -> %s (%s)" % (lib.short(f), "removed" if ctx.apply else "would remove"))
            if ctx.apply:
                lib.unlink(f)
        elif found:
            out.append("  ! plugin -> %s was edited by hand, left in place" % lib.short(f))
        owned.record(f, [], ctx.apply, part=PART)
    return out


def write(ctx, name, prof, secrets=None):
    """The lines of the per-project step of every plugin the project lists: the settings file of one that asks for it
    (`<project>/.claude/<plugin>.json`, written whole at each sync, never through a link) and its ignore block, the secrets its `env`
    wants, and the marketplace registration of one loaded by Claude Code. What the project does not list is taken out: the files and the
    ignore block an earlier run wrote (by claim, an edited one stays and is named). A listed plugin that is not installed here
    is one NOT RUN, NOT ARMED line, one whose file is refused a `!` line with the reason."""
    from plasma import ignoreblock, marketplace  # here: relink_skills.py loads this module in a toy root with lib alone
    out, ppath, keep, ignore = [], prof["project_path"], set(), False
    for n in prof.get("plugins") or []:
        spec, why = load(n)
        if spec is None:
            out.append("   ! plugin %s -> %s" % (n, why) if os.path.isdir(folder(n)) else
                       "   plugin %s -> %snot installed here, so the project gets nothing of it: `plasma plugin add OWNER/REPO` installs it" % (n, lib.NOT_ARMED))
            continue
        file = os.path.join(ppath, ".claude", n + ".json")
        if spec["settings"] or spec["ignore"]:
            ignore = ignore or spec["ignore"]
            keep.add(file) if spec["settings"] else None
            out += _write_file(ctx, prof, n, name, file)
        out += _env_lines(spec, prof, secrets or {}, n)
        if "claude" in spec["harness"]:
            mark, why = marketplace.plugin_name(folder(n))
            out += marketplace.register(ctx.apply, "plugin " + n, mark, folder(n)) if mark else ["   ! plugin %s -> %s" % (n, why)]
    if not ignore:
        out += ignoreblock.drop(ctx.apply, ppath, prof.get("project") or name)
    return out + _drop_stale(ctx, ppath, keep)
# ---- the doctor's rows of the plugins that write into a project: `framework ignore`, `framework fields`, `framework tags`


def _asks(key, only=None):
    """{project name: (its profile, [the plugins it lists whose manifest has `key`])} for each project that lists one (just `only` when given)."""
    out = {}
    for n, p in sorted(lib.projects().items()):
        if only is not None and n != only:
            continue
        have = [x for x in p.get("plugins") or [] if (load(x)[0] or {}).get(key)]
        if have:
            out[n] = (p, have)
    return out


def _none(row, only, what, why):
    """The SKIP of a row that found no plugin with `what`. A listed plugin that cannot be read here is named: it may have it."""
    lost = ["%s lists %s, which %s" % (name, n, "has a file plasma refuses" if os.path.isdir(folder(n)) else "is not installed here")
            for name, p in sorted(lib.projects().items()) if only in (None, name) for n in p.get("plugins") or [] if load(n)[0] is None]
    return lib.Result("SKIP", row, lib.NOT_ARMED + "%s, so %s" % (
        "; ".join(lost) or ("%s lists no plugin with %s" % (only, what) if only else "no project lists a plugin with %s" % what), why))


def ignore_row(only=None):
    """The `framework ignore` row: in every project that lists a plugin with an ignore block (just `only`, when given) git answers as the
    plugin needs for the sample paths (.apex/x/y.md and .apex/audit.tsv not ignored, .claude/<plugin>.json and .claude/worktrees/x and a file
    under ui-walk/ ignored), by `git check-ignore -v --no-index` asked of a scratch repository with the project's real layout
    (plasma/ignoreblock.py: the same function the sync uses, so the two agree). A FAIL names the path and the rule with file:line, and says
    when the rule is the machine's global ignore file. How many projects it looked at is in the detail; zero where such a project exists is
    a FAIL, and none at all is a SKIP, NOT RUN, NOT ARMED. A project with `framework_ignore_block: false` is switched off: not looked at,
    and a SKIP of the same wording when no other is."""
    from plasma import ignoreblock  # here: relink_skills.py loads this module in a toy root with lib alone
    wanted = _asks("ignore", only)
    tracked = ["%s: %s is %s" % (n, lib.short(os.path.join(p["project_path"], ".claude", x + ".json")), TRACKED_FIX)
               for n, (p, have) in wanted.items() for x in have if (load(x)[0] or {}).get("settings")
               and tracked_generated(p, os.path.join(p.get("project_path") or "", ".claude", x + ".json"))]
    if tracked:  # the sync leaves it as committed (#502), so the project stays dirty-free but the framework file is not the generated one
        return lib.Result("FAIL", "framework ignore", " | ".join(tracked))
    off = [n for n, (p, _) in wanted.items() if p.get("framework_ignore_block") is False]
    away = [n for n, (p, _) in wanted.items() if n not in off and lib.not_here(p)]  # no folder here: nothing to ask git about
    wanted = {n: v for n, v in wanted.items() if n not in off and n not in away}
    if not wanted:
        why = "; ".join((["framework_ignore_block is false in %s (the project keeps its framework documents out of its git on purpose)"
                          % ", ".join(off)] if off else []) + (["%s not on this machine" % ", ".join(away)] if away else []))
        if why:
            return lib.Result("SKIP", "framework ignore", lib.NOT_ARMED + "%s, so no project's ignore rules were looked at" % why)
        return _none("framework ignore", only, "an ignore block", "no project's ignore rules were looked at")
    looked, bad, skipped = [], [], []
    for name, (prof, have) in wanted.items():
        pp = prof.get("project_path")
        if prof.get("frozen"):
            skipped.append("%s (frozen: plasma writes nothing there)" % name)
        elif not pp or not lib.in_git_repo(pp):
            skipped.append("%s (not a git repository)" % name)
        else:
            try:
                wrong = ignoreblock.check(pp, have[0])
            except lib.Unreadable as e:  # an ignore file of the project's layout
                skipped.append("%s (%s unreadable: %s)" % (name, lib.short(e.path), e.reason))
                continue
            if wrong is None:
                skipped.append("%s (git did not answer)" % name)
                continue
            looked.append(name)
            if wrong:
                bad.append("%s: %s -- %s" % (name, ignoreblock._says(wrong), ignoreblock.advice(wrong, lib.repo_owns_tracked_files(prof))))
    skipped += ["%s (framework_ignore_block is false: switched off)" % n for n in off] + ["%s (not on this machine)" % n for n in away]
    note = "; not looked at: %s" % ", ".join(skipped) if skipped else ""
    if bad:
        return lib.Result("FAIL", "framework ignore", "looked at %d project(s)%s: %s" % (len(looked), note, " | ".join(bad)))
    if not looked:
        return lib.Result("FAIL", "framework ignore", "looked at 0 of %d framework project(s)%s" % (len(wanted), note))
    return lib.Result("PASS", "framework ignore", "looked at %d project(s) (%s): the sample paths are as the framework needs%s"
                      % (len(looked), ", ".join(looked), note))


def fields_row(only=None):
    """The `framework fields` row: for each project that lists a plugin with a settings file (just `only`, when given), which of its
    UNARMED_FIELDS the project file leaves unset. All set in every project looked at is a PASS. Any unset is a SKIP, NOT RUN, NOT ARMED, which
    says which (never a FAIL: the owner may leave them). No such project is a SKIP of the same
    wording: nothing was looked at."""
    wanted = _asks("settings", only)
    if not wanted:
        return _none("framework fields", only, "a settings file", "no field was looked at")
    unset = {n: [k for k in UNARMED_FIELDS if not p.get(k)] for n, (p, _) in wanted.items()}
    unset = {n: ks for n, ks in unset.items() if ks}
    looked = "looked at %d framework project(s)" % len(wanted)
    if not unset:
        return lib.Result("PASS", "framework fields", "%s: every field it is asked for is set (protected_paths, checks_quick)" % looked)
    return lib.Result("SKIP", "framework fields", lib.NOT_ARMED + "%s; unset: %s (propose them from the project's own files, then set them in "
                      "config/projects/<name>.claude.json)" % (looked, "; ".join("%s: %s" % (n, ", ".join(ks)) for n, ks in unset.items())))


def _ask(plugin, cmd, project_path):
    """(what `cmd`, a command of the plugin's file, printed when run in the project, None), or (None, the lines that say why it gave no answer): its own
    on an exit other than 0, else one that starts with NOT RUN. plasma never imports the plugin: its command line is the one door."""
    exe = os.path.join(folder(plugin), cmd[0])
    if not os.path.isfile(exe):
        return None, ["NOT RUN: %s is not there" % lib.short(exe)]
    try:
        r = subprocess.run([sys.executable, exe] + cmd[1:], cwd=project_path, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=30, env=dict(lib.git_env(), NoDefaultCurrentDirectoryInExePath="1"))  # Windows: no git.exe from the project's root
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, ["NOT RUN: %s did not run: %s" % (" ".join(cmd), e)]
    if r.returncode:
        return None, r.stderr.strip().splitlines() or r.stdout.strip().splitlines() or ["exit %d" % r.returncode]
    return r.stdout, None


def busy():
    """(open, unanswered, not_asked): the `busy` command of every plugin that a project on this machine lists, a frozen one too, run in that
    project's folder. `open` has (project, plugin, line) for each line printed, `unanswered` (project, plugin, why) for each command that gave
    no answer and (project, None, its file and why) for each project that cannot be read, and `not_asked` (plugin, why) once for each plugin
    that has no `busy` or whose file cannot be read."""
    skipped = []
    projects = lib.projects(skipped)
    running, not_asked = [], {}
    unanswered = [(name, None, "%s/%s.claude.json: %s" % (lib.short(lib.PROJECTS), name, why)) for name, why in lib.unreadable_projects(skipped).items()]
    for name, prof in sorted(projects.items()):
        if not os.path.isdir(prof.get("project_path") or ""):
            continue
        for plugin in prof.get("plugins") or []:
            spec, why = load(plugin)
            if not spec or not spec["busy"]:
                not_asked[plugin] = why or "its %s has no `busy`" % FILE
                continue
            text, lines = _ask(plugin, spec["busy"], prof["project_path"])
            if lines:
                unanswered.append((name, plugin, lines[-1]))
            else:
                running += [(name, plugin, line) for line in text.splitlines() if line.strip()]
    return running, unanswered, sorted(not_asked.items())


def _catalogue(plugin, project_path):
    """(source, tags, globs, None) from the plugin's `catalogue` command run in the project, or (None, 0, 0, why). `why` is the message the
    command printed, or says it could not be run."""
    cmd = load(plugin)[0]["catalogue"]
    text, lines = _ask(plugin, cmd, project_path)
    if lines:
        return None, 0, 0, next((l for l in lines if re.match(r"^[a-z0-9._-]+ tags:", l)), lines[-1])  # the command's own line, not the usage under it
    try:
        doc = json.loads(text)
        tags = doc["catalogue"]["tags"]
        return doc["source"], len(tags), sum(len(t["paths"]) for t in tags.values()), None
    except (ValueError, KeyError, TypeError) as e:
        return None, 0, 0, "NOT RUN: %s answered something else (%s)" % (" ".join(cmd), e)


# What the command says when the project cannot be asked at all: not a fault of its catalogue. Anything else it fails with is a FAIL.
NOT_RUN_REASONS = ("NOT RUN", "is not a commit", "not inside a git working tree", "not in a git repository", "no project.default_branch configured")


def _repos_fix(why, project, plugins):
    """The fix for apex's refusal of a `project.repos.NAME.path` entry, or None when `why` is not that. A repos entry that names a plugin
    plasma has not installed is a missing plugin (`plasma plugin add`); one that points outside the workspace is a plugin linked elsewhere
    (`plasma plugin add NAME --edit PATH`), which apex's path rule does not take: of apex's three refusals of a repos path (absolute, outside
    the workspace, not a folder) each is that cause once the plugin is installed. Neither is a fault of `.github/tags.json`. Only a name
    in `plugins` (the project's plugin list) is called a plugin; any other repos entry returns None (_settings_fix's)."""
    m = re.search(r"project\.repos\.([^.\s]+)\.path ", why)
    if not m:
        return None
    plugin = m.group(1)
    if plugin not in plugins:
        return None
    if not os.path.exists(folder(plugin)):
        return ("the plugin %s, which the repos entry names, is not installed: run `plasma plugin add OWNER/%s` (or `plasma plugin add %s --edit PATH`"
                " for a folder of your own), then plasma doctor %s again" % (plugin, plugin, plugin, project))
    if "not a folder inside the workspace" in why or "not a path relative to the workspace" in why or " is not a folder" in why:
        return ("the repos entry %s points at a plugin linked outside the workspace (`plasma plugin add %s --edit PATH`), and apex takes only a "
                "path inside it: give the entry a folder inside the workspace, or take it out of project.repos, then plasma doctor %s again"
                % (plugin, plugin, project))
    return None


def _settings_fix(why, project, prof):
    """The fix for apex's refusal of the project's settings, or None when `why` is about the catalogue. The settings are the generated
    .claude/<plugin>.json, which the next sync writes again, so the fix names the file that sets the field: the shared one or the project's own."""
    m = re.match(r"[a-z0-9._-]+ tags: (?:.*[\\/]\.claude[\\/][a-z0-9._-]+\.json: |(?=project\.))(?:project\.)?(\w+)", why)
    if not m:
        return None
    file = os.path.join(lib.STACK, "config", "projects", project + ".claude.json")
    if prof.get("shared"):
        shared = os.path.join(prof["project_path"], prof["shared"])
        if m.group(1) in lib.read_json(shared, quiet=True):
            file = shared
    return "correct `%s` in %s, run `plasma sync --apply %s`, then plasma doctor %s again" % (m.group(1), file, project, project)


def tags_row(only=None):
    """The `framework tags` row: for each project that lists a plugin with a `catalogue` command (just `only`, when given), which tag
    catalogue it reads there (its own `.github/tags.json` at the default branch, or the plugin's default), how many tags and globs it looked
    at, and how many `protected_paths` globs plasma's project file holds that the plugin counts as `area:protected`. Any failure that is not a
    named not-run cause (NOT_RUN_REASONS) is a FAIL naming the project, the reason and the file to edit. A project that could not be asked
    (no git, no default branch) is named and not counted: PASS needs one project looked at; none looked at, or no such
    project, is a SKIP, NOT RUN, NOT ARMED."""
    wanted = _asks("catalogue", only)
    if not wanted:
        return _none("framework tags", only, "a tag catalogue", "no catalogue was looked at")
    looked, bad, skipped = [], [], []
    for name, (prof, have) in wanted.items():
        pp = prof.get("project_path")
        if not pp or not os.path.isdir(pp):  # first: git runs in the folder, and a folder that is not here is never asked
            skipped.append("%s (not on this machine)" % name)
            continue
        source, n_tags, n_globs, why = _catalogue(have[0], pp)
        if why is not None:
            if any(m in why for m in NOT_RUN_REASONS):
                skipped.append("%s (%s)" % (name, why))
            else:
                bad.append("%s: apex failed: %s -- fix: %s" % (name, why, _repos_fix(why, name, prof.get("plugins") or []) or _settings_fix(why, name, prof) or
                           "edit and commit %s on %s (or delete it to use apex's default), then run plasma doctor %s again"
                           % (os.path.join(pp, ".github", "tags.json"), _default_branch(pp) or "the default branch", name)))
            continue
        protected = len([g for g in (prof.get("protected_paths") or []) if isinstance(g, str)])
        looked.append("%s: %s, %d tag(s), %d glob(s); %d protected_paths glob(s) in plasma's project file, which apex counts as area:protected" % (
            name, "its own catalogue (%s)" % source if source != "default" else "apex's default catalogue", n_tags, n_globs, protected))
    note = "; not looked at: %s" % ", ".join(skipped) if skipped else ""
    if bad:
        return lib.Result("FAIL", "framework tags", "looked at %d project(s)%s: %s" % (len(looked), note, " | ".join(bad)))
    if not looked:
        return lib.Result("SKIP", "framework tags", lib.NOT_ARMED + "looked at 0 of %d framework project(s)%s" % (len(wanted), note))
    return lib.Result("PASS", "framework tags", "looked at %d project(s)%s: %s" % (len(looked), note, " | ".join(looked)))



# ---- a plugin's pin and its link: `plasma plugin add|list|remove`


def pin_entry(name, repo, sha, var=DEFAULT_KEY):
    """The toolchain.json entry that pins plugin `name` at `sha` of `repo` ("owner/repo"): the url of that commit's archive, which plasma
    downloads itself (_install), and `key_var`, the secret sent as its bearer token. The `headers` entry keeps the form mise read when it
    installed pins (`{{ env.VAR | default(value='') }}`, so an older plasma.toml still renders with the variable unset); nothing reads it now."""
    return {"name": "http:" + name, "version": sha, "why": "plasma plugin %s, pinned by `plasma plugin add`" % name, "plugin": name, "repo": repo,
            "key_var": var, "options": {"url": "https://github.com/%s/archive/{{ version }}.tar.gz" % repo, "format": "tar.gz",
                                        "headers": {"Authorization": "Bearer {{ env.%s | default(value='') }}" % var}}}


def pins():
    """{plugin name: its toolchain.json entry}: the entries that `pin_entry` wrote."""
    from plasma import toolchain
    doc = lib.read_json(toolchain.MANIFEST, quiet=True)
    return {e["plugin"]: e for e in (doc.get("tools") if isinstance(doc, dict) else None) or [] if isinstance(e, dict) and isinstance(e.get("plugin"), str)}


def _run(argv, timeout, env=None):
    """(exit code, stdout, last two lines of stderr) of argv; a command that cannot run is (None, "", why)."""
    exe = sysutil.which(argv[0])  # a .cmd or a .bat is found only this way on Windows
    if not exe:
        return None, "", "%s is not on PATH" % argv[0]
    try:
        r = subprocess.run([exe] + argv[1:], capture_output=True, text=True, timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "", "%s: %s" % (type(e).__name__, e)
    return r.returncode, r.stdout, " | ".join(r.stderr.strip().splitlines()[-2:])


def _secret(var):
    """The value of secret `var`, "" when the store lacks it. Read from credentials/secrets.json directly, never printed."""
    from plasma import mcp
    value = mcp.load_secrets(quiet=True).get(var)
    return value if isinstance(value, str) else ""


def pin_dir(entry):
    """Where plasma unpacks the pin `entry` (a pin_entry): <machine folder>/data/plugins/<plugin>/<commit>."""
    return os.path.join(lib.MACHINE, "data", "plugins", entry["plugin"], entry["version"])


class FetchError(Exception):
    """Why a plugin archive was not downloaded, in words that never hold the key (urllib's own messages can quote a header)."""


def _github(url):
    """Whether `url` is https on github.com or one of its hosts (codeload.github.com, where an archive redirects): the only places the key goes."""
    p = urllib.parse.urlsplit(url)
    host = (p.hostname or "").lower()
    return p.scheme == "https" and (host == "github.com" or host.endswith(".github.com"))


class _KeepKeyOnGitHub(urllib.request.HTTPRedirectHandler):
    """urllib copies every header to a redirect's target; this one drops the key when the target is not GitHub over https."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and not _github(newurl):
            new.remove_header("Authorization")
        return new


def _get(url, token):
    """The bytes at `url`, with `token` as the bearer token when there is one: the one download of a plugin's archive. The key goes only to
    GitHub over https, a key holding a character a header cannot carry is refused before anything is sent, and every failure is a FetchError
    whose words hold no key (an HTTPError passes through, for its status)."""
    if not url.startswith("https://"):
        raise FetchError("%s is not an https address" % url)
    headers = {"User-Agent": "plasma-plugin"}
    token = (token or "").strip()  # a key of only whitespace is no key: no header, as with none
    if token:
        if not token.isascii() or not token.isprintable() or " " in token:
            raise FetchError("the key holds a character a request header cannot carry (a line break, a space?): fix it in credentials/secrets.json")
        if _github(url):
            headers["Authorization"] = "Bearer " + token
    try:
        with urllib.request.build_opener(_KeepKeyOnGitHub).open(urllib.request.Request(url, headers=headers), timeout=INSTALL_TIMEOUT) as r:
            data = r.read(MAX_ARCHIVE + 1)
    except urllib.error.HTTPError:
        raise
    except urllib.error.URLError as e:
        raise FetchError("could not reach %s (%s)" % (urllib.parse.urlsplit(url).hostname, e.reason if isinstance(e.reason, str) else type(e.reason).__name__)) from None
    except (OSError, ValueError, http.client.HTTPException) as e:  # IncompleteRead (a dropped download) is an HTTPException, not an OSError
        raise FetchError("could not download %s (%s)" % (url, type(e).__name__)) from None
    if len(data) > MAX_ARCHIVE:
        raise FetchError("the archive is larger than %d MB" % (MAX_ARCHIVE // 2**20))
    return data


def _unpack(data, dest):
    """None, or why the gzip tar `data` was not unpacked into `dest`: unpacked beside it with tarfile's `data` filter (no path out of the
    folder, no device, no absolute link), its one top folder (GitHub's `<repo>-<commit>/`) taken as the root, then renamed into place, so
    `dest` exists only whole."""
    if not hasattr(tarfile, "data_filter"):
        return "Python %d.%d.%d cannot unpack an archive safely (it lacks tarfile's data filter): upgrade Python" % sys.version_info[:3]
    parent = os.path.dirname(dest)
    lib.makedirs(parent)
    tmp = tempfile.mkdtemp(prefix=".unpack-", dir=parent)
    try:
        try:
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
                size = sum(m.size for m in tar.getmembers())
                if size > MAX_UNPACKED:
                    return "the archive unpacks to %d MB, more than the %d MB plasma allows" % (size // 2**20, MAX_UNPACKED // 2**20)
                tar.extractall(tmp, filter="data")
        except (tarfile.TarError, OSError, EOFError, ValueError) as e:
            return "the archive cannot be unpacked (%s: %s)" % (type(e).__name__, e)
        top = os.listdir(tmp)
        one = os.path.join(tmp, top[0]) if len(top) == 1 else ""
        root = one if one and os.path.isdir(one) and not os.path.islink(one) else tmp  # a top link (to `.`) is no folder to take as the root
        try:
            os.replace(root, dest)
        except OSError as e:
            if not os.path.isdir(dest):  # another run that unpacked the same pin first is no failure
                return "%s cannot be made (%s)" % (lib.short(dest), e.strerror or e)
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _install(entry):
    """(the install's folder, None) or (None, why): the pin's archive downloaded with the key's value as the bearer token (none when the
    store lacks it) and unpacked into pin_dir; a pin already there is not fetched again."""
    if name_error(entry.get("plugin")) or not SHA.match(str(entry.get("version"))):
        return None, "the pin %r is not a plugin name at a 40-character commit" % ((entry.get("plugin"), entry.get("version")),)
    dest = pin_dir(entry)
    if os.path.isdir(dest):
        return dest, None
    url = entry["options"]["url"].replace("{{ version }}", entry["version"])
    try:
        data = _get(url, _secret(entry.get("key_var") or DEFAULT_KEY))
    except urllib.error.HTTPError as e:
        return None, not_found(entry) if e.code == 404 else "GitHub answered %s for %s" % (e.code, url)
    except FetchError as e:
        return None, str(e)
    why = _unpack(data, dest)
    return (None, why) if why else (dest, None)


def _pin_link(link, name):
    """Whether the link `link` names an install of plugin `name`'s pin: a folder named after a commit inside data/plugins/<name>/ (plasma's
    own) or inside a folder called http-<name> (mise's, from before plasma unpacked pins itself). Anything else, a folder of the person's own
    that `plasma plugin add --edit` linked included, is not."""
    try:
        if not os.path.islink(link):
            return False
        target = os.path.normpath(os.readlink(link))
    except OSError:
        return False
    parent = os.path.dirname(target)
    return bool(SHA.match(os.path.basename(target))) and (
        os.path.basename(parent) == "http-" + name or sysutil.canonical(parent) == sysutil.canonical(os.path.join(lib.MACHINE, "data", "plugins", name)))


def pin_installed(entry):
    """The folder the pin `entry` is installed in, or None: plasma's own (pin_dir), else the install mise made before plasma unpacked pins
    itself, when plugins/<name> still links to it at this very commit (so an upgraded machine is not told a working plugin is missing)."""
    if os.path.isdir(pin_dir(entry)):
        return pin_dir(entry)
    link = folder(entry["plugin"])
    if _pin_link(link, entry["plugin"]) and os.path.basename(os.path.normpath(os.readlink(link))) == entry["version"] and os.path.isdir(link):
        return os.path.realpath(link)
    return None


def ensure(entry):
    """None, or why the pin `entry` is not installed: `plasma toolchain --fix`'s step for a plugin pin. It is installed, and plugins/<name>
    is linked to it unless that is a folder or an `--edit` link of the person's own."""
    path, why = _install(entry)
    if why:
        return why
    link = folder(entry["plugin"])
    if not os.path.lexists(link) or _pin_link(link, entry["plugin"]):
        return _link(entry["plugin"], path)
    return None


def not_found(entry):
    """What a 404 for a pin means: GitHub answers 404 to a read it will not allow, so the key is missing or is not of a class that reaches it."""
    return ("GitHub answered 404 for %s at %s: the key %s in credentials/secrets.json is missing, or cannot read the repository; "
            "the keys that reach it are %s" % (entry["repo"], entry["version"][:7], entry["key_var"], KEY_CLASSES))


def archive_status(url, token):
    """The HTTP status GitHub answers a read of `url` with the key as a bearer token (none when `token` is empty), or None when it cannot be
    asked. As in _get, the key goes only to GitHub over https, a redirect elsewhere drops it, and a key a header cannot carry is not sent."""
    if not url.startswith("https://"):
        return None
    token = (token or "").strip()
    headers = {"Authorization": "Bearer " + token} if token and _github(url) and token.isascii() and token.isprintable() and " " not in token else {}
    try:
        with urllib.request.build_opener(_KeepKeyOnGitHub).open(urllib.request.Request(url, method="HEAD", headers=headers), timeout=CALL_TIMEOUT) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (OSError, ValueError, http.client.HTTPException):
        return None


def pin_problem(name, entry):
    """Why the pinned plugin `name` has no folder now: the 404 of a private repository, or the fix for one that is only not installed."""
    status = archive_status(entry["options"]["url"].replace("{{ version }}", entry["version"]), _secret(entry["key_var"]))
    if status == 404:
        return not_found(entry)
    return "pinned at %s of %s but not installed: run `plasma toolchain --fix`, then `plasma plugin add %s`" % (entry["version"][:7], entry["repo"], entry["repo"])


def _write_pins(doc):
    """Write config/toolchain.json and mise's plasma.toml from it; the lines to print are returned, an error as its own `!` line."""
    from plasma import toolchain
    lib.makedirs(os.path.dirname(toolchain.MANIFEST))
    lib.write_text(toolchain.MANIFEST, lib.dumps(doc) + "\n")
    tools = toolchain.mise_tools(doc.get("tools", []))
    text = toolchain.render_mise(tools)
    state = toolchain.file_state(toolchain.mise_file(), text)
    if not tools and state in ("missing", "foreign", "unreadable"):  # nothing for mise to install: no file is needed, and a foreign one is not plasma's to judge
        return None
    if state in ("foreign", "unreadable"):
        return "%s is %s: plasma left it alone" % (toolchain.mise_file(), "not plasma's" if state == "foreign" else "unreadable")
    if state != "current":
        toolchain.write_files([("file:mise", toolchain.mise_file(), text)])
    return None


def _link(name, target):
    """plugins/<name> as a link to `target`, swapped in place; a real folder there is the person's own and stays."""
    link = folder(name)
    if os.path.lexists(link) and not os.path.islink(link):
        return "plugins/%s is a folder of its own, not a link: move it away first" % name
    lib.makedirs(os.path.dirname(link))
    lib.replace_symlink(target, link)
    return None


BIN_MARK = "plasma plugin cli shim"  # the marker line of a shim plasma wrote; a symlink is plasma's only when it names <plugins>/<name>/bin/<file>
_SHIM_OWNER = re.compile(r"^(?:rem|#) " + BIN_MARK + r": (\S+)", re.M)  # `rem` in a .cmd shim, `#` in the sh one Git Bash runs
_SELF_REF = re.compile(r"%~?[a-z]*0(?!\d)", re.I)  # %0, %~0, %~f0, %~dpnx0 ...: a batch file naming itself
_DP0 = re.compile(r"%~dp0", re.I)
BIN_HARNESSES = ("agy", "codex")  # the harnesses that need it: Claude Code puts an enabled plugin's bin/ on its own PATH


def _windows():
    return sysutil.WINDOWS


def bin_home():
    """~/.local/bin: where a plugin's `bin/` entries are made reachable, a folder the machine's shells already carry on PATH."""
    return os.path.join(lib.HOME, ".local", "bin")


def bin_wanted():
    """Whether a harness that needs the plugin commands on PATH is on (config/plasma.json `integrations`: agy or codex)."""
    return any(lib.on(h) for h in BIN_HARNESSES)


def _shim(name, source):
    """(the text of the shim of the plugin `name`'s `source` .cmd, None) or (None, why not). One batch layer: the plugin's own .cmd text with
    `%~dp0` made the folder of its bin/ by the path through the plugin folder's link (its `%` doubled), so the arguments are parsed once
    by the plugin's own lines, as running it directly parses them; calling it from a second batch file would parse them twice. A .cmd that
    names itself in any other way (`%0`, `%~f0`) cannot be moved this way and is refused."""
    try:
        with open(source, "rb") as fh:
            body = fh.read().decode("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return None, "%s/bin/%s cannot be read as text (%s)" % (name, os.path.basename(source), getattr(e, "strerror", None) or "not UTF-8")
    for m in _SELF_REF.finditer(body):
        if m.group(0).lower() != "%~dp0":
            return None, "%s/bin/%s locates itself by %s, not only by %%~dp0, so it cannot be made a shim" % (name, os.path.basename(source), m.group(0))
    here = os.path.join(folder(name), "bin") + "\\"
    if not here.isascii():
        return None, "%s/bin/%s: the path %s is not ASCII, which a batch file cannot hold in a form every console reads" % (name, os.path.basename(source), here)
    body = _DP0.sub(lambda _m: here.replace("%", "%%"), body)
    return "@echo off\r\nrem %s: %s (written by `plasma skills`, removed with the plugin)\r\n%s" % (BIN_MARK, name, body), None


def _sh_shim(name, source):
    """The text of the sh shim of the plugin `name`'s `source` (an sh script of its bin/), for Git Bash, which runs no .cmd file by its bare
    name: it execs the script by the path through the plugin folder's link, written with forward slashes (C:/...), which Git Bash takes."""
    path = os.path.join(folder(name), "bin", os.path.basename(source)).replace("\\", "/")
    return "#!/bin/sh\n# %s: %s (written by `plasma skills`, removed with the plugin)\nexec '%s' \"$@\"\n" % (BIN_MARK, name, path.replace("'", "'\\''"))


def _is_script(path):
    """Whether `path` starts with `#!`: a script Git Bash can run."""
    try:
        with open(path, "rb") as fh:
            return fh.read(2) == b"#!"
    except OSError:
        return False


def _exact(path):
    """(plugin, file) when the symlink `path` names exactly <plugins>/<plugin>/bin/<file> and is itself called <file> (plasma's own links are:
    a link of the person's under another name is theirs), else None (also for any other kind of file)."""
    if not os.path.islink(path):
        return None
    home = sysutil.canonical(os.path.join(lib.MACHINE, "plugins"))
    try:
        raw = os.readlink(path)
        raw = sysutil.canonical(raw if os.path.isabs(raw) else os.path.join(os.path.dirname(path), raw))
    except (OSError, ValueError):
        return None
    if raw == home or not sysutil.is_inside(raw, home, os.path):
        return None
    parts = raw[len(home):].lstrip("/\\").replace("\\", "/").split("/")  # plugin names are lower case: the folded form is the name
    if len(parts) == 3 and parts[1] == "bin" and sysutil.canonical(os.path.basename(path)) == parts[2]:
        return parts[0], parts[2]
    return None


def _ours(path):
    """The plugin a file of ~/.local/bin was made for when plasma wrote it (a shim carrying the marker, or a symlink that names exactly
    <plugins>/<plugin>/bin/<file>), else None: anything else in that folder is the person's own."""
    found = _exact(path)
    if found:
        return found[0]
    try:
        # a .cmd shim anywhere; on Windows also the extensionless sh shim (elsewhere plasma writes symlinks, so a plain file there is the person's)
        if os.path.isfile(path) and not os.path.islink(path) and (path.lower().endswith(".cmd") or _windows()):
            with open(path, encoding="utf-8", errors="replace") as fh:
                m = _SHIM_OWNER.search(fh.read(2048))
            return m.group(1) if m else None
    except OSError:
        pass
    return None


def search_path(with_home):
    """The absolute folders of this process's PATH (quotes stripped, empty and relative entries dropped: sysutil's reading of it) joined, without
    the bin/ of any installed plugin (Claude Code is the one that carries those) and, unless `with_home`, without ~/.local/bin: what a command
    resolves to for a harness that has neither."""
    own = {sysutil.canonical(os.path.realpath(os.path.join(folder(n), "bin"))) for n in installed()}
    home = bin_home()
    keep = []
    for d in sysutil._path_dirs():
        try:
            if sysutil.canonical(os.path.realpath(d)) not in own and (with_home or not sysutil.same(d, home)):
                keep.append(d)
        except (ValueError, OSError):  # an entry sysutil cannot read (on Windows a ':' in its tail) is no folder to search
            continue
    return os.pathsep.join(keep)


def _bin_entries(name):
    """([(command name, the name of its link in ~/.local/bin, the file it runs, the shim's text or None)], [what a plugin's bin/ holds that is
    left out], [an entry refused, and why]). Where `_windows()` is false each file of bin/ but a `.cmd` is an entry, its link named as it is.
    Where it is true `X.cmd` gives the command X a `X.cmd` shim (cmd.exe and PowerShell run no other file), and an sh script `X` (no dot, `#!`)
    a `X` sh shim for Git Bash (which runs no .cmd by its bare name); an `X` with no `X.cmd` beside it is said to be reachable from Git Bash
    only, and any other file without a `.cmd` is left out and said."""
    base = os.path.join(folder(name), "bin")
    try:
        files = sorted(n for n in os.listdir(base) if not n.startswith((".", "_")) and os.path.isfile(os.path.join(base, n)))
    except OSError:
        return [], [], []
    home, refused, plain = os.path.realpath(folder(name)), [], []
    for n in files:  # a name that is not a plain command name, or a link out of the plugin's own folder, is no entry
        if not ENTRY.match(n):
            refused.append("%s/bin/%s is not made reachable: %r is not a plain command name" % (name, n, n))
        elif not sysutil.is_inside(os.path.realpath(os.path.join(base, n)), home):
            refused.append("%s/bin/%s is not made reachable: it is a link to a file outside the plugin's folder" % (name, n))
        else:
            plain.append(n)
    files = plain
    if not _windows():
        return [(n, n, os.path.join(base, n), None) for n in files if not n.lower().endswith(".cmd")], [], refused
    found, left = {}, []
    folded = {f.lower() for f in files}
    for n in files:
        if n.lower().endswith(".cmd"):
            text, why = _shim(name, os.path.join(base, n))
            if why:
                refused.append(why)
            else:
                found[(n[:-4], n[:-4] + ".cmd")] = (os.path.join(base, n), text)
        elif "." not in n and _is_script(os.path.join(base, n)):  # an sh script: Git Bash's own shim, beside the .cmd one
            found[(n, n)] = (os.path.join(base, n), _sh_shim(name, n))
            if n.lower() + ".cmd" not in folded:
                left.append("%s/bin/%s has no .cmd beside it, so it is reachable from Git Bash only, not from cmd.exe or PowerShell" % (name, n))
        elif n.lower() + ".cmd" not in folded:
            left.append("%s/bin/%s has no .cmd beside it, so it is not reachable on Windows" % (name, n))
    return [(c, link, s, t) for (c, link), (s, t) in sorted(found.items())], left, refused


def bin_plan():
    """What `plasma skills` would do for the plugins' `bin/` entries: a dict of `active` (a harness that needs them is on: with none, nothing is
    made and what plasma wrote is removed), `refused` (an entry that cannot be made a shim, and why), `rows` (plugin, name, source, link, text, sh (on Windows, the shim Git Bash runs), state: ok, new, update, foreign or refused, with `why` for
    a refused one: a name that already resolves elsewhere on PATH is not shadowed), `stale` ((link, plugin) of what plasma wrote that nothing wants
    now), `notes` (what is left out, and a name two plugins hold: the first plugin by name keeps it) and `plugins` (the installed plugins that
    have a bin/ entry)."""
    active = bin_wanted()
    rows, notes, refused, having, taken = [], [], [], [], {}
    path = search_path(False) if active else ""  # PATH is read only when something is to be made
    for name in installed():
        entries, left, no = _bin_entries(name)
        notes += left
        refused += no
        if entries or no:
            having.append(name)
        for cmd, link_name, source, text in entries if active else ():
            link = os.path.join(bin_home(), link_name)
            sh = _windows() and link_name == cmd  # on Windows the extensionless one is Git Bash's
            key = os.path.normcase(link)
            if key in taken:
                notes.append("%s/bin/%s is not made reachable, %s holds the name" % (name, cmd, taken[key]))
                continue
            taken[key] = name
            row = {"plugin": name, "name": cmd, "source": source, "link": link, "text": text, "state": "new", "why": "", "sh": sh}
            rows.append(row)
            found = sysutil.which(cmd, path, sh)
            if found:
                row["state"] = "refused"
                row["why"] = "%s already resolves to %s, so plasma does not shadow it" % (cmd, lib.short(found))
            elif not os.path.lexists(link):
                pass
            elif _ours(link) is None:
                row["state"] = "foreign"
            elif _windows():
                try:
                    with open(link, "rb") as fh:
                        same = not os.path.islink(link) and fh.read() == text.encode("utf-8")
                except OSError:
                    same = False
                row["state"] = "ok" if same else "update"
            else:
                row["state"] = "ok" if _exact(link) and sysutil.canonical(os.readlink(link)) == sysutil.canonical(source) and os.path.exists(link) else "update"
    stale = []
    try:
        present = sorted(os.listdir(bin_home()))
    except OSError:
        present = []
    for n in present:
        link = os.path.join(bin_home(), n)
        owner = _ours(link)
        if owner is not None and os.path.normcase(link) not in taken:
            stale.append((link, owner))
    return {"active": active, "refused": refused, "rows": rows, "stale": stale, "notes": notes, "plugins": having}


def _put_shim(link, text):
    """`link` holds `text`, swapped in beside it (a temp file, then os.replace), so a link at that name is replaced and never written through."""
    tmp = "%s.tmp.%d" % (link, os.getpid())
    try:
        with os.fdopen(lib._create(tmp, None), "wb") as fh:  # a leftover (or a link) at the temp name is removed, then O_EXCL; bytes: the shim's CRLF lines as they are
            fh.write(text.encode("utf-8"))
        os.replace(tmp, link)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise
    lib.record("wrote", os.path.abspath(link))


def bin_sync(apply):
    """(the lines `plasma skills` prints, whether one step failed) for the plugins' `bin/` entries: each one made reachable from ~/.local/bin
    (a symlink, or on Windows a `.cmd` shim), what plasma wrote that nothing wants now removed, a file it did not write left alone and said, a
    name that already resolves elsewhere on PATH refused. A dry-run (no `apply`) writes nothing. With neither agy nor codex on, nothing is
    made and only plasma's own links and shims are removed. Prints nothing when no plugin has a bin/ and plasma wrote nothing there."""
    plan = bin_plan()
    said = plan["notes"] + plan["refused"] if plan["active"] else []
    if not plan["plugins"] and not plan["stale"] and not said:
        return [], False
    say, failed, made, removed = [], False, 0, 0
    would = "" if apply else "would be "
    if not plan["active"]:
        say.append("relink_skills: plugin cli: SKIP -- %sneither %s is on, so no plugin command is made reachable from ~/.local/bin (Claude Code carries a plugin's bin/ itself)"
                   % (lib.NOT_ARMED, " nor ".join(BIN_HARNESSES)))
    for line in said:
        say.append("relink_skills: plugin cli: %s" % line)
    for r in plan["rows"]:
        if r["state"] == "ok":
            continue
        if r["state"] == "refused":
            say.append("relink_skills: plugin cli %s: %s not linked: %s" % (r["plugin"], lib.short(r["link"]), r["why"]))
            continue
        if r["state"] == "foreign":
            say.append("relink_skills: plugin cli %s: %s is not plasma's, left alone (move it away and run `plasma skills --apply`)" % (r["plugin"], lib.short(r["link"])))
            continue
        try:
            if apply:
                lib.makedirs(bin_home())
                if _windows():
                    _put_shim(r["link"], r["text"])
                else:
                    lib.replace_symlink(r["source"], r["link"])
            made += 1
            say.append("relink_skills: plugin cli %s: %s %slinked" % (r["plugin"], lib.short(r["link"]), would))
        except OSError as e:
            failed = True
            say.append("! relink_skills: plugin cli %s: %s (%s)" % (r["plugin"], lib.short(r["link"]), e.strerror or e))
    for link, owner in plan["stale"]:
        try:
            if apply:
                lib.unlink(link)
            removed += 1
            say.append("relink_skills: plugin cli %s: %s %sremoved" % (owner, lib.short(link), would))
        except OSError as e:
            failed = True
            say.append("! relink_skills: plugin cli %s: %s (%s)" % (owner, lib.short(link), e.strerror or e))
    if plan["active"] and (plan["rows"] or plan["plugins"]) or removed:
        say.append("relink_skills: plugin cli: %d entr%s of %d plugin(s) | %d %slinked, %d %sremoved" % (
            len(plan["rows"]), "y" if len(plan["rows"]) == 1 else "ies", len(plan["plugins"]), made, would, removed, would))
    return say, failed


def _projects_listing(name):
    return sorted(n for n, p in lib.projects().items() if name in (p.get("plugins") or []))


def newest(name, sha=None):
    """What an update would do with plugin `name`, asked without printing or writing: (the commit it is pinned at, the newest commit of its
    repository, None), the second None when the pin is already there or is `frozen`, which never moves; (that commit, None, why) when the
    newest one could not be read; and (None, None, what it is) for a folder or an `--edit` link of the person's own, pinned or not, which an
    update leaves alone. A caller that has read the newest commit gives it as `sha`, and the remote is not asked."""
    entry, link = pins().get(name), folder(name)
    if entry is None or (os.path.lexists(link) and not _pin_link(link, name)):  # a pin is kept after `add --edit`
        return None, None, ("linked to %s (plasma plugin add --edit)" % lib.short(os.path.realpath(link)) if os.path.islink(link) else
                            "plugins/%s is a folder of its own" % name)
    if entry.get("track") == "frozen":
        return entry["version"], None, None
    if not sha:
        code, out, err = _run(["git", "ls-remote", "https://github.com/%s.git" % entry["repo"], "HEAD"], CALL_TIMEOUT, env=lib.git_env(GIT_TERMINAL_PROMPT="0"))
        sha = out.split()[0] if code == 0 and out.split() else ""
        if not SHA.match(sha):
            return entry["version"], None, "could not read the newest commit of %s (%s)" % (entry["repo"], err or "no answer")
    return entry["version"], sha if sha != entry["version"] else None, None


def move_pin(name, apply, sha=None):
    """One plugin's lines of `plasma update NAME` and `plasma plugin update NAME`; the exit code. A pin moves to its repository's newest
    commit (`newest`, which takes `sha`): the pin is written, plasma downloads it with the key as at `plugin add`, the link follows the install;
    an install that fails puts the old pin back, so nothing is half moved. A pin that is already the newest is still installed and linked (`ensure`): one that
    came with the stack, or an update that went back, leaves the link on an older install. What is the person's own is left alone."""
    from plasma import toolchain
    old, sha, why = newest(name, sha)
    if old is None:
        print("plugin %s: %s, left alone" % (name, why))
        return 0
    if why:
        print("! plugin %s: %s" % (name, why))
        return 1
    entry = pins()[name]
    if sha is None:
        before = os.path.realpath(folder(name))
        why = ensure(entry) if apply else None
        if why:
            print("! plugin %s: %s" % (name, why))
            return 1
        now = os.path.realpath(folder(name))
        stays = "stays at %s, frozen: %s" % (old[:7], entry["why"]) if entry.get("track") == "frozen" else "up to date at " + old[:7]
        print("plugin %s: %s%s" % (name, stays, "; plugins/%s -> %s" % (name, lib.short(now)) if now != before else ""))
        return _commands() if now != before else 0
    move = "plugin %s: %s -> %s (%s)" % (name, old[:7], sha[:7], entry["repo"])
    if not apply:
        print(move + ", would move; pass --apply")
        return 0
    before = lib.read_json(toolchain.MANIFEST)
    moved = copy.deepcopy(before)
    moved["tools"] = [dict(t, version=sha) if t.get("name") == entry["name"] else t for t in moved["tools"]]
    why = _write_pins(moved)
    path = None
    if not why:
        path, why = _install(dict(entry, version=sha))
    if why:
        _write_pins(before)
        print("! plugin %s: %s (the pin is back at %s)" % (name, why, old[:7]))
        return 1
    why = _link(name, path)
    if why:
        print("! plugin %s: %s" % (name, why))
        return 1
    print("%s; plugins/%s -> %s" % (move, name, lib.short(path)))
    return _commands()  # a shim holds a copy of the plugin's .cmd text, so a moved link rewrites it


def cmd(a):
    """plasma plugin add REPO[@SHA] [--name N] [--key-var VAR] | add NAME --edit PATH | list | remove NAME | update NAME [--apply]."""
    if a.verb == "list":
        return _list()
    if a.verb == "update":
        from plasma import update
        return update.plugin_cmd(a)
    ok, why = lib.may_write()
    if not ok:
        print(why)
        return 1
    return _add(a) if a.verb == "add" else _remove(a.target)


def _add(a):
    if a.edit:
        name = a.target
        if name_error(name) or not os.path.isdir(os.path.expanduser(a.edit)):
            print("! plasma plugin add %s --edit: %s" % (name, name_error(name) or "%s is not a folder" % a.edit))
            return 1
        why = _link(name, os.path.realpath(os.path.expanduser(a.edit)))
        print("! " + why if why else "plugins/%s -> %s" % (name, lib.short(os.path.realpath(os.path.expanduser(a.edit)))))
        return 1 if why else _commands()
    m = REPO.match(a.target)
    if not m:
        print("! plasma plugin add %s: not OWNER/REPO (or https://github.com/OWNER/REPO), optionally @<40-character commit>" % a.target)
        return 1
    owner, repo, sha = m.groups()
    name = a.name or repo.lower()
    if name_error(name):
        print("! plasma plugin add: %s" % name_error(name))
        return 1
    var = a.key_var or DEFAULT_KEY
    if not sha:
        code, out, err = _run(["git", "ls-remote", "https://github.com/%s/%s.git" % (owner, repo), "HEAD"], CALL_TIMEOUT, env=lib.git_env(GIT_TERMINAL_PROMPT="0"))
        sha = out.split()[0] if code == 0 and out.split() else ""
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            print("! plasma plugin add: could not read the newest commit of %s/%s (%s): say it with %s/%s@<commit>" % (owner, repo, err or "no answer", owner, repo))
            return 1
    from plasma import toolchain
    doc, e = lib.json_or_error(toolchain.MANIFEST)
    doc = doc if isinstance(doc, dict) else {}
    if e is not None and not isinstance(e, FileNotFoundError):
        print("! %s cannot be read (%s)" % (lib.short(toolchain.MANIFEST), e))
        return 1
    entry = pin_entry(name, "%s/%s" % (owner, repo), sha, var)
    earlier = [t for t in doc.get("tools", []) if t.get("name") == entry["name"]]
    path, why = _install(entry)  # first: it reads neither toolchain.json nor mise's file, so a failed install leaves both as they were
    if not why:
        doc["tools"] = [t for t in doc.get("tools", []) if t.get("name") != entry["name"]] + [entry]
        doc.setdefault("pip", [])
        why = _write_pins(doc)
        if why:
            print("! " + why)
            return 1
        if earlier and earlier[0].get("track") == "frozen":
            print("plugin %s: its pin is no longer frozen, and updates move it again; it was held at %s: %s" % (
                name, earlier[0].get("version", "")[:7], earlier[0].get("why")))
    else:
        if why.startswith("GitHub answered 404") and not _secret(var).strip():
            why = ("%s/%s is a private repository, or the commit does not exist: no %s in credentials/secrets.json, so GitHub was asked without a key; "
                   "set %s there, or link a clone of your own with `plasma plugin add %s --edit PATH`" % (owner, repo, var, var, name))
        print("! plasma plugin add %s: %s (%s)" % (name, why, "the earlier pin at %s stays" % earlier[0].get("version", "")[:7] if earlier else "no pin was written"))
        return 1
    why = _link(name, path)
    if why:
        print("! " + why)
        return 1
    print("plugins/%s -> %s (%s at %s)" % (name, lib.short(path), entry["repo"], sha[:7]))
    return _commands()


def _commands():
    """The step of `plasma skills` that makes the plugins' `bin/` commands reachable from ~/.local/bin, run at the end of a `plugin add` or
    `remove`, so a new plugin's command is there (and a removed one's gone) without a second command; its lines printed, exit 1 when it failed."""
    lines, failed = bin_sync(True)
    for line in lines:
        print(line)
    return 1 if failed else 0


def _names():
    """The names of the plugins this machine has a pin or a folder of, sorted."""
    try:
        names = os.listdir(os.path.join(lib.MACHINE, "plugins"))
    except FileNotFoundError:
        names = []
    return sorted(set(pins()) | {n for n in names if NAME.match(n)})


def _remove(name):
    if name not in _names():
        print("! plasma plugin remove %s: no plugin of that name (%s)" % (name, "there are: " + ", ".join(_names()) if _names() else "there is none"))
        return 1
    listing = _projects_listing(name)
    if listing:
        print("! plasma plugin remove %s: listed by %s; take it out of their `plugins` first" % (name, ", ".join(listing)))
        return 1
    from plasma import adapters, skills
    link, entry, mirror = folder(name), pins().get(name), adapters.skill_dirs()["claude"]
    own = os.path.join(link, "skills")
    linked = [s for s in skills.skill_dirs(own) if os.path.islink(os.path.join(mirror, s)) and sysutil.same(os.path.join(mirror, s), os.path.join(own, s))]
    if os.path.lexists(link):
        if not os.path.islink(link):
            print("! plugins/%s is a folder of its own, not a link: delete it yourself" % name)
            return 1
        lib.unlink(link)  # the link only: what it pointed at stays
    if entry:
        from plasma import toolchain
        doc = lib.read_json(toolchain.MANIFEST)
        doc["tools"] = [t for t in doc["tools"] if t.get("name") != entry["name"]]
        why = _write_pins(doc)
        if why:
            print("! " + why)
            return 1
        if not any(doc.values()):  # it pins nothing and holds no note of the person's
            lib.unlink(toolchain.MANIFEST)
    print("removed plugin %s%s" % (name, " and its pin" if entry else ""))
    code = _commands()
    if linked:
        print("run `plasma skills --apply` too: %d skill link(s) in %s now point nowhere" % (len(linked), lib.short(mirror)))
    return code


def _list():
    pinned, rows = pins(), {}
    for n in _names():
        link = folder(n)
        if n in pinned and _pin_link(link, n):
            rows[n] = "pin %s at %s" % (pinned[n]["repo"], pinned[n]["version"][:7])
        elif os.path.islink(link):
            rows[n] = "link -> %s%s" % (lib.short(os.path.realpath(link)), " (its pin is not in use)" if n in pinned else "")
        elif os.path.isdir(link):
            rows[n] = "folder"
        else:
            rows[n] = "pin %s at %s (not installed)" % (pinned[n]["repo"], pinned[n]["version"][:7])
    for n, how in rows.items():
        print("%-20s %s" % (n, how))
    if not rows:
        print("no plugin: `plasma plugin add OWNER/REPO` pins one, `plasma plugin add NAME --edit PATH` links a folder of your own")
    return 0
