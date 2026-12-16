"""The framework step of the generator: for a project with `framework: true`, forge turns the framework's plugin
on in that project; with `false` or the field absent it writes nothing and takes out what it wrote itself.

What a `true` project gets, all of it per project and none of it at user scope:
  * <project>/.claude/<plugin>.json, the one file the plugin reads (schema 1: project, factory, models,
    limits, rounds, linear.labels, integrations, paths). It is generated and rewritten on every sync.
  * one managed block at the end of the project's ignore file (forge/fwxignore.py): it ignores that file and
    .claude/worktrees/, and un-ignores `.fwx/**/*.md` after the project's own `*.md`, so the framework's documents are
    tracked (it goes to .git/info/exclude for a project with `writes_tracked_files: false`, whose own ignore file forge
    never writes). A project that turns the framework off has exactly the block taken out, and `framework_ignore_block:
    false` (the project keeps its documents out of its git on purpose) writes and checks no block and takes one out too.
  * in settings.local.json, `enabledPlugins["<plugin>@<plugin>"] = true` and `extraKnownMarketplaces.<plugin>`
    (written by skills.write_settings_local, which this module feeds through a Plan), both owned claims; and
    `env.LINEAR_API_KEY` when credentials/secrets.json has the secret, else one line that is not a `!`.
  * in settings.local.json, `permissions.allow` gets the `allow` rules of config/framework-permissions.json (3.6, schema 1:
    narrow rules measured as denied by the auto-mode classifier, each with the roles that use it), and
    `permissions.additionalDirectories` the main checkout, so a session in a linked worktree may reach it. Both go in
    as the project's own permissions do (with_permissions), so forge/skills.py claims them item by item, writes them and
    takes them out when the project turns the framework off; a rule put by hand stays. The list is linted first
    (permission_errors): a rule that is too broad, one that overlaps an `owner_only` prefix or a `production.commands`
    of the project, a role that is not a key of `framework.models`, or a file that is not schema 1 is one `!` line and
    nothing is written for that project. Without the file the step prints `NOT RUN, NOT ARMED` and writes only the
    main checkout.
  * on --apply, one `claude plugin marketplace add <path> --scope local` per machine, run in a temporary folder
    (forge/marketplace.py says why), while ~/.claude/plugins/known_marketplaces.json does not hold the marketplace at
    that path. Declaring the marketplace in settings.local.json alone does not load the plugin (measured on 2.1.308:
    the registry entry is what makes the next session install it). A dry-run only prints the line. Turning the
    framework off leaves that entry: it belongs to the machine, every project shares it, and without enabledPlugins it loads
    nothing; `claude plugin marketplace remove <plugin>` undoes it.

The plugin's name is not in this code. It is the `name` of <plugin_source.path>/.claude-plugin/marketplace.json
(config/forge.json `framework.plugin_source`, a `directory` source until the repository is published), and that
marketplace must list a plugin of the same name. The file is `.claude/<name>.json` and the plugin `<name>@<name>`.

A `true` project that cannot be served gets one `!` line and nothing written for the framework: no `plugins_keep`
(enabledPlugins is written whole, and only with plugins_keep), no plugin_source, a source that is not a directory,
a folder without a marketplace.json, a marketplace without a plugin of its name, a name that is not a plain
identifier (it becomes a file name). Such a project is read as off by settings.local.json (the two keys go,
because the plugin cannot load from a source that is wrong anyway), and its generated file is left where it is.

Removal is by claim (forge/owned.py): the generated file is a `file` claim of part "framework", and is deleted
only while it still is what forge wrote; one edited since stays and is named on a `!` line, once. The ignore block
goes the same way (fwxignore.drop); a single `.claude/<plugin>.json` line an earlier forge wrote is folded into it."""
import copy
import collections
import json
import os
import re
import subprocess
import sys

from forge import fwxignore, lib, marketplace, owned

PART = "framework"
LINEAR_KEY = "LINEAR_API_KEY"
# The integrations the plugin's file reports (§ the file's `integrations`); a name forge has no switch for yet is false.
INTEGRATIONS = ("consent", "notifications")
PERMISSIONS_FILE = "framework-permissions.json"
PERMISSIONS_SCHEMA = 1
# The keys of framework-permissions.json. One not here (and not `_`-prefixed, a comment) is refused: ignored, the rows it
# listed would not guard anything.
PERMISSION_KEYS = ("schema", "allow", "not_allowed", "owner_only")
# A command that runs whatever follows it: `Bash(<one of these>:*)` allows any program or package script.
RUNNERS = frozenset("""python python3 node nodejs deno bun ruby perl php lua bash sh zsh fish dash env sudo xargs eval exec
                       npm npx pnpm pnpx yarn pip pip3 pipx uv uvx poetry cargo gem bundle composer mise""".split())
RULE = re.compile(r"^([A-Za-z0-9_.*-]+)(?:\((.*)\))?$", re.S)

# `on` False and `error` None is a project that does not use the framework; `error` set is one that cannot be served.
Plan = collections.namedtuple("Plan", "on error name plugin source path file doc")
OFF = Plan(False, None, None, None, None, None, None, None)


def _error(why):
    return OFF._replace(error=why)


def _source():
    """(plugin_source with `~` and `<ROOT>` expanded (lib.expand), or None, why not). Only a `directory` source with an absolute path."""
    section = lib.settings().get("framework")
    src = section.get("plugin_source") if isinstance(section, dict) else None
    if not isinstance(src, dict):
        return None, "framework.plugin_source is missing in config/forge.json"
    if src.get("source") != "directory":
        return None, "framework.plugin_source is a `%s` source; only `directory` is supported until the repository is published" % src.get("source")
    path = src.get("path")
    if not isinstance(path, str) or not path:
        return None, "framework.plugin_source.path is not a path"
    path = os.path.expanduser(lib.expand(path))
    if not os.path.isabs(path):
        return None, "framework.plugin_source.path %s is not absolute (or ~/... or <ROOT>/...)" % path
    return dict(src, path=os.path.normpath(path)), None


def _name(path):
    """(the plugin's name, why not): the marketplace's `name`, which the marketplace must list as a plugin too."""
    return marketplace.plugin_name(path)


def _remote_name(ppath):
    """The last segment of origin's URL without `.git`; the folder's name without a remote."""
    url = lib._git_out(ppath, "remote", "get-url", "origin")
    seg = re.split(r"[/:]", url.rstrip("/"))[-1] if url else ""
    seg = seg[:-4] if seg.endswith(".git") else seg
    return seg or os.path.basename(os.path.realpath(ppath))


def _default_branch(ppath):
    """origin/HEAD's branch; else the checkout's own; None where git cannot say (no repository, detached HEAD)."""
    ref = lib._git_out(ppath, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if ref:
        return ref.split("/", 1)[1] if "/" in ref else ref
    return lib._git_out(ppath, "symbolic-ref", "--short", "HEAD") or None


def _document(prof, name, ppath):
    """The text of .claude/<plugin>.json as a dict: the project's fields (a field it lacks is the default), the
    `framework` section of config/forge.json (a key it lacks is left out, so the plugin's own defaults apply), and
    the integrations' switches. `project.linear_project` is the project's `linear_project`, else the remote's name.
    The file has no slot for a label a project's issues carry, so a project can move the Linear project only."""
    section = lib.settings().get("framework")
    section = section if isinstance(section, dict) else {}

    def table(key):
        v = section.get(key)
        return copy.deepcopy(v) if isinstance(v, dict) else {}

    factory = {"ui_bugs": prof.get("factory_ui_bugs") is True}  # the one key fwx reads of the table
    linear = table("linear")
    linear["labels"] = linear["labels"] if isinstance(linear.get("labels"), dict) else {}
    doc = {
        "schema": 1,
        "framework": True,
        "project": {
            "name": prof.get("project") or name,
            "main_checkout": os.path.realpath(ppath),
            "linear_project": prof.get("linear_project") or _remote_name(ppath),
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
    if prof.get("worktree_setup"):  # written only when set: a project without it leaves the file as it was (fwx reads the empty list)
        doc["project"]["worktree_setup"] = list(prof["worktree_setup"])
    if "app_run" in prof:  # likewise: only a project with a screen to walk names one
        doc["project"]["app_run"] = copy.deepcopy(prof["app_run"])
    if "check_timeout_s" in prof:  # likewise: without it the file is as it was and fwx applies its default (1200 s)
        doc["project"]["check_timeout_s"] = prof["check_timeout_s"]
    if "wave_ci" in prof:  # likewise: without it the file is as it was and fwx reads false (no CI between waves)
        doc["project"]["wave_ci"] = prof["wave_ci"]
    if prof.get("team") is True:  # likewise: only a team project names it
        doc["project"]["team"] = True
    if prof.get("docs_branch") is True:  # likewise: only a team project that keeps its documents on a branch of their own
        doc["project"]["docs_branch"] = True
    if prof.get("repos"):  # likewise: a workspace without nested repos leaves the file as it was
        doc["project"]["repos"] = {n: dict(r, default_branch=_default_branch(os.path.join(ppath, r["path"])))
                                   for n, r in prof["repos"].items()}
    for key in ("rounds", "critique_rounds_unattended"):
        if key in section:
            doc[key] = section[key]
    doc["linear"] = linear
    doc["integrations"] = {n: (lib.on(n) if n in lib.INTEGRATIONS else False) for n in INTEGRATIONS}
    doc["paths"] = {k: lib.expand(v) for k, v in table("paths").items()}  # `~` and `<ROOT>` as this machine's paths
    return doc


def plan(prof, name):
    """What the framework step does for this project, decided without writing anything. `name` is the project's
    file name, the project's name when the project has none."""
    if prof.get("framework") is not True:
        return OFF
    if prof.get("plugins_keep") is None:  # [] is a list: a project with no other plugin on
        return _error("framework is true but the project has no plugins_keep: the plugin is turned on through "
                      "enabledPlugins, which forge writes whole and only with plugins_keep")
    src, why = _source()
    if why:
        return _error(why)
    plugin, why = _name(src["path"])
    if why:
        return _error(why)
    ppath = prof["project_path"]
    return Plan(True, None, plugin, "%s@%s" % (plugin, plugin), src, src["path"],
                os.path.join(ppath, ".claude", plugin + ".json"), _document(prof, name, ppath))


def linear_secret(prof):
    """The name of the secret that fills the project's env.LINEAR_API_KEY: its `linear_key`, else LINEAR_API_KEY."""
    return prof.get("linear_key") or LINEAR_KEY


def with_env(prof, p, secrets):
    """`prof` with LINEAR_API_KEY=${<its secret>} added to its env when the framework is on and the secret exists
    (linear_secret; write_settings_local resolves it, as it does every `${NAME}`); `prof` itself otherwise."""
    secret = linear_secret(prof)
    if not p.on or not secrets.get(secret):
        return prof
    return dict(prof, env=dict(prof.get("env") or {}, **{LINEAR_KEY: "${%s}" % secret}))


# What the permissions step does for one project, decided without writing: the rules to add as (rule, roles), the
# directories to add, the lines to print once settings.local.json is written, and the `!` lines of a list that failed
# the lint (then nothing is written for the project).
Perms = collections.namedtuple("Perms", "rules dirs lines errors")
NO_PERMS = Perms((), (), (), ())


def _norm(rule):
    """The literal head of a rule, to compare prefixes: `Bash(git push origin fwx/*)` -> `Bash(git push origin fwx/`,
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
    """The errors of a framework-permissions list, as text, [] when it is clean (3.6 Appendix C): `doc` is the parsed
    file, `roles` the keys of `framework.models`, `production` the project's `production.commands`. Shape (schema 1,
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
            errs.append("`%s` has no `roles` (a non-empty list of keys of framework.models)" % rule)
        else:
            for role in have:
                if role not in roles:
                    errs.append("`%s` names the role `%s`, which is not a key of framework.models" % (rule, role))
    return errs


def permissions(prof, p, path):
    """The permissions step for this project: the main checkout always (a session in a linked worktree reaches the
    main checkout through `permissions.additionalDirectories`), and the `allow` rules of the list at `path`. The
    list missing is one NOT RUN, NOT ARMED line; a list that fails permission_errors (or does not parse) is the
    `!` lines of `errors`, and the caller writes nothing for the project. `lines` are the `+ allow` and
    `+ additionalDirectories` lines for what the file does not hold yet, printed once settings.local.json is written."""
    if not p.on:
        return NO_PERMS
    main = os.path.realpath(prof["project_path"])
    cur = lib.read_json(os.path.join(prof["project_path"], ".claude", "settings.local.json"), quiet=True)
    cur = cur.get("permissions") if isinstance(cur, dict) else None
    cur = cur if isinstance(cur, dict) else {}
    have_allow = cur.get("allow") if isinstance(cur.get("allow"), list) else []
    have_dirs = cur.get("additionalDirectories") if isinstance(cur.get("additionalDirectories"), list) else []
    lines = []
    rules = {}
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        doc = None
        lines.append("   framework permissions -> NOT RUN, NOT ARMED: config/%s missing" % PERMISSIONS_FILE)
    except (OSError, ValueError) as e:
        return NO_PERMS._replace(errors=("   ! framework permissions -> config/%s cannot be read (%s) -- nothing written for this project"
                                         % (PERMISSIONS_FILE, e),))
    if doc is not None:
        section = lib.settings().get("framework")
        models = section.get("models") if isinstance(section, dict) else None
        production = (prof.get("production") or {}).get("commands") or []
        errs = permission_errors(doc, set(models) if isinstance(models, dict) else set(), production)
        if errs:
            return NO_PERMS._replace(errors=tuple("   ! framework permissions -> config/%s: %s -- nothing written for this project"
                                                  % (PERMISSIONS_FILE, e) for e in errs))
        for r in doc["allow"]:
            rules.setdefault(r["rule"], list(dict.fromkeys(rules.get(r["rule"], []) + r["roles"])))
    out = [("  + allow %s  (framework: %s)" % (rule, ", ".join(roles))) for rule, roles in rules.items() if rule not in have_allow]
    if main not in have_dirs:
        out.append("  + additionalDirectories %s  (framework: the main checkout, for a session in a linked worktree)" % main)
    return Perms(tuple(rules.items()), (main,), tuple(lines + out), ())


def with_permissions(prof, perms):
    """`prof` with the step's rules added to its `permissions.allow` and its directories to
    `permissions.additionalDirectories`, after what the project declares itself; `prof` itself with nothing to add."""
    if not perms.rules and not perms.dirs:
        return prof
    cur = dict(prof.get("permissions") or {})
    for key, add in (("allow", [r for r, _ in perms.rules]), ("additionalDirectories", list(perms.dirs))):
        if add:
            have = cur.get(key)
            cur[key] = list(dict.fromkeys((have if isinstance(have, list) else []) + add))
    return dict(prof, permissions=cur)


def _write_file(ctx, prof, p, name):
    """The generated file and the ignore block that keeps it out of git status. Returns the lines to print."""
    ppath = prof["project_path"]
    owner = prof.get("project") or name
    short = lib.short(p.file)
    if prof.get("framework_ignore_block") is False:  # kept out of this git on purpose: nothing to write, nothing to ask git
        ignored, block = True, fwxignore.switched_off(ctx.apply, ppath, owner)
    else:
        try:
            ignored, block = fwxignore.ensure(ctx.apply, ppath, p.name, lib.repo_owns_tracked_files(prof), owner)
        except lib.Unreadable as e:  # the project's .gitignore
            return ["   ! framework -> %s NOT written: %s unreadable (%s)" % (short, lib.short(e.path), e.reason)]
    if not ignored:
        return block + ["   ! framework -> %s NOT written: it is not known to be ignored" % short]
    if os.path.islink(p.file):
        return block + ["   ! framework -> %s NOT written: it is a link, which forge never writes through" % short]
    text = lib.dumps(p.doc) + "\n"
    if lib.holds(p.file, text):
        state = "already current"
    else:
        state = ("updated" if os.path.exists(p.file) else "created") if ctx.apply else (
            "would update" if os.path.exists(p.file) else "would create")
        if ctx.apply:
            os.makedirs(os.path.dirname(p.file), exist_ok=True)
            lib.write_text(p.file, text)
    owned.record(p.file, [owned.claim("file", [], p.doc, owner)], ctx.apply, part=PART)
    return ["   framework -> %s (%s)" % (short, state)] + block


def _drop_stale(ctx, ppath, keep):
    """Take out the generated files this project's earlier runs claimed (a `file` claim of part "framework" in
    <project>/.claude), except `keep`: the one still wanted. Deleted while unchanged; one edited stays, named
    once, and its claim goes."""
    out, claims = [], owned.load()[0]
    here = os.path.join(ppath, ".claude")
    for f in sorted(claims):
        mine = [c for c in claims[f] if c.get("part") == PART and c["kind"] == "file"]
        if os.path.dirname(f) != here or f == keep or not mine:
            continue
        found, value = owned.current(f, mine[0])
        if found and owned.removable(mine[0], value):
            out.append("   framework -> %s (%s)" % (lib.short(f), "removed" if ctx.apply else "would remove"))
            if ctx.apply:
                lib.unlink(f)
        elif found:
            out.append("  ! framework -> %s was edited by hand, left in place" % lib.short(f))
        owned.record(f, [], ctx.apply, part=PART)
    return out


def write(ctx, prof, p, name, secrets):
    """The framework step after settings.local.json is written: the lines to print. A project that is off has the
    files it wrote earlier taken out; one that cannot be served says why and is left as it is."""
    ppath = prof["project_path"]
    if p.error:
        return ["   ! framework -> %s -- nothing written for the framework in this project" % p.error]
    out = []
    if p.on:
        out += _write_file(ctx, prof, p, name)
        if not secrets.get(linear_secret(prof)):
            out.append("   linear key -> NOT RUN, NOT ARMED: %s is not in credentials/secrets.json (%s linear exits 2)" % (linear_secret(prof), p.name))
        out += marketplace.register(ctx.apply, "framework", p.name, p.path)
    if not p.on:
        out += fwxignore.drop(ctx.apply, ppath, prof.get("project") or name)
    return out + _drop_stale(ctx, ppath, p.file if p.on else None)


# The fields no one can fill in without looking at the project (3.6): which paths always go to a person and the quick build
# commands `fwx wave` runs. `forge new --framework` leaves them out on purpose.
UNARMED_FIELDS = ("protected_paths", "checks_quick")


def fields_row(only=None):
    """The `framework fields` row: for each project with `framework: true` (just `only`, when given), which of its UNARMED_FIELDS the
    project file leaves unset. All set in every project looked at is a PASS. Any unset is a SKIP, NOT RUN, NOT ARMED, which says which
    (never a FAIL: the owner may leave them). A project whose framework is true but off (plan says why: no plugins_keep, no plugin source) is a
    FAIL naming that reason, since it asked for the framework and gets none. No framework project is a SKIP of the same wording: nothing
    was looked at."""
    wanted = {n: p for n, p in sorted(lib.projects().items()) if p.get("framework") is True and (only is None or n == only)}
    if not wanted:
        why = "%s has framework off" % only if only else "no project has framework: true"
        return lib.Result("SKIP", "framework fields", lib.NOT_ARMED + "%s, so no field was looked at" % why)
    here = {n: p for n, p in wanted.items() if os.path.isdir(p.get("project_path") or "")}  # a folder on another machine is not asked
    off = ["%s: %s" % (n, why) for n, p in here.items() for why in [plan(p, n).error] if why]
    if off:
        return lib.Result("FAIL", "framework fields", "framework is true but off -- %s" % "; ".join(off))
    unset = {n: [k for k in UNARMED_FIELDS if not p.get(k)] for n, p in wanted.items()}
    unset = {n: ks for n, ks in unset.items() if ks}
    looked = "looked at %d framework project(s)" % len(wanted)
    if not unset:
        return lib.Result("PASS", "framework fields", "%s: every field it is asked for is set (protected_paths, checks_quick)" % looked)
    return lib.Result("SKIP", "framework fields", lib.NOT_ARMED + "%s; unset: %s (propose them from the project's own files, then set them in "
                      "config/projects/<name>.claude.json)" % (looked, "; ".join("%s: %s" % (n, ", ".join(ks)) for n, ks in unset.items())))


def _fwx_tags(plugin_dir, project_path):
    """(source, tags, globs, None) from `fwx tags list --json` run in the project, or (None, 0, 0, why). forge never imports fwx: its
    command line is the one door. `why` is the message fwx printed, or says fwx could not be run."""
    fwx = os.path.join(plugin_dir, "bin", "fwx")
    if not os.path.isfile(fwx):
        return None, 0, 0, "NOT RUN: %s is not there" % lib.short(fwx)
    try:
        r = subprocess.run([sys.executable, fwx, "tags", "list", "--json"], cwd=project_path, capture_output=True, text=True,
                           encoding="utf-8", timeout=30,
                           env=dict(lib.git_env(), NoDefaultCurrentDirectoryInExePath="1"))  # Windows: no git.exe from the project's root
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, 0, 0, "NOT RUN: fwx tags list did not run: %s" % e
    if r.returncode:
        lines = r.stderr.strip().splitlines() or r.stdout.strip().splitlines() or ["exit %d" % r.returncode]
        return None, 0, 0, next((l for l in lines if l.startswith("fwx tags:")), lines[-1])
    try:
        doc = json.loads(r.stdout)
        tags = doc["catalogue"]["tags"]
        return doc["source"], len(tags), sum(len(t["paths"]) for t in tags.values()), None
    except (ValueError, KeyError, TypeError) as e:
        return None, 0, 0, "NOT RUN: fwx tags list --json answered something else (%s)" % e


# What fwx says when the project cannot be asked at all: not a fault of its catalogue. Anything else fwx fails with is a FAIL.
NOT_RUN_REASONS = ("NOT RUN", "is not a commit", "not inside a git working tree", "not in a git repository", "no project.default_branch configured")


def tags_row(only=None):
    """The `framework tags` row: for each project with `framework: true` (just `only`, when given), which tag catalogue fwx reads there
    (`fwx tags list --json` in the project: its own `.github/tags.json` at the default branch, or fwx's default), how many tags and globs
    it looked at, and how many `protected_paths` globs forge's project file holds (read there, not from fwx) that fwx counts as `area:protected`. Any
    failure of fwx that is not a named not-run cause (NOT_RUN_REASONS) is a FAIL naming the project, fwx's reason and the file to edit. A
    project that could not be asked (no plugin to serve, no fwx, no git, no default branch) is named and not counted: PASS needs one project looked at; none looked at, or no framework project, is a SKIP, NOT RUN,
    NOT ARMED."""
    wanted = {n: p for n, p in sorted(lib.projects().items()) if p.get("framework") is True and (only is None or n == only)}
    if not wanted:
        why = "%s has framework off" % only if only else "no project has framework: true"
        return lib.Result("SKIP", "framework tags", lib.NOT_ARMED + "%s, so no catalogue was looked at" % why)
    looked, bad, skipped = [], [], []
    for name, prof in wanted.items():
        pp = prof.get("project_path")
        if not pp or not os.path.isdir(pp):  # first: plan runs git in the folder, and a folder that is not here is never asked
            skipped.append("%s (not on this machine)" % name)
            continue
        p = plan(prof, name)
        if p.error or not p.on:
            skipped.append("%s (%s)" % (name, p.error or "framework is off"))
            continue
        source, n_tags, n_globs, why = _fwx_tags(p.path, pp)
        if why is not None:
            if any(m in why for m in NOT_RUN_REASONS):
                skipped.append("%s (%s)" % (name, why))
            else:
                bad.append("%s: fwx failed: %s -- fix: edit and commit %s on %s (or delete it to use fwx's default), then run forge doctor %s again"
                           % (name, why, os.path.join(pp, ".github", "tags.json"), _default_branch(pp) or "the default branch", name))
            continue
        protected = len([g for g in (prof.get("protected_paths") or []) if isinstance(g, str)])
        looked.append("%s: %s, %d tag(s), %d glob(s); %d protected_paths glob(s) in forge's project file, which fwx counts as area:protected" % (
            name, "its own catalogue (%s)" % source if source != "default" else "fwx's default catalogue", n_tags, n_globs, protected))
    note = "; not looked at: %s" % ", ".join(skipped) if skipped else ""
    if bad:
        return lib.Result("FAIL", "framework tags", "looked at %d project(s)%s: %s" % (len(looked), note, " | ".join(bad)))
    if not looked:
        return lib.Result("SKIP", "framework tags", lib.NOT_ARMED + "looked at 0 of %d framework project(s)%s" % (len(wanted), note))
    return lib.Result("PASS", "framework tags", "looked at %d project(s)%s: %s" % (len(looked), note, " | ".join(looked)))


# -------------------------------------------------------------------------------------- Antigravity (agy) fwx support

AGY_PART = "agy-fwx"
AGY_AGENT_MARKER = "<!-- forge-managed: agy-fwx-agent"
AGY_TOOL_MAP = {
    "Read": "read_file",
    "Write": "write_file",
    "Edit": "edit_file",
    "Bash": "run_command",
    "WebSearch": "search_web",
}
AGY_UNMAPPABLE_TOOLS = ("Grep", "Glob", "WebFetch", "Skill")
_CLAUDE_TOOL_NAMES = frozenset(AGY_TOOL_MAP) | frozenset(AGY_UNMAPPABLE_TOOLS)


def agy_plugins_json():
    return os.path.join(lib.HOME, ".gemini", "config", "plugins.json")


def agy_agents_dir():
    return os.path.join(lib.HOME, ".gemini", "config", "agents")


def _agy_same_path(a, b):
    from forge import sysutil
    if not isinstance(a, str) or not isinstance(b, str) or not a or not b:
        return False
    try:
        return sysutil.same(a, b)
    except ValueError:
        return a.replace("\\", "/").rstrip("/").lower() == b.replace("\\", "/").rstrip("/").lower()


def _agy_agents_unsafe():
    """None when `~/.gemini/config/agents` may be written and cleaned, else why not: neither it nor `~/.gemini/config` may be a symlink
    or a Windows directory junction (a write or a delete through one lands in the folder it points at), and a folder that exists
    must resolve to `agents` under the resolved `config`."""
    from forge import skills, sysutil
    dst = agy_agents_dir()
    cfg = os.path.dirname(dst)
    for where in (cfg, dst):
        if os.path.lexists(where) and skills._is_link_or_junction(where):
            return "%s is a symlink or junction" % lib.short(where)
    if os.path.lexists(dst):
        if not os.path.isdir(dst):
            return "%s is not a directory" % lib.short(dst)
        try:
            if not sysutil.same(dst, os.path.join(os.path.realpath(cfg), "agents")):
                return "%s resolves to %s" % (lib.short(dst), lib.short(os.path.realpath(dst)))
        except (OSError, ValueError):
            return "%s cannot be resolved" % lib.short(dst)
    return None


def agy_claim_edited(file, part, at=None, doc=None):
    """True when the record holds a claim of `part` on `file` (at `at` when given) that is still found there but is no longer what
    forge wrote: the user's now. `forge uninstall` names it and leaves it, so a by-construction removal must leave it too. `doc` is the
    loaded file for a key or item claim. A file the claim cannot be read from counts as edited (the safe direction)."""
    prev, _ = owned.previous(file, part=part)
    for c in prev:
        if at is not None and c.get("at") != at:
            continue
        try:
            found, value = owned.current(file, c, doc)
        except lib.Unreadable:
            return True
        if found and not owned.block_removable(c, value):
            return True
    return False


def _agy_framework_active():
    """True when at least one non-frozen managed project has `framework: true`."""
    return any(p.get("framework") is True and not p.get("frozen") for p in lib.projects().values())


def _agy_plugin_info():
    """(plugin_name, plugin_path, error) from config/forge.json `framework.plugin_source`."""
    src, why = _source()
    if why:
        return None, None, why
    plugin, why = _name(src["path"])
    if why:
        return None, None, why
    return plugin, os.path.realpath(src["path"]), None


def _parse_frontmatter(text):
    """Split markdown YAML frontmatter into (dict of top-level scalar lines, body)."""
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    m = re.match(r"^---\n(.*?)\n---\n?", norm, re.S)
    if not m:
        return {}, norm
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t", "-")):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, norm[m.end():]


def translate_agy_agent(src_path, rel_source=None):
    """Translate a Claude Code agent markdown file (`plugins/fwx/agents/*.md`) into an Antigravity-compatible
    agent markdown file with a YAML `[]string` `tools` list of agy tool names and `inheritCustomizations: true`."""
    with open(src_path, encoding="utf-8", newline="") as fh:
        raw = fh.read()
    meta, body = _parse_frontmatter(raw)
    name = meta.get("name") or os.path.splitext(os.path.basename(src_path))[0]
    desc = meta.get("description") or ("fwx %s role" % name)
    raw_tools = [t.strip() for t in (meta.get("tools") or "").split(",") if t.strip()]
    mapped = list(dict.fromkeys(AGY_TOOL_MAP[t] for t in raw_tools if t in AGY_TOOL_MAP))

    lines = [
        "---",
        "name: %s" % name,
        "description: %s" % json.dumps(desc, ensure_ascii=False),
    ]
    if mapped:
        lines.append("tools:")
        for tool in mapped:
            lines.append("  - %s" % tool)
    lines.append("inheritCustomizations: true")
    lines.append("---")
    src_label = (rel_source or os.path.basename(src_path)).replace("\\", "/")
    lines.append("%s source=%s -->" % (AGY_AGENT_MARKER, src_label))
    body_clean = body.lstrip("\n")
    if body_clean:
        lines.append(body_clean.rstrip("\n"))
    return "\n".join(lines) + "\n"


def _is_managed_agy_agent(path):
    """True when `path` is a regular file (not a link) whose first line after the closing frontmatter fence is the AGY_AGENT_MARKER
    comment (a marker quoted anywhere else in a file is not forge's)."""
    if os.path.islink(path) or not os.path.isfile(path):
        return False
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            text = fh.read(65536).replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError):
        return False
    m = re.match(r"^---\n.*?\n---\n", text, re.S)
    return bool(m) and text[m.end():].startswith(AGY_AGENT_MARKER)


def _agy_claimed_plugin_entries(path):
    prev, _ = owned.previous(path, part=AGY_PART)
    out = []
    for c in prev:
        if c.get("kind") == "item" and len(c.get("at", [])) == 2 and c["at"][0] == "entries":
            item = c["at"][1]
            if isinstance(item, dict) and isinstance(item.get("path"), str):
                out.append((item["path"], list(item.get("include_only") or [])))
    return out


def _agy_entry_matches(entry, target_parent, plugin_name, claimed):
    if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
        return False
    inc = entry.get("include_only")
    if target_parent and plugin_name and _agy_same_path(entry["path"], target_parent) and inc == [plugin_name]:
        return True
    return any(_agy_same_path(entry["path"], cp) and inc == cinc for cp, cinc in claimed)


def sync_agy(ctx):
    """Register `plugins/fwx` in ~/.gemini/config/plugins.json and write translated agy agent files into
    ~/.gemini/config/agents/ when at least one non-frozen project has `framework: true`; otherwise remove them."""
    if not _agy_framework_active():
        return drop_agy(ctx)
    plugin_name, plugin_path, why = _agy_plugin_info()
    if why:
        return ["   ! agy fwx -> %s" % why]

    out = []
    parent_dir = os.path.dirname(plugin_path).replace("\\", "/")
    want = {"path": parent_dir, "include_only": [plugin_name]}
    pfile = agy_plugins_json()
    pshort = lib.short(pfile)
    pdoc = lib.read_owned(pfile)
    entries = pdoc.get("entries")
    if entries is not None and not isinstance(entries, list):
        out.append("   ! agy fwx -> %s: entries is not a list, left alone" % pshort)
    else:
        entries = list(entries) if isinstance(entries, list) else []
        claimed = _agy_claimed_plugin_entries(pfile)
        new_entries, replaced = [], False
        for e in entries:
            if _agy_entry_matches(e, parent_dir, plugin_name, claimed):
                if not replaced:
                    new_entries.append(want)
                    replaced = True
                continue
            new_entries.append(e)
        if not replaced:
            new_entries.append(want)
        new_pdoc = dict(pdoc, entries=new_entries)
        ptext = lib.dumps(new_pdoc) + "\n"
        existed = os.path.exists(pfile)
        changed = not lib.holds(pfile, ptext)
        if ctx.apply and changed:
            lib.write_json(pfile, new_pdoc, newline=True)
        owned.record(pfile, [owned.claim("item", ["entries", want], want, "agy")], ctx.apply, part=AGY_PART)
        state = ("already current" if not changed else
                 (("updated" if existed else "created") if ctx.apply else ("would update" if existed else "would create")))
        out.append("   agy fwx plugin -> %s (%s, %s)" % (pshort, plugin_name, state))

    # Translate agents from <plugin_path>/agents/*.md -> ~/.gemini/config/agents/<name>.md
    src_dir = os.path.join(plugin_path, "agents")
    dst_dir = agy_agents_dir()
    unsafe = _agy_agents_unsafe()
    if unsafe:
        out.append("   ! agy fwx agents -> %s NOT written: %s" % (lib.short(dst_dir), unsafe))
        return out
    wanted_names = set()
    wrote = current = skipped = removed = 0
    if os.path.isdir(src_dir):
        for fn in sorted(os.listdir(src_dir)):
            if not fn.endswith(".md"):
                continue
            wanted_names.add(fn)
            src = os.path.join(src_dir, fn)
            dst = os.path.join(dst_dir, fn)
            rel = "plugins/%s/agents/%s" % (plugin_name, fn)
            rendered = translate_agy_agent(src, rel_source=rel)
            if os.path.lexists(dst) and not _is_managed_agy_agent(dst):
                skipped += 1
                out.append("   ! agy fwx agent -> %s is not forge-managed, left in place" % lib.short(dst))
                continue
            if lib.holds(dst, rendered):
                current += 1
            else:
                wrote += 1
                if ctx.apply:
                    from forge.lib import write_text
                    write_text(dst, rendered)
            owned.record(dst, [owned.claim("file", [], rendered, "agy")], ctx.apply, part=AGY_PART)
    if os.path.isdir(dst_dir):
        for fn in sorted(os.listdir(dst_dir)):
            if fn in wanted_names or not fn.endswith(".md"):
                continue
            dst = os.path.join(dst_dir, fn)
            if _is_managed_agy_agent(dst):
                removed += 1
                if ctx.apply:
                    lib.unlink(dst)
                    owned.record(dst, [], True, part=AGY_PART)
    if wrote or current or removed:
        verb = "written" if ctx.apply else "would write"
        parts = []
        if wrote:
            parts.append("%d %s" % (wrote, verb))
        if current:
            parts.append("%d already current" % current)
        if removed:
            parts.append("%d %s" % (removed, "removed" if ctx.apply else "would remove"))
        out.append("   agy fwx agents -> %s (%s)" % (lib.short(dst_dir), ", ".join(parts)))
    return out


def drop_agy(ctx):
    """Remove forge's fwx registration from ~/.gemini/config/plugins.json and forge-generated agent files
    from ~/.gemini/config/agents/, leaving foreign entries and foreign agent files untouched."""
    out = []
    plugin_name, plugin_path, _ = _agy_plugin_info()
    target_parent = os.path.dirname(plugin_path).replace("\\", "/") if plugin_path else None

    pfile = agy_plugins_json()
    if os.path.exists(pfile):
        pshort = lib.short(pfile)
        pdoc = lib.read_owned(pfile)
        entries = pdoc.get("entries")
        if isinstance(entries, list):
            claimed = _agy_claimed_plugin_entries(pfile)
            kept = [e for e in entries if not _agy_entry_matches(e, target_parent, plugin_name, claimed)]
            if len(kept) != len(entries):
                new_pdoc = dict(pdoc)
                if kept:
                    new_pdoc["entries"] = kept
                else:
                    new_pdoc.pop("entries", None)
                if ctx.apply:
                    if new_pdoc:
                        lib.write_json(pfile, new_pdoc, newline=True)
                    elif not os.path.islink(pfile):
                        lib.unlink(pfile)
                    else:
                        lib.write_json(pfile, {}, newline=True)
                    owned.record(pfile, [], True, part=AGY_PART)
                out.append("   agy fwx plugin -> %s (%s)" % (pshort, "removed" if ctx.apply else "would remove"))

    dst_dir = agy_agents_dir()
    unsafe = _agy_agents_unsafe()
    if unsafe and os.path.lexists(dst_dir):
        out.append("   ! agy fwx agents -> %s left alone: %s" % (lib.short(dst_dir), unsafe))
    elif os.path.isdir(dst_dir):
        managed = [os.path.join(dst_dir, fn) for fn in sorted(os.listdir(dst_dir))
                   if fn.endswith(".md") and _is_managed_agy_agent(os.path.join(dst_dir, fn))]
        for p in managed:
            if ctx.apply:
                lib.unlink(p)
                owned.record(p, [], True, part=AGY_PART)
        if managed:
            out.append("   agy fwx agents -> %s (%s %d file(s))" % (
                lib.short(dst_dir), "removed" if ctx.apply else "would remove", len(managed)))
    return out


def uninstall_agy(run, scope):
    """Remove forge's agy fwx plugins.json entry and forge-generated agent files during uninstall."""
    n = 0
    if not scope.has("whole", "agy"):
        return n
    plugin_name, plugin_path, _ = _agy_plugin_info()
    target_parent = os.path.dirname(plugin_path).replace("\\", "/") if plugin_path else None

    pfile = agy_plugins_json()
    try:
        pdoc = run.json(pfile)
    except lib.Unreadable as e:
        run.fail("%s could not be read (%s)" % (lib.short(pfile), e.reason))
        pdoc = None
    if isinstance(pdoc, dict) and isinstance(pdoc.get("entries"), list):
        claimed = _agy_claimed_plugin_entries(pfile)
        kept = [e for e in pdoc["entries"] if not _agy_entry_matches(e, target_parent, plugin_name, claimed)]
        if len(kept) != len(pdoc["entries"]):
            if kept:
                pdoc["entries"] = kept
            else:
                pdoc.pop("entries", None)
            run.say("   %s -> %s fwx plugin entry" % (lib.short(pfile), run.verb("remove")))
            n += 1

    dst_dir = agy_agents_dir()
    unsafe = _agy_agents_unsafe()
    if unsafe and os.path.lexists(dst_dir):
        run.fail("%s left alone: %s" % (lib.short(dst_dir), unsafe))
    elif os.path.isdir(dst_dir):
        managed = [os.path.join(dst_dir, fn) for fn in sorted(os.listdir(dst_dir))
                   if fn.endswith(".md") and _is_managed_agy_agent(os.path.join(dst_dir, fn))]
        # A file the claims step already queued is counted there; one it named "was edited, left in place" is the user's now.
        new = [p for p in managed if p not in run.files and not agy_claim_edited(p, AGY_PART)]
        for p in new:
            run.delete(p)
            n += 1
        if new:
            run.say("   %s -> %s %d forge agent file(s)" % (lib.short(dst_dir), run.verb("remove"), len(new)))
    return n


def _valid_agy_agent_file(path):
    """None when `path` has valid agy frontmatter (list `tools`, no Claude tool names), else reason."""
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError) as e:
        return "unreadable (%s)" % e
    m = re.match(r"^---\n(.*?)\n---\n", text.replace("\r\n", "\n"), re.S)
    if not m:
        return "missing YAML frontmatter"
    fm = m.group(1)
    if re.search(r"(?m)^tools:[ \t]+\S", fm):
        return "tools is a string instead of a YAML list"
    for bad in _CLAUDE_TOOL_NAMES:
        if re.search(r"(?m)^\s*-\s+%s\s*$" % re.escape(bad), fm):
            return "contains Claude tool name %r" % bad
    return None


def agy_row():
    """Doctor `agy fwx` row: SKIP when agy off or no project has framework: true; PASS when registered in
    plugins.json and all translated agents are valid (naming the tool-restriction gap); FAIL otherwise."""
    if not lib.on("agy"):
        return lib.Result("SKIP", "agy fwx", lib.NOT_ARMED + "agy is off in config/forge.json")
    if not _agy_framework_active():
        return lib.Result("SKIP", "agy fwx", lib.NOT_ARMED + "no project has framework: true")
    plugin_name, plugin_path, why = _agy_plugin_info()
    if why:
        return lib.Result("FAIL", "agy fwx", why)
    manifest = os.path.join(plugin_path, ".antigravity-plugin", "plugin.json")
    mdoc, me = lib.json_or_error(manifest)
    if me is not None or not isinstance(mdoc, dict) or not mdoc.get("name"):
        return lib.Result("FAIL", "agy fwx", "%s is missing or invalid" % lib.short(manifest))

    pfile = agy_plugins_json()
    pdoc, pe = lib.json_or_error(pfile)
    if pe is not None or not isinstance(pdoc, dict) or not isinstance(pdoc.get("entries"), list):
        return lib.Result("FAIL", "agy fwx", "%s does not register %s" % (lib.short(pfile), plugin_name))
    parent_dir = os.path.dirname(plugin_path).replace("\\", "/")
    if not any(_agy_entry_matches(e, parent_dir, plugin_name, ()) for e in pdoc["entries"]):
        return lib.Result("FAIL", "agy fwx", "%s lacks entry for %s (%s)" % (lib.short(pfile), plugin_name, parent_dir))

    src_dir = os.path.join(plugin_path, "agents")
    dst_dir = agy_agents_dir()
    src_roles = sorted(fn[:-3] for fn in os.listdir(src_dir) if fn.endswith(".md")) if os.path.isdir(src_dir) else []
    problems = []
    for role in src_roles:
        dst = os.path.join(dst_dir, role + ".md")
        if not os.path.isfile(dst):
            problems.append("%s missing" % role)
        else:
            err = _valid_agy_agent_file(dst)
            if err:
                problems.append("%s %s" % (role, err))
    if problems:
        return lib.Result("FAIL", "agy fwx", "translated agy agents incomplete/invalid in %s: %s" % (
            lib.short(dst_dir), "; ".join(problems)))
    return lib.Result(
        "PASS",
        "agy fwx",
        "%s registered in %s with %d translated agent role(s) (tool-restriction gap: %s cannot be individually restricted in agy)"
        % (plugin_name, lib.short(pfile), len(src_roles), ", ".join(AGY_UNMAPPABLE_TOOLS)),
    )
