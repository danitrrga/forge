#!/usr/bin/env python3
"""A file named like a stdlib module beside an entry point, or a `plasma` package elsewhere on the path, must not run in place of the real one.

An entry point started as `python <script>` has its own folder first on sys.path, so `bin/json.py` ran in place of `import json` and
`<ROOT>/argparse.py` ran once the script put ROOT on the path (`sys.path.insert(0, ROOT)`). In a toy copy of the engine under a toy HOME,
with planted `<ROOT>/argparse.py`, `<ROOT>/bin/argparse.py`, `<ROOT>/bin/json.py`, `<ROOT>/scripts/sync/argparse.py` and
`<ROOT>/scripts/maintenance/argparse.py`, each writing a marker, these entry points run and no marker appears: `bin/plasma --help`,
`bin/plasma session-start`, every tracked `scripts/sync/*.py` entry point (the list comes from `git ls-files`: the hindsight scripts of a
working tree are untracked), `scripts/maintenance/prune_worktrees.py` and, on Windows, `bin/plasma.cmd` (whose `python` and `py -3` lines pass
`-P`). The entry points run without `-P` themselves: the protection under test is in the files.
`plasma` loads from `<ROOT>/plasma` by an explicit spec, never by putting ROOT on sys.path (a `plasma` package on PYTHONPATH, as a site-packages
one would be, is not imported and ROOT is not on sys.path).

Seen failing first, on 11e610c2 (`bin/plasma:2` `import json` before any path work, `bin/plasma:6` `sys.path.insert(0, ROOT)`):
  FAIL planted argparse@root, json@bin wrote marker files on `bin/plasma --help`
  FAIL <ROOT> is on sys.path after bin/plasma ran / the shadowing plasma package was imported
Controls: the old bin/plasma text, run in the same toy, does write markers (the plants can fire); a bin/plasma that only appends ROOT to
sys.path imports the shadowing `plasma` package from PYTHONPATH (the probe can see that)."""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

fails = []
looked = [0]


def check(cond, msg):
    looked[0] += 1
    if not cond:
        fails.append(msg)
        print("FAIL " + msg)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


TOP = sandbox.mkdtemp("syspath-shadow-")
HOME = os.path.join(TOP, "home")
TMP = os.path.join(TOP, "tmp")
MARKS = os.path.join(TOP, "marks")
ROOT = os.path.join(TOP, "engine")
for d in (HOME, TMP, MARKS):
    os.makedirs(d)
sandbox.copy_engine(ROOT)

PLANTS = [("argparse", ""), ("argparse", "bin"), ("json", "bin"), ("argparse", os.path.join("scripts", "sync")),
          ("argparse", os.path.join("scripts", "maintenance")),
          # a `from __future__` line imports a module that nothing preloads, so it needs a plant of its own
          # (red on memory_doctor.py: "scripts/sync/memory_doctor.py: planted __future__@scripts-sync wrote marker files")
          ("__future__", os.path.join("scripts", "sync"))]


def mark_name(name, where):
    return "%s@%s" % (name, where.replace(os.sep, "-") or "root")


for name, where in PLANTS:
    write(os.path.join(ROOT, where, name + ".py"), "open(%r, 'w').close()\n" % os.path.join(MARKS, mark_name(name, where)))

ENV = sandbox.bare_env(HOME, TMP)


def marks():
    return sorted(os.listdir(MARKS))


def clear():
    for n in marks():
        os.unlink(os.path.join(MARKS, n))


def run(argv, env=None, stdin="{}"):
    return subprocess.run(argv, input=stdin, capture_output=True, text=True, env=env or ENV, timeout=120, cwd=TOP)


# the text of bin/plasma at 11e610c2, kept here because CI checks out one commit and cannot `git show` an older one
# (red on a depth-1 clone: "control: could not read the old bin/plasma: fatal: path 'bin/plasma' exists on disk, but not in '11e610c2...'")
OLD_BIN_PLASMA = """#!/usr/bin/env python3
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
try:
    from plasma.cli import main
except Exception as e:  # plasma itself is broken (mid-rebase, a syntax error): a session must still start
    if sys.argv[1:2] == ["session-start"]:
        print(json.dumps({"systemMessage": "plasma session-start could not load plasma (%s: %s); "
                          "this project's config was not synced" % (type(e).__name__, e)}))
        sys.exit(0)
    raise

sys.exit(main())
"""


def clean(label, argv):
    clear()
    r = run(argv)
    check(not marks(), "%s: planted %s wrote marker files" % (label, ", ".join(marks())))
    check("No module named" not in r.stderr and "Traceback" not in r.stderr,
          "%s: raised instead of running: %s" % (label, r.stderr.strip()[-300:]))
    return r


# the plants can fire: the previous bin/plasma, in the same toy
write(os.path.join(ROOT, "bin", "plasma_old"), OLD_BIN_PLASMA)
clear()
run([sys.executable, os.path.join(ROOT, "bin", "plasma_old"), "--help"])
check(mark_name("argparse", "") in marks() and mark_name("json", "bin") in marks(),
      "control: the old bin/plasma did not run the planted files (%s): the plants cannot fire, so a clean run proves nothing" % marks())
os.unlink(os.path.join(ROOT, "bin", "plasma_old"))

r = clean("bin/plasma --help", [sys.executable, os.path.join(ROOT, "bin", "plasma"), "--help"])
check("usage: plasma" in r.stdout, "bin/plasma --help did not print its usage (it did not run): %s %s" % (r.stdout[:100], r.stderr[-200:]))
clean("bin/plasma session-start", [sys.executable, os.path.join(ROOT, "bin", "plasma"), "session-start"])

tracked = [p for p in sandbox.ls_files("scripts/sync/*.py") if not os.path.basename(p).startswith("test_")]
check(len(tracked) >= 6 and "scripts/sync/sync_agent_config.py" in tracked, "looked at too few tracked sync entry points: %s" % tracked)
for rel in tracked + ["scripts/maintenance/prune_worktrees.py"]:
    clean(rel, [sys.executable, os.path.join(ROOT, *rel.split("/"))])

if sys.platform == "win32":
    cmd = os.path.join(ROOT, "bin", "plasma.cmd")
    r = clean("bin/plasma.cmd --help", ["cmd", "/c", cmd, "--help"])
    check("usage: plasma" in r.stdout, "bin/plasma.cmd --help did not print its usage: %s %s" % (r.stdout[:100], r.stderr[-200:]))
else:
    print("NOT RUN, NOT ARMED: bin/plasma.cmd runs only on Windows; its python and py -3 lines are read as text below")
with open(os.path.join(sandbox.PLASMA, "bin", "plasma.cmd"), encoding="utf-8") as f:
    lines = [ln for ln in f.read().splitlines() if ln.startswith(("python ", "py -3 ")) and "plasma" in ln]
check(len(lines) == 2 and all(" -P " in ln for ln in lines), "bin/plasma.cmd's run lines do not both pass -P: %s" % lines)

# plasma is loaded from <ROOT>/plasma by path: a `plasma` on PYTHONPATH is not imported and ROOT is not put on sys.path
shadow = os.path.join(TOP, "site-packages")
write(os.path.join(shadow, "plasma", "__init__.py"), "")
write(os.path.join(shadow, "plasma", "cli.py"), "def main():\n    return 0\n")
PROBE = os.path.join(TOP, "probe.py")
write(PROBE, "import json, os, runpy, sys\n"
             "root, script = sys.argv[1:3]\n"
             "sys.argv = [script, '--help']\n"
             "try:\n    runpy.run_path(script, run_name='__main__')\nexcept SystemExit:\n    pass\n"
             "f = sys.modules.get('plasma')\n"
             "print(json.dumps({'file': getattr(f, '__file__', None),\n"
             "                  'root_on_path': [p for p in sys.path if os.path.realpath(p or '.') == os.path.realpath(root)]}))\n")
penv = dict(ENV, PYTHONPATH=shadow)


def probe(script):
    r = run([sys.executable, PROBE, ROOT, script], env=penv)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"file": None, "root_on_path": None, "error": (r.stdout + r.stderr)[-300:]}


def under(path, folder):
    return bool(path) and os.path.realpath(path).startswith(os.path.realpath(folder) + os.sep)


got = probe(os.path.join(ROOT, "bin", "plasma"))
check(under(got["file"], os.path.join(ROOT, "plasma")), "plasma.__file__ is %s with a shadowing plasma on PYTHONPATH, want under <ROOT>/plasma (%s)" % (got["file"], got.get("error")))
check(got["root_on_path"] == [], "<ROOT> is on sys.path after bin/plasma ran: %s" % got["root_on_path"])
for rel in ("scripts/sync/sync_agent_config.py", "scripts/maintenance/prune_worktrees.py"):
    got = probe(os.path.join(ROOT, *rel.split("/")))
    check(under(got["file"], os.path.join(ROOT, "plasma")), "%s: plasma.__file__ is %s with a shadowing plasma on PYTHONPATH, want under <ROOT>/plasma" % (rel, got["file"]))
    check(got["root_on_path"] == [], "%s: <ROOT> is on sys.path after it ran: %s" % (rel, got["root_on_path"]))

# control: a bin/plasma that only appends ROOT to sys.path imports the shadowing package, so the probe can see it
write(os.path.join(ROOT, "bin", "plasma_naive"), "import os, sys\nsys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))\n"
                                                 "from plasma.cli import main\nsys.exit(main())\n")
got = probe(os.path.join(ROOT, "bin", "plasma_naive"))
check(under(got["file"], shadow), "control: a bin/plasma that appends ROOT to sys.path did not import the shadowing plasma (%s): the probe cannot see it" % got)

sandbox.cleanup(failed=bool(fails))
print("%s: %d checks, %d failures" % ("FAIL" if fails else "ok", looked[0], len(fails)))
sys.exit(1 if fails else 0)
