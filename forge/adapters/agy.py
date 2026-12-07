"""Antigravity CLI (`agy`), an optional harness (integrations.agy).

When enabled in config/forge.json (`integrations.agy: true`), forge configures:
  * ~/.gemini/config/skills.json           forge's skills/ directory with `include_only` from
                                           skill_keep.common_skills (preserving foreign entries)
  * ~/.gemini/config/hooks.json            forge's PreToolUse guard hook (`forge-guard`), preserving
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
    ~/.gemini/config/agents/*.md           (delegated to forge/framework.py when any project has framework: true)

When `integrations.agy` is off, forge writes nothing in a clean environment (keeping default Linux dry-runs
byte-identical) and removes only forge-owned entries/files if previously written.

Can also be invoked as a CLI shim (`python "<forge>/forge/adapters/agy.py" --guard-hook`) from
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

TITLE = "Antigravity"
OPTIONAL = True
TOOL = "agy"
ORDER = 20
CAPABILITIES = {
    "skills": (
        "global ~/.gemini/config/skills.json with include_only from common_skills "
        "(common_opt_out and common_exclude do not apply to Antigravity; "
        "agy-symlinks unproven on Windows without Developer Mode, junctions ignored; "
        "a project's own skills and extras are linked into <project>/.agents/skills when Codex is off)"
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
        "fwx roles translated to ~/.gemini/config/agents/ "
        "(Grep, Glob, WebFetch, and Skill cannot be individually restricted in agy)"
    ),
}

HOOK_NAME = "forge-guard"
HOOK_TIMEOUT = 20
_VAR_RE = re.compile(r"\$\{(\w+)\}")


def detect():
    from forge import lib
    found = shutil.which(TOOL)
    return lib.Result("PASS" if found else "SKIP", "agy", found or "not on PATH: Antigravity's config stays off")


def skills_json_path():
    from forge import lib
    return os.path.join(lib.HOME, ".gemini", "config", "skills.json")


def hooks_json_path():
    from forge import lib
    return os.path.join(lib.HOME, ".gemini", "config", "hooks.json")


def cli_settings_path():
    from forge import lib
    return os.path.join(lib.HOME, ".gemini", "antigravity-cli", "settings.json")


def project_mcp_path(ppath):
    return os.path.join(ppath, ".agents", "mcp_config.json")


def _norm_slash(path):
    return path.replace("\\", "/")


def _same_path(a, b):
    from forge import sysutil
    if not isinstance(a, str) or not isinstance(b, str) or not a or not b:
        return False
    try:
        return sysutil.same(a, b)
    except ValueError:
        return _norm_slash(a).rstrip("/").lower() == _norm_slash(b).rstrip("/").lower()


# -------------------------------------------------------------------------------------- 1. Global skills.json

def _common_skills():
    from forge import lib
    sk = lib.settings().get("skill_keep")
    raw = sk.get("common_skills") if isinstance(sk, dict) else []
    if not isinstance(raw, list):
        return []
    return list(dict.fromkeys(s for s in raw if isinstance(s, str) and s.strip()))


def _forge_skills_path():
    from forge import lib
    return _norm_slash(os.path.realpath(os.path.join(lib.ROOT, "skills")))


def _claimed_entry_paths(path):
    from forge import owned
    prev, _ = owned.previous(path, part="agy")
    out = []
    for c in prev:
        if c.get("kind") == "item" and len(c.get("at", [])) == 2 and c["at"][0] == "entries":
            item = c["at"][1]
            if isinstance(item, dict) and isinstance(item.get("path"), str):
                out.append(item["path"])
    return out


def sync_skills(ctx):
    """Write/merge forge's skills/ entry with `include_only` into ~/.gemini/config/skills.json."""
    from forge import lib, owned
    path = skills_json_path()
    short = lib.short(path)
    doc = lib.read_owned(path)
    entries = doc.get("entries")
    if entries is not None and not isinstance(entries, list):
        return "   ! agy skills -> %s: entries is not a list, left alone" % short
    entries = list(entries) if isinstance(entries, list) else []
    target = _forge_skills_path()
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
    """Remove only forge's skills/ entry from ~/.gemini/config/skills.json when agy is off."""
    from forge import lib, owned
    path = skills_json_path()
    if not os.path.exists(path):
        return None
    short = lib.short(path)
    doc = lib.read_owned(path)
    entries = doc.get("entries")
    if not isinstance(entries, list):
        return None
    owned_paths = [_forge_skills_path()] + _claimed_entry_paths(path)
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
    return "   agy skills -> %s (%s forge entry)" % (short, "removed" if ctx.apply else "would remove")


# -------------------------------------------------------------------------------------- 2. Global hooks.json

def guard_hook_command(root=None, python_exe=None):
    """Quoted shell command for agy's PreToolUse guard hook (`"<python>" "<root>/forge/adapters/agy.py" --guard-hook`).
    Quotes both interpreter and script path with forward slashes so spaced paths work in both `cmd /c` and `sh -c`."""
    from forge import lib, sysutil
    base = lib.ROOT if root is None else root
    interp = sysutil.interpreter() if python_exe is None else python_exe
    script = os.path.join(base, "forge", "adapters", "agy.py")
    return '"%s" "%s" --guard-hook' % (_norm_slash(interp), _norm_slash(script))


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
    """Write/merge forge's PreToolUse guard hook into ~/.gemini/config/hooks.json, preserving foreign hooks."""
    from forge import lib, owned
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
    """Remove only forge's hook entry from ~/.gemini/config/hooks.json when agy is off."""
    from forge import lib, owned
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


def secret_deny_rules(root=None, home=None, windows=None):
    """Native `read_file(<path>)` deny rules for `~/.gemini/antigravity-cli/settings.json`.
    Pure when `root`, `home`, `windows` are supplied. NEVER emits trailing `/**` or `*` globs, and ALWAYS
    keeps the native drive letter on Windows (`read_file(C:/...)`, never `/Users/...` or `//c/...`)."""
    from forge import hooks, lib, sysutil
    win = sysutil.WINDOWS if windows is None else windows
    checkout = lib.ROOT if root is None else root
    if root is None:
        checkout = os.path.realpath(checkout)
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
        home_norm + "/.hindsight/coding-agent.json",
        home_norm + "/.hindsight/control.token",
        home_norm + "/.hindsight/profiles/coding-agent.env",
        # The plaintext MCP configs agy reads: the global one, and (workspace-relative, as agy resolves them against the
        # workspace it runs in) the project's own, `.mcp.json` and `.codex/config.toml`.
        home_norm + "/.gemini/config/mcp_config.json",
        ".mcp.json",
        ".codex/config.toml",
        ".agents/mcp_config.json",
    ]
    for rule in hooks.secret_deny(checkout, windows=win):
        if not (rule.startswith("Read(") and rule.endswith(")")):
            continue
        body = rule[5:-1]
        if body.startswith("//**/"):
            continue
        if body.endswith("/**"):
            body = body[:-3]
        if "*" in body:
            continue
        resolved = _native_path(body, home_norm, win)
        if resolved and "*" not in resolved:
            paths.append(resolved)
    return ["read_file(%s)" % p for p in dict.fromkeys(paths)]


def sync_deny(ctx):
    """Merge forge's native `read_file(...)` deny rules into ~/.gemini/antigravity-cli/settings.json."""
    from forge import lib, owned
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
    """Remove only forge-owned deny rules from ~/.gemini/antigravity-cli/settings.json when agy is off."""
    from forge import lib, owned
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
    from forge import lib  # `~` and `<ROOT>` in the program and its arguments, as mcp.resolved_server expands them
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
    from forge import mcp
    d = mcp.windows_form(d)
    return d


def _realpath_safe(ppath, path):
    """True when neither `.agents` nor `mcp_config.json` is a symlink/junction resolving outside `ppath`."""
    from forge import skills, sysutil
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
    from forge import owned
    prev, _ = owned.previous(path, part="agy")
    return {
        c["at"][1] for c in prev
        if c.get("kind") == "key" and len(c.get("at", [])) == 2 and c["at"][0] == "mcpServers"
    }


def write_project_mcp(ctx, prof, sel, registry, secrets, errors):
    """Write/merge `<project>/.agents/mcp_config.json` by exact server key under `mcpServers`, preserving
    foreign server keys (Orca coexistence). Enforces realpath-check, git-ignore-first, fail-closed `${VAR}`
    resolution, and private user-only permissions (0600 / Windows user-only ACL)."""
    from forge import lib, mcp, owned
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
    """Remove only forge-owned server keys from `<project>/.agents/mcp_config.json` when agy is off."""
    from forge import lib, owned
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
        # A copy of this file from an earlier forge, secrets included: it goes with agy.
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
    return "   agy mcp -> %s (%s %d forge server(s)%s)" % (short, "removed" if ctx.apply else "would remove", removed, bak_gone)


# -------------------------------------------------------------------------------------- 5. Adapter hooks

def sync_project(p):
    from forge import lib, skills, sync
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
    from forge import lib, sync
    if p.errors:
        return []
    try:
        line = drop_project_mcp(p.ctx, p.prof, p.registry)
    except lib.Unreadable as e:
        line = sync._unreadable(e, ".agents/mcp_config.json left alone")
    return [line] if line else []


def sync_user(ctx):
    from forge import framework
    out = [sync_skills(ctx), sync_hooks(ctx), sync_deny(ctx)]
    out += list(framework.sync_agy(ctx))
    return out


def off_user(ctx):
    from forge import framework
    out = []
    for line in (drop_skills(ctx), drop_hooks(ctx), drop_deny(ctx)):
        if line:
            out.append(line)
    out += list(framework.drop_agy(ctx))
    return out


# -------------------------------------------------------------------------------------- 6. Doctor rows

def _probe_hook_command(command, timeout=HOOK_TIMEOUT):
    """Execute `command` once with a benign agy `PreToolUse` allow payload. Returns None on PASS or reason on FAIL."""
    with tempfile.TemporaryDirectory(prefix="forge-agy-hook-probe-") as tmp:
        safe = os.path.join(tmp, "README.md")
        payload = json.dumps({
            "conversationId": "forge-doctor-probe",
            "workspacePaths": [tmp],
            "cwd": tmp,
            "hookEventName": "PreToolUse",
            "toolCall": {"id": "probe-1", "name": "read_file", "args": {"Path": safe}},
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
        if not isinstance(out, dict) or out.get("decision") != "allow":
            return "hook did not allow benign probe (got %r)" % (out,)
        return None


def hooks_row():
    """Doctor `agy hooks` row: SKIP when agy off; executes rendered hook command once with a benign allow
    payload and FAILS if missing, unreadable, interpreter missing, non-zero exit, or invalid JSON."""
    from forge import lib
    if not lib.on("agy"):
        return lib.Result("SKIP", "agy hooks", lib.NOT_ARMED + "agy is off in config/forge.json")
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
    why = _probe_hook_command(cmds[0])
    if why:
        return lib.Result("FAIL", "agy hooks", "%s %s failed smoke test: %s" % (short, HOOK_NAME, why))
    return lib.Result("PASS", "agy hooks", "%s %s smoke test allowed benign probe cleanly" % (short, HOOK_NAME))


def deny_row():
    """Doctor `agy deny` row: SKIP when agy off; checks all secret_deny_rules() are present in
    ~/.gemini/antigravity-cli/settings.json."""
    from forge import lib
    if not lib.on("agy"):
        return lib.Result("SKIP", "agy deny", lib.NOT_ARMED + "agy is off in config/forge.json")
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
    if missing:
        return lib.Result(
            "FAIL",
            "agy deny",
            "%s is missing %d of %d native deny rule(s) (first: %s)" % (short, len(missing), len(expected), missing[0]),
        )
    return lib.Result("PASS", "agy deny", "all %d native read_file deny rules present in %s" % (len(expected), short))


def skill_gaps_row():
    """The `agy skill gaps` doctor row: projects whose `common_opt_out` (on a common skill) or `common_exclude` cannot be enforced in
    Antigravity, which has no per-project hiding of a global skill (skills.skill_trim_gaps)."""
    from forge import lib, skills
    if not lib.on("agy"):
        return lib.Result("SKIP", "agy skill gaps", lib.NOT_ARMED + "agy is off in config/forge.json")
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
    from forge import framework
    return [
        ("agy hooks", hooks_row, "forge sync --apply --all"),
        ("agy deny", deny_row, "forge sync --apply --all"),
        ("agy fwx", framework.agy_row, "forge sync --apply --all"),
        ("agy skill gaps", skill_gaps_row, ""),
    ]


# -------------------------------------------------------------------------------------- 7. Uninstall

def uninstall(run, scope):
    """Take out forge's by-construction Antigravity items in `scope`: skills.json entry, hooks.json entry,
    settings.json deny rules, per-project .agents/mcp_config.json registry keys, and framework fwx entries."""
    from forge import framework, lib, mcp, owned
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
            owned_paths = [_forge_skills_path()] + _claimed_entry_paths(sp)
            kept = [e for e in sdoc["entries"] if not (isinstance(e, dict) and any(_same_path(e.get("path", ""), p) for p in owned_paths))]
            if len(kept) != len(sdoc["entries"]):
                if kept:
                    sdoc["entries"] = kept
                else:
                    sdoc.pop("entries", None)
                run.say("   %s -> %s forge skills entry" % (lib.short(sp), run.verb("remove")))
                n += 1

        # 2. hooks.json
        hp = hooks_json_path()
        try:
            hdoc = run.json(hp)
        except lib.Unreadable as e:
            run.fail("%s could not be read (%s)" % (lib.short(hp), e.reason))
            hdoc = None
        if isinstance(hdoc, dict) and HOOK_NAME in hdoc and not framework.agy_claim_edited(hp, "agy", [HOOK_NAME], hdoc):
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

        # 4. fwx plugins.json + translated agents
        n += framework.uninstall_agy(run, scope)

    # 5. Per-project .agents/mcp_config.json
    if scope.has("whole", "agy", "project"):
        reg_doc = lib.read_json(os.path.join(lib.ROOT, "config", "mcp-registry.json"), quiet=True)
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
                        and not framework.agy_claim_edited(mp, "agy", ["mcpServers", k], mdoc)]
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
        return str(parsed.get("reason") or "forge guard denied the call")
    out = parsed.get("hookSpecificOutput")
    if isinstance(out, dict) and str(out.get("permissionDecision", "")).lower() == "deny":
        return str(out.get("permissionDecisionReason") or parsed.get("reason") or "forge guard denied the call")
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
        return _say("deny", "forge guard missing: %s" % guard)
    # Shorter than the hook's own timeout: agy 1.5.25 kills a hook at HOOK_TIMEOUT and then lets the call through.
    inner = max(1, HOOK_TIMEOUT - 5)
    try:
        r = subprocess.run([sys.executable, guard], input=raw, capture_output=True, timeout=inner)
    except Exception as e:
        return _say("deny", "forge guard failed to run: %s" % e)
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
    reason = r.stderr.decode("utf-8", "replace").strip() or ("forge guard blocked call (exit %d)" % r.returncode)
    return _say("deny", reason)


def run_guard_hook():
    """Wrap `hooks/guard_tool_use.py` for `agy 1.5.25` PreToolUse hooks. agy fails OPEN on any non-zero exit and when it
    kills a slow hook, so this always exits 0: `{"decision": "allow"}` only when the guard exited 0 and denied nothing, and
    `{"decision": "deny", "reason": ...}` for a guard deny, a guard that hangs or crashes, and any failure of this shim itself."""
    try:
        return _guard_hook_core()
    except BaseException as e:  # fail closed: a crash before or around the guard is a deny, never an allow
        try:
            return _say("deny", "forge guard shim crashed: %s: %s" % (type(e).__name__, e))
        except BaseException:
            return 0


def _crash_hook(*_args):
    try:
        _say("deny", "forge guard shim crashed")
    finally:
        os._exit(0)


if __name__ == "__main__":
    if sys.argv[1:] == ["--guard-hook"]:
        sys.excepthook = _crash_hook
        sys.exit(run_guard_hook())
    sys.stderr.write("usage: agy.py --guard-hook\n")
    sys.exit(2)
