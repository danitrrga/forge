"""`plasma import` and `plasma export`: skill groups and registry servers move between two stacks of the same shape
(`skills/<group>/`, `config/mcp-registry.json`), with no converter. An import records where each thing came from and the sha256
of each file it took in `config/imports.json`, so `--update` can tell a file upstream changed from one the person edited here.
Profiles, projects, hooks (the gateway and guard), the machine settings and credentials are never taken: a source that holds them is read and they are
named as left out, since a profile's permissions and env would run on the importer's machine."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.parse

from . import lib, mcp, sysutil

IMPORTS = "imports.json"
REGISTRY = "mcp-registry.json"
# What a source may hold that is never taken: (name printed, paths in the source).
LEFT_OUT = (("profiles", ("config/profile-defs",)),
            ("projects", ("config/projects",)),
            ("hooks", ("config/gateway.json", "config/guard")),
            ("plasma.json", ("config/plasma.json",)),
            ("credentials", ("credentials", "config/secrets.json")))
URL = re.compile(r"^([a-z][a-z0-9+.-]*://|[\w.-]+@[\w.-]+:)", re.I)
SECRET_KEY = re.compile(r"key|token|secret|passw|passphrase|auth|credential|bearer|cookie|(?<![a-z])(pat|pwd)(?![a-z])", re.I)
SIG_KEY = re.compile(r"(?<![a-z0-9])(sig|signature)(?![a-z0-9])", re.I)  # a signed URL's `sig=`, `X-Amz-Signature=`; bare "sig" would hit --design, --assign
PASSWORD_FLAG = re.compile(r"passw|passphrase|secret|^pin$|-pin$", re.I)  # a flag whose value is a secret even when it is a number or starts with `/`; --pin-version is none
NOT_SECRET_FLAG = re.compile(r"^no-|-(file|path|dir|jar|domain|id)$", re.I)  # --no-auth, --key-file, --secrets-dir, --cookie-jar, --cookie-domain, --secret-id name no secret
PORT_FLAG = re.compile(r"-port$", re.I)  # --oauth-port names no secret, for a number
WEB = ("http", "https", "ftp", "ftps", "ws", "wss")  # a user before the host of these is often a token
URL_IN_WORD = re.compile(r"[a-z][a-z0-9+.-]*://.*", re.I | re.S)
SCHEME = re.compile(r"^\s*(bearer|basic|token|api-?key|key|bot|oauth)\s+", re.I)
REFERENCE = re.compile(r"""((?<![^\s;,&])[\w.-]+=["']?)?""" + mcp.VARRE.pattern)  # `${NAME}`, with the name it is the value of: `csrf=${NAME}`


class Refused(Exception):
    pass


def sha_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def sha_server(definition):
    return hashlib.sha256(json.dumps(definition, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def group_error(name):
    parts = name.split("/")
    if not name or any(p in ("", ".", "..") or "\\" in p or ":" in p for p in parts):
        return "the group %r is not a folder name under skills/" % name
    return None


def written_out(v):
    """What `v` holds beside its `${NAME}` references, their names and a leading scheme (`Bearer`), "" when that is only marks; all of `v`
    when it has no reference."""
    if not isinstance(v, str):
        return ""
    if not mcp.VARRE.search(v):
        return v
    rest = REFERENCE.sub("", SCHEME.sub("", v))
    return rest if re.search(r"\w", rest) else ""


def url_secret(u):
    """None for a URL with no literal secret in it, else where it sits: "" (a password, or a user on a web or ws URL, git+https too: a token is
    often the user), "?KEY" (a query parameter), "#KEY" (a fragment parameter). A `${VAR}` names a secret, a literal is one;
    a URL that does not parse is refused (the check fails closed)."""
    try:
        parts = urllib.parse.urlsplit(u)
        if written_out(parts.password) or (written_out(parts.username) and parts.scheme.lower().rsplit("+", 1)[-1] in WEB):  # git+https is https
            return ""
    except ValueError:
        return ""
    for mark, params in (("?", parts.query), ("#", parts.fragment)):
        for k, v in urllib.parse.parse_qsl(params, keep_blank_values=True):
            if (SECRET_KEY.search(k) or SIG_KEY.search(k)) and written_out(v):
                return mark + k
    return None


def literal_secret(name, definition):
    """The field (`servers.NAME.env.KEY`, `.args[N]`, `.url?KEY`, `.url#KEY`) holding a secret value written out, or None: a `${VAR}`
    names a secret, a literal is one. Looked at: env and headers values (under a secret-looking key, a cookie is one; or holding a URL with a secret in it), args (the value
    after a secret-looking flag, a `key=value` word whose key looks secret, an `Authorization: value` or `Cookie: value` header word,
    and each word that is a URL or holds one, as the url is) and the url (url_secret)."""
    def secret_value(flag, v):  # a secret-looking flag and a literal that is not a URL, a path, a port or a switch-off flag
        v = written_out(v)
        if not ((SECRET_KEY.search(flag) or PASSWORD_FLAG.search(flag)) and v) or NOT_SECRET_FLAG.search(flag):
            return False
        if URL_IN_WORD.match(v) and not PASSWORD_FLAG.search(flag):  # `--auth-url=https://h`: the url check judges it; a password is a value even if it looks like a URL
            return False
        if PORT_FLAG.search(flag) and v.isdigit():
            return False
        return bool(PASSWORD_FLAG.search(flag)) or not (v.isdigit() or v.startswith(("/", "~", "./")))

    def header(word):  # an HTTP header written as one word: `Authorization: Bearer x`, `Cookie: a=b`
        m = re.match(r"^\s*([\w-]+)\s*:\s*(\S.*)$", word)
        return bool(m) and bool(SECRET_KEY.search(m.group(1))) and bool(written_out(m.group(2)))
    for block in ("env", "headers"):
        for k, v in (definition.get(block) or {}).items():
            found = URL_IN_WORD.search(v) if isinstance(v, str) else None  # a URL in a value, whatever its key is called: DATABASE_URL=postgresql://u:pw@h/db
            if (SECRET_KEY.search(str(k)) and written_out(v)) or (found and url_secret(found.group(0)) is not None):
                return "servers.%s.%s.%s" % (name, block, k)
    args = definition.get("args")
    for i, word in enumerate(args if isinstance(args, list) else []):
        if not isinstance(word, str):
            continue
        flag, eq, value = word.lstrip("-").partition("=")
        if header(word) or (eq and header(value)):
            return "servers.%s.args[%d]" % (name, i)
        found = URL_IN_WORD.search(word)
        if found:  # a URL in the word, bare, after `--url=` or later: its own secrets are url_secret's
            if url_secret(found.group(0)) is not None:
                return "servers.%s.args[%d]" % (name, i)
            if found.start() == 0:  # the word is the URL: `https://h/key/x?a=b` is no `key=value`; any other word still gets the test below
                continue
        if eq and secret_value(flag, value):
            return "servers.%s.args[%d]" % (name, i)
        if word.startswith("-") and not eq and i + 1 < len(args) and secret_value(flag, args[i + 1]) and not args[i + 1].startswith("-"):
            return "servers.%s.args[%d]" % (name, i + 1)
    url = definition.get("url")
    if isinstance(url, str):
        where = url_secret(url)
        if where is not None:
            return "servers.%s.url%s" % (name, where)
    return None


def group_files(root, group):
    """{path inside the group: absolute path} of the files of `root/skills/group`; a link is not followed, and a group reached through
    one (skills/ or a folder on the way) is Refused: the files behind it would be copied into the stack and pushed."""
    base = os.path.join(root, "skills", *group.split("/"))
    skills = os.path.join(os.path.realpath(root), "skills")
    here = root
    for part in ["skills"] + group.split("/"):
        here = os.path.join(here, part)
        if os.path.islink(here):
            raise Refused("skills/%s is behind a link (%s) -- a group is taken only from real folders inside the source" % (group, part))
    if not sysutil.same(os.path.realpath(os.path.join(root, "skills")), skills) or not sysutil.is_inside(base, skills):
        raise Refused("skills/%s leads outside %s/skills -- a group is taken only from real folders inside the source" % (group, root))
    found = {}

    def linked(p):  # a Windows junction is neither islink nor followed by os.walk's own check
        return os.path.islink(p) or getattr(os.path, "isjunction", lambda _: False)(p)
    for d, dirs, files in os.walk(base):
        dirs[:] = [x for x in dirs if not linked(os.path.join(d, x))]
        for n in files:
            p = os.path.join(d, n)
            if not linked(p) and sysutil.is_inside(p, base):
                found[os.path.relpath(p, base).replace(os.sep, "/")] = p
    return found


def read_registry(root):
    doc = lib.read_json(os.path.join(root, "config", REGISTRY), quiet=True)
    servers = doc.get("servers") if isinstance(doc, dict) else None
    return doc if isinstance(doc, dict) else {}, servers if isinstance(servers, dict) else {}


def gather(root, groups, servers):
    """({group: files}, {server: definition}) for what was asked of `root`; raises Refused on the first thing wrong: an unknown
    group or server, a group with no file, a server with a literal secret (nothing is written before this passes)."""
    files, defs = {}, {}
    for g in groups:
        why = group_error(g)
        if why:
            raise Refused(why)
        files[g] = group_files(root, g)
        if not files[g]:
            raise Refused("no skills/%s with files" % g)
    _, have = read_registry(root)
    for s in servers:
        if s.startswith("_") or not isinstance(have.get(s), dict):
            raise Refused("no server %s in config/mcp-registry.json" % s)
        field = literal_secret(s, have[s])
        if field:
            raise Refused("%s holds a literal secret; write it as ${VAR} and keep the value in credentials/secrets.json" % field)
        defs[s] = have[s]
    return files, defs


def local_label(folder):
    """What imports.json (tracked, pushed) records for a local source: `~/...` under HOME, else the folder's name and a short hash of its
    real path (two folders of one name are two sources, a link to a folder and the folder are one, as lib.portable has it); never an
    absolute path."""
    shown = lib.portable(folder)
    if shown.startswith("~"):
        return shown
    real = os.path.realpath(folder)
    tag = hashlib.sha256(os.path.normcase(real).encode()).hexdigest()[:8]
    return "%s@%s" % (os.path.basename(real.rstrip("/\\")) or "source", tag)


def has_userinfo(src):
    """True for a URL that carries a secret: a password, any user on a web URL (a token is often the user), or a query or fragment
    (`?private_token=...`); a clone URL needs none of them."""
    parts = urllib.parse.urlsplit(src)
    return bool(parts.password) or (bool(parts.username) and parts.scheme.lower() in WEB) or bool(parts.query or parts.fragment)


def resolve(src):
    """(folder, where it came from, commit or None, temporary folder to delete or None). A git URL is cloned shallow."""
    if os.path.isdir(src):
        folder = os.path.abspath(src)
        commit = None
        if os.path.exists(os.path.join(folder, ".git")):
            r = subprocess.run(["git", "-C", folder, "rev-parse", "HEAD"], capture_output=True, text=True, env=lib.git_env())
            commit = r.stdout.strip() or None if r.returncode == 0 else None
        return folder, local_label(folder), commit, None
    if not URL.match(src):
        raise Refused("the source is neither a folder nor a git URL")
    if has_userinfo(src):
        raise Refused("the URL carries a user, a password, a query or a fragment; imports.json would record it and the stack is pushed -- "
                      "leave it out of the URL and let a git credential helper supply it")
    tmp = tempfile.mkdtemp(prefix="plasma-import-")
    r = subprocess.run(["git", "clone", "-q", "--depth", "1", "--", src, tmp], capture_output=True, text=True, env=lib.git_env())
    if r.returncode:
        sysutil.rmtree(tmp, ignore_errors=True)
        raise Refused("git clone %s failed: %s" % (src, r.stderr.strip() or "exit %d" % r.returncode))
    head = subprocess.run(["git", "-C", tmp, "rev-parse", "HEAD"], capture_output=True, text=True, env=lib.git_env()).stdout.strip()
    return tmp, src, head or None, tmp


def left_out(root):
    return [name for name, paths in LEFT_OUT if any(os.path.exists(os.path.join(root, p)) for p in paths)]


def put_file(src, dst):
    lib.check_store_write(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst)


def take_group(group, files, recorded, dest_root, say, apply=True):
    """Brings `files` of one group into the stack: a file the person edited (its sha is not the recorded one) stays and is named;
    a file upstream dropped goes only when unedited. Returns the new record {path: sha}."""
    base = os.path.join(dest_root, "skills", *group.split("/"))
    new = {}
    for rel, path in sorted(files.items()):
        dst, up = os.path.join(base, *rel.split("/")), sha_file(path)
        have = sha_file(dst) if os.path.isfile(dst) else None
        label = "skills/%s/%s" % (group, rel)
        if have == up:
            new[rel] = up
        elif rel in recorded and have is None:
            say("kept: %s (removed here, not restored)" % label)
            new[rel] = recorded[rel]
        elif have is None or recorded.get(rel) == have:
            if apply:
                put_file(path, dst)
            new[rel] = up
            say("%s: %s" % ("updated" if have else "added", label))
        else:
            say("kept: %s (edited here, upstream differs)" % label)
            if rel in recorded:
                new[rel] = recorded[rel]
    for rel, old in sorted(recorded.items()):
        if rel in files:
            continue
        dst = os.path.join(base, *rel.split("/"))
        if not os.path.isfile(dst):
            continue
        if sha_file(dst) == old:
            if apply:
                lib.check_store_write(dst)
                os.remove(dst)
            say("removed: skills/%s/%s (gone upstream)" % (group, rel))
        else:
            say("kept: skills/%s/%s (edited here, gone upstream)" % (group, rel))
            new[rel] = old
    return new


def take_server(name, definition, recorded, registry, say):
    """The record (sha) for server `name` after the same rule as a file; the registry dict is changed in place."""
    up = sha_server(definition)
    have = sha_server(registry[name]) if name in registry else None
    if have == up:
        return up
    if have is None or recorded == have:
        registry[name] = definition
        say("%s: servers.%s" % ("updated" if have else "added", name))
        return up
    say("kept: servers.%s (edited here, upstream differs)" % name)
    return recorded


def cmd_import(a):
    groups, servers = a.group or [], a.server or []
    if not groups and not servers:
        print("! plasma import: name what to take: --group NAME and/or --server NAME")
        return 2
    if a.apply:
        ok, why = lib.may_write()
        if not ok:
            print(why)
            return 1
    tmp = None
    try:
        root, source, commit, tmp = resolve(a.source)
        files, defs = gather(root, groups, servers)
        doc = lib.read_json(lib.stack_dir("config", IMPORTS), quiet=True)
        entry = (doc.get("imports") or {}).get(source) or {}
        again = [g for g in groups if g in (entry.get("groups") or {})] + [s for s in servers if s in (entry.get("servers") or {})]
        if again and not a.update:
            raise Refused("%s already imported from %s -- run it again with --update to take upstream's changes" % (", ".join(again), source))
        say = print if a.apply else (lambda line: print("would " + line))
        rec_groups, rec_servers = dict(entry.get("groups") or {}), dict(entry.get("servers") or {})
        for g in groups:
            rec_groups[g] = take_group(g, files[g], rec_groups.get(g) or {}, lib.STACK, say, a.apply)
        if servers:
            reg_doc, registry = read_registry(lib.STACK)
            registry = dict(registry)
            for s in servers:
                rec_servers[s] = take_server(s, defs[s], rec_servers.get(s), registry, say)
            reg_doc["servers"] = registry
            if a.apply:
                lib.write_json(lib.stack_dir("config", REGISTRY), reg_doc, newline=True)
        record = {"source": source, "commit": commit, "groups": rec_groups, "servers": rec_servers}
        doc.setdefault("imports", {})[source] = record
        if a.apply:
            lib.write_json(lib.stack_dir("config", IMPORTS), doc, newline=True)
        out = left_out(root)
        if out:
            print("left out, never taken: %s" % ", ".join(out))
        if not a.apply:
            print("dry-run: nothing written; pass --apply")
        return 0
    except Refused as e:
        print("! plasma import: %s" % e)
        return 1
    finally:
        if tmp:
            sysutil.rmtree(tmp, ignore_errors=True)


def cmd_export(a):
    groups, servers = a.group or [], a.server or []
    if not groups and not servers:
        print("! plasma export: name what to write: --group NAME and/or --server NAME")
        return 2
    try:
        if os.path.exists(a.out) and (not os.path.isdir(a.out) or os.listdir(a.out)):
            raise Refused("%s exists and is not an empty folder -- nothing written" % a.out)
        files, defs = gather(lib.STACK, groups, servers)
        for g in groups:
            for rel, path in files[g].items():
                put_file(path, os.path.join(a.out, "skills", *g.split("/"), *rel.split("/")))
        if servers:
            lib.write_json(os.path.join(a.out, "config", REGISTRY), {"servers": defs}, newline=True)
        print("wrote %s: %s" % (a.out, ", ".join(["skills/%s" % g for g in groups] + ["servers.%s" % s for s in servers])))
        return 0
    except Refused as e:
        print("! plasma export: %s" % e)
        return 1
