#!/usr/bin/env python3
"""Step 3a of .apex/durable/toolchain-design.md: `plasma lock` records, in config/plasma.lock.json, the versions mise does not
install (Claude Code plugins, outside skills, the npx MCP packages), and `plasma update --check [--md]`
(was `plasma versions`) prints those and the mise tool pins together, for release notes.

The world is a toy HOME and a toy checkout under /tmp, set into lib.ROOT, lib.HOME and toolchain.MANIFEST: nothing
of this machine is read. Every number a test expects is a count of fixtures it wrote, so a lock that looked at
nothing cannot match.

Seen failing on 94fab40, before plasma/lockfile.py existed: "ImportError: cannot import name 'lockfile' from
'plasma'" (every case). Controls on the finished code, each put back afterwards, are in the commit message:
newest plugin entry chosen by the wrong key, a NOTICE form left unparsed, the unparsable-skill failure removed,
the sort removed, the dry-run writing.

GSD is not part of the lock. Seen failing against the code that still read the runtime's VERSION file, with one
(9.9.9) in the toy HOME: "no gsd key, whatever a gsd-core/VERSION holds = {'gsd': '9.9.9'}, want {}". And, with
SECTIONS already without `gsd` but `changes` unchanged, a lock file that still carries a `gsd` key was "up to date"
and the key could never leave: "a stale gsd key in the lock: the dry-run names it = (0, False), want (0, True)"."""
import contextlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
import sandbox  # noqa: E402
from plasma import cli, lib, lockfile, toolchain  # noqa: E402
# The cases switch consent on and test what plasma does with them; off Linux plasma does none of it
# (lib.LINUX_ONLY_INTEGRATIONS, whose gate tests/test_lib.py and tests/test_adapter_claude.py test): here they run as on Linux.
lib.LINUX_ONLY_INTEGRATIONS = ()

failures = []


def want(label, got, expected):
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


top = sandbox.mkdtemp("lockfile-test-")
# The two homes (14.2): the lock is the stack's file, `root` is the stack `<stack>`; the engine is `~/.plasma/engine`.
home = os.path.join(top, "home")
root = sandbox.stack_of(home)
lib.ROOT, lib.HOME = os.path.join(home, ".plasma", "engine"), home
lib.STACK, lib.MACHINE = root, os.path.join(home, ".plasma")
toolchain.MANIFEST = os.path.join(root, "config", "toolchain.json")
lib.SETTINGS = os.path.join(root, "config", "plasma.json")
lib.settings.cache_clear()
lib.may_write = lambda: (True, "")  # the toy checkout is not the installed one
LOCK = os.path.join(root, "config", "plasma.lock.json")
SHA_A, SHA_B = "a" * 40, "b" * 40
want("the lock's path is the stack's file, in no other home", (lockfile.path(), lockfile.path().startswith(lib.STACK + os.sep)),
     (os.path.join(lib.STACK, "config", "plasma.lock.json"), True))

# plugins: three installs of one plugin, listed so that the newest by lastUpdated is neither the first, the last
# nor the highest version; one plugin with no sha; the plugins listed out of order.
put(os.path.join(home, ".claude", "plugins", "installed_plugins.json"), json.dumps({"version": 2, "plugins": {
    "zeta@market": [{"version": "9.0.0", "lastUpdated": "1999-01-01T00:00:00Z"}],
    "alpha@market": [
        {"version": "2.0.0", "gitCommitSha": SHA_A, "lastUpdated": "1999-08-01T00:00:00Z"},
        {"version": "1.5.0", "gitCommitSha": SHA_B, "lastUpdated": "1999-10-01T00:00:00Z"},
        {"version": "1.0.0", "gitCommitSha": SHA_A, "lastUpdated": "1999-09-01T00:00:00Z"}],
    "private@market": [{"version": "3.0.0", "lastUpdated": "1999-10-02T00:00:00Z"}],
    "beta@market": [{"version": "0.1.0", "lastUpdated": "1999-10-02T00:00:00Z"}]}}))
# skills: the three NOTICE forms in the vendored set, and a skill with none (not third-party: left out)
put(os.path.join(root, "skills", "one", "NOTICE.md"),
    "From https://github.com/o/r at commit %s, skills/one.\n\nUnchanged.\n" % SHA_A)
put(os.path.join(root, "skills", "two", "NOTICE.md"),
    "# Notice\n\n- Repository: https://github.com/o/s\n- Commit: %s\n- Upstream path: skills/two/SKILL.md\n" % SHA_B)
put(os.path.join(root, "skills", "three", "NOTICE.md"),
    "From the npm package pkg-x@6.5.0 (https://www.npmjs.com/package/pkg-x/v/6.5.0, dist.integrity sha512-abc==), skills/three.\n")
put(os.path.join(root, "skills", "mine", "SKILL.md"), "plasma's own\n")
put(os.path.join(home, ".claude", "gsd-core", "VERSION"), "9.9.9")  # bait: the lock no longer reads it
put(os.path.join(root, "config", "mcp-registry.json"), json.dumps({"servers": {
    "pinned": {"command": "npx", "args": ["-y", "@scope/pkg-p@1.3.0"]},
    "floating": {"command": "npx", "args": ["-y", "@scope/pkg-f@latest", "--flag"]},
    "bare": {"command": "npx", "args": ["-y", "pkg-b", "mcp"]},
    "remote": {"command": "npx", "args": ["-y", "mcp-remote", "https://example.invalid/mcp"]},
    "script": {"command": "python", "args": ["x.py"]}, "url": {"url": "https://example.invalid"}}}))
# the lock is the stack's own file and never published: every installed plugin is in it, and `lock_exclude` is gone
# Red before the move: "want <stack>/config/plasma.lock.json, got <engine>/config/plasma.lock.json" (the first lock case)
put(lib.SETTINGS, json.dumps({}))
put(toolchain.MANIFEST, json.dumps({"tools": [{"name": "node", "version": "26.12.1", "why": "runtime"},
                                              {"name": "pipx:optional", "version": "1.0", "why": "w", "when": {"integration": "agy"}}],
                                    "pip": [{"name": "PyYAML", "version": "6.0.3", "why": "yaml"}]}))

doc, problems = lockfile.collect()
want("problems with every NOTICE parseable", problems, [])
want("plugins: the newest entry of each, none left out", doc.get("plugins"),
     {"alpha@market": {"version": "1.5.0", "sha": SHA_B}, "beta@market": {"version": "0.1.0"}, "private@market": {"version": "3.0.0"},
      "zeta@market": {"version": "9.0.0"}})
want("skills: the three NOTICE forms, and not a skill with none", doc.get("skills"), {
    "one": {"repo": "https://github.com/o/r", "commit": SHA_A},
    "two": {"repo": "https://github.com/o/s", "commit": SHA_B},
    "three": {"npm": "pkg-x@6.5.0"}})
want("no gsd key, whatever a gsd-core/VERSION holds", {k: v for k, v in doc.items() if k == "gsd"}, {})
want("mcp: by package, not by the server's name (a project's name must not reach the lock); a version as written, else floating",
     doc.get("mcp"), {"@scope/pkg-p": "1.3.0", "@scope/pkg-f": "floating", "pkg-b": "floating", "mcp-remote": "floating"})
want("collect is deterministic: the same document twice, keys sorted", (lockfile.dumps(doc) == lockfile.dumps(lockfile.collect()[0]),
     list(doc.get("skills", {})) == sorted(doc.get("skills", {}))), (True, True))

# a NOTICE that names neither a commit nor an npm package is a problem named by skill, not a silent gap
put(os.path.join(root, "skills", "odd", "NOTICE.md"), "Taken from somewhere, trust me.\n")
_, problems = lockfile.collect()
want("an unparseable NOTICE is named", [p for p in problems if "odd" in p and "NOTICE.md" in p] != [], True)


def run(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = fn(*args)
    return code, out.getvalue()


import argparse  # noqa: E402


def versions(md=False):
    """plasma update --check [--md], through the real parser (the old `plasma versions` is gone)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = cli.main(["update", "--check"] + (["--md"] if md else []))
        except SystemExit as ex:
            code = ex.code
    return code, out.getvalue()


code, out = run(lockfile.cmd_lock, argparse.Namespace(apply=True))
want("lock --apply with an unparseable NOTICE: exit 1 and nothing written", (code, os.path.exists(LOCK)), (1, False))
want("the failure names the skill", "odd" in out, True)
os.remove(os.path.join(root, "skills", "odd", "NOTICE.md"))

code, out = run(lockfile.cmd_lock, argparse.Namespace(apply=False))
want("lock (a dry-run): exit 0, writes nothing, says how much it saw",
     (code, os.path.exists(LOCK), "4 plugin(s), 3 skill(s), 4 mcp package(s)" in out and "gsd" not in out, "would write" in out), (0, False, True, True))
code, out = run(lockfile.cmd_lock, argparse.Namespace(apply=True))
written = json.load(open(LOCK)) if os.path.exists(LOCK) else {}
want("lock --apply writes the document, plugins in sorted order on disk", (code, written, list(written.get("plugins", {}))),
     (0, doc, ["alpha@market", "beta@market", "private@market", "zeta@market"]))
code, out = run(lockfile.cmd_lock, argparse.Namespace(apply=False))
want("lock again: up to date", (code, "up to date" in out), (0, True))
# A lock written before GSD left carries a `gsd` key: the next lock names it and drops it, and is then up to date.
put(LOCK, lockfile.dumps(dict(doc, gsd="1.42.3")))
code, out = run(lockfile.cmd_lock, argparse.Namespace(apply=False))
want("a stale gsd key in the lock: the dry-run names it", (code, "gsd: 1.42.3 -> absent" in out), (0, True))
code, out = run(lockfile.cmd_lock, argparse.Namespace(apply=True))
want("a stale gsd key in the lock: --apply drops it", (code, json.load(open(LOCK))), (0, doc))
code, out = run(lockfile.cmd_lock, argparse.Namespace(apply=False))
want("a stale gsd key dropped: up to date", (code, "up to date" in out), (0, True))

# The lock on disk is the clean one. Put the legacy `gsd` key back first, so "no gsd row" is asserted against a lock
# that carries one (a clean lock has nothing to show), and the other rows are compared with the clean lock's.
# Control: with rows() appending ("gsd", "gsd", lock["gsd"]) this printed
#   FAIL versions with a legacy gsd key in the lock: no gsd row, the other rows unchanged = (False, [('gsd', 'gsd', '1.42.3')], False), want (True, [], False)
clean_rows, clean_out = lockfile.rows(), versions()[1]
put(LOCK, lockfile.dumps(dict(doc, gsd="1.42.3")))
want("versions with a legacy gsd key in the lock: no gsd row, the other rows unchanged",
     (lockfile.rows() == clean_rows, [r for r in lockfile.rows() if "gsd" in r[0] + r[1]], "1.42.3" in clean_out), (True, [], False))
code, out = versions()
want("versions with a legacy gsd key: the printed table is the clean one", (code, out == clean_out, "gsd" in out, "1.42.3" in out), (0, True, False, False))
code, out = versions()
want("versions: tools, pip and the lock together",
     (code, "node 26.12.1" in out, "PyYAML 6.0.3" in out, "alpha@market 1.5.0" in out, "one " in out, "gsd" in out, "pkg-p 1.3.0" in out), (0, True, True, True, True, False, True))
want("versions: a tool whose `when` is off is not listed (it is not installed)", "pipx:optional" in out, False)
put(lib.SETTINGS, json.dumps({"integrations": {"agy": True}}))
lib.settings.cache_clear()
want("versions: ... and is listed once its integration is on", "pipx:optional 1.0" in versions()[1], True)
put(lib.SETTINGS, json.dumps({}))
lib.settings.cache_clear()
code, out = versions(True)
want("versions --md: a markdown table", (code, "| node | 26.12.1 |" in out, "| alpha@market | 1.5.0 (bbbbbbb) |" in out), (0, True, True))
if os.path.exists(LOCK):
    os.remove(LOCK)
code, out = versions()
want("versions with no lock file: exit 1 naming plasma lock", (code, "plasma lock" in out), (1, True))

# A machine with nothing to record: `plasma lock --apply` writes the file with its empty sections, so `plasma update --check` does not ask for
# it again. Red before: "... = (0, False, 'config/plasma.lock.json is up to date'), want (0, True, 'wrote config/plasma.lock.json')".
real_home, real_stack = lib.HOME, lib.STACK
lib.HOME, lib.STACK = os.path.join(top, "bare-home"), os.path.join(top, "bare-home", "stack")
os.makedirs(os.path.join(lib.STACK, "config"))
code, out = run(lockfile.cmd_lock, argparse.Namespace(apply=False))
want("lock (a dry-run) with nothing to record and no file: says it would write it", (code, os.path.exists(lockfile.path()), "would write" in out), (0, False, True))
code, out = run(lockfile.cmd_lock, argparse.Namespace(apply=True))
want("lock --apply with nothing to record writes the file", (code, os.path.exists(lockfile.path()), out.splitlines()[-1]), (0, True, "wrote config/plasma.lock.json"))
want("... with its empty sections", json.load(open(lockfile.path())) if os.path.exists(lockfile.path()) else None, {"mcp": {}, "plugins": {}, "skills": {}})
want("... and update --check asks for it no more", "plasma lock --apply" in versions()[1], False)
# Nothing pinned is a skip. Red before: "= (1, '! nothing to show: config/toolchain.json and config/plasma.lock.json are both empty')".
real_manifest, toolchain.MANIFEST = toolchain.MANIFEST, os.path.join(lib.STACK, "config", "toolchain.json")
want("... and update --check is a skip", (versions()[0], versions()[1].strip()),
     (0, lib.NOT_ARMED + "config/toolchain.json and config/plasma.lock.json pin nothing"))
# A file that cannot be read pins nothing that anybody knows of: still a failure.
put(lockfile.path(), "{")
want("... but not over a lock that cannot be read", versions()[0], 1)
put(lockfile.path(), "{}")
put(toolchain.MANIFEST, "{")
want("... nor over a list that cannot be read", versions()[0], 1)
os.remove(toolchain.MANIFEST)
toolchain.MANIFEST = real_manifest
put(lockfile.path(), lockfile.dumps({"mcp": {}, "plugins": {}, "skills": {}}))
want("... and a second lock is up to date", "up to date" in run(lockfile.cmd_lock, argparse.Namespace(apply=False))[1], True)
lib.HOME, lib.STACK = real_home, real_stack

# Non-object JSON in installed_plugins.json, mcp-registry.json and config/plasma.lock.json returns cleanly
# with empty sections instead of crashing with AttributeError (each reader checked independently).
# Red on 502ab18 (19 failures across plugins/mcp/cmd_lock/rows):
#   FAIL plugins() with non-object JSON ([]) = ("AttributeError: 'list' object has no attribute 'get'", None), want (None, {})
#   FAIL mcp() with non-object JSON ([]) = ("AttributeError: 'list' object has no attribute 'get'", None), want (None, {})
#   FAIL plugins() with non-list / empty installs = ("AttributeError: 'str' object has no attribute 'get'", None), want (None, {})
#   FAIL mcp() with non-dict server entry = ("AttributeError: 'str' object has no attribute 'get'", None), want (None, {})
#   FAIL cmd_lock() with non-object lock ([]) = ("AttributeError: 'list' object has no attribute 'get'", None), want (None, 0)
#   FAIL rows() with non-object lock ([]) = ("AttributeError: 'list' object has no attribute 'get'", False), want (None, True)
#   FAIL rows() with non-dict lock sections = ("AttributeError: 'list' object has no attribute 'items'", False), want (None, True)
plugins_path = os.path.join(home, ".claude", "plugins", "installed_plugins.json")
reg_path = os.path.join(root, "config", "mcp-registry.json")


def try_call(fn, *args):
    try:
        return fn(*args), None
    except Exception as ex:
        return None, "%s: %s" % (type(ex).__name__, ex)


for bad_json in ("[]", "null", '"x"', "42"):
    put(plugins_path, bad_json)
    val, err = try_call(lockfile.plugins)
    want("plugins() with non-object JSON (%s)" % bad_json, (err, val), (None, {}))
    put(reg_path, bad_json)
    val, err = try_call(lockfile.mcp)
    want("mcp() with non-object JSON (%s)" % bad_json, (err, val), (None, {}))
put(plugins_path, json.dumps({"plugins": {"bad-str@m": "nope", "empty@m": []}}))
val, err = try_call(lockfile.plugins)
want("plugins() with non-list / empty installs", (err, val), (None, {}))
put(reg_path, json.dumps({"servers": {"bad": "not-a-dict"}}))
val, err = try_call(lockfile.mcp)
want("mcp() with non-dict server entry", (err, val), (None, {}))
# Valid inputs for collect() so cmd_lock() reaches reading config/plasma.lock.json even before plugins/mcp are fixed.
put(plugins_path, "{}")
put(reg_path, "{}")
for bad_json in ("[]", "null", '"x"', "42"):
    put(LOCK, bad_json)
    val, err = try_call(run, lockfile.cmd_lock, argparse.Namespace(apply=False))
    want("cmd_lock() with non-object lock (%s)" % bad_json, (err, val and val[0]), (None, 0))
    val, err = try_call(lockfile.rows)
    want("rows() with non-object lock (%s)" % bad_json,
         (err, val is not None and not any(r[0] in ("plugins", "skills", "mcp") for r in val)), (None, True))
put(LOCK, json.dumps({"plugins": [], "skills": None, "mcp": 42}))
val, err = try_call(lockfile.rows)
want("rows() with non-dict lock sections",
     (err, val is not None and not any(r[0] in ("plugins", "skills", "mcp") for r in val)), (None, True))

# Inner shape hardening: mixed lastUpdated types, bad npx args, non-dict sections in changes(),
# and malformed entries inside dict sections in rows().
# Red on 3ec0431 (6 failures):
#   FAIL plugins() with mixed lastUpdated types and non-dict install items = ("TypeError: '>' not supported between instances of 'int' and 'NoneType'", None), ...
#   FAIL mcp() with None, non-list, and non-string args = ("TypeError: 'NoneType' object is not iterable", None), ...
#   FAIL changes() with non-dict sections in old vs dict in new = ("AttributeError: 'list' object has no attribute 'get'", False), ...
#   FAIL changes() with dict in old vs non-dict in new = ("AttributeError: 'list' object has no attribute 'get'", False), ...
#   FAIL changes() with non-dict in old vs empty dict in new reports diff = ("AttributeError: 'list' object has no attribute 'get'", False), ...
#   FAIL rows() skips malformed lock entries and keeps valid ones = ("TypeError: string indices must be integers, not 'str'", []), ...
put(plugins_path, json.dumps({"plugins": {
    "mixed@m": [
        "not-a-dict",
        {"version": "1.0.0", "lastUpdated": None},
        {"version": "2.0.0", "lastUpdated": 999999},
        {"version": "3.0.0", "lastUpdated": "1999-11-01T00:00:00Z"},
    ],
    "all-bad-ts@m": [
        {"version": "0.1.0", "lastUpdated": None},
        {"version": "0.2.0", "lastUpdated": 123},
    ],
}}))
val, err = try_call(lockfile.plugins)
want("plugins() with mixed lastUpdated types and non-dict install items",
     (err, val), (None, {"mixed@m": {"version": "3.0.0"}, "all-bad-ts@m": {"version": "0.1.0"}}))

put(reg_path, json.dumps({"servers": {
    "none-args": {"command": "npx", "args": None},
    "str-args": {"command": "npx", "args": "not-a-list"},
    "int-args": {"command": "npx", "args": 42},
    "mixed-args": {"command": "npx", "args": ["-y", None, 123, "@scope/ok@1.2.3"]},
    "only-bad-args": {"command": "npx", "args": [None, 123]},
}}))
val, err = try_call(lockfile.mcp)
want("mcp() with None, non-list, and non-string args", (err, val), (None, {"@scope/ok": "1.2.3"}))

val, err = try_call(lockfile.changes,
                    {"plugins": ["bad"], "mcp": 42},
                    {"plugins": {"p@m": {"version": "1.0"}}, "mcp": {"pkg": "1.0"}})
want("changes() with non-dict sections in old vs dict in new",
     (err, bool(val and len(val) == 2 and any("plugins:" in line for line in val) and any("mcp:" in line for line in val))),
     (None, True))
val, err = try_call(lockfile.changes, {"plugins": {"p@m": {"version": "1.0"}}}, {"plugins": ["bad"]})
want("changes() with dict in old vs non-dict in new",
     (err, bool(val and len(val) == 1 and "plugins:" in val[0])), (None, True))
val, err = try_call(lockfile.changes, {"plugins": ["bad"]}, {"plugins": {}})
want("changes() with non-dict in old vs empty dict in new reports diff",
     (err, bool(val and len(val) == 1 and "plugins:" in val[0])), (None, True))

put(LOCK, json.dumps({
    "plugins": {
        "bad-str@m": "not-a-dict",
        "no-ver@m": {"sha": SHA_A},
        "int-ver@m": {"version": 123},
        "int-sha@m": {"version": "1.0.0", "sha": 1234567},
        "good@m": {"version": "2.0.0", "sha": SHA_A},
    },
    "skills": {
        "bad-str": "not-a-dict",
        "empty": {},
        "bad-commit": {"repo": "https://github.com/o/r", "commit": 123},
        "good-npm": {"npm": "pkg@1.0.0"},
        "good-git": {"repo": "https://github.com/o/r", "commit": SHA_A},
    },
    "mcp": {
        "bad-ver": 123,
        "good-pkg": "1.0.0",
    },
}))
val, err = try_call(lockfile.rows)
lock_rows = [r for r in (val or []) if r[0] in ("plugins", "skills", "mcp")]
want("rows() skips malformed lock entries and keeps valid ones", (err, lock_rows), (None, [
    ("plugins", "int-sha@m", "1.0.0"),
    ("plugins", "good@m", "2.0.0 (%s)" % SHA_A[:7]),
    ("skills", "good-npm", "pkg@1.0.0"),
    ("skills", "good-git", "o/r@%s" % SHA_A[:7]),
    ("mcp", "good-pkg", "1.0.0"),
]))

for msg in failures:
    print("FAIL", msg)
print("%d failure(s)" % len(failures))
sandbox.cleanup(bool(failures))
sys.exit(1 if failures else 0)
