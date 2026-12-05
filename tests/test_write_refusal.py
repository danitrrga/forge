#!/usr/bin/env python3
"""lib.may_write() on every system: on Windows it refuses, with one line, a write into the account's own profile (sysutil.real_home(),
read from the system, which a toy world's USERPROFILE does not change), and a toy world whose home is a temporary folder still
writes; Linux and macOS never refuse for that. The toy-world containment works with spaces in the paths, a project spelled in
another case on Windows, and a variable pointing at another drive. tests/test_write_guard.py holds the rest of may_write() and
needs `unshare -rn`, so it cannot run on Windows or macOS; this file can.

lib.git_dir and lib.installed_root are stubbed (this checkout may be a linked worktree, and the machine's own settings.json is
not this test's business); nothing is written.

Red before (native Windows, forge/lib.py with no refusal and os.path.commonpath across drives):
  FAIL the account's own profile as HOME = (True, ''), want refused on Windows
  FAIL a WRITE_ENV variable on another drive = raised ValueError: Paths don't have the same drive
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("write-refusal-test-")
WORLD = os.path.join(TOY, "a world")  # a space, as in a Windows account named with two words
HOME = os.path.join(WORLD, "home")
os.makedirs(os.path.join(WORLD, "forge", "config", "projects"))
os.makedirs(HOME)
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
for var in ("CLAUDE_PROJECT_DIR", "FORGE_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME", "MISE_CONFIG_DIR",
            "MISE_PYTHON_DEFAULT_PACKAGES_FILE"):
    os.environ.pop(var, None)
sys.path.insert(0, sandbox.FORGE)
from forge import lib, sysutil  # noqa: E402

assert lib.HOME == HOME, "forge/lib.py saw the real HOME"
lib.git_dir = lambda path: (os.path.join(path, ".git"), False)
lib.installed_root = lambda home=None: None
lib.ROOT = os.path.join(WORLD, "forge")
lib.PROJECTS = os.path.join(lib.ROOT, "config", "projects")
failures, looked = [], [0]


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def verdict():
    try:
        return lib.may_write()
    except Exception as e:  # a crash is a red check, not a traceback
        return "raised %s: %s" % (type(e).__name__, e)


def project(name, path):
    with open(os.path.join(lib.PROJECTS, name + ".claude.json"), "w", encoding="utf-8") as fh:
        fh.write('{"project_path": %s}\n' % __import__("json").dumps(path))


def main():
    real = sysutil.real_home()
    want("sysutil.real_home() ignores this process's toy USERPROFILE and HOME", sysutil.canonical(real) != sysutil.canonical(HOME), True)

    # 1. the account's own profile as HOME
    lib.HOME = real
    got = verdict()
    if sysutil.WINDOWS:
        ok = isinstance(got, tuple) and got[0] is False and "own profile" in got[1] and got[1].endswith("-- nothing written")
        want("the account's own profile as HOME = %r, refused on Windows" % (got,), ok, True)
        want("the refusal is one line", isinstance(got, tuple) and "\n" not in got[1], True)
        lib.HOME = real.upper()
        got = verdict()
        want("the own profile spelled in another case is refused too", isinstance(got, tuple) and got[0] is False, True)
    else:
        want("the account's own profile as HOME off Windows", got, (True, ""))

    # 2. the toy world (control): its home is a temporary folder, so it writes, on every system
    lib.HOME = HOME
    project("inside", os.path.join(WORLD, "projects", "app one"))
    want("a toy world with a space in its paths", verdict(), (True, ""))
    if sysutil.WINDOWS:
        project("cased", os.path.join(WORLD, "projects", "app one").upper())
        want("a project of the world spelled in another case", verdict(), (True, ""))
        os.remove(os.path.join(lib.PROJECTS, "cased.claude.json"))

    # 3. a project and a variable outside the world are refused, by whole components
    project("beside", WORLD + "x")
    got = verdict()
    want("a project in a folder whose name only starts like the world's", isinstance(got, tuple) and got[0] is False
         and "projects point outside" in got[1], True)
    os.remove(os.path.join(lib.PROJECTS, "beside.claude.json"))
    other = "Q:\\elsewhere\\mise" if sysutil.WINDOWS else "/elsewhere/mise"
    os.environ["MISE_CONFIG_DIR"] = other
    try:
        got = verdict()
    finally:
        del os.environ["MISE_CONFIG_DIR"]
    want("a WRITE_ENV variable on another drive (%s)" % other,
         isinstance(got, tuple) and got[0] is False and "MISE_CONFIG_DIR points outside" in got[1], True)
    if isinstance(got, str):
        failures.append("a WRITE_ENV variable on another drive = %s" % got)


if __name__ == "__main__":
    try:
        main()
    finally:
        sandbox.cleanup(bool(failures))
    for f in failures:
        print("FAIL", f)
    print("test_write_refusal: %d checks, %d failures" % (looked[0], len(failures)))
    sys.exit(1 if failures else 0)
