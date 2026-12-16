"""forge plugins: a folder `<root>/plugins/<name>/` holding a `forge-plugin.json`, switched on per project by listing its name in
the project's `plugins` field, or in its shared file's (honoured only for a plugin that is installed here: a pulled shared file
installs nothing, and a plugin it lists that this machine lacks is a doctor FAIL naming `forge plugin add`).

The file says what switching the plugin on means: `skills` (kept on in a trimmed project that lists it), `scripts` (the files of the
plugin it may run, each a relative path to a file inside the plugin's real folder) and `instructions` (one paragraph for the system
document). forge writes the permission rules itself, one `python3` and one `python` rule per script, and adds the plugin's folder to
additionalDirectories; the file cannot grant anything else, so a `permissions` key is refused. It is written by whoever merges into
the plugin's repository and lands in the settings of every project that lists it, so a file that names a script it does not ship is
refused whole, never trimmed.

The other keys: `harness` (the systems it is loaded in: `claude` makes the folder a directory marketplace, registered once on the
machine and turned on as `<name>@<name>` where the project trims plugins), `permissions_file` (a file of the plugin in the schema of
framework.permission_errors, linted by it), `ignore` and `settings` (true: forge writes `.claude/<name>.json` from a fixed context,
and the managed ignore block that keeps it out of git status), `setup` (commands `forge project add` runs with `<PROJECT>` the project's
name) and `guide` (the plugin's agent guide, a path in the plugin). `<PLUGIN>` in a string is this plugin's folder, `<PLUGIN:other>`
another plugin's.

A plugin's folder is a link to what `forge plugin add` made: with REPO a pin of REPO's archive (an `http:<name>` tool of
config/toolchain.json that mise installs, its `headers` naming the key as `{{ env.VAR | default(value='') }}`, so a mise command
renders it with VAR unset too), with `--edit PATH` a link to PATH. The key reaches the one mise call that installs, in a copy of the
environment, and nothing else: no file, no output, no `os.environ` of forge's."""
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request

from forge import lib, sysutil

FILE = "forge-plugin.json"
TOKEN = "<PLUGIN>"
CROSS = re.compile(r"<PLUGIN:([a-z0-9][a-z0-9._-]*)>")
KEYS = ("skills", "scripts", "instructions", "harness", "permissions_file", "ignore", "settings", "setup", "guide")
HARNESSES = ("claude", "codex", "agy")
REPO = re.compile(r"^(?:https://github\.com/)?([A-Za-z0-9][A-Za-z0-9._-]*)/([A-Za-z0-9._-]+?)(?:\.git)?(?:@([0-9a-f]{40}))?$")
DEFAULT_KEY = "GITHUB_TOKEN"
KEY_CLASSES = "the `gh` login token (`gh auth token`) or a classic personal access token with the `repo` scope (never a fine-grained one)"
CALL_TIMEOUT, INSTALL_TIMEOUT = 60, 900
NAME = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
SKILL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# What a script path may hold: no glob, no character of a rule's own syntax, no backslash.
SCRIPT = re.compile(r"^[A-Za-z0-9._/-]+$")


def name_error(name):
    """None when `name` is one lowercase name (the folder of `plugins/`), else why not. A `name@marketplace` is a Claude Code plugin."""
    if not isinstance(name, str) or not NAME.match(name):
        return "plugins entry %r is not one lowercase name (letters, digits, . _ -)" % (name,)
    return None


def list_error(names):
    """Why the `plugins` list of a project is refused, or None; an entry with `@` is named a Claude Code plugin."""
    for n in names:
        if isinstance(n, str) and "@" in n:
            return "plugins entry %r is a Claude Code plugin (name@marketplace): list it in plugins_keep; `plugins` holds the names of forge's own" % n
        why = name_error(n)
        if why:
            return why
    return None


def folder(name):
    return os.path.join(lib.ROOT, "plugins", name)


def installed():
    """The names of the folders of `plugins/` that hold a forge-plugin.json, sorted."""
    try:
        names = os.listdir(os.path.join(lib.ROOT, "plugins"))
    except FileNotFoundError:
        return []
    return sorted(n for n in names if NAME.match(n) and os.path.isfile(os.path.join(folder(n), FILE)))


def _script_error(name, rel):
    """None when `rel` is a relative path to a file inside the plugin's real folder, else why not."""
    if not isinstance(rel, str) or not SCRIPT.match(rel) or rel.startswith("/") or ".." in rel.split("/"):
        return "the script %r is not a relative path to a file of the plugin (no *, no .., no absolute path)" % (rel,)
    home = os.path.realpath(folder(name))
    real = os.path.realpath(os.path.join(home, rel))
    if not sysutil.is_inside(real, home) or not os.path.isfile(real):
        return "the script %r is not a file inside the plugin's folder" % rel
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
    if any(not isinstance(doc.get(k, False), bool) for k in ("ignore", "settings")):
        return None, "plugins/%s/%s: ignore and settings are true or false" % (name, FILE)
    why = next(filter(None, (_script_error(name, r) for r in scripts)), None)
    if why:
        return None, "plugins/%s/%s: %s" % (name, FILE, why)
    rules, why = _permission_rules(name, doc.get("permissions_file"))
    if why:
        return None, "plugins/%s/%s: %s" % (name, FILE, why)
    return {"skills": list(skills),
            "allow": ["Bash(%s %s/%s:*)" % (py, TOKEN, r) for r in scripts for py in ("python3", "python")] + rules,
            "additionalDirectories": [TOKEN] if scripts else [],
            "instructions": doc.get("instructions", ""), "harness": list(harness), "ignore": doc.get("ignore", False),
            "settings": doc.get("settings", False), "setup": [cross(c, lib.ROOT_TOKEN) for c in setup], "guide": guide}, None


def cross(text, root):
    """`text` with each `<PLUGIN:other>` written as the folder of that plugin under `root` (a path, or lib.ROOT_TOKEN)."""
    return CROSS.sub(lambda m: "%s/plugins/%s" % (root, m.group(1)), text)


def _permission_rules(name, rel):
    """([the rules of the plugin's permissions file], None) or (None, why not). The file is read inside the plugin's folder and linted by
    framework.permission_errors (a rule that is too broad is refused, as the framework's own list was); the roles each row names are the
    plugin's own, so none is checked against a table of fwx's."""
    if rel is None:
        return [], None
    why = _script_error(name, rel)
    if why:
        return None, why.replace("script", "permissions file")
    from forge import framework  # here: framework imports the generators' helpers, and relink_skills.py loads this module alone
    doc, err = lib.json_or_error(os.path.join(os.path.realpath(folder(name)), rel))
    if err is not None:
        return None, "the permissions file %s cannot be read (%s)" % (rel, err)
    roles = {r for row in (doc.get("allow") or [] if isinstance(doc, dict) else []) if isinstance(row, dict)
             for r in (row.get("roles") if isinstance(row.get("roles"), list) else [])}
    errs = framework.permission_errors(doc, roles, [])
    if errs:
        return None, "the permissions file %s: %s" % (rel, "; ".join(errs))
    return [cross(r["rule"], lib.ROOT_TOKEN) for r in doc["allow"]], None


def _union(*lists):
    return list(dict.fromkeys(x for items in lists for x in items))


def merge(prof, names):  # noqa: C901
    """A copy of `prof` with what each plugin of `names` brings: its skills in `skills_keep` of a project that trims skills (one with
    `skills_keep`, or `plugins_keep` that is not empty; adding the list to an untrimmed project would trim it), and its rules and
    directories in `permissions`, `<PLUGIN>` written `<ROOT>/plugins/<name>`. A checkout under HOME also gets each rule in the home
    form (`~/.../plugins/<name>`): the system document's paragraph shows the script that way, and Claude Code matches a Bash rule by
    the prefix of the typed command. A plugin with no folder or that `load` refuses adds nothing. `<ROOT>` is left for lib.resolved."""
    from forge.system_doc import home_form  # here: a script that never merges (relink_skills.py) does not need system_doc
    out = dict(prof)
    trims = "skills_keep" in out or bool(out.get("plugins_keep"))
    for name in names:
        spec, _ = load(name)
        if spec is None:
            continue
        here = "%s/plugins/%s" % (lib.ROOT_TOKEN, name)
        home = "%s/plugins/%s" % (home_form(lib.ROOT.replace("\\", "/")), name)  # as sync_system_doc.py names it
        roots = [here, home] if home.startswith("~") else [here]  # outside HOME the two are the same path
        if trims and "*" not in out.get("skills_keep", []):
            out["skills_keep"] = _union(out.get("skills_keep", []), spec["skills"])
        if "claude" in spec["harness"] and isinstance(out.get("plugins_keep"), list):
            from forge import marketplace  # here: marketplace imports lib only, but relink_skills.py loads this module in a toy root
            mark, _ = marketplace.plugin_name(folder(name))
            if mark:
                out["plugins_keep"] = _union(out["plugins_keep"], ["%s@%s" % (mark, mark)])
        if spec["allow"] or spec["additionalDirectories"]:
            perms = dict(out.get("permissions") or {})
            if spec["allow"]:
                perms["allow"] = _union(perms.get("allow", []), [r.replace(TOKEN, p) for r in spec["allow"] for p in roots])
            if spec["additionalDirectories"]:
                perms["additionalDirectories"] = _union(perms.get("additionalDirectories", []),
                                                        [d.replace(TOKEN, here) for d in spec["additionalDirectories"]])
            out["permissions"] = perms
    return out


def local_refusal():
    """The `!` line for a non-empty `local_plugins` of config/forge.json, which nothing reads any more; [] when it is empty or missing."""
    if not lib.settings().get("local_plugins"):
        return []
    return ["   ! local_plugins in config/forge.json is not read any more: link a plugin folder of your own with `forge plugin add NAME --edit PATH` "
            "(its forge-plugin.json says `\"harness\": [\"claude\"]` for Claude Code to load it), then empty local_plugins"]


def setup_commands(name, project):
    """The `setup` commands of plugin `name` with `<PROJECT>` written as `project` (what `forge project add` runs); [] for a plugin that
    cannot be read."""
    spec, _ = load(name)
    return [c.replace("<PROJECT>", project).replace(TOKEN, "%s/plugins/%s" % (lib.ROOT_TOKEN, name)) for c in spec["setup"]] if spec else []


def context(prof, name):
    """What a plugin's settings file is written from, the same for every plugin: the project's fields, the git facts of its checkout
    and the plugin's own table `plugin_settings.<name>` of config/forge.json (a key it lacks is left out, so the plugin's defaults apply)."""
    from forge import framework  # here: see _permission_rules
    ppath = prof["project_path"]
    fields = ("checks", "checks_quick", "protected_paths", "worktree_setup", "linear_project", "check_timeout_s", "team", "docs_branch",
              "default_branch_protected", "production")
    table = lib.settings().get("plugin_settings")
    table = table.get(name) if isinstance(table, dict) else None
    return {"schema": 1, "plugin": name,
            "project": dict({"name": prof.get("project") or os.path.basename(ppath), "main_checkout": os.path.realpath(ppath)},
                            **{k: prof[k] for k in fields if k in prof}),
            "git": {"default_branch": framework._default_branch(ppath), "remote_name": framework._remote_name(ppath)},
            "plugin_settings": table if isinstance(table, dict) else {}}


def write(ctx, name, prof):
    """The lines of the per-project step of every plugin the project lists: the settings file of one that asks for it
    (`<project>/.claude/<plugin>.json`, written whole at each sync, never through a link) and its ignore block, and the marketplace
    registration of one loaded by Claude Code. [] for a project that lists none, so a dry-run without plugins prints what it printed."""
    out = []
    for n in prof.get("plugins") or []:
        spec, _ = load(n)
        if spec is None:
            continue
        if "claude" in spec["harness"]:
            from forge import marketplace
            mark, why = marketplace.plugin_name(folder(n))
            out += marketplace.register(ctx.apply, "plugin " + n, mark, folder(n)) if mark else ["   ! plugin %s -> %s" % (n, why)]
        if not (spec["settings"] or spec["ignore"]):
            continue
        from forge import fwxignore
        file = os.path.join(prof["project_path"], ".claude", n + ".json")
        if spec["ignore"]:
            try:
                ignored, block = fwxignore.ensure(ctx.apply, prof["project_path"], n, lib.repo_owns_tracked_files(prof), prof.get("project") or n)
            except lib.Unreadable as e:
                out.append("   ! plugin %s -> %s unreadable (%s): ignore block not written" % (n, lib.short(e.path), e.reason))
                continue
            out += block
            if not ignored:
                out.append("   ! plugin %s -> %s NOT written: it is not known to be ignored" % (n, lib.short(file)))
                continue
        if spec["settings"]:
            if os.path.islink(file):
                out.append("   ! plugin %s -> %s NOT written: it is a link, which forge never writes through" % (n, lib.short(file)))
                continue
            text = lib.dumps(context(prof, n)) + "\n"
            if lib.holds(file, text):
                continue
            if ctx.apply:
                os.makedirs(os.path.dirname(file), exist_ok=True)
                lib.write_text(file, text)
            out.append("   plugin %s -> %s (%s)" % (n, lib.short(file), ("updated" if os.path.exists(file) else "created") if ctx.apply else "would write"))
    return out


# ---- a plugin's pin and its link: `forge plugin add|list|remove`


def pin_entry(name, repo, sha, var=DEFAULT_KEY):
    """The toolchain.json entry that pins plugin `name` at `sha` of `repo` ("owner/repo"): mise's `http:` backend fetching the archive of
    that commit. The header names the key `var` with a default, so a mise command renders it with the variable unset (a bare
    `{{ env.VAR }}` made every mise command fail there) and an unset key reaches GitHub empty and gets its 404."""
    return {"name": "http:" + name, "version": sha, "why": "forge plugin %s, pinned by `forge plugin add`" % name, "plugin": name, "repo": repo,
            "key_var": var, "options": {"url": "https://github.com/%s/archive/{{ version }}.tar.gz" % repo, "format": "tar.gz",
                                        "headers": {"Authorization": "Bearer {{ env.%s | default(value='') }}" % var}}}


def pins():
    """{plugin name: its toolchain.json entry}: the entries that `pin_entry` wrote."""
    from forge import toolchain
    doc = lib.read_json(toolchain.MANIFEST, quiet=True)
    return {e["plugin"]: e for e in (doc.get("tools") if isinstance(doc, dict) else None) or [] if isinstance(e, dict) and isinstance(e.get("plugin"), str)}


def _run(argv, timeout, env=None):
    """(exit code, stdout, last two lines of stderr) of argv; a command that cannot run is (None, "", why)."""
    exe = shutil.which(argv[0])  # a .cmd or a .bat is found only this way on Windows
    try:
        r = subprocess.run([exe or argv[0]] + argv[1:], capture_output=True, text=True, timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "", "%s: %s" % (type(e).__name__, e)
    return r.returncode, r.stdout, " | ".join(r.stderr.strip().splitlines()[-2:])


def _secret(var):
    """The value of secret `var`, "" when the store lacks it. Read from credentials/secrets.json directly, never printed."""
    from forge import mcp
    value = mcp.load_secrets(quiet=True).get(var)
    return value if isinstance(value, str) else ""


def _install(entry):
    """(the install's folder, None) or (None, why): `mise install` of the pin with the key's variable set in a copy of the environment
    for this one call (an empty value when the store lacks it), then `mise where` in forge's own environment."""
    from forge import toolchain
    tool = "%s@%s" % (entry["name"], entry["version"])
    env = dict(os.environ, **{entry["key_var"]: _secret(entry["key_var"])})
    code, _, err = _run(["mise", "install", tool], INSTALL_TIMEOUT, env)
    if code != 0:
        return None, _failure(entry, err)
    code, out, err = _run(["mise", "where", tool], CALL_TIMEOUT)
    path = out.strip().splitlines()[-1] if code == 0 and out.strip() else ""
    if not path or not os.path.isdir(path):
        return None, "`mise where %s` found no install (%s)" % (tool, err or "no output")
    return path, None


def _failure(entry, err):
    if "404" in err:
        return not_found(entry)
    return "`mise install %s@%s` failed: %s" % (entry["name"], entry["version"], err)


def not_found(entry):
    """What a 404 for a pin means: GitHub answers 404 to a read it will not allow, so the key is missing or is not of a class that reaches it."""
    return ("GitHub answered 404 for %s at %s: the key %s in credentials/secrets.json is missing, or cannot read the repository; "
            "the keys that reach it are %s" % (entry["repo"], entry["version"][:7], entry["key_var"], KEY_CLASSES))


def archive_status(url, token):
    """The HTTP status GitHub answers a read of `url` with the key as a bearer token (none when `token` is empty), or None when it cannot be asked."""
    req = urllib.request.Request(url, method="HEAD", headers={"Authorization": "Bearer " + token} if token else {})
    try:
        with urllib.request.urlopen(req, timeout=CALL_TIMEOUT) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (OSError, ValueError):
        return None


def pin_problem(name, entry):
    """Why the pinned plugin `name` has no folder now: the 404 of a private repository, or the fix for one that is only not installed."""
    status = archive_status(entry["options"]["url"].replace("{{ version }}", entry["version"]), _secret(entry["key_var"]))
    if status == 404:
        return not_found(entry)
    return "pinned at %s of %s but not installed: run `forge toolchain --fix`, then `forge plugin add %s`" % (entry["version"][:7], entry["repo"], entry["repo"])


def _write_pins(doc):
    """Write config/toolchain.json and mise's forge.toml from it; the lines to print are returned, an error as its own `!` line."""
    from forge import toolchain
    lib.makedirs(os.path.dirname(toolchain.MANIFEST))
    lib.write_text(toolchain.MANIFEST, lib.dumps(doc) + "\n")
    tools = [e for e in doc.get("tools", []) if toolchain.wanted(e)[0]]
    text = toolchain.render_mise(tools)
    state = toolchain.file_state(toolchain.mise_file(), text)
    if state in ("foreign", "unreadable"):
        return "%s is %s: forge left it alone" % (toolchain.mise_file(), "not forge's" if state == "foreign" else "unreadable")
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


def _projects_listing(name):
    return sorted(n for n, p in lib.projects().items() if name in (p.get("plugins") or []))


def cmd(a):
    """forge plugin add REPO[@SHA] [--name N] [--key-var VAR] | add NAME --edit PATH | list | remove NAME."""
    if a.verb == "list":
        return _list()
    ok, why = lib.may_write()
    if not ok:
        print(why)
        return 1
    return _add(a) if a.verb == "add" else _remove(a.target)


def _add(a):
    if a.edit:
        name = a.target
        if name_error(name) or not os.path.isdir(os.path.expanduser(a.edit)):
            print("! forge plugin add %s --edit: %s" % (name, name_error(name) or "%s is not a folder" % a.edit))
            return 1
        why = _link(name, os.path.realpath(os.path.expanduser(a.edit)))
        print("! " + why if why else "plugins/%s -> %s" % (name, lib.short(os.path.realpath(os.path.expanduser(a.edit)))))
        return 1 if why else 0
    m = REPO.match(a.target)
    if not m:
        print("! forge plugin add %s: not OWNER/REPO (or https://github.com/OWNER/REPO), optionally @<40-character commit>" % a.target)
        return 1
    owner, repo, sha = m.groups()
    name = a.name or repo.lower()
    if name_error(name):
        print("! forge plugin add: %s" % name_error(name))
        return 1
    var = a.key_var or DEFAULT_KEY
    if not sha:
        code, out, err = _run(["git", "ls-remote", "https://github.com/%s/%s.git" % (owner, repo), "HEAD"], CALL_TIMEOUT)
        sha = out.split()[0] if code == 0 and out.split() else ""
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            print("! forge plugin add: could not read the newest commit of %s/%s (%s): say it with %s/%s@<commit>" % (owner, repo, err or "no answer", owner, repo))
            return 1
    from forge import toolchain
    doc, e = lib.json_or_error(toolchain.MANIFEST)
    doc = doc if isinstance(doc, dict) else {}
    if e is not None and not isinstance(e, FileNotFoundError):
        print("! %s cannot be read (%s)" % (lib.short(toolchain.MANIFEST), e))
        return 1
    entry = pin_entry(name, "%s/%s" % (owner, repo), sha, var)
    doc["tools"] = [t for t in doc.get("tools", []) if t.get("name") != entry["name"]] + [entry]
    doc.setdefault("pip", [])
    why = _write_pins(doc)
    if why:
        print("! " + why)
        return 1
    path, why = _install(entry)
    if why:
        print("! forge plugin add %s: %s (the pin stays in %s; `forge plugin add` again retries)" % (name, why, lib.short(toolchain.MANIFEST)))
        return 1
    why = _link(name, path)
    if why:
        print("! " + why)
        return 1
    print("plugins/%s -> %s (%s at %s)" % (name, lib.short(path), entry["repo"], sha[:7]))
    return 0


def _remove(name):
    listing = _projects_listing(name)
    if listing:
        print("! forge plugin remove %s: listed by %s; take it out of their `plugins` first" % (name, ", ".join(listing)))
        return 1
    link, entry = folder(name), pins().get(name)
    if os.path.lexists(link):
        if not os.path.islink(link):
            print("! plugins/%s is a folder of its own, not a link: delete it yourself" % name)
            return 1
        lib.unlink(link)  # the link only: what it pointed at stays
    if entry:
        from forge import toolchain
        doc = lib.read_json(toolchain.MANIFEST)
        doc["tools"] = [t for t in doc["tools"] if t.get("name") != entry["name"]]
        why = _write_pins(doc)
        if why:
            print("! " + why)
            return 1
    print("removed plugin %s%s" % (name, " and its pin" if entry else ""))
    return 0


def _list():
    pinned, rows = pins(), {}
    try:
        names = os.listdir(os.path.join(lib.ROOT, "plugins"))
    except FileNotFoundError:
        names = []
    for n in sorted(set(pinned) | {x for x in names if NAME.match(x)}):
        link = folder(n)
        if os.path.islink(link) and n in pinned:
            rows[n] = "pin %s at %s" % (pinned[n]["repo"], pinned[n]["version"][:7])
        elif os.path.islink(link):
            rows[n] = "link -> %s" % lib.short(os.path.realpath(link))
        elif os.path.isdir(link):
            rows[n] = "folder"
        else:
            rows[n] = "pin %s at %s (not installed)" % (pinned[n]["repo"], pinned[n]["version"][:7])
    for n, how in rows.items():
        print("%-20s %s" % (n, how))
    if not rows:
        print("no plugin: `forge plugin add OWNER/REPO` pins one, `forge plugin add NAME --edit PATH` links a folder of your own")
    return 0
