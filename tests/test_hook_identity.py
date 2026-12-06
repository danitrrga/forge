#!/usr/bin/env python3
"""forge knows its own hooks once they are exec form (Windows: `command` the interpreter, `args` the script and its arguments),
with a space in the checkout's path. One identity, lib.hook_line (the command, then each arg after a space), is what every finder
compares with what forge renders (lib.hook_command):

  lib.installed_root / may_write   the installed checkout is recognised from an exec-form SessionStart row; a copy elsewhere is not
  hooks.reconcile                  a second sync over the exec-form row it wrote changes nothing and adds no entry
  owned.hooks_with                 finds that row once, and not the other Python row beside it (both start python.exe)
  the project guards               render exec form on Windows; a second pass keeps exactly one; doctor's guard rows find it
  uninstall                        recognises forge's exec-form SessionStart row as its own

In-process on any system: the Windows rendering is asked for with windows=True (lib.hook_command) or sysutil.WINDOWS set for the
call; nothing real is read or written.

Red before the helper (this file on the commit before it; lib.hook_command absent, so the exec rows are built as the requirement
says), 7 of 14 checks:
  FAIL reconcile over the exec-form row it wrote changes nothing -- ['appended SessionStart forge session-start [startup]']
  FAIL owned.hooks_with finds the exec-form row once -- 0
  FAIL owned.current finds the claim of the exec-form row -- (False, None)
  FAIL the command guard renders exec form on Windows -- {'type': 'command', 'command': 'python3 .../guard_tool_use.py ...'}
  FAIL uninstall recognises forge's exec-form SessionStart row -- False
"""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("hook-identity-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
for var in ("CLAUDE_PROJECT_DIR", "FORGE_WRITE_LOG", "CODEX_HOME"):
    os.environ.pop(var, None)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.FORGE)
from forge import lib, sysutil  # noqa: E402
lib.SETTINGS = os.path.join(TOY, "forge.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from forge import cli, hooks, owned, skills, uninstall  # noqa: E402

assert lib.HOME == HOME, "forge/lib.py saw the real HOME"
failures, looked = [], [0]
CHECKOUT = os.path.join(TOY, "my forge")  # a space in the checkout's path
COPY = os.path.join(TOY, "a copy")
PY = sysutil.interpreter().replace("\\", "/")
lib.PROJECTS = os.path.join(TOY, "projects")
os.makedirs(lib.PROJECTS)


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:600]))


def exec_line(*args):
    """The identity of the exec-form hook `python3 args...` on Windows: lib.hook_command's, or, before it existed, the requirement's
    own (the interpreter, then each argument, forward slashes, joined by spaces)."""
    if hasattr(lib, "hook_command"):
        return lib.hook_command("python3", *args, windows=True)
    return " ".join([PY] + [a.replace("\\", "/") for a in args])


def exec_entry(line, timeout):
    """The entry forge writes for the exec line `line`, as the requirement says: the interpreter, then its args."""
    return {"type": "command", "command": PY, "args": rest_args(line[len(PY) + 1:]), "timeout": timeout}


def rest_args(rest):
    """The args of an exec line made here: the checkout's path holds a space, so split on the known words."""
    for word in ("session-start", "--hook", "--project"):
        if (" " + word) in rest:
            head, tail = rest.split(" " + word, 1)
            return [head, word] + tail.split()
    return [rest]


def main():
    for d in (CHECKOUT, COPY):
        os.makedirs(os.path.join(d, "bin"))
        with open(os.path.join(d, "bin", "forge"), "w", encoding="utf-8") as fh:
            fh.write("#!/usr/bin/env python3\n")
    start = exec_line(CHECKOUT + "/bin/forge", "session-start")
    other = exec_line(CHECKOUT + "/scripts/sync/memory_doctor.py", "--hook")
    start_entry, other_entry = exec_entry(start, 60), exec_entry(other, 15)
    check("the session-start entry is exec form", start_entry["args"][-1] == "session-start" and start_entry["command"] == PY, start_entry)
    settings = os.path.join(HOME, ".claude", "settings.json")
    os.makedirs(os.path.dirname(settings))
    doc = {"hooks": {"SessionStart": [{"matcher": "startup", "hooks": [copy.deepcopy(start_entry)]},
                                      {"hooks": [copy.deepcopy(other_entry)]}]}}
    with open(settings, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)

    # installed_root and may_write
    check("installed_root reads the exec-form row's checkout", lib.installed_root() == os.path.realpath(CHECKOUT), lib.installed_root())
    saved_root = lib.ROOT
    try:
        lib.ROOT = CHECKOUT
        ok, why = lib.may_write()
        check("may_write from the installed checkout", ok, why)
        lib.ROOT = COPY
        ok, why = lib.may_write()
        check("may_write from a copy elsewhere is refused (control)", not ok and "not the checkout this machine runs" in why, why)
    finally:
        lib.ROOT = saved_root

    # reconcile: the row forge renders, over the file it wrote, twice
    saved = hooks.USER_HOOKS, hooks.OFF_HOOKS
    try:
        hooks.USER_HOOKS = [("SessionStart", start, 60, "forge session-start", "startup", ("claude",)),
                            ("SessionStart", other, 15, "memory_doctor.py", None, ("claude",))]
        hooks.OFF_HOOKS = []
        d = copy.deepcopy(doc)
        notes = hooks.reconcile(d, "claude")
        check("reconcile over the exec-form row it wrote changes nothing", notes == [], notes)
        entries = [h for g in d["hooks"]["SessionStart"] for h in g["hooks"]]
        check("reconcile keeps two entries, one per row", len(entries) == 2, entries)
        fresh = {}
        hooks.reconcile(fresh, "claude")
        written = [h for g in fresh["hooks"]["SessionStart"] for h in g["hooks"]]
        check("reconcile writes the row in exec form", written and written[0].get("command") == PY
              and written[0].get("args", [None])[-1] == "session-start", written)
        check("a second reconcile adds no entry", hooks.reconcile(fresh, "claude") == [], fresh)
        root, lib.ROOT = lib.ROOT, CHECKOUT
        try:
            check("uninstall recognises forge's exec-form SessionStart row", uninstall._session_start(start_entry) is True,
                  uninstall._session_start(start_entry))
        finally:
            lib.ROOT = root
        check("uninstall's row is the one it takes out", uninstall._session_row() == lib.hook_line(start_entry)
              if hasattr(lib, "hook_line") else False, uninstall._session_row())
    finally:
        hooks.USER_HOOKS, hooks.OFF_HOOKS = saved

    # owned
    found = owned.hooks_with(doc, "SessionStart", start, "startup")
    check("owned.hooks_with finds the exec-form row once", len(found) == 1 and found[0] == start_entry, len(found))
    check("owned.hooks_with does not take the other Python row for it (control)",
          owned.hooks_with(doc, "SessionStart", other, "startup") == [], owned.hooks_with(doc, "SessionStart", other, "startup"))
    claim = owned.claim("hook", ["SessionStart", "startup", start], start_entry, "core")
    check("owned.current finds the claim of the exec-form row", owned.current(settings, claim) == (True, start_entry),
          owned.current(settings, claim))

    # The project guards, rendered on Windows
    saved_win, saved_root = sysutil.WINDOWS, lib.ROOT
    try:
        sysutil.WINDOWS, lib.ROOT = True, CHECKOUT
        prof = {"project": "toy", "project_path": os.path.join(TOY, "proj"), "command_guard": True}
        canon = skills.canonical_hook(skills.guard_command("toy"))
        check("the command guard renders exec form on Windows", canon.get("command") == PY and canon.get("args", [None])[-1] == "toy",
              canon)
        sl = {}
        skills._own_guard(sl, prof, skills.GUARDS[0])
        skills._own_guard(sl, prof, skills.GUARDS[0])
        entries = [h for g in sl.get("hooks", {}).get("PreToolUse", []) for h in g["hooks"]]
        check("two passes keep exactly one guard entry", entries == [canon], entries)
        found = cli.guard_hook_entries(sl.get("hooks"), skills.GUARD_SCRIPT)
        check("doctor's guard row finds it as the canonical entry", [h for _, h in found] == [canon], found)
    finally:
        sysutil.WINDOWS, lib.ROOT = saved_win, saved_root
    sandbox.cleanup(failed=bool(failures))


if __name__ == "__main__":
    main()
    for f in failures:
        print("FAIL", f)
    print("%s: %d checks, %d failures" % ("FAIL" if failures else "ok", looked[0], len(failures)))
    sys.exit(1 if failures else 0)
