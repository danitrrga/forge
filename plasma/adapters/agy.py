"""Antigravity CLI (`agy`), an optional harness (integrations.agy).

When enabled in config/plasma.json (`integrations.agy: true`), plasma configures:
  * ~/.gemini/config/skills.json           plasma's skills/ directory with `include_only` from
                                           skill_keep.common_skills (preserving foreign entries)
  * ~/.gemini/config/hooks.json            plasma's PreToolUse guard hook (`plasma-guard`), preserving
                                           foreign hooks, run through this module's `--guard-hook` shim
                                           so `agy 1.5.25` receives exit 0 + JSON decision on stdout
  * ~/.gemini/antigravity-cli/settings.json native `permissions.deny` `read_file(<path>)` rules with
                                           NO trailing `/**` and WITH native drive letter on Windows,
                                           merging without clobbering user settings
  * <project>/.agents/mcp_config.json      project MCP servers merged by exact key under `mcpServers`
                                           (preserving foreign keys for Orca coexistence), with `${VAR}`
                                           resolved fail-closed from credentials/secrets.json, git-ignored
                                           first, realpath-checked against symlinks/junctions, and written
                                           with user-only permissions
  * ~/.gemini/config/plugins.json +        framework plugin registration and translated agent `.md` roles
    ~/.gemini/config/agents/*.md           (registered here when a project lists a plugin whose manifest says agy)

When `integrations.agy` is off, plasma writes nothing in a clean environment (keeping default Linux dry-runs
byte-identical) and removes only plasma-owned entries/files if previously written.

Can also be invoked as a CLI shim (`python -P "<plasma>/plasma/adapters/agy.py" --guard-hook`) from
`~/.gemini/config/hooks.json`: wraps `hooks/guard_tool_use.py` and translates its exit-2 deny / empty allow
into `agy 1.5.25`'s exit-0 JSON contract (`{"decision": "allow"|"deny"}`).
"""
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

if __name__ == "__main__":
    lib = owned = None  # run as a script (the `--guard-hook` shim) it needs neither, and a `plasma` on PYTHONPATH or in site-packages must not run in a security hook
else:
    from plasma import lib, owned

TITLE = "Antigravity"
OPTIONAL = True
TOOL = "agy"
ORDER = 20
CAPABILITIES = {
    "skills": (
        "global ~/.gemini/config/skills.json with include_only from common_skills "
        "(common_opt_out and common_exclude do not apply to Antigravity; "
        "agy-symlinks unproven on Windows without Developer Mode, junctions ignored; "
        "a project's own skills, extras and listed plugins' skills are linked into <project>/.agents/skills when Codex is off)"
    ),
    "mcp": (
        "per-project .agents/mcp_config.json "
        "(merged by exact key, ${VAR} resolved fail-closed; invisible to agy mcp list)"
    ),
    "hooks": (
        "global ~/.gemini/config/hooks.json "
        "(PreToolUse guard hook via --guard-hook shim; doctor smoke-tests rendered hook command)"
    ),
    "deny": (
        "global ~/.gemini/antigravity-cli/settings.json permissions.deny read_file(<path>), including the MCP configs "
        "(.mcp.json, .codex/config.toml, .agents/mcp_config.json, ~/.gemini/config/mcp_config.json) "
        "(blocks read_file and write_file, not run_command; PreToolUse guard hook covers run_command)"
    ),
    "instructions": (
        "no: AGENTS.md only (~24 KB cap), no AGENTS.local.md; "
        "apex roles translated to ~/.gemini/config/agents/ "
        "(Grep, Glob, WebFetch, and Skill cannot be individually restricted in agy)"
    ),
}

HOOK_NAME = "plasma-guard"
HOOK_TIMEOUT = 20
_VAR_RE = re.compile(r"\$\{(\w+)\}")


def detect():
    from plasma import lib
    found = shutil.which(TOOL)
    return lib.Result("PASS" if found else "SKIP", "agy", found or "not on PATH: Antigravity's config stays off")


def skills_json_path():
    from plasma import lib
    return os.path.join(lib.HOME, ".gemini", "config", "skills.json")


def hooks_json_path():
    from plasma import lib
    return os.path.join(lib.HOME, ".gemini", "config", "hooks.json")


def cli_settings_path():
    from plasma import lib
    return os.path.join(lib.HOME, ".gemini", "antigravity-cli", "settings.json")


def project_mcp_path(ppath):
    return os.path.join(ppath, ".agents", "mcp_config.json")


def _norm_slash(path):
    return path.replace("\\", "/")


def _same_path(a, b):
    from plasma import sysutil
    if not isinstance(a, str) or not isinstance(b, str) or not a or not b:
        return False
    try:
        return sysutil.same(a, b)
    except ValueError:
        return _norm_slash(a).rstrip("/").lower() == _norm_slash(b).rstrip("/").lower()


# -------------------------------------------------------------------------------------- 1. Global skills.json

def _common_skills():
    from plasma import lib
    sk = lib.settings().get("skill_keep")
    raw = sk.get("common_skills") if isinstance(sk, dict) else []
    if not isinstance(raw, list):
        return []
    names = list(dict.fromkeys(s for s in raw if isinstance(s, str) and s.strip()))
    # The entry's path is skills/, whose children are the groups: a grouped skill is matched by its relative path, never its bare name.
    from plasma import skills
    where = {}
    for rel, name, _ in skills._walk(os.path.join(lib.STACK, "skills")):
        where.setdefault(name, "/".join(rel + (name,)))
    return [where.get(n, n) for n in names]


def _plasma_skills_path():
    from plasma import lib
    return _norm_slash(os.path.realpath(os.path.join(lib.STACK, "skills")))


def _claimed_entry_paths(path):
    from plasma import owned
    prev, _ = owned.previous(path, part="agy")
    out = []
    for c in prev:
        if c.get("kind") == "item" and len(c.get("at", [])) == 2 and c["at"][0] == "entries":
            item = c["at"][1]
            if isinstance(item, dict) and isinstance(item.get("path"), str):
                out.append(item["path"])
    return out


def sync_skills(ctx):
    """Write/merge plasma's skills/ entry with `include_only` into ~/.gemini/config/skills.json."""
    from plasma import lib, owned
    path = skills_json_path()
    short = lib.short(path)
    doc = lib.read_owned(path)
    entries = doc.get("entries")
    if entries is not None and not isinstance(entries, list):
        return "   ! agy skills -> %s: entries is not a list, left alone" % short
    entries = list(entries) if isinstance(entries, list) else []
    target = _plasma_skills_path()
    want = {"path": target, "include_only": _common_skills()}
    owned_paths = [target] + _claimed_entry_paths(path)

    new_entries = []
    replaced = False
    for e in entries:
        if isinstance(e, dict) and any(_same_path(e.get("path", ""), p) for p in owned_paths):
            if not replaced:
                new_entries.append(want)
                replaced = True
            continue
        new_entries.append(e)
    if not replaced:
        new_entries.append(want)

    new_doc = dict(doc, entries=new_entries)
    text = lib.dumps(new_doc) + "\n"
    existed = os.path.exists(path)
    changed = not lib.holds(path, text)
    if ctx.apply and changed:
        lib.write_json(path, new_doc, newline=True)
    owned.record(path, [owned.claim("item", ["entries", want], want, "agy")], ctx.apply, part="agy")
    state = ("already current" if not changed else
             (("updated" if existed else "created") if ctx.apply else ("would update" if existed else "would create")))
    return "   agy skills -> %s (%d common skill(s), %s)" % (short, len(want["include_only"]), state)


def drop_skills(ctx):
    """Remove only plasma's skills/ entry from ~/.gemini/config/skills.json when agy is off."""
    from plasma import lib, owned
    path = skills_json_path()
    if not os.path.exists(path):
        return None
    short = lib.short(path)
    doc = lib.read_owned(path)
    entries = doc.get("entries")
    if not isinstance(entries, list):
        return None
    owned_paths = [_plasma_skills_path()] + _claimed_entry_paths(path)
    kept = [e for e in entries if not (isinstance(e, dict) and any(_same_path(e.get("path", ""), p) for p in owned_paths))]
    if len(kept) == len(entries):
        return None
    new_doc = dict(doc)
    if kept:
        new_doc["entries"] = kept
    else:
        new_doc.pop("entries", None)
    if ctx.apply:
        if new_doc:
            lib.write_json(path, new_doc, newline=True)
        elif not os.path.islink(path):
            lib.unlink(path)
        else:
            lib.write_json(path, {}, newline=True)
        owned.record(path, [], True, part="agy")
    return "   agy skills -> %s (%s plasma entry)" % (short, "removed" if ctx.apply else "would remove")


# -------------------------------------------------------------------------------------- 2. Global hooks.json

def guard_hook_command(root=None, python_exe=None):
    """Quoted shell command for agy's PreToolUse guard hook (`"<python>" -P "<root>/plasma/adapters/agy.py" --guard-hook`).
    -P keeps the script's folder off sys.path (a planted stdlib-named file beside it would run in a security hook). Quotes both interpreter and script path with forward slashes so spaced paths work in both `cmd /c` and `sh -c`."""
    from plasma import lib, sysutil
    base = lib.ROOT if root is None else root
    interp = sysutil.interpreter() if python_exe is None else python_exe
    script = os.path.join(base, "plasma", "adapters", "agy.py")
    return '"%s" -P "%s" --guard-hook' % (_norm_slash(interp), _norm_slash(script))


def _hook_spec(root=None, python_exe=None):
    return {
        "PreToolUse": [
            {
                "matcher": "*",
                "hooks": [
                    {
                        "type": "command",
                        "command": guard_hook_command(root=root, python_exe=python_exe),
                        "timeout": HOOK_TIMEOUT,
                    }
                ],
            }
        ]
    }


def sync_hooks(ctx):
    """Write/merge plasma's PreToolUse guard hook into ~/.gemini/config/hooks.json, preserving foreign hooks."""
    from plasma import lib, owned
    path = hooks_json_path()
    short = lib.short(path)
    doc = lib.read_owned(path)
    want = _hook_spec()
    new_doc = dict(doc)
    new_doc[HOOK_NAME] = want
    text = lib.dumps(new_doc) + "\n"
    existed = os.path.exists(path)
    changed = not lib.holds(path, text)
    if ctx.apply and changed:
        lib.write_json(path, new_doc, mode="keep" if existed else None, backup=True, newline=True)
    owned.record(path, [owned.claim("key", [HOOK_NAME], want, "agy")], ctx.apply, part="agy")
    state = ("already current" if not changed else
             (("updated" if existed else "created") if ctx.apply else ("would update" if existed else "would create")))
    return "   agy hooks -> %s (%s)" % (short, state)


def drop_hooks(ctx):
    """Remove only plasma's hook entry from ~/.gemini/config/hooks.json when agy is off."""
    from plasma import lib, owned
    path = hooks_json_path()
    if not os.path.exists(path):
        return None
    short = lib.short(path)
    doc = lib.read_owned(path)
    if HOOK_NAME not in doc:
        return None
    new_doc = {k: v for k, v in doc.items() if k != HOOK_NAME}
    if ctx.apply:
        if new_doc:
            lib.write_json(path, new_doc, mode="keep", newline=True)
        elif not os.path.islink(path):
            lib.unlink(path)
        else:
            lib.write_json(path, {}, mode="keep", newline=True)
        owned.record(path, [], True, part="agy")
    return "   agy hooks -> %s (%s %s)" % (short, "removed" if ctx.apply else "would remove", HOOK_NAME)


# -------------------------------------------------------------------------------------- 3. Native deny rules

def _native_path(path, home_str, windows):
    """Normalise a path from hooks.secret_deny into agy's native form: forward slashes, drive letter intact
    on Windows (C:/...), NO drive-stripping and NO Claude `//c/` prefix."""
    p = path.replace("\\", "/")
    if p.startswith("~/"):
        h = home_str.replace("\\", "/").rstrip("/")
        p = h + p[1:]
    elif p.startswith("//"):
        if windows and len(p) > 3 and p[3] == "/" and p[2].isalpha():
            p = p[2].upper() + ":" + p[3:]
        else:
            p = p[1:]
    return p.rstrip("/")


def _drive_upper(path, windows):
    """`path` (forward slashes) with its Windows drive letter upper-case, the form agy's `read_file(C:/...)` rules use."""
    return path[0].upper() + path[1:] if windows and len(path) >= 2 and path[1] == ":" else path


def secret_deny_rules(root=None, home=None, windows=None, stack=None, machine=None):
    """Native `read_file(<path>)` deny rules for `~/.gemini/antigravity-cli/settings.json`.
    Pure when `root`, `home`, `windows` are supplied. NEVER emits trailing `/**` or `*` globs, and ALWAYS
    keeps the native drive letter on Windows (`read_file(C:/...)`, never `/Users/...` or `//c/...`)."""
    return _deny_plan(root, home, windows, stack, machine)[0]


def secret_deny_gaps(root=None, home=None, windows=None, stack=None, machine=None):
    """The `hooks.secret_deny` rules agy cannot render (same arguments as secret_deny_rules): a `Read(...)` rule with a glob that no
    rendered `read_file(<path>)` rule stands for. agy's deny has no glob syntax, so such a store would be unprotected in Antigravity;
    the `agy deny` doctor row FAILs on them rather than skipping them. By design NOT a gap, because the rule is rendered as a path:
    the `//**/<file>` ones (`.mcp.json`, `.codex/config.toml`: any depth, which agy has no way to say, so the workspace-relative path
    agy resolves against the workspace it runs in), a trailing `/**` (the folder), and a `<name>*` file glob (`~/.claude.json*`,
    `config/secrets*`) when its real file is in the rendered list. What such a glob also names (a `.bak` sibling) stays unrendered."""
    return _deny_plan(root, home, windows, stack, machine)[1]


def secret_deny_checked(root=None, home=None, windows=None, stack=None, machine=None):
    """How many `hooks.secret_deny` rules secret_deny_gaps looked at."""
    return _deny_plan(root, home, windows, stack, machine)[2]


def _deny_plan(root, home, windows, stack, machine):
    """(rules, gaps, number of hooks.secret_deny rules looked at) behind secret_deny_rules, secret_deny_gaps and secret_deny_checked."""
    from plasma import hooks, lib, sysutil
    win = sysutil.WINDOWS if windows is None else windows
    checkout = lib.ROOT if root is None else root
    if root is None:  # this machine: the two homes too (a call with a root is a pure one and names only what it is given)
        checkout = os.path.realpath(checkout)
        stack = lib.home_paths(lib.STACK) if stack is None else stack
        machine = lib.home_paths(lib.MACHINE) if machine is None else machine
    stack, machine = stack or [], machine or []
    gaps = []
    home_str = lib.HOME if home is None else home
    home_norm = home_str.replace("\\", "/").rstrip("/")
    checkout_norm = checkout.replace("\\", "/").rstrip("/")
    if win and len(checkout_norm) >= 2 and checkout_norm[1] == ":":
        checkout_norm = checkout_norm[0].upper() + checkout_norm[1:]
    if win and len(home_norm) >= 2 and home_norm[1] == ":":
        home_norm = home_norm[0].upper() + home_norm[1:]

    paths = [
        checkout_norm + "/credentials",
        checkout_norm + "/config/secrets.json",
        home_norm + "/.claude.json",
        # The plaintext MCP configs agy reads: the global one, and (workspace-relative, as agy resolves them against the
        # workspace it runs in) the project's own, `.mcp.json` and `.codex/config.toml`.
        home_norm + "/.gemini/config/mcp_config.json",
        ".mcp.json",
        ".codex/config.toml",
        ".agents/mcp_config.json",
    ]
    for m in machine:
        paths.append(_drive_upper(m.replace("\\", "/").rstrip("/"), win) + "/credentials")
    for st in stack:
        paths.append(_drive_upper(st.replace("\\", "/").rstrip("/"), win) + "/config/secrets.json")
    globbed = []
    secret_rules = hooks.secret_deny(checkout, windows=win, stack=stack, machine=machine)
    for rule in secret_rules:
        if not (rule.startswith("Read(") and rule.endswith(")")):
            continue
        body = rule[5:-1]
        if body.startswith("//**/"):
            if "*" in body[5:]:
                gaps.append(rule)
            else:
                paths.append(body[5:])  # `//**/<file>` (any depth) as the workspace-relative `<file>`, like `.mcp.json` above
            continue
        if body.endswith("/**"):
            body = body[:-3]
        if "*" in body:
            globbed.append((rule, body))
            continue
        resolved = _native_path(body, home_norm, win)
        if resolved and "*" not in resolved:
            paths.append(resolved)
    for rule, body in globbed:
        prefix = _native_path(body, home_norm, win)[:-1]
        # one `*`, last in a file name (`secrets*`): covered when its stem names exactly one rendered file (the one real file; a glob
        # over two or none is a store plasma has not named)
        named = {p for p in paths if p.startswith(prefix) and "/" not in p[len(prefix):]}
        if not (body.count("*") == 1 and body.endswith("*") and not body.endswith("/*") and len(named) == 1):
            gaps.append(rule)
    return ["read_file(%s)" % p for p in dict.fromkeys(paths)], gaps, len(secret_rules)


def sync_deny(ctx):
    """Merge plasma's native `read_file(...)` deny rules into ~/.gemini/antigravity-cli/settings.json."""
    from plasma import lib, owned
    path = cli_settings_path()
    short = lib.short(path)
    doc = lib.read_owned(path)
    perms = doc.get("permissions")
    if perms is not None and not isinstance(perms, dict):
        return "   ! agy deny -> %s: permissions is not an object, left alone" % short
    perms = dict(perms) if isinstance(perms, dict) else {}
    deny = perms.get("deny")
    if deny is not None and not isinstance(deny, list):
        return "   ! agy deny -> %s: permissions.deny is not a list, left alone" % short
    deny = list(deny) if isinstance(deny, list) else []

    rules = secret_deny_rules()
    now_claims = [owned.claim("item", ["permissions", "deny", r], r, "agy") for r in rules]
    prev_claims, _ = owned.previous(path, part="agy")
    stale_rules = {
        c["at"][2] for c in owned.stale(prev_claims, now_claims)
        if c["kind"] == "item" and len(c["at"]) == 3 and c["at"][:2] == ["permissions", "deny"]
        and owned.removable(c, c["at"][2])
    }
    new_deny = [r for r in deny if r not in stale_rules]
    for r in rules:
        if r not in new_deny:
            new_deny.append(r)

    perms["deny"] = new_deny
    new_doc = dict(doc, permissions=perms)
    text = lib.dumps(new_doc) + "\n"
    existed = os.path.exists(path)
    changed = not lib.holds(path, text)
    if ctx.apply and changed:
        lib.write_json(path, new_doc, mode=0o600, backup=True, newline=True)
    owned.record(path, now_claims, ctx.apply, part="agy")
    state = ("already current" if not changed else
             (("updated" if existed else "created") if ctx.apply else ("would update" if existed else "would create")))
    return "   agy deny -> %s (%d rules, %s)" % (short, len(rules), state)


def drop_deny(ctx):
    """Remove only plasma-owned deny rules from ~/.gemini/antigravity-cli/settings.json when agy is off."""
    from plasma import lib, owned
    path = cli_settings_path()
    if not os.path.exists(path):
        return None
    short = lib.short(path)
    doc = lib.read_owned(path)
    perms = doc.get("permissions")
    if not isinstance(perms, dict) or not isinstance(perms.get("deny"), list):
        return None
    prev_claims, _ = owned.previous(path, part="agy")
    claimed = {
        c["at"][2] for c in prev_claims
        if c["kind"] == "item" and len(c["at"]) == 3 and c["at"][:2] == ["permissions", "deny"]
    }
    ours = set(secret_deny_rules()) | claimed
    kept = [r for r in perms["deny"] if r not in ours]
    if len(kept) == len(perms["deny"]):
        return None
    new_perms = dict(perms)
    if kept:
        new_perms["deny"] = kept
    else:
        new_perms.pop("deny", None)
    new_doc = dict(doc)
    if new_perms:
        new_doc["permissions"] = new_perms
    else:
        new_doc.pop("permissions", None)
    if ctx.apply:
        lib.write_json(path, new_doc, mode=0o600, newline=True)
        owned.record(path, [], True, part="agy")
    return "   agy deny -> %s (%s %d rule(s))" % (short, "removed" if ctx.apply else "would remove", len(perms["deny"]) - len(kept))


# -------------------------------------------------------------------------------------- 4. Per-project MCP config

def _resolve_string(val, secrets, errors, server, field):
    """Resolve all `${VAR}` occurrences in string `val` fail-closed. Returns (resolved, ok)."""
    ok = True

    def repl(m):
        nonlocal ok
        var = m.group(1)
        got = secrets.get(var, "")
        if got == "" or got is None:
            errors.append("agy mcp server '%s' %s -> secret %s is EMPTY/missing" % (server, field, var))
            ok = False
            return m.group(0)
        return str(got)

    out = _VAR_RE.sub(repl, val)
    return out, ok


def _resolve_agy_server(name, regdef, secrets, errors):
    """Resolve a registry server definition for `.agents/mcp_config.json`, fail-closed on ANY missing `${VAR}`
    across `command`, `args`, `cwd`, `url`, `serverUrl`, `env`, and `headers`. Returns dict or None on error."""
    from plasma import lib  # `~` and `<ROOT>` in the program and its arguments, as mcp.resolved_server expands them
    d = {k: copy.deepcopy(v) for k, v in regdef.items() if not str(k).startswith("_")}
    denied = d.pop("deny_tools", None)
    d.pop("type", None)
    if "command" in d:
        d["command"] = lib.expand(d["command"])
    if isinstance(d.get("args"), list):
        d["args"] = [lib.expand(a) for a in d["args"]]
    srv_errors = []

    for scalar in ("command", "cwd", "url", "serverUrl"):
        if isinstance(d.get(scalar), str):
            val, _ = _resolve_string(d[scalar], secrets, srv_errors, name, scalar)
            d[scalar] = val

    if isinstance(d.get("args"), list):
        new_args = []
        for idx, item in enumerate(d["args"]):
            if isinstance(item, str):
                val, _ = _resolve_string(item, secrets, srv_errors, name, "args[%d]" % idx)
                new_args.append(val)
            else:
                new_args.append(item)
        d["args"] = new_args

    for block in ("env", "headers"):
        if isinstance(d.get(block), dict):
            resolved_block = {}
            for k, v in d[block].items():
                if isinstance(v, str):
                    val, ok = _resolve_string(v, secrets, srv_errors, name, "%s.%s" % (block, k))
                    if ok:
                        resolved_block[k] = val
                else:
                    resolved_block[k] = v
            if resolved_block:
                d[block] = resolved_block
            else:
                d.pop(block, None)

    if isinstance(denied, list) and denied:
        d["disabledTools"] = list(denied)

    if srv_errors:
        errors.extend(srv_errors)
        return None
    # On Windows an absolute program, an npm shim as node plus its script, as resolved_server writes it; after the ${VAR}
    # substitution, so a secret is one argv word and never a shell's input.
    from plasma import mcp
    d = mcp.windows_form(d)
    return d


def _realpath_safe(ppath, path):
    """True when neither `.agents` nor `mcp_config.json` is a symlink/junction resolving outside `ppath`."""
    from plasma import skills, sysutil
    agents_dir = os.path.join(ppath, ".agents")
    if skills._is_link_or_junction(agents_dir) or skills._is_link_or_junction(path):
        return False
    want = os.path.join(os.path.realpath(ppath), ".agents", "mcp_config.json")
    where = os.path.realpath(path)
    try:
        return sysutil.canonical(where) == sysutil.canonical(want)
    except ValueError:
        return False


def _claimed_mcp_keys(path):
    from plasma import owned
    prev, _ = owned.previous(path, part="agy")
    return {
        c["at"][1] for c in prev
        if c.get("kind") == "key" and len(c.get("at", [])) == 2 and c["at"][0] == "mcpServers"
    }


def write_project_mcp(ctx, prof, sel, registry, secrets, errors):
    """Write/merge `<project>/.agents/mcp_config.json` by exact server key under `mcpServers`, preserving
    foreign server keys (Orca coexistence). Enforces realpath-check, git-ignore-first, fail-closed `${VAR}`
    resolution, and private user-only permissions (0600 / Windows user-only ACL)."""
    from plasma import lib, mcp, owned
    ppath = prof["project_path"]
    if not os.path.isdir(ppath):
        errors.append("agy mcp: project_path does not exist on disk: %s" % ppath)
        return None
    path = project_mcp_path(ppath)
    short = lib.short(path)
    if not _realpath_safe(ppath, path):
        return "   ! agy mcp -> %s NOT written: it resolves to %s" % (short, lib.short(os.path.realpath(path)))
    repo_owned = lib.repo_owns_tracked_files(prof)
    ignored, gi_line = lib.ensure_ignored(ctx.apply, ppath, ".agents/", repo_owned)
    owned.claim_ignore_line(ctx.apply, ppath, ".agents/", gi_line, repo_owned, "agy", "agy")
    if not ignored:
        return "   ! agy mcp -> %s NOT written%s" % (short, gi_line)

    doc = lib.read_owned(path)
    existing_ms = doc.get("mcpServers")
    if existing_ms is not None and not isinstance(existing_ms, dict):
        return "   ! agy mcp -> %s NOT written: mcpServers is not an object" % short
    existing_ms = dict(existing_ms) if isinstance(existing_ms, dict) else {}

    managed = set(registry) | set(sel) | _claimed_mcp_keys(path)
    merged_ms = {k: v for k, v in existing_ms.items() if k not in managed}
    claims = []
    seen = set()
    written_count = 0
    for name in sel:
        if name in seen:
            continue
        seen.add(name)
        regdef = registry.get(name)
        if not isinstance(regdef, dict):
            if regdef is not None:
                errors.append("agy mcp: registry entry '%s' is not an object (%r) -- skipped" % (name, type(regdef).__name__))
            continue
        resolved = _resolve_agy_server(name, regdef, secrets, errors)
        if resolved is None:
            continue
        merged_ms[name] = resolved
        claims.append(owned.claim("key", ["mcpServers", name], resolved, "agy"))
        written_count += 1

    new_doc = dict(doc)
    new_doc["mcpServers"] = merged_ms
    content = lib.dumps(new_doc) + "\n"
    existed = os.path.exists(path)
    changed = not lib.holds(path, content)
    loose = [os.path.basename(p) for p in mcp.loose_files((path, path + ".bak"))]
    msg = "   agy mcp -> %s (%d server(s))%s" % (short, written_count, gi_line)
    if ctx.apply and (changed or loose):
        # No .bak: the file holds resolved secrets, and a copy of it beside it would outlive the file (the guard and the
        # deny rules protect this name, not a `.bak` of it, and `agy off` would leave it behind).
        lib.write_json(path, new_doc, mode=0o600, backup=False, newline=True)
    if ctx.apply:
        owned.record(path, claims, True, part="agy")
    if ctx.apply and (changed or loose):
        if not changed:
            return msg + " (content current, chmod 600 %s)" % ", ".join(loose)
        return msg + (" (updated)" if existed else " (created)")
    if not changed:
        return msg + (" (would chmod 600 %s)" % ", ".join(loose) if loose else " (already current)")
    return msg + (" (would update)" if existed else " (would create)")


def drop_project_mcp(ctx, prof, registry):
    """Remove only plasma-owned server keys from `<project>/.agents/mcp_config.json` when agy is off."""
    from plasma import lib, owned
    ppath = prof.get("project_path") or ""
    if not ppath or not os.path.isdir(ppath):
        return None
    path = project_mcp_path(ppath)
    if not os.path.lexists(path):
        return None
    short = lib.short(path)
    if not _realpath_safe(ppath, path):
        return "   ! agy mcp -> %s NOT changed: it resolves to %s" % (short, lib.short(os.path.realpath(path)))
    bak = path + ".bak"
    bak_gone = ""
    if os.path.isfile(bak) and not os.path.islink(bak):
        # A copy of this file from an earlier plasma, secrets included: it goes with agy.
        if ctx.apply:
            lib.unlink(bak)
        bak_gone = "; %s stale .bak" % ("removed" if ctx.apply else "would remove")
    doc = lib.read_owned(path)
    existing_ms = doc.get("mcpServers")
    if not isinstance(existing_ms, dict):
        return "   agy mcp -> %s (%s)" % (short, bak_gone[2:]) if bak_gone else None
    managed = set(registry) | _claimed_mcp_keys(path)
    kept_ms = {k: v for k, v in existing_ms.items() if k not in managed}
    if len(kept_ms) == len(existing_ms):
        return "   agy mcp -> %s (%s)" % (short, bak_gone[2:]) if bak_gone else None
    removed = len(existing_ms) - len(kept_ms)
    new_doc = dict(doc)
    if kept_ms:
        new_doc["mcpServers"] = kept_ms
    else:
        new_doc.pop("mcpServers", None)
    if ctx.apply:
        if new_doc:
            lib.write_json(path, new_doc, mode=0o600, backup=False, newline=True)
        else:
            lib.unlink(path)
        owned.record(path, [], True, part="agy")
    return "   agy mcp -> %s (%s %d plasma server(s)%s)" % (short, "removed" if ctx.apply else "would remove", removed, bak_gone)


# -------------------------------------------------------------------------------------- 5. Adapter hooks

def sync_project(p):
    from plasma import lib, skills, sync
    if p.errors:
        return []
    out = []
    srv_errors = []
    try:
        line = write_project_mcp(p.ctx, p.prof, p.sel, p.registry, p.secrets, srv_errors)
    except lib.Unreadable as e:
        line = sync._unreadable(e, "nothing written to .agents/mcp_config.json")
    if line:
        out.append(line)
    p.errors.extend(srv_errors)
    out += ["   ! " + e for e in srv_errors]
    if not lib.on("codex"):
        # agy reads <project>/.agents/skills like Codex does; Codex's own step links them when it is on.
        try:
            ms = skills.mirror_for_codex(p.ctx, p.prof)
        except lib.Unreadable as e:
            ms = sync._unreadable(e, "nothing linked under .agents/skills")
        if ms:
            out.append(ms)
    return out


def off_project(p):
    from plasma import lib, sync
    if p.errors:
        return []
    try:
        line = drop_project_mcp(p.ctx, p.prof, p.registry)
    except lib.Unreadable as e:
        line = sync._unreadable(e, ".agents/mcp_config.json left alone")
    return [line] if line else []


def sync_user(ctx):
    out = [sync_skills(ctx), sync_hooks(ctx), sync_deny(ctx)]
    out += list(sync_agy(ctx))
    return out


def off_user(ctx):
    out = []
    for line in (drop_skills(ctx), drop_hooks(ctx), drop_deny(ctx)):
        if line:
            out.append(line)
    out += list(drop_agy(ctx))
    return out


# -------------------------------------------------------------------------------------- 5b. Plugins loaded by agy (apex)

# -------------------------------------------------------------------------------------- Antigravity (agy) apex support

AGY_PART = "agy-apex"
AGY_AGENT_MARKER = "<!-- plasma-managed: agy-apex-agent"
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
    from plasma import sysutil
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
    from plasma import skills, sysutil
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
    plasma wrote: the user's now. `plasma uninstall` names it and leaves it, so a by-construction removal must leave it too. `doc` is the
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
    """Translate a Claude Code agent markdown file (a plugin's `agents/*.md`) into an Antigravity-compatible
    agent markdown file with a YAML `[]string` `tools` list of agy tool names and `inheritCustomizations: true`."""
    with open(src_path, encoding="utf-8", newline="") as fh:
        raw = fh.read()
    meta, body = _parse_frontmatter(raw)
    name = meta.get("name") or os.path.splitext(os.path.basename(src_path))[0]
    desc = meta.get("description") or ("apex %s role" % name)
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
    comment (a marker quoted anywhere else in a file is not plasma's)."""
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



def _agy_listed():
    """The names of the installed plugins whose manifest says `agy` that at least one non-frozen managed project lists."""
    from plasma import plugins
    wanted = {n for p in lib.projects().values() if not p.get("frozen") for n in p.get("plugins") or []}
    return [n for n in plugins.installed() if n in wanted and "agy" in (plugins.load(n)[0] or {}).get("harness", ())]


def _plugin_parent(name):
    """The folder Antigravity scans for plugin `name`: the one holding its link, never the parent of what the link points at (a pinned
    plugin is `plugins/NAME -> .../<sha>`, and `include_only` NAME must be a child of the entry's path)."""
    from plasma import plugins
    return os.path.dirname(os.path.abspath(plugins.folder(name))).replace("\\", "/")


def _agy_targets():
    """(name, the parent folder of its folder) of every installed plugin whose manifest says `agy`, listed by a project or not."""
    from plasma import plugins
    return [(n, _plugin_parent(n)) for n in plugins.installed()
            if "agy" in (plugins.load(n)[0] or {}).get("harness", ())]


def _agy_entry_is_ours(entry, targets, claimed):
    return any(_agy_entry_matches(entry, parent, name, claimed) for name, parent in targets) or _agy_entry_matches(entry, None, None, claimed)


def sync_agy(ctx):
    """Register each plugin whose manifest says `agy` in ~/.gemini/config/plugins.json and write its translated agent files into
    ~/.gemini/config/agents/, when at least one non-frozen project lists it; otherwise remove them."""
    from plasma import plugins
    refused = sorted({n for p in lib.projects().values() if not p.get("frozen") for n, _ in plugins.refused(p)})
    if refused:
        return ["   agy apex -> left as it is: plasma refuses the file of %s" % ", ".join(refused)]
    active = _agy_listed()
    if not active:
        return drop_agy(ctx)
    out = []
    paths = {n: os.path.realpath(plugins.folder(n)) for n in active}
    wants = [{"path": _plugin_parent(n), "include_only": [n]} for n in active]
    pfile = agy_plugins_json()
    pshort = lib.short(pfile)
    pdoc = lib.read_owned(pfile)
    entries = pdoc.get("entries")
    if entries is not None and not isinstance(entries, list):
        out.append("   ! agy apex -> %s: entries is not a list, left alone" % pshort)
    else:
        entries = list(entries) if isinstance(entries, list) else []
        claimed = _agy_claimed_plugin_entries(pfile)
        new_entries, placed = [], set()
        for e in entries:
            hit = next((i for i, w in enumerate(wants) if _agy_entry_matches(e, w["path"], w["include_only"][0], ())), None)
            if hit is None and not _agy_entry_matches(e, None, None, claimed):
                new_entries.append(e)
            elif hit is not None and hit not in placed:
                new_entries.append(wants[hit])
                placed.add(hit)
            elif hit is None and not placed:  # a claimed entry (the plugin moved): the first of them is replaced in place
                new_entries.append(wants[0])
                placed.add(0)
        new_entries += [w for i, w in enumerate(wants) if i not in placed]
        new_pdoc = dict(pdoc, entries=new_entries)
        ptext = lib.dumps(new_pdoc) + "\n"
        existed = os.path.exists(pfile)
        changed = not lib.holds(pfile, ptext)
        if ctx.apply and changed:
            lib.write_json(pfile, new_pdoc, newline=True)
        owned.record(pfile, [owned.claim("item", ["entries", w], w, "agy") for w in wants], ctx.apply, part=AGY_PART)
        state = ("already current" if not changed else
                 (("updated" if existed else "created") if ctx.apply else ("would update" if existed else "would create")))
        out.append("   agy apex plugin -> %s (%s, %s)" % (pshort, ", ".join(active), state))

    # Translate agents from <plugin path>/agents/*.md -> ~/.gemini/config/agents/<name>.md
    dst_dir = agy_agents_dir()
    unsafe = _agy_agents_unsafe()
    if unsafe:
        out.append("   ! agy apex agents -> %s NOT written: %s" % (lib.short(dst_dir), unsafe))
        return out
    wanted_names = set()
    wrote = current = removed = 0
    for plugin_name in active:
        src_dir = os.path.join(paths[plugin_name], "agents")
        if not os.path.isdir(src_dir):
            continue
        for fn in sorted(os.listdir(src_dir)):
            if not fn.endswith(".md"):
                continue
            wanted_names.add(fn)
            src = os.path.join(src_dir, fn)
            dst = os.path.join(dst_dir, fn)
            rendered = translate_agy_agent(src, rel_source="plugins/%s/agents/%s" % (plugin_name, fn))
            if os.path.lexists(dst) and not _is_managed_agy_agent(dst):
                out.append("   ! agy apex agent -> %s is not plasma-managed, left in place" % lib.short(dst))
                continue
            if lib.holds(dst, rendered):
                current += 1
            else:
                wrote += 1
                if ctx.apply:
                    from plasma.lib import write_text  # as the baseline counts it: scripts/dev/posix_baseline.txt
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
        out.append("   agy apex agents -> %s (%s)" % (lib.short(dst_dir), ", ".join(parts)))
    return out


def drop_agy(ctx):
    """Remove plasma's plugin registrations from ~/.gemini/config/plugins.json and plasma-generated agent files
    from ~/.gemini/config/agents/, leaving foreign entries and foreign agent files untouched."""
    out = []
    targets = _agy_targets()
    pfile = agy_plugins_json()
    if os.path.exists(pfile):
        pshort = lib.short(pfile)
        pdoc = lib.read_owned(pfile)
        entries = pdoc.get("entries")
        if isinstance(entries, list):
            claimed = _agy_claimed_plugin_entries(pfile)
            kept = [e for e in entries if not _agy_entry_is_ours(e, targets, claimed)]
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
                out.append("   agy apex plugin -> %s (%s)" % (pshort, "removed" if ctx.apply else "would remove"))

    dst_dir = agy_agents_dir()
    unsafe = _agy_agents_unsafe()
    if unsafe and os.path.lexists(dst_dir):
        out.append("   ! agy apex agents -> %s left alone: %s" % (lib.short(dst_dir), unsafe))
    elif os.path.isdir(dst_dir):
        managed = [os.path.join(dst_dir, fn) for fn in sorted(os.listdir(dst_dir))
                   if fn.endswith(".md") and _is_managed_agy_agent(os.path.join(dst_dir, fn))]
        for p in managed:
            if ctx.apply:
                lib.unlink(p)
                owned.record(p, [], True, part=AGY_PART)
        if managed:
            out.append("   agy apex agents -> %s (%s %d file(s))" % (
                lib.short(dst_dir), "removed" if ctx.apply else "would remove", len(managed)))
    return out


def uninstall_agy(run, scope):
    """Remove plasma's agy plugin entries and plasma-generated agent files during uninstall."""
    n = 0
    if not scope.has("whole", "agy"):
        return n
    targets = _agy_targets()
    pfile = agy_plugins_json()
    try:
        pdoc = run.json(pfile)
    except lib.Unreadable as e:
        run.fail("%s could not be read (%s)" % (lib.short(pfile), e.reason))
        pdoc = None
    if isinstance(pdoc, dict) and isinstance(pdoc.get("entries"), list):
        claimed = _agy_claimed_plugin_entries(pfile)
        kept = [e for e in pdoc["entries"] if not _agy_entry_is_ours(e, targets, claimed)]
        if len(kept) != len(pdoc["entries"]):
            if kept:
                pdoc["entries"] = kept
            else:
                pdoc.pop("entries", None)
            run.say("   %s -> %s apex plugin entry" % (lib.short(pfile), run.verb("remove")))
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
            run.say("   %s -> %s %d plasma agent file(s)" % (lib.short(dst_dir), run.verb("remove"), len(new)))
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
    """Doctor `agy apex` row: SKIP when agy off or no project lists a plugin that agy loads; PASS when each is registered in
    plugins.json and all translated agents are valid (naming the tool-restriction gap); FAIL otherwise."""
    from plasma import plugins
    if not lib.on("agy"):
        return lib.Result("SKIP", "agy apex", lib.NOT_ARMED + "agy is off in config/plasma.json")
    active = _agy_listed()
    if not active:
        return lib.Result("SKIP", "agy apex", lib.NOT_ARMED + "no project lists a plugin that agy loads")
    pfile = agy_plugins_json()
    pdoc, pe = lib.json_or_error(pfile)
    dst_dir = agy_agents_dir()
    problems, roles_n = [], 0
    for plugin_name in active:
        plugin_path = os.path.realpath(plugins.folder(plugin_name))
        manifest = os.path.join(plugin_path, ".antigravity-plugin", "plugin.json")
        mdoc, me = lib.json_or_error(manifest)
        if me is not None or not isinstance(mdoc, dict) or not mdoc.get("name"):
            return lib.Result("FAIL", "agy apex", "%s is missing or invalid" % lib.short(manifest))
        if pe is not None or not isinstance(pdoc, dict) or not isinstance(pdoc.get("entries"), list):
            return lib.Result("FAIL", "agy apex", "%s does not register %s" % (lib.short(pfile), plugin_name))
        parent_dir = _plugin_parent(plugin_name)
        if not any(_agy_entry_matches(e, parent_dir, plugin_name, ()) for e in pdoc["entries"]):
            return lib.Result("FAIL", "agy apex", "%s lacks entry for %s (%s)" % (lib.short(pfile), plugin_name, parent_dir))
        src_dir = os.path.join(plugin_path, "agents")
        src_roles = sorted(fn[:-3] for fn in os.listdir(src_dir) if fn.endswith(".md")) if os.path.isdir(src_dir) else []
        roles_n += len(src_roles)
        for role in src_roles:
            dst = os.path.join(dst_dir, role + ".md")
            if not os.path.isfile(dst):
                problems.append("%s missing" % role)
            else:
                err = _valid_agy_agent_file(dst)
                if err:
                    problems.append("%s %s" % (role, err))
    if problems:
        return lib.Result("FAIL", "agy apex", "translated agy agents incomplete/invalid in %s: %s" % (
            lib.short(dst_dir), "; ".join(problems)))
    return lib.Result(
        "PASS",
        "agy apex",
        "%s registered in %s with %d translated agent role(s) (tool-restriction gap: %s cannot be individually restricted in agy)"
        % (", ".join(active), lib.short(pfile), roles_n, ", ".join(AGY_UNMAPPABLE_TOOLS)),
    )


# -------------------------------------------------------------------------------------- 6. Doctor rows

def _probe_hook_command(command, timeout=HOOK_TIMEOUT, secret=None):
    """Execute `command` once with an agy `PreToolUse` `read_file` payload: of a benign file (the hook must allow it) or, with
    `secret` (a path), of that secrets path (the hook must deny it). Returns None on PASS or reason on FAIL."""
    with tempfile.TemporaryDirectory(prefix="plasma-agy-hook-probe-") as tmp:
        target = secret or os.path.join(tmp, "README.md")
        payload = json.dumps({
            "conversationId": "plasma-doctor-probe",
            "workspacePaths": [tmp],
            "cwd": tmp,
            "hookEventName": "PreToolUse",
            "toolCall": {"id": "probe-1", "name": "read_file", "args": {"Path": target}},
        })
        try:
            r = subprocess.run(
                command,
                shell=True,
                input=payload,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return "hook command timed out after %d s" % timeout
        except OSError as e:
            return "hook command could not run (%s)" % e
        if r.returncode != 0:
            err = (r.stderr or r.stdout or "").strip().splitlines()
            return "hook exited %d%s" % (r.returncode, (": " + err[-1][:160]) if err else "")
        try:
            out = json.loads(r.stdout)
        except ValueError as e:
            return "hook printed invalid JSON (%s): %r" % (e, r.stdout.strip()[:120])
        want = "deny" if secret else "allow"
        if not isinstance(out, dict) or out.get("decision") != want:
            if secret:
                return "hook ALLOWED a read of the secrets path %s (got %r): agy would read the secret" % (secret, out)
            return "hook did not allow benign probe (got %r)" % (out,)
        return None


def _canary_secret():
    """A file that does not exist under a `credentials/` folder the guard protects: the machine folder's when it exists, else the
    checkout's (never read: the hook only sees the path). Native form, as secret_deny_rules renders it."""
    from plasma import lib, sysutil
    base = os.path.join(lib.MACHINE, "credentials")
    if not os.path.isdir(base):
        base = os.path.join(os.path.realpath(lib.ROOT), "credentials")
    path = base.replace("\\", "/")
    if sysutil.WINDOWS and len(path) >= 2 and path[1] == ":":
        path = path[0].upper() + path[1:]
    return path + "/plasma-doctor-canary.json"


def hooks_row():
    """Doctor `agy hooks` row: SKIP when agy off; FAILS when plasma's PreToolUse entry is missing or is not the matcher and
    command plasma renders, or when that command exits non-zero, prints invalid JSON, does not allow a benign `read_file`, or does
    not deny a `read_file` of a secrets path (the canary: a hook that always allows must not pass)."""
    from plasma import lib
    if not lib.on("agy"):
        return lib.Result("SKIP", "agy hooks", lib.NOT_ARMED + "agy is off in config/plasma.json")
    path = hooks_json_path()
    short = lib.short(path)
    doc, e = lib.json_or_error(path)
    if e is not None:
        return lib.Result("FAIL", "agy hooks", "%s cannot be read (%s)" % (short, e))
    spec = doc.get(HOOK_NAME) if isinstance(doc, dict) else None
    pre = spec.get("PreToolUse") if isinstance(spec, dict) else None
    cmds = [
        h.get("command")
        for g in (pre if isinstance(pre, list) else [])
        if isinstance(g, dict)
        for h in (g.get("hooks") if isinstance(g.get("hooks"), list) else [])
        if isinstance(h, dict) and isinstance(h.get("command"), str) and h["command"].strip()
    ]
    if not cmds:
        return lib.Result("FAIL", "agy hooks", "%s lacks %s PreToolUse hook command" % (short, HOOK_NAME))
    want = _hook_spec()
    if spec != want:
        # The whole value must be plasma's: agy kills a hook at its `timeout` and then lets the call through, so a shorter one passes
        # both probes and guards nothing; a changed type, event or group is no more plasma's.
        want_cmd = want["PreToolUse"][0]["hooks"][0]["command"]
        try:
            swapped = json.loads(json.dumps(spec))
            got_cmd = swapped["PreToolUse"][0]["hooks"][0]["command"]
            swapped["PreToolUse"][0]["hooks"][0]["command"] = want_cmd
            only_cmd = swapped == want
        except (KeyError, IndexError, TypeError):
            got_cmd, only_cmd = None, False
        why = ("only the command differs: its interpreter or the checkout root is not this one's (plasma doctor run from another "
               "checkout or another python than the one that wrote it?); got %r, want %r" % (got_cmd, want_cmd)
               if only_cmd else
               "got %s, want %s" % (json.dumps(spec, sort_keys=True)[:300], json.dumps(want, sort_keys=True)[:300]))
        return lib.Result("FAIL", "agy hooks", "%s %s is not the entry plasma renders (%s): plasma sync --apply --all" % (short, HOOK_NAME, why))
    why = _probe_hook_command(cmds[0])
    if why:
        return lib.Result("FAIL", "agy hooks", "%s %s failed smoke test: %s" % (short, HOOK_NAME, why))
    secret = _canary_secret()
    why = _probe_hook_command(cmds[0], secret=secret)
    if why:
        return lib.Result("FAIL", "agy hooks", "%s %s failed deny canary: %s; fix the hook's command, or plasma sync --apply --all"
                          % (short, HOOK_NAME, why))
    return lib.Result("PASS", "agy hooks", "%s %s is plasma's entry (matcher %s): allowed a benign read_file and denied the "
                      "secrets canary %s" % (short, HOOK_NAME, want["PreToolUse"][0]["matcher"], lib.short(secret)))


def deny_row():
    """Doctor `agy deny` row: SKIP when agy off; checks all secret_deny_rules() are present in
    ~/.gemini/antigravity-cli/settings.json."""
    from plasma import lib
    if not lib.on("agy"):
        return lib.Result("SKIP", "agy deny", lib.NOT_ARMED + "agy is off in config/plasma.json")
    path = cli_settings_path()
    short = lib.short(path)
    doc, e = lib.json_or_error(path)
    if e is not None:
        return lib.Result("FAIL", "agy deny", "%s cannot be read (%s)" % (short, e))
    perms = doc.get("permissions") if isinstance(doc, dict) else None
    deny = perms.get("deny") if isinstance(perms, dict) else None
    if not isinstance(deny, list):
        return lib.Result("FAIL", "agy deny", "%s has no permissions.deny list" % short)
    expected = secret_deny_rules()
    missing = [r for r in expected if r not in deny]
    gaps = secret_deny_gaps()
    checked = secret_deny_checked()
    if not checked:
        return lib.Result("FAIL", "agy deny", "hooks.secret_deny holds no rule, so nothing was checked for secret stores agy cannot render")
    if missing or gaps:
        parts = []
        if missing:
            parts.append("%s is missing %d of %d native deny rule(s) (first: %s)" % (short, len(missing), len(expected), missing[0]))
        if gaps:  # a FAIL, not a WARN: the store is unprotected in Antigravity until a path rule or the secret_deny entry is changed
            parts.append("%d secret_deny rule(s) agy cannot render (its deny has no globs), so these stores are open to it: %s; name "
                         "the file in secret_deny_rules() or take the glob off hooks.secret_deny" % (len(gaps), ", ".join(gaps)))
        return lib.Result("FAIL", "agy deny", "; ".join(parts))
    return lib.Result("PASS", "agy deny", "all %d native read_file deny rules present in %s, checked %d secret_deny rule(s), none unrendered"
                      % (len(expected), short, checked))


def skill_gaps_row():
    """The `agy skill gaps` doctor row: projects whose `common_opt_out` (on a common skill) or `common_exclude` cannot be enforced in
    Antigravity, which has no per-project hiding of a global skill (skills.skill_trim_gaps)."""
    from plasma import lib, skills
    if not lib.on("agy"):
        return lib.Result("SKIP", "agy skill gaps", lib.NOT_ARMED + "agy is off in config/plasma.json")
    gaps = skills.skill_trim_gaps()
    parts = []
    if gaps["common_opt_out"]:
        parts.append("common_opt_out: " + ", ".join("%s (%s)" % (fn, ", ".join(ns)) for fn, ns in gaps["common_opt_out"].items()))
    if gaps["common_exclude"]:
        parts.append("common_exclude: " + ", ".join(gaps["common_exclude"]))
    if parts:
        return lib.Result("SKIP", "agy skill gaps", "%s%s -- %s" % (lib.NOT_ARMED, CAPABILITIES["skills"], "; ".join(parts)))
    return lib.Result("PASS", "agy skill gaps", "no project uses common_opt_out (on common_skills) or common_exclude")


def doctor_rows():
    return [
        ("agy hooks", hooks_row, "plasma sync --apply --all"),
        ("agy deny", deny_row, "plasma sync --apply --all"),
        ("agy apex", agy_row, "plasma sync --apply --all"),
        ("agy skill gaps", skill_gaps_row, ""),
    ]


# -------------------------------------------------------------------------------------- 7. Uninstall

def uninstall(run, scope):
    """Take out plasma's by-construction Antigravity items in `scope`: skills.json entry, hooks.json entry,
    settings.json deny rules, per-project .agents/mcp_config.json registry keys, and framework apex entries."""
    from plasma import lib, mcp, owned
    n = 0
    if scope.has("whole", "agy"):
        # 1. skills.json
        sp = skills_json_path()
        try:
            sdoc = run.json(sp)
        except lib.Unreadable as e:
            run.fail("%s could not be read (%s)" % (lib.short(sp), e.reason))
            sdoc = None
        if isinstance(sdoc, dict) and isinstance(sdoc.get("entries"), list):
            owned_paths = [_plasma_skills_path()] + _claimed_entry_paths(sp)
            kept = [e for e in sdoc["entries"] if not (isinstance(e, dict) and any(_same_path(e.get("path", ""), p) for p in owned_paths))]
            if len(kept) != len(sdoc["entries"]):
                if kept:
                    sdoc["entries"] = kept
                else:
                    sdoc.pop("entries", None)
                run.say("   %s -> %s plasma skills entry" % (lib.short(sp), run.verb("remove")))
                n += 1

        # 2. hooks.json
        hp = hooks_json_path()
        try:
            hdoc = run.json(hp)
        except lib.Unreadable as e:
            run.fail("%s could not be read (%s)" % (lib.short(hp), e.reason))
            hdoc = None
        if isinstance(hdoc, dict) and HOOK_NAME in hdoc and not agy_claim_edited(hp, "agy", [HOOK_NAME], hdoc):
            del hdoc[HOOK_NAME]
            run.say("   %s -> %s %s" % (lib.short(hp), run.verb("remove"), HOOK_NAME))
            n += 1

        # 3. ~/.gemini/antigravity-cli/settings.json deny rules
        dp = cli_settings_path()
        try:
            ddoc = run.json(dp)
        except lib.Unreadable as e:
            run.fail("%s could not be read (%s)" % (lib.short(dp), e.reason))
            ddoc = None
        if isinstance(ddoc, dict) and isinstance(ddoc.get("permissions"), dict) and isinstance(ddoc["permissions"].get("deny"), list):
            prev_claims, _ = owned.previous(dp, part="agy")
            ours = set(secret_deny_rules()) | {
                c["at"][2] for c in prev_claims
                if c["kind"] == "item" and len(c["at"]) == 3 and c["at"][:2] == ["permissions", "deny"]}
            before = ddoc["permissions"]["deny"]
            kept = [r for r in before if r not in ours]
            if len(kept) != len(before):
                if kept:
                    ddoc["permissions"]["deny"] = kept
                else:
                    ddoc["permissions"].pop("deny", None)
                    if not ddoc["permissions"]:
                        ddoc.pop("permissions", None)
                run.say("   %s -> %s %d deny rule(s)" % (lib.short(dp), run.verb("remove"), len(before) - len(kept)))
                n += len(before) - len(kept)

        # 4. apex plugins.json + translated agents
        n += uninstall_agy(run, scope)

    # 5. Per-project .agents/mcp_config.json
    if scope.has("whole", "agy", "project"):
        reg_doc = lib.read_json(os.path.join(lib.STACK, "config", "mcp-registry.json"), quiet=True)
        reg_keys = set(reg_doc.get("servers", {})) if isinstance(reg_doc, dict) and isinstance(reg_doc.get("servers"), dict) else set()
        for pp in scope.ppaths:
            mp = project_mcp_path(pp)
            if not os.path.lexists(mp) or not _realpath_safe(pp, mp):
                continue
            try:
                mdoc = run.json(mp)
            except lib.Unreadable as e:
                run.fail("%s could not be read (%s)" % (lib.short(mp), e.reason))
                continue
            if isinstance(mdoc, dict) and isinstance(mdoc.get("mcpServers"), dict):
                managed = reg_keys | _claimed_mcp_keys(mp)
                # A server the claims step named "was edited, left in place" is the user's now.
                gone = [k for k in list(mdoc["mcpServers"]) if k in managed
                        and not agy_claim_edited(mp, "agy", ["mcpServers", k], mdoc)]
                for k in gone:
                    del mdoc["mcpServers"][k]
                if gone:
                    if not mdoc["mcpServers"]:
                        mdoc.pop("mcpServers", None)
                    run.say("   %s -> %s %d server(s)" % (lib.short(mp), run.verb("remove"), len(gone)))
                    n += len(gone)
    return n


# -------------------------------------------------------------------------------------- 8. --guard-hook CLI shim

def _denial(parsed):
    """The reason when a guard's JSON answer is a deny (`decision` deny or block, or Claude's
    `hookSpecificOutput.permissionDecision` deny), else None."""
    if not isinstance(parsed, dict):
        return None
    decision = parsed.get("decision")
    if isinstance(decision, str) and decision.lower() in ("deny", "block"):
        return str(parsed.get("reason") or "plasma guard denied the call")
    out = parsed.get("hookSpecificOutput")
    if isinstance(out, dict) and str(out.get("permissionDecision", "")).lower() == "deny":
        return str(out.get("permissionDecisionReason") or parsed.get("reason") or "plasma guard denied the call")
    return None


def _say(decision, reason=None):
    body = {"decision": decision}
    if reason is not None:
        body["reason"] = reason
    sys.stdout.write(json.dumps(body) + "\n")
    sys.stdout.flush()
    return 0


def _guard_hook_core():
    raw = sys.stdin.buffer.read()
    guard = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                         "hooks", "guard_tool_use.py")
    if not os.path.isfile(guard):
        return _say("deny", "plasma guard missing: %s" % guard)
    # Shorter than the hook's own timeout: agy 1.5.25 kills a hook at HOOK_TIMEOUT and then lets the call through.
    inner = max(1, HOOK_TIMEOUT - 5)
    try:
        r = subprocess.run([sys.executable, "-P", guard], input=raw, capture_output=True, timeout=inner)
    except Exception as e:
        return _say("deny", "plasma guard failed to run: %s" % e)
    out_text = r.stdout.decode("utf-8", "replace").strip()
    try:
        parsed = json.loads(out_text)
    except ValueError:
        parsed = None
    if r.returncode == 0:
        reason = _denial(parsed)
        return _say("deny", reason) if reason is not None else _say("allow")
    if isinstance(parsed, dict) and parsed.get("decision") == "deny":
        sys.stdout.write(json.dumps(parsed) + "\n")
        sys.stdout.flush()
        return 0
    reason = r.stderr.decode("utf-8", "replace").strip() or ("plasma guard blocked call (exit %d)" % r.returncode)
    return _say("deny", reason)


def run_guard_hook():
    """Wrap `hooks/guard_tool_use.py` for `agy 1.5.25` PreToolUse hooks. agy fails OPEN on any non-zero exit and when it
    kills a slow hook, so this always exits 0: `{"decision": "allow"}` only when the guard exited 0 and denied nothing, and
    `{"decision": "deny", "reason": ...}` for a guard deny, a guard that hangs or crashes, and any failure of this shim itself."""
    try:
        return _guard_hook_core()
    except BaseException as e:  # fail closed: a crash before or around the guard is a deny, never an allow
        try:
            return _say("deny", "plasma guard shim crashed: %s: %s" % (type(e).__name__, e))
        except BaseException:
            return 0


def _crash_hook(*_args):
    try:
        _say("deny", "plasma guard shim crashed")
    finally:
        os._exit(0)


if __name__ == "__main__":
    if sys.argv[1:] == ["--guard-hook"]:
        sys.excepthook = _crash_hook
        sys.exit(run_guard_hook())
    sys.stderr.write("usage: agy.py --guard-hook\n")
    sys.exit(2)
