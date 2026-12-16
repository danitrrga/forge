#!/usr/bin/env python3
"""The questions and answers of `forge new @NAME` (forge/ask.py), in a toy world of tests/sandbox.py (test_new.World): W/forge with its own
config, W/home with four toy skills, W/projects. The project `demo` is written directly (`forge new NAME` is gone: `forge project add`
makes projects, and its suite is test_new.py). A question is answered by recorded keys and lines through the test's own driver (a script
that replaces `ask.make_asker` and calls `forge.cli.main`), so what the owner would press is tested without a terminal.

Each case was seen failing once against a world whose engine copy was mutated in one place (the two that still run it are named `mutate`):
  - `forge new @NAME` in a project leaves the profiles row, the default label and the definition: `forge new @code left no definition`.
  - `@list` is a profile; `@-x`, `@@x`, `@Bad`, `@default` are refused with the reason and write nothing.
  - a failure after the definition was written leaves the world as it was (mutate: INJECT_PROFILE): `left behind`.
  - the "new profile" row of the `forge config NAME` screen makes a profile: `the new-profile row made no profile`.
  - a profile that resolves to nothing, or to an unknown skill set, is refused before the first write.
  - a restore that fails says where the original is saved: `the message does not say how to put the project file back`; the creation
    lock is held while the file is put back: `lock released before rollback`.
  - Ctrl-C at the name of the screen's new profile: exit 130, no traceback, nothing written.
  - a frozen project is refused; two servers of one kind are refused: `both the kind`.
Cases of `forge new NAME` (order of the questions, flags against prompts, the stack and memory questions, the plan, the confirmation) went
with the command: forge project add."""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402
import test_new  # noqa: E402
from test_new import World, tail  # noqa: E402

failures, n_checks = [], [0]
NEW = os.path.join("forge", "new.py")

# What the owner would press, per question. The toy skills in W/home/.claude/skills sort as alpha, beta, delta, gamma; the sets are
# ARCH_SET = alpha, beta and OTHER_SET = gamma; the registry holds analytics-demo, plain (and analytics-other, another project's).
DRIVER = '''import builtins, io, json, sys
sys.path.insert(0, sys.argv[1])
from forge import ask, cli
spec = json.load(open(sys.argv[2]))
if spec.get("confirm") is not None:  # what is typed at the `make it?` prompt (configure._ask reads stdin)
    sys.stdin = io.StringIO(spec["confirm"] + "\\n")
if spec.get("interrupt"):  # Ctrl-C at the first `input()` question
    def stop(prompt=""):
        raise KeyboardInterrupt
    builtins.input = stop
made = []
def make():
    asker = ask.Asker(keys=spec["keys"], lines=None if spec.get("interrupt") else spec["lines"], interactive=True)
    made.append(asker)
    return asker
ask.make_asker = make
code = cli.main(spec["argv"])
print("ASKED " + json.dumps(made[-1].asked if made else []))
sys.exit(code)
'''
# The screen of `forge config demo` with a recorded key sequence, then the name and the questions of its "new profile" row.
SCREEN_DRIVER = '''import argparse, builtins, json, sys
sys.path.insert(0, sys.argv[1])
from forge import ask, configure, selector
spec = json.load(open(sys.argv[2]))
real = selector.run
selector.run = lambda sections, window=None, keys=None, **kw: real(sections, window=window, keys=spec["screen_keys"] if keys is None else keys)
configure.has_terminal = lambda: True
configure._ask = lambda prompt: True
def typed(prompt=""):
    if spec.get("interrupt"):  # Ctrl-C at the name of the new profile
        raise KeyboardInterrupt
    return spec["name"]
builtins.input = typed
ask.make_asker = lambda: ask.Asker(keys=spec["keys"], lines=[], interactive=True)
sys.exit(configure.cmd_config(argparse.Namespace(targets=["demo"], on=None, off=None, apply=False, yes=False, json=False, names=False)))
'''
# `forge new @code` in a made project with lib.write_text failing like a full disk: the first write of the project file lands and then fails,
# and so does the restore after it.
RESTORE_DRIVER = '''import os, sys
sys.path.insert(0, sys.argv[1])
from forge import cli, lib
real, seen = lib.write_text, []
def write_text(path, text, *a, **kw):
    if path.endswith(".claude.json") and "projects" in os.path.normpath(path).split(os.sep):
        seen.append(path)
        if len(seen) == 1:
            real(path, text, *a, **kw)
            raise OSError("injected")
        raise OSError("disk full")
    return real(path, text, *a, **kw)
lib.write_text = write_text
sys.exit(cli.main(sys.argv[2:]))
'''
# The same failure, with the restore preceded by a try for the creation lock from a second descriptor (what another `forge new` would do).
LOCK_DRIVER = '''import os, sys
sys.path.insert(0, sys.argv[1])
from forge import cli, lib, sysutil
real, seen = lib.write_text, []
def write_text(path, text, *a, **kw):
    if path.endswith(".claude.json") and "projects" in os.path.normpath(path).split(os.sep):
        seen.append(path)
        if len(seen) == 1:
            real(path, text, *a, **kw)
            raise OSError("injected")
        with open(os.path.join(lib.STATE, "new.lock"), "a") as fh:
            try:
                sysutil._take(fh)
                print("LOCK FREE DURING RESTORE")
            except OSError:
                print("LOCK HELD DURING RESTORE")
    return real(path, text, *a, **kw)
lib.write_text = write_text
sys.exit(cli.main(sys.argv[2:]))
'''
# A file edited after the answers and before the first write (what the owner or another run does while the plan waits for its yes): the
# edit lands when lib.may_write is asked, which is the last call before the lock.
EDIT_DRIVER = '''import json, sys
sys.path.insert(0, sys.argv[1])
from forge import cli, lib
spec = json.load(open(sys.argv[2]))
real = lib.may_write
def may_write():
    for path, text in spec["edits"].items():
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    return real()
lib.may_write = may_write
sys.exit(cli.main(spec["argv"]))
'''
ORDER = ["profiles", "sets", "skills", "servers", "memory", "stack"]


def answered(**over):
    """The flags of the four questions that `forge new` wants all of once one of them is given, each `none` unless `over` says otherwise
    (a value None leaves the flag out)."""
    flags = dict({"profiles": "none", "sets": "none", "server": "none", "memory": "none"}, **over)
    return [x for k, v in flags.items() if v is not None for x in ("--" + k, v)]


def write_json(path, doc):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")


def prep(w):
    """The world's skills, sets, registry and two other projects. The registry's names are what the tests of an account server need: analytics-my-other (suffix `-other`, the name a project
    my-other would own), vercel-el-hero (another project's, whose name ends with a shorter project's: hero), plain and plain-demo (the
    same kind of server twice)."""
    for n in ("alpha", "beta", "gamma", "delta"):
        os.makedirs(os.path.join(w.home, ".claude", "skills", n))
        with open(os.path.join(w.home, ".claude", "skills", n, "SKILL.md"), "w") as fh:
            fh.write("---\nname: %s\ndescription: toy\n---\n" % n)
    path = w.path("config", "forge.json")
    doc = test_new.read_json(path)
    write_json(path, doc)
    for group, names in {"ARCH_SET": ["alpha", "beta"], "OTHER_SET": ["gamma"]}.items():  # a set is a group folder of skills/
        for n in names:
            sandbox.make_skill(w.path("skills", group), n)
    stdio = {"type": "stdio", "command": "true", "args": []}
    write_json(w.path("config", "mcp-registry.json"), {"servers": {n: dict(stdio) for n in (
        "analytics-demo", "analytics-other", "analytics-my-other", "vercel-el-hero", "plain", "plain-demo")}})
    for name in ("other", "el-hero"):
        folder = os.path.join(w.top, name)
        os.makedirs(folder)
        write_json(w.path("config", "projects", "%s.claude.json" % name), {"project": name, "project_path": folder,
                                                                         "writes_tracked_files": False, "servers": []})


def write_driver(w):
    d = os.path.join(w.top, "driver")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "driver.py"), "w") as fh:
        fh.write(DRIVER)
    write_json(os.path.join(d, "spec.json"), {})
    return d


def asked_run(w, argv, keys, lines, **extra):
    """(exit code, output, the questions asked) of `forge argv` with the owner's recorded answers (`extra`: confirm, interrupt)."""
    d = write_driver(w)
    write_json(os.path.join(d, "spec.json"), dict({"argv": argv, "keys": keys, "lines": lines}, **extra))
    r = subprocess.run([sys.executable, os.path.join(d, "driver.py"), w.root, os.path.join(d, "spec.json")], cwd=w.cwd, env=w.env,
                       capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    out = r.stdout + r.stderr
    asked = next((json.loads(l[6:]) for l in out.splitlines() if l.startswith("ASKED ")), None)
    return r.returncode, out, asked


def project_doc(w, name="demo"):
    return test_new.read_json(w.path("config", "projects", "%s.claude.json" % name))


def row_of(w, name="demo"):
    return ((test_new.read_json(w.path("config", "forge.json")).get("skill_keep") or {}).get("extras") or {}).get("%s.claude.json" % name)


def comparable(w):
    doc = project_doc(w) or {}
    doc.pop("project_path", None)
    return json.dumps(doc, sort_keys=True), json.dumps(row_of(w))


FULL_KEYS = [["space", "enter"],                 # sets: ARCH_SET
             ["enter"],                          # final list: the set's members as they are
             ["space", "enter"],                 # servers: analytics-demo
             ["enter"],                          # memory: none (lite is the only choice)
             ["enter"]]                          # stack: nothing
PROJECT_LINES = [""]                             # profiles: none


def comparable_pair(w, one, two):
    out = []
    for name in (one, two):
        doc = project_doc(w, name) or {}
        for k in ("project", "project_path"):
            doc.pop(k, None)
        out.append((json.dumps(doc, sort_keys=True), json.dumps(row_of(w, name))))
    return out


def made_demo(w):
    """The project `demo` a profile is made in: its folder and its project file, as `forge project add` leaves them (forge new NAME is gone)."""
    folder = w.project("demo")
    os.makedirs(folder, exist_ok=True)
    write_json(w.path("config", "projects", "demo.claude.json"), {"project": "demo", "project_path": folder, "servers": []})
    return []


def a_profile_here(w):
    bad = made_demo(w)
    if bad:
        return bad
    code, out = w.forge("new", "@code", "--sets", "ARCH_SET", "--server", "analytics-demo", "--apply", cwd=w.project("demo"))
    doc = project_doc(w) or {}
    want = {"default": "default", "offered": {"code": {"skills": ["@ARCH_SET"], "servers": {"analytics": "analytics-demo"}}}}
    if code != 0 or doc.get("profiles") != want:
        bad.append("forge new @code: exit %d, profiles %s, want %s: %s" % (code, doc.get("profiles"), want, tail(out)))
    d = test_new.read_json(w.path("config", "profile-defs", "code.json"))
    if d is None:
        bad.append("forge new @code left no definition")
    elif d.get("server_kinds") != ["analytics"]:
        bad.append("the definition's server kinds are %s, want ['analytics']" % d.get("server_kinds"))
    code, out = w.forge("list", "@code", cwd=w.project("demo"))
    if code != 0 or "alpha" not in out or "analytics-demo" not in out:
        bad.append("forge list @code does not resolve it: exit %d: %s" % (code, tail(out)))
    code, out = w.forge("new", "@code", "--sets", "ARCH_SET", "--apply", cwd=w.project("demo"))
    if code != 2 or "already offers" not in out:
        bad.append("a profile made twice: exit %d, want 2 'already offers': %s" % (code, tail(out)))
    return bad


def a_profile_names(w):
    bad = made_demo(w)
    if bad:
        return bad
    code, out = w.forge("new", "@list", "--sets", "OTHER_SET", "--server", "none", "--apply", cwd=w.project("demo"))
    if code != 0 or "list" not in ((project_doc(w) or {}).get("profiles") or {}).get("offered", {}):
        bad.append("profile named 'list' rejected: exit %d: %s" % (code, tail(out)))
    before = w.snapshot()
    for arg, reason in (("@-x", "starts with -"), ("@@x", "starts with @"), ("@Bad", "kebab-case"), ("@default", "label")):
        code, out = w.forge("new", arg, "--sets", "OTHER_SET", "--server", "none", "--apply", cwd=w.project("demo"))
        if code != 2 or reason not in out:
            bad.append("profile named '%s' created or refused without the reason %r: exit %d: %s" % (arg[1:], reason, code, tail(out)))
    if w.snapshot() != before:
        bad.append("a refused profile name wrote: %s" % test_new.changed(before, w.snapshot())[:4])
    return bad


def a_resolves(w):
    """A profile is resolved as it will be before the first write: a definition that does not resolve, or that gives nothing, is refused."""
    bad = made_demo(w)
    if bad:
        return bad
    defs = w.path("config", "profile-defs")
    os.makedirs(defs)
    for text, flags, needle in (({"skills": ["@NOPE", "ghost"]}, ["--sets", "ARCH_SET", "--server", "none"], "@NOPE"),
                                ({"description": "x"}, [], "resolves to nothing")):
        write_json(os.path.join(defs, "code.json"), text)
        before = w.snapshot()
        code, out = w.forge("new", "@code", *flags, "--apply", cwd=w.project("demo"))
        if code != 2 or needle not in out or w.snapshot() != before:
            bad.append("unresolved profile was written: definition %s, exit %d, want 2 naming %r and nothing written: %s" % (
                text, code, needle, tail(out)))
    return bad


def a_profile_failure(w):
    """`forge new @code` fails after its definition was written: the definition, its folder and the project file are as they were."""
    bad = made_demo(w)
    if bad:
        return bad
    before = w.snapshot()
    code, out = w.forge("new", "@code", "--sets", "ARCH_SET", "--server", "none", "--apply", cwd=w.project("demo"))
    if code != 1 or "injected" not in out:
        bad.append("the injected failure did not stop the run: exit %d: %s" % (code, tail(out)))
    after = w.snapshot()
    if after != before:
        bad.append("left behind: %s" % ", ".join(test_new.left_behind(before, after)[:6]))
    return bad


def a_screen_row(w):
    """The "new profile" row of the `forge config demo` screen: toggled, it asks a name and the questions and leaves the profile."""
    bad = made_demo(w)
    if bad:
        return bad
    d = write_driver(w)
    with open(os.path.join(d, "screen.py"), "w") as fh:
        fh.write(SCREEN_DRIVER)
    write_json(os.path.join(d, "screen.json"), {"screen_keys": ["down"] * 60 + ["space", "enter"], "name": "docs",
                                                "keys": [["space", "enter"], ["enter"], ["enter"]]})
    r = subprocess.run([sys.executable, os.path.join(d, "screen.py"), w.root, os.path.join(d, "screen.json")], cwd=w.cwd, env=w.env,
                       capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    offered = ((project_doc(w) or {}).get("profiles") or {}).get("offered")
    if r.returncode != 0 or offered != {"docs": {"skills": ["@ARCH_SET"]}}:
        bad.append("the new-profile row made no profile: exit %d, offered %s: %s" % (r.returncode, offered, tail(r.stdout + r.stderr)))
    return bad


def a_restore_fails(w):
    """The restore of the project file fails too: the message says the original is saved and how to put it back, never to remove the
    project file (that is its registration), and the copy holds the original text."""
    bad = made_demo(w)
    if bad:
        return bad
    project_file = w.path("config", "projects", "demo.claude.json")
    with open(project_file, encoding="utf-8") as fh:
        original = fh.read()
    d = write_driver(w)
    with open(os.path.join(d, "restore.py"), "w") as fh:
        fh.write(RESTORE_DRIVER)
    r = subprocess.run([sys.executable, os.path.join(d, "restore.py"), w.root, "new", "@code", "--sets", "ARCH_SET", "--server", "none", "--apply"],
                       cwd=w.project("demo"), env=w.env, capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    out = r.stdout + r.stderr
    state = os.path.join(w.home, ".local", "state", "forge")
    copies = [f for f in os.listdir(state) if f.startswith("new-restore-")] if os.path.isdir(state) else []
    if r.returncode != 1 or "injected" not in out:
        bad.append("restore failure: the injected failure did not stop the run: exit %d: %s" % (r.returncode, tail(out)))
    if "remove by hand" in out or "put it back with: cp" not in out:
        bad.append("restore failure: the message does not say how to put the project file back: %s" % tail(out))
    if len(copies) != 1 or open(os.path.join(state, copies[0]), encoding="utf-8").read() != original:
        bad.append("restore failure: the saved copy is not the original text: %s" % copies)
    return bad


def a_lock_through_rollback(w):
    """The creation lock is still held while the project file is put back, so a second `forge new` never reads the replaced file."""
    bad = made_demo(w)
    if bad:
        return bad
    d = write_driver(w)
    with open(os.path.join(d, "lock.py"), "w") as fh:
        fh.write(LOCK_DRIVER)
    r = subprocess.run([sys.executable, os.path.join(d, "lock.py"), w.root, "new", "@code", "--sets", "ARCH_SET", "--server", "none", "--apply"],
                       cwd=w.project("demo"), env=w.env, capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    out = r.stdout + r.stderr
    if r.returncode != 1 or "LOCK HELD DURING RESTORE" not in out:
        bad.append("lock released before rollback: exit %d: %s" % (r.returncode, tail(out)))
    return bad


def edited_run(w, argv, edits, cwd=None):
    """(exit code, output) of `forge argv` with `edits` ({path: text}) written between the answers and the first write."""
    d = write_driver(w)
    with open(os.path.join(d, "edit.py"), "w") as fh:
        fh.write(EDIT_DRIVER)
    write_json(os.path.join(d, "edit.json"), {"argv": argv, "edits": edits})
    r = subprocess.run([sys.executable, os.path.join(d, "edit.py"), w.root, os.path.join(d, "edit.json")], cwd=cwd or w.cwd, env=w.env,
                       capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr


DEF_CODE = {"description": "a", "color": "", "skills": [], "plugins": [], "server_kinds": [], "permissions": {}, "env": {}}


def forge_only(snap):  # the driver and its spec are the test's own files, not something forge wrote
    return {k: v for k, v in snap.items() if not k.startswith("driver")}


def a_ctrl_c(w):
    """Ctrl-C at a question that reads a line (the profiles of forge new, the name of the screen's new profile): one line, exit 130, nothing
    written."""
    bad = made_demo(w)
    if bad:
        return bad
    d = write_driver(w)
    with open(os.path.join(d, "screen.py"), "w") as fh:
        fh.write(SCREEN_DRIVER)
    write_json(os.path.join(d, "screen.json"), {"screen_keys": ["down"] * 60 + ["space", "enter"], "name": "docs", "keys": [], "interrupt": True})
    before = forge_only(w.snapshot())
    r = subprocess.run([sys.executable, os.path.join(d, "screen.py"), w.root, os.path.join(d, "screen.json")], cwd=w.cwd, env=w.env,
                       capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    if r.returncode != 130 or "Traceback" in r.stderr or forge_only(w.snapshot()) != before:
        bad.append("Ctrl-C at the name of the new profile: exit %d, want 130, no traceback and nothing written: %s" % (
            r.returncode, tail(r.stdout + r.stderr)))
    return bad


def a_frozen(w):
    bad = made_demo(w)
    if bad:
        return bad
    path = w.path("config", "projects", "demo.claude.json")
    doc = project_doc(w)
    doc["frozen"] = True
    write_json(path, doc)
    before = w.snapshot()
    code, out = w.forge("new", "@code", "--sets", "ARCH_SET", "--server", "none", "--apply", cwd=w.project("demo"))
    if code != 2 or "frozen" not in out or w.snapshot() != before:
        bad.append("a profile in a frozen project: exit %d, want 2 'frozen' and nothing written: %s" % (code, tail(out)))
    return bad


def a_two_servers_one_kind(w):
    bad = made_demo(w)
    if bad:
        return bad
    before = w.snapshot()
    code, out = w.forge("new", "@code", "--sets", "ARCH_SET", "--server", "plain", "--server", "plain-demo", "--apply", cwd=w.project("demo"))
    if code != 2 or "both the kind 'plain'" not in out or w.snapshot() != before:
        bad.append("two servers of one kind: exit %d, want 2 'both the kind' and nothing written: %s" % (code, tail(out)))
    return bad


INJECT_PROFILE = (NEW, '                lib.write_text(project_file, lib.dumps(doc) + "\\n", mode="keep")\n',
                  '                raise OSError("injected")\n                lib.write_text(project_file, lib.dumps(doc) + "\\n", mode="keep")\n')
INJECT = (NEW, '                if (not a.no_baseline and (row or extras)) or lifted:\n', '                raise OSError("injected")\n                if (not a.no_baseline and (row or extras)) or lifted:\n')
PLAIN = [("profile here", a_profile_here, {}), ("profile names", a_profile_names, {}),
         ("profile failure", a_profile_failure, {"mutate": [INJECT_PROFILE]}), ("screen row", a_screen_row, {}),
         ("resolves", a_resolves, {}), ("restore fails", a_restore_fails, {}), ("lock through rollback", a_lock_through_rollback, {}),
         ("ctrl-c", a_ctrl_c, {}), ("frozen", a_frozen, {}), ("two servers one kind", a_two_servers_one_kind, {})]


def world(tag, mutate=()):
    w = World(tag, mutate=mutate)
    prep(w)
    return w


def main():
    only = [t for t in os.environ.get("ASK_ONLY", "").split(",") if t]  # a subset while working: labels (or parts of them); a full run has none
    for label, fn, kw in PLAIN:
        if only and not any(t in label for t in only):
            continue
        w = world("ask", mutate=kw.get("mutate", ()))
        try:
            for why in fn(w):
                failures.append("%s -- %s" % (label, why))
            n_checks[0] += 1
        finally:
            w.close()
    failures.extend(test_new.failures)
    n = n_checks[0] + test_new.n_checks[0]
    sandbox.cleanup()
    if failures:
        print("%d check(s), %d failure(s)" % (n, len(failures)))
        for f in failures:
            print("FAIL %s" % f)
        sys.exit(1)
    print("%d check(s), 0 failures" % n)


if __name__ == "__main__":
    main()
