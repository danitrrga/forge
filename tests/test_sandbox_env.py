#!/usr/bin/env python3
"""A toy world's environment sends every home lookup to the toy home, on every system.

On Windows `os.path.expanduser("~")` and `Path.home()` read USERPROFILE (then HOMEDRIVE and HOMEPATH), never HOME,
and a program finds its settings under APPDATA and LOCALAPPDATA: a toy world that sets HOME alone leaves a child
with no home at all, or with the runner's real profile when a suite builds its environment from os.environ. SYSTEMROOT is kept, or a Windows child cannot start its sockets or its random source.

The check runs a child Python in sandbox.bare_env and reads where it says home is.

Red before, tests/sandbox.py's bare_env on Windows (no USERPROFILE: Python cannot find a home at all):
  FAIL expanduser('~') in the child = '~', want '<toy home>'
  FAIL Path.home() in the child = 'runtimeerror: could not determine home directory.', want '<toy home>'
  FAIL variables under the toy home = {'USERPROFILE': None, 'HOMEDRIVE+HOMEPATH': None, 'APPDATA': None, 'LOCALAPPDATA': None}, want {}
  FAIL SYSTEMROOT kept = None, want '<the system root>'
"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sandbox  # noqa: E402

failures = []
CHILD = ("import json, os, pathlib\n"
         "e = os.environ\n"
         "try:\n    home = str(pathlib.Path.home())\nexcept RuntimeError as err:\n    home = 'RuntimeError: %s' % err\n"
         "print(json.dumps({'expanduser': os.path.expanduser('~'), 'home': home,"
         " 'USERPROFILE': e.get('USERPROFILE'), 'APPDATA': e.get('APPDATA'), 'LOCALAPPDATA': e.get('LOCALAPPDATA'),"
         " 'HOMEDRIVE+HOMEPATH': (e['HOMEDRIVE'] + e['HOMEPATH']) if 'HOMEDRIVE' in e and 'HOMEPATH' in e else None,"
         " 'SYSTEMROOT': e.get('SYSTEMROOT')}))\n")


def want(label, got, expected):
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def norm(p):
    return os.path.normcase(os.path.normpath(p)) if p else p


def main():
    tmp = sandbox.mkdtemp("sandbox-env-")
    home = os.path.join(tmp, "home")
    os.makedirs(home)
    env = sandbox.bare_env(home, tmp)
    r = subprocess.run([sys.executable, "-c", CHILD], env=env, capture_output=True, text=True)
    want("the child's exit code (stderr: %s)" % r.stderr.strip()[-300:], r.returncode, 0)
    if r.returncode:
        return report()
    seen = json.loads(r.stdout)
    want("expanduser('~') in the child", norm(seen["expanduser"]), norm(home))
    want("Path.home() in the child", norm(seen["home"]), norm(home))
    under = {k: seen[k] for k in ("USERPROFILE", "HOMEDRIVE+HOMEPATH", "APPDATA", "LOCALAPPDATA")}
    want("variables under the toy home",
         {k: v for k, v in under.items() if not (v and norm(v).startswith(norm(home)))}, {})
    if os.name == "nt":
        want("SYSTEMROOT kept", norm(seen["SYSTEMROOT"]), norm(os.environ.get("SYSTEMROOT")))
    # `extra` still wins over every one of them.
    other = os.path.join(tmp, "other")
    want("extra wins", sandbox.bare_env(home, tmp, USERPROFILE=other)["USERPROFILE"], other)
    # Windows' temp folder is TEMP (then TMP), never TMPDIR: the toy world's too. A HOME given in `extra` moves every
    # Windows home variable with it. Red before:
    #   FAIL TEMP and TMP = (None, None), want ('<tmp>', '<tmp>')
    #   FAIL HOME in extra: the Windows home variables = {'USERPROFILE': '<home>', 'HOMEDRIVE+HOMEPATH': '<home>', ...}
    e = sandbox.bare_env(home, tmp)
    want("TEMP and TMP", (e.get("TEMP"), e.get("TMP")), (tmp, tmp))
    e = sandbox.bare_env(home, tmp, HOME=other)
    moved = {"USERPROFILE": e["USERPROFILE"], "HOMEDRIVE+HOMEPATH": e["HOMEDRIVE"] + e["HOMEPATH"],
             "APPDATA": os.path.dirname(os.path.dirname(e["APPDATA"])),
             "LOCALAPPDATA": os.path.dirname(os.path.dirname(e["LOCALAPPDATA"]))}
    want("HOME in extra: the Windows home variables", {k: v for k, v in moved.items() if v != other}, {})
    set_home_case(tmp)
    private_tmp_case(tmp)
    return report()


# A suite that points this process at a toy home before importing plasma sets HOME and the Windows profile variables together,
# through sandbox.set_home: HOME alone leaves lib.HOME (expanduser, USERPROFILE on Windows) at the real profile there. Red before
# (28 suites with `os.environ["HOME"] = ...` at module level):
#   FAIL suites that set HOME alone at module level = ['tests/test_claude_md_excludes.py', 'tests/test_codex_harness.py', ...]
HOME_ALONE = re.compile(r"""^os\.environ\[["']HOME["']\]\s*=""", re.M)


def set_home_case(tmp):
    files = subprocess.run(["git", "ls-files", "*test_*.py"], cwd=sandbox.PLASMA, capture_output=True, text=True).stdout.split()
    alone = []
    for f in files:
        with open(os.path.join(sandbox.PLASMA, f), encoding="utf-8") as fh:
            if HOME_ALONE.search(fh.read()):
                alone.append(f)
    want("tracked test files looked at (none is impossible)", bool(files), True)
    want("suites that set HOME alone at module level", alone, [])
    saved = {k: os.environ.get(k) for k in sandbox.PROFILE_VARS}
    toy = os.path.join(tmp, "set-home")
    try:
        sandbox.set_home(toy)
        want("set_home: expanduser('~')", norm(os.path.expanduser("~")), norm(toy))
        want("set_home: APPDATA under the toy home", norm(os.environ["APPDATA"]).startswith(norm(toy)), True)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def private_tmp_case(tmp):
    """The folder private_tmp makes, when TMPDIR is inside a checkout, goes with a read-only file in it, as git's objects are: Windows deletes
    none before the mark is lifted. Seen failing first, on Windows: "private_tmp: the folder it made is gone = False, want True"."""
    spec = importlib.util.spec_from_file_location("tmpscope_case", os.path.join(sandbox.PLASMA, "plasma", "tmpscope.py"))
    tmpscope = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tmpscope)
    repo = os.path.join(tmp, "a-checkout")
    subprocess.run(["git", "init", "-q", repo], check=True, env=tmpscope.clean_env())
    with tmpscope.private_tmp(dict(os.environ, TMPDIR=repo)) as env:
        made = env["TMPDIR"]
        obj = os.path.join(made, "objects", "ab")
        os.makedirs(os.path.dirname(obj))
        with open(obj, "w", encoding="utf-8") as fh:
            fh.write("x")
        os.chmod(obj, 0o444)
    want("private_tmp: it made a folder of its own", norm(made) != norm(repo), True)
    want("private_tmp: the folder it made is gone", not os.path.lexists(made), True)
    if os.path.lexists(made):  # this case's own leftover
        os.chmod(obj, 0o666)
        shutil.rmtree(made)


def report():
    for f in failures:
        print("FAIL " + f)
    print("%d failure(s)" % len(failures))
    sandbox.cleanup(failed=bool(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
