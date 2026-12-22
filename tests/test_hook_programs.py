#!/usr/bin/env python3
"""A hook must start, and only plasma's checkout may install one (PR 364 security review, S4 to S6). In-process, in a toy HOME;
nothing real is read or written. Each case marked RED was run first against 41a752c and failed there:

  S4  RED  hook_command("prog", windows=True) with the current directory holding prog and PATH naming it only as `.`, or empty:
             FAIL hook_command refuses a program found only in the current directory (PATH '.') -- None
           (it returned a bare or ./ name instead of raising FileNotFoundError); `_expand` of a missing program: no exit.
  S5  RED  may_write() on Windows from a virtualenv's Python: FAIL may_write from a virtualenv on Windows -- (True, '')
           the `hook programs` doctor row: AttributeError: module 'plasma.cli' has no attribute 'hook_programs_row'
  S6  RED  may_write() from a copy in the temp directory with no install and the account's own HOME:
             FAIL may_write from a copy in the temp dir with no install recorded -- (True, '')
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("hook-programs-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME", "MISE_CONFIG_DIR",
            "MISE_PYTHON_DEFAULT_PACKAGES_FILE"):
    os.environ.pop(var, None)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib, sysutil  # noqa: E402
lib.SETTINGS = os.path.join(TOY, "plasma.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from plasma import cli, hooks  # noqa: E402

assert lib.HOME == HOME
failures, looked = [], [0]
EXE = "prog.exe" if sysutil.WINDOWS else "prog"


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:400]))


def touch(path):
    with open(path, "w") as fh:
        fh.write("")
    os.chmod(path, 0o755)


def raises(fn, exc):
    try:
        return False, fn()
    except exc:
        return True, None


def program_cases():
    """S4: a program only from an absolute PATH folder."""
    here, bin_dir = os.path.join(TOY, "cwd"), os.path.join(TOY, "bin")
    os.makedirs(here)
    os.makedirs(bin_dir)
    touch(os.path.join(here, EXE))
    abs_prog = os.path.join(bin_dir, EXE)
    old_cwd, old_path = os.getcwd(), os.environ.get("PATH")
    os.chdir(here)
    try:
        for path in (".", "", "bin", os.pathsep.join(("", ".", "bin"))):
            os.environ["PATH"] = path
            got, val = raises(lambda: lib.hook_command("prog", "x", windows=True), FileNotFoundError)
            check("hook_command refuses a program found only in the current directory (PATH %r)" % path, got, val)
        check("find_program is None for a relative PATH entry", sysutil.find_program("prog") is None)
        touch(abs_prog)
        os.environ["PATH"] = os.pathsep.join((".", bin_dir))
        cmd = lib.hook_command("prog", "a b", windows=True)
        check("hook_command takes the program from the absolute PATH folder (control)",
              json.loads(cmd)[0].lower() == abs_prog.replace("\\", "/").lower(), cmd)
        check("an absolute program that exists is kept", sysutil.find_program(abs_prog) == abs_prog)
        check("an absolute program that does not exist is not found", sysutil.find_program(os.path.join(bin_dir, "no-" + EXE)) is None)
        # hooks._expand: a user_hooks command whose program is missing is an exit, never a bare name
        saved = sysutil.WINDOWS
        try:
            sysutil.WINDOWS = True
            os.environ["PATH"] = bin_dir
            got = None
            try:
                hooks._expand("nosuchprog <ROOT>/x.py")
            except SystemExit as e:
                got = str(e)
            check("_expand of a missing program exits naming it", got and "nosuchprog" in got and "user_hooks" in got, got)
            if saved:
                check("_expand of a program on PATH renders its exec form (control)",
                      json.loads(hooks._expand("prog <ROOT>/x.py"))[0].lower() == abs_prog.replace("\\", "/").lower())
        finally:
            sysutil.WINDOWS = saved
    finally:
        os.chdir(old_cwd)
        if old_path is None:
            os.environ.pop("PATH", None)
        else:
            os.environ["PATH"] = old_path
    return abs_prog


def write_cases():
    """S6 and S5: may_write() with no install recorded, the account's own HOME, a plain copy (not a linked worktree)."""
    saved = lib.installed_root, sysutil.real_home, lib.git_dir, lib.ROOT, lib.HOME
    lib.installed_root = lambda *a, **k: None
    # HOME is the account's own: not a toy one, and outside the temp dir (a HOME inside it is a throwaway profile, a test's)
    lib.HOME = os.path.abspath(os.path.join(os.sep, "srv", "account"))
    sysutil.real_home = lambda: lib.HOME
    lib.git_dir = lambda p: (None, False)
    try:
        lib.ROOT = os.path.join(tempfile.gettempdir(), "a-review-clone")
        ok, why = lib.may_write()
        check("may_write from a copy in the temp dir with no install recorded", not ok and "temp" in why, (ok, why))
        lib.ROOT = os.path.abspath(os.path.join(os.sep, "srv", "dev", "plasma"))  # outside the temp dir
        ok, why = lib.may_write()
        check("may_write from the main checkout, first install (control)", ok, (ok, why))
        lib.HOME = HOME
        lib.ROOT = os.path.join(tempfile.gettempdir(), "a-test-world", "plasma")
        ok, why = lib.may_write()
        check("a throwaway profile (HOME in the temp dir) may install from the temp dir (control)", ok, (ok, why))
        lib.HOME = os.path.abspath(os.path.join(os.sep, "srv", "account"))
        lib.ROOT = os.path.realpath(os.path.join(tempfile.gettempdir(), "a-review-clone"))
        lib.installed_root = lambda *a, **k: lib.ROOT
        ok, why = lib.may_write()
        check("may_write from the installed checkout even in the temp dir (control)", ok, (ok, why))

        lib.ROOT = os.path.abspath(os.path.join(os.sep, "srv", "dev", "plasma"))  # outside the temp dir
        lib.installed_root = lambda *a, **k: None
        saved_win, saved_prefix = sysutil.WINDOWS, sys.prefix
        try:
            sysutil.WINDOWS = True
            sys.prefix = os.path.join(TOY, "venv")
            ok, why = lib.may_write()
            check("may_write from a virtualenv on Windows", not ok and "virtualenv" in why, (ok, why))
            sys.prefix = sys.base_prefix
            ok, why = lib.may_write()
            check("may_write from the base Python on Windows (control)", "virtualenv" not in why, (ok, why))
            sys.prefix, sysutil.WINDOWS = os.path.join(TOY, "venv"), False
            ok, why = lib.may_write()
            check("a virtualenv is no refusal off Windows, where hooks name `python3` (control)", "virtualenv" not in why, (ok, why))
        finally:
            sysutil.WINDOWS, sys.prefix = saved_win, saved_prefix
    finally:
        lib.installed_root, sysutil.real_home, lib.git_dir, lib.ROOT, lib.HOME = saved


def doctor_cases(good):
    """S5: the `hook programs` row."""
    settings = os.path.join(TOY, "settings.json")
    hooks.USER_SETTINGS = settings

    def write(entries):
        with open(settings, "w", encoding="utf-8") as fh:
            json.dump({"hooks": {"PreToolUse": [{"matcher": "", "hooks": entries}]}}, fh)

    row = cli.hook_programs_row()
    check("no settings file is a SKIP", row.level == "SKIP" and "NOT RUN, NOT ARMED" in row.detail, row)
    write([{"type": "command", "command": good.replace("\\", "/"), "args": ["x.py"]}])
    row = cli.hook_programs_row()
    check("a hook whose program exists is a PASS that counts it", row.level == "PASS" and row.detail.startswith("1 hooks"), row)
    gone = os.path.join(TOY, "venv", "Scripts", "python.exe").replace("\\", "/")
    write([{"type": "command", "command": good.replace("\\", "/"), "args": ["x.py"]},
           {"type": "command", "command": gone, "args": ["guard.py"]}])
    row = cli.hook_programs_row()
    check("a hook whose program is gone is a FAIL naming it and the count",
          row.level == "FAIL" and "1 of 2" in row.detail and "python.exe" in row.detail, row)
    write([{"type": "command", "command": "nosuchprog-xyz x.py"}])
    check("a shell line whose first word is on no PATH folder is a FAIL", cli.hook_programs_row().level == "FAIL")
    # an Orca-style shell snippet is no program to find (RED before: FAIL ... (PreToolUse: if))
    snippet = {"type": "command", "command": 'if [ -z "${HOME-}" ]; then exit 0; fi; true'}
    write([{"type": "command", "command": good.replace("\\", "/"), "args": ["x.py"]}, snippet])
    row = cli.hook_programs_row()
    check("a shell snippet is not a missing program and the row counts it apart",
          row.level == "PASS" and row.detail.startswith("1 hooks") and "1 shell snippet" in row.detail, row)
    write([snippet])
    check("only shell snippets is a SKIP", cli.hook_programs_row().level == "SKIP")
    write([snippet, {"type": "command", "command": "nosuchprog-xyz x.py"}])
    row = cli.hook_programs_row()
    check("a snippet beside a missing program: FAIL counts only the looked-at hooks", row.level == "FAIL" and "1 of 1" in row.detail, row)
    with open(settings, "w") as fh:
        fh.write("{}")
    check("a file with no hook is a SKIP", cli.hook_programs_row().level == "SKIP")


def newcomer_cases():
    """S6: scripts/dev/newcomer.py edits the HOME it sees, so it refuses the account's own. RED before the fix: there was no
    toy_home() (AttributeError), and the script ran `plasma init --yes` and `plasma sync --apply --all` in whatever HOME it had."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("newcomer", os.path.join(sandbox.PLASMA, "scripts", "dev", "newcomer.py"))
    nc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nc)
    saved, ci = sysutil.real_home, os.environ.pop("GITHUB_ACTIONS", None)
    try:
        check("newcomer runs in a toy HOME (control)", nc.toy_home())
        sysutil.real_home = lambda: HOME
        check("newcomer refuses the account's own HOME", not nc.toy_home())
        os.environ["GITHUB_ACTIONS"] = "true"
        check("newcomer runs in a CI runner's own profile", nc.toy_home())
        del os.environ["GITHUB_ACTIONS"]
        check("main() returns 1 without running anything in the account's own HOME", nc.main(os.path.join(TOY, "app")) == 1
              and not os.path.exists(os.path.join(TOY, "app")))
    finally:
        sysutil.real_home = saved
        if ci is not None:
            os.environ["GITHUB_ACTIONS"] = ci


doctor_cases(program_cases())
write_cases()
newcomer_cases()
for f in failures:
    print("FAIL " + f)
print("looked at %d checks, %d failed" % (looked[0], len(failures)))
sandbox.cleanup()
sys.exit(1 if failures or not looked[0] else 0)
