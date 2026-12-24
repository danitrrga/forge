"""MCP servers: the registry's definitions with their secrets resolved, as each project receives
them in ~/.claude.json (ClaudeJson) and <project>/.codex/config.toml (write_codex_project_mcp).

A `${VAR}` in the registry (tracked in git) names a key of credentials/secrets.json (git-ignored),
the only place a real token lives; this module is where one becomes the other. ~/.claude.json is
one document every project writes into and every open Claude Code session writes too, so it is
opened once, changed in memory project by project, and committed once at the end."""
import contextlib
import copy
import datetime
import io
import math
import os
import re
import tomllib

from plasma import lib, owned, sysutil

VARRE = re.compile(r"\$\{(\w+)\}")


def fill(value, secrets):
    """(`value` with every `${NAME}` in it replaced by that secret, the sorted NAMEs that `secrets` lacks or holds empty): with one
    missing the value comes back as it was, and the caller leaves it out. A value that is no string has none."""
    names = set(VARRE.findall(value)) if isinstance(value, str) else set()
    missing = sorted(n for n in names if secrets.get(n) in ("", None))
    if missing or not names:
        return value, missing
    return VARRE.sub(lambda m: str(secrets[m.group(1)]), value), []


def resolve_secrets(env, secrets, errors, server, block="env"):
    out = {}
    for k, v in (env or {}).items():
        got, missing = fill(v, secrets)
        errors += ["server '%s' %s %s -> secret %s is EMPTY/missing" % (server, block, k, var) for var in missing]
        if not missing:
            out[k] = got
    return out


def written_key(path):
    """`path` in the form of a ~/.claude.json key: forward slashes, normalised, case kept. A project's `/x/proj/` used to become the
    key as written, which turned Claude Code's own `/x/proj` into the "duplicate" and deleted it every session."""
    return os.path.normpath(path).replace("\\", "/")


def project_key(path):
    """The ~/.claude.json key Claude Code reads a project's servers from: its real path, also when the session starts in a link
    (measured with 2.1.354). A path with no link in it keeps its own spelling: on Windows realpath also corrects the case, writes an
    8.3 short name out and follows a mapped or subst drive."""
    step = os.path.abspath(path)
    while step != os.path.dirname(step):
        try:
            os.readlink(step)  # a junction too, which os.path.islink does not see and Python 3.11 has no test for
            return written_key(os.path.realpath(path))
        except (OSError, ValueError):  # ValueError: a reparse point that is no link, as a cloud-files folder is
            step = os.path.dirname(step)
    return written_key(path)


def recorded(claims, owners, paths):
    """{~/.claude.json key: its claims} of the servers the record's `claims` say plasma wrote for the project recorded under one of the
    names `owners`: where it is and where it was. An earlier plasma recorded the owner "" for a file without a `project` field: that
    counts under the keys of the project's own `paths` alone."""
    own = {os.path.normcase(k) for p in paths for k in (project_key(p), written_key(p))}
    out = {}
    for c in claims:
        k = c.get("part", "").removeprefix("mcp:")
        if k != c.get("part", "") and (c["owner"] in owners or (not c["owner"] and os.path.normcase(k) in own)):
            out.setdefault(k, []).append(c)
    return out


def not_in_use(keys, profs):
    """The `keys` that no project of `profs` resolves to: what is under the others is that project's, whoever wrote it last. On Windows
    normcase takes a key's drive-letter twin with it."""
    used = {os.path.normcase(project_key(p["project_path"])) for p in profs if p.get("project_path")}
    return [k for k in keys if os.path.normcase(k) not in used]


def drive_twin(fk):
    """Project key `fk` with only its drive letter's case changed (`c:/x` for `C:/x`), or None: Claude Code writes both on
    Windows, so the twin is its own key, never a duplicate to fold in. Off Windows no key has a drive letter. Only this
    exact spelling is a twin; `c:\\x` or `c:/x/` is still a duplicate."""
    if sysutil.WINDOWS and len(fk) > 1 and fk[1] == ":" and fk[0].isalpha():
        return fk[0].swapcase() + fk[1:]
    return None


def merge_project_entry(dst, src):
    """Fold a project entry that is going away into the one that stays: the survivor's values win,
    and every key only the other has (trust, allowedTools, disabledMcpServers, history...) is
    kept. It once carried over only mcpServers."""
    ms = dst.setdefault("mcpServers", {})
    for name, definition in (src.get("mcpServers") or {}).items():
        ms.setdefault(name, definition)
    for k, v in src.items():
        dst.setdefault(k, v)


def resolved_server(name, regdef, secrets, errors):
    # A top-level key starting with '_' is a note in the registry (`_doc`, `_deny_tools_doc`,
    # `_headers_present`), never configuration: none of them is written to a generated file.
    d = {k: copy.deepcopy(v) for k, v in regdef.items() if not str(k).startswith("_")}
    d.pop("deny_tools", None)
    # The registry is shared by every machine: `~` and `<ROOT>` in the program and its arguments are this machine's paths.
    if "command" in d:
        d["command"] = lib.expand(d["command"])
    if isinstance(d.get("args"), list):
        d["args"] = [lib.expand(a) for a in d["args"]]
    d = windows_form(d)  # on Windows an absolute program, an npm shim as node plus its script: never a shell, never a bare name
    # `headers` is resolved exactly like `env`. It was once not resolved at all --
    # the only mention of headers in this file was the no-op pop above -- so a "${VAR}" inside a
    # headers block was written into the generated config verbatim and shipped to the server as a
    # literal dollar-brace string. A type:http MCP server that authenticates by header (the first
    # was `openviking`, since retired) needed the same secrets indirection type:stdio servers already get through
    # env, and putting the credential straight into mcp-registry.json is not an option: that file
    # is tracked in git and secrets live in credentials/secrets.json.
    for block in ("env", "headers"):
        if block in d:
            d[block] = resolve_secrets(d[block], secrets, errors, name, block)
            if not d[block]:
                d.pop(block)
    return d


def with_denied_tools(prof, sel, registry):
    """The project plus a permissions.deny row for every `deny_tools` entry of a server it grants.

    Declared on the registry entry, not per project, so a new project granted the server cannot
    miss it. Codex gets the same list as `disabled_tools` in write_codex_project_mcp."""
    deny = ["mcp__%s__%s" % (s, t) for s in sel
            for t in (registry.get(s) or {}).get("deny_tools") or []]
    if not deny:
        return prof
    prof = copy.deepcopy(prof)
    perms = prof.setdefault("permissions", {})
    perms["deny"] = list(dict.fromkeys((perms.get("deny") or []) + deny))
    return prof


# npm's cmd-shim (`npx.cmd` and every npm-installed server bin on Windows): its fixed format starts its script as
# `"%dp0%\<script>" %*` (or `"%~dp0\<script>" %*` before 2019), with node either `%dp0%\node.exe` beside it or node on PATH.
_NPM_SCRIPT = re.compile(r'"%~?dp0%?\\([^"%]+)"\s+%\*')
_NPM_NODE = re.compile(r'(?:"_prog=node"|^\s*node\s+"%~?dp0)', re.IGNORECASE | re.MULTILINE)
# The npx.cmd and npm.cmd that come with Node itself: npm's first line, the script beside the file in a variable, and that variable
# started by the last line.
_NODE_CMD = re.compile(r"""\A:: Created by npm, please don't edit manually\.\n.*^SET "(NP[MX]_CLI_JS)=%~dp0\\([^"%]+)"$"""
                       r"""(?=.*^"%NODE_EXE%" "%\1%" %\*\s*\Z)""", re.MULTILINE | re.DOTALL)


def npm_shim_argv(shim):
    """([node.exe, script], None) for the npm cmd-shim `shim` (an absolute path), both absolute: the script its fixed format
    names, node the node.exe beside it or else node on an absolute PATH folder (sysutil.program). (None, why) for a batch
    file that is no npm shim, or whose script or node is not on this machine. Read, never run: cmd would re-parse every
    argument (`&`, `%VAR%`), so plasma writes the argv the shim would have built, with no shell. Node's own npx.cmd asks npm
    for its global prefix and prefers a newer npm installed there; only npm can answer that, so the npm beside it is written."""
    try:
        with open(shim, encoding="utf-8", errors="replace") as fh:
            text = fh.read(65536)
    except OSError as e:
        return None, "its program %s cannot be read (%s)" % (shim, e.strerror or e)
    own = _NODE_CMD.search(text)
    scripts = [own.group(2)] if own else sorted(set(_NPM_SCRIPT.findall(text)))
    if len(scripts) != 1 or not (own or _NPM_NODE.search(text)):
        return None, "its program %s is a batch file that is no npm cmd-shim, which Windows does not start without cmd" % shim
    folder = os.path.dirname(shim)
    script = os.path.normpath(os.path.join(folder, scripts[0].replace("\\", os.sep)))
    if not os.path.isfile(script):
        return None, "its program %s is an npm cmd-shim whose script %s is not on this machine" % (shim, script)
    node = os.path.join(folder, "node.exe")
    if not os.path.isfile(node):
        node = sysutil.find_program("node")
    if not node:
        return None, "its program %s is an npm cmd-shim, and node is in no PATH folder on this machine" % shim
    return [node, script], None


def windows_argv(prog):
    """On Windows, how the server command `prog` (expanded) starts: ([absolute program, leading args...], None), or (None, why).
    An .exe or .com (an absolute path, or a bare name on an absolute PATH folder) is its absolute path; an npm cmd-shim (an
    absolute .cmd, or <name>.cmd on PATH) is npm_shim_argv's node and script; anything else is why it cannot start here. A
    relative path with a separator is relative to the project folder and is not looked at."""
    if os.path.isabs(prog):
        if not os.path.isfile(prog):
            return None, "its program %s is not a file on this machine" % prog
        if prog.lower().endswith((".exe", ".com")):
            return [prog], None
        if prog.lower().endswith(".cmd"):
            return npm_shim_argv(prog)
        if prog.lower().endswith(".bat"):
            return None, "its program %s is a batch file that is no npm cmd-shim, which Windows does not start without cmd" % prog
        return None, "its program %s is not an .exe, a .com or an npm cmd-shim, so Windows cannot start it" % prog
    if "/" in prog or "\\" in prog:
        return [prog], None
    found = sysutil.find_program(prog)
    if found:
        return [found], None
    for d in sysutil._path_dirs():
        for ext in (".cmd", ".bat"):
            p = os.path.join(d, prog + ext)
            if os.path.isfile(p):
                return windows_argv(p)
    return None, "its program %s is not in a PATH folder on this machine" % prog


def windows_form(d):
    """The server `d` (its command and args already expanded, `${VAR}` already substituted where the caller does it) as Windows
    starts it: its command replaced by windows_argv's program and any leading args (an npm shim's script) put before its own.
    Off Windows, and for a command windows_argv cannot start (runnable leaves that server out), `d` as it is."""
    if not sysutil.WINDOWS or not isinstance(d.get("command"), str) or not d["command"].strip():
        return d
    argv, _ = windows_argv(d["command"])
    if argv is None or argv == [d["command"]]:
        return d
    return dict(d, command=argv[0], args=argv[1:] + (d["args"] if isinstance(d.get("args"), list) else []))


def program_checked(regdef):
    """Whether missing_program looks at the program of the registry server `regdef` on this machine: one with a command that is a
    path (absolute after lib.expand), or any command on Windows. A remote server and, off Windows, a bare name are not looked at."""
    cmd = regdef.get("command") if isinstance(regdef, dict) else None
    if not isinstance(cmd, str) or not cmd.strip():
        return False
    return sysutil.WINDOWS or os.path.isabs(lib.expand(cmd.strip()))


def missing_program(regdef):
    """Why this machine cannot start the registry server `regdef`, or None. A remote server (no `command`) always can. A command
    that is a path (absolute, or `~/...` and `<ROOT>/...`, lib.expand) must be a file here, and on Windows one Windows starts
    (windows_argv: an .exe, a .com or an npm cmd-shim). A bare name is never looked at on Linux or macOS: SessionStart inherits
    Claude Code's launch PATH, which may lack what a shell's has (mise's node), and a server must not vanish there and come back
    on a manual sync. On Windows a bare name must resolve (windows_argv): it is never written bare. A relative path with a
    separator is relative to the project folder and not looked at. The arguments are not looked at."""
    cmd = regdef.get("command") if isinstance(regdef, dict) else None
    if not isinstance(cmd, str) or not cmd.strip():
        return None
    prog = lib.expand(cmd.strip())  # the expansion resolved_server writes, so the check sees the written command
    if sysutil.WINDOWS:
        return windows_argv(prog)[1]
    if os.path.isabs(prog) and not os.path.isfile(prog):
        return "its program %s is not a file on this machine" % prog
    return None


def off_integration(server):
    """The integration (lib.INTEGRATION_SERVERS) registry server `server` belongs to when that integration is off here, or None."""
    return next((n for n, names in lib.INTEGRATION_SERVERS.items() if server in names and not lib.on(n)), None)


def runnable(sel, registry):
    """(the servers of `sel` this machine writes, [(server, why)] for each it leaves out): a server of an integration that is
    off here (off_integration), or one whose program cannot start here (missing_program). The data stays one registry for
    every machine; what one machine cannot run is left out of its generated files only."""
    kept, left = [], []
    for s in sel:
        gate = off_integration(s)
        why = ("its integration %s is off here" % gate) if gate else missing_program(registry.get(s))
        if why:
            left.append((s, why))
        else:
            kept.append(s)
    return kept, left


def user_scope_copy():
    """The file that keeps the servers plasma cleared from the top level of ~/.claude.json (plasma sync clears them: they would leak
    into every project). In ~/.plasma/credentials, which `plasma uninstall` leaves alone and the Read deny rules and the guard protect (the
    servers carry inline secrets)."""
    return os.path.join(lib.MACHINE, "credentials", "user-scope-mcp-servers.json")

def missing_secrets(regdef, secrets):
    """The NAMEs of the `${NAME}` secrets that the registry entry's env and headers refer to and `secrets` lacks (or holds empty),
    sorted. Only names, never a value."""
    if not isinstance(regdef, dict):
        return []
    secrets = secrets or {}
    out = set()
    for block in ("env", "headers"):
        for v in (regdef.get(block) or {}).values() if isinstance(regdef.get(block), dict) else ():
            out.update(fill(v, secrets)[1])
    return sorted(out)


def armed(sel, registry, secrets):
    """(the servers of `sel` whose secrets are all there, [(server, [missing NAMEs])] for each left out): a server with a secret
    missing is not written, and the rest of its project is (README, Safety). The caller prints each left-out server as a
    NOT RUN, NOT ARMED line."""
    kept, left = [], []
    for s in sel:
        names = missing_secrets(registry.get(s), secrets)
        if names:
            left.append((s, names))
        else:
            kept.append(s)
    return kept, left


def loose_files(paths):
    """The `paths` that are regular files group or others can read: the secret-bearing files whose
    mode a run corrects even when their content is current. A symlink is never one -- os.chmod
    follows it to someone else's file -- and only the mode is looked at, never the content.
    Shared by .codex/config.toml, its .bak, and, through loose_secrets, the .bak of ~/.claude.json."""
    return [p for p in paths if os.path.isfile(p) and not os.path.islink(p) and lib.readable_by_others(p)]


def loose_secrets(path):
    """`path` and its once-ever .bak, those whose mode a run must correct to 600: ~/.claude.json,
    which carries resolved secrets.

    The file itself must be exactly 600, and the check follows a link by design, so a 0400 file is
    corrected too. The .bak is checked where lib.write_text keeps it, beside the resolved file, and
    never through a link (loose_files): a .bak beside the link itself is one write_text never makes."""
    loose = [path] if os.path.exists(path) and not lib.mode_is(path, 0o600) else []
    return loose + loose_files([os.path.realpath(path) + ".bak"])


def diff_keys(old, new):
    o, n = set(old), set(new)
    add = sorted(n - o); rem = sorted(o - n)
    return add, rem


_TOML_ESCAPES = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t"}
_BARE_KEY = re.compile(r"^[A-Za-z0-9_-]+$")
_PLASMA_SERVER_KEYS = frozenset(("url", "command", "args", "disabled_tools", "env"))


def _toml_key(k):
    """A TOML key: bare when plain ASCII identifier/hyphen, else quoted."""
    return k if _BARE_KEY.match(k) else toml_str(k)


def _toml_val(v):
    """Any TOML value returned by tomllib.loads serialised as valid single-line TOML."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if math.isnan(v):
            return "nan"
        if math.isinf(v):
            return "-inf" if v < 0 else "inf"
        return repr(v)
    if isinstance(v, str):
        return toml_str(v)
    if isinstance(v, (datetime.datetime, datetime.date, datetime.time)):
        return v.isoformat()
    if isinstance(v, list):
        return "[%s]" % ", ".join(_toml_val(x) for x in v)
    if isinstance(v, dict):
        return "{ %s }" % ", ".join("%s = %s" % (_toml_key(k), _toml_val(val)) for k, val in v.items())
    return toml_str(v)


def _read_existing_toml(path):
    """(LF-normalised text, parsed dict, error) of an existing TOML file.
    Missing or non-UTF-8 binary garbage returns ('', {}, None) so a fresh or binary-corrupt file is
    written cleanly; an OSError or TOML syntax error returns (None, None, reason) so the caller fails
    closed and leaves the file untouched."""
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            raw = fh.read()
    except FileNotFoundError:
        return "", {}, None
    except UnicodeDecodeError:
        return "", {}, None
    except OSError as e:
        return None, None, "could not be read (%s)" % e
    norm = raw.replace("\r\n", "\n").replace("\r", "\n")
    try:
        doc = tomllib.loads(norm)
    except tomllib.TOMLDecodeError as e:
        return None, None, "it does not parse as TOML (%s)" % e
    return norm, doc if isinstance(doc, dict) else {}, None


def _emit_subtable(lines, path_parts, table):
    """Emit TOML subtable `[a.b.c]` and recursively emit any nested dict subtables."""
    header = ".".join(path_parts)
    scalars = [k for k in sorted(table) if not isinstance(table[k], dict)]
    nested = [k for k in sorted(table) if isinstance(table[k], dict)]
    if scalars or not nested:
        lines.append("[%s]" % header)
        for k in scalars:
            lines.append("%s = %s" % (_toml_key(k), _toml_val(table[k])))
        lines.append("")
    for k in nested:
        _emit_subtable(lines, path_parts + [_toml_key(k)], table[k])


def toml_str(v):
    """TOML basic-string literal. FIXED (adversarial haiku testing caught this):
    the original version escaped only backslash and double-quote -- a secret or env value
    containing a literal newline, CR, tab, or other control character produced a raw control
    character inside a TOML basic string, which is illegal per the TOML spec and made
    tomllib refuse to parse the file (or worse, a crafted `\\n[mcp_servers.evil]` -style
    value could inject a bogus TOML section, since an unescaped newline ends the logical
    line the string was supposed to contain it on). Every character below 0x20 and 0x7f
    (DEL) now gets escaped, not just the two ASCII-art-obvious ones.

    TOML quoted keys use the exact same escaping as basic strings, so this is also the form of
    EVERY key this generator emits (server names in table headers, env var names) -- not just
    ones that "need" it -- because unconditional quoting is always valid TOML and removes a whole
    class of bugs a bare key would otherwise allow: a name containing `.` silently creating a
    NESTED table instead of the flat key intended, one containing `=` breaking `key = value`
    parsing outright, whitespace, `#` starting a comment mid-line, etc. Found by adversarial
    testing (registry entries are repo-controlled today, but there was no defense if
    that ever changed, or if a typo slipped a stray character into a name)."""
    out = []
    for ch in str(v):
        if ch in _TOML_ESCAPES:
            out.append(_TOML_ESCAPES[ch])
        elif ord(ch) < 0x20 or ord(ch) == 0x7f:
            out.append("\\u%04x" % ord(ch))
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _mcporter_config():
    """The MCPORTER_CONFIG value plasma puts in a project's Codex env, `~` expanded, or None when
    config/plasma.json's skill_keep.common_env has none."""
    keep = lib.settings().get("skill_keep")
    common_env = keep.get("common_env") if isinstance(keep, dict) else None
    mcporter = common_env.get("MCPORTER_CONFIG") if isinstance(common_env, dict) else None
    return os.path.expanduser(mcporter) if isinstance(mcporter, str) else None


def write_codex_project_mcp(ctx, prof, sel, registry, secrets, errors):
    """Mirror a project's resolved MCP server set (the SAME `sel` list already written to
    that project's ~/.claude.json entry) into <project>/.codex/config.toml, so a Codex CLI
    session opened in that directory gets the same tools -- part of the push for
    provider independence.

    EVERY managed project gets a .codex/config.toml (extended from the original
    handful of projects, which already had a hand-created .codex/ dir that predated
    the split of this config out of its first home -- every one of them still
    pointed CLAUDE_MEM_DATA_DIR and the
    claude-mem launcher at paths that no longer exist, so the claude-mem MCP server in
    Codex was silently dead in all of them before this generator existed). Creating the directory
    is safe: it holds only this generated file plus whatever `codex` itself caches there, same
    footprint as `.claude/`. Before writing anything into a NEW .codex/ dir, this ensures the
    project's .gitignore blocks it -- these files carry real secrets (one project's `.codex/`
    held a live FIRECRAWL_API_KEY, untracked but one `git add -A` from leaking, found and
    fixed), so a repo must never get one without the matching ignore line landing
    first.

    FORMAT LIMIT (confirmed against `codex mcp add --help`): Codex's http MCP
    entries take only `url` and an optional single `bearer_token_env_var` -- there is no
    field for arbitrary custom headers. The one registry server that needed several (the retired
    `openviking` entry: x-api-key + 3 identity headers) could not be expressed this way, and no
    registry server has a `headers` block today. The skip is a guard for a future one: a server
    with an unexpressable `headers` block is skipped with a loud warning rather than silently
    dropped or wrongly emitted.

    Merge by table/key: any foreign top-level key, comment, or table (such as `[profiles.*]` or
    a foreign `[mcp_servers.other]`) and any non-plasma key inside a plasma-managed `[mcp_servers.<name>]`
    table (such as Orca's `enabled = false`) are preserved across syncs. Registry servers no longer
    in `sel` are dropped while foreign servers stay.

    Only called while config/plasma.json's `codex_harness` is true (Codex configured like Claude Code,
    lib.codex_harness); with it false plasma writes no MCP server for Codex and drop_codex_project_mcp
    takes out the ones it wrote. Returns a one-line summary."""
    ppath = prof["project_path"]
    if not os.path.isdir(ppath):
        errors.append("codex mcp: project_path does not exist on disk: %s" % ppath)
        return None
    codex_dir = os.path.join(ppath, ".codex")
    path = os.path.join(codex_dir, "config.toml")
    short = lib.short(path)
    # lib.write_text replaces a link's target, so a planted .codex/config.toml link, or a
    # .codex that is one (a `.codex/` ignore line does not match a link), would send the resolved
    # secrets wherever it points, a tracked file included.
    where = os.path.realpath(path)
    if sysutil.canonical(where) != sysutil.canonical(os.path.join(os.path.realpath(ppath), ".codex", "config.toml")):
        return "   ! codex mcp -> %s NOT written: it resolves to %s" % (short, lib.short(where))
    repo_owned = lib.repo_owns_tracked_files(prof)
    ignored, gi_line = lib.ensure_ignored(ctx.apply, ppath, ".codex/", repo_owned)
    owned.claim_ignore_line(ctx.apply, ppath, ".codex/", gi_line, repo_owned, "codex", "codex")
    if not ignored:
        # It carries resolved secrets: never written where git would pick it up.
        return "   ! codex mcp -> %s NOT written%s" % (short, gi_line)

    existing_text, existing_doc, read_err = _read_existing_toml(path)
    if read_err is not None:
        return "   ! codex mcp -> %s NOT written: %s (file left alone)" % (short, read_err)
    managed_servers = set(registry) | set(sel)
    preserved = ""
    if existing_text:
        expected_kept = {k: v for k, v in existing_doc.items() if k not in (POLICY, "mcp_servers")}
        orig_ms = existing_doc.get("mcp_servers")
        if isinstance(orig_ms, dict):
            foreign_ms = {n: v for n, v in orig_ms.items() if n not in managed_servers}
            if foreign_ms:
                expected_kept["mcp_servers"] = foreign_ms
        kept = _drop_blocks(
            existing_text,
            lambda p: p[0] == POLICY or (len(p) >= 2 and p[0] == "mcp_servers" and p[1] in managed_servers),
        ).strip("\n")
        try:
            parsed_kept = tomllib.loads(kept) if kept else {}
        except tomllib.TOMLDecodeError:
            parsed_kept = None
        parsed_norm = ({k: v for k, v in parsed_kept.items() if not (k == "mcp_servers" and v == {})}
                       if isinstance(parsed_kept, dict) else None)
        if parsed_norm != expected_kept:
            return ("   ! codex mcp -> %s NOT written: existing file has plasma tables in a shape that cannot "
                    "be merged safely (file left alone)" % short)
        preserved = kept

    old_pol = existing_doc.get(POLICY) if isinstance(existing_doc.get(POLICY), dict) else {}
    lines = ["[shell_environment_policy]", 'inherit = "core"']
    for k in sorted(k for k in old_pol if k not in ("inherit", "set") and not isinstance(old_pol[k], dict)):
        lines.append("%s = %s" % (_toml_key(k), _toml_val(old_pol[k])))
    lines.append("")
    env_set = dict(prof.get("env") or {})
    # A ${NAME} in a value is the secret, as in settings.local.json (skills.write_settings_local, which also
    # says when it is missing); this file is 0600 and git-ignored like it, so never the literal text.
    refs = {k: v for k, v in env_set.items() if isinstance(v, str) and VARRE.search(v)}
    got = resolve_secrets(refs, secrets, [], "")
    env_set = {k: got.get(k, v) for k, v in env_set.items() if k not in refs or k in got}
    # The value of skill_keep.common_env, which every project outside common_exclude already carries;
    # this reaches the excluded ones. A config/plasma.json without the key writes nothing.
    mcporter = _mcporter_config()
    if mcporter is not None:
        env_set.setdefault("MCPORTER_CONFIG", mcporter)
    if env_set:
        lines.append("[shell_environment_policy.set]")
        for k, v in sorted(env_set.items()):
            lines.append("%s = %s" % (toml_str(k), toml_str(v)))
        lines.append("")
    for k in sorted(k for k in old_pol if k not in ("inherit", "set") and isinstance(old_pol[k], dict)):
        _emit_subtable(lines, [POLICY, _toml_key(k)], old_pol[k])

    old_servers = existing_doc.get("mcp_servers") if isinstance(existing_doc.get("mcp_servers"), dict) else {}
    skipped = []
    seen = set()
    for name in sel:
        # Dedupe: a project's servers list is hand-authored JSON and could, in principle,
        # repeat a name -- two identical `[mcp_servers.X]` table headers is a TOML "duplicate
        # key" DecodeError. Silently keep the first occurrence rather than emit invalid TOML.
        if name in seen:
            continue
        seen.add(name)
        regdef = registry.get(name)
        if not isinstance(regdef, dict):
            if regdef is not None:
                errors.append("codex mcp: registry entry '%s' is not an object (%r) -- skipped"
                              % (name, type(regdef).__name__))
            continue
        d = resolved_server(name, regdef, secrets, errors)
        if d.get("headers"):
            skipped.append(name)
            continue
        old_srv = old_servers.get(name) if isinstance(old_servers.get(name), dict) else {}
        lines.append("[mcp_servers.%s]" % toml_str(name))
        if "url" in d:
            lines.append("url = %s" % toml_str(d["url"]))
        else:
            lines.append("command = %s" % toml_str(d.get("command", "")))
            args = d.get("args") or []
            if args:
                lines.append("args = [%s]" % ", ".join(toml_str(a) for a in args))
        denied = regdef.get("deny_tools") or []
        if denied:
            lines.append("disabled_tools = [%s]" % ", ".join(toml_str(t) for t in denied))
        for k in sorted(k for k in old_srv if k not in _PLASMA_SERVER_KEYS and not isinstance(old_srv[k], dict)):
            lines.append("%s = %s" % (_toml_key(k), _toml_val(old_srv[k])))
        lines.append("")
        env = d.get("env") or {}
        if env:
            lines.append("[mcp_servers.%s.env]" % toml_str(name))
            for k, v in sorted(env.items()):
                lines.append("%s = %s" % (toml_str(k), toml_str(v)))
            lines.append("")
        for k in sorted(k for k in old_srv if k not in _PLASMA_SERVER_KEYS and isinstance(old_srv[k], dict)):
            _emit_subtable(lines, ["mcp_servers", toml_str(name), _toml_key(k)], old_srv[k])

    plasma_text = "\n".join(lines).rstrip() + "\n"
    content = (preserved + "\n\n" + plasma_text) if preserved else plasma_text

    # Validate the TOML we just built BEFORE it ever touches disk -- same principle as
    # lib.write_json's json.loads() round-trip check. Every escaping fix above should make
    # this always pass now, but this is the last line of defense: if some future registry
    # shape slips past the escaping logic, the project's Codex config is left UNCHANGED
    # (the file on disk preserved / nothing written) and a loud error surfaces instead of a
    # corrupt file Codex would silently fail to parse. Found necessary by adversarial
    # testing.
    try:
        tomllib.loads(content)
    except tomllib.TOMLDecodeError as e:
        errors.append("codex mcp: generated TOML for %s failed to parse (%s) -- NOT written"
                      % (ppath, e))
        return None

    # Byte-exact, and a file that is not UTF-8 is simply not `content`: read here with universal
    # newlines, a CRLF copy was "(already current)" forever, and one holding b'\xff' raised
    # UnicodeDecodeError, which took every later project, ~/.claude.json and the user scope.
    existed = os.path.exists(path)
    changed = not lib.holds(path, content)
    # Mode is part of the contract, as for ~/.claude.json: the file and its once-ever .bak
    # hold the resolved secrets, and round 2 found both 644 in every project (the writer
    # was called without a mode). A loose one is corrected even when the content is current.
    loose = [os.path.basename(p) for p in loose_files((path, path + ".bak"))]
    msg = "   codex mcp -> %s (%d servers%s)%s" % (
        short, len(sel) - len(skipped),
        ", skipped %s: unexpressable headers" % skipped if skipped else "",
        gi_line)
    if ctx.apply and (changed or loose):
        lib.write_text(path, content, mode=0o600, backup=True)
    if ctx.apply:  # the file holds `content` now, whoever wrote it last: only its hash is kept
        owned.record(path, [owned.claim("file", [], content, "codex")], True, part="codex")
    if ctx.apply and (changed or loose):
        if not changed:
            return msg + " (content current, chmod 600 %s)" % ", ".join(loose)
        return msg + (" (updated)" if existed else " (created)")
    if not changed:
        return msg + (" (would chmod 600 %s)" % ", ".join(loose) if loose else " (already current)")
    return msg + (" (would update)" if existed else " (would create)")


def _toml_header_path(line):
    """The key path of a TOML table header line (`[a."b".c]`, `[[a.b]]`) as a list, or None when the line
    is not one. The line is parsed by tomllib itself, so quoting and spacing are its business."""
    if not line.lstrip().startswith("["):
        return None
    try:
        node = tomllib.loads(line)
    except tomllib.TOMLDecodeError:
        return None
    path = []
    while isinstance(node, (dict, list)):
        if isinstance(node, list):  # [[array of tables]]
            node = node[0] if node else {}
            continue
        if len(node) != 1:
            break
        (key, node), = node.items()
        path.append(key)
    return path or None


def _advance_toml_ml(line, ml_delim):
    """Update the active TOML multiline-string delimiter (`'\"\"\"'`, `\"'''\"`, or None) after scanning `line`."""
    i, n = 0, len(line)
    while i < n:
        if ml_delim is not None:
            q = ml_delim[0]
            if q == '"' and line[i] == "\\":
                i += 2
                continue
            if line.startswith(ml_delim, i):
                run = 0
                while i + run < n and line[i + run] == q:
                    run += 1
                i += min(run, 5)
                ml_delim = None
                continue
            i += 1
        else:
            ch = line[i]
            if ch == "#":
                break
            if line.startswith('"""', i):
                ml_delim = '"""'
                i += 3
            elif line.startswith("'''", i):
                ml_delim = "'''"
                i += 3
            elif ch == '"':
                i += 1
                while i < n and line[i] != '"':
                    i += 2 if line[i] == "\\" else 1
                i += 1
            elif ch == "'":
                i += 1
                while i < n and line[i] != "'":
                    i += 1
                i += 1
            else:
                i += 1
    return ml_delim


def _drop_blocks(text, owns):
    """The text without every table whose header path `owns` says is the caller's: a block runs from its
    header to the next one, a comment that sits directly above the next header stays with it. Tracks TOML
    multiline strings so header-looking lines inside `\"\"\"...\"\"\"` or `'''...'''` are never treated as
    table headers. The caller parses and compares the result; this only edits lines."""
    out, tail, dropping, ml_delim = [], [], False, None
    for line in text.splitlines(keepends=True):
        path = _toml_header_path(line) if ml_delim is None else None
        if path is not None:
            if dropping and any(l.strip() for l in tail):  # comments above the next header are its own
                out.extend(tail)
            tail = []
            dropping = owns(path)
            if not dropping:
                out.append(line)
        elif dropping:
            if ml_delim is None and (line.strip() == "" or line.lstrip().startswith("#")):
                tail = tail + [line]
            else:
                tail = []
        else:
            out.append(line)
        ml_delim = _advance_toml_ml(line, ml_delim)
    if dropping and any(l.strip() for l in tail):
        out.extend(tail)
    return "".join(out).lstrip("\n")


def drop_codex_servers(text, names):
    """(the text without the `[mcp_servers.<name>]` tables and their sub-tables for every `name` in `names`,
    the names it took out, None), or (None, [], why not) when it cannot be done safely.

    Line by line: a table header whose path is mcp_servers.<name>[...] opens a block that runs to the next
    header, a comment that sits directly above the next header stays with it. The result is then parsed
    and compared with the original less those names; a mismatch (a name set by dotted keys or an inline
    table, a header-looking line inside a multi-line string) means the text is returned unchanged with
    the reason, never a guess. Everything else, comments included, is kept as written."""
    try:
        before = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        return None, [], "it does not parse as TOML (%s)" % e
    servers = before.get("mcp_servers")
    ours = [n for n in (servers if isinstance(servers, dict) else {}) if n in names]
    if not ours:
        return text, [], None
    new = _drop_blocks(text, lambda path: len(path) >= 2 and path[0] == "mcp_servers" and path[1] in ours)
    want = {k: v for k, v in before.items() if k != "mcp_servers"}
    rest = {n: v for n, v in servers.items() if n not in ours}
    if rest:
        want["mcp_servers"] = rest
    try:
        got = tomllib.loads(new)
    except tomllib.TOMLDecodeError:
        got = None
    if got is None or {k: v for k, v in got.items() if not (k == "mcp_servers" and v == {})} != want:
        return None, [], "a server of plasma's name is written in a shape that cannot be taken out whole"
    return new, ours, None


def _left_registry(path, text, registry):
    """The servers of `text`, a .codex/config.toml the record says plasma wrote, that are in no registry and have their name in quotes, as plasma
    writes it: plasma's from before they left the registry, or a person's of the same shape. The record holds no name, so they are only named."""
    servers = tomllib.loads(text).get("mcp_servers")
    if not isinstance(servers, dict) or not owned.previous(path, part="codex")[0]:
        return []
    lines = {line.strip() for line in text.splitlines()}
    return [n for n in servers if n not in registry and "[mcp_servers.%s]" % toml_str(n) in lines]


POLICY = "shell_environment_policy"


def _policy_mismatch(table, names):
    """Why `table` (the parsed [shell_environment_policy]) is not the one write_codex_project_mcp writes for a
    project whose env keys are `names`, or None when it is. Plasma's is `inherit = "core"` and nothing else but
    a `set` table, whose keys are all `names` or MCPORTER_CONFIG; with no `names` it writes no `set`, and a
    table with none is its too. Values are never compared, and never named: a rotated secret or an edited
    project leaves a table whose values are stale and still plasma's, and the reason lines are printed."""
    if not isinstance(table, dict):
        return "it is not a table"
    extra = sorted(set(table) - {"inherit", "set"})
    if extra:
        return "it holds keys plasma does not write (%s)" % ", ".join(extra)
    if table.get("inherit") != "core":
        return 'its inherit is not "core"'
    env = table.get("set")
    if env is None:
        return None if not names else "plasma would write a set table for this project and this one has none"
    if not isinstance(env, dict):
        return "its set is not a table"
    foreign = sorted(k for k in env if k not in names and k != "MCPORTER_CONFIG")
    if foreign:
        return "it sets keys plasma does not write for this project (%s)" % ", ".join(foreign)
    return None


def drop_codex_policy(text, names):
    """(the text without the [shell_environment_policy] table and its `.set` table, True, None) when plasma's
    is there, (text, False, None) when no such table is, and (text, False, why) when one is that is not
    plasma's shape (_policy_mismatch) or cannot be taken out whole: dotted keys, a header-looking line inside
    a multi-line string. As for drop_codex_servers, the line edit is checked by parsing the result and
    comparing it with the original less the table, and a mismatch changes nothing."""
    try:
        before = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        return text, False, "it does not parse as TOML (%s)" % e
    if POLICY not in before:
        return text, False, None
    why = _policy_mismatch(before[POLICY], names)
    if why:
        return text, False, why
    new = _drop_blocks(text, lambda path: path[0] == POLICY)
    try:
        got = tomllib.loads(new)
    except tomllib.TOMLDecodeError:
        got = None
    if got != {k: v for k, v in before.items() if k != POLICY}:
        return text, False, "it is written in a shape that cannot be taken out whole"
    return new, True, None


def _codex_env_names(prof):
    """The env keys write_codex_project_mcp writes into a project's [shell_environment_policy.set]."""
    names = set(prof.get("env") or {})
    if _mcporter_config() is not None:
        names.add("MCPORTER_CONFIG")
    return names


def _bak_verdict(ppath, path, registry):
    """What drop_codex_project_mcp finds at `path`.bak, the once-ever copy lib.write_text keeps of the file's
    first replaced content: ("none", None) when there is none, ("plasma", None) when it is plasma's,
    ("foreign", None) when it holds nothing plasma writes, and ("unsure", why) when plasma cannot tell or
    must not touch it. Plasma's is a regular file, not a link nor behind one, that parses and holds a
    registry server, or whose only top-level keys are mcp_servers and a [shell_environment_policy] with
    `inherit = "core"` (the oldest content, so its names have drifted: the writer's whole-file rewrite
    always had that table first and nothing else but the servers). Its content is never printed."""
    bak = path + ".bak"
    if not os.path.lexists(bak):
        return "none", None
    if os.path.islink(bak) or sysutil.canonical(os.path.realpath(bak)) != sysutil.canonical(os.path.join(os.path.realpath(ppath), ".codex", "config.toml.bak")):
        return "unsure", "it is a link, or sits behind one"
    if not os.path.isfile(bak):
        return "unsure", "it is not a regular file"
    try:
        with open(bak, encoding="utf-8", newline="") as fh:
            doc = tomllib.loads(fh.read())
    except (OSError, UnicodeDecodeError) as e:
        return "unsure", "it cannot be read as UTF-8: %s" % e
    except tomllib.TOMLDecodeError as e:
        return "unsure", "it does not parse as TOML (%s)" % e
    servers = doc.get("mcp_servers")
    if isinstance(servers, dict) and any(n in registry for n in servers):
        return "plasma", None
    # The oldest content, so its names have drifted: a retired server, a key the project no longer carries.
    # The writer's whole-file rewrite always began with the policy table and held nothing but it and the
    # servers, so that is the mark: those two top-level keys at most, the policy `inherit = "core"`.
    pol = doc.get(POLICY)
    if isinstance(pol, dict) and set(doc) <= {"mcp_servers", POLICY} and set(pol) <= {"inherit", "set"} \
            and pol.get("inherit") == "core":
        return "plasma", None
    return "foreign", None


def drop_codex_project_mcp(ctx, prof, registry, errors):
    """The `codex_harness` false half of write_codex_project_mcp, and what Codex off runs for a file the record says
    plasma wrote (it returns None when nothing of plasma's is in it): with the switch off Codex gets nothing
    Claude-style from plasma, so plasma takes out of <project>/.codex/config.toml what it wrote there: the
    `[mcp_servers.<name>]` tables (and their `.env` tables) whose name is a registry server, and the
    [shell_environment_policy] table (with its `.set`) when it has the shape plasma writes for this project
    (drop_codex_policy); one of another shape stays and the line says so, and so does a server that left the registry (_left_registry). Any other table, key and comment
    stays, and so does the file itself: plasma keeps no record of who created it, and Codex may have written
    to it since. The once-ever `.bak` that lib.write_text kept of its first replaced content holds the old
    values (resolved secrets among them), so it goes too when it is plasma's (_bak_verdict), and the edit is
    written without making a new one, which would hold them again. The record of the file goes only when nothing was
    left alone: Codex off reads by it which files to look at. A file that is absent is not created;
    one that does not parse, or holds a registry name in a shape the line reader cannot take out whole, is
    left as it is, its .bak with it, and the line says so. A project_path that is not a directory is the
    writer's error, word for word, so the run exits 1 in both states. Returns a one-line summary, or None."""
    ppath = prof["project_path"]
    if not os.path.isdir(ppath):
        errors.append("codex mcp: project_path does not exist on disk: %s" % ppath)
        return None
    path = os.path.join(ppath, ".codex", "config.toml")
    short = lib.short(path)
    head = "   codex mcp -> %s (%s off: no MCP server written" % (short, "codex_harness" if lib.on("codex") else "codex")
    names = _codex_env_names(prof)
    parts, written, pwhy, unknown = [], None, None, []
    if os.path.lexists(path):
        # Same as the writer: a link anywhere in the path would send the rewrite wherever it points.
        where = os.path.realpath(path)
        if sysutil.canonical(where) != sysutil.canonical(os.path.join(os.path.realpath(ppath), ".codex", "config.toml")):
            return "   ! codex mcp -> %s NOT changed: it resolves to %s" % (short, lib.short(where))
        try:
            with open(path, encoding="utf-8", newline="") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError) as e:
            return head + "; file left alone, it cannot be read as UTF-8: %s)" % e
        new, dropped, why = drop_codex_servers(text, set(registry))
        if why:
            return head + "; file left alone, %s)" % why
        new, policy, pwhy = drop_codex_policy(new, names)
        out = dropped + (["[%s]" % POLICY] if policy else [])
        if out:
            parts.append("plasma's out: %s" % ", ".join(out))
            written = new
        if pwhy:
            parts.append("[%s] left alone, %s" % (POLICY, pwhy))
        unknown = _left_registry(path, new, registry)
        if unknown:
            parts.append("%s left alone, no such server in the registry: plasma's from before, or yours (then write the name without quotes)"
                         % ", ".join("[mcp_servers.%s]" % toml_str(n) for n in unknown))
    state, why = _bak_verdict(ppath, path, registry)
    if state == "unsure":
        parts.append(".bak left alone, %s" % why)
    if written is not None and ctx.apply:
        lib.write_text(path, written, mode=0o600, backup=False)  # before the .bak goes: a failed write keeps both
    clean = ctx.apply and not pwhy and not unknown and state != "unsure"
    if state == "plasma":
        removed = "would be removed"
        if ctx.apply:
            try:
                os.remove(path + ".bak")
                removed = "removed"
            except OSError as e:
                removed, clean = "NOT removed: %s" % e, False
        parts.append(".bak %s (the copy plasma made, it holds what plasma wrote)" % removed)
    if clean:
        owned.record(path, [], True, part="codex")  # nothing of plasma's is left in it
    if not parts:
        return head + ", none of plasma's in it)" if lib.on("codex") else None
    msg = head + "; " + "; ".join(parts) + ")"
    if written is not None:
        msg += " (updated)" if ctx.apply else " (would update)"
    return msg


def secrets_file(root=None):
    """The secret store: credentials/secrets.json of `root` (the machine folder, lib.MACHINE read at call time, when None). Every reader opens it
    directly. config/secrets.json was once a symlink to it that every reader went through; it became a plain copy for ten
    days, so six secrets added since were invisible and nothing errored, and a file symlink cannot be made on Windows without
    Developer Mode. A config/secrets.json still on disk is read by nothing (plasma doctor's `secret store` row names a copy)."""
    return os.path.join(lib.MACHINE if root is None else root, "credentials", "secrets.json")


def load_secrets(root=None, quiet=False):
    """The secrets of the store of `root` without its `_` keys; {} when the store is missing, unreadable or not an object (an
    unreadable one prints lib.read_json's line, one that parses but is not an object a '!' line of its own, unless `quiet`). Callers use the names and pass values on; none prints one."""
    doc = lib.read_json(secrets_file(root), quiet=quiet)
    if not isinstance(doc, dict):
        if not quiet:
            print("  ! credentials/secrets.json is not a JSON object, so no secret resolves")
        return {}
    return {k: v for k, v in doc.items() if not k.startswith("_")}


def secrets_loaded(root=None):
    """Whether the store of `root` loaded as an object: False for one that is missing, unreadable or not an object, whose {} (load_secrets)
    says nothing about any secret. A caller must not take that {} as "every secret is missing" and drop servers on it."""
    return isinstance(lib.read_json(secrets_file(root), default=[], quiet=True), dict)


def load_inputs(cfg):
    """(the registry's servers, the secrets without their `_` keys): the registry read from `cfg`, the secrets from the
    credentials/secrets.json of the machine folder (lib.MACHINE, read now: a toy world sets it, so a toy `cfg` never reaches the real store), after a
    '!!' line when that store is missing. The servers are None when the registry is unreadable, missing, or not an object
    holding a `servers` object: the caller refuses the run (a `[]` registry raised here, at the `.get`)."""
    doc = lib.read_json(os.path.join(cfg, "mcp-registry.json"))
    registry = doc.get("servers") if isinstance(doc, dict) else None
    registry = registry if isinstance(registry, dict) else None
    secrets = load_secrets()
    if not os.path.exists(secrets_file()):
        # The store is lib.MACHINE/credentials (the machine folder ~/.plasma, not the checkout), so without it every ${VAR} is unresolved.
        print("!! credentials/secrets.json is missing, so no secret resolves.")
        print("   Fix: create it as {} with mode 600 (plasma init does) and name each secret there")
        print()
    return registry, secrets


class ClaudeJson:
    """~/.claude.json, which holds every project's MCP servers with their secrets resolved.

    It is loaded ONCE (open), every project mutates this one copy (project), and it is written
    once after the loop, only if the serialized text changed (commit). It once was
    loaded 21 times and written 20 times per run (~38 ms of ~95), all of them on a normal run that
    changed nothing -- and Claude Code writes this same file from every open session, so a write
    that changes nothing is a chance to clobber one for no gain."""

    def __init__(self, path, doc, err, mtime):
        self.path, self.doc, self.err, self.mtime = path, doc, err, mtime
        self.before = lib.dumps(doc)
        self.claims = {}  # project key -> the claims of the servers this run wrote there
        self.apply = False  # set by open(): whether this run writes
        self.done = []  # the arguments of each project() call, for reopened()
        self.repairs = []  # the lines commit() says once the file is written

    @classmethod
    def open(cls, ctx):
        """The document, with its mode asserted and its mtime taken before the load. An unreadable
        file loads as {} and is never written (commit raises it)."""
        path = os.path.join(lib.HOME, ".claude.json")
        # ~/.claude.json holds every MCP server's env with the secrets ALREADY RESOLVED -- that is
        # the point of it, and it is why the file must not be world-readable. Measured:
        # it was mode 644 and seven of the twenty-eight values in credentials/secrets.json appeared
        # in it verbatim, while secrets.json and secrets.env were both
        # 600. Writing it 0600 only fixes it on runs that change something, so the mode is asserted
        # on every run.
        # Its once-ever .bak holds the same secrets. Only a write corrected it (lib.write_text), and
        # most runs write nothing: commit() returns "already current" first, so a 644 .bak beside
        # a current file stayed 644 for good (round 5). Asserted here, beside the file's own mode,
        # so every way commit() ends is covered. The .bak is where lib.write_text puts it, beside
        # the file a link resolves to; only its mode is read.
        for p in loose_secrets(path):
            if ctx.apply:
                lib.chmod(p, 0o600)
            print("%schmod 600 %s (it carries resolved secrets)" % ("" if ctx.apply else "would ", lib.short(p)))

        mtime = os.stat(path).st_mtime_ns if os.path.exists(path) else None
        try:
            doc, err = lib.read_owned(path), None
        except lib.Unreadable as e:
            doc, err = {}, e  # the project loop still runs; the file is never written
        run = cls(path, doc, err, mtime)
        run.apply = ctx.apply
        return run

    def untouched(self):
        """Whether the file is the one open() read."""
        return (os.stat(self.path).st_mtime_ns if os.path.exists(self.path) else None) == self.mtime

    def reopened(self, ctx):
        """The file as it is now, with every project() of this run done again on it, silently: for a write this run caused itself (a
        `claude` it started), which commit() would take for another session's."""
        with contextlib.redirect_stdout(io.StringIO()):
            fresh = ClaudeJson.open(ctx)
            for args in self.done:
                fresh.project(*args)
        return fresh

    def keep_user_scope(self, top):
        """(where the user-scope servers `top` that this run clears are kept, whether they are): user_scope_copy(), 0600 (they hold
        secrets), outside ~/.plasma/state, which an uninstall removes. A name already kept is not overwritten: another definition
        under it is kept beside it as `name-2`, the same one adds nothing. Written only on --apply. A copy that cannot be read is left as it is and not kept: the
        caller then clears nothing."""
        path = user_scope_copy()
        if self.apply:
            try:
                have = lib.read_owned(path)
            except lib.Unreadable as e:
                print("   ! %s is unreadable (%s): left as it is, and the user-scope servers stay in ~/.claude.json this run" % (lib.short(path), e.reason))
                return path, False
            keep = dict(have)
            for name, definition in top.items():
                free, n = name, 2
                while keep.get(free, definition) != definition:
                    free, n = "%s-%d" % (name, n), n + 1
                keep[free] = definition
            if keep != have:
                lib.write_json(path, keep, mode=0o600, newline=True)
        return path, True

    def repair(self, verb, done, what):
        """Say a repair of the document: now that this run would do it, or, in a run that writes, after the write (commit)."""
        if self.apply:
            self.repairs.append("   %s %s" % (done, what))
        else:
            print("   would %s %s" % (verb, what))

    def project(self, prof, sel, registry, secrets, errors):
        """Give one project its servers `sel`, resolved. A secret that does not resolve
        is appended to `errors` and leaves the project's servers as they were."""
        self.done.append((prof, sel, registry, secrets, list(errors)))
        fk = project_key(prof["project_path"])
        # SANDBOX: top-level `mcpServers` is USER scope -> every server there leaks into
        # EVERY project Claude opens. The design assigns every server per-project
        # (via these projects), so user scope must stay EMPTY. Clear it each run so a stray
        # `claude mcp add -s user` / manual edit can't re-leak. Servers wanted
        # by a project remain in that project's own mcpServers below.
        top = self.doc.get("mcpServers") or {}
        if top:
            kept, ok = self.keep_user_scope(top)
            if ok:
                self.repair("move", "moved", "the user-scope MCP servers %s out of ~/.claude.json, where they reach ALL projects (a copy is kept in %s; give "
                            "a server to a project through config/mcp-registry.json)" % (sorted(top.keys()), lib.short(kept)))
                self.doc["mcpServers"] = {}
        projects = self.doc.setdefault("projects", {})
        # INVARIANT: exactly one canonical forward-slash project key. Fold in any duplicate path
        # key (slash, trailing separator; case and drive letter only where the filesystem ignores
        # case -- on Linux `/x/App` is another directory, not a duplicate of `/x/app`).
        # Claude Code's own drive-letter twin is not a duplicate: it writes a Windows folder as both `C:/x` and `c:/x`
        # and reads the trust from `c:/x`, so folding it in asked the trust question every session.
        twins = [k for k in projects if k == drive_twin(fk)]
        dups = [k for k in projects if k != fk and k not in twins and os.path.normcase(written_key(k)) == os.path.normcase(fk)]
        for dk in dups:
            self.repair("fold", "folded", "the duplicate project key %s into %s" % (dk, fk))
            merge_project_entry(projects.setdefault(fk, {}), projects.pop(dk))
        proj = projects.setdefault(fk, {})
        old = list((proj.get("mcpServers") or {}).keys())
        new_ms = {s: resolved_server(s, registry[s], secrets, errors) for s in sel}
        add, rem = diff_keys(old, new_ms.keys())
        print("   claude key:", fk)
        print("   servers +%s  -%s" % (add or "[]", rem or "[]"))
        if not errors:
            for k in [fk] + twins:  # the twin carries the same servers, whichever key Claude Code reads them from
                projects[k]["mcpServers"] = copy.deepcopy(new_ms)
                self.claims[k] = [owned.claim("key", ["projects", k, "mcpServers", s], d, prof.get("project") or "")
                                  for s, d in new_ms.items()]
            self.drop_old_keys(prof, fk)
            # The .mcp.json approval keys are not written here: Claude Code reads them from the
            # project's settings.local.json (plasma/skills.py), and removes them from this entry on
            # its own, so putting them back made every run a write. Neither added nor removed.
            # preserve disabledMcpServers as-is

    def drop_old_keys(self, prof, fk):
        """Take out the servers plasma left where this project (now under `fk`) no longer is, which hold resolved secrets: under each key
        the ownership record claims for it (its link was retargeted, its project_path changed) and under a link's own path. Never
        under a key a project resolves to now. Only a server claimed for this project and unchanged since goes, and an entry left
        with nothing in it; those claims go too. What stays is named on a line."""
        projects, path = self.doc["projects"], prof["project_path"]
        claims = owned.previous(self.path)[0]
        mine = recorded(claims, {prof.get("project") or ""}, [path])
        old = [k for k in sorted({*mine, written_key(path)}) if (k in mine or k in projects) and os.path.normcase(k) != os.path.normcase(fk)]
        free = not_in_use(old, lib.projects().values()) if old else []
        for k in old:
            ours = {c["at"][-1] for c in mine.get(k, []) if owned.unchanged(self.path, c, self.doc)}
            if k in projects and k not in free:
                if ours:
                    print("   servers left under %s, where this project is not: %s (another project is there now)" % (k, ", ".join(sorted(ours))))
                continue
            for s in ours:
                del projects[k]["mcpServers"][s]
            self.claims[k] = [c for c in claims if c.get("part") == "mcp:" + k and c not in mine.get(k, [])]
            left = sorted(projects.get(k, {}).get("mcpServers") or {})
            if left:
                print("   servers left under %s, where this project is not: %s (edited, or not on record as this project's)" % (k, ", ".join(left)))
            elif ours and projects[k] == {"mcpServers": {}}:
                del projects[k]

    def commit(self, ctx):
        """The status line for ~/.claude.json, written when its text changed and nobody else wrote
        the file since open(), then a line for each repair it holds. Raises the lib.Unreadable open() met: that file is never written."""
        if self.err:
            raise self.err
        if lib.dumps(self.doc) == self.before:
            self._record(ctx)
            return "   ~/.claude.json -> already current"
        if ctx.apply and os.path.exists(self.path) and not self.untouched():
            # Every open Claude Code session writes this file too. Writing our copy now would drop
            # whatever that session just saved; the next run starts from the new file instead.
            return "   ~/.claude.json -> changed by another process while generating; not written, next run retries"
        if ctx.apply:
            lib.write_json(self.path, self.doc, mode=0o600, backup=True)
            self._record(ctx)
            return "\n".join(["   ~/.claude.json -> wrote"] + self.repairs)
        return "   ~/.claude.json -> would write"

    def _record(self, ctx):
        """The ownership record (plasma/owned.py) of the servers plasma wrote this run, one part per project
        key: the file is every project's, so a run over one project leaves the others' claims. Only the
        projects this run wrote are touched; only the hash of each definition is kept (it holds secrets)."""
        for fk, claims in self.claims.items():
            owned.record(self.path, claims, ctx.apply, part="mcp:" + fk)
