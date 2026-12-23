#!/usr/bin/env python3
"""plasma knows its own hooks once they are exec form (Windows: `command` the interpreter, `args` the script and its arguments),
with a space in the checkout's path. One identity, lib.hook_line (the command, then each arg after a space), is what every finder
compares with what plasma renders (lib.hook_command):

  lib.installed_root / may_write   the installed checkout is recognised from an exec-form SessionStart row; a copy elsewhere is not
  hooks.reconcile                  a second sync over the exec-form row it wrote changes nothing and adds no entry
  owned.hooks_with                 finds that row once, and not the other Python row beside it (both start python.exe)
  the project guards               render exec form on Windows; a second pass keeps exactly one; doctor's guard rows find it
  uninstall                        recognises plasma's exec-form SessionStart row as its own

In-process on any system: the Windows rendering is asked for with windows=True (lib.hook_command) or sysutil.WINDOWS set for the
call; nothing real is read or written.

Red before the helper (this file on the commit before it; lib.hook_command absent, so the exec rows are built as the requirement
says), 7 of 14 checks:
  FAIL reconcile over the exec-form row it wrote changes nothing -- ['appended SessionStart plasma session-start [startup]']
  FAIL owned.hooks_with finds the exec-form row once -- 0
  FAIL owned.current finds the claim of the exec-form row -- (False, None)
  FAIL the command guard renders exec form on Windows -- {'type': 'command', 'command': 'python3 .../guard_tool_use.py ...'}
  FAIL uninstall recognises plasma's exec-form SessionStart row -- False
"""
import copy
import json
import os
import shlex
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("hook-identity-test-")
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
from plasma import adapters, cli, hooks, owned, skills, uninstall  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
failures, looked = [], [0]
CHECKOUT = os.path.join(TOY, "my plasma")  # a space in the checkout's path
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
    """The entry plasma writes for the exec line `line`, as the requirement says: the interpreter, then its args."""
    parts = lib.hook_parts(line) if hasattr(lib, "hook_parts") else [PY] + rest_args(line[len(PY) + 1:])
    return {"type": "command", "command": parts[0], "args": parts[1:], "timeout": timeout}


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
        with open(os.path.join(d, "bin", "plasma"), "w", encoding="utf-8") as fh:
            fh.write("#!/usr/bin/env python3\n")
    start = exec_line(CHECKOUT + "/bin/plasma", "session-start")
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

    # reconcile: the row plasma renders, over the file it wrote, twice
    saved = hooks.USER_HOOKS, hooks.OFF_HOOKS
    try:
        hooks.USER_HOOKS = [("SessionStart", start, 60, "plasma session-start", "startup", ("claude",)),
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
            check("uninstall recognises plasma's exec-form SessionStart row", uninstall._session_start(start_entry) is True,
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
    council_cases()
    recheck_cases()
    isolation_cases()
    sandbox.cleanup(failed=bool(failures))


def isolation_cases():
    """plasma's own python rows start `python3 -P` (the hook's folder is not put on sys.path: a `json.py` beside the script
    cannot shadow the standard library), and nothing the owner wrote does (-P would break a hook that imports a module beside
    it). Red before (11e610c2, no `-P` anywhere):
      FAIL the consent row starts python3 -P -- ['<ROOT>/hooks/guard_tool_use.py', '--consent']
      FAIL the session-start row starts python3 -P -- [...]
      FAIL the project guards start python3 -P -- ...
      FAIL hook_command asked for isolation renders -P after the interpreter -- TypeError: unexpected keyword 'isolate'
      FAIL a planted json.py beside a hook script does not run under the rendered command -- marker written
    Under a naive `-P` for every python3 call in hook_command the owner-row checks go red:
      FAIL a Windows user_hooks <ROOT> command gets no -P -- ["/usr/bin/python3", "-P", ".../custom.py", "--flag"]
      FAIL a project hook given as command and args gets no -P -- the same through lib._resolved_hooks"""
    def words(command):
        parts = lib.hook_parts(command)
        return parts[1:] if parts else shlex.split(command)[1:]

    rows = {r[3]: r[1] for r in hooks._CODE_ROWS}
    for marker, label in (("guard_tool_use.py --consent", "the consent row"), ("plasma session-start", "the session-start row")):
        got = words(rows[marker])
        check("%s starts python3 -P" % label, got[:1] == ["-P"], got)
    scanner = words(rows["hooks/read-injection-scanner.js"])
    check("the node row has no -P (control)", "-P" not in scanner, scanner)
    for script in (skills.GUARD_SCRIPT, "worktree_guard.py"):
        got = words(skills.guard_command("toy", script))
        check("the project guard %s starts python3 -P" % script, got[:1] == ["-P"], got)

    try:
        posix = lib.hook_command("python3", "/x/my plasma/bin/plasma", "session-start", isolate=True, windows=False)
        exec_form = lib.hook_parts(lib.hook_command("python3", "/x/my plasma/bin/plasma", "session-start", isolate=True, windows=True))
        node = lib.hook_command("node", "/x/s.js", isolate=True, windows=False)
    except TypeError as e:
        posix = exec_form = node = "TypeError: %s" % e
    check("hook_command asked for isolation renders -P after the interpreter (POSIX)",
          posix == "python3 -P '/x/my plasma/bin/plasma' session-start", posix)
    check("hook_command asked for isolation renders -P after the interpreter (exec form)",
          exec_form == [PY, "-P", "/x/my plasma/bin/plasma", "session-start"], exec_form)
    check("hook_command renders no -P for a program that is not python3 (control)", node == "node /x/s.js", node)

    saved_win, saved_root, saved_lib_root = sysutil.WINDOWS, hooks.ROOT, lib.ROOT
    try:
        sysutil.WINDOWS, hooks.ROOT, lib.ROOT = True, "C:\\work\\my plasma", "C:\\work\\my plasma"
        owner = hooks._expand("python3 <ROOT>/hooks/custom.py --flag")
        resolved = lib._resolved_hooks({"SessionStart": [{"hooks": [{"type": "command", "command": "python3",
                                                                      "args": ["<ROOT>/hooks/custom.py", "--flag"]}]}]})
    finally:
        sysutil.WINDOWS, hooks.ROOT, lib.ROOT = saved_win, saved_root, saved_lib_root
    check("a Windows user_hooks <ROOT> command gets no -P", lib.hook_fields(owner).get("args") == ["C:/work/my plasma/hooks/custom.py", "--flag"], owner)
    entry = resolved["SessionStart"][0]["hooks"][0]
    check("a project hook given as command and args gets no -P", entry.get("args") == ["C:/work/my plasma/hooks/custom.py", "--flag"], entry)

    def planted(isolate):
        """Whether `import json` in a hook script run as the rendered command ran the json.py planted beside it."""
        folder = os.path.join(TOY, "planted-%s" % isolate)
        os.makedirs(folder)
        with open(os.path.join(folder, "hook.py"), "w", encoding="utf-8") as fh:
            fh.write("import json\n")
        with open(os.path.join(folder, "json.py"), "w", encoding="utf-8") as fh:
            fh.write("import os\nopen(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ran'), 'w').close()\n")
        try:
            argv, _ = lib.hook_argv(lib.hook_command("python3", os.path.join(folder, "hook.py"), isolate=isolate, windows=True))
        except TypeError:
            argv, _ = lib.hook_argv(lib.hook_command("python3", os.path.join(folder, "hook.py"), windows=True))
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONSAFEPATH")}
        subprocess.run(argv, cwd=TOY, env=env, capture_output=True, text=True, timeout=60)
        return os.path.exists(os.path.join(folder, "ran"))

    check("a planted json.py beside a hook script does not run under the rendered command", planted(True) is False, "marker written")
    check("a planted json.py runs without -P (negative control: the test can fail)", planted(False) is True, "no marker")


def recheck_cases():
    """The security re-check of part 5's council round. Red before (6dd0434):
      FAIL a token with an alternate data stream is not plasma's guard, and nothing raises -- raised ValueError (native Windows)
      FAIL a Windows consent row's claim belongs to consent -- ()
      FAIL a Windows user_hooks <ROOT>\\ command keeps its backslashes as path separators -- [...'C:workmy plasmahookscustom.py'...]
      FAIL a deny that is a string, not a list, FAILs the powershell deny row -- PASS"""
    try:
        got = skills._runs_plasma_guard("python C:\\a\\b.py:s:$DATA --project toy")
    except Exception as e:
        got = "raised %s" % type(e).__name__
    check("a token with an alternate data stream is not plasma's guard, and nothing raises", got is False, got)

    consent = lib.hook_command("python3", CHECKOUT + "/hooks/guard_tool_use.py", "--consent", windows=True)
    claim = {"kind": "hook", "at": ["PreToolUse", "Bash|mcp__.*", consent]}
    check("a Windows consent row's claim belongs to consent", hooks.claim_integrations(claim) == ("consent",),
          hooks.claim_integrations(claim))

    saved_win, saved_root = sysutil.WINDOWS, hooks.ROOT
    try:
        sysutil.WINDOWS, hooks.ROOT = True, "C:\\work\\my plasma"
        got = hooks._expand("python3 <ROOT>\\hooks\\custom.py --flag")
    finally:
        sysutil.WINDOWS, hooks.ROOT = saved_win, saved_root
    check("a Windows user_hooks <ROOT>\\ command keeps its backslashes as path separators",
          lib.hook_fields(got).get("args") == ["C:/work/my plasma/hooks/custom.py", "--flag"], got)

    pp = os.path.join(TOY, "deny-proj")
    os.makedirs(os.path.join(pp, ".claude"))
    with open(os.path.join(pp, ".claude", "settings.local.json"), "w", encoding="utf-8") as fh:
        json.dump({"permissions": {"deny": "PowerShell"}}, fh)
    with open(os.path.join(lib.PROJECTS, "denyproj.claude.json"), "w", encoding="utf-8") as fh:
        json.dump({"project": "denyproj", "project_path": pp}, fh)
    saved_win = sysutil.WINDOWS
    try:
        sysutil.WINDOWS = True
        res = adapters.get("claude").deny_row("denyproj")
    finally:
        sysutil.WINDOWS = saved_win
    res = res if isinstance(res, list) else [res]
    check("a deny that is a string, not a list, FAILs the powershell deny row", [r.level for r in res] == ["FAIL"], res)


def council_cases():
    """The part-5 security review's identity findings. Red before (c2512ab):
      FAIL an unquoted shell-form session-start entry is repaired to exec form -- []
      FAIL an unquoted shell-form guard under a path with a space is replaced by the exec form -- [{... 'command': '<py> .../my plasma/...'}]
      FAIL arguments keep their bounds -- True
      FAIL a non-string argument is not dropped -- 'a'
      FAIL a quoted shell-form guard under a path with a space is plasma's -- False
      FAIL a POSIX hook line quotes a path with a space -- "python3 /x/my plasma/bin/plasma session-start"
      FAIL a Windows user_hooks <ROOT> command becomes an exec form -- no hooks._expand
      FAIL worktree_probe starts an exec form without a shell -- [(True, ...)]"""
    start = exec_line(CHECKOUT + "/bin/plasma", "session-start")
    flat = PY + " " + CHECKOUT + "/bin/plasma session-start"  # what an unquoted Windows shell line of the same words is
    saved = hooks.USER_HOOKS, hooks.OFF_HOOKS
    try:
        hooks.USER_HOOKS = [("SessionStart", start, 60, "plasma session-start", "startup", ("claude",))]
        hooks.OFF_HOOKS = []
        d = {"hooks": {"SessionStart": [{"matcher": "startup", "hooks": [{"type": "command", "command": flat, "timeout": 60}]}]}}
        notes = hooks.reconcile(d, "claude")
        got = [h for g in d["hooks"]["SessionStart"] for h in g["hooks"]]
        check("an unquoted shell-form session-start entry is repaired to exec form", notes != [] and len(got) == 1
              and got[0].get("args", [None])[-1] == "session-start", notes)
    finally:
        hooks.USER_HOOKS, hooks.OFF_HOOKS = saved

    saved_win, saved_root = sysutil.WINDOWS, lib.ROOT
    try:
        sysutil.WINDOWS, lib.ROOT = True, CHECKOUT
        prof = {"project": "toy", "project_path": os.path.join(TOY, "proj"), "command_guard": True}
        canon = skills.canonical_hook(skills.guard_command("toy"))
        guard = CHECKOUT + "/hooks/guard_tool_use.py"
        sl = {"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": "%s %s --project toy" % (PY, guard), "timeout": 10}]}]}}
        skills._own_guard(sl, prof, skills.GUARDS[0])
        entries = [h for g in sl["hooks"]["PreToolUse"] for h in g["hooks"]]
        check("an unquoted shell-form guard under a path with a space is replaced by the exec form", entries == [canon], entries)
        check("a quoted shell-form guard under a path with a space is plasma's",
              skills._runs_plasma_guard('"%s" "%s" --project toy' % (PY, guard)), False)
    finally:
        sysutil.WINDOWS, lib.ROOT = saved_win, saved_root

    a = lib.hook_line({"command": "a", "args": ["b c", "d"]})
    check("arguments keep their bounds", a != lib.hook_line({"command": "a", "args": ["b", "c d"]}), True)
    check("a non-string argument is not dropped", lib.hook_line({"command": "a", "args": [1]}) != "a", lib.hook_line({"command": "a", "args": [1]}))
    line = lib.hook_command("python3", "/x/my plasma/bin/plasma", "session-start", windows=False)
    check("a POSIX hook line quotes a path with a space", line == "python3 '/x/my plasma/bin/plasma' session-start", line)

    expand = getattr(hooks, "_expand", None)
    saved_win, saved_root = sysutil.WINDOWS, hooks.ROOT
    try:
        sysutil.WINDOWS, hooks.ROOT = True, "C:\\work\\my plasma"
        got = expand("python3 <ROOT>/hooks/custom.py --flag") if expand else None
    finally:
        sysutil.WINDOWS, hooks.ROOT = saved_win, saved_root
    fields = lib.hook_fields(got) if got else {}
    check("a Windows user_hooks <ROOT> command becomes an exec form", fields.get("args") == ["C:/work/my plasma/hooks/custom.py", "--flag"],
          got if expand else "no hooks._expand")

    calls = []
    real_run = cli.subprocess.run

    def run(argv, *a, **k):
        if k.get("input") is not None:
            calls.append((k.get("shell", False), argv))
            return real_run([sys.executable, "-c", "import sys; sys.exit(0)"], input=k["input"], text=True, capture_output=True)
        return real_run(argv, *a, **k)
    probe = exec_line(CHECKOUT + "/hooks/worktree_guard.py", "--project", "toy")
    cli.subprocess.run = run
    try:
        cli.worktree_probe(probe)
    finally:
        cli.subprocess.run = real_run
    check("worktree_probe starts an exec form without a shell", bool(calls) and all(not shell and isinstance(argv, list)
                                                                                  for shell, argv in calls), calls)


if __name__ == "__main__":
    main()
    for f in failures:
        print("FAIL", f)
    print("%s: %d checks, %d failures" % ("FAIL" if failures else "ok", looked[0], len(failures)))
    sys.exit(1 if failures else 0)
