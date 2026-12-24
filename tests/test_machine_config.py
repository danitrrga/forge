#!/usr/bin/env python3
"""One config folder for every machine (heal 04, lane B): what the doctor and the hook rows decide from this machine.

  portable config  the `portable config` doctor row FAILs on an absolute home path in a config value (plasma.json, the
                   registry, a project file, the fixture world, a skill's allowed-tools), naming file:key,
                   the value and its portable form; a `_` note is not read; it says how many files it read, and zero is a FAIL
  server programs  the `server programs` row WARNs naming a server a project here lists and this machine cannot start
                   (mcp.runnable), PASSes saying how many it looked at, SKIPs when no project here lists one
  doctor_extra     an optional fourth element `needs` makes the row a SKIP where the machine lacks it (its command never runs),
                   and each argv word has `<ROOT>` and a leading `~` expanded
  user_hooks       an optional `needs` writes the row only where the machine has it; doctor's integrations row says so

Every home path below is built from parts at run time: the engine holds none (plasma lint).

Red at 2bce86c (this file on that commit, on Windows):
  FAIL cli has a portable config row = False, want True
  FAIL cli has a server programs row = False, want True
  FAIL doctor_extra with needs absent: SKIP, the command never ran = [('FAIL', 'doctor_extra')], want [('SKIP', 'toy-extra')]
  FAIL doctor_extra with <ROOT> and ~ in argv: the script ran with both expanded = ['FAIL'], want ['PASS']
  FAIL user_hooks row whose needs is absent: not written = True, want False
  FAIL doctor: the row whose needs is absent is a SKIP naming it = [('PASS', False), ('FAIL', False)], want [('SKIP', True)]
  FAIL user_hooks row with a needs that is not a string: an exit naming it = 'no exit', want True
  test_machine_config: 12 checks, 9 failures
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("machine-config-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib  # noqa: E402
lib.SETTINGS = os.path.join(TOY, "plasma.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from plasma import cli, hooks, sysutil  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
failures, looked = [], [0]
# An absolute home path of no one, built from parts so no engine file holds one.
POSIX_HOME = "/" + "home" + "/" + "toy-user"
WIN_HOME = "C:" + "\\" + "Users" + "\\" + "toy-user"


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def put(path, doc):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(doc if isinstance(doc, str) else json.dumps(doc, indent=2))


def settings(doc):
    with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
        json.dump(dict({"integrations": {k: False for k in lib.INTEGRATIONS}}, **doc), fh)
    lib.settings.cache_clear()


def with_root(root, fn):
    """fn run with `root` as the checkout and as the stack (`<stack>`, which holds config/ and skills/ and which the rows read)."""
    saved = lib.ROOT, lib.STACK, lib.PROJECTS, hooks.ROOT
    lib.ROOT, lib.STACK, lib.PROJECTS, hooks.ROOT = root, root, os.path.join(root, "config", "projects"), root
    try:
        return fn()
    finally:
        lib.ROOT, lib.STACK, lib.PROJECTS, hooks.ROOT = saved


def portable_config():
    """The planted absolute paths are the negative control: a clean copy of the same world PASSes."""
    want("cli has a portable config row", any(name == "portable config" for name, _, _ in cli.CHECKS), True)
    row = getattr(cli, "portable_config_row", None)
    if row is None:
        return
    root = os.path.join(TOY, "portable")
    put(os.path.join(root, "config", "plasma.json"),
        {"_doc": "a note naming %s/x is never read" % POSIX_HOME, "projects_dir": "~/dev/Projects",
         "skill_keep": {"design_permissions": {"allow": ["Bash(python3 %s/dev/plasma/scripts/design.py:*)" % POSIX_HOME]}}})
    put(os.path.join(root, "config", "mcp-registry.json"),
        {"servers": {"s": {"command": "<ROOT>/scripts/s", "args": [WIN_HOME + "\\data\\s.js"]}}})
    put(os.path.join(root, "config", "projects", "app.claude.json"),
        {"project_path": "~/dev/Projects/app", "hooks": {"Stop": [{"hooks": [{"command": "python3 <ROOT>/hooks/x.py"}]}]}})
    put(os.path.join(root, "skills", "toy", "SKILL.md"),
        "---\nname: toy\nallowed-tools: Bash(python3 %s/dev/engine/skills/toy/run.py:*)\n---\nbody\n" % POSIX_HOME)
    r = with_root(root, row)
    want("planted: the level", r.level, "FAIL")
    for part in ('config/plasma.json:skill_keep.design_permissions.allow[0]', "config/mcp-registry.json:servers.s.args[0]",
                 "skills/toy/SKILL.md:allowed-tools", "3 value(s)", "4 file(s) read"):
        want("planted: the detail names %s" % part, part in r.detail, True)
    # The hint never puts `~` mid-string (a Bash rule, a hook command: no path there), only `<ROOT>` for this checkout's paths
    # (heal 04 L2). Red on 4a1928f: "planted: no mid-string ~ in a hint = True, want False".
    want("planted: no mid-string ~ in a hint", "Bash(python3 ~/" in r.detail, False)
    want("planted: the `_` note is not read", r.detail.count("x is never read"), 0)
    # The same world, each value in its portable form: PASS, saying how many files it read.
    put(os.path.join(root, "config", "plasma.json"), {"_doc": "a note naming %s/x is never read" % POSIX_HOME,
                                                     "skill_keep": {"design_permissions": {"allow": ["Bash(python3 <ROOT>/scripts/design.py:*)"]}}})
    # A path in this machine's temp folder (on Windows in the home) is a toy world's, never config's: not a hit, so a world under it
    # can PASS. Only tempfile.gettempdir() is exempt, never another user's Temp (heal 04 N5, tests/test_portable_config.py).
    # Seen red with the exemption taken out of cli._absolute_homes: "portable: the row = ('FAIL', False), want ('PASS', True)".
    put(os.path.join(root, "config", "mcp-registry.json"),
        {"servers": {"s": {"command": "<ROOT>/scripts/s",
                           "args": ["~/data/s.js", os.path.join(os.path.realpath(tempfile.gettempdir()), "w", "s.js")]}}})
    put(os.path.join(root, "skills", "toy", "SKILL.md"), "---\nname: toy\nallowed-tools: Bash(python3 ~/.claude/skills/toy/run.py:*)\n---\n")
    r = with_root(root, row)
    want("portable: the row", (r.level, "read 4 file(s)" in r.detail), ("PASS", True))
    r = with_root(os.path.join(TOY, "empty-root"), row)
    want("no file to read: a FAIL that says it read 0", (r.level, "read 0 files" in r.detail), ("FAIL", True))


def server_programs():
    want("cli has a server programs row", any(name == "server programs" for name, _, _ in cli.CHECKS), True)
    row = getattr(cli, "server_programs_row", None)
    if row is None:
        return
    root = os.path.join(TOY, "servers")
    here, gone = os.path.join(TOY, "projects", "here"), os.path.join(TOY, "projects", "not-here")
    os.makedirs(here)
    put(os.path.join(root, "config", "mcp-registry.json"),
        # `missing` is a path that is no file: a bare name is never left out on Linux or macOS, where SessionStart's PATH is Claude
        # Code's (heal 04, tests/test_mcp_programs.py), so the row's WARN is armed by a path on every system.
        {"servers": {"ok": {"command": sys.executable}, "missing": {"command": os.path.join(TOY, "no-such", "plasma-test-no-such-program")},
                     "remote": {"type": "http", "url": "https://mcp.example.com/mcp"}}})
    put(os.path.join(root, "config", "projects", "here.claude.json"), {"project_path": here, "servers": ["ok", "missing", "remote"]})
    put(os.path.join(root, "config", "projects", "away.claude.json"), {"project_path": gone, "servers": ["missing"]})
    r = with_root(root, row)
    want("a missing program: WARN naming the server and its project, counting what it looked at",
         (r.level, "missing (here)" in r.detail, "plasma-test-no-such-program" in r.detail, "looked at 2 server(s) of 1 project(s)" in r.detail),
         ("WARN", True, True, True))
    put(os.path.join(root, "config", "projects", "here.claude.json"), {"project_path": here, "servers": ["ok", "remote"]})
    r = with_root(root, row)
    # Only the servers whose program the row looked at are counted (rule 4): `ok` (a path), never `remote` (no program). Red on
    # 4d57a5c: "every program here (control): PASS = ('PASS', False), want ('PASS', True)" (it said "looked at 2 server(s)").
    want("every program here (control): PASS", (r.level, "looked at 1 server(s) of 1 project(s)" in r.detail), ("PASS", True))
    if not sysutil.WINDOWS:  # a bare name is never looked at off Windows: nothing checked is a SKIP, never a PASS
        put(os.path.join(root, "config", "mcp-registry.json"), {"servers": {"bare": {"command": "plasma-test-bare-name"}}})
        put(os.path.join(root, "config", "projects", "here.claude.json"), {"project_path": here, "servers": ["bare"]})
        r = with_root(root, row)
        want("only a bare name, off Windows: SKIP, nothing checked", (r.level, r.detail.startswith(cli.NOT_ARMED)), ("SKIP", True))
        put(os.path.join(root, "config", "mcp-registry.json"),
            {"servers": {"ok": {"command": sys.executable}, "missing": {"command": os.path.join(TOY, "no-such", "plasma-test-no-such-program")},
                         "remote": {"type": "http", "url": "https://mcp.example.com/mcp"}}})
    put(os.path.join(root, "config", "projects", "here.claude.json"), {"project_path": here, "servers": []})
    want("no project here lists a server: SKIP", with_root(root, row).level, "SKIP")

    # A server the generator leaves out for a missing secret is a SKIP line of its own, naming the server, its projects and the secret,
    # beside the row's verdict on the programs. Red before: "a missing secret: ... = ['PASS'], want ['PASS', 'SKIP']".
    put(os.path.join(root, "config", "mcp-registry.json"),
        {"servers": {"ok": {"command": sys.executable}, "sec": {"command": sys.executable, "env": {"T": "${TOY_TOKEN}"}}}})
    put(os.path.join(root, "config", "projects", "here.claude.json"), {"project_path": here, "servers": ["ok", "sec"]})
    store = os.path.join(lib.MACHINE, "credentials", "secrets.json")

    def rows():
        got = with_root(root, row)
        return got if isinstance(got, list) else [got]
    put(store, {"OTHER": "x"})
    got = rows()
    want("a missing secret: the verdict and a SKIP", [r.level for r in got], ["PASS", "SKIP"])
    # For one project the row looks at that project's servers alone. Red before: "TypeError: server_programs_row() takes 0 positional arguments".
    os.makedirs(os.path.join(TOY, "projects", "bare"))
    put(os.path.join(root, "config", "projects", "bare.claude.json"), {"project_path": os.path.join(TOY, "projects", "bare"), "servers": []})
    got = with_root(root, lambda: row("here"))
    want("doctor here: its own missing secret", [r.level for r in got], ["PASS", "SKIP"])
    r = with_root(root, lambda: row("bare"))
    want("doctor bare: a SKIP naming it, nothing of here's", (r.level, "bare lists no registry server" in r.detail, "TOY_TOKEN" in r.detail), ("SKIP", True, False))
    os.remove(os.path.join(root, "config", "projects", "bare.claude.json"))
    got = rows()
    want("a missing secret: the SKIP names the server, the project and the secret",
         [w in got[-1].detail for w in (cli.NOT_ARMED, "sec (here)", "TOY_TOKEN")], [True] * 3)
    put(store, {"TOY_TOKEN": "x"})
    want("the secret is there (control): no SKIP", [r.level for r in rows()], ["PASS"])
    os.remove(store)  # no store says nothing about one secret: the `secret store` row FAILs, and sync leaves no server out on it
    want("no secret store: no SKIP", [r.level for r in rows()], ["PASS"])


def projects_here():
    """The SKIP says what to do when the folder is elsewhere on this machine, with this system's command. Red before: "... = False"."""
    root = os.path.join(TOY, "absent")
    put(os.path.join(root, "config", "projects", "away.claude.json"), {"project_path": os.path.join(TOY, "projects", "not-here")})
    r = with_root(root, cli.absent_projects_row)
    want("projects here: a SKIP naming the project", (r.level, "away" in r.detail), ("SKIP", True))
    want("projects here: no word NAME for the reader to fill in", "NAME" in r.detail, False)  # red before: True ("then plasma sync --apply NAME")
    want("projects here: the link command of this system", ("mklink /J" if sysutil.WINDOWS else "ln -s") in r.detail, True)


def doctor_extra():
    root = os.path.join(TOY, "extra")
    marker = os.path.join(TOY, "extra-ran")
    script = os.path.join(root, "scripts", "probe.py")
    put(script, "import os, sys\nprint('ran', sys.argv[1:])\nsys.exit(0 if all(os.path.isdir(a) for a in sys.argv[1:]) else 1)\n")
    os.makedirs(os.path.join(HOME, "probe-dir"))
    settings({"doctor_extra": [["toy-extra", ["-c", "open(%r, 'w').close()" % marker], "fix it", "plasma-test-no-such-program"],
                               ["toy-path", ["<ROOT>/scripts/probe.py", "<ROOT>", "~/probe-dir"], "fix it"],
                               ["toy-has", ["-c", "pass"], "fix it", sys.executable]]})
    out = with_root(root, cli.doctor_extra_row)
    want("doctor_extra with needs absent: SKIP, the command never ran", [(r.level, r.name) for r in out[:1]], [("SKIP", "toy-extra")])
    want("doctor_extra with needs absent: says NOT RUN, NOT ARMED", out[0].detail.startswith(cli.NOT_ARMED), True)
    want("doctor_extra with needs absent: no marker", os.path.exists(marker), False)
    want("doctor_extra with <ROOT> and ~ in argv: the script ran with both expanded", [r.level for r in out if r.name == "toy-path"], ["PASS"])
    want("doctor_extra with needs present (control): it runs", [r.level for r in out if r.name == "toy-has"], ["PASS"])
    settings({"doctor_extra": [["bad", ["-c", "pass"], "fix it", 5]]})
    want("doctor_extra with a needs that is not a string: a FAIL line", [r.level for r in with_root(root, cli.doctor_extra_row)], ["FAIL"])


def user_hooks():
    row = {"event": "Notification", "command": "python3 <ROOT>/hooks/toy_notify.py", "timeout": 5, "marker": "toy_notify.py",
           "matcher": None, "agents": ["claude"]}
    settings({"user_hooks": [dict(row, needs="plasma-test-no-such-program"), dict(row, marker="toy_present.py", needs=sys.executable)]})
    rows = hooks._config_rows()
    want("user_hooks row whose needs is absent: not written", rows[0][1], False)
    want("user_hooks row whose needs is here (control): written", rows[1][1], True)
    lines = [r for r in cli.integrations_row() if "row toy_notify.py " in r.detail]
    want("doctor: the row whose needs is absent is a SKIP naming it", [(r.level, "plasma-test-no-such-program" in r.detail) for r in lines],
         [("SKIP", True)])
    settings({"user_hooks": [dict(row, needs=["x"])]})
    try:
        hooks._config_rows()
        got = "no exit"
    except SystemExit as e:
        got = "needs" in str(e.code)
    want("user_hooks row with a needs that is not a string: an exit naming it", got, True)


def main():
    portable_config()
    server_programs()
    projects_here()
    doctor_extra()
    user_hooks()


if __name__ == "__main__":
    try:
        main()
    finally:
        settings({})
        sandbox.cleanup(bool(failures))
    for f in failures:
        print("FAIL", f)
    print("test_machine_config: %d checks, %d failures" % (looked[0], len(failures)))
    sys.exit(1 if failures else 0)
