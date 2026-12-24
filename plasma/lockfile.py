"""config/plasma.lock.json of the stack (~/stack): the versions plasma ships that mise does not install (.apex/durable/toolchain-design.md section 4).

`plasma lock` reads what is on this machine and writes the file; `plasma update --check [--md]` prints it next to the
pins of config/toolchain.json, for release notes. A release is a commit of both, so a newcomer gets the versions
the maintainer runs. Three sections:

  plugins  Claude Code plugins: the newest install of each (installed_plugins.json lists one per project); the
           lock is the stack's own file, `lock_exclude` is gone
  skills   outside skills, from each skills/<name>/NOTICE.md: a repository and a commit, or an npm package
  mcp      the package each `npx` server in config/mcp-registry.json launches, by package (a server's name can
           carry a project's), with the version as written or "floating" (resolving it needs the network, and
           step 5 turns these into pinned tools)
"""
import json
import os
import re

from plasma import lib, toolchain

SECTIONS = ("plugins", "skills", "mcp")
# The three forms of a NOTICE.md in skills/: "From <repo> at commit <sha>", a "- Repository:" and "- Commit:" list,
# and "From the npm package <name>@<version> (".
FROM_COMMIT = re.compile(r"From (https://\S+) at commit ([0-9a-f]{40})")
LIST_REPO = re.compile(r"^- Repository: (https://\S+)", re.M)
LIST_COMMIT = re.compile(r"^- Commit: ([0-9a-f]{40})", re.M)
FROM_NPM = re.compile(r"From the npm package (\S+@\S+) \(")


def path():
    return os.path.join(lib.STACK, "config", "plasma.lock.json")


def dumps(doc):
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def plugins():
    """{"name@market": {"version", "sha"?}}: the entry with the newest lastUpdated of each plugin."""
    raw = lib.read_json(os.path.join(lib.HOME, ".claude", "plugins", "installed_plugins.json"))
    doc = raw.get("plugins") if isinstance(raw, dict) and isinstance(raw.get("plugins"), dict) else {}
    out = {}
    for name, installs in doc.items():
        if not isinstance(installs, list):
            continue
        entries = [e for e in installs if isinstance(e, dict) and "version" in e]
        if not entries:
            continue
        newest = max(entries, key=lambda e: e.get("lastUpdated") if isinstance(e.get("lastUpdated"), str) else "")
        out[name] = {"version": newest["version"]}
        if newest.get("gitCommitSha"):
            out[name]["sha"] = newest["gitCommitSha"]
    return out


def notice(text):
    """The pin a NOTICE.md records, or None."""
    m = FROM_COMMIT.search(text)
    if m:
        return {"repo": m.group(1), "commit": m.group(2)}
    repo, commit = LIST_REPO.search(text), LIST_COMMIT.search(text)
    if repo and commit:
        return {"repo": repo.group(1), "commit": commit.group(1)}
    m = FROM_NPM.search(text)
    return {"npm": m.group(1)} if m else None


def _notices(base, rel=()):
    """[relative folder path] of every folder under `base` that holds a NOTICE.md, down the group folders (skills/<group>/NOTICE.md of a
    suite, skills/<group>/<skill>/NOTICE.md of a copy), `_` and `.` folders left out."""
    out = []
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return out
    for d in names:
        path = os.path.join(base, d)
        if d.startswith(("_", ".")) or not os.path.isdir(path):
            continue
        if os.path.isfile(os.path.join(path, "NOTICE.md")):
            out.append(rel + (d,))
        if len(rel) < 3:
            out += _notices(path, rel + (d,))
    return out


def skills(problems):
    """{skill or group: pin} for each NOTICE.md under skills/ (a flat skill by its name, one in a group or a group's own by its folder path);
    one that records no pin is a line in `problems`."""
    out, base = {}, os.path.join(lib.STACK, "skills")
    for parts in _notices(base):
        name, f = "/".join(parts), os.path.join(base, *parts, "NOTICE.md")
        with open(f, encoding="utf-8") as fh:
            pin = notice(fh.read())
        if pin:
            out[name] = pin
        else:
            problems.append("skills/%s/NOTICE.md names neither a repository with a commit nor an npm package" % name)
    return out


def mcp():
    """{package: version} for the `npx` servers of the registry: the first argument that is no flag, split at the
    version's `@` (a leading one is the scope's), "floating" when there is none or it is `latest`."""
    out = {}
    raw = lib.read_json(os.path.join(lib.STACK, "config", "mcp-registry.json"))
    servers = raw.get("servers") if isinstance(raw, dict) and isinstance(raw.get("servers"), dict) else {}
    for server in servers.values():
        if isinstance(server, dict) and server.get("command") == "npx":
            args = server.get("args")
            if not isinstance(args, list):
                continue
            spec = next((a for a in args if isinstance(a, str) and not a.startswith("-")), None)
            if spec:
                name, _, version = spec.rpartition("@") if "@" in spec[1:] else (spec, "", "")
                out[name] = version if version and version != "latest" else "floating"
    return out


def collect():
    """(the lock document, problems): what this machine has, sorted, every section in it."""
    problems = []
    doc = {"plugins": plugins(), "skills": skills(problems), "mcp": mcp()}
    return dict(sorted(doc.items())), problems


def summary(doc):
    return "%d plugin(s), %d skill(s), %d mcp package(s)" % (
        len(doc.get("plugins", {})), len(doc.get("skills", {})), len(doc.get("mcp", {})))


def changes(old, new):
    """One line per entry that differs between two lock documents. A key outside SECTIONS (a section a release used to
    carry, which collect no longer makes) is a line too, so that `plasma lock --apply` is what drops it."""
    old = old if isinstance(old, dict) else {}
    new = new if isinstance(new, dict) else {}
    out = []
    for sec in SECTIONS + tuple(sorted((set(old) | set(new)) - set(SECTIONS))):
        a, b = old.get(sec), new.get(sec)
        if (isinstance(a, dict) or isinstance(b, dict)) and (a is None or isinstance(a, dict)) and (b is None or isinstance(b, dict)):
            a, b = a or {}, b or {}
            out += ["%s %s: %s -> %s" % (sec, k, a.get(k, "absent"), b.get(k, "absent")) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
        elif a != b:
            out.append("%s: %s -> %s" % (sec, "absent" if a is None else a, "absent" if b is None else b))
    return out


def cmd_lock(a):
    """plasma lock [--apply]: what the lock would say, against what it says; --apply writes it. A skill whose
    NOTICE.md records no pin is a failure and nothing is written: a lock that skips one is not the lock."""
    doc, problems = collect()
    print("saw %s" % summary(doc))
    for p in problems:
        print("! %s" % p)
    if problems:
        return 1
    raw_old = lib.read_json(path())
    old = raw_old if isinstance(raw_old, dict) else {}
    diff = changes(old, doc)
    if not diff and os.path.exists(path()):
        print("config/plasma.lock.json is up to date")
        return 0
    for line in diff:
        print("  " + line)
    if not a.apply:
        print("would write config/plasma.lock.json (%d change(s)); pass --apply" % len(diff))
        return 0
    ok, why = lib.may_write()
    if not ok:
        print(why)
        return 1
    lib.write_text(path(), dumps(doc))
    print("wrote config/plasma.lock.json")
    return 0


def rows():
    """[(section, name, version)]: the mise pins of config/toolchain.json, then the lock's three sections."""
    manifest, _ = toolchain.entries()
    out = [(sec, e["name"], e["version"]) for sec in toolchain.SECTIONS for e in manifest.get(sec, [])
           if sec != "tools" or toolchain.wanted(e)[0]]  # a tool whose `when` is off is not installed
    raw_lock = lib.read_json(path())
    lock = raw_lock if isinstance(raw_lock, dict) else {}
    for name, p in (lock.get("plugins") if isinstance(lock.get("plugins"), dict) else {}).items():
        if not isinstance(p, dict) or not isinstance(p.get("version"), str):
            continue
        sha = p.get("sha")
        out.append(("plugins", name, p["version"] + (" (%s)" % sha[:7] if isinstance(sha, str) and sha else "")))
    for name, p in (lock.get("skills") if isinstance(lock.get("skills"), dict) else {}).items():
        if not isinstance(p, dict):
            continue
        if isinstance(p.get("npm"), str):
            out.append(("skills", name, p["npm"]))
        elif isinstance(p.get("repo"), str) and isinstance(p.get("commit"), str):
            out.append(("skills", name, "%s@%s" % (p["repo"].rsplit("github.com/", 1)[-1], p["commit"][:7])))
    out += [("mcp", name, version) for name, version in (lock.get("mcp") if isinstance(lock.get("mcp"), dict) else {}).items() if isinstance(version, str)]
    return out


def cmd_versions(a):
    """plasma update --check [--md]: the pins, one per line or as a markdown table per section. No lock file is a
    failure: the table would read as complete without it. A stack that pins nothing is a skip, unless a file could not be read."""
    if not os.path.exists(path()):
        print("! no config/plasma.lock.json -- run plasma lock --apply")
        return 1
    table = rows()
    if not table:
        why = toolchain.entries()[1] if os.path.exists(toolchain.MANIFEST) else None
        if why:
            print("! " + why)
        if why or lib.json_or_error(path())[1]:  # rows() has said that the lock cannot be read
            return 1
        print(lib.NOT_ARMED + "config/toolchain.json and config/plasma.lock.json pin nothing")
        return 0
    last = None
    for sec, name, version in table:
        if sec != last:
            print(("\n### %s\n\n| name | version |\n|---|---|" if a.md else "\n%s") % sec)
            last = sec
        print("| %s | %s |" % (name, version) if a.md else "  %s %s" % (name, version))
    return 0
